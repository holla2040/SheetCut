"""Tests metalfab_load.py against a fake cutter on this PC. Never contacts the real one."""
import base64, contextlib, hashlib, io, json, ssl, socket, struct, subprocess, tempfile, threading, time, unittest
from pathlib import Path

import metalfab_load as L
from metalfab_read import crc16

JOB = (Path(__file__).resolve().parent.parent / "examples" / "22ga-coupon.gcode.txt").read_bytes()
TMP = Path(tempfile.mkdtemp())
subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(TMP / "k"), "-out",
                str(TMP / "c"), "-days", "1", "-subj", "/CN=fake"], check=True, capture_output=True)


class Fake:
    """Speaks the same TLS, websocket, framing and file-pull protocol as the cutter."""

    def __init__(self, **opt):
        self.o = dict(mode="P_IDLE", kpa=600, press=None, window=1000, reject=0, ignore_stop=False, autorun=False,
                      finish_on="instruction", alarm=[])
        self.o.update(opt)
        self.mode, self.sub, self.task = self.o["mode"], "", "old"
        self.seen, self.file, self.meta, self.conn = [], b"", None, {}
        self.lock = threading.Lock()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(TMP / "c", TMP / "k")
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port = self.s.getsockname()[1]
        threading.Thread(target=self.accept, args=(ctx,), daemon=True).start()

    def accept(self, ctx):
        while True:
            try:
                threading.Thread(target=self.serve, args=(ctx.wrap_socket(self.s.accept()[0], server_side=True),), daemon=True).start()
            except OSError:
                return

    def send(self, who, p, kind=4):
        crc = crc16(p) if kind == 4 else 0
        h = b"\xba\xbe" + len(p).to_bytes(3, "big") + bytes([kind if kind == 4 else kind | 0x80]) + struct.pack(">H", crc)
        d = h + struct.pack(">H", crc16(h)) + p
        n = len(d)
        with self.lock:
            self.conn[who].sendall(b"\x82" + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n)) + d)

    def push(self, module, type_, info="", url="/device/status"):
        self.send("instruction", json.dumps({"type": "notice", "url": url, "data": {"module": module, "type": type_, "info": info}}).encode())

    def serve(self, s):
        f = s.makefile("rb")
        first, key = f.readline(), b""
        while (line := f.readline().strip()):
            if line.lower().startswith(b"sec-websocket-key"):
                key = line.split(b": ")[1]
        who = "file_stream" if b"file_stream" in first else "instruction"
        self.conn[who] = s
        acc = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
        s.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        try:
            while True:
                h = f.read(2)
                n = h[1] & 127
                n = struct.unpack(">H", f.read(2))[0] if n == 126 else struct.unpack(">Q", f.read(8))[0] if n == 127 else n
                m = f.read(4)
                d = bytes(b ^ m[i % 4] for i, b in enumerate(f.read(n)))
                assert crc16(d[:8]) == struct.unpack(">H", d[8:10])[0]
                (self.request if d[5] == 4 else self.filedata)(d[10:])
        except (OSError, IndexError, ValueError):
            pass

    def filedata(self, p):
        assert p[0] == 0x81 and p[1] == self.meta["channel"] and int.from_bytes(p[2:7], "big") == len(self.file)
        self.file += p[7:]
        if len(self.file) < self.meta["filesize"]:
            if len(self.file) % self.o["window"] == 0:
                self.pull()
            return
        ok = hashlib.md5(self.file).hexdigest() == self.meta["digestdata"] and not self.o["reject"]
        msg = {"type": "request", "url": L.FINISH, "method": "PUT", "data": {"channel": p[1], "code": 0 if ok else -8, "message": "x"}}
        self.send(self.o["finish_on"], json.dumps(msg).encode())

    def pull(self):
        self.send("file_stream", b"\x01" + bytes([self.meta["channel"]]) + len(self.file).to_bytes(5, "big") + self.o["window"].to_bytes(3, "big"), 33)

    def request(self, p):
        r = json.loads(p)
        url, data, par = r["url"], r["data"], r["params"]
        if url != "/v1/device/runtime-infos":
            self.seen.append((r["method"], url, par, data))
        out = {}
        if url.endswith("parity"):
            out = {"sessionToken": "t"}
        elif url.endswith("runtime-infos"):
            out = {"curMode": {"mode": self.mode, "subMode": self.sub, "taskId": self.task}, "curAlarmInfo": {"alarm": self.o["alarm"]}}
            if self.o["kpa"] is not None:
                self.push("WELD_DEVICE", "AIR_PRESSURE", str(self.o["kpa"]))
        elif url.endswith("/upload"):
            self.meta, out = data, {"channel": data["channel"], "packetsize": 700}
        elif url.endswith("/config"):
            self.mode, self.sub, self.task = "Work", "workReady", data["taskId"]
            self.push("STATUS_CONTROLLER", "WORK_PREPARED")
            if self.o["autorun"]:
                self.push("STATUS_CONTROLLER", "WORK_STARTED")
            elif self.o["press"]:
                threading.Thread(target=self.operator, daemon=True).start()
        elif url.endswith("/state") and not self.o["ignore_stop"]:
            self.mode, self.sub = "P_IDLE", ""
        self.send("instruction", json.dumps({"type": "response", "code": 0, "data": out, "transactionId": r["transactionId"]}).encode())
        if url.endswith("/upload"):
            time.sleep(0.05)
            self.pull()

    def operator(self):
        time.sleep(0.5)
        self.push("STATUS_CONTROLLER", "WORK_STARTED")
        time.sleep(0.5)
        if self.o["press"] == "finish":
            self.mode, self.sub = "P_WORK_DONE", ""
            self.push("STATUS_CONTROLLER", "WORK_FINISHED")


