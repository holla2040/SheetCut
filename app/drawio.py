"""Drawings in and out, keeping curves as curves. Paths are as in fonts.py: mm, Y down."""
import copy
import math
import re
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import metalfab_gcode as g  # noqa: E402

_lock = threading.Lock()


def node(x, y):
    return [x, y, x, y, x, y]


def flatten(path, tol=0.005):
    """A path as points; a closed one doesn't repeat its first point."""
    n, out = path["n"], []
    if not n:
        return out
    for a, b in zip(n, n[1:] + (n[:1] if path["closed"] else [])):
        out.append((a[0], a[1]))
        p, q, r, s = (a[0], a[1]), (a[4], a[5]), (b[2], b[3]), (b[0], b[1])
        if p == q and r == s:
            continue
        d = max(math.hypot(p[0] - 2 * q[0] + r[0], p[1] - 2 * q[1] + r[1]),
                math.hypot(q[0] - 2 * r[0] + s[0], q[1] - 2 * r[1] + s[1]))
        m = min(4000, max(1, math.ceil(math.sqrt(0.75 * d / tol))))
        for i in range(1, m):
            t = i / m
            u = 1 - t
            A, B, C, D = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
            out.append((A * p[0] + B * q[0] + C * r[0] + D * s[0], A * p[1] + B * q[1] + C * r[1] + D * s[1]))
    if not path["closed"]:
        out.append((n[-1][0], n[-1][1]))
    return out


def polyline(pts, closed):
    pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 1e-7]
    if closed and len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-6:
        pts = pts[:-1]
    return {"closed": closed, "n": [node(*p) for p in pts]}


def cubics(f, a=0.0, b=1.0, depth=0):
    """Cubic pieces (p, c1, c2, q) that follow f(a..b). Exact when f is itself a line or Bezier curve."""
    p, u, v, q = (f(a + (b - a) * t) for t in (0, 1 / 3, 2 / 3, 1))
    c = tuple((-5 * p[k] + 18 * u[k] - 9 * v[k] + 2 * q[k]) / 6 for k in (0, 1))
    d = tuple((2 * p[k] - 9 * u[k] + 18 * v[k] - 5 * q[k]) / 6 for k in (0, 1))
    off = 0
    for t in (0.15, 0.5, 0.85):
        w, z = 1 - t, f(a + (b - a) * t)
        off = max(off, math.hypot(*(w ** 3 * p[k] + 3 * w * w * t * c[k] + 3 * w * t * t * d[k] + t ** 3 * q[k] - z[k] for k in (0, 1))))
    if off > 5e-4 and depth < 12:
        m = (a + b) / 2
        return cubics(f, a, m, depth + 1) + cubics(f, m, b, depth + 1)
    return [(p, c, d, q)]


def joined(segs, closed):
    """Cubic pieces end to end -> a path."""
    n = [node(*segs[0][0])]
    for p, c, d, q in segs:
        n[-1][4:6] = c
        n.append([q[0], q[1], d[0], d[1], q[0], q[1]])
    if closed and math.dist(n[0][:2], n[-1][:2]) < 1e-4:
        n[0][2:4] = n[-1][2:4]
        n.pop()
    return {"closed": closed, "n": n}


def line(p, q):
    return (p, p, q, q)


def arc(cx, cy, r, a, sweep):
    m = max(1, math.ceil(abs(sweep) / (math.pi / 4) - 1e-9))
    s = sweep / m
    k = 4 / 3 * math.tan(s / 4) * r
    out = []
    for i in range(m):
        u, v = a + s * i, a + s * (i + 1)
        p, q = (cx + r * math.cos(u), cy + r * math.sin(u)), (cx + r * math.cos(v), cy + r * math.sin(v))
        out.append((p, (p[0] - k * math.sin(u), p[1] + k * math.cos(u)), (q[0] + k * math.sin(v), q[1] - k * math.cos(v)), q))
    return out


def moved(path, f):
    return {"closed": path["closed"], "n": [[v for i in (0, 2, 4) for v in f(q[i], q[i + 1])] for q in path["n"]]}


# ------------------------------------------------------------ reading SVG

