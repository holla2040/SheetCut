"""DXF or SVG -> G-code for the xTool MetalFab CNC cutter (HJ003, 800 W).

Writes files only. It has no network code and cannot talk to the cutter.

  python metalfab_gcode.py part.dxf --at 100 100 --preset 22ga

--at is where the part's top-left corner goes on the bed, in mm, using the same X and Y that
Studio shows (Y grows downwards). See `--help` for the options and docs/characterization.md
sections 3, 7 and 8 for where the G-code format comes from.
"""
import argparse
import datetime
import math
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

BED = 610.0
MAX_PSI = 110          # compressor limit
JOIN = 0.05            # mm, ends closer than this are joined
EPS = 1e-6


class JobError(Exception):
    """The job can't be made safely; the message says why."""


# ---------------------------------------------------------------- settings

@dataclass
class Pierce:
    power: float
    ms: int
    height: float
    duty: float
    hz: int
    delay: int


@dataclass
class Settings:
    power: float = 100      # %
    speed: float = 240      # mm/s
    hz: int = 3000
    duty: float = 100       # %
    height: float = 0.3     # mm, follow height
    pierces: tuple = ()
    soft_len: float = 0     # mm
    soft_speed: float = 5
    soft_height: float = 0  # 0 = same as height
    corner_duty: float = 0  # %, near sharp corners, where the head slows. 0 = same as duty


# (cut settings, what the operator sets by hand, where the numbers came from, path defaults)
PRESETS = {
    "22ga": (Settings(speed=120, height=0.3),
             dict(gas="air", psi=100, focus=-3, nozzle="ordinary 2 mm"),
             "test cuts on 2026-12-27 (docs/characterization.md section 11)",
             dict(kerf=0.084, lead=1.0, start="corner")),
    "22ga-studio": (Settings(speed=251, height=0.5),
                    dict(gas="air", psi=116, focus=-8, nozzle="ordinary 2 mm"),
                    "the Steel 22ga material in Studio, used for the 2026-12-27 test squares",
                    dict(kerf=0.0, lead=0.0, start="side")),
}


# ---------------------------------------------------------------- DXF reading

def flatten(f, t0, t1, tol, splits=8):
    """Points along f(t), close enough that the chord error stays under tol."""
    ts = np.linspace(t0, t1, splits + 1)
    out = [f(ts[0])]

    def rec(a, pa, b, pb, depth):
        # three probes, so an S-shaped piece can't look straight at its middle
        worst = 0.0
        for q in (0.25, 0.5, 0.75):
            p = f(a + (b - a) * q)
            worst = max(worst, seg_dist(p, pa, pb))
        if worst > tol and depth < 16:
            m = (a + b) / 2
            pm = f(m)
            rec(a, pa, m, pm, depth + 1)
            rec(m, pm, b, pb, depth + 1)
        else:
            out.append(pb)

    for a, b in zip(ts, ts[1:]):
        rec(a, f(a), b, f(b), 0)
    return out


def seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = 0 if d2 == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def arc_points(cx, cy, r, a0, sweep, tol):
    step = 2 * math.acos(max(0.0, 1 - min(tol / r, 0.5)))
    n = max(2, math.ceil(abs(sweep) / step))
    return [(cx + r * math.cos(a0 + sweep * i / n), cy + r * math.sin(a0 + sweep * i / n))
            for i in range(n + 1)]


def bulge_points(p, q, bulge, tol):
    if abs(bulge) < 1e-9:
        return [p, q]
    sweep = 4 * math.atan(bulge)
    chord = math.dist(p, q)
    if chord < EPS:
        return [p, q]
    r = chord / (2 * math.sin(abs(sweep) / 2))
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    h = r * math.cos(abs(sweep) / 2) * (1 if bulge > 0 else -1)
    cx, cy = mx - (q[1] - p[1]) / chord * h, my + (q[0] - p[0]) / chord * h
    pts = arc_points(cx, cy, r, math.atan2(p[1] - cy, p[0] - cx), sweep, tol)
    pts[0], pts[-1] = p, q
    return pts


def spline_points(deg, knots, ctrl, weights, tol):
    if len(knots) != len(ctrl) + deg + 1:
        raise JobError("a SPLINE has a knot count that doesn't match its control points")
    P = [(x * w, y * w, w) for (x, y), w in zip(ctrl, weights)]

    def f(t, k):
        d = [P[j + k - deg] for j in range(deg + 1)]
        for r in range(1, deg + 1):
            for j in range(deg, r - 1, -1):
                lo, hi = knots[j + k - deg], knots[j + 1 + k - r]
                a = 0 if hi == lo else (t - lo) / (hi - lo)
                d[j] = tuple((1 - a) * u + a * v for u, v in zip(d[j - 1], d[j]))
        x, y, w = d[deg]
        return (x / w, y / w)

    pts = []
    for k in range(deg, len(ctrl)):
        if knots[k + 1] > knots[k]:
            piece = flatten(lambda t, k=k: f(t, k), knots[k], knots[k + 1], tol, 4)
            pts += piece if not pts else piece[1:]
    return pts


UNITS = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}
UNIT_NAMES = {"mm": 1.0, "cm": 10.0, "in": 25.4}


