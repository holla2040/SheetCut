"""Reading LightBurn projects, PDF and Illustrator files. Only the lines come in: text must be outlines already
(LightBurn keeps its own). Shapes are lists of paths as in drawio.py: mm, Y down.

Needs nothing but Python. The PDF reader looks at the first page only, and knows paths, form objects and hidden layers.
"""
import base64
import re
import xml.etree.ElementTree as ET
import zlib

from drawio import g, joined, line, moved, node

PT = 25.4 / 72
TOO_MANY = 100_000
MAX_DATA = 200_000_000          # bytes a file may unpack to


def times(m, n):
    """Matrix that applies n first, then m."""
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return (a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f)


def put(m):
    a, b, c, d, e, f = m
    return lambda x, y: (a * x + c * y + e, b * x + d * y + f)


# ------------------------------------------------------------ LightBurn

NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def read_lightburn(text):
    if "<!ENTITY" in text:
        raise g.JobError("this file uses entities, which aren't supported")
    try:
        root = ET.fromstring(re.sub(r"<\?xml.*?\?>", "", text.lstrip("\ufeff"), count=1, flags=re.S).encode("utf8"))
    except ET.ParseError as e:
        raise g.JobError(f"this isn't a readable LightBurn file: {e}") from None
    if root.tag != "LightBurnProject":
        raise g.JobError("this isn't a LightBurn project")
    # stored X runs right and Y up; a "mirrored" axis is one whose zero is on the other side of that machine
    base = (-1 if root.get("MirrorX") == "True" else 1, 0, 0, 1 if root.get("MirrorY") == "True" else -1, 0, 0)
    verts, prims, shapes, left = {}, {}, [], {}
    skip = lambda what: left.__setitem__(what, left.get(what, 0) + 1)

    def lists(s):
        v, p = s.findtext("VertList"), s.findtext("PrimList")
        i, j = s.get("VertID"), s.get("PrimID")
        if v and i is not None:
            verts[i] = v
        if p and j is not None:
            prims[j] = p
        return v or verts.get(i), p or prims.get(j)

    def corners(s):         # older files have an element for each point instead of one list
        V = [f"V{v.get('vx')} {v.get('vy')}" + "".join(f"{k}{v.get(k)}" for k in ("c0x", "c0y", "c1x", "c1y") if v.get(k)) for v in s.findall("V")]
        P = [f"{p.get('T')}{p.get('p0')} {p.get('p1')}" for p in s.findall("P")]
        return "".join(V), "".join(P)

    def path(s, m):
        v, p = lists(s)
        if not v:
            v, p = corners(s)
        if not v:
            return []
        P = []
        for one in v.split("V")[1:]:
            xy = re.match(rf"\s*({NUM})[ ,]+({NUM})", one)
            if not xy:
                raise g.JobError("a point in the LightBurn file couldn't be read")
            h = {k: float(n) for k, n in re.findall(rf"(c[01][xy])({NUM})", one[xy.end():])}
            x, y = float(xy[1]), float(xy[2])
            P.append((x, y, h))
        at = lambda i: P[i][:2]

        def handle(i, k):   # a lone c0x1 stands for "no handle"
            x, y, h = P[i]
            return (h[k + "x"], h.get(k + "y", y)) if k + "y" in h else (x, y)
        if (p or "").strip() in ("", "LineClosed", "LineOpen"):
            n = len(P)
            prim = [("L", i, (i + 1) % n) for i in range(n if (p or "").strip() == "LineClosed" else n - 1)]
        else:
            prim = [(k, int(a), int(b)) for k, a, b in re.findall(r"([LB])(\d+)\s+(\d+)", p)]
        if any(not (0 <= a < len(P) and 0 <= b < len(P)) for _, a, b in prim):
            raise g.JobError("a line in the LightBurn file points to a missing point")
        out, run = [], []
        for k, a, b in prim:
            if run and run[-1][2] != a:
                out.append(run)
                run = []
            run.append((k, a, b))
        if run:
            out.append(run)
        got = []
        for run in out:
            segs = [line(at(a), at(b)) if k == "L" else (at(a), handle(a, "c0"), handle(b, "c1"), at(b)) for k, a, b in run]
            shut = len(run) > 1 and run[0][1] == run[-1][2]
            got.append(moved(joined(segs, shut), put(m)))
        return got

    def walk(s, m, depth):
        if len(shapes) > TOO_MANY or depth > 40:
            raise g.JobError("the LightBurn file has too many shapes")
        kind = s.get("Type")
        own = tuple(float(v) for v in (s.findtext("XForm") or "1 0 0 1 0 0").split())
        if len(own) != 6:
            raise g.JobError("a shape in the LightBurn file has no readable position")
        M = times(m, own)
        if kind == "Group":
            for c in s.findall("Children/Shape") or s.findall("Shape"):
                walk(c, M, depth + 1)
            return
        tool = int(s.get("CutIndex") or 0) >= 30
        if kind == "Text":
            b = s.find("BackupPath")
            lists(b) if b is not None else None
            if b is None:
                return skip("text without outlines")
            if tool:
                return skip("shape on a tool layer")
            bm = tuple(float(v) for v in (b.findtext("XForm") or "1 0 0 1 0 0").split())
            got = path(b, times(m, bm))         # the backup's place already includes the text's own
        elif kind == "Path":
            got = path(s, M)
        elif kind == "Ellipse":
            got = [moved(oval(float(s.get("Rx")), float(s.get("Ry"))), put(M))]
        elif kind == "Rect":
            got = [moved(rectangle(float(s.get("W")), float(s.get("H")), float(s.get("Cr") or 0)), put(M))]
        else:
            return skip({"Bitmap": "picture"}.get(kind, f"{kind} item"))
        if tool:
            return skip("shape on a tool layer")
        got = [p for p in got if len(p["n"]) > 1]
        if got:
            shapes.append(got)
    for s in root.findall("Shape"):
        walk(s, base, 0)
    if not shapes:
        raise g.JobError("found nothing to cut in the LightBurn file")
    return shapes, [f"left out {n} x {what}" for what, n in left.items()] + ["LightBurn's speeds and powers aren't used"]


