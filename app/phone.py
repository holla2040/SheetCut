"""The phone at the machine: one page to look, move the head, load the job that's open on the PC, pause and cancel.

Same server and port as the PC's page. A phone's browser gets this page, unless it asks for the desktop site. The phone and the PC work at the
same time, on the same job and the same cutter. It can't start a cut or carry on after a pause: only the button on the machine does that.
"""
import json
import math
import re
import socket
import threading
import time

import metalfab_gcode as g
from runner import BUSY

WEB = {"/phone.js": "text/javascript", "/phone.css": "text/css"}
CLEAR = 8           # mm of metal wanted around a calibration spot


def addresses(toward=""):
    """This PC's addresses on its networks, the one that faces the cutter first. Nothing is sent to find out."""
    out = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
            u.connect((toward if toward and not toward.startswith("127.") else "203.0.113.1", 9))      # an address nobody has
            out.append(u.getsockname()[0])
    except OSError:
        pass
    try:
        out += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [a for a in dict.fromkeys(out) if not a.startswith(("127.", "169.254."))]


def inside(p, ring):
    x, y, hit = *p, False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


class Phone:
    def __init__(self, bed):
        self.bed, self.sent, self.no, self.lock, self.hand = bed, None, 0, threading.RLock(), None
        self.areas, self.areas_no = (None, []), 0          # the Keep out areas on the PC and the sheet they're for, whether or not there's a job

    # ---- what the PC's page tells it
    def pc(self, q, fit):
        """fit: checks a job against the bed and gives its moves."""
        do = q["what"]
        if isinstance(q.get("hand"), dict):             # what the PC shows to set by hand, even with nothing drawn
            self.hand = {k: q["hand"].get(k) for k in ("focus", "psi", "nozzle")}
        if isinstance(q.get("keep"), list):
            new = (self.bed.conf["id"], [[(float(x), float(y)) for x, y in r] for r in q["keep"] if len(r) > 2])
            with self.lock:
                if new != self.areas:
                    self.areas, self.areas_no = new, self.areas_no + 1
        if do == "send":
            _, info = fit(q)
            with self.lock:
                self.no += 1
                hand = {k: q["set"][k] for k in ("focus", "psi", "nozzle")}
                self.sent = dict(no=self.no, name=str(q.get("name") or "Untitled")[:80], when=time.strftime("%H:%M"), sheet=self.bed.conf["id"], seconds=info["seconds"], moves=info["moves"],
                                 set=hand, again=q.get("calibrated") is not True, stale="", job={k: q[k] for k in ("geos", "shapes", "layers", "name", "psi", "set") if k in q})
        elif do == "stale":             # it's being changed on the PC, or can't be cut as it is
            if self.sent:
                self.sent["stale"] = str(q.get("why") or "The job is being changed on the PC")[:200]
        else:
            raise g.JobError("unknown request")
        return {}

    # ---- what a phone asks for
    def job(self):
        """The job from the PC, unless another sheet is on the bed since."""
        j = self.sent
        return j if j and j["sheet"] == self.bed.conf["id"] else None

    def keep(self):
        sheet, areas = self.areas
        return areas if sheet == self.bed.conf["id"] else []

    def now(self, m, emulated):
        """m: the cutter Machine control is on, picked on the PC."""
        m.asked = time.time()         # as a page on the PC does, so closing that one doesn't take the job off
        j = self.job()
        return dict(m.info(), emulated=emulated, hand=self.hand, job_sent=j and dict({k: j[k] for k in ("no", "name", "when", "seconds", "set", "stale")}, again=j["again"] and not emulated),
                    map=f"{j['no'] if j else 0}-{self.bed.conf['id']}-{len(self.bed.real)}-{self.bed.conf['taken']}-{self.areas_no}")

    def map(self):
        j = self.job()
        ring = lambda s: [[a, b] for a, b in zip(s[::2], s[1::2])]
        return dict(stock=self.bed.conf["stock"], cuts=[ring(s) for c in self.bed.real for s in c["solid"]], keep=self.keep(), moves=j["moves"] if j else [])

    def metal(self, x, y):
        """Is there solid metal all round this spot?"""
        ring = [tuple(p) for p in self.bed.conf["stock"]]
        around = [(x, y)] + [(x + r * math.cos(i * math.pi / 8), y + r * math.sin(i * math.pi / 8)) for r in (CLEAR / 2, CLEAR) for i in range(16)]
        used, last = self.bed.used(practice=False), 0
        last = len(used) - 1
        step = g.BED / len(used)
        keep = self.keep()
        at = lambda v: min(last, max(0, int(v / step)))
        return all(inside(p, ring) and not used[at(p[1]), at(p[0])] and not any(inside(p, k) for k in keep) for p in around)

    def do(self, q, drive, m, emulated):
        """A short list, each turned into what the PC's own page would ask for."""
        do = q["do"]
        if q.get("emulated") is not emulated:
            raise g.JobError(f"Machine control was just switched to {'Emulated' if emulated else 'MetalFab'} on the PC. Try again")
        spot = lambda: [round(float(v), 2) for v in q["at"]]
        if do == "load":
            j = self.job()
            if not j or j["no"] != q["no"]:
                raise g.JobError("the job has changed on the PC. Look at it again, then load it")
            if j["stale"]:
                raise g.JobError(j["stale"])
            if j["again"] and not emulated:
                raise g.JobError("the height sensor has to be calibrated first")
            return drive(dict(j["job"], do="load"))
        elif do in ("cancel", "pause"):
            return drive(dict(do=do))
        elif do == "press":             # the pretend button. The real one is only on the machine
            if not emulated:
                raise g.JobError("press the button on the machine")
            if not m.emu.press():
                raise g.JobError("nothing is loaded and ready, so the button does nothing")
        elif do == "halt":
            return drive(dict(do="move", home="cancel"))
        elif do == "home":              # waits for the button on the machine
            return drive(dict(do="move", home=True))
        elif do == "park":              # head up, then to the back
            return drive(dict(do="move", park=True))
        elif do == "jog":
            return drive(dict(do="move", axis=q["axis"], mm=q["mm"]))
        elif do == "to":
            return drive(dict(do="move", to=spot()))
        elif do == "frame":
            j = self.job()
            if not j:
                raise g.JobError("there's no job on the PC yet")
            if j["stale"]:
                raise g.JobError(j["stale"])
            return drive(dict(do="move", frame=box(j["moves"])))
        elif do == "calibrate":
            at = spot()
            if not self.metal(*at):
                raise g.JobError("that's too close to a hole or an edge. Pick solid metal")
            r = drive(dict(do="move", calibrate=at))
            if self.sent and not emulated:
                self.sent["again"] = False
            return r
        elif do == "snapshot":
            return drive(dict(do="snapshot"))
        else:
            raise g.JobError("unknown request")
        return m.info()