def read_dxf(path, units=None, layers=None, tol=0.005):
    """Return (list of point lists in mm with Y up, list of warnings)."""
    raw = Path(path).read_bytes()
    if raw.startswith(b"AutoCAD Binary DXF"):
        raise JobError("this is a binary DXF; save it as an ASCII DXF")
    lines = raw.decode("utf-8", "replace").splitlines()
    pairs = []
    for i in range(0, len(lines) - 1, 2):
        try:
            pairs.append((int(lines[i]), lines[i + 1].strip()))
        except ValueError:
            raise JobError(f"line {i + 1} isn't valid DXF") from None

    scale = UNIT_NAMES[units] if units else None
    section, ents = None, []
    for i, (c, v) in enumerate(pairs):
        if c == 0 and v == "SECTION":
            section = pairs[i + 1][1]
        elif c == 0 and v == "ENDSEC":
            section = None
        elif c == 9 and v == "$INSUNITS" and scale is None:
            code = int(pairs[i + 1][1])
            scale = UNITS.get(code)
            if scale is None and code != 0:
                raise JobError(f"unknown DXF unit code {code}; pass --units")
        elif section == "ENTITIES":
            if c == 0:
                ents.append((v, []))
            elif ents:
                ents[-1][1].append((c, v))
    if scale is None:
        raise JobError("the DXF doesn't say what its units are; pass --units mm or --units in")
    t = tol / scale

    paths, warnings, skipped, poly = [], [], {}, None
    for kind, d in ents:
        g = {}
        for c, v in d:
            g.setdefault(c, v)
        num = lambda c, default=0.0: float(g.get(c, default))
        if kind == "VERTEX" and poly is not None:
            if not int(g.get(70, 0)) & 16:      # 16 = spline frame point, not on the curve
                poly["v"].append((num(10), num(20), num(42)))
            continue
        if kind == "SEQEND" and poly is not None:
            paths.append(poly_path(poly["v"], poly["closed"], t))
            poly = None
            continue
        if g.get(67) == "1" or (layers and g.get(8) not in layers):
            continue
        if kind in ("LINE", "ARC", "CIRCLE", "LWPOLYLINE", "POLYLINE", "ELLIPSE", "SPLINE") \
                and num(230, 1.0) < 0.999:
            raise JobError(f"a {kind} is mirrored or tilted in 3D; flatten the drawing first")
        if kind == "LINE":
            paths.append([(num(10), num(20)), (num(11), num(21))])
        elif kind == "CIRCLE":
            p = arc_points(num(10), num(20), num(40), 0, 2 * math.pi, t)
            p[-1] = p[0]
            paths.append(p)
        elif kind == "ARC":
            a, b = math.radians(num(50)), math.radians(num(51))
            paths.append(arc_points(num(10), num(20), num(40), a, (b - a) % (2 * math.pi) or 2 * math.pi, t))
        elif kind == "LWPOLYLINE":
            vs = []
            for c, v in d:
                if c == 10:
                    vs.append([float(v), 0.0, 0.0])
                elif c == 20 and vs:
                    vs[-1][1] = float(v)
                elif c == 42 and vs:
                    vs[-1][2] = float(v)
            paths.append(poly_path(vs, int(g.get(70, 0)) & 1, t))
        elif kind == "POLYLINE":
            flags = int(g.get(70, 0))
            if flags & (8 | 16 | 64):
                raise JobError("a POLYLINE is 3D or a mesh; flatten the drawing first")
            poly = {"v": [], "closed": flags & 1}
        elif kind == "ELLIPSE":
            cx, cy, mx, my, ratio = num(10), num(20), num(11), num(21), num(40)
            a, b = num(41, 0), num(42, 2 * math.pi)
            if b <= a:
                b += 2 * math.pi
            f = lambda u: (cx + mx * math.cos(u) - my * ratio * math.sin(u),
                           cy + my * math.cos(u) + mx * ratio * math.sin(u))
            p = flatten(f, a, b, t, 16)
            if b - a > 2 * math.pi - 1e-6:
                p[-1] = p[0]
            paths.append(p)
        elif kind == "SPLINE":
            xs = [float(v) for c, v in d if c == 10]
            ys = [float(v) for c, v in d if c == 20]
            ws = [float(v) for c, v in d if c == 41] or [1.0] * len(xs)
            if not xs:
                raise JobError("a SPLINE has only fit points; convert it to a polyline first")
            paths.append(spline_points(int(num(71)), [float(v) for c, v in d if c == 40],
                                       list(zip(xs, ys)), ws, t))
        elif kind == "INSERT":
            raise JobError("the drawing uses blocks (INSERT); explode them first")
        elif kind != "POINT":
            skipped[kind] = skipped.get(kind, 0) + 1
    for k, n in skipped.items():
        warnings.append(f"{n} {k} item(s) in the DXF are NOT cut; convert them to lines if you need them")
    paths = [[(x * scale, y * scale) for x, y in p] for p in paths if len(p) > 1]
    if not paths:
        raise JobError("found nothing to cut in the DXF" + (" on those layers" if layers else ""))
    return paths, warnings


def poly_path(vs, closed, tol):
    vs = [tuple(v) for v in vs]
    if closed and vs:
        vs.append(vs[0])
    out = [vs[0][:2]] if vs else []
    for a, b in zip(vs, vs[1:]):
        out += bulge_points(a[:2], b[:2], a[2], tol)[1:]
    return out


# ---------------------------------------------------------------- SVG reading

PX = 25.4 / 96         # mm, the size SVG gives a bare "px"
SVG_UNITS = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6}
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def mat_mul(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def svg_transform(text):
    m = (1, 0, 0, 1, 0, 0)
    text = text or ""
    if re.sub(r"\w+\s*\([^)]*\)|[\s,]", "", text):
        raise JobError(f"can't read the SVG transform '{text[:60]}'")
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text):
        v = [float(x) for x in re.findall(NUM, args)]
        try:
            if name == "matrix":
                a, b, c, d, e, f = v
                t = (a, b, c, d, e, f)
            elif name == "translate":
                t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
            elif name == "scale":
                t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
            elif name == "rotate":
                c, s = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
                x, y = v[1:3] if len(v) > 2 else (0, 0)
                t = (c, s, -s, c, x - c * x + s * y, y - s * x - c * y)
            elif name == "skewX":
                t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
            elif name == "skewY":
                t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
            else:
                raise ValueError
        except (ValueError, IndexError):
            raise JobError(f"can't read the SVG transform '{name}({args})'") from None
        m = mat_mul(m, t)
    return m


def svg_arc(p, rx, ry, rot, large, sweep, q):
    """SVG's endpoint arc as a function of 0..1."""
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0 or p == q:
        return lambda t: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    dx, dy = (p[0] - q[0]) / 2, (p[1] - q[1]) / 2
    x, y = c * dx + s * dy, -s * dx + c * dy
    k = math.sqrt(max(1, (x / rx) ** 2 + (y / ry) ** 2))
    rx, ry = rx * k, ry * k
    n = (rx * ry) ** 2 - (rx * y) ** 2 - (ry * x) ** 2
    k = math.sqrt(max(0, n / ((rx * y) ** 2 + (ry * x) ** 2))) * (-1 if large == sweep else 1)
    cx, cy = k * rx * y / ry, -k * ry * x / rx
    a0 = math.atan2((y - cy) / ry, (x - cx) / rx)
    a1 = math.atan2((-y - cy) / ry, (-x - cx) / rx)
    d = (a1 - a0) % (2 * math.pi)
    if not sweep:
        d -= 2 * math.pi
    ox, oy = c * cx - s * cy + (p[0] + q[0]) / 2, s * cx + c * cy + (p[1] + q[1]) / 2

    def f(t):
        u, v = rx * math.cos(a0 + d * t), ry * math.sin(a0 + d * t)
        return (c * u - s * v + ox, s * u + c * v + oy)
    return f