K = 0.5522847498307936


def oval(a, b):
    h, v = K * a, K * b
    return {"closed": True, "n": [[a, 0, a, -v, a, v], [0, b, h, b, -h, b], [-a, 0, -a, v, -a, -v], [0, -b, -h, -b, h, -b]]}


def rectangle(w, h, r=0.0):
    """Centered on zero. A radius below zero bites the corners out instead."""
    x, y, q = w / 2, h / 2, min(abs(r), w / 2, h / 2)
    if q < 1e-9:
        return {"closed": True, "n": [node(*p) for p in ((-x, -y), (x, -y), (x, y), (-x, y))]}
    n = []
    for cx, cy, sx, sy in ((x, -y, -1, 1), (x, y, -1, -1), (-x, y, 1, -1), (-x, -y, 1, 1)):
        p, e = (cx + sx * q, cy), (cx, cy + sy * q)
        if sx * sy > 0:
            p, e = e, p
        if r > 0:           # handles lean toward the corner
            c, d = [tuple(v + (w - v) * K for v, w in zip(t, (cx, cy))) for t in (p, e)]
        else:
            m = (cx + sx * q, cy + sy * q)
            c, d = [tuple(v + (w - v) * K for v, w in zip(t, m)) for t in (p, e)]
        n += [[*p, *p, *c], [*e, *d, *e]]
    out = [n[0]]
    for q in n[1:]:
        if abs(q[0] - out[-1][0]) + abs(q[1] - out[-1][1]) < 1e-9:
            out[-1] = [*out[-1][:4], *q[4:]]
        else:
            out.append(q)
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) + abs(out[0][1] - out[-1][1]) < 1e-9:
        out[0][2:4] = out.pop()[2:4]
    return {"closed": True, "n": out}


# ------------------------------------------------------------ paths as PDF and Illustrator draw them

