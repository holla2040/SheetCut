"""The sheet on the bed: its outline, its photo, what has been cut out of it, and the other sheets you've kept.

bed.json is the first sheet, as entered by hand on 2026-12-27, and is never written to. Changes go in jobs/sheets,
one file for each sheet, with the photos and a copy of every file that was really cut.
"""
import itertools
import json
import math
import re
import threading
import time
from pathlib import Path

import planner
import stock

g = planner.g
VERDICTS = ("", "clean", "ridge", "dross", "not cut through")
SAME = (1, 0, 0, 1, 0, 0)


def cut_out(name, moves, **more):
    """A finished job for the bed map: the lines it cut, and the outlines of the metal that came out."""
    flat = lambda ps: [[round(float(v), 3) for q in p for v in q] for p in ps]
    return dict(name=name, lines=[m[2:] for m in planner.lines(moves) if m[0] == "cut"], solid=flat(stock.rings(stock.chains(moves))), **more)


def loop(P):
    return [("cut", p, q, 1) for p, q in itertools.pairwise([*P, P[0]])]


def times(m, n):
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return [a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f]


def outline(pts):
    if not isinstance(pts, list) or not 3 <= len(pts) <= 2000:
        raise g.JobError("a sheet's outline needs at least three corners")
    P = [[planner.number(v, "a corner", -400, 1010) for v in p] for p in pts]
    if any(len(p) != 2 for p in P) or abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(P, P[1:] + P[:1]))) < 200:
        raise g.JobError("that outline has no area")
    return [[round(v, 3) for v in p] for p in P]


def rigid(pairs):
    """The turn and slide that best takes each old point to its new one, and how far off it leaves them.
    Never a stretch: metal doesn't. pairs = [[old x, old y, new x, new y], ...]"""
    P = [[planner.number(v, "a point", -400, 1010) for v in p] for p in pairs]
    n = len(P)
    if n < 2:
        raise g.JobError("it takes two points")
    ax, ay, bx, by = (sum(p[i] for p in P) / n for i in range(4))
    if max(math.hypot(p[0] - ax, p[1] - ay) for p in P) < 10:
        raise g.JobError("those points are too close together; pick two that are far apart")
    s = sum((p[0] - ax) * (p[3] - by) - (p[1] - ay) * (p[2] - bx) for p in P)
    c = sum((p[0] - ax) * (p[2] - bx) + (p[1] - ay) * (p[3] - by) for p in P)
    t = math.atan2(s, c)
    c, s = math.cos(t), math.sin(t)
    m = [c, s, -s, c, bx - c * ax + s * ay, by - s * ax - c * ay]
    off = max(math.hypot(m[0] * p[0] + m[2] * p[1] + m[4] - p[2], m[1] * p[0] + m[3] * p[1] + m[5] - p[3]) for p in P)
    return m, off, math.degrees(t)


