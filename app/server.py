"""SheetCut: draw, place, plan and practise cutting jobs in the browser.

    python app/server.py            opens the screen in your browser; close this window to quit

Anyone on the network can open it, unless it's started with --host 127.0.0.1. The real cutter is reached through machine.py alone.
There is no login: anyone who can open the page can use the cutter, from a PC or a phone (phone.py). Nothing here can start a cut. Needs Python 3.10 or newer and numpy.
"""
import argparse
import json
import math
import re
import secrets
import select
import signal
import socket
import sys
import threading
import time
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "tools")]
import assistant  # noqa: E402
import clip  # noqa: E402
import drawio  # noqa: E402
import fonts  # noqa: E402
import machine  # noqa: E402
import phone  # noqa: E402
import planner  # noqa: E402
import notan  # noqa: E402
import potrace  # noqa: E402
import practice  # noqa: E402
import qr  # noqa: E402
import sheets  # noqa: E402
import stock  # noqa: E402
from save import save as write_whole  # noqa: E402

g = drawio.g
JOBS = ROOT / "jobs"
TOKEN = secrets.token_urlsafe(24)
MAX_BODY = 120_000_000
NAMES = {"22ga": "22ga steel (0.030in / 0.76mm), air", "22ga-studio": "22ga steel (0.030in / 0.76mm), Studio's settings"}
EXTRA = ("pierces", "soft_len", "soft_speed", "soft_height", "corner_power")       # a material has these only if it uses them
WEB = {"/screen_test.js": "text/javascript", "/loose.js": "text/javascript", "/lesson.js": "text/javascript", "/style.css": "text/css", "/geom.js": "text/javascript", "/tools.js": "text/javascript", "/app.js": "text/javascript", "/extra.js": "text/javascript", "/photos.js": "text/javascript", "/machine.js": "text/javascript", "/assistant.js": "text/javascript"}
PAGES = {p: (HERE / "web" / p[1:]).read_bytes() for p in ("/index.html", "/other.html", "/phone.html", *WEB, *phone.WEB)}     # read once, so an update can't mix a new page with an old program


# ------------------------------------------------------------ what the screen sends

def path_in(p, m=(1, 0, 0, 1, 0, 0)):
    """Check one path from the screen and put it on the bed."""
    n = p["n"]
    if not isinstance(n, list) or len(n) > 200_000:
        raise g.JobError("a shape has too many points")
    a, b, c, d, e, f = m
    out = []
    for q in n:
        x, y, u, v, w, z = q
        out.append([a * x + c * y + e, b * x + d * y + f, a * u + c * v + e, b * u + d * v + f, a * w + c * z + e, b * w + d * z + f])
    if not all(-1e5 < v < 1e5 for q in out for v in q):
        raise g.JobError("a shape is far off the bed or has a bad position")
    return {"closed": bool(p["closed"]), "n": out}


def shapes_in(q):
    """[{"geo": key, "m": matrix, "layer", ...}] plus the shared outlines in q["geos"] -> shapes in bed mm."""
    if len(q["shapes"]) > 20_000:
        raise g.JobError("there are too many shapes")
    out = []
    for s in q["shapes"]:
        m = [planner.number(v, "a position", -1e6, 1e6) for v in s.get("m") or (1, 0, 0, 1, 0, 0)]
        o = dict(paths=[path_in(p, m) for p in q["geos"][str(s["geo"])] if len(p["n"]) > 1], layer=str(s.get("layer", "")))
        for k in ("side", "color", "name"):
            if s.get(k):
                o[k] = str(s[k])
        if s.get("start"):
            x, y = s["start"]
            o["start"] = [float(m[0] * x + m[2] * y + m[4]), float(m[1] * x + m[3] * y + m[5])]
        out.append(o)
    return out


def flat(shapes, tol=0.002):
    """Closed outlines of each shape as plain points."""
    out = []
    for s in shapes:
        ps = [drawio.flatten(p, tol) for p in s["paths"]]
        out.append([p for p, q in zip(ps, s["paths"]) if len(p) > 2 and (q["closed"] or math.dist(p[0], p[-1]) < g.JOIN)])
    return out


def point_paths(ps):
    return [[[round(x, 5), round(y, 5)] for x, y in p] for p in ps]


def do_combine(q):
    shapes = [s for s in flat(shapes_in(q)) if s]
    if len(shapes) < 1 or q["op"] not in clip.KEEP:
        raise g.JobError("pick closed shapes to combine")
    return dict(paths=point_paths(clip.combine(shapes, q["op"])))


