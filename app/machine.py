"""The real cutter, from the app: status, head moves, photos and loading a job.

The only part of the app that can reach it. It has no way to start a cut: only the button on the machine does that.
server.py answers these requests only on the computer that runs SheetCut, and assistants (MCP) get none of them.

Given the address 127.0.0.1 it talks to the practice cutter instead, to try all of this without the machine.
"""
import ipaddress
import json
import threading
import time
from pathlib import Path

import metalfab_gcode as g
from metalfab_head import FIRMWARE, STEP, Head
from metalfab_load import KPA_TO_PSI, RESTING  # noqa: F401
from runner import BUSY, Runner

PORT = 28900
TICKS = ("focus", "nozzle", "sheet", "lid", "studio")      # what the app can't see, ticked by hand for every load


def address(text):
    """A cutter is on this network, so nothing else is accepted."""
    try:
        ip = ipaddress.IPv4Address(str(text).strip())
    except ValueError:
        raise g.JobError("type the cutter's address as four numbers, as shown in xTool Studio") from None
    if not ip.is_private or ip.is_unspecified or ip.is_multicast or ip.is_link_local:
        raise g.JobError("that address isn't on your own network")
    return str(ip)


class Machine(Runner):
    """One connection. `hold` keeps the status reader, the head moves and the photos from talking over each other."""

    def __init__(self, conf, practice_port, record=lambda *a: None):
        super().__init__()
        self.conf, self.practice_port, self.record = Path(conf), practice_port, record
        self.ip = self._saved()
        self.c, self.hold, self.wanted, self.busy = None, threading.RLock(), False, ""
        self.now, self.job, self.photos = {}, None, {}

    # ---- the address
    def _saved(self):
        try:
            return address(json.loads(self.conf.read_text(encoding="utf8"))["ip"])
        except (OSError, ValueError, KeyError, TypeError, g.JobError):
            return ""

    @property
    def pretend(self):
        return self.ip.startswith("127.")

    def open(self):
        c = Head(self.ip, self.practice_port if self.pretend else PORT)
        self.now.update(firmware=c.firmware, lid=c.lid)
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
            self.wanted = True
            self.conf.parent.mkdir(exist_ok=True)
            tmp = self.conf.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(ip=self.ip)), encoding="utf8")
            tmp.replace(self.conf)
            self.state = "idle"
            self.say("Connected" + (" to the practice cutter" if self.pretend else ""))
            self._read()
        threading.Thread(target=self._watch, args=(self.c,), daemon=True).start()

    def disconnect(self):
        with self.hold:
            if self.state in BUSY:
                raise g.JobError("a job is on the cutter; cancel it or let it finish first")
            self.wanted = False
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
        mode, alarms = self.c.status()
        self.saw(self.c, mode, alarms)
        self.now["head"] = self.c.where()

    def saw(self, c, mode, alarms):
        self.now.update(mode=mode.get("mode"), sub=mode.get("subMode"), psi=c.psi and round(c.psi, 1), lid=c.lid, seen=time.time(),
                        alarm=str(alarms[0].get("type") if isinstance(alarms, list) and isinstance(alarms[0], dict) else alarms)[:80] if alarms and alarms != "[]" else "")
        if self.job and self.started:
            self.job.setdefault("began", time.time())
            if c.psi:
                self.job["psi"] = [min(self.job["psi"][0], c.psi), max(self.job["psi"][1], c.psi)] if self.job.get("psi") else [c.psi, c.psi]

    def info(self):
        j = self.job or {}
        return dict(ip=self.ip, pretend=self.pretend, connected=self.c is not None or self.state in BUSY, state=self.state, busy=self.busy, no=self.no, log=self.log[-12:],
                    now=self.now, resting=self.now.get("mode") in RESTING, firmware_ok=self.now.get("firmware") in (None, FIRMWARE), firmware=FIRMWARE, step=STEP,
                    job=dict(name=j.get("name"), seconds=j.get("seconds"), at=round(time.time() - j["began"], 1) if "began" in j and self.state in BUSY else None))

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
                return f(self.c)
            except OSError:
                self.c.close()
                self.c, self.now = None, {}
                raise g.JobError("the connection to the cutter dropped") from None
        finally:
            self.busy = ""
            self.hold.release()

    def move(self, q):
        """The page sends clear=true only while its "I'm at the machine" box is ticked."""
        if q.get("clear") is not True:
            raise g.JobError("tick the box first: someone has to be at the machine, with the bed clear")
        if q.get("park"):
            at = self._alone("moving", lambda c: c.park())
        else:
            mm = q["mm"]
            if not isinstance(mm, (int, float)) or isinstance(mm, bool):
                raise g.JobError("how far?")
            at = self._alone("moving", lambda c: c.step(q["axis"], mm))
        self.now["head"] = at
        return dict(head=at)

    def snapshot(self, park, clear):
        if park and clear is not True:
            raise g.JobError("tick the box first: someone has to be at the machine, with the bed clear")

        def work(c):
            stills = c.bed_snapshot(park, lambda t: setattr(self, "busy", t))
            self.now["head"] = c.where()
            return stills, self._calibration(c, "main")
        stills, calib = self._alone("Taking a snapshot", work)
        return self._keep(stills, calib, None)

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
        return c.calib[cam]

    # ---- a job
    def load_job(self, data, psi, about, ticks):
        need = [*TICKS, *(["firmware"] if self.now.get("firmware") != FIRMWARE else []), *(["notes"] if about.get("warnings") else [])]
        if any(ticks.get(k) is not True for k in need):
            raise g.JobError("tick everything on the list first")

        def begin(c):
            self.saw(c, *c.status())
            if self.now.get("lid") == "open":
                raise g.JobError("the lid is open")
            g.check(data)
            self.job = dict(about)
            c.close()                       # the job has its own connection
            self.c = None
            self.load(data, psi)
        self._alone("loading", begin)

    def over(self, result, started):
        j, self.job = self.job, None
        if j and started:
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

    def leave(self):
        """SheetCut is closing. A job that is only waiting for the button is taken off again, and a cut that's under way goes on the map now."""
        if self.state in BUSY and not self.started:
            self.cancel()
            end = time.time() + 25
            while self.state in BUSY and time.time() < end:
                time.sleep(0.1)
        if self.state in BUSY and self.started:
            self.over("unknown", True)
