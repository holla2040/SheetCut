"""Take one still from a MetalFab CNC cutter (HJ003) camera, or read a camera's calibration file.

    python metalfab_snap.py <ip> main|deep [output folder]
    python metalfab_snap.py <ip> main-calib|deep-calib [output folder]

main = whole bed, deep = close-up. Sends only the login, status and head position reads, one snapshot request
(not for calibration) and the file download. It cannot move the head, change the lights or exposure, or fire the laser.
"""
import hashlib, json, socket, sys, time
from pathlib import Path

from metalfab_read import Link, crc16, redact

ALLOWED = {("GET", "/v1/user/parity"), ("GET", "/v1/device/runtime-infos"), ("GET", "/v1/camera/snap"),
           ("GET", "/v1/peripheral/param"),
           ("PUT", "/v1/filetransfer/download"), ("PUT", "/v1/filetransfer/finish")}
CALIB = {"main-calib": "global_calib.json", "deep-calib": "local_calib.json"}
WINDOW = 5 * 1024 * 1024
LOGIN = {"userID": "mk-guest", "userKey": "bWFrZWJsb2NrLXh0b29s", "timezone": "UTC", "token": ""}


def ask(link, method, url, params=None, data=None, timeout=15):
    if (method, url) not in ALLOWED:
        raise RuntimeError(f"{method} {url} is not allowed in this tool")
    r = link.request(method, url, params, data, timeout)
    if r.get("code") != 0:
        raise RuntimeError(f"{url} answered {json.dumps(redact(r), ensure_ascii=False)[:400]}")
    return r.get("data") or {}


def file_frames(link, timeout=10, kinds=(33,)):
    """Yield payloads of file-transfer frames (type 33) until the line goes quiet."""
    link.s.settimeout(timeout)
    while True:
        while len(link.buf) >= 10:
            h = link.buf[:10]
            if h[:2] != b"\xba\xbe" or crc16(h[:8]) != int.from_bytes(h[8:10], "big"):
                i = link.buf.find(b"\xba\xbe", 1)
                link.buf = link.buf[i:] if i > 0 else b""
                continue
            n = int.from_bytes(h[2:5], "big")
            if len(link.buf) < 10 + n:
                break
            body, link.buf = link.buf[10:10 + n], link.buf[10 + n:]
            if h[5] & 0x7F in kinds:
                yield body
        f = link._ws_frame()
        if f:
            if f[0] == 8:
                raise ConnectionError("cutter closed the file channel")
            if f[0] == 9:
                link._ws_send(f[1], 10)
            elif f[0] in (0, 1, 2):
                link.buf += f[1]
            continue
        d = link.s.recv(262144)
        if not d:
            raise ConnectionError("cutter closed the file channel")
        link.raw += d


def download(link, files, name, channel=200, filetype=5, ask=ask):
    info = ask(link, "PUT", "/v1/filetransfer/download", {}, {
        "channel": channel, "digesttype": 1, "filename": name, "filetype": filetype, "packetsize": 1048576})
    size = int(info["filesize"])
    if not 0 < size < 64 * 1024 * 1024:
        raise RuntimeError(f"unexpected file size {size}")
    out, got, done = bytearray(size), 0, False

    def want(offset):
        n = min(WINDOW, size - offset)
        p = b"\x01" + bytes([channel]) + offset.to_bytes(5, "big") + n.to_bytes(3, "big")
        h = b"\xba\xbe" + len(p).to_bytes(3, "big") + bytes([33 | 0x80]) + b"\0\0"
        files._ws_send(h + crc16(h).to_bytes(2, "big") + p)
        return offset + n

    try:
        end = want(0)
        for body in file_frames(files):
            if body[0] != 0x81 or body[1] != channel:
                continue
            offset, chunk = int.from_bytes(body[2:7], "big"), body[7:]
            if offset != got or got + len(chunk) > size:
                raise RuntimeError("file data arrived out of order")
            out[offset:offset + len(chunk)] = chunk
            got += len(chunk)
            if got >= size:
                break
            if got >= end:
                end = want(got)
        done = hashlib.md5(out).hexdigest() == str(info.get("digestdata", "")).lower()
    finally:
        ask(link, "PUT", "/v1/filetransfer/finish", {}, {
            "channel": channel, "code": 0 if done else -7,
            "message": "file transfer finish" if done else "file download failed"})
    if not done:
        raise RuntimeError("the photo's checksum does not match")
    return bytes(out)


def main():
    if len(sys.argv) < 3 or sys.argv[2] not in ("main", "deep", *CALIB):
        sys.exit(__doc__)
    ip, cam = sys.argv[1:3]
    link = Link(ip)
    link.session = ask(link, "GET", "/v1/user/parity", {}, LOGIN).get("sessionToken")
    mode = (ask(link, "GET", "/v1/device/runtime-infos").get("curMode") or {}).get("mode")
    print("cutter mode:", mode)
    if mode not in ("P_IDLE", "P_SLEEP"):
        sys.exit("The cutter is not idle or asleep; no photo taken.")
    files = Link(ip, function="file_stream", ident=link.ident)
    t = time.time()
    out = Path(sys.argv[3] if len(sys.argv) > 3 else ".")
    if cam in CALIB:
        data = download(link, files, CALIB[cam], filetype=3)
        out.mkdir(parents=True, exist_ok=True)
        (out / CALIB[cam]).write_bytes(data)
        print(f"saved {out / CALIB[cam]} ({len(data)} bytes, checksum OK)")
        return
    at = ask(link, "GET", "/v1/peripheral/param", {"type": "laser_head"}, {"action": "get_coord"})
    snap = ask(link, "GET", "/v1/camera/snap", {"name": cam}, {}, 60)
    print("snap reply:", json.dumps(redact(snap)))
    jpg = download(link, files, snap["filename"])
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{cam}-{time.strftime('%Y%m%d-%H%M%S')}.jpg"
    path.write_bytes(jpg)
    path.with_suffix(".json").write_text(json.dumps({"head": {k: at.get(k) for k in "xyz"}}))
    print(f"head at X{at.get('x')} Y{at.get('y')} (saved beside the photo)")
    print(f"saved {path} ({len(jpg)} bytes, checksum OK, {time.time() - t:.1f} s)")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, KeyError) as e:
        sys.exit(f"Failed: {type(e).__name__}: {e}")