def do_offset(q):
    d = planner.number(q["d"], "distance", -300, 300)
    ps = [p for s in flat(shapes_in(q)) for p in s]
    if not ps:
        raise g.JobError("offsetting needs closed shapes")
    if clip.crossings(ps):
        ps = clip.region(ps, [0] * len(ps), clip.KEEP["union"])
    return dict(paths=point_paths(clip.offset(ps, d, "round" if q.get("join") == "round" else "miter")))


def do_text(q):
    words = str(q["text"])[:2000]
    if q.get("align") not in ("left", "center", "right"):
        raise g.JobError("unknown alignment")
    along = None
    if q.get("along"):
        pts = drawio.flatten(path_in(q["along"]), 0.01)
        if len(pts) < 2:
            raise g.JobError("that line is too short to put text on")
        along = dict(pts=pts, closed=q["along"]["closed"] is True, flip=q.get("flip") is True, at=planner.number(q.get("at") or 0, "slide", -5000, 5000), lift=planner.number(q.get("lift") or 0, "distance from the line", -300, 300))
    letters, missing = fonts.text(words, q["font"], planner.number(q["size"], "letter height", 0.5, 600), planner.number(q.get("spacing", 0), "spacing", -50, 200),
                                  planner.number(q.get("line", 1.2), "line spacing", 0.3, 10), q["align"], planner.number(q.get("bend", 0), "bend", -350, 350), along)
    pts, out = [[drawio.flatten(p, 0.002) for p in s] for s in letters], []
    # letters that run into each other, as in script fonts, become one shape
    hits = clip.crossings([p for s in pts for p in s])
    if hits:
        own = [i for i, s in enumerate(pts) for _ in s]
        join = list(range(len(pts)))

        def root(i):
            while join[i] != i:
                i = join[i]
            return i
        for a, b, _ in hits:
            join[root(own[a])] = root(own[b])
        again = {root(own[a]) for a, _, _ in hits}
        for r in sorted({root(i) for i in range(len(pts))}):
            mine = [i for i in range(len(pts)) if root(i) == r]
            if r in again:
                ps = [p for i in mine for p in pts[i]]
                out.append(dict(points=point_paths(clip.region(ps, [k for k, i in enumerate(mine) for _ in pts[i]], lambda w: (w != 0).any(1)))))
            else:
                out += [dict(paths=letters[i]) for i in mine]
    else:
        out = [dict(paths=s) for s in letters]
    return dict(letters=out, missing=missing, over=bool(along and along["over"]))


def do_bridge(q):
    """Stencil bridges: strips of metal that hold the loose islands of letters like O and A."""
    w = planner.number(q["width"], "bridge width", 0.2, 20)
    count = 2 if q.get("two") else 1
    out = []
    for ps in flat(shapes_in(q)):
        around = clip.nesting(ps)
        bars = []
        for p, a in zip(ps, around):
            if len(a) % 2 == 0:
                continue
            P = [ps[j] for j in a]
            x0, y0, x1, y1 = *map(min, zip(*p)), *map(max, zip(*p))
            top, bottom = min(y for r in P for _, y in r) - 1, max(y for r in P for _, y in r) + 1
            cx = (x0 + x1) / 2
            bars += [[(cx - w / 2, a), (cx + w / 2, a), (cx + w / 2, b), (cx - w / 2, b)]
                     for a, b in ([(top, (y0 + y1) / 2), ((y0 + y1) / 2, bottom)] if count == 2 else [((y0 + y1) / 2, bottom)])]
        # the bars only cut through the letter; the island itself is metal already
        out.append(point_paths(clip.region(ps + bars, [0] * len(ps) + [1] * len(bars),
                                           lambda m: (m[:, 0] % 2 != 0) & (m[:, 1] == 0 if m.shape[1] > 1 else True)) if bars else ps))
    return dict(shapes=out)


