"""Outlines from a picture, drawn by Potrace: a separate program that each user downloads from potrace.sourceforge.net.

SheetCut only runs it, as a command, with files in and out. None of Potrace's code is in SheetCut: it's under the GPL, and SheetCut isn't.
"""
import base64
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from drawio import g


def paths(svg):
    """Potrace's SVG -> closed paths in the picture's own pixels, Y down."""
    m = re.search(r'transform="translate\(([-\d.]+),([-\d.]+)\) scale\(([-\d.]+),([-\d.]+)\)"', svg)
    if not m:
        raise g.JobError("Potrace's answer couldn't be read")
    ox, oy, sx, sy = map(float, m.groups())
    out, x, y, start, n, how = [], 0.0, 0.0, (0.0, 0.0), None, ""

    def put(px, py):
        return ox + px * sx, oy + py * sy

    for d in re.findall(r'<path[^>]*?\bd="([^"]*)"', svg):
        words = re.findall(r"[A-Za-z]|-?\d*\.?\d+", d)
        i, x, y = 0, 0.0, 0.0
        while i < len(words):
            if words[i].isalpha():
                how, i = words[i], i + 1
            if how in "zZ":
                a, b = n[0], n[-1]
                if len(n) > 1 and abs(a[0] - b[0]) + abs(a[1] - b[1]) < 1e-6:       # it ends where it began: one node, not two
                    a[2:4] = b[2:4]
                    n.pop()
                if len(n) > 1:
                    out.append(dict(closed=True, n=n))
                (x, y), n = start, None
                continue
            size = {"m": 2, "l": 2, "c": 6}.get(how.lower())
            if not size or i + size > len(words):
                raise g.JobError("Potrace's answer couldn't be read")
            v = [float(w) for w in words[i:i + size]]
            i += size
            if how.islower():
                v = [a + (y if j % 2 else x) for j, a in enumerate(v)]
            x, y = v[-2:]
            p = put(x, y)
            if size == 6:
                n[-1][4:6] = put(*v[0:2])
                n.append([*p, *put(*v[2:4]), *p])
            elif how in "mM":
                start, n, how = (x, y), [[*p, *p, *p]], "l" if how == "m" else "L"
            else:
                n.append([*p, *p, *p])
    return out


def trace(q):
    """{"grey": base64 bytes, "w", "h", "level", "smooth", "least"} -> {"paths"}, or {"missing": True} without Potrace."""
    exe = shutil.which("potrace")
    if not exe:
        return dict(missing=True)
    w, h = int(q["w"]), int(q["h"])
    grey = np.frombuffer(base64.b64decode(q["grey"]), np.uint8)
    if not (0 < w <= 4000 and 0 < h <= 4000 and grey.size == w * h):
        raise g.JobError("the picture couldn't be read")
    level, smooth, least = float(q["level"]), min(1.334, max(0.0, float(q["smooth"]))), max(0.0, float(q["least"]))
    dark = grey.reshape(h, w) < level
    with tempfile.TemporaryDirectory() as t:
        a, b = Path(t) / "a.pbm", Path(t) / "a.svg"
        a.write_bytes(b"P4\n%d %d\n" % (w, h) + np.packbits(dark, axis=1).tobytes())
        try:
            r = subprocess.run([exe, "-b", "svg", "--flat", "-t", str(round(least)), "-a", f"{smooth:.3f}", "-O", "0.2", "-o", str(b), str(a)],
                               capture_output=True, text=True, errors="replace", timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise g.JobError("Potrace took too long. Ignore bigger specks, or use a simpler picture") from None
        if r.returncode or not b.exists():
            raise g.JobError(f"Potrace couldn't trace it: {r.stderr.strip()[:200]}")
        return dict(paths=paths(b.read_text(encoding="utf8")))