def svg_path(d, curve):
    """Turn path data into subpaths. curve(f) flattens f(0..1) into output points."""
    tok = re.findall(r"[A-Za-z]|" + NUM, d)
    if re.sub(r"[A-Za-z]|" + NUM + r"|[\s,]", "", d):
        raise JobError("an SVG path has characters that can't be read")
    subs, cur, i, cmd = [], [], 0, ""
    pos = start = (0.0, 0.0)
    ctrl = None             # last control point, for the smooth commands

    def num():
        nonlocal i
        if i >= len(tok) or tok[i].isalpha():
            raise JobError("an SVG path ends too early")
        i += 1
        return float(tok[i - 1])

    def flag():             # arc flags may be packed together, like "01"
        nonlocal i
        t = tok[i] if i < len(tok) else ""
        if t[:1] not in ("0", "1"):
            raise JobError("an SVG arc has a bad flag")
        if len(t) == 1:
            i += 1
        else:
            tok[i] = t[1:]
        return t[0] == "1"

    def pt(rel):
        x, y = num(), num()
        return (x + pos[0], y + pos[1]) if rel else (x, y)

    while i < len(tok):
        if tok[i].isalpha():
            cmd = tok[i]
            i += 1
            if cmd not in "MmLlHhVvCcSsQqTtAaZz" or (i == 1 and cmd not in "Mm"):
                raise JobError(f"an SVG path has an unexpected '{cmd}'")
        elif cmd in "Zz":
            raise JobError("an SVG path has numbers after a close")
        rel, op = cmd.islower(), cmd.upper()
        if op == "Z":
            if cur:
                if pos != start:
                    cur += curve(lambda t, p=pos: (p[0] + (start[0] - p[0]) * t, p[1] + (start[1] - p[1]) * t), True)[1:]
                cur[-1] = cur[0]
                subs.append(cur)
            cur, pos, ctrl = [], start, None
            continue
        if op == "M":
            if len(cur) > 1:
                subs.append(cur)
            cur, ctrl = [], None
            pos = start = pt(rel)
            cmd = "l" if rel else "L"
            continue
        p, straight, new_ctrl = pos, False, None
        if op in "LHV":
            if op == "L":
                q = pt(rel)
            elif op == "H":
                q = (num() + (p[0] if rel else 0), p[1])
            else:
                q = (p[0], num() + (p[1] if rel else 0))
            f, straight = (lambda t: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)), True
        elif op in "CS":
            if op == "C":
                a = pt(rel)
            else:
                a = (2 * p[0] - ctrl[1][0], 2 * p[1] - ctrl[1][1]) if ctrl and ctrl[0] == "C" else p
            b, q = pt(rel), pt(rel)
            f = lambda t: tuple((1 - t) ** 3 * p[k] + 3 * (1 - t) ** 2 * t * a[k]
                                + 3 * (1 - t) * t * t * b[k] + t ** 3 * q[k] for k in (0, 1))
            new_ctrl = ("C", b)
        elif op in "QT":
            if op == "Q":
                a = pt(rel)
            else:
                a = (2 * p[0] - ctrl[1][0], 2 * p[1] - ctrl[1][1]) if ctrl and ctrl[0] == "Q" else p
            q = pt(rel)
            f = lambda t: tuple((1 - t) ** 2 * p[k] + 2 * (1 - t) * t * a[k] + t * t * q[k] for k in (0, 1))
            new_ctrl = ("Q", a)
        else:
            rx, ry, rot = num(), num(), num()
            large, sweep = flag(), flag()
            q = pt(rel)
            f = svg_arc(p, rx, ry, rot, large, sweep, q)
        piece = curve(f, straight)
        cur += piece if not cur else piece[1:]
        pos, ctrl = q, new_ctrl
    if len(cur) > 1:
        subs.append(cur)
    return subs