def do_nest(q, bed):
    parts = flat(shapes_in(q), 0.05)
    if not parts or any(not p for p in parts):
        raise g.JobError("automatic placing needs closed shapes")
    if len(parts) > 3000:
        raise g.JobError("that's more than 3000 parts; place fewer at a time")
    sheet = [p for s in flat(shapes_in(dict(geos=q["geos"], shapes=q["stock"])), 0.05) for p in s]
    if not sheet:
        raise g.JobError("there is no stock outline to place on")
    fixed = [p + [p[0]] for s in flat(shapes_in(dict(geos=q["geos"], shapes=q["avoid"])), 0.05) for p in s]
    gap, margin = planner.number(q["gap"], "gap", 0, 100), planner.number(q["margin"], "margin", 0, 100)
    ok = stock.free(sheet, bed.used() if q.get("used", True) else [], margin)
    if fixed:
        ok &= ~near(stock.used([[p] for p in fixed]), gap)
    turns = {"none": (0,), "half": (0, 180), "quarter": (0, 90, 180, 270), "any": tuple(range(0, 360, 30))}[q.get("turns", "quarter")]
    corner = q.get("corner", "back-left")
    if q.get("share"):
        if any(p != parts[0] for p in parts):
            raise g.JobError("sharing cut lines works with copies of one part. Select just one")
        kerf = planner.number(q["share"], "kerf", 0.001, 2)
        return dict(places=stock.grid(parts[0], ok, len(parts), kerf, turns, corner))
    got = stock.nest(parts, ok, gap, turns, corner)
    return dict(places=got)


def near(mask, gap):
    r = gap / stock.STEP + 1
    n = int(math.ceil(r))
    return stock.fatten(mask, r)[n:n + stock.N, n:n + stock.N]


# ------------------------------------------------------------ saving

def job_name(name):
    name = re.sub(r"[^\w .()+-]", "", str(name)).strip(" .")[:80]
    if not name or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name.split(".")[0]):
        raise g.JobError("give the job a name")
    return name


def save(q):
    """The drawing always; the G-code too when the job can be cut."""
    name = job_name(q["name"])
    code, doc = JOBS / f"{name}.gcode.txt", JOBS / f"{name}.mfab.json"
    if q.get("overwrite") is not True and (code.exists() or doc.exists()):
        return dict(exists=True, name=name)
    if q["doc"].get("metalfab") != 2:
        raise g.JobError("that isn't a drawing from this program")
    out = dict(name=name, doc=str(doc.relative_to(ROOT)))
    data = None
    try:
        data, info = planner.make(shapes_in(q), q["layers"])
        out["info"] = info
    except g.JobError as e:
        out["why"] = str(e)
    JOBS.mkdir(exist_ok=True)
    write_whole(doc, json.dumps(q["doc"], separators=(",", ":")))
    if data:
        code.write_bytes(data)
        out["gcode"] = str(code.relative_to(ROOT))
    elif code.exists():         # don't leave an old cutting file beside a newer drawing
        code.replace(code.with_name(f"{name}.old-gcode.txt"))
    return out


def saved_jobs():
    fs = sorted(JOBS.glob("*.mfab.json"), key=lambda f: -f.stat().st_mtime) if JOBS.is_dir() else []
    return [dict(name=f.name.removesuffix(".mfab.json"), time=int(f.stat().st_mtime), gcode=(JOBS / f"{f.name.removesuffix('.mfab.json')}.gcode.txt").exists()) for f in fs[:200]]


def notes():
    """What you wrote about each material. Kept apart from the numbers, so a locked or built-in one can have notes too."""
    f = JOBS / "material-notes.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}


def save_notes(key, text):
    if key not in materials():
        raise g.JobError("that material isn't there any more")
    try:
        all = notes()
    except ValueError:
        raise g.JobError("jobs/material-notes.json is damaged, so nothing was saved over it. Restore an older copy from Dropbox")
    all[key] = str(text)[:4000]
    JOBS.mkdir(exist_ok=True)
    write_whole(JOBS / "material-notes.json", json.dumps({k: v for k, v in all.items() if v.strip()}, indent=1, ensure_ascii=False))
    return dict(saved=True)


def materials():
    own = {}
    f = JOBS / "materials.json"
    if f.exists():
        try:
            own = json.loads(f.read_text(encoding="utf8"))
        except ValueError:
            pass
    out = {k: dict(title=NAMES.get(k, k), manual=m, source=src, builtin=True, tested=k == "22ga",
                   **{x: asdict(s)[x] for x in ("speed", "power", "height")}, **p) for k, (s, m, src, p) in g.PRESETS.items()}
    try:
        said = notes()
    except ValueError:
        said = {}
    return {k: {**v, "notes": said.get(k, "")} for k, v in {**out, **{k: {**v, "builtin": False} for k, v in own.items() if k not in out}}.items()}


