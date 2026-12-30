"""The phone at the machine, tried on the pretend cutter. Nothing here can reach the real one.

The screen part needs Playwright and a browser (BROWSER=msedge or chrome uses an installed one). Without them it's skipped.
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "tools")]
import phone
import qr
import server as s
import sheets
from test_planner import LAYER, square

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = s.ROOT


def job(x=300, y=60, side=40):
    return dict(geos={"0": square(x, y, side)["paths"]}, shapes=[dict(geo=0, m=[1, 0, 0, 1, 0, 0], layer="1")], layers={"1": LAYER},
                name="Bracket", psi=100, set=dict(focus=-3, psi=100, nozzle="ordinary 2 mm"), calibrated=True)


ANDROID = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36"
WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140"


class Rig(unittest.TestCase):
    """On MetalFab, but the address is the pretend cutter's."""
    emulated = False

    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.old, s.JOBS = s.JOBS, Path(self.t.name) / "jobs"
        s.JOBS.mkdir()
        (s.JOBS / "control.json").write_text(json.dumps(dict(emulated=self.emulated)))
        self.srv = s.start(0)
        s.Handler.bed = sheets.Bed(s.ROOT, s.JOBS, s.ROOT / "app/test_data/bed.json")
        s.Handler.bed.conf["stock"], s.Handler.bed.conf["cuts"] = [[0, 0], [610, 0], [610, 610], [0, 610]], [dict(id=1, name="hole", rect=[100, 100, 80, 80])]
        s.Handler.bed.real = s.Handler.bed.read_cuts()
        self.phone, self.emu = s.Handler.phone, s.Handler.run.emu
        self.m = s.Handler.run if self.emulated else s.Handler.cutter
        self.phone.bed = s.Handler.bed
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        if not self.emulated:
            self.m.connect("127.0.0.1")
        end = time.time() + 10
        while not self.m.info()["connected"]:
            self.assertLess(time.time(), end)
            time.sleep(0.05)

    def tearDown(self):
        self.m.cancel()
        self.wait("idle", "finished", "stopped", "cancelled", "failed")
        s.Handler.cutter.disconnect()
        self.srv.shutdown()
        self.srv.server_close()
        s.JOBS = self.old
        self.t.cleanup()

    def wait(self, *states, t=25):
        end = time.time() + t
        while self.m.state not in states:
            self.assertLess(time.time(), end, f"still {self.m.state}: {self.m.log}")
            time.sleep(0.02)

    def ask(self, method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", s.Handler.port, timeout=60)
        c.request(method, path, body and json.dumps(body), {"X-Token": s.TOKEN, **{k.replace("_", "-"): v for k, v in head.items()}})
        r = c.getresponse()
        out = r.status, r.read()
        c.close()
        return out[0], json.loads(out[1]) if out[1][:1] in (b"{", b"[") else out[1]

    def pc(self, **q):
        code, r = self.ask("POST", "/machine", q)
        self.assertEqual(code, 200, r)
        return r

    def do(self, do, code=200, **q):
        got, r = self.ask("POST", "/phone/do", dict(dict(do=do, emulated=self.emulated), **q))
        self.assertEqual(got, code, r)
        return r if code == 200 else r["error"]

    def now(self):
        return self.ask("GET", "/phone/now")[1]


class Page(Rig):
    def test_a_phone_gets_its_own_page(self):
        title = b"<title>SheetCut phone</title>"
        self.assertIn(title, self.ask("GET", "/", User_Agent=ANDROID)[1])
        self.assertNotIn(title, self.ask("GET", "/", User_Agent=WINDOWS)[1])                       # a PC, or a phone asking for the desktop site
        s.Handler.shared = True                                  # as when it's started for the network
        self.assertIn(title, self.ask("GET", "/", User_Agent=ANDROID, Host=f"192.168.1.5:{s.Handler.port}")[1])     # from the network
        self.assertEqual(self.ask("GET", "/", User_Agent=ANDROID, Host="evil.example")[0], 403)
        for method, path, body in (("GET", "/phone/now", None), ("GET", "/phone/map", None), ("POST", "/phone/do", dict(do="cancel", emulated=False))):
            self.assertEqual(self.ask(method, path, body, X_Token="guess")[0], 403, path)                   # another site's page has no token
            self.assertEqual(self.ask(method, path, body, Origin="http://evil.example")[0], 403, path)


    def test_the_address_and_its_qr_code(self):
        self.assertEqual(self.ask("GET", "/address", X_Token="guess")[0], 403)
        with mock.patch.object(phone, "addresses", lambda toward="": ["192.0.2.5", "198.51.100.7"]):
            s.Handler.shared = False
            self.assertEqual(self.ask("GET", "/address")[1], dict(shared=False, urls=[], qr=None))       # started for this PC only
            s.Handler.shared = True
            r = self.ask("GET", "/address")[1]
        self.assertEqual(r["urls"], [f"http://{a}:{s.Handler.port}/" for a in ("192.0.2.5", "198.51.100.7")])
        self.assertEqual(r["qr"], qr.code(r["urls"][0]))

    def test_a_qr_code_reads_back(self):
        for text in ("http://192.0.2.5:8610/", "http://255.255.255.255:65535/", "x" * 42):
            self.assertEqual(self.read(qr.code(text)), text)
        self.assertRaises(ValueError, qr.code, "x" * 43)

    def read(self, rows):
        """What a reader does, on a clean code: skip the fixed squares, undo the pattern, check the remainder, take the letters."""
        n, bits = len(rows), ""
        fixed = lambda x, y: (x < 9 and y < 9 or x > 20 and y < 9 or x < 9 and y > 20 or 6 in (x, y) or 20 <= x <= 24 and 20 <= y <= 24)      # noqa: E731
        for k, right in enumerate([x for x in range(n - 1, 7, -2)] + [5, 3, 1]):
            for y in range(n) if k % 2 else range(n - 1, -1, -1):
                bits += "".join(str(int(rows[y][x]) ^ ((x + y) % 2 == 0)) for x in (right, right - 1) if not fixed(x, y))
        got = [int(bits[i:i + 8], 2) for i in range(0, 560, 8)]
        for i in range(26):
            root, total = 1, 0
            for _ in range(i):
                root = qr.times(root, 2)
            for b in got:
                total = qr.times(total, root) ^ b
            self.assertEqual(total, 0)
        size = int(bits[4:12], 2)
        return bytes(int(bits[12 + 8 * i:20 + 8 * i], 2) for i in range(size)).decode()


class AtTheMachine(Rig):
    def test_moving(self):
        self.assertEqual(self.do("jog", axis="x", mm=-50)["head"]["x"], 560)
        self.assertEqual(self.do("to", at=[200, 300])["head"], dict(x=200, y=300, z=0))
        self.assertEqual(self.do("park")["head"], dict(x=200, y=0, z=0))
        self.assertIn("job", self.do("frame", 400))
        self.pc(do="phone", what="send", **job())
        self.emu.asked.clear()
        self.do("frame")
        went = [(d["x"], d["y"]) for *_, d in self.emu.asked if d.get("action") == "go_to" and "x" in d]
        self.assertEqual(len(went), 5)
        self.assertEqual(went[0], went[-1])
        self.assertTrue(all(290 < x < 350 and 50 < y < 110 for x, y in went), went)
        self.assertIn("a step", self.do("jog", 400, axis="x", mm=200))
        self.do("start", 400)
        self.assertIn("on the machine", self.do("press", 400))         # nothing here presses the real one

    def test_frame_can_be_stopped(self):
        self.pc(do="phone", what="send", **job(side=400, x=190, y=190))
        self.emu.asked.clear()
        t = threading.Thread(target=self.do, args=("frame",))
        t.start()
        time.sleep(0.5)
        self.do("halt")
        t.join(20)
        self.assertLess(sum("x" in d for *_, d in self.emu.asked if d.get("action") == "go_to"), 5)

    def test_calibrating(self):
        self.pc(do="phone", what="send", **{**job(), "calibrated": False})
        self.assertIn("calibrated first", self.do("load", 400, no=1))
        for bad in ([140, 140], [95, 140], [3, 300]):
            self.assertIn("solid metal", self.do("calibrate", 400, at=bad))
        self.do("calibrate", at=[400, 400])
        self.assertFalse(self.now()["job_sent"]["again"])
        self.assertEqual(self.m.calibrations, 1)
        self.assertEqual(self.now()["cal_at"], [400, 400])

    def test_a_job_with_a_pause(self):
        self.do("calibrate", at=[400, 400])
        self.do("load", 400, no=1)
        self.pc(do="phone", what="send", **job())
        self.pc(do="phone", what="send", **job(side=60))
        self.assertIn("changed", self.do("load", 400, no=1))
        self.assertEqual(self.now()["job_sent"]["set"], dict(focus=-3, psi=100, nozzle="ordinary 2 mm"))
        self.assertTrue(self.ask("GET", "/phone/map")[1]["moves"])
        self.emu.set(rate=1)
        self.do("load", no=2)
        self.wait("ready")
        time.sleep(0.5)
        self.assertEqual(self.emu.info()["sub"], "workReady")          # it waits for the button
        self.do("pause", 400)
        self.emu.press()
        self.wait("cutting")
        self.do("pause")
        end = time.time() + 5
        while self.m.info()["paused"] != "yes" and time.time() < end:
            time.sleep(0.05)
        a = self.emu.info()["at"], self.m.info()["job"]["at"]
        time.sleep(1)
        b = self.emu.info()["at"], self.m.info()["job"]["at"]
        self.assertEqual(a[0], b[0])
        self.assertLess(b[1] - a[1], 0.5)
        self.assertEqual(self.m.state, "cutting")
        self.emu.press()                        # only the button carries on
        self.emu.set(rate=1000)
        self.wait("finished")
        self.assertEqual(self.m.info()["paused"], "")

    def test_a_refused_pause_leaves_the_cut_alone(self):
        self.do("calibrate", at=[400, 400])
        self.pc(do="phone", what="send", **job())
        self.emu.set(rate=1)
        self.do("load", no=1)
        self.wait("ready")
        self.emu.press()
        self.wait("cutting")
        self.emu.running, was = False, self.emu.running         # makes it say no
        self.emu.elapsed = self.emu.at()
        self.do("pause")
        time.sleep(1)
        self.assertEqual((self.m.state, self.m.paused), ("cutting", ""))
        self.assertIn("Not paused", self.m.log[-1]["text"])
        self.emu.begun, self.emu.running = time.time(), was
        self.do("cancel")
        self.wait("cancelled")

    def test_another_sheet_drops_the_job(self):
        self.pc(do="phone", what="send", **job())
        s.Handler.bed.conf = {**s.Handler.bed.conf, "id": "other"}
        self.assertIsNone(self.now()["job_sent"])
        self.do("load", 400, no=1)


    def test_keep_out_areas(self):
        area = [[300, 300], [360, 300], [360, 360], [300, 360]]
        was = self.now()["map"]
        self.pc(do="phone", what="stale", why="Nothing is drawn on the PC yet", keep=[area])         # there needn't be a job
        self.assertEqual(self.ask("GET", "/phone/map")[1]["keep"], [area])
        self.assertNotEqual(self.now()["map"], was)             # so the phone fetches them
        self.assertIn("solid metal", self.do("calibrate", 400, at=[330, 330]))
        self.pc(do="phone", what="stale", why="Nothing is drawn on the PC yet", keep=[])
        self.assertEqual(self.ask("GET", "/phone/map")[1]["keep"], [])
        self.do("calibrate", at=[330, 330])

    def test_switched_on_the_pc(self):
        self.assertIn("just switched to MetalFab", self.do("jog", 400, axis="x", mm=-5, emulated=True))
        self.pc(do="mode", emulated=True)
        self.assertTrue(self.now()["emulated"])
        self.assertIn("just switched to Emulated", self.do("jog", 400, axis="x", mm=-5))


class OnEmulated(Rig):
    emulated = True

    def test_a_cut(self):
        self.assertFalse(self.now()["now"]["calibrated"])
        self.do("calibrate", at=[400, 400])
        self.assertTrue(self.now()["now"]["calibrated"])
        self.do("press", 400)                                   # nothing is loaded
        self.pc(do="phone", what="send", **{**job(), "psi": 116, "set": dict(focus=-8, psi=116, nozzle="ordinary 2 mm")}, hand=dict(focus=-8, psi=116, nozzle="ordinary 2 mm"))
        self.assertEqual(self.emu.psi, 116)                     # its air is what the job wants
        self.do("load", no=1)
        self.wait("ready")
        self.assertEqual(self.emu.rate, 1)
        self.do("press")
        self.wait("cutting")
        time.sleep(1)
        j = self.now()["job"]
        self.assertAlmostEqual(j["at"], 1, delta=0.9)
        self.assertGreater(j["seconds"], 1)
        self.wait("finished")
        self.assertFalse(s.Handler.cutter.info()["connected"])


@unittest.skipUnless(sync_playwright, "Playwright isn't installed")
class Screen(Rig):
    emulated = True

    def test_both_screens(self):
        wrong = []
        with sync_playwright() as p:
            b = p.chromium.launch(channel=os.environ.get("BROWSER"))
            pc = b.new_page(bypass_csp=True, viewport={"width": 1500, "height": 950})
            ph = b.new_context(bypass_csp=True, viewport={"width": 360, "height": 660}, device_scale_factor=3, has_touch=True, is_mobile=True, user_agent=ANDROID).new_page()
            for page in (pc, ph):
                page.on("pageerror", lambda e: wrong.append(str(e)))
                page.goto(f"http://127.0.0.1:{s.Handler.port}/")
            pc.wait_for_function("typeof S!=='undefined'&&S&&M", timeout=60000)
            pc.evaluate("for(const d of document.querySelectorAll('dialog[open]')) d.close()")
            ph.wait_for_function("N?.connected&&M&&$('conn').textContent==='Emulated'")
            self.assertTrue(ph.is_disabled("#load"))
            pc.evaluate("add([newShape('rect',{p:{w:60,h:60,r:0},m:G.move(450,450)})])")
            ph.wait_for_function("N.job_sent&&!N.job_sent.stale&&M.moves.length")                   # nobody sent it
            pc.evaluate("{const k=newShape('rect',{p:{w:50,h:50,r:0},m:G.move(300,300)}); add([k]); const id=doc.layers.find(l=>l.role==='keep').id, n=doc.shapes.at(-1).id; commit({...doc,shapes:doc.shapes.map(x=>x.id===n?{...x,layer:id}:x)})}")
            ph.wait_for_function("M.keep.length===1&&!onMetal([300,300])&&onMetal([380,300])")
            self.assertEqual(ph.evaluate("[...document.querySelectorAll('#jog button,#play button')].map(b=>b.getBoundingClientRect()).filter(r=>r.width<56||r.height<56||r.right>innerWidth||r.bottom>innerHeight).length"), 0)

            def tap(x, y):
                r = ph.locator("#map").bounding_box()
                k = min(r["width"], r["height"]) / 610
                ph.touchscreen.tap(r["x"] + r["width"] / 2 + (x - 305) * k, r["y"] + r["height"] / 2 + (y - 305) * k)
            ph.tap("#cal")
            tap(380, 300)                                       # where the finger is, and no long press
            ph.wait_for_function("$('cal').className==='ok'&&!doing&&!$('load').disabled", timeout=30000)
            self.assertAlmostEqual(self.m.info()["now"]["head"]["x"], 380, delta=4)
            pc.wait_for_function("$('pCal').classList.contains('good')")
            ph.tap("[aria-label=Right]")
            ph.wait_for_function("!doing&&N.now.head.x>384", timeout=30000)
            pc.wait_for_function(f"Math.abs(practiceOn.machine.head[0]-{self.m.info()['now']['head']['x']})<.1")
            ph.wait_for_function("!$('load').disabled")
            ph.tap("#load")                                     # no questions first
            for page, left, total in ((ph, "ran", "total"), (pc, "pRan", "pTotal")):
                page.wait_for_function(f"$('{left}').textContent==='0:00'&&/^0:0[1-9]$/.test($('{total}').textContent)", timeout=30000)
            ph.wait_for_function("N.state==='ready'&&!$('press').disabled")
            ph.tap("#press")
            ph.wait_for_function("N.state==='cutting'&&$('ran').textContent!=='0:00'")
            pc.wait_for_function("practiceOn.state==='cutting'&&$('pRan').textContent!=='0:00'")
            pc.click("#pCancel")                                # either one can stop it
            ph.wait_for_function("N.state==='cancelled'")
            b.close()
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