class Pen:
    """Collects lines and curves until they're painted."""

    def __init__(self):
        self.subs, self.at, self.shapes = [], None, []

    def move(self, x, y):
        self.at = (x, y)
        self.subs.append([[], False, self.at])

    def _add(self, seg):
        if not self.subs:
            raise g.JobError("a line starts nowhere")
        if self.subs[-1][1]:            # carrying on after a close starts again from the same corner
            self.move(*self.subs[-1][2])
            seg = (self.at, *seg[1:]) if seg[1] != seg[0] else line(self.at, seg[3])
        self.subs[-1][0].append(seg)
        self.at = seg[3]

    def line(self, x, y):
        if self.at is None:
            return self.move(x, y)
        self._add(line(self.at, (x, y)))

    def curve(self, *v):
        if self.at is None:
            raise g.JobError("a curve starts nowhere")
        self._add((self.at, tuple(v[:2]), tuple(v[2:4]), tuple(v[4:])))

    def close(self):
        if self.subs:
            self.subs[-1][1], self.at = True, self.subs[-1][2]

    def paint(self, m, fill):
        got = []
        for segs, shut, start in self.subs:
            segs = [s for s in segs if s[0] != s[3] or s[1] != s[0]]
            if not segs:
                continue
            shut = shut or fill and len(segs) > 1
            if shut and (abs(segs[-1][3][0] - start[0]) + abs(segs[-1][3][1] - start[1])) > 1e-6:
                segs.append(line(segs[-1][3], start))
            p = moved(joined(segs, shut), put(m))
            if len(p["n"]) > 1:
                got.append(p)
        if got:
            self.shapes.append(got)
            if len(self.shapes) > TOO_MANY:
                raise g.JobError("the file has too many shapes")
        self.drop()

    def drop(self):
        self.subs, self.at = [], None


# ------------------------------------------------------------ PDF

class Name(str):
    pass


class Ref(tuple):
    pass


SPACE, STOP = b"\0\t\n\f\r ", b"()<>[]{}/%"


class Reader:
    """Values out of PDF text: numbers, /Names, (strings), [lists], <<dictionaries>>, references and operators."""

    def __init__(self, data, at=0):
        self.d, self.i = data, at

    def gap(self):
        d, n = self.d, len(self.d)
        while self.i < n:
            if d[self.i] in SPACE:
                self.i += 1
            elif d[self.i] == 37:
                while self.i < n and d[self.i] not in b"\r\n":
                    self.i += 1
            else:
                return True
        return False

    def next(self, refs=True, depth=0):
        """One value, or an operator as bytes. None at the end."""
        if depth > 60:
            raise g.JobError("the PDF is nested too deeply")
        if not self.gap():
            return None
        d, c = self.d, self.d[self.i:self.i + 1]
        if c == b"/":
            m = re.compile(rb"/([^\0\t\n\f\r ()<>\[\]{}/%]*)").match(d, self.i)
            self.i = m.end()
            return Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda h: bytes([int(h[1], 16)]), m[1]).decode("latin1"))
        if d[self.i:self.i + 2] == b"<<":
            self.i += 2
            out = {}
            while True:
                k = self.next(refs, depth + 1)
                if k is None or k == b">>":
                    return out
                out[k if isinstance(k, str) else str(k)] = v = self.next(refs, depth + 1)
                if v == b">>":
                    return out
        if d[self.i:self.i + 2] == b">>":
            self.i += 2
            return b">>"
        if c == b"[":
            self.i += 1
            out = []
            while (v := self.next(refs, depth + 1)) not in (None, b"]"):
                out.append(v)
            return out
        if c == b"(":
            return self.string()
        if c == b"<":
            e = d.find(b">", self.i)
            h = re.sub(rb"[^0-9A-Fa-f]", b"", d[self.i:e if e > 0 else None])
            self.i = e + 1 if e > 0 else len(d)
            return ("s", bytes.fromhex((h + b"0" * (len(h) % 2)).decode()))
        if c in b"]{})" or c == b">":
            self.i += 1
            return c
        m = re.compile(rb"[^\0\t\n\f\r ()<>\[\]{}/%]+").match(d, self.i)
        self.i = m.end()
        w = m[0]
        if w[:1] in b"+-.0123456789":
            try:
                v = float(w) if b"." in w else int(w)
            except ValueError:
                return w
            if refs and isinstance(v, int) and v >= 0:
                r = re.compile(rb"\s+(\d+)\s+R(?![A-Za-z0-9])").match(d, self.i)
                if r:
                    self.i = r.end()
                    return Ref((v, int(r[1])))
            return v
        return {b"true": True, b"false": False}.get(w, w)

    def string(self):
        i, deep, d = self.i + 1, 1, self.d
        while i < len(d) and deep:
            if d[i] == 92:
                i += 1
            elif d[i] == 40:
                deep += 1
            elif d[i] == 41:
                deep -= 1
            i += 1
        s, self.i = d[self.i + 1:i - 1], i
        return ("s", s)