def save_material(q):
    """Keep, lock or delete one of your own materials. A locked one is read-only from then on, except for its notes."""
    if "notes" in q:
        return save_notes(q["key"], q["notes"])
    f = JOBS / "materials.json"
    if f.exists():
        try:
            json.loads(f.read_text(encoding="utf8"))
        except ValueError:
            raise g.JobError("jobs/materials.json is damaged, so nothing was saved over it. Restore an older copy from Dropbox")
    now = materials()
    own = {k: {x: y for x, y in v.items() if x != "notes"} for k, v in now.items() if not v.get("builtin")}
    if q.get("delete"):
        if now.get(q["delete"], {}).get("tested"):
            raise g.JobError("that material is locked, so it can't be deleted")
        own.pop(q["delete"], None)
    else:
        title = str(q["title"]).strip()[:60]
        key = "own-" + (re.sub(r"\W+", "-", title.lower()).strip("-") or "material")
        if any(v.get("tested") and (k == key or v["title"].lower() == title.lower()) for k, v in now.items()):
            raise g.JobError(f"'{title}' is locked, so it can't be changed. Use another name")
        s = q["settings"]
        planner.layer_settings({**s, "tabs": 0, "tab_size": 0.5, "overcut": 0, "name": title})
        own[key] = dict(title=title, tested=q.get("lock") is True, source=time.strftime("your test cuts, locked on %Y-%m-%d") if q.get("lock") is True else "your own settings", manual=dict(gas="air", psi=planner.number(q["psi"], "air", 0, 150), focus=planner.number(q["focus"], "focus", -20, 20), nozzle=str(q.get("nozzle") or "ordinary 2 mm")[:40]),
                        **{k: s[k] for k in ("speed", "power", "height", "kerf", "lead", "start")}, **{k: s[k] for k in EXTRA if s.get(k)})
    JOBS.mkdir(exist_ok=True)
    write_whole(f, json.dumps(own, indent=1))
    return dict(materials=materials())


def on_close(f):
    """Run f when the window is closed or the program is told to end, not only on Ctrl+C."""
    def stop(*a):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    if sys.platform == "win32":             # closing the black window: Windows allows about five seconds, on a thread of its own
        import ctypes
        on_close.keep = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)(lambda event: f() or 0 if event in (2, 5, 6) else 0)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(on_close.keep, 1)


# ------------------------------------------------------------ the web part

