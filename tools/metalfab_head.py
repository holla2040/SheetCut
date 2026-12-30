"""Move the MetalFab's head with the laser off, set its lights and take stills. It can't load a job or start a cut.

    python metalfab_head.py <ip> where
    python metalfab_head.py <ip> step X|Y MM        one move of up to 50 mm; do this first, with someone at the machine
    python metalfab_head.py <ip> park               head up, then to the back, as Studio does before a snapshot

Every move raises the head first, needs a resting machine, a closed lid and no alarm, and is checked afterwards.
The requests were copied from Studio's log on 2026-12-26. Tried on the machine on 2026-12-28.
"""
import json
import sys
import time

from metalfab_gcode import BED, JobError
from metalfab_load import RESTING, Cutter
from metalfab_read import Link, redact
from metalfab_snap import download

FIRMWARE = "40.70.014.00.ht2"       # the only version any of this was tried on
SLOW, PARK = 1500, 3000             # mm/min; Studio itself uses 9600
STEP = 50.0
PARAM = "/v1/peripheral/param"
HOMES = ({"action": "go_home_z", "waitTime": 0}, {"action": "go_home", "waitTime": 0})      # as Studio sends them, head up first
CALIBRATE = {"type": "calibration"}, {"action": "start"}       # the height sensor, as Studio sends it. This "start" can't start a job: jobs start at /v1/processing
GAS = "/v1/weld"                    # opens and shuts the gas valve, as in Studio's log of 2026-12-29
SHOTS = {"main": "global_calib.json", "deep": "local_calib.json"}


def fine(method, url, params, data):
    """The only requests this file adds to the loader's list, down to every value."""
    n = lambda v, lo, hi: isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
    what = (method, url)
    if what == ("GET", "/v1/device/machineInfo"):
        return not params and not data
    if what == ("GET", "/v1/camera/snap"):
        return params in ({"name": "main"}, {"name": "deep"}) and not data
    if what == ("POST", "/v1/camera/exposure"):
        return params == {"stream": "0"} and data == {"value": 0}
    if what == ("PUT", "/v1/filetransfer/download"):
        name = str(data.get("filename"))
        return data.get("filetype") == 5 and name.startswith("/tmp/") and ".." not in name or data.get("filetype") == 3 and name in SHOTS.values()
    if what == ("PUT", GAS):
        return not params and data in ({"type": "set_weld_gas", "gas": 0}, {"type": "set_weld_gas", "gas": 1})
    if what == ("GET", PARAM):
        return params == {"type": "laser_head"} and data == {"action": "get_coord"}
    if what == ("PUT", PARAM) and params == {"type": "fill_light"}:
        return set(data) == {"action", "idx", "value"} and data["action"] == "set_bri" and data["idx"] in (2, 3) and n(data["value"], 0, 255)
    if what == ("PUT", PARAM) and (params, data) == CALIBRATE:
        return True
    if what == ("PUT", PARAM) and params == {"type": "laser_head"} and data in HOMES:
        return True
    if what == ("PUT", PARAM) and params == {"type": "laser_head"}:
        where = {k: v for k, v in data.items() if k in "xyz"}
        return (data.get("action") == "go_to" and set(data) - set(where) == {"action", "f", "waitTime"} and n(data["f"], 60, PARK) and data["waitTime"] == 30000
                and (where == {"z": 0} or where and "z" not in where and all(n(v, 0, BED) for v in where.values())))
    return False


