"""A pretend MetalFab for trying everything without the machine.

It speaks the cutter's own network protocol (as recorded on 2026-12-27) on this PC only, so the
real loader talks to it exactly as it would to the real one. The app starts it by itself. To try
the command-line loader against it instead:

    python app/emulator.py
    python tools/metalfab_load.py 127.0.0.1 examples/22ga-coupon.gcode.txt --cut --psi 100

What it can't tell you: whether a cut comes out clean. Times are estimates, and how the real cutter
answers a cancel in the middle of a cut has never been tried, so that part is an assumption.
"""
import base64
import contextlib
import hashlib
import json
import socket
import ssl
import struct
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
import metalfab_gcode as g  # noqa: E402
from metalfab_load import FINISH  # noqa: E402
from metalfab_read import crc16  # noqa: E402

import planner  # noqa: E402

PSI = 6.894757


ROOT = HERE.parent
STILLS = {"main": ROOT / "captures/2026-12-27-camera/main-20261227-153037.jpg", "deep": ROOT / "captures/2026-12-27-camera/deep-20261227-153037.jpg"}
CALIB = {"global_calib.json": ROOT / "captures/calibration-backup-2026-12-27/global_calib.json", "local_calib.json": ROOT / "captures/2026-12-27-camera/local_calib.json"}