def read_svg(path, units=None, layers=None, tol=0.005):
    """Return (list of point lists in mm with Y up, list of warnings)."""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        raise JobError(f"this isn't a readable SVG: {e}") from None
    tag = lambda e: e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""
    if tag(root) != "svg":
        raise JobError("this isn't an SVG file")

    def size(name):
        m = re.fullmatch(rf"\s*({NUM})\s*(mm|cm|in|pt|pc)\s*", root.get(name) or "")
        return float(m[1]) * SVG_UNITS[m[2]] if m else None

    box = [float(v) for v in re.findall(NUM, root.get("viewBox") or "")]
    w, h = size("width"), size("height")
    if units:
        scale = PX if units == "px" else UNIT_NAMES[units]
    elif len(box) == 4 and (w or h) and box[2] > 0 and box[3] > 0:
        sx, sy = w and w / box[2], h and h / box[3]
        if sx and sy and abs(sx / sy - 1) > 0.002:
            raise JobError(f"the SVG's page size stretches it unevenly ({sx:.4f} and {sy:.4f} mm per unit); "
                           "fix the page size or pass --units")
        scale = sx or sy
    elif w or h:
        scale = PX          # real page size, no viewBox: the SVG standard says 96 units per inch
    else:
        raise JobError("the SVG doesn't say its real-world size; pass --units with what one SVG unit is "
                       "(mm, cm, in, or px for 96 per inch)")

    out, warnings, skipped = [], [], {}
    hidden = {"defs", "symbol", "clipPath", "mask", "pattern", "marker", "metadata", "title", "desc",
              "style", "namedview", "script", "linearGradient", "radialGradient", "filter"}
    label = "{http://www.inkscape.org/namespaces/inkscape}label"

    def walk(e, m, on):
        t = tag(e)
        style = (e.get("style") or "").replace(" ", "")
        if t in hidden or not t or "display:none" in style or e.get("display") == "none" \
                or "visibility:hidden" in style or e.get("visibility") == "hidden":
            return
        if "transform:" in style:
            raise JobError("the SVG positions shapes with CSS transforms; save it as plain SVG")
        on = on or not layers or e.get("id") in layers or e.get(label) in layers
        m = mat_mul(m, svg_transform(e.get("transform")))
        put = lambda p: (m[0] * p[0] + m[2] * p[1] + m[4], -(m[1] * p[0] + m[3] * p[1] + m[5]))

        def curve(f, straight=False):
            if straight:
                return [put(f(0)), put(f(1))]
            return flatten(lambda u: put(f(u)), 0.0, 1.0, tol)

        def v(name, default=0.0):
            s = (e.get(name) or "").strip()
            if not s:
                return default
            if re.fullmatch(NUM + r"(px)?", s):
                return float(s.removesuffix("px"))
            raise JobError(f"an SVG <{t}> has {name}='{s}'; save it with plain numbers")

        if t in ("svg", "g", "a", "switch"):
            if t == "svg" and e is not root:
                raise JobError("the SVG has another SVG nested inside it; ungroup it first")
            for c in e:
                walk(c, m, on)
            return
        if not on:
            return
        d = None
        if t == "path":
            d = e.get("d") or ""
        elif t == "line":
            d = f"M{v('x1')} {v('y1')}L{v('x2')} {v('y2')}"
        elif t in ("polyline", "polygon"):
            n = re.findall(NUM, e.get("points") or "")
            if len(n) >= 4:
                d = "M" + " ".join(n[:len(n) // 2 * 2]) + ("Z" if t == "polygon" else "")
        elif t in ("circle", "ellipse"):
            rx, ry = (v("r"), v("r")) if t == "circle" else (v("rx"), v("ry"))
            x, y = v("cx"), v("cy")
            if rx > 0 and ry > 0:
                d = f"M{x - rx} {y}A{rx} {ry} 0 0 1 {x + rx} {y}A{rx} {ry} 0 0 1 {x - rx} {y}Z"
        elif t == "rect":
            x, y, a, b = v("x"), v("y"), v("width"), v("height")
            rx, ry = v("rx", None), v("ry", None)
            rx, ry = rx if rx is not None else ry or 0, ry if ry is not None else rx or 0
            rx, ry = min(rx, a / 2), min(ry, b / 2)
            if a > 0 and b > 0:
                if rx > 0 and ry > 0:
                    k = f"a{rx} {ry} 0 0 1 "
                    d = (f"M{x + rx} {y}H{x + a - rx}{k}{rx} {ry}V{y + b - ry}{k}{-rx} {ry}"
                         f"H{x + rx}{k}{-rx} {-ry}V{y + ry}{k}{rx} {-ry}Z")
                else:
                    d = f"M{x} {y}h{a}v{b}h{-a}Z"
                if len(box) == 4 and abs(a - box[2]) < 1e-6 and abs(b - box[3]) < 1e-6:
                    warnings.append("a rectangle the size of the whole page WILL be cut; delete it if it's a background")
        elif t == "use":
            raise JobError("the SVG uses clones (<use>); unlink the clones first")
        else:
            skipped[t] = skipped.get(t, 0) + 1
        if d:
            out.extend(svg_path(d, curve))

    walk(root, (scale, 0, 0, scale, 0, 0), False)
    for k, n in skipped.items():
        warnings.append(f"{n} <{k}> item(s) in the SVG are NOT cut; convert them to paths if you need them")
    if not out:
        raise JobError("found nothing to cut in the SVG" + (" on those layers" if layers else ""))
    return out, warnings


def read_drawing(path, units=None, layers=None):
    ext = Path(path).suffix.lower()
    if ext == ".svg":
        return read_svg(path, units, layers)
    if ext != ".dxf":
        raise JobError("the drawing must be a .dxf or .svg file")
    if units == "px":
        raise JobError("--units px is only for SVG files")
    return read_dxf(path, units, layers)


# ---------------------------------------------------------------- geometry

def clean(pts, tol=1e-4):
    out = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, out[-1]) > tol:
            out.append(p)
    return out


def join_paths(paths):
    """Chain loose pieces end to end. Returns (closed contours without repeated end, open ones)."""
    closed, loose = [], []
    for p in paths:
        p = clean(p)
        if len(p) < 2:
            continue
        if len(p) > 3 and math.dist(p[0], p[-1]) < JOIN:
            closed.append(p[:-1])
        else:
            loose.append(p)
    ends = [(p[0], i) for i, p in enumerate(loose)] + [(p[-1], i) for i, p in enumerate(loose)]
    for e, _ in ends:
        if sum(math.dist(e, o) < JOIN for o, _ in ends) > 2:
            raise JobError(f"three or more lines meet at drawing point ({e[0]:.2f}, {e[1]:.2f}) mm; "
                           "the outline is ambiguous")
    opened = []
    while loose:
        cur = loose.pop()
        grew = True
        while grew and not (len(cur) > 3 and math.dist(cur[0], cur[-1]) < JOIN):
            grew = False
            for i, q in enumerate(loose):
                for tail, piece in ((True, q), (True, q[::-1]), (False, q), (False, q[::-1])):
                    if tail and math.dist(cur[-1], piece[0]) < JOIN:
                        cur = cur + piece[1:]
                    elif not tail and math.dist(cur[0], piece[-1]) < JOIN:
                        cur = piece[:-1] + cur
                    else:
                        continue
                    loose.pop(i)
                    grew = True
                    break
                if grew:
                    break
        if len(cur) > 3 and math.dist(cur[0], cur[-1]) < JOIN:
            closed.append(cur[:-1])
        else:
            opened.append(cur)
    return closed, opened


def area(p):
    a = np.asarray(p)
    x, y = a[:, 0], a[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def inside(pt, poly):
    x, y = pt
    r = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            r = not r
    return r


def box_of(p):
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def apart(a, b, gap=0.0):
    """True if two boxes are more than gap apart, so nothing in them can touch."""
    return a[0] > b[2] + gap or b[0] > a[2] + gap or a[1] > b[3] + gap or b[1] > a[3] + gap


def crossing(P, Q, same=False):
    """First place where the segments of P cross those of Q (closed point lists), or None."""
    if not same and apart(box_of(P), box_of(Q)):
        return None
    A, B = np.asarray(P), np.roll(np.asarray(P), -1, 0)
    C, D = np.asarray(Q), np.roll(np.asarray(Q), -1, 0)
    r, s = B - A, D - C
    n = len(C)
    for i in range(len(A)):
        den = r[i, 0] * s[:, 1] - r[i, 1] * s[:, 0]
        w = C - A[i]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (w[:, 0] * s[:, 1] - w[:, 1] * s[:, 0]) / den
            u = (w[:, 0] * r[i, 1] - w[:, 1] * r[i, 0]) / den
        hit = (np.abs(den) > 1e-12) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)
        if same:
            hit[[i, (i + 1) % n, (i - 1) % n]] = False
        if hit.any():
            return tuple(A[i] + r[i] * t[int(np.argmax(hit))])
    return None


def trim_seam(poly, reach=0.1):
    """Cut off the tiny overlap left when a drawing's outline overshoots where it closes."""
    n = len(poly)
    if n < 8:
        return poly
    step = [math.dist(poly[i], poly[(i + 1) % n]) for i in range(n)]
    for a in range(min(6, n // 3)):
        for b in range(n - 1, max(n - 7, 2 * n // 3), -1):
            if (b + 1) % n == a:
                continue
            p, q, r, s = poly[a], poly[a + 1], poly[b], poly[(b + 1) % n]
            den = (q[0] - p[0]) * (s[1] - r[1]) - (q[1] - p[1]) * (s[0] - r[0])
            if abs(den) < 1e-15:
                continue
            t = ((r[0] - p[0]) * (s[1] - r[1]) - (r[1] - p[1]) * (s[0] - r[0])) / den
            u = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / den
            if 0 <= t <= 1 and 0 <= u <= 1:
                extra = sum(step[:a]) + t * step[a] + (1 - u) * step[b] + sum(step[b + 1:])
                if extra <= reach:
                    x = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
                    return clean([x] + poly[a + 1:b + 1])
    return poly


def offset(poly, d):
    """Move a closed contour outwards by d (inwards if negative), keeping sharp corners."""
    if abs(d) < EPS:
        return list(poly)
    sgn = 1 if area(poly) > 0 else -1
    n = len(poly)
    nrm = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        L = math.dist(a, b)
        nrm.append((sgn * (b[1] - a[1]) / L, -sgn * (b[0] - a[0]) / L))
    out, owner = [], []
    for i, p in enumerate(poly):
        n1, n2 = nrm[i - 1], nrm[i]
        k = 1 + n1[0] * n2[0] + n1[1] * n2[1]
        if k > 0.3:
            out.append((p[0] + (n1[0] + n2[0]) / k * d, p[1] + (n1[1] + n2[1]) / k * d))
            owner.append((i, i))
        else:               # very sharp corner: cut the tip off instead of a long spike
            out += [(p[0] + n1[0] * d, p[1] + n1[1] * d), (p[0] + n2[0] * d, p[1] + n2[1] * d)]
            owner += [(i, None), (None, i)]
    start = {o[1]: q for o, q in zip(owner, out) if o[1] is not None}
    end = {o[0]: q for o, q in zip(owner, out) if o[0] is not None}
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        q0, q1 = start[i], end[(i + 1) % n]
        if (b[0] - a[0]) * (q1[0] - q0[0]) + (b[1] - a[1]) * (q1[1] - q0[1]) <= 0:
            raise JobError(f"the kerf is too wide for a detail near X{a[0]:.2f} Y{a[1]:.2f}")
    x = crossing(out, out, same=True)
    if x:
        raise JobError(f"the kerf offset makes the outline cross itself near X{x[0]:.2f} Y{x[1]:.2f}")
    return out


def along(pts, dists):
    """Insert points at the given distances. Returns (points, distance of each point)."""
    s = [0.0]
    for a, b in zip(pts, pts[1:]):
        s.append(s[-1] + math.dist(a, b))
    for d in dists:
        i = int(np.searchsorted(s, d))
        if i < len(s) and abs(s[i] - d) < 1e-5 or i > 0 and abs(s[i - 1] - d) < 1e-5:
            continue
        if not 0 < d < s[-1]:
            raise JobError("a tab or soft start falls outside its outline")
        a, b = pts[i - 1], pts[i]
        t = (d - s[i - 1]) / (s[i] - s[i - 1])
        pts = pts[:i] + [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)] + pts[i:]
        s = s[:i] + [d] + s[i:]
    return pts, s


# ---------------------------------------------------------------- toolpath

@dataclass
class Path_:
    pts: list            # first point is where the laser starts
    tabs: tuple = ()     # (start, end) distances along pts
    s: Settings = None   # this path's own settings, if they differ from the job's
    via: tuple = ()      # places the head goes through, laser off, on its way here


def rotate_to(poly, i, p):
    """Closed walk of poly starting and ending at p, which lies on edge i."""
    rest = poly[i + 1:] + poly[:i + 1]
    return clean([p] + rest + [p])


def lead_in(poly, others, length, into_inside):
    """Pick a start on a straight stretch and add a square lead-in on the scrap side."""
    n = len(poly)
    sgn = 1 if area(poly) > 0 else -1
    here = box_of(poly)
    others = [o for o in others if not apart(here, box_of(o), length + 1)]
    edges = sorted(range(n), key=lambda i: -math.dist(poly[i], poly[(i + 1) % n]))
    for L in (length, length / 2, length / 4):
        if L < 0.25:
            break
        for i in edges[:60]:
            a, b = poly[i], poly[(i + 1) % n]
            e = math.dist(a, b)
            m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            side = -1 if into_inside else 1
            nx, ny = side * sgn * (b[1] - a[1]) / e, -side * sgn * (b[0] - a[0]) / e
            s = (m[0] + nx * L, m[1] + ny * L)
            if inside(s, poly) != into_inside or not all(0 <= c <= BED for c in s):
                continue
            # keep the start, and the metal around it, clear of every finished edge
            clear = min(L, 0.5) * 0.9
            if any(seg_dist(s, p, q) < clear for o in [poly] + others for p, q in zip(o, o[1:] + o[:1])):
                continue
            near = (m[0] + nx * 1e-3, m[1] + ny * 1e-3)
            if any(crossing([near, s], o) for o in [poly] + others):
                continue
            return [s] + rotate_to(poly, i, m), L
    raise JobError(f"no room for a {length:g} mm lead-in on the outline near "
                   f"X{poly[0][0]:.1f} Y{poly[0][1]:.1f}; try a shorter --lead")


def corner_lead_in(poly, others, length):
    """Start at an outside corner, running straight into the first side. None if no corner has room.

    The head slows at a corner anyway, so this avoids an extra slow spot in the middle of a side.
    """
    n = len(poly)
    sgn = 1 if area(poly) > 0 else -1
    here = box_of(poly)
    others = [o for o in others if not apart(here, box_of(o), length + 1)]
    for i in sorted(range(n), key=lambda i: -math.dist(poly[i], poly[(i + 1) % n]))[:60]:
        z, a, b = poly[i - 1], poly[i], poly[(i + 1) % n]
        turn = math.atan2(b[1] - a[1], b[0] - a[0]) - math.atan2(a[1] - z[1], a[0] - z[0])
        turn = sgn * ((turn + math.pi) % (2 * math.pi) - math.pi)
        if not math.radians(45) <= turn <= math.radians(135):
            continue
        e = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / e, (b[1] - a[1]) / e
        s, near = (a[0] - ux * length, a[1] - uy * length), (a[0] - ux * 1e-3, a[1] - uy * 1e-3)
        if inside(s, poly) or not all(0 <= c <= BED for c in s):
            continue
        clear = min(length, 0.5) * 0.6
        if any(seg_dist(s, p, q) < clear for o in [poly] + others for p, q in zip(o, o[1:] + o[:1])):
            continue
        if any(crossing([near, s], o) for o in [poly] + others):
            continue
        return [s] + poly[i:] + poly[:i] + [a]
    return None


def place_tabs(pts, lead, count, size, avoid_start):
    """Spread tabs evenly on straight stretches, using curves only if there's no room."""
    try:
        return tabs_at(pts, lead, count, size, avoid_start, 1)
    except JobError:
        return tabs_at(pts, lead, count, size, avoid_start, 20)


def tabs_at(pts, lead, count, size, avoid_start, max_turn):
    _, s = along(pts, ())
    total = s[-1] - lead
    bad = [(lead - EPS, lead + avoid_start), (s[-1] - 1 - size, s[-1] + 1)]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        turn = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])
        if abs((turn + math.pi) % (2 * math.pi) - math.pi) > math.radians(max_turn):
            bad.append((s[i] - 1 - size, s[i] + 1))
    tabs = []
    for k in range(count):
        want = lead + total * (k + 0.5) / count - size / 2
        for step in range(4000):
            d = want + (step + 1) // 2 * (0.1 if step % 2 else -0.1)
            if d > lead and d + size < s[-1] and not any(a < d < b for a, b in bad) \
                    and not any(a - size - 2 < d < b + 2 for a, b in tabs):
                tabs.append((d, d + size))
                break
        else:
            raise JobError(f"no room for {count} tabs of {size:g} mm on one of the outlines")
    return tuple(sorted(tabs))


def plan(paths, at, kerf=0.0, lead=0.0, overcut=0.0, tabs=0, tab_size=0.5, soft_len=0.0, corner=False):
    """Drawing paths (mm, Y up) -> ordered list of Path_ in machine coordinates, plus notes."""
    notes = []
    xs = [x for p in paths for x, _ in p]
    ys = [y for p in paths for _, y in p]
    x0, y1 = min(xs), max(ys)
    paths = [[(x - x0 + at[0], y1 - y + at[1]) for x, y in p] for p in paths]
    size = (max(xs) - x0, y1 - min(ys))

    closed, opened = join_paths(paths)
    trimmed = [trim_seam(c) for c in closed]
    count = sum(t is not c for t, c in zip(trimmed, closed))
    if count:
        notes.append(f"trimmed a tiny overlap (under 0.1 mm) where {count} outline(s) close")
    closed = trimmed
    uniq = []
    for c in closed:
        same = any(abs(abs(area(c)) - abs(area(u))) < 0.01 and
                   all(min(math.dist(p, q) for q in u) < 0.01 for p in c[:4]) for u in uniq)
        if same:
            notes.append(f"dropped a duplicate outline near X{c[0][0]:.1f} Y{c[0][1]:.1f}")
        else:
            uniq.append(c)
    closed = uniq
    for i, c in enumerate(closed):
        x = crossing(c, c, same=True)
        if x:
            raise JobError(f"an outline crosses itself near X{x[0]:.2f} Y{x[1]:.2f}")
        for o in closed[i + 1:]:
            x = crossing(c, o)
            if x:
                raise JobError(f"two outlines touch or cross near X{x[0]:.2f} Y{x[1]:.2f}")
    parents = [[j for j, o in enumerate(closed) if j != i and inside(c[0], o)] for i, c in enumerate(closed)]
    hole = [len(p) % 2 == 1 for p in parents]

    shifted = [offset(c, -kerf / 2 if h else kerf / 2) for c, h in zip(closed, hole)]
    for i, c in enumerate(shifted):
        for o in shifted[i + 1:]:
            if crossing(c, o):
                raise JobError(f"parts are closer together than the kerf near X{c[0][0]:.1f} Y{c[0][1]:.1f}")

    ready, short, bare = {}, [], []
    for i, c in enumerate(shifted):
        others = shifted[:i] + shifted[i + 1:]
        used = 0.0
        if lead:
            pts, used = None, lead
            if corner and not hole[i]:
                pts = corner_lead_in(c, others, lead)
                if not pts:
                    notes.append(f"no corner to start from on the outline near X{c[0][0]:.1f} Y{c[0][1]:.1f}; "
                                 "it starts partway along instead")
            if not pts:
                try:
                    pts, used = lead_in(c, others, lead, hole[i])
                except JobError:
                    if not hole[i]:
                        raise
                    pts, used = c + [c[0]], 0.0         # a cutout too narrow for one: start on the line
            if not used:
                bare.append(i)
            elif used < lead:
                short.append(used)
        else:
            pts = c + [c[0]]
        t = ()
        if tabs and not hole[i]:
            t = place_tabs(pts, used, tabs, tab_size, max(1.0, soft_len + 0.5, overcut + 0.5))
        if overcut:
            loop = pts[1:] if used else pts
            if overcut >= along(loop, ())[1][-1]:
                raise JobError("the overcut is longer than one of the outlines")
            ext, s = along(loop, (overcut,))
            pts = pts + [p for p, d in zip(ext, s) if 1e-5 < d <= overcut + 1e-5]
        ready[i] = Path_(pts, t)
    if short:
        notes.append(f"lead-in shortened on {len(short)} narrow outline(s), to {min(short):g} mm at the least")
    if bare:
        notes.append(f"no room for a lead-in in {len(bare)} tiny cutout(s), so they start right on the line: "
                     + ", ".join(f"X{shifted[i][0][0]:.1f} Y{shifted[i][0][1]:.1f}" for i in bare[:5]))
    if opened:
        notes.append(f"{len(opened)} open line(s) are cut as drawn, with no kerf offset, lead-in or tabs: "
                     + ", ".join(f"({p[0][0]:.1f}, {p[0][1]:.1f}) to ({p[-1][0]:.1f}, {p[-1][1]:.1f})"
                                 for p in opened[:5]))

    # open lines first, then always the inside of a part before its outline, nearest next
    order, pos = [], (0.0, 0.0)
    todo = [Path_(p) for p in opened]
    while todo:
        p = min(todo, key=lambda q: math.dist(pos, q.pts[0]))
        todo.remove(p)
        order.append(p)
        pos = p.pts[-1]
    left = set(ready)
    while left:
        free = [i for i in left if not any(i in parents[j] for j in left)]
        i = min(free, key=lambda k: math.dist(pos, ready[k].pts[0]))
        left.remove(i)
        order.append(ready[i])
        pos = ready[i].pts[-1]
    notes.insert(0, f"{size[0]:.2f} x {size[1]:.2f} mm, {len(closed)} closed outline(s) "
                    f"({sum(hole)} hole(s)), {len(opened)} open line(s)")
    return order, notes


# ---------------------------------------------------------------- G-code writing

# Copied from Studio's own jobs. The accessory codes match the purifier and fan on this machine.
# {sp} is a trailing space Studio writes; spelled out so an editor can't strip it.
HEAD = """# HJGCode Version = 2025121514
# date={date}
# version=1.9.11
# algorithmVersion=
# gc={{"size":{{"w":610,"h":610}}}}
# gc={{"offset":{{"x":0,"y":0}}}}
# gc={{"start":{{"x":0,"y":0.0000}}}}
# gc={{"keys":["x","y"],"rm":1,"is3DMode":false}}
# timeConfig={{"vectorAccel":420,"bitmapAccel":3200,"thresholdAngle":174}}
G90
G0 F3000
# HJ003 HEAD
M110 X1Y1{sp}
G198 P84 "M9033 V75"
G198 P85 "M9401 D2 V500"
M9064 B3
G198 P70 "M9064 B3"
G198 P78 "M9064 B3"
M9039 C2
G198 P69 "M9039 C2"
G198 P76 "M9039 V100"
G198 P76 "M9043 H28 I28 J28 K28 L28 M28"
G0 F9600
# blockConfig={{"isVector": true}}

G17
"""
BLOCK_HEAD = "# processing path \n" + """
# HJ003 VECTOR HEAD





# blockConfig={"isVector":true,"powerFactor":1}
"""
BLOCK_TAIL = "# HJ003 VECTOR TAIL\n\n\n\n"


def pm(percent):
    return round(percent * 10)


def corner_spans(pts, s):
    """Where the laser is turned down: (start, end) distances round each sharp corner, and before the end, where the head slows.

    They're as long as the head takes to slow from full speed at 1000 mm/s2, the figure in Studio's time estimate.
    The start of the cut is left at full power, so it gets through."""
    if not s.corner_duty or s.corner_duty >= s.duty:
        return []
    reach, d, at = max(0.5, s.speed ** 2 / 2000), 0.0, []
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        d += math.dist(a, b)
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        if abs(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])) > math.radians(30):
            at.append(d)
    whole = d + math.dist(pts[-2], pts[-1])
    out, first = [], max(1.0, s.soft_len)
    for c in (*at, whole):
        a, b = max(first, c - reach), min(whole, c + reach)
        if b - a < 0.01:
            continue
        if out and a <= out[-1][1] + 0.2:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def write_gcode(order, job: Settings, date=None):
    date = date or datetime.datetime.now().strftime("%Y_%m_%d_%H_%M_%S")
    out = [HEAD.format(date=date, sp=" ")]
    xy = lambda p: f"X{p[0]:.4f} Y{p[1]:.4f}"
    full = lambda f: f" S{pm(s.power)} F{round(f * 60)} H{s.hz} E{pm(s.duty)}"
    for k, path in enumerate(order):
        s = path.s or job
        low = corner_spans(path.pts, s)
        whole = sum(math.dist(a, b) for a, b in zip(path.pts, path.pts[1:]))
        cuts = [d for t in path.tabs for d in t] + ([s.soft_len] if s.soft_len else []) + [d for t in low for d in t if d < whole - 1e-5]
        pts, dist = along(path.pts, cuts)
        out.append(BLOCK_HEAD)
        for p in (*(path.via if k else ()), pts[0]):
            out.append(f"G0 {xy(p)} F9600\n")
        if k == 0:
            out.append("G200.3 A1\n")
        for p in s.pierces:
            # letters mean different things here: S duty, F frequency, W power, T ms
            out.append(f"G200.4 S1 D{p.height:.2f}\n"
                       f"G200.1 S{pm(p.duty)} F{p.hz} W{pm(p.power)} T{p.ms} C1 I800\n"
                       f"G4 P{p.delay}\n")
        soft = s.soft_len > 0
        out.append(f"G200.4 S1 D{(s.soft_height if soft and s.soft_height else s.height):.2f}\n")
        tail = full(s.soft_speed if soft else s.speed)
        now, tab, was = s.duty, False, 0.0
        for p, d in zip(pts[1:], dist[1:]):
            want = s.corner_duty if any(a < (was + d) / 2 < b for a, b in low) else s.duty
            if want != now and not tab:
                tail, now = tail.split(" E")[0] + f" E{pm(want)}", want
            was = d
            out.append(f"G1 {xy(p)}{tail}\n")
            tail = ""
            if soft and abs(d - s.soft_len) < 1e-4:
                if s.soft_height:
                    out.append(f"G200.4 S1 D{s.height:.2f}\n")
                tail, soft = f" F{round(s.speed * 60)}", False
            if any(abs(d - a) < 2e-5 for a, _ in path.tabs):
                out.append(f"# breakPointStart\nG1 {xy(p)} E0\n")
                tab = True
            if any(abs(d - b) < 2e-5 for _, b in path.tabs):
                out.append(f"# breakPointEnd\nG0 {xy(p)} F9600\n")
                tail, tab, now = full(s.speed), False, s.duty
        out.append(BLOCK_TAIL)
    top = min(y for path in order for _, y in path.pts)
    out.append(f"G200.5 T0 Z0 F6000 \nG200.3 A0\nG0 Y{max(0, top - 20):.3f} F9600\n# HJ003 TAIL\nG4 P0.1\n\n")
    return "".join(out).replace("\n", "\r\n").encode("ascii")