class Pdf:
    def __init__(self, data):
        self.d, self.where, self.done, self.trailer, self.spent = data, {}, {}, {}, 0
        # Every object is found by looking for it, so a damaged index doesn't matter. The last copy of one wins.
        packs, born = [], {}
        i, find = 0, re.compile(rb"(?<!\d)(\d{1,10})[\0\t\n\f\r ]+(\d{1,5})[\0\t\n\f\r ]+obj(?![a-z])|\btrailer\b")
        while m := find.search(data, i):
            i = m.end()
            r = Reader(data, i)
            v = r.next()
            if m[0] == b"trailer":
                if isinstance(v, dict):
                    self.trailer.update(v)
                i = max(i, r.i)
                continue
            at = None
            if isinstance(v, dict) and r.gap() and data[r.i:r.i + 6] == b"stream":
                at = r.i + 6
                at += 2 if data[at:at + 2] == b"\r\n" else 1
                n = v.get("Length")
                e = at + n if isinstance(n, int) and re.match(rb"\s*endstream", data[at + n:at + n + 20]) else data.find(b"endstream", at)
                e = len(data) if e < 0 else e
                r.i, at = e, (at, e)
            i = max(i, r.i)
            self.where[int(m[1])], born[int(m[1])] = (v, at), m.start()
            if isinstance(v, dict) and v.get("Type") == "ObjStm":
                packs.append((v, at, m.start()))
            if isinstance(v, dict) and v.get("Type") == "XRef":
                self.trailer.update({k: v[k] for k in ("Root", "Encrypt") if k in v})
        if "Encrypt" in self.trailer:
            raise g.JobError("this PDF is protected; save a copy without protection")
        for v, at, start in packs:
            body = self.unpack(v, at)
            head, first = Reader(body), int(self.get(v.get("First")))
            for _ in range(int(self.get(v.get("N")))):
                n, off = head.next(False), head.next(False)
                if born.get(n, -1) < start:
                    self.where[n], born[n] = (Reader(body, first + off).next(), None), start

    def get(self, v):
        for _ in range(20):
            if not isinstance(v, Ref):
                return v
            v = self.where.get(v[0], (None, None))[0]
        return None

    def stream(self, ref):
        v, at = self.where.get(ref[0], (None, None)) if isinstance(ref, Ref) else (None, None)
        if not at:
            return {}, b""
        return v, self.unpack(v, at)

    def unpack(self, v, at):
        d = self.d[at[0]:at[1]]
        fs, ps = self.get(v.get("Filter")), self.get(v.get("DecodeParms"))
        fs = [] if fs is None else fs if isinstance(fs, list) else [fs]
        ps = ps if isinstance(ps, list) else [ps]
        for k, f in enumerate(map(self.get, fs)):
            p = self.get(ps[k]) if k < len(ps) else None
            if f in ("FlateDecode", "Fl"):
                z = zlib.decompressobj()
                try:
                    d = z.decompress(d, MAX_DATA)
                except zlib.error:
                    raise g.JobError("part of the PDF is damaged") from None
                d = unpredict(d, {k: self.get(q) for k, q in (p or {}).items()})
            elif f in ("ASCII85Decode", "A85"):
                d = base64.a85decode(re.sub(rb"\s|~>.*", b"", d, flags=re.S))
            elif f in ("ASCIIHexDecode", "AHx"):
                h = re.sub(rb"[^0-9A-Fa-f]", b"", d.split(b">")[0])
                d = bytes.fromhex((h + b"0" * (len(h) % 2)).decode())
            else:
                raise g.JobError(f"the PDF is packed in a way this can't read ({f})")
            self.spent += len(d)
            if self.spent > MAX_DATA:
                raise g.JobError("the PDF is too big")
        return d

    def page(self):
        root = self.get(self.trailer.get("Root")) or next((v for v, _ in self.where.values() if isinstance(v, dict) and v.get("Type") == "Catalog"), None)
        p, had, seen = self.get((root or {}).get("Pages")), {}, 0
        while isinstance(p, dict) and isinstance(self.get(p.get("Kids")), list) and seen < 50:
            had.update({k: p[k] for k in ("Resources", "MediaBox", "Rotate") if k in p})
            kids = self.get(p["Kids"])
            p = next((q for q in map(self.get, kids) if isinstance(q, dict) and (q.get("Type") != "Pages" or self.get(q.get("Count")) != 0)), None)
            seen += 1
        if not isinstance(p, dict):
            raise g.JobError("the PDF has no pages")
        return root, {**had, **p}

    def pages(self):
        return sum(isinstance(v, dict) and v.get("Type") == "Page" for v, _ in self.where.values())