def box(moves):
    """Around everything that's cut, not the jogs to it."""
    cut = [m for m in moves if m[0] != "rapid"]
    x, y = [v for m in cut for v in m[2::2]], [v for m in cut for v in m[3::2]]
    return [min(x), min(y), max(x), max(y)]


def handler(base, phone, pages):
    """base: the PC page's handler, for its replies, its check that a request comes from SheetCut's own page, and its way to the cutter."""
    class PhoneHandler(base):
        def phoning(self):
            if self.path.split("?")[0] == "/":
                return bool(re.search(r"Android|iPhone|Mobile", self.headers.get("User-Agent", "")))
            return self.path.startswith("/phone")

        def now_on(self):
            return self.run if self.emulated else self.cutter

        def do_GET(self):
            if not self.phoning():
                return super().do_GET()
            path = self.path.split("?")[0]
            if not self.allowed(token=path != "/" and path not in WEB):
                return self.reply(403, dict(error="not allowed"))
            if path == "/":
                return self.reply(200, pages["/phone.html"].replace(b"%TOKEN%", self.token.encode()), "text/html; charset=utf-8")
            if path in WEB:
                return self.reply(200, pages[path], WEB[path] + "; charset=utf-8")
            try:
                if path == "/phone/now":
                    return self.reply(200, phone.now(self.now_on(), self.emulated))
                if path == "/phone/map":
                    return self.reply(200, phone.map())
                self.reply(404, dict(error="no such page"))
            except (g.JobError, OSError, KeyError, ValueError) as e:
                self.reply(400, dict(error=str(e)))

        def do_POST(self):
            if self.path != "/phone/do":
                return super().do_POST()
            n = self.headers.get("Content-Length", "")
            body = self.rfile.read(int(n)) if n.isdecimal() and int(n) <= 2000 else b""      # read even when it's refused, or the refusal can get lost
            if not self.allowed(token=True):
                return self.reply(403, dict(error="not allowed"))
            try:
                if not body:
                    raise g.JobError("that's too long")
                self.reply(200, phone.do(json.loads(body), lambda q, m=self.now_on(): self.drive(q, m), self.now_on(), self.emulated))
            except (g.JobError, KeyError, TypeError, ValueError, AttributeError, OSError) as e:
                self.reply(400, dict(error=str(e) if isinstance(e, g.JobError) else f"that couldn't be read ({type(e).__name__})"))
    return PhoneHandler