# ---------------------------------------------------------------- independent check and preview

ALLOWED = {re.sub(r"\s+$", "", x) for x in HEAD.replace("{sp}", "").split("\n") if x and not x.startswith("#")}


def check(data: bytes):
    """Re-read finished G-code and refuse anything unexpected. Returns the moves it will make."""
    pos, on, follow, duty, power, speed = None, False, False, 0, 0, 0
    moves, pierces = [], []
    for n, line in enumerate(data.decode("ascii").split("\r\n"), 1):
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        fail = lambda why: JobError(f"internal check failed at G-code line {n} ({line}): {why}")
        if line in ALLOWED or line in ("G200.5 T0 Z0 F6000", "G4 P0.1"):
            continue
        if line in ("G200.3 A1", "G200.3 A0"):
            follow = line.endswith("1")
            continue
        if re.fullmatch(r"G4 P\d+", line):
            continue
        if m := re.fullmatch(r"G200\.4 S1 D(\d+\.\d\d)", line):
            if not follow or not 0.1 <= float(m[1]) <= 20:
                raise fail("bad follow height")
            continue
        if m := re.fullmatch(r"G200\.1 S(\d+) F(\d+) W(\d+) T(\d+) C1 I800", line):
            if not follow or int(m[1]) > 1000 or int(m[3]) > 1000 or int(m[4]) > 5000:
                raise fail("bad pierce values")
            pierces.append(pos)
            continue
        m = re.fullmatch(r"(G[01])(?: X(-?[\d.]+))?(?: Y(-?[\d.]+))?(?: S(\d+))?(?: F(\d+))?(?: H(\d+))?(?: E(\d+))?", line)
        if not m or not (m[2] or m[3]):
            raise fail("unknown command")
        new = (float(m[2]) if m[2] else pos[0], float(m[3]) if m[3] else pos[1])
        if not all(0 <= c <= BED for c in new):
            raise fail("outside the 610 x 610 mm bed")
        if m[1] == "G1":
            if not follow:
                raise fail("cutting move without height following")
            power = int(m[4]) if m[4] else power
            speed = int(m[5]) if m[5] else speed
            duty = int(m[7]) if m[7] else duty
            if not on and not m[4]:
                raise fail("first cutting move has no power value")
            if not (0 < power <= 1000 and 0 <= duty <= 1000 and 60 <= speed <= 24000):
                raise fail("power, duty or speed out of range")
            on = True
            moves.append(("tab" if duty == 0 else "cut", pos, new, speed / 60))
        else:
            if m[4]:
                raise fail("rapid move with power")
            if pos is not None:
                moves.append(("rapid", pos, new, 160.0))
            on = False
        pos = new
    if follow:
        raise JobError("internal check failed: height following is left on at the end")
    return moves, pierces