def _clones(root):
    """Replace <use> with what it points to."""
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    href = "{http://www.w3.org/1999/xlink}href"
    for turn in range(8):
        found, made = False, 0
        for parent in list(root.iter()):
            for i, e in enumerate(list(parent)):
                if not isinstance(e.tag, str) or e.tag.rsplit("}", 1)[-1] != "use":
                    continue
                found = True
                src = ids.get((e.get("href") or e.get(href) or "").lstrip("#"))
                if src is None:
                    raise g.JobError("the SVG has a clone of something that isn't in the file")
                made += 1
                if made > 5000:
                    raise g.JobError("the SVG has too many clones")
                box = ET.Element("g", {k: v for k, v in e.attrib.items() if k in ("style", "display", "visibility")})
                at = f"translate({e.get('x') or 0} {e.get('y') or 0})"
                box.set("transform", f"{e.get('transform') or ''} {at}".strip())
                c = copy.deepcopy(src)
                if c.tag.rsplit("}", 1)[-1] == "symbol":
                    c.tag = "g"
                box.append(c)
                parent[i] = box
        if not found:
            return
    raise g.JobError("the SVG has clones inside clones inside clones; unlink them first")


def read_svg(text, units=None):
    """-> (list of shapes, each a list of paths; notes)"""
    if "<!ENTITY" in text:
        raise g.JobError("this SVG uses entities, which aren't supported; save it as a plain SVG")
    try:
        root = ET.fromstring(text.lstrip("\ufeff").encode("utf8") if "encoding=" not in text[:200].lower() else
                             re.sub(r"<\?xml.*?\?>", "", text.lstrip("\ufeff"), count=1, flags=re.S).encode("utf8"))
    except ET.ParseError as e:
        raise g.JobError(f"this isn't a readable SVG: {e}") from None
    _clones(root)
    shapes, real = [], g.svg_path

    def keep_curves(d, curve):
        """The proven reader does the work; this notes each piece as a curve on the way past."""
        log = []

        def spy(f, straight=False):
            put = lambda t: curve(lambda u: f(t), True)[0]
            log.append([line(put(0), put(1))] if straight else cubics(put))
            return [log[-1][0][0], log[-1][-1][3]]
        subs = real(d, spy)
        at, paths = 0, []
        for s in subs:
            segs = [q for piece in log[at:at + len(s) - 1] for q in piece]
            at += len(s) - 1
            paths.append(joined(segs, math.dist(segs[0][0], segs[-1][3]) < 1e-4 and len(segs) > 1))
        shapes.append([moved(p, lambda x, y: (x, -y)) for p in paths if len(p["n"]) > 1])
        return subs

    with _lock, tempfile.TemporaryDirectory() as t:
        f = Path(t) / "a.svg"
        ET.ElementTree(root).write(f, encoding="utf8")
        g.svg_path = keep_curves
        try:
            _, notes = g.read_svg(f, units)
        finally:
            g.svg_path = real
    return [s for s in shapes if s], notes


# ------------------------------------------------------------ reading DXF

