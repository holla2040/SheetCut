"""Letter outlines from the TrueType fonts installed on this PC, as curves.

A path is {"closed": bool, "n": [node, ...]}; a node is [x, y, inx, iny, outx, outy] with
absolute handle positions (equal to x, y where there is no curve). Y grows downward, as on the bed.
"""
import bisect
import math
import os
import struct
import threading
from functools import lru_cache
from pathlib import Path

import clip

FOLDERS = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
           Path(os.environ.get("LOCALAPPDATA", "~")).expanduser() / "Microsoft/Windows/Fonts"]
if os.name != "nt":
    FOLDERS = [Path.home() / ".local/share/fonts", *sorted(p for p in Path("/usr/share/fonts/truetype").glob("*") if p.is_dir())]
_lock = threading.Lock()


class Font:
    def __init__(self, path, index=0):
        self.d = d = Path(path).read_bytes()
        at = 0
        if d[:4] == b"ttcf":
            at = struct.unpack(">I", d[12 + 4 * index:16 + 4 * index])[0]
        n = self.u16(at + 4)
        self.t = {}
        for i in range(n):
            tag, _, off, size = struct.unpack(">4sIII", d[at + 12 + 16 * i:at + 28 + 16 * i])
            self.t[tag.decode("latin1")] = (off, size)
        if "name" in self.t:
            self.family, self.style = self.names()

    u16 = lambda s, a: int.from_bytes(s.d[a:a + 2], "big")
    i16 = lambda s, a: int.from_bytes(s.d[a:a + 2], "big", signed=True)
    u32 = lambda s, a: int.from_bytes(s.d[a:a + 4], "big")

    def names(self):
        o = self.t["name"][0]
        text = o + self.u16(o + 4)
        got = {}
        for i in range(self.u16(o + 2)):
            r = o + 6 + 12 * i
            plat, lang, which = self.u16(r), self.u16(r + 4), self.u16(r + 6)
            if plat == 3 and which in (1, 2, 16, 17) and (lang == 0x409 or which not in got):
                a = text + self.u16(r + 10)
                got[which] = self.d[a:a + self.u16(r + 8)].decode("utf-16-be", "replace")
        return got.get(16) or got.get(1) or "?", got.get(17) or got.get(2) or "Regular"

    def ready(self):
        if hasattr(self, "cmap"):
            return
        head, hhea = self.t["head"][0], self.t["hhea"][0]
        self.em, self.long = self.u16(head + 18), self.u16(head + 50)
        self.ascent, self.descent = self.i16(hhea + 4), self.i16(hhea + 6)
        self.hm = self.u16(hhea + 34)
        self.count = self.u16(self.t["maxp"][0] + 4)
        self.kern = self.read_kern()
        self.cmap = self.read_cmap()

    def read_cmap(self):
        o = self.t["cmap"][0]
        best = None
        for i in range(self.u16(o + 2)):
            p, e, a = self.u16(o + 4 + 8 * i), self.u16(o + 6 + 8 * i), o + self.u32(o + 8 + 8 * i)
            f = self.u16(a)
            rank = {(3, 10, 12): 4, (0, 4, 12): 3, (3, 1, 4): 2, (0, 3, 4): 1, (3, 0, 4): 0}.get((p, e, f), -1)
            if rank >= 0 and (best is None or rank > best[0]):
                best = (rank, a, f, (p, e) == (3, 0))
        m = {}
        if not best:
            return m
        _, a, f, symbol = best
        if f == 12:
            for i in range(self.u32(a + 12)):
                s, e, g = struct.unpack(">III", self.d[a + 16 + 12 * i:a + 28 + 12 * i])
                for c in range(s, min(e, s + 70000) + 1):
                    m[c] = g + c - s
        else:
            n = self.u16(a + 6) // 2
            for i in range(n):
                end, start = self.u16(a + 14 + 2 * i), self.u16(a + 16 + 2 * n + 2 * i)
                delta, r = self.u16(a + 16 + 4 * n + 2 * i), a + 16 + 6 * n + 2 * i
                ro = self.u16(r)
                for c in range(start, end + 1):
                    if c == 0xFFFF:
                        continue
                    g = (c + delta) & 0xFFFF if ro == 0 else self.u16(r + ro + 2 * (c - start))
                    if ro and g:
                        g = (g + delta) & 0xFFFF
                    if g:
                        m[c] = g
        if symbol:
            m.update({c - 0xF000: g for c, g in list(m.items()) if 0xF000 <= c < 0xF100})
        return m

    # ---- kerning: the pair tables most fonts use
    def cover(self, a):
        if self.u16(a) == 1:
            return {self.u16(a + 4 + 2 * i): i for i in range(self.u16(a + 2))}
        out = {}
        for i in range(self.u16(a + 2)):
            r = a + 4 + 6 * i
            for g in range(self.u16(r), self.u16(r + 2) + 1):
                out[g] = self.u16(r + 4) + g - self.u16(r)
        return out

    def classes(self, a):
        if self.u16(a) == 1:
            s = self.u16(a + 2)
            return {s + i: self.u16(a + 6 + 2 * i) for i in range(self.u16(a + 4))}
        return {g: self.u16(r + 4) for i in range(self.u16(a + 2)) for r in [a + 4 + 6 * i]
                for g in range(self.u16(r), self.u16(r + 2) + 1)}

    def read_kern(self):
        tables = []
        try:
            if "GPOS" in self.t:
                o = self.t["GPOS"][0]
                feats, looks = o + self.u16(o + 6), o + self.u16(o + 8)
                use = set()
                for i in range(self.u16(feats)):
                    if self.d[feats + 2 + 6 * i:feats + 6 + 6 * i] == b"kern":
                        f = feats + self.u16(feats + 6 + 6 * i)
                        use |= {self.u16(f + 4 + 2 * k) for k in range(self.u16(f + 2))}
                for i in sorted(use):
                    k = looks + self.u16(looks + 2 + 2 * i)
                    kind = self.u16(k)
                    for j in range(self.u16(k + 4)):
                        s = k + self.u16(k + 6 + 2 * j)
                        real = kind
                        if kind == 9:
                            real, s = self.u16(s + 2), s + self.u32(s + 4)
                        v1, v2 = self.u16(s + 4), self.u16(s + 6)
                        if real != 2 or not v1 & 4:
                            continue
                        skip = 2 * bin(v1 & 3).count("1")
                        size = 2 * (bin(v1).count("1") + bin(v2).count("1"))
                        cov = self.cover(s + self.u16(s + 2))
                        if self.u16(s) == 1:
                            m = {}
                            for g, c in cov.items():
                                p = s + self.u16(s + 10 + 2 * c)
                                for q in range(self.u16(p)):
                                    r = p + 2 + q * (2 + size)
                                    m[g, self.u16(r)] = self.i16(r + 2 + skip)
                            tables.append(m.get)
                        else:
                            c1, c2 = self.classes(s + self.u16(s + 8)), self.classes(s + self.u16(s + 10))
                            n2 = self.u16(s + 14)
                            tables.append(lambda key, c=cov, a=c1, b=c2, n=n2, s=s, z=size, k=skip:
                                          self.i16(s + 16 + (a.get(key[0], 0) * n + b.get(key[1], 0)) * z + k)
                                          if key[0] in c else None)
            elif "kern" in self.t:
                o = self.t["kern"][0]
                if self.u16(o) == 0 and self.u16(o + 2) and self.u16(o + 8) >> 8 == 0:
                    m = {(self.u16(r), self.u16(r + 2)): self.i16(r + 4) for i in range(self.u16(o + 10)) for r in [o + 18 + 6 * i]}
                    tables.append(m.get)
        except (IndexError, struct.error):
            pass
        return tables

    def pair(self, a, b):
        for t in self.kern:
            v = t((a, b))
            if v is not None:
                return v
        return 0

    def advance(self, g):
        return self.u16(self.t["hmtx"][0] + 4 * min(g, self.hm - 1))

    def glyph(self, g, depth=0):
        """Contours of (x, y, on curve) in font units, Y up."""
        loca, glyf = self.t["loca"][0], self.t["glyf"][0]
        if not 0 <= g < self.count or depth > 6:
            return []
        a, b = ((self.u32(loca + 4 * g), self.u32(loca + 4 * g + 4)) if self.long else
                (2 * self.u16(loca + 2 * g), 2 * self.u16(loca + 2 * g + 2)))
        if a == b:
            return []
        p = glyf + a
        n = self.i16(p)
        p += 10
        if n < 0:
            out = []
            while True:
                flags, sub = self.u16(p), self.u16(p + 2)
                p += 4
                if flags & 1:
                    dx, dy, p = self.i16(p), self.i16(p + 2), p + 4
                else:
                    dx, dy, p = *struct.unpack("bb", self.d[p:p + 2]), p + 2
                if not flags & 2:
                    dx = dy = 0
                m = [1, 0, 0, 1]
                f = lambda q: self.i16(q) / 16384
                if flags & 8:
                    m, p = [f(p), 0, 0, f(p)], p + 2
                elif flags & 0x40:
                    m, p = [f(p), 0, 0, f(p + 2)], p + 4
                elif flags & 0x80:
                    m, p = [f(p), f(p + 2), f(p + 4), f(p + 6)], p + 8
                out += [[(x * m[0] + y * m[2] + dx, x * m[1] + y * m[3] + dy, on) for x, y, on in c]
                        for c in self.glyph(sub, depth + 1)]
                if not flags & 0x20:
                    return out
        ends = [self.u16(p + 2 * i) for i in range(n)]
        p += 2 * n
        p += 2 + self.u16(p)
        count, flags = ends[-1] + 1, []
        while len(flags) < count:
            f = self.d[p]
            p += 1
            flags.append(f)
            if f & 8:
                flags += [f] * self.d[p]
                p += 1
        axes = []
        for short, same in ((2, 16), (4, 32)):
            v, vals = 0, []
            for f in flags[:count]:
                if f & short:
                    v, p = v + (self.d[p] if f & same else -self.d[p]), p + 1
                elif not f & same:
                    v, p = v + self.i16(p), p + 2
                vals.append(v)
            axes.append(vals)
        out, s = [], 0
        for e in ends:
            out.append([(axes[0][i], axes[1][i], bool(flags[i] & 1)) for i in range(s, e + 1)])
            s = e + 1
        return out