class Handler(BaseHTTPRequestHandler):
    bed, port, run, window, cutter, lessons, phone, token, emulated = None, 0, None, None, None, None, None, "", False
    live = None         # the one browser window that works. Every other one is told so and goes to /other.html

    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json", cookie=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; frame-ancestors 'none'")
        try:
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:         # the page was closed or reloaded before its answer came
            self.close_connection = True

    def mine(self, host):
        """Is this one of this PC's own addresses? Other names are refused, so a website can't point its name here."""
        name, _, port = host.lower().rpartition(":")
        if port != str(self.port):
            return False
        if name in ("127.0.0.1", "localhost"):
            return True
        me = socket.gethostname().lower()
        return self.shared and (bool(re.fullmatch(r"\d+(\.\d+){3}", name)) or name in (me, me + ".local")
                                or name.startswith(me + ".") and name.endswith(".ts.net"))

    def allowed(self, token):
        """Only this program's own page may ask for anything."""
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
        return (self.mine(host) and (origin is None or origin == "http://" + host)
                and (not token or secrets.compare_digest(self.headers.get("X-Token", "").encode(), TOKEN.encode())))

    def claim(self, q):
        """A window opens. It becomes the one that works, unless it only came back by itself, after a restart, and another one has."""
        me, was = str(q["window"])[:40], q.get("was")
        if not q.get("reload") or Handler.live is None or Handler.live == was:
            Handler.live = me
        return dict(yours=Handler.live == me)

    def asleep(self):
        """Is this from a window that another one took over from? The phone and other programs don't say which window they are."""
        me = self.headers.get("X-Window")
        return me is not None and me != Handler.live

    def still_there(self):
        """Is the page that asked still open? It sends nothing more, so anything to read means it hung up."""
        try:
            return not select.select([self.connection], [], [], 0)[0]
        except (OSError, ValueError):
            return False

    def mcp(self):
        """For AI assistants on this PC. They have no token, so other computers and web pages are refused."""
        name = self.headers.get("Host", "").lower().rpartition(":")
        if not self.client_address[0].startswith("127.") or name[0] not in ("127.0.0.1", "localhost") or name[2] != str(self.port) or self.headers.get("Origin") is not None:
            return self.reply(403, dict(error="only an assistant on the computer that runs SheetCut can connect"))
        if self.command != "POST":
            return self.reply(405, dict(error="use POST"))
        n = self.headers.get("Content-Length", "")
        if not n.isdecimal() or not 0 < int(n) <= MAX_BODY:
            return self.reply(400, assistant.error(None, -32600, "the message has no length, or is too big"))
        code, r = assistant.reply(self.window, self.rfile.read(int(n)), self.headers.get("MCP-Protocol-Version"))
        self.reply(code, b"" if r is None else r)

    def local(self):
        """Is the page open on the computer SheetCut runs on? The phone shows that one's job."""
        return self.client_address[0].startswith("127.") and self.headers.get("Host", "").lower().rpartition(":")[0] in ("127.0.0.1", "localhost")

    last = ("", None)

    def made(self, q):
        """The job's file, and what's in it. The last one is kept: the page's check, the phone and Load ask for the same one in turn."""
        key = json.dumps([q[k] for k in ("geos", "shapes", "layers")]) if "geos" in q and "shapes" in q else ""
        had, r = Handler.last
        if not key or had != key:
            r = planner.make(shapes_in(q), q["layers"])
            Handler.last = key, r
        return r

    def fit(self, q):
        """A job, checked against the metal that's left. -> its file, what's in it"""
        data, info = self.made(q)
        moves, _ = g.check(data)
        new = stock.chains(moves)
        if (stock.used([new], stock.rings(new)) & self.bed.used(practice=False)).any():
            raise g.JobError("part of this job is on metal that's already cut out. Move it, or take that old cut off the map under Sheet > Cuts on this sheet")
        return data, info

    def mode(self, on):
        """Emulated or MetalFab. It's picked on the PC and kept here, so every screen works the same cutter."""
        if on and self.cutter.state in machine.BUSY:
            raise g.JobError("a job is on the cutter, so Machine control stays on MetalFab")
        Handler.emulated = on
        JOBS.mkdir(exist_ok=True)
        write_whole(JOBS / "control.json", json.dumps(dict(emulated=on)))
        if on:
            self.run.join()
        else:
            self.cutter.let_go, self.cutter.again = False, 0.0

    def drive(self, q, m=None):
        """The real cutter. machine.py can't start a cut, and neither can this."""
        do, m = q["do"], m or self.cutter
        if do == "connect":
            m.let_go = False
            m.connect(q["ip"])
        elif do == "disconnect":
            m.let_go = True
            m.disconnect()
        elif do == "move":
            return m.info() | m.move(q)
        elif do == "snapshot":
            return m.snapshot(q.get("park") is not False)
        elif do == "look":
            return m.look(q["cam"])
        elif do == "gas":
            m.valve(q.get("on"))
        elif do == "left":
            m.left()
        elif do == "cancel":
            m.cancel()
        elif do == "clear":
            m.clear()
        elif do == "pause":
            m.pause()
        elif do == "load":
            data, info = self.fit(q)
            hand = {k: q["set"][k] for k in ("focus", "psi", "nozzle") if k in q.get("set", {})}
            names = {k: v["title"] for k, v in materials().items()}
            layers = [dict(name=str(v.get("name"))[:40], material=names.get(v.get("material"), ""), **{k: v.get(k) for k in ("speed", "power", "height", "kerf", "lead", "lead_shape", "lead_out", "start", "tabs", "overcut", *EXTRA) if v.get(k)})
                      for k, v in q["layers"].items() if any(str(s.get("layer")) == k for s in q["shapes"])]
            m.load_job(data, planner.number(q["psi"], "air", 1, 150), dict(name=str(q.get("name") or "Untitled")[:80], data=data, seconds=info["seconds"], set=hand, layers=layers), q.get("other_firmware"))
        else:
            raise g.JobError("unknown request")
        return m.info()

    def do_DELETE(self):
        self.mcp() if self.path == "/mcp" else self.reply(404, dict(error="no such page"))

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/mcp":
            return self.mcp()
        if not self.allowed(token=path not in ("/", "/other.html") and path not in WEB):
            return self.reply(403, dict(error="not allowed"))
        if self.asleep():
            return self.reply(409, dict(error="SheetCut is open in another window", asleep=True))
        try:
            if path == "/":
                return self.reply(200, PAGES["/index.html"].replace(b"%TOKEN%", TOKEN.encode()), "text/html; charset=utf-8")
            if path == "/other.html":
                return self.reply(200, PAGES[path], "text/html; charset=utf-8")
            if path in WEB:
                return self.reply(200, PAGES[path], WEB[path] + "; charset=utf-8")
            if path == "/bed.jpg":
                return self.reply(200, self.bed.image(), "image/jpeg")
            if path == "/state":
                return self.reply(200, dict(self.bed.info(), materials=materials(), bed=g.BED, max_psi=g.MAX_PSI, version=3, local=self.local()))
            if path == "/machine":
                self.cutter.asked = time.time()
                return self.reply(200, dict(self.cutter.info(), emulated=self.emulated))
            if path == "/machine.jpg":
                q = dict(p.split("=", 1) for p in self.path.partition("?")[2].split("&") if "=" in p)
                return self.reply(200, (self.run if q["key"] in self.run.photos else self.cutter).photo(q["key"], int(q["n"])), "image/jpeg")
            if path == "/address":              # asked each time, as the network can change
                urls = [f"http://{a}:{self.port}/" for a in phone.addresses(self.cutter.ip)] if self.shared else []
                return self.reply(200, dict(shared=self.shared, urls=urls, qr=qr.code(urls[0]) if urls else None))
            if path == "/fonts":
                return self.reply(200, dict(fonts=fonts.names()))
            if path == "/jobs":
                return self.reply(200, dict(jobs=saved_jobs()))
            if path == "/practice":
                return self.reply(200, self.run.brief())
            self.reply(404, dict(error="no such page"))
        except (g.JobError, OSError, KeyError, ValueError) as e:
            self.reply(400, dict(error=str(e)))

    def practise(self, q, run, bed=None):
        """bed: where practice cuts are kept. A lesson has none, so its cuts never reach the sheet."""
        do, emu = q["do"], run.emu
        if do == "load":
            data, info = planner.make(shapes_in(q), q["layers"])
            psi = planner.number(q["psi"], "air", 0, 150)
            run.begin(data, psi, dict(name="Practice", seconds=info["seconds"])) if run is self.run else run.load(data, psi)
        elif do == "press":
            if not emu.press():
                raise g.JobError("nothing is loaded and ready, so the button does nothing")
        elif do == "stop":
            emu.stop()
        elif do == "cancel":
            run.cancel()
        elif do == "set":
            emu.set(**{k: v for k, v in q["values"].items() if k in ("psi", "rate", "alarm", "reject", "offline")})
        elif do == "cuts":
            return dict(cuts=bed.practise(emu.done_jobs) if bed else [])
        elif do == "clear":
            emu.done_jobs.clear()
            return dict(cuts=bed.practise([]) if bed else [])
        elif do != "info":
            raise g.JobError("unknown practice step")
        return run.brief()

    def lesson(self, q):
        if q["do"] == "end":
            self.lessons.end(q["key"])
            return {}
        return self.practise(q, self.lessons.get(q["key"]))

    def do_POST(self):
        if self.path == "/mcp":
            return self.mcp()
        if not self.allowed(token=True):
            return self.reply(403, dict(error="not allowed"))
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= MAX_BODY:
                raise g.JobError("the file is too big")
            q = json.loads(self.rfile.read(n))
            if self.path == "/window":
                return self.reply(200, self.claim(q))
            if self.asleep():
                return self.reply(409, dict(error="SheetCut is open in another window", asleep=True))
            if self.path == "/import":
                shapes, notes = drawio.read(q["name"], q["text"], q.get("units"))
                r = dict(shapes=shapes, notes=notes)
            elif self.path == "/export":
                r = dict(text={"svg": drawio.write_svg, "dxf": drawio.write_dxf}[q["format"]](shapes_in(q)))
            elif self.path == "/make":
                r = self.made(q)[1]
            elif self.path == "/save":
                r = save(q)
            elif self.path == "/job":
                f = JOBS / f"{job_name(q['name'])}.mfab.json"
                if not f.exists():
                    raise g.JobError("that job isn't there any more")
                r = dict(doc=json.loads(f.read_text(encoding="utf8")))
            elif self.path == "/trace":
                r = potrace.trace(q)
            elif self.path == "/notan":
                r = notan.redraw(q)
            elif self.path == "/nest":
                r = do_nest(q, self.bed)
            elif self.path == "/practice":
                r = self.practise(q, self.run, self.bed)
            elif self.path == "/lesson":
                r = self.lesson(q)
            elif self.path == "/loose":
                r = dict(pieces=planner.plan(shapes_in(q), q["layers"], pieces=True)[1]["pieces"])
            elif self.path == "/machine":
                if q["do"] == "mode":
                    self.mode(q["emulated"] is True)
                    r = self.cutter.info()
                else:
                    if q["do"] == "phone":
                        self.run.air((self.phone.hand or {}).get("psi") if not isinstance(q.get("hand"), dict) else q["hand"].get("psi"))
                    r = self.phone.pc(q, self.fit) if q["do"] == "phone" else self.drive(q, self.run if q.get("emulated") is True else None)
                r = dict(r, emulated=self.emulated)
            elif self.path == "/sheet":
                if q["do"] != "list" and self.cutter.state in machine.BUSY:
                    raise g.JobError("a job is on the cutter, so the sheet can't be changed now")
                r = self.bed.do(q)
                if q["do"] in ("new", "switch"):        # the mark was on the other sheet
                    for m in (self.cutter, self.run):
                        m.cal_mark(None)
            elif self.path == "/assistant":
                r = self.window.listen(q, self.still_there)
            elif self.path in ("/combine", "/offset", "/text", "/bridge", "/material"):
                r = {"/combine": do_combine, "/offset": do_offset, "/text": do_text, "/bridge": do_bridge, "/material": save_material}[self.path](q)
            else:
                return self.reply(404, dict(error="no such request"))
            self.reply(200, r)
        except planner.Problem as e:
            self.reply(400, dict(error=str(e), at=e.at, shapes=e.shapes))
        except g.JobError as e:
            self.reply(400, dict(error=str(e), units="--units" in str(e)))
        except (KeyError, TypeError, ValueError, AttributeError, IndexError, OSError) as e:
            self.reply(400, dict(error=str(e) if type(e) is ValueError else f"that couldn't be read ({type(e).__name__}: {e})"))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def keep_connected(cutter, run):
    """Emulated is always connected. The real cutter is tried while a page is open and Machine control is on MetalFab."""
    while Handler.cutter is cutter:
        if Handler.emulated:
            run.keep_on()
        elif time.time() - cutter.asked < 15:
            cutter.keep_on()
        time.sleep(1)