class Head(Cutter):
    trace, told = None, ""      # trace: a file that everything the cutter says by itself is added to, for when it won't start

    def __init__(self, ip, port=28900):
        self.pressed = 0            # when the button on the machine was last pressed
        self.lid, self.at, self.arrived, self.homed = None, None, set(), set()
        super().__init__(ip, port)
        info = self.ask("GET", "/v1/device/machineInfo")
        self.firmware = str((info.get("firmware") or {}).get("package_version") or "unknown")[:40]
        if isinstance(info.get("gap_is_open"), bool):
            self.lid = "open" if info["gap_is_open"] else "closed"

    def ask(self, method, url, params=None, data=None, timeout=15):
        if not fine(method, url, params or {}, data or {}):
            return super().ask(method, url, params, data, timeout)
        r = self.link.request(method, url, params, data, timeout)
        self._sort_pushes()
        if r.get("code") != 0:
            raise JobError(f"the cutter answered {str(r.get('code') or r.get('error'))[:60]} to {url}")
        return r.get("data") or {}

    def note(self, what):
        if self.trace:
            try:
                with open(self.trace, "a", encoding="utf8") as f:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {json.dumps(redact(what), ensure_ascii=False)[:1500]}\n")
            except OSError:
                pass

    def status(self):
        mode, alarms = super().status()
        now = json.dumps([mode, alarms])
        if now != self.told:
            self.told = now
            self.note(dict(status=mode, alarms=alarms))
        return mode, alarms

    def _sort_pushes(self):
        for p in self.link.pushes:
            if not (isinstance(p.get("data"), dict) and p["data"].get("type") == "AIR_PRESSURE"):
                self.note(p)
        super()._sort_pushes()
        for _, d in self.events:
            if d.get("module") == "GAP" and d.get("type") in ("OPEN", "CLOSE"):
                self.lid = "open" if d["type"] == "OPEN" else "closed"
            elif d.get("module") == "BUTTON":
                self.pressed = time.time()
            elif d.get("module") == "CONTROLLER" and d.get("type") == "GO_TO":
                self.arrived.add(str(d.get("info")))
            elif d.get("module") == "CONTROLLER" and d.get("type") == "AXIS_HOME_FINISHED":
                self.homed.add(str(d.get("info")))
        self.events = [e for e in self.events if e[1].get("module") not in ("GAP", "BUTTON", "CONTROLLER", "LASER_HEAD")]

    # ---- moving
    def where(self):
        at = self.ask("GET", PARAM, {"type": "laser_head"}, {"action": "get_coord"})
        try:
            self.at = {k: round(float(at[k]), 3) for k in "xyz"}
            return dict(self.at)
        except (KeyError, TypeError, ValueError):
            raise JobError("the cutter didn't say where its head is") from None

    def resting(self):
        mode, alarms = self.status()
        if mode.get("mode") not in RESTING:
            raise JobError("the cutter is busy, so the head wasn't moved")
        if alarms and alarms != "[]":
            raise JobError("the cutter has an alarm, so the head wasn't moved")
        if self.lid != "closed":
            raise JobError("the lid is open, so the head wasn't moved" if self.lid else "the cutter didn't say whether its lid is closed, so the head wasn't moved")

    def _go(self, axes, f, to):
        self.resting()              # again before each part of a move
        self.arrived.discard(axes)
        self.ask("PUT", PARAM, {"type": "laser_head"}, {"action": "go_to", "f": f, "waitTime": 30000, **to}, 45)
        end = time.time() + 40
        while time.time() < end:
            at = self.where()       # reading also collects the "arrived" message
            if axes in self.arrived:
                if all(abs(self.where()[k] - v) <= 0.5 for k, v in to.items()):
                    return at
                raise JobError("the head stopped somewhere else. Look at the machine before moving it again")
            time.sleep(0.1)
        raise JobError("the cutter never said the move finished. Look at the machine before moving it again")

    def go(self, x=None, y=None, f=SLOW):
        to = {k: round(float(v), 3) for k, v in (("x", x), ("y", y)) if v is not None}
        if not to or not all(0 <= v <= BED for v in to.values()):
            raise JobError("that's off the bed")
        self._go("z", f, {"z": 0})          # Z 0 is up
        self._go("xy", f, to)
        return self.where()

    def step(self, axis, mm):
        """One small move from where it is now."""
        if axis not in ("x", "y") or not 0 < abs(mm) <= STEP:
            raise JobError(f"a step is up to {STEP:g} mm, across or back and forward")
        at = self.where()[axis] + mm
        if not -0.5 <= at <= BED + 0.5:
            raise JobError("that would run into the end of the bed")
        return self.go(**{axis: min(max(at, 0.0), BED)})

    def button(self, given_up, tell):
        """Loads a job that does nothing, laser off, so the button on the machine lights up and has to be pressed. -> was it?

        Its only move is a G0 to where the head already is. There's no laser, height or gas command in it."""
        at = self.where()
        data = "G90\nG0 F3000\nG0 X{:.4f} Y{:.4f} F3000\n".format(*(min(max(at[k], 0.0), BED) for k in "xy")).encode("ascii")
        if self.files:
            self.files.s.close()
        started = False
        try:
            self.load(data)
            tell("press the blue button")
            end = time.time() + 600
            while True:
                mode, _ = self.status()
                for e in self.job_events():
                    started = started or e == "WORK_STARTED"
                    if e in ("WORK_STOPED", "EMERGENCY_STOP"):
                        self.loaded = False
                        raise JobError("stopped at the machine, so the head wasn't homed")
                if mode.get("mode") in RESTING:
                    self.loaded = False
                    return started
                if not started and (given_up() or time.time() > end):
                    self.cancel()
                    return False
                time.sleep(0.2)
        except BaseException:
            if self.loaded:
                self.cancel()
            raise
        finally:
            if self.files:
                self.files.s.close()
            self.files = None

    def home(self, given_up=lambda: False, tell=lambda t: None):
        """Homes once the button on the machine is pressed, so someone is standing there. -> where it is, or None if it wasn't pressed

        The head goes up first, then to its home in X and Y. The cutter picks the speed and the way there."""
        self.resting()
        if not self.button(given_up, tell):
            return None
        tell("homing")
        for what, z in zip(HOMES, (True, False)):
            self.resting()
            self.homed.clear()
            self.ask("PUT", PARAM, {"type": "laser_head"}, dict(what))
            end, last, still = time.time() + 90, None, 0
            while still < 3:                    # it says "finished", perhaps once for each of X and Y, so wait until it also stands still
                if time.time() > end:
                    raise JobError("the cutter never said it was home. Look at the machine before moving it again")
                time.sleep(0.2)
                _, alarms = self.status()
                if alarms and alarms != "[]":
                    raise JobError("the cutter has an alarm, so it didn't finish going home. Look at the machine")
                at = self.where()
                still = still + 1 if last and all(abs(at[k] - last[k]) < 0.05 for k in "xyz") and any((i == "z") == z for i in self.homed) else 0
                last = at
        return self.where()

    def park(self):
        return self.go(y=0, f=PARK)

    def calibrate(self, x, y, tell=lambda t: None):
        """Goes to a spot over solid metal and calibrates the height sensor there. The nozzle comes down to the sheet. -> the cutter's result

        If it fails the head is left where it is, for someone to look at."""
        tell("Moving to the calibration spot")
        self.go(x, y, PARK)
        self.resting()
        self.events = []
        tell("Calibrating the height sensor")
        self.ask("PUT", PARAM, *map(dict, CALIBRATE))
        end, result = time.time() + 60, None
        while result is None:
            if time.time() > end:
                raise JobError("the cutter never said the calibration finished. Look at the machine before moving the head")
            time.sleep(0.2)
            _, alarms = self.status()
            events, self.events = self.events, []
            for _, d in events:
                if d.get("module") == "CAP_CALIBRATION" and d.get("type") == "PROGRESS":
                    tell(f"Calibrating the height sensor, {str(d.get('info'))[:3]}%")
                elif d.get("module") == "CAP_CALIBRATION" and d.get("type") == "RESULT":
                    result = d.get("info")
            if result is None and alarms and alarms != "[]":
                raise JobError("the cutter has an alarm, so the height sensor isn't calibrated. Look at the machine before moving the head")
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except ValueError:
                pass
        if not isinstance(result, dict) or result.get("type") != "success":
            raise JobError(f"the height sensor calibration failed ({str(result)[:80]}). Look at the machine before moving the head")
        while self.status()[0].get("mode") not in RESTING and time.time() < end:
            time.sleep(0.2)
        self._go("z", SLOW, {"z": 0})
        return str(result.get("result"))[:20]

    def gas(self, on):
        """The gas valve, to set the regulator while it flows. Shutting it is never refused."""
        if on:
            mode, alarms = self.status()
            if mode.get("mode") not in RESTING:
                raise JobError("the cutter is busy, so the gas valve wasn't opened")
            if alarms and alarms != "[]":
                raise JobError("the cutter has an alarm, so the gas valve wasn't opened")
        self.ask("PUT", GAS, {}, {"type": "set_weld_gas", "gas": 1 if on else 0})

    # ---- looking
    def _light(self, idx, value):
        self.ask("PUT", PARAM, {"type": "fill_light"}, {"action": "set_bri", "idx": idx, "value": value})

    def fetch(self, name, kind=5):
        """A file from the cutter. It hangs up on a file connection that has been idle, so an old one isn't reused, and a failed try gets a fresh one."""
        info = lambda link, method, url, params=None, data=None, timeout=15: self.ask(method, url, params, data, timeout)
        for left in (2, 1, 0):
            try:
                if self.files and time.time() - getattr(self.files, "used", 0) > 5:
                    self.files.s.close()
                    self.files = None
                if self.files is None:
                    self.files = Link(self.ip, self.port, "file_stream", self.link.ident)
                got = download(self.link, self.files, name, filetype=kind, ask=info)
                self.files.used = time.time()
                return got
            except (RuntimeError, OSError, KeyError, ValueError) as e:
                if self.files:
                    self.files.s.close()
                self.files = None
                if not left:
                    raise JobError(f"the photo didn't arrive: {e}") from None
                time.sleep(0.5)

    def snap(self, cam="main"):
        """One still, with everything as it is. The head must be resting, but nothing is moved."""
        mode, _ = self.status()
        if mode.get("mode") not in RESTING:
            raise JobError("the cutter is busy, so no photo was taken")
        at = self.where()
        return self.fetch(self.ask("GET", "/v1/camera/snap", {"name": cam}, {}, 60)["filename"]), at

    def bed_snapshot(self, park=True, tell=lambda t: None, pause=time.sleep):
        """Two stills of the bed under different lights, the way Studio takes them. -> [jpeg, jpeg]"""
        self.resting() if park else None
        if park:
            tell("Moving the head to the back")
            self.park()
        tell("Taking two photos")
        self._light(2, 0)
        try:
            self.ask("POST", "/v1/camera/exposure", {"stream": "0"}, {"value": 0})
            pause(1)
            self._light(3, 255)
            pause(0.2)
            one, _ = self.snap()
            self._light(2, 255)
            self._light(3, 0)
            pause(0.5)
            two, _ = self.snap()
        finally:
            self._light(2, 255)
            self._light(3, 255)
        return [one, two]

    def calibration(self, cam="main"):
        return self.fetch(SHOTS[cam], 3)


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[1] not in ("where", "step", "park") or (a[1] == "step" and len(a) != 4):
        sys.exit(__doc__)
    h = Head(a[0])
    print(f"firmware {h.firmware}" + ("" if h.firmware == FIRMWARE else f": NOT THE ONE THIS WAS WRITTEN FOR ({FIRMWARE})"))
    print("lid", h.lid, "head", h.where())
    if a[1] != "where":
        input("The bed is clear and someone is at the machine? Press Enter to move, Ctrl+C to stop. ")
        print("head", h.step(a[2].lower(), float(a[3])) if a[1] == "step" else h.park())


if __name__ == "__main__":
    try:
        main()
    except (JobError, OSError, ValueError) as e:
        sys.exit(f"STOPPED: {e}")
    except KeyboardInterrupt:
        sys.exit("Nothing was moved.")