class Bed:
    def __init__(self, root, jobs, first=Path(__file__).resolve().parent / "bed.json"):
        self.root, self.jobs, self.first = Path(root), Path(jobs), Path(first)
        self.lock, self.practice, self.trouble, self.keep_pretend = threading.RLock(), [], "", False
        try:
            now = (self.dir / "current.txt").read_text(encoding="utf8").strip()
        except OSError:
            now = "first"
        try:
            self.conf = self.read(now)
        except (OSError, ValueError, KeyError, g.JobError) as e:
            self.trouble = f"The sheet you used last couldn't be opened ({e}). This is the first one. Pick another under Sheet > Switch sheet"
            try:
                self.conf = self.read("first")
            except (OSError, ValueError, KeyError, g.JobError):         # keep the damaged file, and start again from the original under another name
                self.conf = {**self.read("first", self.first), "id": "first-again"}
        self.real = self.read_cuts()

    @property
    def dir(self):
        return self.jobs / "sheets"

    def file(self, key):
        if not re.fullmatch(r"[a-z0-9-]{1,60}", str(key)):
            raise g.JobError("there is no such sheet")
        return self.dir / f"{key}.json"

    def read(self, key, f=None):
        f = f or self.file(key)
        c = json.loads((f if f.exists() or key != "first" else self.first).read_text(encoding="utf8"))
        c = dict(dict(id=key, name="22 ga sheet from 2026-12-27", photo=None, taken="", stock_note=""), **c)
        for i, q in enumerate(c["cuts"]):
            q.setdefault("id", f"c{i}")
        outline(c["stock"])
        return c

    def write(self, conf):
        self.dir.mkdir(parents=True, exist_ok=True)
        for f, text in ((self.file(conf["id"]), json.dumps(conf, indent=1)), (self.dir / "current.txt", conf["id"])):
            tmp = f.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf8")
            tmp.replace(f)

    def change(self, **more):
        """Write first, then show it, so a full disk can't leave the screen ahead of the file."""
        with self.lock:
            conf = {**self.conf, **more}
            self.write(conf)
            self.conf, self.real, self.trouble = conf, self.read_cuts(conf), ""

    # ---- what the screen shows
    def image(self):
        return (self.root / self.conf["photo"]).read_bytes() if self.conf.get("photo") else b""

    def read_cuts(self, conf=None):
        out = []
        for c in (conf or self.conf)["cuts"]:
            if c.get("off"):
                continue
            m = times(c.get("at", SAME), (1, 0, 0, 1, *c.get("move", (0, 0))))
            put = lambda p: (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])
            name = c.get("name") or Path(c.get("file", "")).name
            if "rect" in c:
                x, y, w, h = c["rect"]
                moves = loop([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
            elif "outline" in c:
                moves = loop([tuple(p) for p in c["outline"]])
            else:
                try:
                    moves, _ = g.check((self.root / c["file"]).read_bytes())
                except (OSError, g.JobError, UnicodeDecodeError) as e:
                    out.append(dict(name=f"{name}: can't be shown ({e})", lines=[], solid=[], id=c["id"]))
                    continue
            out.append(cut_out(name, [(k, put(a), put(b), v) for k, a, b, v in moves], id=c["id"]))
        return out

    def practise(self, jobs):
        self.practice = [cut_out(f"Practice cut {i + 1}", j) for i, j in enumerate(jobs)]
        return self.practice

    def used(self, practice=True):
        """Mask of the metal that's gone."""
        P = lambda k: [list(zip(x[::2], x[1::2])) for c in self.real + (self.practice if practice else []) for x in c[k]]
        return stock.used([P("lines")], P("solid"))

    def info(self):
        c = self.conf
        keep = ("id", "name", "when", "result", "note", "verdict", "off", "psi", "set", "layers", "seconds", "found", "file")
        return dict(sheet=dict(id=c["id"], name=c["name"]), cuts=self.real, taken=c["taken"], stock=c["stock"], stock_note=c["stock_note"], photo=bool(c.get("photo")),
                    trouble=self.trouble, history=[dict({k: q[k] for k in keep if k in q}, name=q.get("name") or Path(q.get("file", "")).name) for q in c["cuts"]])

    def list(self):
        keys = {"first", *(f.stem for f in self.dir.glob("*.json"))} if self.dir.is_dir() else {"first"}
        out = []
        for k in sorted(keys):
            try:
                c = self.read(k)
                out.append(dict(id=k, name=c["name"], cuts=sum(not q.get("found") for q in c["cuts"]), now=k == self.conf["id"]))
            except (OSError, ValueError, KeyError, g.JobError):
                out.append(dict(id=k, name=f"{k}: can't be read", bad=True, cuts=0, now=False))
        return out

    # ---- changes
    def do(self, q):
        do = q["do"]
        with self.lock:
            if do == "list":
                return dict(sheets=self.list())
            if do == "new":
                name = str(q["name"]).strip()[:60]
                if not name:
                    raise g.JobError("give the sheet a name")
                key = (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "sheet")[:30] + time.strftime("-%Y%m%d-%H%M%S")
                conf = dict(id=key, name=name, photo=None, taken="", stock=outline(q["stock"]), stock_note="", cuts=[])
                self.write(conf)
                self.conf, self.real, self.practice, self.trouble = conf, [], [], ""
            elif do == "switch":
                conf = self.read(q["id"])
                self.write(conf)
                self.conf, self.practice, self.trouble = conf, [], ""
                self.real = self.read_cuts()
            elif do == "outline":
                self.change(stock=outline(q["stock"]), stock_note="")
            elif do == "align":
                m, off, turn = rigid(q["pairs"])
                if off > 5:
                    raise g.JobError(f"those points are {2 * off:.1f} mm further apart or closer together than before, so one of them isn't the same spot")
                put = lambda p: [round(m[0] * p[0] + m[2] * p[1] + m[4], 3), round(m[1] * p[0] + m[3] * p[1] + m[5], 3)]
                self.change(stock=[put(p) for p in self.conf["stock"]], cuts=[{**c, "at": [round(v, 9) for v in times(m, c.get("at", SAME))]} for c in self.conf["cuts"]])
                return dict(self.info(), off=round(off, 2), turn=round(turn, 2))
            elif do == "photo":
                self.photo(q["jpeg"])
            elif do == "found":
                new = [dict(id=f"f{time.time_ns()}-{i}", name="Hole seen in the snapshot", outline=outline(h), found=True, when=time.strftime("%Y-%m-%d %H:%M")) for i, h in enumerate(q["holes"][:500])]
                kept = [c for c in self.conf["cuts"] if not c.get("found")]
                self.change(cuts=kept + new, **({"stock": outline(q["stock"]), "stock_note": ""} if q.get("stock") else {}))
            elif do == "cut":
                if q["id"] not in [c["id"] for c in self.conf["cuts"]] or q.get("verdict", "") not in VERDICTS:
                    raise g.JobError("that cut isn't on this sheet")
                more = dict(note=str(q.get("note", ""))[:500], verdict=q.get("verdict", ""), off=q.get("off") is True)
                self.change(cuts=[{**c, **more} if c["id"] == q["id"] else c for c in self.conf["cuts"]])
            else:
                raise g.JobError("unknown sheet request")
            return self.info()

    def photo(self, jpeg):
        import base64
        data = base64.b64decode(str(jpeg), validate=True)
        if data[:3] != b"\xff\xd8\xff" or len(data) > 20_000_000:
            raise g.JobError("that isn't a photo")
        self.dir.mkdir(parents=True, exist_ok=True)
        f = self.dir / f"{self.conf['id']}-{time.strftime('%Y%m%d-%H%M%S')}.jpg"
        f.write_bytes(data)
        self.change(photo=str(f.relative_to(self.root).as_posix()), taken=time.strftime("%Y-%m-%d %H:%M"))

    def record(self, job, result, pretend):
        """Write down a real cut, as soon as it ends. A job that was stopped partway counts as all cut, to be safe."""
        if pretend and not self.keep_pretend:
            return
        with self.lock:
            stamp = time.strftime("%Y-%m-%d %H%M%S")
            d = self.dir / "cuts"
            d.mkdir(parents=True, exist_ok=True)
            f = d / f"{stamp} {re.sub(r'[^A-Za-z0-9 _-]', '', job['name'])[:50].strip() or 'job'}.gcode.txt"
            f.write_bytes(job["data"])
            cut = dict(id=f"r{time.time_ns()}", name=job["name"], file=str(f.relative_to(self.root).as_posix()), when=time.strftime("%Y-%m-%d %H:%M"), result=result,
                       set=job.get("set") or {}, layers=job.get("layers") or [], seconds=round(time.time() - job["began"]) if "began" in job else None,
                       psi=[round(v, 1) for v in job["psi"]] if job.get("psi") else None)
            self.change(cuts=[*self.conf["cuts"], cut])