def read_dxf(text, units=None):
    if text.startswith("AutoCAD Binary DXF"):
        raise g.JobError("this is a binary DXF; save it as an ASCII DXF")
    rows, tags = text.splitlines(), []
    for i in range(0, len(rows) - 1, 2):
        try:
            tags.append((int(rows[i]), rows[i + 1].strip()))
        except ValueError:
            raise g.JobError(f"line {i + 1} isn't valid DXF") from None
    scale = g.UNIT_NAMES[units] if units else None
    section, ents, blocks, block = None, [], {}, None
    for i, (c, v) in enumerate(tags):
        if c == 0 and v == "SECTION":
            section = tags[i + 1][1] if i + 1 < len(tags) else None
        elif c == 0 and v == "ENDSEC":
            section = None
        elif c == 9 and v == "$INSUNITS" and scale is None:
            code = int(tags[i + 1][1])
            scale = g.UNITS.get(code)
            if scale is None and code:
                raise g.JobError(f"unknown DXF unit code {code}; pass --units")
        elif section == "ENTITIES":
            if c == 0:
                ents.append((v, []))
            elif ents:
                ents[-1][1].append((c, v))
        elif section == "BLOCKS":
            if c == 0 and v == "BLOCK":
                block = dict(head=[], ents=[])
            elif c == 0 and v == "ENDBLK" and block:
                blocks[dict(block["head"][::-1]).get(2)] = block
                block = None
            elif block is not None:
                if c == 0:
                    block["ents"].append((v, []))
                else:
                    (block["ents"][-1][1] if block["ents"] else block["head"]).append((c, v))
    if scale is None:
        raise g.JobError("the DXF doesn't say what its units are; pass --units mm or --units in")
    shapes, skipped = [], {}

    def walk(ents, put, depth):
        poly = None
        for kind, d in ents:
            first = dict(d[::-1])
            num = lambda c, default=0.0: float(first.get(c, default))
            segs, closed = None, False
            if poly is not None and kind == "VERTEX":
                if not int(num(70)) & 16:
                    poly[0].append((num(10), num(20), num(42)))
                continue
            if poly is not None and kind == "SEQEND":
                segs, closed, kind, back = bulges(*poly[:2]), poly[1], "POLYLINE", poly[2]
                poly = None
            elif first.get(67) == "1" and depth == 0:
                continue
            elif kind in ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE", "INSERT") and abs(num(210)) + abs(num(220)) > 1e-3:
                raise g.JobError(f"a {kind} is tilted in 3D; flatten the drawing first")
            elif kind == "LINE":
                segs = [line((num(10), num(20)), (num(11), num(21)))]
            elif kind == "CIRCLE":
                segs, closed = arc(num(10), num(20), num(40), 0, 2 * math.pi), True
            elif kind == "ARC":
                a, b = math.radians(num(50)), math.radians(num(51))
                segs = arc(num(10), num(20), num(40), a, (b - a) % (2 * math.pi) or 2 * math.pi)
            elif kind == "ELLIPSE":
                a, b = num(41), num(42, 2 * math.pi)
                b += 2 * math.pi if b <= a else 0
                M, r = (num(11), num(21)), num(40) * (-1 if num(230, 1) < 0 else 1)     # seen from behind, it runs the other way
                segs = [tuple((num(10) + M[0] * x - M[1] * r * y, num(20) + M[1] * x + M[0] * r * y) for x, y in s)
                        for s in arc(0, 0, 1, a, b - a)]
                closed = b - a > 2 * math.pi - 1e-6
            elif kind == "LWPOLYLINE":
                vs = []
                for c, v in d:
                    if c == 10:
                        vs.append([float(v), 0.0, 0.0])
                    elif c == 20 and vs:
                        vs[-1][1] = float(v)
                    elif c == 42 and vs:
                        vs[-1][2] = float(v)
                closed = bool(int(num(70)) & 1)
                segs = bulges(vs, closed)
            elif kind == "POLYLINE":
                if int(num(70)) & (16 | 64):
                    raise g.JobError("a POLYLINE is a mesh; flatten the drawing first")
                poly = ([], bool(int(num(70)) & 1), num(230, 1) < 0 and not int(num(70)) & 8)
                continue
            elif kind == "SPLINE":
                segs, closed = spline(d, num)
            elif kind == "INSERT":
                b = blocks.get(first.get(2))
                if b is None or depth > 8:
                    raise g.JobError("the DXF uses a block that isn't in the file")
                head = dict(b["head"][::-1])
                bx, by = float(head.get(10, 0)), float(head.get(20, 0))
                sx, sy, t = num(41, 1), num(42, 1), math.radians(num(50))
                mirror = -1 if num(230, 1) < 0 else 1
                for i in range(max(1, int(num(70, 1)))):
                    for j in range(max(1, int(num(71, 1)))):
                        ox, oy = i * num(44), j * num(45)

                        def sub(x, y, ox=ox, oy=oy, sx=sx, sy=sy, t=t, ix=num(10), iy=num(20), mirror=mirror):
                            x, y = (x - bx) * sx + ox, (y - by) * sy + oy
                            x, y = x * math.cos(t) - y * math.sin(t) + ix, x * math.sin(t) + y * math.cos(t) + iy
                            return put(x * mirror, y)
                        if len(shapes) > 50000:
                            raise g.JobError("the DXF has too many shapes")
                        walk(b["ents"], sub, depth + 1)
                continue
            elif kind not in ("POINT", "SEQEND", "ATTRIB", "ATTDEF", "VIEWPORT"):
                skipped[kind] = skipped.get(kind, 0) + 1
                continue
            segs = [s for s in segs or [] if math.dist(s[0], s[3]) > 1e-9 or math.dist(s[0], s[1]) > 1e-9]
            if segs:
                # a mirrored entity counts X backwards, except these, which always give their real place (as 3D polylines do)
                flip = -1 if (back if kind == "POLYLINE" else num(230, 1) < 0 and kind not in ("LINE", "ELLIPSE", "SPLINE")) else 1
                closed = closed or (len(segs) > 1 and math.dist(segs[0][0], segs[-1][3]) < 1e-6)
                shapes.append([moved(joined(segs, closed), lambda x, y: put(x * flip, y))])

    walk(ents, lambda x, y: (x * scale, -y * scale), 0)
    if not shapes:
        raise g.JobError("found nothing to cut in the DXF")
    return shapes, [f"{n} {k} item(s) in the DXF were left out; convert them to lines if you need them" for k, n in skipped.items()]


