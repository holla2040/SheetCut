"""Load finished G-code into a MetalFab CNC cutter (HJ003). It has no start command:
cutting only begins when someone presses the button on the machine.

    python metalfab_load.py <ip> job.gcode.txt --test            load, check it is ready, cancel
    python metalfab_load.py <ip> job.gcode.txt --cut --psi 87    load, wait for the button, watch the cut

Ctrl+C asks the cutter to cancel. That goes over the network, so it is NOT an emergency stop:
use the stop on the machine if anything looks wrong.
"""
import argparse
import hashlib
import json
import re
import sys
import time
import uuid
from pathlib import Path

from metalfab_gcode import JobError, check
from metalfab_read import Link, crc16, redact
from metalfab_snap import LOGIN, file_frames

ALLOWED = {("GET", "/v1/user/parity"), ("GET", "/v1/device/runtime-infos"), ("PUT", "/v1/filetransfer/upload"),
           ("PUT", "/v1/filetransfer/finish"), ("PUT", "/v1/processing/upload/config"), ("PUT", "/v1/processing/state")}
RESTING = ("P_IDLE", "P_SLEEP", "P_WORK_DONE")
FINISH = "/v1/filetransfer/finish"
KPA_TO_PSI = 0.1450377
# Studio's nozzle-temperature alarm limits for the 22 ga squares cut on 2026-12-27
# (it uses 80 and 0.8 when the material is marked as carbon or galvanized steel)
ALARM = {"cap_alarm_temp": 65, "cap_alarm_up_temp": 0.6}


class Cutter:
    def __init__(self, ip, port=28900):
        self.ip, self.port, self.files = ip, port, None
        self.link = Link(ip, port)
        self.psi, self.events, self.task, self.loaded = None, [], None, False
        self.link.session = self.ask("GET", "/v1/user/parity", {}, LOGIN).get("sessionToken")

    def close(self):
        for link in (self.link, self.files):
            try:
                link and link.s.close()
            except OSError:
                pass
        self.files = None

    def ask(self, method, url, params=None, data=None, timeout=15):
        sent = json.dumps([params, data]).lower()
        if (method, url) not in ALLOWED or "autostart" in sent or '"start"' in sent:
            raise JobError(f"blocked: {method} {url} is not something this tool may send")
        r = self.link.request(method, url, params, data, timeout)
        self._sort_pushes()
        if r.get("code") != 0:
            raise JobError(f"the cutter answered {json.dumps(redact(r), ensure_ascii=False)[:300]} to {url}")
        return r.get("data") or {}

    def _sort_pushes(self):
        pushes, self.link.pushes = self.link.pushes, []
        for p in pushes:
            d = p.get("data") if isinstance(p.get("data"), dict) else {}
            if p.get("url") == FINISH or (d.get("module"), d.get("type")) != ("WELD_DEVICE", "AIR_PRESSURE"):
                self.events.append((p.get("url"), d))
            else:
                try:
                    self.psi = float(d.get("info")) * KPA_TO_PSI
                except (TypeError, ValueError):
                    pass

    def status(self):
        d = self.ask("GET", "/v1/device/runtime-infos")
        return d.get("curMode") or {}, (d.get("curAlarmInfo") or {}).get("alarm") or []

    def job_events(self):
        """Job steps reported since the last call, such as WORK_STARTED."""
        out = [d.get("type") for _, d in self.events if d.get("module") in ("STATUS_CONTROLLER", "EMERGENCY_STOP")]
        self.events = [e for e in self.events if e[0] == FINISH]
        return out

    def wait_psi(self, seconds=12):
        end = time.time() + seconds
        while self.psi is None and time.time() < end:
            self.status()
            time.sleep(0.5)
        return self.psi

    def upload(self, data, channel=201, timeout=60):
        # kept open until the end, as Studio does
        files = self.files = Link(self.ip, self.port, "file_stream", self.link.ident)
        r = self.ask("PUT", "/v1/filetransfer/upload", {}, {
            "channel": channel, "digestdata": hashlib.md5(data).hexdigest(), "digesttype": 1, "filename": "tmp.gcode",
            "filesize": len(data), "filetype": 1, "packetsize": 1048576})
        size = min(1048576, int(r.get("packetsize") or 1048576))
        end = time.time() + timeout
        try:
            while time.time() < end:
                try:
                    for body in file_frames(files, 0.5, (33, 4)):
                        if body[:1] == b"{":        # a JSON message on the file channel
                            m = json.loads(body)
                            self.events.append((m.get("url") or FINISH, m.get("data") or m))
                        elif body[0] == 1 and body[1] == channel:
                            at, n = int.from_bytes(body[2:7], "big"), int.from_bytes(body[7:10], "big")
                            stop = min(at + n, len(data))
                            while at < stop:
                                part = data[at:min(at + size, stop)]
                                p = b"\x81" + bytes([channel]) + at.to_bytes(5, "big") + part
                                h = b"\xba\xbe" + len(p).to_bytes(3, "big") + bytes([33 | 0x80]) + b"\0\0"
                                files._ws_send(h + crc16(h).to_bytes(2, "big") + p)
                                at += len(part)
                        if self._finished(channel):
                            return
                except TimeoutError:
                    pass
                self.status()                       # also collects messages on the main channel
                if self._finished(channel):
                    return
            raise JobError("the cutter never confirmed the file")
        except BaseException:
            try:
                self.ask("PUT", FINISH, {}, {"channel": channel, "code": -9, "message": "File transfer aborted"})
            except (JobError, OSError):
                pass
            raise

    def _finished(self, channel):
        for e in [e for e in self.events if e[0] == FINISH and e[1].get("channel") == channel]:
            self.events.remove(e)
            if e[1].get("code") != 0:
                raise JobError(f"the cutter rejected the file: {e[1].get('code')} {e[1].get('message')}")
            return True
        return False

    def load(self, data):
        self.upload(data)
        self.job_events()
        self.task = str(uuid.uuid4())
        self.loaded = True                          # from here on, always cancel if something goes wrong
        self.ask("PUT", "/v1/processing/upload/config", {**ALARM, "taskId": self.task},
                 {**ALARM, "fileType": "txt", "gcode": {}, "taskId": self.task})
        end = time.time() + 20
        while time.time() < end:
            mode, _ = self.status()
            if "WORK_STARTED" in self.job_events():
                raise JobError("the cutter started by itself")
            if mode.get("subMode") == "workReady" and mode.get("taskId") == self.task:
                return
            time.sleep(0.3)
        raise JobError("the cutter didn't report the job as ready")

    def pause(self):
        """Stops a cut where it is. Only the button on the machine carries on. Not tried on the real cutter yet."""
        self.ask("PUT", "/v1/processing/state", {"action": "pause"}, {})

    def cancel(self, wait=20):
        self.ask("PUT", "/v1/processing/state", {"action": "stop"}, {})
        end = time.time() + wait
        while time.time() < end:
            mode, _ = self.status()
            if mode.get("mode") in RESTING:
                self.loaded = False
                return
            time.sleep(0.3)
        raise JobError("the cutter didn't confirm the cancel")