def start(port=8610, tries=10, host="127.0.0.1"):
    for p in [0] if port == 0 else range(port, port + tries):
        try:
            srv = Server((host, p), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit(f"ports {port} to {port + tries - 1} are all in use")
    Handler.shared = host != "127.0.0.1"
    Handler.port, Handler.bed, Handler.run, Handler.window = srv.server_address[1], sheets.Bed(ROOT, JOBS), practice.Emulated(), assistant.Window()
    Handler.lessons = practice.Lessons()
    Handler.cutter = machine.Machine(JOBS / "machine.json", Handler.run.emu.port, Handler.bed.record)
    Handler.phone, Handler.token = phone.Phone(Handler.bed), TOKEN
    try:
        Handler.emulated = json.loads((JOBS / "control.json").read_text(encoding="utf8"))["emulated"] is True
    except (OSError, ValueError, KeyError, TypeError):
        Handler.emulated = False
    threading.Thread(target=keep_connected, args=(Handler.cutter, Handler.run), daemon=True).start()
    srv.RequestHandlerClass = phone.handler(Handler, Handler.phone, PAGES)
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8610)
    ap.add_argument("--host", default="0.0.0.0", help="127.0.0.1 keeps it to this PC, so no phones")
    ap.add_argument("--browser", action="store_true", help="also open a browser window")
    ap.add_argument("--no-browser", action="store_true", help=argparse.SUPPRESS)       # what it always does now; older commands still say so
    a = ap.parse_args()
    srv = start(a.port, host=a.host)
    url = f"http://localhost:{Handler.port}/"      # always this name: a browser keeps the drawing and choices separately for each
    print(f"SheetCut is running at {url}\nClose this window to quit.", flush=True)
    if a.browser and not a.no_browser:
        webbrowser.open(url)
    if Handler.shared:
        print(f"From the network: {' or '.join(f'http://{a}:{Handler.port}/' for a in phone.addresses(Handler.cutter.ip))}", flush=True)
    try:
        on_close(Handler.cutter.leave)
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        Handler.cutter.leave()
