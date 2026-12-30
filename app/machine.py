"""The real cutter, from the app: status, head moves, photos and loading a job.

The only part of the app that can reach it. It has no way to start a cut: only the button on the machine does that.
server.py answers these requests from SheetCut's own pages, on this PC, another one or a phone, and assistants (MCP) get none of them.

Given the address 127.0.0.1 it talks to the practice cutter instead, to try all of this without the machine.
"""
import ipaddress
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import metalfab_gcode as g
from metalfab_head import FIRMWARE, PARK, STEP, Head
from metalfab_load import KPA_TO_PSI, RESTING  # noqa: F401
from runner import BUSY, Runner
from save import save

PORT = 28900


def address(text):
    """A cutter is on this network, so nothing else is accepted."""
    try:
        ip = ipaddress.IPv4Address(str(text).strip())
    except ValueError:
        raise g.JobError("type the cutter's address as four numbers, as shown in xTool Studio") from None
    if not ip.is_private or ip.is_unspecified or ip.is_multicast or ip.is_link_local:
        raise g.JobError("that address isn't on your own network")
    return str(ip)


def studio_open():
    """xTool Studio on this PC would talk to the cutter at the same time. It can't be seen on another PC."""
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", timeout=10, creationflags=subprocess.CREATE_NO_WINDOW, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        raise g.JobError("couldn't tell whether xTool Studio is closed") from None
    return '"xtool studio.exe"' in out.lower()