def curves(c):
    """One TrueType contour -> nodes with cubic handles, Y down."""
    pts = []
    for i, (x, y, on) in enumerate(c):
        if not on and not c[i - 1][2]:
            pts.append(((x + c[i - 1][0]) / 2, (y + c[i - 1][1]) / 2, True))
        pts.append((x, y, on))
    k = next((i for i, p in enumerate(pts) if p[2]), None)
    if k is None or len(c) < 2:
        return None
    pts = pts[k:] + pts[:k]
    nodes, q = [], None
    for x, y, on in pts + pts[:1]:
        if not on:
            q = (x, y)
            continue
        node = [x, -y, x, -y, x, -y]
        if nodes and q:
            a = nodes[-1]
            a[4], a[5] = a[0] + (q[0] - a[0]) * 2 / 3, a[1] + (-q[1] - a[1]) * 2 / 3
            node[2], node[3] = x + (q[0] - x) * 2 / 3, -y + (-q[1] + y) * 2 / 3
        nodes.append(node)
        q = None
    last = nodes.pop()
    if not nodes:
        return None
    nodes[0][2:4] = last[2:4]
    return {"closed": True, "n": nodes} if len(nodes) > 1 else None


@lru_cache(None)
def _all():
    out = {}
    for folder in FOLDERS:
        for f in sorted(folder.glob("*.tt[fc]")) if folder.is_dir() else ():
            for i in range(8 if f.suffix.lower() == ".ttc" else 1):
                try:
                    if i and i >= int.from_bytes(f.read_bytes()[8:12], "big"):
                        break
                    x = Font(f, i)
                    if "glyf" in x.t and "cmap" in x.t:
                        name = x.family if x.style in ("Regular", "Normal") else f"{x.family} {x.style}"
                        out.setdefault(name, (f, i))
                except (OSError, struct.error, KeyError, IndexError):
                    break
    return out


