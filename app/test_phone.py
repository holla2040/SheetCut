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

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "tools")]
import phone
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


class Rig(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.old, s.JOBS = s.JOBS, Path(self.t.name) / "jobs"
        self.srv = s.start(0)
        s.Handler.bed = sheets.Bed(s.ROOT, s.JOBS, s.ROOT / "app/test_data/bed.json")
        s.Handler.bed.conf["stock"], s.Handler.bed.conf["cuts"] = [[0, 0], [610, 0], [610, 610], [0, 610]], [dict(id=1, name="hole", rect=[100, 100, 80, 80])]
        s.Handler.bed.real = s.Handler.bed.read_cuts()
        self.phone, self.m, self.emu = s.Handler.phone, s.Handler.cutter, s.Handler.run.emu
        self.phone.bed = s.Handler.bed
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.key = ""

    def tearDown(self):
        self.m.cancel()
        self.wait("idle", "finished", "stopped", "cancelled", "failed")
        self.m.wanted = False
        self.m.disconnect()
        self.phone.close()
        self.srv.shutdown()
        self.srv.server_close()
        s.JOBS = self.old
        self.t.cleanup()

    def wait(self, *states, t=25):
        end = time.time() + t
        while self.m.state not in states:
            self.assertLess(time.time(), end, f"still {self.m.state}: {self.m.log}")
            time.sleep(0.02)

    def ask(self, method, path, body=None, at="127.0.0.1", phone=True, **head):
        c = http.client.HTTPConnection(at, self.phone.port, timeout=60)
        c.request(method, path, body and json.dumps(body), {**({"X-Phone": self.key} if phone else {}), **{k.replace("_", "-"): v for k, v in head.items()}})
        r = c.getresponse()
        out = r.status, r.read()
        c.close()
        return out[0], json.loads(out[1]) if out[1][:1] in (b"{", b"[") else out[1]

    def pc(self, **q):
        code, r = self.ask("POST", "/machine", q, phone=False, X_Token=s.TOKEN)
        self.assertEqual(code, 200, r)
        return r

    def do(self, do, code=200, **q):
        got, r = self.ask("POST", "/do", dict(do=do, **q))
        self.assertEqual(got, code, r)
        return r if code == 200 else r["error"]

    def pair(self):
        self.key = self.ask("POST", "/pair", dict(code=self.pc(do="phone", what="pair")["code"]))[1]["key"]


class Pairing(Rig):
    def test_only_a_paired_phone_gets_in(self):
        self.assertFalse(self.phone.srvs)                   # the network isn't let in until it's asked for
        lan = phone.addresses()
        code = self.pc(do="phone", what="pair")["code"]
        self.assertEqual(self.ask("GET", "/")[0], 200)
        for method, path, body in (("GET", "/now", None), ("GET", "/map", None), ("GET", "/bed.jpg", None), ("GET", "/machine.jpg?key=1&n=0", None), ("POST", "/do", dict(do="cancel"))):
            self.assertEqual(self.ask(method, path, body)[0], 401, path)
        for a in list(self.phone.srvs):
            self.assertIn(a, lan)
            pc = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140"
            self.assertIn(b"Pair this phone", self.ask("GET", "/", at=a, phone=False, User_Agent=pc)[1])     # the same port, but only the phone's page from the network
            for path in ("/state", "/machine", "/index.html", "/jobs", "/mcp"):
                self.assertEqual(self.ask("GET", path, at=a, phone=False, X_Token=s.TOKEN)[0], 401, path)
            self.assertEqual(self.ask("POST", "/save", dict(name="x"), at=a, phone=False, X_Token=s.TOKEN)[0], 401)
            self.assertEqual(self.ask("POST", "/mcp", dict(id=1), at=a, phone=False)[0], 401)
            self.assertEqual(self.ask("GET", "/state", at=a, phone=False, X_Token=s.TOKEN, Cookie="sheetcut=guess")[0], 401)
        self.assertNotIn(b"Pair this phone", self.ask("GET", "/", phone=False, User_Agent="Mozilla/5.0 (Windows NT 10.0)")[1])
        self.assertIn(b"Pair this phone", self.ask("GET", "/", phone=False, User_Agent="Mozilla/5.0 (Linux; Android 10; K) Chrome/140 Mobile Safari/537.36")[1])
        self.assertEqual(self.ask("GET", "/", Host="evil.example:%d" % self.phone.port)[0], 403)
        self.assertEqual(self.ask("POST", "/pair", dict(code=code), Origin="http://evil.example")[0], 403)
        self.key = self.ask("POST", "/pair", dict(code=code))[1]["key"]
        self.assertEqual(self.ask("GET", "/now")[0], 200)
        self.assertEqual(self.ask("POST", "/pair", dict(code=code))[0], 400)           # once
        for a in list(self.phone.srvs):         # paired, and asking the browser for the desktop site
            page = lambda agent: self.ask("GET", "/", at=a, phone=False, Cookie=f"sheetcut={self.key}", User_Agent=agent)[1]
            self.assertIn(s.TOKEN.encode(), page("Mozilla/5.0 (X11; Linux x86_64) Chrome/140 Safari/537.36"))
            self.assertIn(b"Pair this phone", page("Mozilla/5.0 (Linux; Android 10; K) Chrome/140 Mobile Safari/537.36"))
            code2, st = self.ask("GET", "/state", at=a, phone=False, X_Token=s.TOKEN, Cookie=f"sheetcut={self.key}")
            self.assertEqual((code2, st["here"], st["local"]), (200, True, False))
            self.assertEqual(self.ask("GET", "/machine", at=a, phone=False, X_Token=s.TOKEN, Cookie=f"sheetcut={self.key}")[0], 200)
            self.assertEqual(self.ask("GET", "/state", at=a, phone=False, Cookie=f"sheetcut={self.key}")[0], 403)          # another site's page has no token
            self.assertEqual(self.ask("POST", "/machine", dict(do="phone", what="pair"), at=a, phone=False, X_Token=s.TOKEN, Cookie=f"sheetcut={self.key}")[0], 400)
            self.assertEqual(self.ask("POST", "/mcp", dict(id=1), at=a, phone=False, Cookie=f"sheetcut={self.key}")[0], 403)
        self.assertNotIn(self.key, (s.JOBS / "phone.json").read_text())
        self.assertTrue(phone.Phone(s.JOBS / "phone.json", self.m, s.Handler.bed).knows(self.key))        # still paired after a restart
        self.pc(do="phone", what="forget")
        self.assertFalse(self.phone.knows(self.key))
        self.assertFalse(self.phone.srvs)

    def test_guessing(self):
        code = self.pc(do="phone", what="pair")["code"]
        wrong = f"{(int(code) + 1) % 10**6:06d}"
        for _ in range(phone.TRIES):
            self.assertEqual(self.ask("POST", "/pair", dict(code=wrong))[0], 400)
        self.assertIn("used up", self.ask("POST", "/pair", dict(code=code))[1]["error"])
        code = self.pc(do="phone", what="pair")["code"]
        self.phone.until = 0
        self.assertEqual(self.ask("POST", "/pair", dict(code=code))[0], 400)


class AtTheMachine(Rig):
    def setUp(self):
        super().setUp()
        self.pair()
        self.m.ip = "127.0.0.1"
        self.do("connect")

    def test_moving(self):
        self.assertEqual(self.do("jog", axis="x", mm=-50)["head"]["x"], 560)
        self.assertEqual(self.do("to", at=[200, 300])["head"], dict(x=200, y=300, z=0))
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
        self.do("press", 400)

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
        self.assertFalse(self.ask("GET", "/now")[1]["job_sent"]["again"])
        self.assertEqual(self.m.calibrations, 1)

    def test_a_job_with_a_pause(self):
        self.do("load", 400, no=1)
        self.pc(do="phone", what="send", **job())
        self.pc(do="phone", what="send", **job(side=60))
        self.assertIn("changed", self.do("load", 400, no=1))
        self.assertEqual(self.ask("GET", "/now")[1]["job_sent"]["set"], dict(focus=-3, psi=100, nozzle="ordinary 2 mm"))
        self.assertTrue(self.ask("GET", "/map")[1]["moves"])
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
        self.assertIsNone(self.ask("GET", "/now")[1]["job_sent"])
        self.do("load", 400, no=1)


@unittest.skipUnless(sync_playwright, "Playwright isn't installed")
class Screen(Rig):
    def test_on_a_galaxy_s24(self):
        shots, wrong = os.environ.get("SHOTS"), []
        shot = lambda name: shots and page.screenshot(path=f"{shots}/{name}.png")
        with sync_playwright() as p:
            b = p.chromium.launch(channel=os.environ.get("BROWSER"))
            page = b.new_page(bypass_csp=True, viewport={"width": 360, "height": 660}, device_scale_factor=3, has_touch=True, is_mobile=True,
                              user_agent="Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36")       # Chrome's own bar takes the rest
            page.on("pageerror", lambda e: wrong.append(str(e)))
            code = self.pc(do="phone", what="pair")["code"]
            page.goto(f"http://127.0.0.1:{self.phone.port}/")
            shot("pair")
            page.fill("#code", code)
            page.click("#pair button")
            page.wait_for_selector("#app", state="visible")
            self.m.ip = "127.0.0.1"
            self.pc(do="phone", what="send", **{**job(), "calibrated": False})
            page.wait_for_function("$('load').textContent==='Connect'&&!$('load').disabled")
            page.click("#load")
            page.wait_for_function("$('tAir').className==='ok'&&$('cal').className==='need'")
            self.assertTrue(page.is_disabled("#load"))
            small = page.evaluate("[...document.querySelectorAll('#jog button,#play button')].map(b=>b.getBoundingClientRect()).filter(r=>r.width<72||r.height<56||r.right>innerWidth||r.bottom>innerHeight).length")
            self.assertEqual(small, 0)                  # big buttons, all on the one screen
            self.assertGreater(page.evaluate("$('map').getBoundingClientRect().height"), 200)
            shot("idle")
            touch = page.context.new_cdp_session(page)
            box = page.locator("#map").bounding_box()

            def hold(x, y):
                scale = min(box["width"], box["height"]) / 610
                at = [dict(x=box["x"] + box["width"] / 2 + (x - 305) * scale, y=box["y"] + box["height"] / 2 + (y - 305) * scale + 45)]
                touch.send("Input.dispatchTouchEvent", dict(type="touchStart", touchPoints=at))
                time.sleep(0.8)
                touch.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
                page.wait_for_selector("#sheet", state="visible")
                time.sleep(0.4)                 # a tap right away is taken for the finger lifting
            hold(300, 250)
            shot("hold")
            page.click("text=Calibrate here")
            page.wait_for_function("$('cal').className==='ok'&&!$('load').disabled", timeout=30000)
            hold(200, 300)
            page.click("text=Move to here")
            page.wait_for_function("!doing&&Math.abs(+$('hx').textContent-200)<4&&Math.abs(+$('hy').textContent-300)<4", timeout=30000)
            page.click("#step")
            page.click("[aria-label=Right]")
            page.wait_for_function("!doing&&Math.abs(+$('hx').textContent-210)<4", timeout=30000)
            page.click("#snap")
            page.wait_for_function("!doing&&note==='New photo of the bed'", timeout=60000)
            shot("photo")
            self.emu.set(psi=80)
            page.wait_for_function("$('tAir').className==='bad'&&$('load').disabled")
            self.emu.set(psi=100, rate=1)
            page.wait_for_function("!$('load').disabled")
            page.click("#load")
            time.sleep(0.4)
            shot("load")
            page.click("text=These are set. Load")
            page.wait_for_function("N.state==='ready'", timeout=30000)
            shot("ready")
            self.emu.press()
            page.wait_for_function("N.state==='cutting'&&!$('pause').disabled")
            page.click("#pause")
            page.wait_for_function("N.paused==='yes'")
            shot("paused")
            self.emu.press()
            page.wait_for_function("N.state==='cutting'&&!N.paused")
            page.click("#stop")
            page.wait_for_function("N.state==='cancelled'")
            page.set_viewport_size({"width": 660, "height": 360})
            self.assertTrue(page.is_visible("#turn") and page.is_visible("#stop2"))
            b.close()
        self.assertEqual(wrong, [])

    def test_sending_from_the_pc(self):
        wrong = []
        with sync_playwright() as p:
            b = p.chromium.launch(channel=os.environ.get("BROWSER"))
            page = b.new_page(bypass_csp=True, viewport={"width": 1500, "height": 950})
            page.on("pageerror", lambda e: wrong.append(str(e)))
            page.goto(f"http://127.0.0.1:{s.Handler.port}/")
            page.wait_for_function("typeof S!=='undefined'&&S&&M", timeout=60000)
            page.evaluate("(async()=>{sawMachine(await drive('connect',{ip:'127.0.0.1'}))})()")
            page.click("#mPhone")
            page.wait_for_selector("#pairing .code")
            if os.environ.get("SHOTS"):
                page.screenshot(path=os.environ["SHOTS"] + "/pc.png")
            self.key = self.ask("POST", "/pair", dict(code=page.inner_text("#pairing .code")))[1]["key"]
            page.click("#db button")
            page.evaluate("add([pathShape([G.line([[300,60],[340,60],[340,100],[300,100]],true)],{layer:'L1'})])")
            page.wait_for_function("made")
            page.wait_for_function("$('mPhone').textContent==='Phone paired, live'")
            now = lambda: self.ask("GET", "/now")[1]["job_sent"]

            def until(f):
                end = time.time() + 20
                while not f():
                    self.assertLess(time.time(), end, now())
                    page.wait_for_timeout(50)
            until(lambda: now() and not now()["stale"])             # nobody sent it
            if os.environ.get("SHOTS"):
                page.screenshot(path=os.environ["SHOTS"] + "/pc2.png")
            self.assertEqual(set(now()["set"]), {"focus", "psi", "nozzle"})
            page.evaluate("calAgain(true)")
            until(lambda: now()["again"])
            self.do("calibrate", at=[400, 400])
            page.wait_for_function("!calOld()")                     # the PC knows it was done
            until(lambda: not now()["again"])
            no = now()["no"]
            page.evaluate("nudge(30,0)")
            until(lambda: now()["stale"])                           # can't be loaded while it's changing
            self.assertRegex(self.do("load", 400, no=no), "chang")
            until(lambda: now()["no"] > no and not now()["stale"])
            self.assertAlmostEqual(phone.box(self.ask("GET", "/map")[1]["moves"])[0], 330, delta=3)       # its lead-in sticks out a little
            self.do("jog", axis="x", mm=-50)                        # and what the phone does shows on the PC
            page.wait_for_function(f"M.now.head.x==={self.m.info()['now']['head']['x']}")
            self.do("snapshot")
            until(lambda: s.Handler.bed.image())
            page.wait_for_function("S.photo&&!taking")
            until(lambda: not now()["stale"])
            page.evaluate("nudge(-210,60)")                         # onto metal that's gone
            until(lambda: "already cut" in now()["stale"] or "cut" in now()["stale"])
            page.evaluate("nudge(210,-60)")
            until(lambda: not now()["stale"])
            self.do("load", no=now()["no"])
            page.wait_for_function("M.state==='ready'")
            page.click("#mCancel")                                  # either one can stop it
            self.wait("cancelled")
            b.close()
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