def bulges(vs, closed):
    out = []
    for a, b in zip(vs, vs[1:] + (vs[:1] if closed else [])):
        p, q, c = tuple(a[:2]), tuple(b[:2]), math.dist(a[:2], b[:2])
        if abs(a[2]) < 1e-9 or c < 1e-9:
            out.append(line(p, q))
            continue
        sweep = 4 * math.atan(a[2])
        r = c / (2 * math.sin(abs(sweep) / 2))
        h = r * math.cos(abs(sweep) / 2) * (1 if a[2] > 0 else -1)
        cx, cy = (p[0] + q[0]) / 2 - (q[1] - p[1]) / c * h, (p[1] + q[1]) / 2 + (q[0] - p[0]) / c * h
        s = arc(cx, cy, r, math.atan2(p[1] - cy, p[0] - cx), sweep)
        s[0], s[-1] = (p, *s[0][1:]), (*s[-1][:3], q)
        out += s
    return out


def spline(d, num):
    many = lambda c: [float(v) for k, v in d if k == c]
    P, F = list(zip(many(10), many(20))), list(zip(many(11), many(21)))
    closed = bool(int(num(70)) & 1)
    if not P:
        if len(F) < 2:
            raise g.JobError("a SPLINE has no points")
        return smooth(F, closed), closed
    deg, knots, w = int(num(71)), many(40), many(41) or [1.0] * len(P)
    if len(knots) != len(P) + deg + 1:
        raise g.JobError("a SPLINE has a knot count that doesn't match its control points")
    H = [(x * a, y * a, a) for (x, y), a in zip(P, w)]

    def f(t, k):
        v = [H[j + k - deg] for j in range(deg + 1)]
        for r in range(1, deg + 1):
            for j in range(deg, r - 1, -1):
                lo, hi = knots[j + k - deg], knots[j + 1 + k - r]
                a = 0 if hi == lo else (t - lo) / (hi - lo)
                v[j] = tuple((1 - a) * x + a * y for x, y in zip(v[j - 1], v[j]))
        return v[deg][0] / v[deg][2], v[deg][1] / v[deg][2]
    out = []
    for k in range(deg, len(P)):
        if knots[k + 1] > knots[k]:
            out += cubics(lambda t: f(t, k), knots[k], knots[k + 1])
    return out, closed


def smooth(pts, closed):
    """A curve through all the points."""
    n = len(pts)
    get = lambda i: pts[i % n] if closed else pts[max(0, min(n - 1, i))]
    out = []
    for i in range(n if closed else n - 1):
        a, p, q, b = get(i - 1), get(i), get(i + 1), get(i + 2)
        out.append((p, tuple(p[k] + (q[k] - a[k]) / 6 for k in (0, 1)), tuple(q[k] - (b[k] - p[k]) / 6 for k in (0, 1)), q))
    return out


def read(name, text, units=None):
    ext = Path(name).suffix.lower()
    if units and units not in ("mm", "cm", "in", "px"):
        raise g.JobError("unknown units")
    if ext == ".svg":
        return read_svg(text, units)
    if ext in (".lbrn", ".lbrn2", ".pdf", ".ai"):
        import imports          # it needs this module, so not at the top
        if ext in (".lbrn", ".lbrn2"):
            return imports.read_lightburn(text)
        shapes, notes = (imports.read_pdf if ext == ".pdf" else imports.read_ai)(text.encode("latin1"))      # sent one character per byte
        return shapes, ["it came in at the size it prints; if the drawing is to a scale, resize it"] + notes
    if ext != ".dxf":
        raise g.JobError("open a .dxf, .svg, .lbrn2, .ai or .pdf file")
    if units == "px":
        raise g.JobError("a DXF can't be in pixels")
    return read_dxf(text, units)


# ------------------------------------------------------------ writing

num = lambda v: f"{v:.4f}".rstrip("0").rstrip(".").replace("-0", "0") if abs(v) < 5e-5 else f"{v:.4f}".rstrip("0").rstrip(".")