def names():
    with _lock:
        return sorted(_all(), key=str.lower)


@lru_cache(12)
def load(name):
    if name not in names():
        raise ValueError(f"the font '{name}' isn't on this PC")
    f = Font(*_all()[name])
    f.ready()
    return f


def text(words, font, size, spacing=0.0, line=1.2, align="left", bend=0.0, along=None):
    """Outlines of the text. size = height of a capital H in mm; spacing in mm; bend = total arc in degrees.
    along = {"pts", "closed", "at", "flip", "lift"}: a line to follow instead; "over" is set in it if the text doesn't fit.

    Returns (letters, missing): letters is a list of path lists, one per visible letter.
    """
    f = load(font)
    H = [p[1] for c in f.glyph(f.cmap.get(72, 0)) for p in c]
    k = size / ((max(H) - min(H)) if H and max(H) > min(H) else f.em * 0.7)
    rows, missing = [], set()
    for row in words.split("\n"):
        x, prev, out = 0.0, None, []
        for ch in row:
            g = f.cmap.get(ord(ch))
            if g is None:
                if ch.strip():
                    missing.add(ch)
                g = f.cmap.get(32, 0)
            if prev is not None:
                x += f.pair(prev, g) * k + spacing
            w = f.advance(g) * k
            out.append((g, x, w))
            x, prev = x + w, g
        rows.append((out, x))
    wide = max((w for _, w in rows), default=0)
    letters, place = [], along and follow(along, wide, size, align)
    for r, (row, w) in enumerate(rows):
        shift = {"left": 0, "center": (wide - w) / 2, "right": wide - w}[align]
        for g, x, gw in row:
            got = [c for c in map(curves, f.glyph(g)) if c]
            if not got:
                continue
            dy = r * size * line * 1.4
            if along:
                x0, y0, c, s, up = place(x + shift, gw)

                def put(px, py, x0=x0, y0=y0, c=c, s=s, up=up - dy, gw=gw):
                    u, v = px * k - gw / 2, py * k - up
                    return x0 + u * c - v * s, y0 + u * s + v * c
            elif abs(bend) < 0.1 or wide < 1e-6:
                put = lambda px, py: (px * k + x + shift, py * k + dy)
            else:               # each letter turns as a whole, so its shape isn't distorted
                t = math.radians(bend)
                R = wide / t
                a = (x + shift + gw / 2 - wide / 2) / R
                rr = R - dy
                c, s = math.cos(a), math.sin(a)

                def put(px, py, c=c, s=s, rr=rr, gw=gw, R=R):
                    u, v = px * k - gw / 2, py * k - rr
                    return (u * c - v * s, u * s + v * c + R)
            letters.append([{"closed": True, "n": [[v for i in (0, 2, 4) for v in put(q[i], q[i + 1])] for q in p["n"]]}
                            for p in got])
    return letters, sorted(missing)


