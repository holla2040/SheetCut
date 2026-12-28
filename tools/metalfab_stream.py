"""Find out whether the MetalFab's media channel carries video. It listens and asks for nothing.

    python metalfab_stream.py <ip> [seconds] [output file]

Studio opens this channel only for some models and was never seen using it with this one. It prints what kind of
messages arrive and how big they are, and can keep the raw bytes to look at later.
"""
import collections
import sys
import time

from metalfab_read import Link
from metalfab_snap import LOGIN, ask

KINDS = {b"\xff\xd8\xff": "JPEG photo", b"\0\0\0\x01": "H.264 or H.265 video", b"\0\0\x01": "H.264 or H.265 video", b"\xba\xbe": "xTool packet", b"{": "JSON"}


def kind(d):
    return next((v for k, v in KINDS.items() if d.startswith(k)), "unknown, starts " + d[:8].hex(" "))


def listen(ip, seconds=10, port=28900):
    """-> ({kind: [how many, bytes]}, raw bytes)"""
    main = Link(ip, port)
    main.session = ask(main, "GET", "/v1/user/parity", {}, LOGIN).get("sessionToken")
    media = Link(ip, port, "media_stream", main.ident)
    seen, raw, end = collections.defaultdict(lambda: [0, 0]), bytearray(), time.time() + seconds
    while (left := end - time.time()) > 0:
        f = media._ws_frame()
        if f:
            if f[0] == 8:
                seen["closed by the cutter"][0] += 1
                break
            if f[0] == 9:
                media._ws_send(f[1], 10)
            elif f[1]:
                k = seen[kind(f[1])]
                k[0] += 1
                k[1] += len(f[1])
                raw += f[1]
            continue
        media.s.settimeout(max(0.05, left))
        try:
            d = media.s.recv(262144)
        except TimeoutError:
            break
        if not d:
            seen["closed by the cutter"][0] += 1
            break
        media.raw += d
    main.s.close()
    media.s.close()
    return dict(seen), bytes(raw)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        got, raw = listen(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 10)
    except (OSError, RuntimeError, ValueError) as e:
        sys.exit(f"FAILED: {type(e).__name__}: {e}")
    if not got:
        print("The channel opened and stayed silent. It may want a request first; stills are the way to go for now.")
    for k, (n, size) in got.items():
        print(f"- {n} x {k}, {size} bytes")
    if raw and len(sys.argv) > 3:
        open(sys.argv[3], "wb").write(raw)
        print("raw bytes kept in", sys.argv[3])