def preview(moves, pierces, path):
    """SVG drawn from the finished G-code, not from the drawing."""
    pts = [p for k, a, b, _ in moves if k != "rapid" for p in (a, b)]
    x0, y0 = min(p[0] for p in pts) - 5, min(p[1] for p in pts) - 5
    w, h = max(p[0] for p in pts) + 5 - x0, max(p[1] for p in pts) + 5 - y0
    u = max(w, h) / 600
    fast = max(v for k, _, _, v in moves if k == "cut")
    style = {"cut": ("#0b62d6", 1.5, ""), "slow": ("#e07b00", 2.5, ""), "tab": ("#d11", 4, ""),
             "rapid": ("#999", 0.7, f'stroke-dasharray="{4 * u:.3f}"')}
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.3f} {y0:.3f} {w:.3f} {h:.3f}" '
         f'width="{w / max(w, h) * 1000:.0f}" height="{h / max(w, h) * 1000:.0f}">',
         f'<rect x="{x0:.3f}" y="{y0:.3f}" width="{w:.3f}" height="{h:.3f}" fill="#fff"/>']
    prev = "rapid"
    for k, a, b, v in moves:
        c, wd, extra = style["slow" if k == "cut" and v < fast - 0.01 else k]
        s.append(f'<line x1="{a[0]:.4f}" y1="{a[1]:.4f}" x2="{b[0]:.4f}" y2="{b[1]:.4f}" '
                 f'stroke="{c}" stroke-width="{wd * u:.4f}" stroke-linecap="round" {extra}/>')
        if prev == "rapid" and k == "cut" and a not in pierces:
            s.append(f'<circle cx="{a[0]:.4f}" cy="{a[1]:.4f}" r="{3 * u:.4f}" fill="#0a8a3a"/>')
        prev = k
    s += [f'<circle cx="{p[0]:.4f}" cy="{p[1]:.4f}" r="{4 * u:.4f}" fill="#b000b0"/>' for p in pierces]
    Path(path).write_text("\n".join(s + ["</svg>"]), encoding="utf-8")