def describe(data):
    moves, pierces = check(data)
    cuts = [m for m in moves if m[0] == "cut"]
    if not cuts:
        raise JobError("there is nothing to cut in this file")
    p = [q for m in cuts for q in m[1:3]]
    text = data.decode("ascii")
    print(f"- cuts X {min(q[0] for q in p):.2f} to {max(q[0] for q in p):.2f}, "
          f"Y {min(q[1] for q in p):.2f} to {max(q[1] for q in p):.2f} mm")
    print(f"- {max(m[3] for m in cuts):g} mm/s, power {max(map(int, re.findall(r'^G1 .* S([0-9]+)', text, re.M))) / 10:g}%, "
          f"height {', '.join(sorted(set(re.findall(r'^G200[.]4 S1 D([0-9.]+)', text, re.M))))} mm, {len(pierces)} pierce(s)")


def run(c, data, cut, psi, wait=600):
    mode, alarms = c.status()
    if mode.get("mode") not in RESTING:
        raise JobError(f"the cutter is busy ({mode.get('mode')} {mode.get('subMode')}); nothing was sent")
    if alarms and alarms != "[]":
        raise JobError(f"the cutter has an active alarm; nothing was sent: {json.dumps(alarms, ensure_ascii=False)[:200]}")
    if cut:
        now = c.wait_psi()
        if now is None:
            raise JobError("couldn't read the gas pressure; nothing was sent")
        print(f"- gas {now:.0f} PSI (wanted {psi:g})")
        if abs(now - psi) > 5:
            raise JobError("the gas pressure is more than 5 PSI off; nothing was sent")
    try:
        c.load(data)
        print("LOADED. The cutter is ready.")
        if not cut:
            c.cancel()
            print("CANCELLED. The cutter is resting again and nothing was cut.")
            return
        print("Press the button ON THE MACHINE to cut. Ctrl+C here cancels.", flush=True)
        started, end = False, time.time() + wait
        while True:
            mode, _ = c.status()
            for e in c.job_events():
                if e == "WORK_STARTED":
                    started = True
                    print("CUTTING. Stay with the machine.", flush=True)
                elif e in ("WORK_STOPED", "EMERGENCY_STOP"):
                    c.loaded = False
                    print("STOPPED at the machine.")
                    return
                elif e == "WORK_FINISHED":
                    c.loaded = False
                    print("FINISHED.")
                    return
            if mode.get("mode") in RESTING:
                c.loaded = False
                print("The cutter is resting; the job is over.")
                return
            if not started and time.time() > end:
                raise JobError("nobody pressed the button in time")
            time.sleep(0.5)
    except BaseException as why:
        if c.loaded:
            print("Cancelling the job...", flush=True)
            try:
                c.cancel()
                print("CANCELLED.")
            except (JobError, OSError) as e:
                print(f"COULD NOT CONFIRM THE CANCEL ({e}). The job may still be loaded: don't press the button; "
                      "stop it at the machine.")
        if isinstance(why, KeyboardInterrupt):
            return
        raise


def main():
    ap = argparse.ArgumentParser(description="Load G-code into the MetalFab. It can't start a cut.")
    ap.add_argument("ip")
    ap.add_argument("gcode")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--test", action="store_true", help="load, check it is ready, then cancel")
    g.add_argument("--cut", action="store_true", help="load and wait for the button on the machine")
    ap.add_argument("--psi", type=float, help="gas pressure this job needs (required with --cut)")
    a = ap.parse_args()
    if a.cut and not a.psi:
        ap.error("--cut needs --psi")
    data = Path(a.gcode).read_bytes()
    describe(data)
    run(Cutter(a.ip), data, a.cut, a.psi)


if __name__ == "__main__":
    try:
        main()
    except (JobError, OSError) as e:
        sys.exit(f"FAILED: {e}")