def path_d(p, dx=0.0, dy=0.0):
    n = p["n"]
    s = f"M{num(n[0][0] - dx)} {num(n[0][1] - dy)}"
    for a, b in zip(n, n[1:] + (n[:1] if p["closed"] else [])):
        if a[4:6] == a[:2] and b[2:4] == b[:2]:
            if b is not n[0]:
                s += f"L{num(b[0] - dx)} {num(b[1] - dy)}"
        else:
            s += "C" + " ".join(num(v) for v in (a[4] - dx, a[5] - dy, b[2] - dx, b[3] - dy, b[0] - dx, b[1] - dy))
    return s + ("Z" if p["closed"] else "")


def extent(shapes):
    P = [q for s in shapes for p in s["paths"] for q in flatten(p, 0.05)]
    if not P:
        raise g.JobError("there is nothing to save")
    xs, ys = [p[0] for p in P], [p[1] for p in P]
    return min(xs), min(ys), max(xs), max(ys)


def write_svg(shapes):
    """shapes: [{"paths": [...], "layer": name, "color": "#rrggbb"}]"""
    x0, y0, x1, y1 = extent(shapes)
    w, h = max(x1 - x0, 0.01), max(y1 - y0, 0.01)
    groups = {}
    for s in shapes:
        groups.setdefault((str(s.get("layer") or "Cut"), s.get("color") or "#ff0000"), []).append(s)
    root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "width": f"{num(w)}mm", "height": f"{num(h)}mm", "viewBox": f"0 0 {num(w)} {num(h)}"})
    for i, ((name, color), ss) in enumerate(groups.items()):
        e = ET.SubElement(root, "g", {"id": f"layer{i + 1}", "fill": "none", "stroke": color, "stroke-width": "0.1"})
        ET.SubElement(e, "title").text = name
        for s in ss:
            ET.SubElement(e, "path", {"d": "".join(path_d(p, x0, y0) for p in s["paths"])})
    return ET.tostring(root, encoding="unicode")


def write_dxf(shapes, tol=0.003):
    """R12 DXF in mm, which everything reads. Curves become fine polylines, plain circles stay circles."""
    x0, _, _, y1 = extent(shapes)
    clean = lambda s: re.sub(r"[^A-Za-z0-9_-]", "_", str(s or "Cut"))[:31] or "Cut"
    names = sorted({clean(s.get("layer")) for s in shapes})
    o = [0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009", 9, "$INSUNITS", 70, 4, 0, "ENDSEC",
         0, "SECTION", 2, "TABLES", 0, "TABLE", 2, "LAYER", 70, len(names)]
    for i, n in enumerate(names):
        o += [0, "LAYER", 2, n, 70, 0, 62, i % 7 + 1, 6, "CONTINUOUS"]
    o += [0, "ENDTAB", 0, "ENDSEC", 0, "SECTION", 2, "ENTITIES"]
    f = lambda v: f"{v:.5f}"
    for s in shapes:
        layer = clean(s.get("layer"))
        for p in s["paths"]:
            pts = [(x - x0, y1 - y) for x, y in flatten(p, tol)]
            c = circle(pts) if p["closed"] and p["n"][0][4:6] != p["n"][0][:2] else None
            if c:
                o += [0, "CIRCLE", 8, layer, 10, f(c[0]), 20, f(c[1]), 30, "0.0", 40, f(c[2])]
            elif len(pts) == 2 and not p["closed"]:
                o += [0, "LINE", 8, layer, 10, f(pts[0][0]), 20, f(pts[0][1]), 30, "0.0", 11, f(pts[1][0]), 21, f(pts[1][1]), 31, "0.0"]
            else:
                o += [0, "POLYLINE", 8, layer, 66, 1, 70, int(p["closed"]), 10, "0.0", 20, "0.0", 30, "0.0"]
                for x, y in pts:
                    o += [0, "VERTEX", 8, layer, 10, f(x), 20, f(y), 30, "0.0"]
                o += [0, "SEQEND", 8, layer]
    o += [0, "ENDSEC", 0, "EOF"]
    return "\n".join(map(str, o)) + "\n"


def circle(pts):
    if len(pts) < 12:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    c, r = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2), (w + h) / 4
    return (*c, r) if abs(w - h) < 0.01 and all(abs(math.dist(p, c) - r) < 0.006 for p in pts) else None