# ---------------------------------------------------------------- command line

def main(argv=None):
    ap = argparse.ArgumentParser(description="DXF or SVG to MetalFab G-code. Writes files only; never talks to the cutter.")
    ap.add_argument("drawing", help=".dxf or .svg file")
    ap.add_argument("--at", nargs=2, type=float, required=True, metavar=("X", "Y"),
                    help="bed position of the part's top-left corner, mm, as shown in Studio")
    ap.add_argument("--preset", required=True, choices=PRESETS)
    ap.add_argument("--units", choices=[*UNIT_NAMES, "px"], help="what one drawing unit is, overriding the file")
    ap.add_argument("--layer", action="append", help="cut only this layer (repeatable)")
    ap.add_argument("--speed", type=float, help="mm/s")
    ap.add_argument("--power", type=float, help="%%")
    ap.add_argument("--duty", type=float, help="%%")
    ap.add_argument("--hz", type=int)
    ap.add_argument("--height", type=float, help="follow height, mm")
    ap.add_argument("--kerf", type=float, help="full width of the cut slot, mm (half is applied per side)")
    ap.add_argument("--lead", type=float, help="lead-in length, mm, placed on the scrap side")
    ap.add_argument("--start", choices=["side", "corner"],
                    help="where outer outlines start: mid-side as Studio does, or at a corner (needs --lead)")
    ap.add_argument("--overcut", type=float, default=0, help="mm to run past the start")
    ap.add_argument("--tabs", type=int, default=0, help="tabs on each outer outline")
    ap.add_argument("--tab-size", type=float, default=0.5, help="mm")
    ap.add_argument("--soft", nargs=2, type=float, metavar=("MM", "SPEED"), help="slow start: distance and mm/s")
    ap.add_argument("--soft-height", type=float, default=0, help="follow height during the slow start, mm")
    ap.add_argument("--pierce", nargs=6, type=float, action="append", default=[],
                    metavar=("POWER%", "MS", "HEIGHT", "DUTY%", "HZ", "DELAY_MS"), help="repeat for a second level")
    ap.add_argument("-o", "--out", help="output file (default: the drawing name with .gcode.txt)")
    a = ap.parse_args(argv)

    s, manual, source, path = PRESETS[a.preset]
    if a.start == "corner" and a.lead == 0:
        raise JobError("--start corner needs a --lead")
    for k, v in path.items():       # anything typed on the command line wins over the preset
        if getattr(a, k) is None:
            setattr(a, k, v)
    if not a.lead:
        a.start = "side"
    over = {k: v for k, v in dict(speed=a.speed, power=a.power, duty=a.duty, hz=a.hz, height=a.height).items()
            if v is not None}
    s = replace(s, **over, pierces=tuple(Pierce(p[0], round(p[1]), p[2], p[3], round(p[4]), round(p[5]))
                                         for p in a.pierce))
    if a.soft:
        s = replace(s, soft_len=a.soft[0], soft_speed=a.soft[1], soft_height=a.soft_height)
    if len(s.pierces) > 2:
        raise JobError("Studio only has two pierce levels")
    if not (1 <= s.speed <= 400 and 0 < s.power <= 100 and 0 < s.duty <= 100):
        raise JobError("speed must be 1 to 400 mm/s, power and duty 0 to 100 %")
    if min(a.kerf, a.lead, a.overcut, a.tabs, a.tab_size) < 0:
        raise JobError("kerf, lead, overcut and tabs can't be negative")

    paths, notes = read_drawing(a.drawing, a.units, a.layer)
    order, more = plan(paths, a.at, a.kerf, a.lead, a.overcut, a.tabs, a.tab_size, s.soft_len, a.start == "corner")
    data = write_gcode(order, s)
    moves, pierces = check(data)
    out = Path(a.out) if a.out else Path(a.drawing).with_suffix(".gcode.txt")
    svg = out.with_name(out.name.replace(".gcode.txt", "").removesuffix(".txt") + ".preview.svg")
    out.write_bytes(data)
    preview(moves, pierces, svg)

    length = lambda k: sum(math.dist(p, q) for m, p, q, _ in moves if m == k)
    for line in more + notes:
        print("-", line)
    print(f"- {len(order)} cut(s), {length('cut'):.0f} mm cutting, {length('rapid'):.0f} mm travel, "
          f"{sum(m[0] != 'rapid' for m in moves)} moves, {len(data)} bytes")
    print(f"- {s.power:g}% power, {s.speed:g} mm/s, {s.hz} Hz, {s.duty:g}% duty, {s.height:g} mm height")
    print(f"- kerf {a.kerf:g} mm, lead-in {a.lead:g} mm, outlines start "
          f"{'at a corner' if a.start == 'corner' else 'partway along a side'}")
    print(f"- preset from {source}")
    print(f"SET BY HAND: {manual['gas']} at {manual['psi']} PSI, focus {manual['focus']}, {manual['nozzle']} nozzle")
    if manual["psi"] > MAX_PSI:
        print(f"WARNING: {manual['psi']} PSI is over your compressor's {MAX_PSI} PSI limit")
    print("wrote", out)
    print("wrote", svg)


if __name__ == "__main__":
    try:
        main()
    except JobError as e:
        sys.exit(f"NOT WRITTEN: {e}")