class Emulator:
    """States and messages follow the real log: P_IDLE -> Work/workReady -> cutting -> P_WORK_DONE -> P_IDLE."""

    drawer = "closed"

    def __init__(self, port=0):
        self.mode, self.sub, self.task = "P_IDLE", "", ""
        self.psi, self.rate, self.alarm, self.reject, self.offline = 100.0, 10.0, "", False, False
        self.file, self.out, self.meta, self.conn, self.moves, self.each = b"", b"", {}, {}, [], []
        self.begun = self.elapsed = 0.0
        self.head, self.aim, self.lid, self.lights, self.firmware, self.asked, self.stuck = [610.0, 0.0, 0.0], None, "closed", {2: 255, 3: 255}, "40.70.014.00.ht2", [], False
        self.running, self.total, self.done_jobs, self.closed, self.bad_sensor, self.calibrated = False, 0.0, [], False, False, True
        self.lock, self.wire = threading.RLock(), threading.Lock()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(HERE / "data/pretend-cutter.pem")
        self.sock = socket.create_server(("127.0.0.1", port))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, args=(ctx,), daemon=True).start()
        threading.Thread(target=self._clock, daemon=True).start()

    # ---- what a person does at the machine
    def press(self):
        """The button on the machine. Only this starts a cut."""
        with self.lock:
            if (self.mode, self.sub) == ("Work", "workPause"):
                self.sub, self.running, self.begun = "working", True, time.time()
                return True
            if (self.mode, self.sub) != ("Work", "workReady"):
                return False
            starts = self.drawer != "open"      # with it open the real one says it was pressed, and nothing else
            if starts:
                self.sub, self.running, self.elapsed, self.begun = "working", True, 0.0, time.time()
        self._push("BUTTON", "SHOERT_PRESS", "1")
        if starts:
            self._push("STATUS_CONTROLLER", "WORK_STARTED")
        return starts

    def stop(self, kind="WORK_STOPED"):
        """The stop button on the machine."""
        with self.lock:
            if self.mode != "Work":
                return False
            self._end(cut=self.sub in ("working", "workPause"))
        self._push("EMERGENCY_STOP" if kind == "EMERGENCY_STOP" else "STATUS_CONTROLLER", kind)
        return True

    def set(self, **k):
        with self.lock:
            if "rate" in k:
                self.elapsed, self.begun = self.at(), time.time()
                self.rate = min(1000.0, max(1.0, float(k["rate"])))
            if "psi" in k:
                self.psi = min(150.0, max(0.0, float(k["psi"])))
            if "alarm" in k:
                self.alarm = str(k["alarm"])[:60]
            if "reject" in k:
                self.reject = bool(k["reject"])
            if "lid" in k and k["lid"] in ("open", "closed") and k["lid"] != self.lid:
                self.lid = k["lid"]
                self._push("GAP", "OPEN" if self.lid == "open" else "CLOSE")
            if k.get("drawer") in ("open", "closed"):
                self.drawer = k["drawer"]
            if "offline" in k:
                self.offline = bool(k["offline"])
                if self.offline:
                    for s in list(self.conn.values()):
                        try:
                            s.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        s.close()
                    self.conn = {}

    def at(self):
        """Seconds of machine time into the cut."""
        return self.elapsed + (time.time() - self.begun) * self.rate if self.running else self.elapsed

    def info(self):
        with self.lock:
            return dict(mode=self.mode, sub=self.sub, psi=self.psi, rate=self.rate, alarm=self.alarm, reject=self.reject, lid=self.lid, head=list(self.head),
                        offline=self.offline, at=round(min(self.at(), self.total), 2), total=round(self.total, 2), jobs=len(self.done_jobs))

    # ---- inside
    def _end(self, cut):
        now = self.at()
        if cut:
            t, done = 0.0, []
            for m, s in zip(self.moves, self.each):
                t += s
                if t > now + 1e-6:
                    break
                done.append(m)
            self.done_jobs.append(done)
        self.elapsed, self.running = now, False
        self.mode, self.sub = "P_IDLE", ""

    def close(self):
        """Switch it off for good, and give its port back."""
        self.closed = True
        with self.lock:
            self.running = False
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)          # wakes the thread that waits for connections
        self.sock.close()

    def _clock(self):
        while not self.closed:
            time.sleep(0.05)
            with self.lock:
                over = self.running and self.at() >= (self.total if self.calibrated else 0)      # like the real one, it says "finished" when the height sensor fails
                if over:
                    self._end(cut=True)
                    self.elapsed, self.mode = self.total, "P_WORK_DONE"
            if over:
                self._push("STATUS_CONTROLLER", "WORK_FINISHED")

    def _accept(self, ctx):
        while True:
            try:
                s, _ = self.sock.accept()
            except OSError:
                return
            if self.offline:
                s.close()
                continue
            threading.Thread(target=self._serve, args=(ctx, s), daemon=True).start()

    def _send(self, who, p, kind=4, to=None):
        """To one connection, or to every one of its kind."""
        crc = crc16(p) if kind == 4 else 0
        h = b"\xba\xbe" + len(p).to_bytes(3, "big") + bytes([kind if kind == 4 else kind | 0x80]) + struct.pack(">H", crc)
        d = h + struct.pack(">H", crc16(h)) + p
        n = len(d)
        size = bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n) if n < 65536 else b"\x7f" + struct.pack(">Q", n)
        with self.wire:
            for (ident, w), s in list(self.conn.items()):
                if w == who and to in (None, ident):
                    try:
                        s.sendall(b"\x82" + size + d)
                    except OSError:
                        pass

    def _push(self, module, kind, info=""):
        self._send("instruction", json.dumps({"type": "notice", "url": "/device/status", "data": {"module": module, "type": kind, "info": info}}).encode())

    def _serve(self, ctx, s):
        try:
            s = ctx.wrap_socket(s, server_side=True)
            f = s.makefile("rb")
            first, key = f.readline(), b""
            while line := f.readline().strip():
                if line.lower().startswith(b"sec-websocket-key"):
                    key = line.split(b": ")[1]
            who = "file_stream" if b"file_stream" in first else "instruction"
            ident = first.split(b"id=")[1].split(b"&")[0].decode()
            self.conn[ident, who] = s
            acc = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
            s.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
            while True:
                h = f.read(2)
                n = h[1] & 127
                n = struct.unpack(">H", f.read(2))[0] if n == 126 else struct.unpack(">Q", f.read(8))[0] if n == 127 else n
                m = f.read(4)
                d = f.read(n)
                k = int.from_bytes((m * (n // 4 + 1))[:n], "big") if n else 0
                d = (int.from_bytes(d, "big") ^ k).to_bytes(n, "big")
                if h[0] & 15 == 8:
                    return
                if h[0] & 15 not in (1, 2) or n < 10:
                    continue
                (self._request if d[5] & 0x7F == 4 else self._chunk)(d[10:], ident)
        except (OSError, IndexError, ValueError, struct.error, KeyError):
            pass
        finally:
            for k in [k for k, v in list(self.conn.items()) if v is s]:
                self.conn.pop(k, None)
            s.close()

    def _pull(self, to):
        n = 262144
        self._send("file_stream", b"\x01" + bytes([self.meta["channel"]]) + len(self.file).to_bytes(5, "big") + n.to_bytes(3, "big"), 33, to)

    def _chunk(self, p, to):
        if p[0] == 1 and self.out:              # asking for part of a file
            at, n = int.from_bytes(p[2:7], "big"), int.from_bytes(p[7:10], "big")
            for i in range(at, min(at + n, len(self.out)), 65536):
                self._send("file_stream", b"\x81" + p[1:2] + i.to_bytes(5, "big") + self.out[i:min(i + 65536, at + n)], 33, to)
            return
        if p[0] != 0x81 or int.from_bytes(p[2:7], "big") != len(self.file):
            return
        self.file += p[7:]
        if len(self.file) < self.meta["filesize"]:
            if len(self.file) % 262144 == 0:
                self._pull(to)
            return
        code, text = 0, "ok"
        if hashlib.md5(self.file).hexdigest() != self.meta["digestdata"]:
            code, text = -8, "checksum mismatch"
        elif self.reject:
            code, text = -1, "pretend fault: file rejected"
        else:
            try:                        # the real cutter runs whatever it gets; this one refuses anything unusual
                moves, _ = g.check(self.file)
                self.moves, self.each = moves, planner.times(moves)[0]
                self.total = sum(self.each)
            except (g.JobError, UnicodeDecodeError) as e:
                code, text = -2, str(e)[:200]
        self._send("instruction", json.dumps({"type": "request", "url": FINISH, "method": "PUT",
                                              "data": {"channel": p[1], "code": code, "message": text}}).encode(), to=to)

    def _travel(self, axes, to):
        """A slow head move: 60 mm every tenth of a second, so tests don't wait long."""
        while not self.stuck and any(abs(self.head["xyz".index(k)] - v) > 1e-6 for k, v in to.items()):
            time.sleep(0.02)
            with self.lock:
                for k, v in to.items():
                    i = "xyz".index(k)
                    self.head[i] += max(-12.0, min(12.0, v - self.head[i]))
        self._push("CONTROLLER", "GO_TO", axes)
        self._push("LASER_HEAD", "IDLE")

    def _home(self, axes, to):
        self._travel(axes, to)
        self._push("CONTROLLER", "AXIS_HOME_FINISHED", axes)

    def _calibrate(self):
        self._push("CAP_CALIBRATION", "BUSY")
        for n in (0, 32, 60, 90):
            self._push("CAP_CALIBRATION", "PROGRESS", str(n))
            time.sleep(0.4)
        self.head[2] = -5.0
        self.calibrated = not self.bad_sensor
        self._push("CAP_CALIBRATION", "RESULT", {"code": "1", "result": "", "type": "fail"} if self.bad_sensor else {"code": "0", "result": "98", "type": "success"})
        self._push("CAP_CALIBRATION", "IDLE")

    def _parts(self, r, url, data, par):
        """Head, lights and cameras. -> its answer, or None if it isn't one of those."""
        if url.endswith("/device/machineInfo"):
            return {"deviceCode": "HJ003", "firmware": {"package_version": self.firmware}, "gap_is_open": self.lid == "open", "is_cap_calibration": self.calibrated, "drawer_is_off": self.drawer != "open"}
        if url.endswith("/peripheral/param") and par.get("type") == "laser_head":
            if r["method"] == "GET":
                return dict(zip("xyz", (round(v, 3) for v in self.head)))
            if data.get("action") in ("go_home", "go_home_z"):
                z = data["action"] == "go_home_z"
                threading.Thread(target=self._home, args=("z" if z else "xy", {"z": 0.0} if z else {"x": 610.0, "y": 0.0}), daemon=True).start()
                return {}
            if data.get("action") == "go_to":
                to = {k: float(data[k]) for k in "xyz" if k in data}
                self._push("LASER_HEAD", "BUSY")
                threading.Thread(target=self._travel, args=("z" if "z" in to else "xy", to), daemon=True).start()
                return {}
        if url.endswith("/peripheral/param") and par.get("type") == "calibration":
            threading.Thread(target=self._calibrate, daemon=True).start()
            return {}
        if url.endswith("/peripheral/param") and par.get("type") == "fill_light":
            self.lights[data["idx"]] = data["value"]
            return {}
        if url.endswith("/v1/weld") or url.endswith("/camera/exposure"):
            return {}
        if url.endswith("/camera/snap") and STILLS[par["name"]].exists():
            return {"filename": f"/tmp/{par['name']}_1.jpg"}
        if url.endswith("/filetransfer/download"):
            f = CALIB[data["filename"]] if data["filename"] in CALIB else STILLS[data["filename"][5:9]]
            self.out = f.read_bytes()
            return {"filesize": len(self.out), "digestdata": hashlib.md5(self.out).hexdigest()}
        return None

    def _request(self, p, to):
        r = json.loads(p)
        if "url" not in r or "transactionId" not in r:
            return
        url, data, par, out, code = r["url"], r.get("data") or {}, r.get("params") or {}, {}, 0
        self.asked.append((r["method"], url, par, data))
        if (got := self._parts(r, url, data, par)) is not None:
            out = got
        elif url.endswith("/user/parity"):
            out = {"sessionToken": "pretend"}
        elif url.endswith("/runtime-infos"):
            self._push("WELD_DEVICE", "AIR_PRESSURE", str(self.psi * PSI))
            with self.lock:
                out = {"curMode": {"mode": self.mode, "subMode": self.sub, "taskId": self.task},
                       "curAlarmInfo": {"alarm": [{"type": self.alarm}] if self.alarm else []}}
        elif url.endswith("/filetransfer/upload"):
            self.meta, self.file, out = data, b"", {"channel": data["channel"], "packetsize": 65536}
        elif url.endswith("/filetransfer/finish"):
            pass
        elif url.endswith("/upload/config"):
            with self.lock:
                self.mode, self.sub, self.task, self.elapsed = "Work", "workReady", data["taskId"], 0.0
            self._push("STATUS_CONTROLLER", "WORK_PREPARED")
        elif url.endswith("/processing/state") and par.get("action") == "stop":
            with self.lock:
                if self.mode == "Work":
                    self._end(cut=self.sub in ("working", "workPause"))
        elif url.endswith("/processing/state") and par.get("action") == "pause":      # what the real one then says is a guess
            with self.lock:
                if self.running:
                    self.elapsed, self.running, self.sub = self.at(), False, "workPause"
                else:
                    code = -1
        else:
            code = -404
        self._send("instruction", json.dumps({"type": "response", "code": code, "data": out, "transactionId": r["transactionId"]}).encode(), to=to)
        if url.endswith("/filetransfer/upload"):
            for _ in range(100):
                if (to, "file_stream") in self.conn:
                    break
                time.sleep(0.01)
            self._pull(to)


if __name__ == "__main__":
    e = Emulator(28900)
    print("Pretend cutter running on 127.0.0.1. Load a job from another window.\n"
          "Enter = press its button, s = its stop button, 1 / 10 / 100 = speed, q = quit")
    while (c := input("> ").strip().lower()) != "q":
        if c == "":
            print("cutting" if e.press() else "nothing is loaded")
        elif c == "s":
            print("stopped" if e.stop() else "nothing to stop")
        elif c.isdigit():
            e.set(rate=int(c))
        print(e.info())
