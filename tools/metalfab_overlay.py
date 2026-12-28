"""Draw a cut path on a close-up ("deep") photo from the MetalFab. Works on files only.

    python metalfab_overlay.py photo.jpg local_calib.json [--thickness 0.76] [--head X Y] job.gcode.txt [more.gcode.txt] -o out.svg

--head is where the head was when the photo was taken, in mm, as the cutter reports it. It can be
left out if metalfab_snap.py saved it in a .json file beside the photo.
Needs numpy, and ffmpeg to read and write the pictures.
"""
import argparse
import base64
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

from metalfab_gcode import JobError, check

# Studio's own numbers: the straightened patch starts here relative to the head, at 10 px per mm
PATCH_FROM_HEAD = (5.0, -95.0)
PX_PER_MM = 10.0
# Measured with the 3 mm calibration board on 0.76 mm sheet, 2026-12-27: the stored calibration is
# exact for a surface this far above the slats. A caliper check on 22 ga sheet disagreed (it fits with
# no correction), so --thickness stays off until that is explained.
CALIBRATED_HEIGHT = 2.0
COLOURS = ["#ff2bd6", "#ffd000", "#00e0ff", "#7dff3a"]


def load_rgb(path, w, h):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    if r.returncode or len(r.stdout) != w * h * 3:
        raise JobError(f"couldn't read {path} as a {w} x {h} photo")
    return np.frombuffer(r.stdout, np.uint8).reshape(h, w, 3)


def to_photo(c, u, v):
    """Straightened pixel -> raw photo pixel (homography, then OpenCV's rational lens model)."""
    d = c["h31"] * u + c["h32"] * v + c["h33"]
    x = ((c["h11"] * u + c["h12"] * v + c["h13"]) / d - c["cx"]) / c["fx"]
    y = ((c["h21"] * u + c["h22"] * v + c["h23"]) / d - c["cy"]) / c["fy"]
    r = x * x + y * y
    k = (1 + r * (c["k1"] + r * (c["k2"] + r * c["k3"]))) / (1 + r * (c["k4"] + r * (c["k5"] + r * c["k6"])))
    xd = x * k + 2 * c["p1"] * x * y + c["p2"] * (r + 2 * x * x)
    yd = y * k + c["p1"] * (r + 2 * y * y) + 2 * c["p2"] * x * y
    return xd * c["fx"] + c["cx"], yd * c["fy"] + c["cy"]


def camera(c):
    """Camera distance from the calibrated surface (mm), and the patch pixel straight below it."""
    H = np.array([[c[f"h{i}{j}"] for j in (1, 2, 3)] for i in (1, 2, 3)])
    z = np.linalg.solve(H, [c["cx"], c["cy"], 1])
    u, v = z[:2] / z[2]
    x, y = to_photo(c, np.array([u, u + 10]), np.array([v, v]))
    return c["fx"] / math.hypot(x[1] - x[0], y[1] - y[0]) * 10 / PX_PER_MM, (u, v)


def straighten(img, c, thickness=None):
    """Flatten the photo to 10 px per mm at the top of a sheet of this thickness lying on the slats."""
    w, h = int(c["work_w"]), int(c["work_h"])
    u, v = np.meshgrid(np.arange(w, dtype=float), np.arange(h, dtype=float))
    if thickness is not None:
        dist, (cu, cv) = camera(c)
        k = dist / (dist - (thickness - CALIBRATED_HEIGHT))     # nearer surfaces look bigger
        u, v = cu + (u - cu) * k, cv + (v - cv) * k
    x, y = to_photo(c, u, v)
    H, W = img.shape[:2]
    ok = (x >= 0) & (x < W - 1) & (y >= 0) & (y < H - 1)
    x, y = np.where(ok, x, 0), np.where(ok, y, 0)
    i, j = x.astype(int), y.astype(int)
    fx, fy = (x - i)[..., None], (y - j)[..., None]
    f = img.astype(float)
    out = (f[j, i] * (1 - fx) + f[j, i + 1] * fx) * (1 - fy) + (f[j + 1, i] * (1 - fx) + f[j + 1, i + 1] * fx) * fy
    return np.where(ok[..., None], out, 0).astype(np.uint8)