def follow(line, wide, size, align):
    """Where each letter goes on a line. A closed one is followed clockwise from its top, so letters stand outside it;
    flipped, they stand inside, read from its bottom. On an open one they stand above it, or hang below."""
    P = [tuple(p) for p in line["pts"]]
    P = [p for i, p in enumerate(P) if not i or math.dist(p, P[i - 1]) > 1e-9]
    up = line["lift"]
    if line["closed"]:
        if P[0] == P[-1]:
            P.pop()
        if (sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(P, P[1:] + P[:1])) < 0) != line["flip"]:     # Y runs down
            P.reverse()
        # the middle of a flat top, not one end of it
        y = (max if line["flip"] else min)(p[1] for p in P)
        X = [p[0] for p in P if abs(p[1] - y) < 1e-6]
        mid = ((min(X) + max(X)) / 2, y)
        i = max((i for i, p in enumerate(P) if abs(p[1] - y) < 1e-6), key=lambda i: P[i][0])
        P = [mid] + P[i:] + P[:i] + [mid]
        P = [p for i, p in enumerate(P) if not i or math.dist(p, P[i - 1]) > 1e-9]
    else:
        if P[-1][0] < P[0][0]:
            P.reverse()
        if line["flip"]:
            up = -size - up
    D = [0.0]
    for a, b in zip(P, P[1:]):
        D.append(D[-1] + math.dist(a, b))
    L = D[-1]
    if L < 1e-6:
        raise ValueError("that line is too short to put text on")
    first = line["at"] + ({"left": 0, "center": -wide / 2, "right": -wide}[align] if line["closed"] else {"left": 0, "center": (L - wide) / 2, "right": L - wide}[align])
    line["over"] = wide > L + 1e-6 if line["closed"] else first < -1e-6 or first + wide > L + 1e-6

    def at(s):
        if line["closed"]:
            s %= L
        i = min(max(bisect.bisect_right(D, s) - 1, 0), len(P) - 2)      # past an end it carries straight on
        t = (s - D[i]) / (D[i + 1] - D[i])
        return P[i][0] + (P[i + 1][0] - P[i][0]) * t, P[i][1] + (P[i + 1][1] - P[i][1]) * t

    def place(x, w):
        a, b, m = at(first + x), at(first + x + w), at(first + x + w / 2)
        d = math.dist(a, b)
        c, s = ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 1e-9 else (1.0, 0.0)
        return *m, c, s, up
    return place
