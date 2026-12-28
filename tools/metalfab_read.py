"""Read-only query of a MetalFab CNC cutter (HJ003) over xTool's V2 protocol.

    python metalfab_read.py <ip> [--pair] [--out file.json]

Sends only the GET requests in READS, plus the login and heartbeat.
Never moves the machine, fires the laser or changes a setting.
--pair waits up to 20 s for the button on the machine if it demands pairing.
Close xTool Studio first. Protocol: github.com/thecodingdad/ha-xtool PROTOCOL.md
"""
import base64, json, os, socket, ssl, struct, sys, time

READS = [  # name, url, params, data
    ("machine_info", "/v1/device/machineInfo", {}, {}),
    ("configs", "/v1/device/configs", {}, {"alias": "config", "type": "user", "kv": [
        "flameAlarm", "flameSensitivity", "fillLightBrightness", "purifierTimeout", "motionPowerCut",
        "laserMeasureOffset", "flameLevelHLSelect", "purifierEnable", "beepEnable", "laserFocus"]}),
    ("statistics", "/v1/device/statistics", {}, {}),
    # Unsupported on firmware 40.70.014.00.ht2: /v1/motion_control/paramter, /v1/laser-head/parameter,
    # /v1/laser-head/focus/parameter
    ("height_sensor_calibrated", "/v1/peripheral/param", {"type": "is_calibration"}, {}),
    ("height_sensor_temp", "/v1/peripheral/param", {"type": "cap_head"}, {"action": "get_temp"}),
    ("weld_focus", "/v1/weld", {}, {"type": "get_weld_focus"}),
    ("red_dot_offset", "/v1/weld", {}, {"type": "get_ir_offset"}),
    ("head_position", "/v1/peripheral/param", {"type": "laser_head"}, {"action": "get_coord"}),
]
SECRET = ("sn", "deviceid", "uuid", "mac", "ip", "ssid", "psk", "token", "sessiontoken", "password", "devicename", "bssid")


def crc16(data):  # CRC-16/ARC
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c


def pack(obj):
    p = json.dumps(obj, separators=(",", ":")).encode()
    h = b"\xba\xbe" + len(p).to_bytes(3, "big") + b"\x04" + struct.pack(">H", crc16(p))
    return h + struct.pack(">H", crc16(h)) + p


class Link:
    def __init__(self, ip, port=28900, function="instruction", ident=None):
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # self-signed device cert
        self.s = ctx.wrap_socket(socket.create_connection((ip, port), 5))
        self.raw = self.buf = b""
        self.msg, self.tid, self.session, self.pushes = b"", 0, None, []
        self.ident = ident or int(time.time() * 1000)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /websocket?id={self.ident}&function={function} HTTP/1.1\r\n"
                        f"Host: {ip}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        while b"\r\n\r\n" not in self.raw:
            d = self.s.recv(4096)
            if not d:
                raise ConnectionError("closed during handshake")
            self.raw += d
        head, self.raw = self.raw.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError(head.split(b"\r\n")[0].decode())

    def _ws_send(self, data, op=2):
        n, mask = len(data), os.urandom(4)
        ln = (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536
              else b"\xff" + struct.pack(">Q", n))
        self.s.sendall(bytes([0x80 | op]) + ln + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _ws_frame(self):
        """Pop one websocket frame from self.raw, or None if incomplete."""
        r = self.raw
        if len(r) < 2:
            return None
        n, o = r[1] & 0x7F, 2
        if n == 126:
            if len(r) < 4: return None
            n, o = struct.unpack(">H", r[2:4])[0], 4
        elif n == 127:
            if len(r) < 10: return None
            n, o = struct.unpack(">Q", r[2:10])[0], 10
        if len(r) < o + n:
            return None
        self.raw = r[o + n:]
        return r[0] & 0x0F, r[o:o + n]

    def _packets(self):
        """Pop complete BA BE packets from self.buf as JSON objects."""
        while True:
            i = self.buf.find(b"\xba\xbe")
            if i < 0 or len(self.buf) < i + 10:
                return
            h = self.buf[i:i + 10]
            if crc16(h[:8]) != struct.unpack(">H", h[8:10])[0]:
                self.buf = self.buf[i + 1:]
                continue
            n = int.from_bytes(h[2:5], "big")
            if len(self.buf) < i + 10 + n:
                return
            p, self.buf = self.buf[i + 10:i + 10 + n], self.buf[i + 10 + n:]
            try:
                yield json.loads(p)
            except ValueError:
                pass

    def get(self, url, params=None, data=None, timeout=8):
        return self.request("GET", url, params, data, timeout)

    def request(self, method, url, params=None, data=None, timeout=8):
        self.tid += 1
        m = {"type": "request", "method": method, "url": url, "params": params or {}, "data": data or {},
             "timestamp": int(time.time() * 1000), "transactionId": self.tid}
        if self.session:
            m["sessionToken"] = self.session
        self._ws_send(pack(m))
        end, found = time.time() + timeout, None
        while time.time() < end:
            for r in self._packets():
                inner = r.get("data") if isinstance(r.get("data"), dict) else {}
                if r.get("type") == "response" and r.get("transactionId", inner.get("transactionId")) == self.tid:
                    found = r
                elif r.get("type") != "response":
                    self.pushes.append(r)
            if found:
                return found
            f = self._ws_frame()
            if f:
                if f[0] == 8:
                    raise ConnectionError("cutter closed the connection")
                if f[0] == 9:
                    self._ws_send(f[1], 10)
                elif f[0] in (0, 1, 2):
                    self.buf += f[1]
                continue
            self.s.settimeout(max(0.1, end - time.time()))
            try:
                d = self.s.recv(65536)
            except (TimeoutError, socket.timeout):
                break
            if not d:
                raise ConnectionError("cutter closed the connection")
            self.raw += d
        return {"error": "no reply"}


def redact(x):
    if isinstance(x, dict):
        return {k: "(hidden)" if k.lower() in SECRET and v else redact(v) for k, v in x.items()}
    return [redact(v) for v in x] if isinstance(x, list) else x


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    link = Link(a[0])
    login = {"userID": "mk-guest", "userKey": "bWFrZWJsb2NrLXh0b29s", "timezone": "UTC", "token": ""}
    r = link.get("/v1/user/parity", data=login)
    if r.get("code") == 406 and "--pair" in a:
        print("Press the button on the cutter now...", flush=True)
        for _ in range(20):
            time.sleep(1)
            r = link.get("/v1/user/auth-status")
            if r.get("code") in (0, 409, 410, 503):
                break
    if r.get("code") != 0:
        sys.exit(f"Login not accepted: {redact(r)}")
    link.session = (r.get("data") or {}).get("sessionToken") if isinstance(r.get("data"), dict) else None
    out = {"read_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    out["status"] = link.get("/v1/device/runtime-infos")
    mode = json.dumps(out["status"])
    if "P_WORK" in mode or "error" in out["status"]:
        sys.exit(f"Cutter is busy or silent, stopping: {redact(out['status'])}")
    for name, url, params, data in READS:
        out[name] = link.get(url, params, data)
    out["pushes"] = link.pushes
    text = json.dumps(redact(out), indent=2, ensure_ascii=False)
    print(text)
    if "--out" in a:
        open(a[a.index("--out") + 1], "w", encoding="utf8").write(text)


if __name__ == "__main__":
    main()