def jpeg(img):
    h, w = img.shape[:2]
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-i", "-",
                        "-frames:v", "1", "-q:v", "3", "-f", "mjpeg", "-"], input=img.tobytes(), capture_output=True)
    if r.returncode:
        raise JobError("ffmpeg couldn't write the straightened photo")
    return r.stdout


def overlay(img, head, jobs):
    """SVG in bed mm. jobs = [(name, moves)] from metalfab_gcode.check."""
    x0, y0 = head[0] + PATCH_FROM_HEAD[0], head[1] + PATCH_FROM_HEAD[1]
    h, w = (n / PX_PER_MM for n in img.shape[:2])
    data = base64.b64encode(jpeg(img)).decode()
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.3f} {y0:.3f} {w} {h}" width="{w * 8:.0f}" height="{h * 8:.0f}">',
         f'<image x="{x0:.3f}" y="{y0:.3f}" width="{w}" height="{h}" preserveAspectRatio="none" href="data:image/jpeg;base64,{data}"/>']
    for g in range(math.ceil(x0 / 10) * 10, int(x0 + w) + 1, 10):
        s.append(f'<path d="M{g} {y0:.3f}v{2 if g % 50 else 4}" stroke="#fff" stroke-width=".25"/>')
        if g % 50 == 0:
            s.append(f'<text x="{g + .6}" y="{y0 + 4:.3f}" font-size="3" fill="#fff" stroke="#000" stroke-width=".08">X{g}</text>')
    for g in range(math.ceil(y0 / 10) * 10, int(y0 + h) + 1, 10):
        s.append(f'<path d="M{x0:.3f} {g}h{2 if g % 50 else 4}" stroke="#fff" stroke-width=".25"/>')
        if g % 50 == 0:
            s.append(f'<text x="{x0 + 4.5:.3f}" y="{g + 1}" font-size="3" fill="#fff" stroke="#000" stroke-width=".08">Y{g}</text>')
    for n, (name, moves) in enumerate(jobs):
        cuts = [(a, b) for k, a, b, _ in moves if k == "cut"]
        d = "".join(f"M{a[0]:.4f} {a[1]:.4f}L{b[0]:.4f} {b[1]:.4f}" for a, b in cuts)
        s.append(f'<path d="{d}" fill="none" stroke="{COLOURS[n % len(COLOURS)]}" stroke-width=".3" stroke-linecap="round"/>')
        out = [p for e in cuts for p in e if not (x0 <= p[0] <= x0 + w and y0 <= p[1] <= y0 + h)]
        print(f"- {name}: " + ("PARTLY OUTSIDE the photo" if out else "all inside the photo"))
    return "\n".join(s + ["</svg>"])


def main():
    ap = argparse.ArgumentParser(description="Draw cut paths on a close-up photo. Files only.")
    ap.add_argument("photo")
    ap.add_argument("calib")
    ap.add_argument("gcode", nargs="+")
    ap.add_argument("--head", nargs=2, type=float, metavar=("X", "Y"))
    ap.add_argument("--thickness", type=float, help="sheet thickness, mm: experimental height correction. Leave off: it made 22 ga worse")
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    if a.thickness is not None and not 0 <= a.thickness <= 30:
        raise JobError("thickness must be 0 to 30 mm")
    if a.thickness is not None:
        print("WARNING: --thickness is experimental and made the 22 ga check worse")
    c = json.loads(Path(a.calib).read_text())
    if (c.get("work_w"), c.get("work_h")) != (1600, 1320):
        raise JobError("this isn't the close-up camera's calibration file")
    side = Path(a.photo).with_suffix(".json")
    if a.head is None and side.exists():
        at = json.loads(side.read_text())["head"]
        a.head = (at["x"], at["y"])
    if a.head is None or None in a.head:
        raise JobError("the photo has no saved head position; pass --head X Y")
    print(f"- head at X{a.head[0]:g} Y{a.head[1]:g} when the photo was taken")
    img = straighten(load_rgb(a.photo, c["image_width"], c["image_height"]), c, a.thickness)
    Path(a.out).write_text(overlay(img, a.head, [(Path(g).name, check(Path(g).read_bytes())[0]) for g in a.gcode]),
                           encoding="utf-8")
    print("wrote", a.out)


if __name__ == "__main__":
    try:
        main()
    except JobError as e:
        sys.exit(f"NOT WRITTEN: {e}")