def unpredict(d, p):
    if p.get("Predictor", 1) < 10:
        if p.get("Predictor", 1) == 2:
            raise g.JobError("the PDF is packed in a way this can't read")
        return d
    w = (p.get("Columns", 1) * p.get("Colors", 1) * p.get("BitsPerComponent", 8) + 7) // 8
    bpp = max(1, p.get("Colors", 1) * p.get("BitsPerComponent", 8) // 8)
    out, last = bytearray(), bytearray(w)
    for i in range(0, len(d), w + 1):
        kind, row = d[i], bytearray(d[i + 1:i + 1 + w])
        for j in range(len(row)):
            a, b, c = row[j - bpp] if j >= bpp else 0, last[j], last[j - bpp] if j >= bpp else 0
            if kind == 4:
                q = a + b - c
                x, y, z = abs(q - a), abs(q - b), abs(q - c)
                add = a if x <= y and x <= z else b if y <= z else c
            else:
                add = (0, a, b, (a + b) // 2)[kind] if kind < 4 else 0
            row[j] = (row[j] + add) & 255
        out += row
        last = row + bytearray(w - len(row))
    return bytes(out)


def read_pdf(data):
    pdf = Pdf(data)
    root, page = pdf.page()
    get, pen, left = pdf.get, Pen(), {}
    off = set()
    oc = get(root.get("OCProperties")) if root else None
    if isinstance(oc, dict):
        d = get(oc.get("D")) or {}
        if d.get("BaseState") == "OFF":
            on = {tuple(r) for r in get(d.get("ON")) or [] if isinstance(r, Ref)}
            off = {tuple(r) for r in get(oc.get("OCGs")) or [] if isinstance(r, Ref)} - on
        off |= {tuple(r) for r in get(d.get("OFF")) or [] if isinstance(r, Ref)}
    skip = lambda what: left.__setitem__(what, left.get(what, 0) + 1)

    def hidden(r):
        if isinstance(r, Ref) and tuple(r) in off:
            return True
        v = get(r)
        if isinstance(v, dict) and v.get("Type") == "OCMD":
            gs = v.get("OCGs")
            gs = [gs] if isinstance(gs, Ref) and isinstance(get(gs), dict) else get(gs) or []
            return bool(gs) and all(isinstance(x, Ref) and tuple(x) in off for x in gs)
        return False

    def draw(body, res, m, depth):
        if depth > 20:
            raise g.JobError("the PDF is nested too deeply")
        r, args, keep, marks = Reader(body), [], [], []
        res = get(res) or {}
        while (v := r.next(False)) is not None:
            if not isinstance(v, bytes):
                args.append(v)
                if len(args) > 4000:
                    raise g.JobError("the PDF couldn't be read")
                continue
            op, a = v.decode("latin1"), args
            args = []
            shown = not any(marks)
            nums = [x for x in a if isinstance(x, (int, float)) and not isinstance(x, bool)]
            need = {"cm": 6, "m": 2, "l": 2, "c": 6, "v": 4, "y": 4, "re": 4}.get(op)
            if need and len(nums) < need:
                raise g.JobError("a line in the PDF couldn't be read")
            nums = nums[-need:] if need else nums
            if op == "q":
                keep.append(m)
            elif op == "Q":
                m = keep.pop() if keep else m
            elif op == "cm":
                m = times(m, nums)
            elif op == "m":
                pen.move(*nums)
            elif op == "l":
                pen.line(*nums)
            elif op == "c":
                pen.curve(*nums)
            elif op == "v":
                pen.curve(*(pen.at or nums[:2]), *nums)
            elif op == "y":
                pen.curve(*nums, *nums[2:])
            elif op == "h":
                pen.close()
            elif op == "re":
                x, y, w, h = nums
                pen.move(x, y)
                for p in ((x + w, y), (x + w, y + h), (x, y + h)):
                    pen.line(*p)
                pen.close()
            elif op in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*"):
                if op in ("s", "b", "b*"):
                    pen.close()
                pen.paint(m, op not in ("S", "s")) if shown else pen.drop()
            elif op == "n":
                pen.drop()
            elif op in ("BDC", "BMC"):
                prop = a[1] if op == "BDC" and len(a) > 1 else None
                ref = (get(res.get("Properties")) or {}).get(prop) if isinstance(prop, Name) else None
                marks.append(bool(a) and a[0] == "OC" and hidden(ref))
            elif op == "EMC":
                marks and marks.pop()
            elif op in ("Tj", "TJ", "'", '"') and shown:
                skip("text")
            elif op == "BI":            # a picture written in place: jump past its bytes
                e = re.compile(rb"[\s]EI(?=[\s]|$)").search(r.d, r.i)
                r.i = e.end() if e else len(r.d)
                shown and skip("picture")
            elif op == "Do" and a and shown:
                ref = (get(res.get("XObject")) or {}).get(a[0])
                info = get(ref)
                if not isinstance(info, dict) or hidden(info.get("OC")):
                    continue
                if info.get("Subtype") == "Form":
                    draw(pdf.stream(ref)[1], info.get("Resources", res), times(m, get(info.get("Matrix")) or (1, 0, 0, 1, 0, 0)), depth + 1)
                    pen.drop()
                else:
                    skip("picture")

    c = page.get("Contents")
    parts = c if isinstance(c, Ref) and isinstance(get(c), dict) else get(c)
    body = b"\n".join(pdf.stream(x)[1] for x in (parts if isinstance(parts, list) else [parts]))
    k = PT * float(get(page.get("UserUnit")) or 1)
    turn = {0: (k, 0, 0, -k, 0, 0), 90: (0, k, k, 0, 0, 0), 180: (-k, 0, 0, k, 0, 0), 270: (0, -k, -k, 0, 0, 0)}[int(get(page.get("Rotate")) or 0) % 360]
    draw(body, page.get("Resources"), turn, 0)
    if not pen.shapes:
        if b"saved without PDF Content" in body or b"PrivateData" in data and not left:
            raise g.JobError("this Illustrator file was saved without its PDF part. Save it again with Create PDF Compatible File ticked")
        raise g.JobError("found no lines in it" + (f", only {' and '.join(left)}" if left else "") + ". Text must be turned into outlines first")
    return pen.shapes, told(left) + ([f"only the first of {pdf.pages()} pages was opened"] if pdf.pages() > 1 else [])


def told(left):
    return ([f"left out {left['text']} piece(s) of text. Turn text into outlines before saving it"] if left.get("text") else []) + (
        [f"left out {left['picture']} picture(s)"] if left.get("picture") else [])


# ------------------------------------------------------------ old Illustrator files, which are PostScript

def read_ai(data):
    if b"%PDF-" in data[:2000]:
        return read_pdf(data)
    if not data.lstrip().startswith(b"%!PS"):
        raise g.JobError("this isn't an Illustrator drawing")
    a = max(data.find(b"%%EndSetup"), 0)
    e = data.find(b"%%PageTrailer", a)
    e = data.find(b"%%Trailer", a) if e < 0 else e
    body = data[a:e if e > 0 else len(data)]
    if re.search(rb"%AI5_Begin(Raster|Gradient)", body):
        body = re.sub(rb"%AI5_BeginRaster.*?%AI5_EndRaster", b"", body, flags=re.S)
    r, args, pen, left, group, held = Reader(body), [], Pen(), {}, 0, []
    M = (PT, 0, 0, -PT, 0, 0)
    while (v := r.next(False)) is not None:
        if not isinstance(v, bytes):
            args = (args + [v])[-50:]
            continue
        op, args, n = v.decode("latin1"), [], [x for x in args if isinstance(x, (int, float)) and not isinstance(x, bool)]
        need = {"m": 2, "l": 2, "c": 6, "v": 4, "y": 4}.get(op.lower())
        if need and len(n) < need:
            continue
        n = n[-need:] if need else n
        if op == "m":
            pen.move(*n)
        elif op in "lL":
            pen.line(*n)
        elif op in "cC":
            pen.curve(*n)
        elif op in "vV":
            pen.curve(*(pen.at or n[:2]), *n)
        elif op in "yY":
            pen.curve(*n, *n[2:])
        elif op == "*u":
            group += 1
        elif op == "*U":
            group = max(0, group - 1)
            if not group and held:
                pen.shapes.append([p for s in held for p in s])
                held = []
        elif op in ("s", "S", "f", "F", "b", "B"):
            if op.islower():
                pen.close()
            pen.paint(M, op not in "sS")
            if group and pen.shapes:
                held.append(pen.shapes.pop())
        elif op in ("n", "N", "*", "h", "H"):       # not painted: guides and masks
            if op in "nN*":
                pen.drop()
        elif op == "Tx":
            left["text"] = left.get("text", 0) + 1
    if held:
        pen.shapes.append([p for s in held for p in s])
    if not pen.shapes:
        raise g.JobError("found no lines in it. Text must be turned into outlines first")
    return pen.shapes, told(left)