def planned(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        raise g.JobError("where to?")
    return float(v)


def corrected(calib, fix):
    """The cutter's own bed calibration, put right with what was measured on this machine: the photo shows a spot at p mm
    at p + (x, y) + scale * (p - 305). Only the matrix changes, so the page straightens photos as before."""
    s, x, y = (float(fix[k]) for k in ("scale", "x", "y"))
    if abs(s) > 0.03 or max(abs(x), abs(y)) > 10:
        raise ValueError("that's too much to be a correction")
    k = calib["work_w"] / g.BED
    tx, ty = ((v - s * g.BED / 2) * k for v in (x, y))
    out = dict(calib)
    for r in "123":
        a, b, c = (calib[f"h{r}{n}"] for n in "123")
        out.update({f"h{r}1": a * (1 + s), f"h{r}2": b * (1 + s), f"h{r}3": a * tx + b * ty + c})
    return out


GAS_TIME = 60       # seconds the gas valve stays open before it shuts by itself


class Machine(Runner):
    """One connection. `hold` keeps the status reader, the head moves and the photos from talking over each other."""

    def __init__(self, conf, practice_port, record=lambda *a: None):
        super().__init__()
        self.conf, self.practice_port, self.record = Path(conf), practice_port, record
        self.ip = self._saved()
        self.c, self.hold, self.wanted, self.busy = None, threading.RLock(), False, ""
        self.now, self.job, self.photos, self.calibrations, self.give_up, self.shot = {}, None, {}, 0, False, None
        self.gas_mark = None if self.pretend or not self.conf.name else self.conf.with_name("gas-open")     # there while the valve is open
        self.gas = 1.0 if self.gas_mark and self.gas_mark.exists() else 0.0     # when the valve shuts by itself. 0: it's shut. SheetCut was killed with it open: shut it at the first reading
        self.cal_file = self.conf.with_name("calibrated-at.json") if self.conf.name else None
        self.cal_at = self._cal_kept()      # where the height sensor was last calibrated on this sheet, [x, y], for the mark on the bed picture
        self.link, self.again, self.let_go = "", 0.0, False         # link: "" | "trying" | "waiting", to connect

    # ---- the address
    def _saved(self):
        try:
            return address(json.loads(self.conf.read_text(encoding="utf8"))["ip"])
        except (OSError, ValueError, KeyError, TypeError, g.JobError):
            return ""

    def _cal_kept(self):
        try:
            x, y = json.loads(self.cal_file.read_text(encoding="utf8"))
            return [float(x), float(y)]
        except (AttributeError, OSError, ValueError, TypeError):
            return None

    def cal_mark(self, at):
        """at: [x, y], or None when another sheet goes on the bed."""
        self.cal_at = at
        if self.cal_file and not self.pretend:
            try:
                self.cal_file.parent.mkdir(exist_ok=True)
                save(self.cal_file, json.dumps(at))
            except OSError:
                pass                        # only the mark is lost, at the next start

    def _remember(self):
        self.conf.parent.mkdir(exist_ok=True)
        save(self.conf, json.dumps(dict(ip=self.ip)))

    @property
    def pretend(self):
        return self.ip.startswith("127.")

    def open(self):
        c = Head(self.ip, self.practice_port if self.pretend else PORT)
        self.now.update(firmware=c.firmware, lid=c.lid)
        if self.conf.name and not self.pretend:
            c.trace = self.conf.with_name("cutter-messages.log")
        return c

    def connect(self, ip):
        with self.hold:
            if self.state in BUSY:
                raise g.JobError("a job is on the cutter; cancel it or let it finish first")
            self.ip = address(ip)
            self.disconnect()
            try:
                self.c = self.open()
            except OSError:
                raise g.JobError(f"nothing answered at {self.ip}. Is the cutter on, and on this network?") from None
            try:
                self._read()
            except (OSError, g.JobError):       # just turned on, it answers before it's ready: let go, so it's tried again
                self.c.close()
                self.c, self.now = None, {}
                raise g.JobError("the cutter isn't ready yet. Try again in a moment") from None
            self.wanted = True
            self._remember()
            self.state = "idle"
            self.say("Connected" + (" to the practice cutter" if self.pretend else ""))
        threading.Thread(target=self._watch, args=(self.c,), daemon=True).start()

    def keep_on(self):
        """Called every second while Machine control is on this cutter: connects, and tries again 10 seconds after a failure."""
        if self.c is not None or self.state in BUSY or self.let_go or not self.ip:
            self.link = ""
        elif time.time() >= self.again:
            self.link = "trying"
            try:
                self.connect(self.ip)
                self.link = ""
            except (OSError, g.JobError):
                self.link, self.again = "waiting", time.time() + 10

    def disconnect(self):
        with self.hold:
            if self.state in BUSY:
                raise g.JobError("a job is on the cutter; cancel it or let it finish first")
            self.wanted = False
            if self.c and self.gas:
                try:
                    self._gas(self.c, False)
                except (OSError, g.JobError):
                    pass                    # still marked as open, so it's shut at the next connection
            c, self.c, self.now = self.c, None, {}
            c and c.close()

    def _watch(self, c):
        """Reads the status every second and a half while nothing else is going on."""
        while self.c is c:
            if self.state not in BUSY and self.hold.acquire(timeout=0.2):
                try:
                    if self.c is c:
                        self._read()
                except (OSError, g.JobError) as e:
                    c.close()
                    self.c, self.now = None, {}
                    self.say("Lost the connection" if isinstance(e, OSError) else f"Disconnected: {e}")
                finally:
                    self.hold.release()
            time.sleep(1.5)

    def _read(self):
        if self.gas and time.time() >= self.gas:
            self._gas(self.c, False)
        mode, alarms = self.c.status()
        self.saw(self.c, mode, alarms)
        self.now["head"] = self.c.where()
        info = self.c.ask("GET", "/v1/device/machineInfo")
        self.now["calibrated"] = info.get("is_cap_calibration")      # the height sensor
        self.now["drawer"] = {True: "closed", False: "open"}.get(info.get("drawer_is_off"))      # under the bed. "off" is shut

    def saw(self, c, mode, alarms):
        if self.state == "ready" and c.pressed and time.time() - c.pressed > 3:
            c.pressed = 0
            self.say("The button was pressed, but the cutter didn't start and gave no reason. Look at the drawer and the lid")
        self.now.update(mode=mode.get("mode"), sub=mode.get("subMode"), psi=c.psi and round(c.psi, 1), lid=c.lid, seen=time.time(),
                        alarm=str(alarms[0].get("type") if isinstance(alarms, list) and isinstance(alarms[0], dict) else alarms)[:80] if alarms and alarms != "[]" else "")
        if self.job and self.started:
            self.job.setdefault("began", time.time())
            t, self.job["seen"] = self.job.get("seen", time.time()), time.time()
            if self.paused:
                self.job["held"] = self.job.get("held", 0) + time.time() - t
            if c.psi:
                self.job["psi"] = [min(self.job["psi"][0], c.psi), max(self.job["psi"][1], c.psi)] if self.job.get("psi") else [c.psi, c.psi]

    def info(self):
        j, c = self.job or {}, self.c
        if c and getattr(c, "at", None) and self.now:
            self.now["head"] = c.at         # it's read all the way through a move
        return dict(ip=self.ip, pretend=self.pretend, connected=self.c is not None or self.state in BUSY, state=self.state, busy=self.busy, no=self.no, log=self.log[-12:],
                    now=self.now, resting=self.now.get("mode") in RESTING, firmware_ok=self.now.get("firmware") in (None, FIRMWARE), firmware=FIRMWARE, step=STEP,
                    paused=self.paused if self.state == "cutting" else "", gas=round(max(0.0, self.gas - time.time())) if self.gas else None, link=self.link, retry=round(max(0.0, self.again - time.time()), 1), calibrations=self.calibrations, cal_at=self.cal_at, shot=self.shot,
                    job=dict(name=j.get("name"), seconds=j.get("seconds"), at=round(time.time() - j["began"] - j.get("held", 0), 1) if "began" in j and self.state in BUSY else None))

    # ---- one thing at a time, and never during a job
    def _alone(self, what, f):
        if not self.hold.acquire(timeout=3):
            raise g.JobError("the cutter is still doing the last thing you asked for")
        try:
            if self.state in BUSY:
                raise g.JobError("a job is on the cutter")
            if self.c is None:
                raise g.JobError("connect to the cutter first")
            self.busy = what
            try:
                if self.gas and what not in ("gas", "Looking"):
                    self._gas(self.c, False)
                return f(self.c)
            except OSError:
                self.c.close()
                self.c, self.now = None, {}
                raise g.JobError("the connection to the cutter dropped") from None
        finally:
            self.busy = ""
            self.hold.release()

    def _gas(self, c, on):
        if on:                              # marked first, so a lost connection or a crash can't leave it open for good
            self.gas = time.time() + GAS_TIME
            self.gas_mark and self.gas_mark.touch()
        try:
            c.gas(on)
        except g.JobError:
            if on:
                self.gas = time.time()      # it may have opened all the same: shut it at the next reading
            raise
        if not on:
            self.gas = 0.0
            self.gas_mark and self.gas_mark.unlink(missing_ok=True)
        self.say("Gas valve open" if on else "Gas valve closed")

    def valve(self, on):
        """Opens the gas valve for a minute, to set the regulator while the gas flows. Anything else the cutter is asked to do shuts it first."""
        if on is True and not self.pretend and studio_open():
            raise g.JobError("xTool Studio is open on this PC. Close it first")
        self._alone("gas", lambda c: self._gas(c, on is True))

    def move(self, q):
        """One step, park, home, or straight to a spot. The lid, alarms and whether the cutter is busy are checked before every part of it."""
        if q.get("home") == "cancel":
            self.give_up = True
            return {}
        if q.get("park"):
            at = self._alone("moving", lambda c: c.park())
        elif q.get("home"):
            if not self.pretend and studio_open():
                raise g.JobError("xTool Studio is open on this PC. Close it first")
            self.give_up = False
            at = self._alone("loading", lambda c: c.home(lambda: self.give_up, lambda t: setattr(self, "busy", t)))
            if at is None:
                raise g.JobError("not homed: the button on the machine wasn't pressed")
        elif "calibrate" in q:          # the height sensor, at a spot over solid metal
            x, y = q["calibrate"]
            if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in (x, y)):
                raise g.JobError("where to?")
            if not self.pretend and studio_open():
                raise g.JobError("xTool Studio is open on this PC. Close it first")

            def work(c):
                result = c.calibrate(x, y, lambda t: setattr(self, "busy", t))
                return c.where(), result
            at, result = self._alone("Moving to the calibration spot", work)
            self.now["calibrated"] = True
            self.calibrations += 1
            self.cal_mark([x, y])
            self.say(f"Height sensor calibrated at X {x:g}, Y {y:g}, result {result}")
        elif "frame" in q:              # round the job's edges with the laser off, head up
            a, b, c2, d = (planned(v) for v in q["frame"])
            self.give_up = False

            def round_it(c):
                for x, y in ((a, b), (c2, b), (c2, d), (a, d), (a, b)):
                    if self.give_up:
                        break
                    at = c.go(x, y, PARK)
                return at if not self.give_up else c.where()
            at = self._alone("moving round the job", round_it)
        elif "to" in q:                 # where a close-up was aimed
            x, y = q["to"]
            if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in (x, y)):
                raise g.JobError("where to?")
            at = self._alone("moving", lambda c: c.go(x, y, PARK))
        else:
            mm = q["mm"]
            if not isinstance(mm, (int, float)) or isinstance(mm, bool):
                raise g.JobError("how far?")
            at = self._alone("moving", lambda c: c.step(q["axis"], mm))
        self.now["head"] = at
        return dict(head=at)

    def snapshot(self, park):
        def work(c):
            stills = c.bed_snapshot(park, lambda t: setattr(self, "busy", t))
            self.now["head"] = c.where()
            return stills, self._calibration(c, "main")
        stills, calib = self._alone("Taking a snapshot", work)
        self.shot = self._keep(stills, calib, None)        # the PC and the phone both pick it up
        return self.shot

    def look(self, cam):
        """One still for the live view. Moves nothing and leaves the lights alone."""
        if cam not in ("main", "deep"):
            raise g.JobError("unknown camera")

        def work(c):
            still, at = c.snap(cam)
            return still, at, self._calibration(c, cam)
        still, at, calib = self._alone("Looking", work)
        self.now["head"] = at
        return self._keep([still], calib, at)

    def _keep(self, stills, calib, head):
        """The page fetches the photos one by one and flattens them itself."""
        key = str(time.time_ns())
        self.photos = dict([*list(self.photos.items())[-2:], (key, stills)])
        return dict(key=key, count=len(stills), calib=calib, head=head)

    def photo(self, key, n):
        try:
            return self.photos[key][n]
        except (KeyError, IndexError):
            raise g.JobError("that photo is gone; take another") from None

    def _calibration(self, c, cam):
        if not hasattr(c, "calib"):
            c.calib = {}
        if cam not in c.calib:
            try:
                c.calib[cam] = json.loads(c.calibration(cam))
                float(c.calib[cam]["h11"])
            except (ValueError, KeyError, TypeError):
                raise g.JobError("the cutter's camera calibration couldn't be read") from None
            if cam == "main" and not self.pretend:
                try:
                    c.calib[cam] = corrected(c.calib[cam], json.loads(self.conf.with_name("camera.json").read_text(encoding="utf8")))
                except FileNotFoundError:
                    pass
                except (OSError, ValueError, KeyError, TypeError) as e:
                    self.say(f"The bed photo wasn't corrected: jobs/camera.json couldn't be used ({e})")
        return c.calib[cam]

    # ---- a job
    def load_job(self, data, psi, about, other_firmware=False):
        if self.now.get("firmware") != FIRMWARE and other_firmware is not True:
            raise g.JobError(f"the cutter's software is {self.now.get('firmware') or 'unknown'}, and this was only tried on {FIRMWARE}")
        if not self.pretend and studio_open():
            raise g.JobError("xTool Studio is open on this PC. Close it first")

        def begin(c):
            self.saw(c, *c.status())
            if self.now.get("lid") != "closed":
                raise g.JobError("the lid is open" if self.now.get("lid") == "open" else "the cutter didn't say whether its lid is closed")
            info = c.ask("GET", "/v1/device/machineInfo")
            if info.get("drawer_is_off") is False:      # "off" is shut. With it open the cutter takes the job, then ignores its button without a word
                raise g.JobError("the drawer under the bed is open. Push it all the way in")
            if info.get("is_cap_calibration") is False:
                raise g.JobError("the height sensor isn't calibrated. Press Calibrate, left of the play button, then load the job again")
            g.check(data)
            self.job = dict(about)
            c.close()                       # the job has its own connection
            self.c = None
            self.load(data, psi)
        self._alone("loading", begin)

    def short(self, c):
        j = self.job or {}
        early = bool(j.get("seconds")) and time.time() - j.get("began", time.time()) < j["seconds"] / 2
        if not early:
            return None
        try:
            ready = c.ask("GET", "/v1/device/machineInfo").get("is_cap_calibration")
        except (OSError, g.JobError):
            ready = None
        if ready is False:
            j["uncut"] = True               # it stops at the first cut, before the laser comes on
            return "Nothing was cut. The cutter stopped with an error, because the height sensor isn't calibrated"
        return None if self.pretend else "The cutter stopped early, with an error. Look at the sheet"      # the pretend one runs faster than life

    def over(self, result, started):
        j, self.job = self.job, None
        if j and started and not j.get("uncut"):
            try:
                self.record(j, result if result in ("finished", "stopped", "cancelled") else "unknown", self.pretend)
            except (OSError, g.JobError) as e:
                self.say(f"The cut couldn't be written down: {e}")

    def done_with(self, c):
        """Back to just watching."""
        if not self.wanted:
            return c.close()
        with self.hold:
            try:
                c.status()
                self.c = c
            except (OSError, g.JobError):
                c.close()
                try:
                    self.c = self.open()
                except (OSError, g.JobError):
                    self.now = {}
                    return self.say("Not connected any more")
        threading.Thread(target=self._watch, args=(self.c,), daemon=True).start()

    def clear(self):
        """File > New: whatever only waits for the button is taken off, ours or one left on the cutter. A cut that's under way is left alone."""
        self.give_up = True                 # a home that's waiting for the button
        if self.state in ("checking", "loading", "ready") and not self.started:
            self.say("New: the waiting job comes off")
            self.cancel()
        end = time.time() + 25
        while (self.state in BUSY and not self.started or self.busy in ("loading", "press the blue button") or self.wanted and self.c is None and not (self.state in BUSY and self.started)) and time.time() < end:
            time.sleep(0.1)

        def left_over(c):
            mode, _ = c.status()
            if mode.get("mode") == "Work" and mode.get("subMode") == "workReady":
                c.cancel()
                self.say("A job left waiting on the cutter was taken off")
            self.saw(c, *c.status())
        self._alone("taking the waiting job off", left_over)

    def leave(self):
        """SheetCut is closing. A job that is only waiting for the button is taken off again, and a cut that's under way goes on the map now."""
        self.give_up = True                 # a home that's waiting for the button
        if self.hold.acquire(timeout=25):
            self.hold.release()
        if self.gas and self.c is not None:
            try:
                self.valve(False)
            except g.JobError:
                pass
        if self.state in BUSY and not self.started:
            self.cancel()
            end = time.time() + 25
            while self.state in BUSY and time.time() < end:
                time.sleep(0.1)
        if self.state in BUSY and self.started:
            self.over("unknown", True)
