"""Tests for the program behind the screen and the pretend cutter. Nothing here can reach the real one."""
import http.client
import json
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import practice
import server as s
from test_planner import LAYER, disc, square

g = s.g
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="20mm" viewBox="0 0 40 20"><path d="M0 0h40v20h-40z"/></svg>'


def ask(*shapes, **more):
    """A request like the screen sends."""
    geos, out = {}, []
    for i, x in enumerate(shapes):
        geos[str(i)] = x["paths"]
        out.append({**{k: v for k, v in x.items() if k != "paths"}, "geo": i, "m": [1, 0, 0, 1, 0, 0]})
    return dict(geos=geos, shapes=out, layers={"1": LAYER}, **more)


class Lessons(unittest.TestCase):
    def test_each_has_its_own_cutter(self):
        a = practice.Lessons()
        x, y = a.get("aaaaaaaa1"), a.get("bbbbbbbb2")
        self.assertNotEqual(x.emu.port, y.emu.port)
        self.assertIs(a.get("aaaaaaaa1"), x)
        self.assertEqual(x.emu.rate, 1)
        a.end("aaaaaaaa1")
        self.assertTrue(x.emu.closed)
        self.assertEqual(list(a.all), ["bbbbbbbb2"])
        with self.assertRaises(g.JobError):
            a.get("../x")
        a.end("bbbbbbbb2")

    def test_old_ones_are_closed_and_there_is_a_limit(self):
        a = practice.Lessons()
        a.MOST = 2
        x = a.get("aaaaaaaa1")
        a.get("bbbbbbbb2")
        with self.assertRaises(g.JobError):
            a.get("cccccccc3")
        a.all["aaaaaaaa1"][1] -= a.IDLE + 1
        a.get("cccccccc3")
        self.assertTrue(x.emu.closed)
        for k in list(a.all):
            a.end(k)


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.tmp = s.JOBS, tempfile.TemporaryDirectory()      # not your own jobs, sheets or cutter address
        s.JOBS = Path(cls.tmp.name) / "jobs"
        cls.srv = s.start(0)
        s.Handler.bed = s.sheets.Bed(s.ROOT, s.JOBS, s.ROOT / "app/test_data/bed.json")        # a used sheet, with old cuts on it
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        s.JOBS = cls.old
        cls.tmp.cleanup()

    def ask(self, method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", s.Handler.port, timeout=60)
        c.request(method, path, body and json.dumps(body), {k.replace("_", "-"): v for k, v in head.items()})
        r = c.getresponse()
        out = r.status, r.read()
        c.close()
        return out

    def test_one_window(self):
        """The window opened last works. One that only came back by itself after a restart doesn't take over."""
        s.Handler.live = None
        claim = lambda **q: self.ok("/window", q)["yours"]
        state = lambda w: self.ask("GET", "/state", X_Token=s.TOKEN, X_Window=w)[0]
        self.assertTrue(claim(window="a", reload=True))
        self.assertFalse(claim(window="b", reload=True, was="x"))
        self.assertTrue(claim(window="c", reload=True, was="a"))        # the same window, reloaded
        self.assertTrue(claim(window="d"))
        self.assertEqual((state("c"), state("d")), (409, 200))
        self.assertEqual(self.ask("POST", "/machine", dict(do="phone", what="stale"), X_Token=s.TOKEN, X_Window="c")[0], 409)
        self.assertEqual(self.ask("GET", "/state", X_Token=s.TOKEN)[0], 200)        # the phone

    def ok(self, path, body=None):
        code, r = self.ask("POST" if body else "GET", path, body, X_Token=s.TOKEN)
        self.assertEqual(code, 200, r[:300])
        return json.loads(r)

    def test_only_its_own_page_is_answered(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")
        self.assertEqual(self.ask("GET", "/")[0], 200)
        self.assertEqual(self.ask("GET", "/", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("GET", "/state")[0], 403)
        self.assertEqual(self.ask("POST", "/import", {"name": "a.svg", "text": SVG})[0], 403)
        self.assertEqual(self.ask("GET", "/state", X_Token=s.TOKEN, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.ask("GET", "/../tools/metalfab_load.py", X_Token=s.TOKEN)[0], 404)
        for bad in ({"job": 3}, {"shapes": 3}, {"shapes": [{"geo": 1}], "geos": {}}):
            self.assertEqual(self.ask("POST", "/make", bad, X_Token=s.TOKEN)[0], 400)

    def test_locked_22ga_numbers_never_change(self):
        """An afternoon of test cuts on 2026-12-27. Don't edit these to make a test pass."""
        m = s.materials()["22ga"]
        self.assertTrue(m["tested"])
        self.assertEqual([m[k] for k in ("speed", "power", "height", "kerf", "lead", "start")], [120, 100, .3, .084, 1.0, "corner"])
        self.assertEqual(m["manual"], dict(gas="air", psi=100, focus=-3, nozzle="ordinary 2 mm"))

    def test_everything_the_screen_asks_for(self):
        self.assertEqual(len(self.ok("/import", {"name": "a.svg", "text": SVG})["shapes"]), 1)
        two = ask(square(10, 10, 20), disc(30, 20, 5))
        self.assertEqual(len(self.ok("/combine", {**two, "op": "union"})["paths"]), 1)
        self.assertEqual(len(self.ok("/offset", {**ask(square(10, 10, 20)), "d": 2, "join": "round"})["paths"]), 1)
        self.assertEqual(self.ok("/make", ask(square(10, 10, 20)))["cuts"], 1)
        self.assertIn("<path", self.ok("/export", {**two, "format": "svg"})["text"])
        self.assertIn("CIRCLE", self.ok("/export", {**two, "format": "dxf"})["text"])
        self.assertGreater(len(self.ok("/state")["cuts"]), 14)
        code, r = self.ask("POST", "/make", ask(square(10, 10, 20), square(20, 20, 20)), X_Token=s.TOKEN)
        self.assertEqual((code, sorted(json.loads(r)["shapes"])), (400, [0, 1]))

    def test_text_script_fonts_and_bridges(self):
        t = dict(font="Arial", size=20, align="left")
        self.assertEqual(len(self.ok("/text", {**t, "text": "ROSE"})["letters"]), 4)
        script = next((f for f in ("Segoe Script", "Brush Script MT Italic", "Brush Script MT") if f in s.fonts.names()), None)
        if script:
            got = self.ok("/text", {**t, "font": script, "text": "rose"})["letters"]
            self.assertLess(len(got), 4)
        o = self.ok("/text", {**t, "text": "O"})["letters"][0]["paths"]
        q = ask(dict(paths=o, layer=1), width=2)
        self.assertEqual([len(p) for p in [self.ok("/bridge", q)["shapes"][0]]], [1])          # a C-like shape: nothing loose
        self.assertEqual(len(self.ok("/bridge", {**q, "two": True})["shapes"][0]), 2)

    def test_placing_avoids_todays_cuts(self):
        sheet = dict(paths=[s.drawio.polyline(s.Handler.bed.conf["stock"], True)])
        q = ask(*[square(0, 0, 40, 30)] * 40, gap=2, margin=3, avoid=[])
        q["geos"]["sheet"] = sheet["paths"]
        q["stock"] = [{"geo": "sheet"}]
        got = [p for p in self.ok("/nest", q)["places"] if p]
        self.assertGreater(len(got), 15)
        used = s.Handler.bed.used()
        for t, x, y in got:
            m = s.stock.fill(s.stock.spin([[(0, 0), (40, 0), (40, 30), (0, 30)]], t), -x, -y, s.stock.N, s.stock.N)
            self.assertTrue(m.any())
            self.assertFalse((m & used).any())


class Saving(unittest.TestCase):
    def test_save_and_open(self):
        old = s.JOBS, s.ROOT
        with tempfile.TemporaryDirectory() as t:
            s.JOBS, s.ROOT = Path(t) / "jobs", Path(t)
            try:
                q = {**ask(square(10, 10, 20)), "name": "../my part: 1", "doc": {"metalfab": 2, "x": 5}}
                r = s.save(q)
                self.assertEqual(r["name"], "my part 1")
                self.assertEqual({f.parent for f in Path(t).rglob("*.*")}, {s.JOBS})
                self.assertTrue(s.save(q)["exists"])
                self.assertEqual(s.saved_jobs()[0]["gcode"], True)
                bad = {**ask(square(600, 10, 20)), "name": "my part 1", "doc": {"metalfab": 2}, "overwrite": True}
                self.assertIn("off the bed", s.save(bad)["why"])            # the drawing is kept, the stale G-code isn't
                self.assertEqual(s.saved_jobs()[0]["gcode"], False)
                m = s.save_material(dict(title="16 ga test", psi=90, focus=-2, settings=dict(speed=60, power=100, height=.3, kerf=.1, lead=1, start="corner")))
                self.assertEqual(m["materials"]["own-16-ga-test"]["speed"], 60)
                self.assertIn("22ga", m["materials"])
                mat = dict(title="16 ga test", psi=90, focus=-2, settings=dict(speed=70, power=100, height=.3, kerf=.1, lead=1, start="corner"))
                self.assertFalse(m["materials"]["own-16-ga-test"]["tested"])
                self.assertTrue(s.save_material({**mat, "lock": True})["materials"]["own-16-ga-test"]["tested"])
                kept = (s.JOBS / "materials.json").read_bytes()
                for k in ("own-16-ga-test", "22ga"):        # locked ones too, and the numbers stay as they are
                    s.save_material(dict(key=k, notes="lump at the end"))
                    self.assertEqual(s.materials()[k]["notes"], "lump at the end")
                for bad in (mat, {**mat, "title": "16 GA  test!"}, {**mat, "title": "22ga steel (0.030in / 0.76mm), air"}, {"delete": "own-16-ga-test"}, {"delete": "22ga"}):
                    with self.assertRaises(s.g.JobError):
                        s.save_material(bad)
                self.assertEqual((s.JOBS / "materials.json").read_bytes(), kept)
                (s.JOBS / "materials.json").write_text("{broken")
                with self.assertRaises(s.g.JobError):
                    s.save_material({**mat, "title": "other"})
                self.assertEqual((s.JOBS / "materials.json").read_text(), "{broken")
            finally:
                s.JOBS, s.ROOT = old
        for n in ("", "...", "con", "/\\"):
            with self.assertRaises(g.JobError):
                s.job_name(n)


class PretendCutter(unittest.TestCase):
    def setUp(self):
        self.p = practice.Practice(patience=6)
        self.p.emu.set(rate=5)
        self.data = s.planner.make([square(100, 100, 60), disc(130, 130, 10)], {1: LAYER})[0]

    def wait(self, *states, t=20):
        end = time.time() + t
        while time.time() < end:
            if self.p.state in states:
                return self.p.state
            time.sleep(0.03)
        self.fail(f"still {self.p.state}: {self.p.log}")

    def test_a_whole_job(self):
        self.assertFalse(self.p.emu.press())            # nothing loaded: the button does nothing
        self.p.load(self.data, 100)
        self.wait("ready")
        self.assertEqual(self.p.emu.file, self.data)
        time.sleep(0.6)
        self.assertEqual(self.p.state, "ready")         # it never starts by itself
        with self.assertRaisesRegex(g.JobError, "already"):
            self.p.load(self.data, 100)
        self.p.emu.press()
        self.wait("cutting")
        self.wait("finished")
        self.assertEqual(sum(m[0] == "cut" for m in self.p.emu.done_jobs[0]), sum(m[0] == "cut" for m in g.check(self.data)[0]))

    def test_cancel_before_and_during(self):
        self.p.load(self.data, 100)
        self.wait("ready")
        self.p.cancel()
        self.wait("cancelled")
        self.assertEqual(self.p.emu.done_jobs, [])
        self.p.emu.set(rate=1)
        self.p.load(self.data, 100)
        self.wait("ready")
        self.p.emu.press()
        self.wait("cutting")
        time.sleep(1)
        self.p.cancel()
        self.wait("cancelled")
        self.assertLess(len(self.p.emu.done_jobs[0]), len(g.check(self.data)[0]))

    def test_faults(self):
        for k, why in ((dict(psi=60), "60 PSI"), (dict(psi=100, alarm="FLAME"), "alarm"), (dict(alarm="", reject=True), "rejected")):
            self.p.emu.set(**k)
            self.p.load(self.data, 100)
            self.wait("failed")
            self.assertIn(why, self.p.log[-1]["text"])
            self.assertEqual(self.p.emu.mode, "P_IDLE")

    def test_stop_at_the_machine(self):
        self.p.emu.set(rate=1)
        self.p.load(self.data, 100)
        self.wait("ready")
        self.p.emu.press()
        self.wait("cutting")
        self.p.emu.stop()
        self.wait("stopped")

    def test_dropped_connection_in_a_cut(self):
        self.p.emu.set(rate=1)
        self.p.load(self.data, 100)
        self.wait("ready")
        self.p.emu.press()
        self.wait("cutting")
        self.p.emu.set(offline=True)
        self.wait("reconnecting")
        time.sleep(1)
        self.assertTrue(self.p.emu.running)             # the cut isn't ruined by a network hiccup
        self.p.emu.set(offline=False)
        self.wait("cutting")
        self.p.emu.set(rate=50)
        self.wait("finished")


class OnlyOneWayToTheCutter(unittest.TestCase):
    """The real cutter is reached through machine.py alone, and nothing starts a cut on it."""

    def test_the_code(self):
        own = {f.name: f.read_text(encoding="utf8") for f in [*s.HERE.glob("*.py"), *(s.HERE / "web").glob("*")] if not f.name.startswith("test_")}
        text = "".join(own.values())
        self.assertIsNone(re.search(r"192\.168|\b10\.\d+\.\d+\.\d+", text))            # no cutter's address in a public repository
        self.assertEqual({n for n, t in own.items() if re.search(r"\bHead\(|metalfab_head", t)}, {"machine.py"})
        self.assertEqual({n for n, t in own.items() if re.search(r"\bCutter\(", t)}, {"practice.py"})
        self.assertIn('HOST = "127.0.0.1"', own["practice.py"])
        self.assertIsNone(re.search(r"(?i)autostart|processing/state|\.press\(", own["machine.py"] + own["runner.py"] + own["machine.js"] + own["phone.py"].replace("if not m.emu.press():", "", 1) + own["phone.js"]))      # the phone's one press is on the pretend cutter
        self.assertNotIn("emu", own["machine.py"])          # and the real cutter's class has no such thing to press
        theirs = own["assistant.py"] + own["assistant.js"]
        for ok in ("await call('/machine')", "await drive('gas',{on:q.open})"):         # an assistant may read the cutter and work the gas valve, nothing else
            self.assertEqual(theirs.count(ok), 1)
            theirs = theirs.replace(ok, "")
        self.assertIsNone(re.search(r"/machine\b|/sheet\b|cutter\.\w+\(|\bdrive\(", theirs))


if __name__ == "__main__":
    unittest.main()