class Loader(unittest.TestCase):
    def go(self, cut=False, psi=87, error=None, wait=600, data=JOB, **opt):
        f, out = Fake(**opt), io.StringIO()
        with contextlib.redirect_stdout(out):
            if error:
                with self.assertRaisesRegex(L.JobError, error):
                    L.run(L.Cutter("127.0.0.1", f.port), data, cut, psi, wait)
            else:
                L.run(L.Cutter("127.0.0.1", f.port), data, cut, psi, wait)
        text = json.dumps(f.seen).lower()
        self.assertNotIn("autostart", text)
        self.assertNotIn('"start"', text)
        return f, out.getvalue(), [u.rsplit("/", 1)[1] for _, u, _, _ in f.seen]

    def test_load_then_cancel(self):
        for where in ("instruction", "file_stream"):
            f, out, urls = self.go(finish_on=where)
            self.assertEqual(f.file, JOB)
            self.assertEqual(urls, ["parity", "upload", "config", "state"])
            self.assertEqual(f.seen[-1][2], {"action": "stop"})
            self.assertIn("nothing was cut", out)
            self.assertEqual(f.mode, "P_IDLE")

    def test_config_matches_studio(self):
        f, _, _ = self.go()
        _, _, par, data = f.seen[2]
        self.assertEqual(sorted(par), ["cap_alarm_temp", "cap_alarm_up_temp", "taskId"])
        self.assertEqual((data["cap_alarm_temp"], data["cap_alarm_up_temp"], data["fileType"]), (65, 0.6, "txt"))
        self.assertEqual((f.meta["filename"], f.meta["filetype"]), ("tmp.gcode", 1))

    def test_cut_waits_for_the_button(self):
        f, out, urls = self.go(cut=True, press="finish")
        self.assertIn("CUTTING", out)
        self.assertIn("FINISHED", out)
        self.assertNotIn("state", urls)

    def test_nothing_sent_when_not_safe(self):
        for opt, why in ((dict(mode="P_WORKING"), "busy"), (dict(alarm=[{"module": "X"}]), "alarm"),
                         (dict(cut=True, kpa=400), "PSI off"), (dict(cut=True, kpa=760), "PSI off")):
            _, _, urls = self.go(error=why, **opt)
            self.assertEqual(urls, ["parity"])

    def test_rejected_file_is_never_configured(self):
        _, _, urls = self.go(error="rejected", reject=1)
        self.assertNotIn("config", urls)

    def test_problems_after_loading_cancel_the_job(self):
        _, _, urls = self.go(error="started by itself", autorun=True)
        self.assertEqual(urls[-1], "state")
        _, out, urls = self.go(error="in time", cut=True, wait=1)
        self.assertEqual(urls[-1], "state")
        self.assertIn("CANCELLED", out)

    def test_ctrl_c_cancels(self):
        real, n = L.time.sleep, [0]
        def sleep(t):
            if threading.current_thread() is threading.main_thread():
                n[0] += 1
                if n[0] == 4:
                    raise KeyboardInterrupt
            real(t)
        L.time.sleep = sleep
        try:
            _, out, urls = self.go(cut=True, press="hold")
        finally:
            L.time.sleep = real
        self.assertEqual(urls[-1], "state")
        self.assertIn("CANCELLED", out)

    def test_ignored_cancel_is_reported(self):
        real = L.Cutter.cancel
        L.Cutter.cancel = lambda c: real(c, 1)
        try:
            _, out, _ = self.go(error="didn't confirm the cancel", ignore_stop=True)
        finally:
            L.Cutter.cancel = real
        self.assertIn("don't press the button", out)
        self.assertNotIn("CANCELLED", out)

    def test_big_file(self):
        body = JOB + b"# padding\r\n" * 12000
        f, _, _ = self.go(data=body, window=70000)
        self.assertEqual(f.file, body)

    def test_start_commands_are_blocked(self):
        c = L.Cutter("127.0.0.1", Fake().port)
        for a in (("PUT", "/v1/processing/state", {"action": "start"}), ("PUT", "/v1/processing/upload/config", {"autoStart": 1}),
                  ("PUT", "/v1/peripheral/param", {"type": "laser_head"})):
            with self.assertRaisesRegex(L.JobError, "blocked"):
                c.ask(*a)


if __name__ == "__main__":
    unittest.main()
