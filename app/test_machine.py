"""The real-cutter side of the app, tried on the pretend cutter. Nothing here can reach the real one."""
import http.client
import json
import math
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "tools")]
import machine
import planner
import server as s
import sheets
from emulator import Emulator
from test_planner import LAYER, disc, square

import metalfab_head as H
import metalfab_stream

g = s.g
DATA = planner.make([square(300, 300, 60), disc(330, 330, 10)], {1: LAYER})[0]
ALL_MOVES = ("PUT", H.PARAM, {"type": "laser_head"})


class Rig(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.emu, self.written = Emulator(), []
        self.m = machine.Machine(Path(self.t.name) / "jobs/machine.json", self.emu.port, lambda *a: self.written.append(a))

    def tearDown(self):
        self.m.wanted = False
        self.m.cancel()
        self.wait("idle", "finished", "stopped", "cancelled", "failed")
        self.m.disconnect()
        self.t.cleanup()

    def wait(self, *states, t=25):
        end = time.time() + t
        while time.time() < end:
            if self.m.state in states:
                return
            time.sleep(0.02)
        self.fail(f"still {self.m.state}: {self.m.log}")

    def moves(self):
        return [d for m, u, p, d in self.emu.asked if (m, u, p) == ALL_MOVES]


class Requests(unittest.TestCase):
    def test_only_harmless_ones(self):
        go = lambda **k: H.fine(*ALL_MOVES, {"action": "go_to", "f": 1500, "waitTime": 30000, **k})
        self.assertTrue(go(z=0) and go(x=5) and go(y=0) and go(x=0, y=610))
        for bad in (dict(z=5), dict(z=0, x=5), dict(x=-1), dict(y=611), dict(x="5"), dict(x=True), {}, dict(x=5, f=9600), dict(x=5, action="go_home"), dict(x=5, power=1), dict(x=float("nan"))):
            self.assertFalse(go(**bad), bad)
        light = lambda **k: H.fine("PUT", H.PARAM, {"type": "fill_light"}, {"action": "set_bri", "idx": 2, "value": 0, **k})
        self.assertTrue(light())
        self.assertFalse(light(idx=9) or light(value=300) or light(action="start"))
        self.assertTrue(H.fine("PUT", H.PARAM, {"type": "calibration"}, {"action": "start"}))          # the height sensor, and only exactly that
        for bad in (("PUT", H.PARAM, {"type": "calibration"}, {"action": "start", "power": 1}), ("PUT", H.PARAM, {}, {"action": "start"}), ("PUT", H.PARAM, {"type": "laser_head"}, {"action": "start"}),
                    ("PUT", "/v1/processing/state", {"action": "start"}, {}), ("PUT", "/v1/device/configs", {}, {}), ("POST", "/v1/platform/camera/live", {}, {}),
                    ("PUT", "/v1/filetransfer/download", {}, {"filetype": 5, "filename": "/etc/passwd"}), ("PUT", "/v1/filetransfer/download", {}, {"filetype": 5, "filename": "/tmp/../etc/x"})):
            self.assertFalse(H.fine(*bad), bad)

    def test_the_loader_still_refuses_them(self):
        e = Emulator()
        h = H.Head("127.0.0.1", e.port)
        for bad in (("PUT", H.PARAM, {"type": "laser_head"}, {"action": "go_to", "f": 1500, "waitTime": 30000, "z": 40}), ("PUT", "/v1/processing/state", {"action": "start"}, {}),
                    ("PUT", "/v1/processing/upload/config", {}, {"autoStart": True})):
            n = len(e.asked)
            with self.assertRaisesRegex(g.JobError, "blocked"):
                h.ask(*bad)
            self.assertEqual(len(e.asked), n)
        h.close()

    def test_address(self):
        self.assertEqual(machine.address(" 192.168.1.20 "), "192.168.1.20")
        for bad in ("8.8.8.8", "cutter.local", "0.0.0.0", "", "192.168.1", "169.254.1.1", "::1"):
            with self.assertRaises(g.JobError):
                machine.address(bad)

    def test_media_channel_is_only_listened_to(self):
        e = Emulator()
        got, raw = metalfab_stream.listen("127.0.0.1", 0.5, e.port)
        self.assertEqual((got, raw), ({}, b""))
        self.assertEqual([a[1] for a in e.asked], ["/v1/user/parity"])


class Head(Rig):
    def test_steps(self):
        self.m.connect("127.0.0.1")
        self.assertEqual(self.m.move(dict(axis="y", mm=20))["head"], dict(x=610, y=20, z=0))
        self.assertEqual(self.m.move(dict(axis="x", mm=-50))["head"]["x"], 560)
        self.assertEqual([set(d) & set("xyz") for d in self.moves()], [{"z"}, {"y"}, {"z"}, {"x"}])         # always up first
        for bad in (dict(axis="x", mm=60), dict(axis="z", mm=5), dict(axis="y", mm=-40), dict(axis="x", mm=0)):
            with self.assertRaises(g.JobError):
                self.m.move(bad)
        self.assertEqual(len(self.moves()), 4)
        self.assertEqual(self.m.move(dict(park=True))["head"]["y"], 0)
        self.assertEqual(self.m.move(dict(to=[336.4, 384.6]))["head"], dict(x=336.4, y=384.6, z=0))        # aiming the close-up
        self.assertEqual([set(d) & set("xyz") for d in self.moves()[-2:]], [{"z"}, {"x", "y"}])
        n = len(self.moves())
        for bad in ([-5, 10], [10, 611], [float("nan"), 5], ["1", 2], [True, 2]):
            with self.assertRaises(g.JobError):
                self.m.move(dict(to=bad))
        self.assertEqual(len(self.moves()), n)

    def test_wont_move(self):
        self.m.connect("127.0.0.1")
        for k, why in ((dict(lid="open"), "lid"), (dict(lid="closed", alarm="FLAME"), "alarm")):
            self.emu.set(**k)
            with self.assertRaisesRegex(g.JobError, why):
                self.m.move(dict(axis="y", mm=10))
        self.emu.set(alarm="")
        self.emu.mode = "Work"
        with self.assertRaisesRegex(g.JobError, "busy"):
            self.m.move(dict(axis="y", mm=10))
        self.emu.mode = "P_IDLE"
        self.assertEqual(self.moves(), [])
        self.emu.stuck = True
        with self.assertRaisesRegex(g.JobError, "somewhere else"):
            self.m.move(dict(axis="y", mm=10))

    def test_drawer(self):
        self.m.connect("127.0.0.1")
        self.emu.calibrated = True
        self.emu.set(drawer="open")
        self.m._read()
        self.assertEqual(self.m.now["drawer"], "open")
        with self.assertRaisesRegex(g.JobError, "drawer"):
            self.m.load_job(b"", 100, {})
        self.emu.set(drawer="closed")
        self.m._read()
        self.assertEqual(self.m.now["drawer"], "closed")

    def test_snapshot(self):
        self.m.connect("127.0.0.1")
        self.emu.head[1] = 300.0
        r = self.m.snapshot(True)
        self.assertEqual((r["count"], self.emu.head[1], r["calib"]["work_w"]), (2, 0, 1525))
        self.assertEqual(self.m.photo(r["key"], 1), (s.ROOT / "captures/2026-12-27-camera/main-20261227-153037.jpg").read_bytes())
        self.assertEqual(self.emu.lights, {2: 255, 3: 255})
        n = len(self.moves())
        self.m.snapshot(False)               # the arm is already out of the way
        r = self.m.look("deep")
        self.assertEqual((len(self.moves()), r["head"]["y"], r["calib"]["work_w"]), (n, 0, 1600))

    def test_photo_correction(self):
        from machine import corrected
        c = json.loads((s.ROOT / "captures/calibration-backup-2026-12-27/global_calib.json").read_text())
        n = corrected(c, dict(scale=-0.01, x=-0.5, y=0.25))
        at = lambda k, u, v: [(k[f"h{r}1"] * u + k[f"h{r}2"] * v + k[f"h{r}3"]) / (k["h31"] * u + k["h32"] * v + k["h33"]) for r in "12"]
        for x, y in ((305, 305), (600, 20), (10, 590)):         # the photo has the spot at p + (x, y) + scale * (p - 305)
            u, v = (2.5 * (p + d - 0.01 * (p - 305)) for p, d in ((x, -0.5), (y, 0.25)))
            for got, want in zip(at(n, 2.5 * x, 2.5 * y), at(c, u, v)):
                self.assertAlmostEqual(got, want, 6)
        with self.assertRaises(ValueError):
            corrected(c, dict(scale=0.2, x=0, y=0))
        self.m.connect("127.0.0.1")
        self.m.conf.with_name("camera.json").write_text('{"scale": -0.01, "x": 0, "y": 0}')
        self.assertEqual(self.m.look("main")["calib"], c)       # the practice cutter's photos are left alone


class Jobs(Rig):
    def load(self, other_firmware=False, **about):
        self.m.load_job(DATA, 100, dict(name="plate", data=DATA, seconds=9, **about), other_firmware)

    def test_wont_load(self):
        self.m.connect("127.0.0.1")
        self.emu.set(lid="open")
        with self.assertRaisesRegex(g.JobError, "lid"):
            self.load()
        self.emu.set(lid="closed")
        was = machine.studio_open, type(self.m).pretend
        try:                                            # Studio only matters for the real cutter
            machine.studio_open, type(self.m).pretend = (lambda: True), False
            with self.assertRaisesRegex(g.JobError, "Studio is open"):
                self.load()
        finally:
            machine.studio_open, type(self.m).pretend = was
        self.assertIn(machine.studio_open(), (True, False))
        self.assertFalse(any("upload" in a[1] for a in self.emu.asked))

    def test_other_firmware_needs_a_yes(self):
        self.emu.firmware = "41.0"
        self.m.connect("127.0.0.1")
        self.assertFalse(self.m.info()["firmware_ok"])
        with self.assertRaisesRegex(g.JobError, "software"):
            self.load()
        self.load(other_firmware=True)
        self.wait("ready")

    def test_a_cut_is_written_down(self):
        self.emu.set(rate=30)
        self.m.connect("127.0.0.1")
        self.load(set={"focus": -3})
        self.wait("ready")
        with self.assertRaisesRegex(g.JobError, "on the cutter"):
            self.m.move(dict(axis="y", mm=10))
        time.sleep(0.5)
        self.assertEqual((self.m.state, self.written), ("ready", []))       # nothing happens until the button is pressed
        self.emu.press()
        self.wait("finished")
        job, result, pretend = self.written[0]
        self.assertEqual((job["name"], result, pretend, len(self.written)), ("plate", "finished", True, 1))
        self.assertTrue(all(abs(p - 100) < 0.1 for p in job["psi"]))
        end = time.time() + 5
        while self.m.c is None and time.time() < end:
            time.sleep(0.05)
        self.assertEqual(self.m.move(dict(axis="y", mm=5))["head"]["y"], 5)       # still connected afterwards

    def test_cancelled_before_the_button(self):
        self.m.connect("127.0.0.1")
        self.load()
        self.wait("ready")
        self.m.cancel()
        self.wait("cancelled")
        self.assertEqual(self.written, [])

    def test_new_takes_a_waiting_job_off(self):
        self.m.connect("127.0.0.1")
        self.m.clear()                          # nothing there: nothing happens
        self.load()
        self.wait("ready")
        self.m.clear()
        self.assertEqual((self.m.state, self.emu.mode), ("cancelled", "P_IDLE"))
        self.emu.mode, self.emu.sub = "Work", "workReady"           # left there by a SheetCut that was ended
        self.m.clear()
        self.assertEqual(self.emu.mode, "P_IDLE")
        self.assertEqual(self.written, [])

    def test_gas_valve(self):
        sent = []
        self.m.connect("127.0.0.1")
        real = self.m.c.gas
        self.m.c.gas = lambda on: (sent.append(on), real(on))
        self.m.valve(True)
        self.assertTrue(50 < self.m.info()["gas"] <= 60)
        self.m.valve(False)
        self.assertIsNone(self.m.info()["gas"])
        self.m.valve(True)
        self.m.gas = time.time() - 1            # its minute is up
        end = time.time() + 8
        while self.m.gas and time.time() < end:
            time.sleep(0.1)
        self.assertEqual(sent, [True, False, True, False])
        self.m.valve(True)
        self.load()                             # a job shuts it first
        self.assertEqual((sent[-1], self.m.info()["gas"]), (False, None))
        self.wait("ready")
        self.assertRaises(g.JobError, self.m.valve, True)

    def test_new_leaves_a_cut_alone(self):
        self.emu.set(rate=1)
        self.m.connect("127.0.0.1")
        self.load()
        self.wait("ready")
        self.emu.press()
        self.wait("cutting")
        self.assertRaises(g.JobError, self.m.clear)
        self.assertEqual(self.m.state, "cutting")

    def test_button_pressed_just_before_cancel(self):
        self.emu.set(rate=1)
        self.m.connect("127.0.0.1")
        self.load()
        self.wait("ready")
        self.m.cancel()
        self.emu.press()
        self.wait("cancelled")
        self.assertEqual([w[1] for w in self.written], ["cancelled"])      # some metal may be cut, so it goes on the map

    def test_stopped_partway(self):
        self.emu.set(rate=1)
        self.m.connect("127.0.0.1")
        self.load()
        self.wait("ready")
        self.emu.press()
        self.wait("cutting")
        self.emu.stop()
        self.wait("stopped")
        self.assertEqual(self.written[0][1], "stopped")

    def test_closing_the_app_takes_a_waiting_job_off(self):
        self.m.connect("127.0.0.1")
        self.load()
        self.wait("ready")
        self.m.leave()
        self.assertEqual((self.m.state, self.emu.mode), ("cancelled", "P_IDLE"))

    def test_closing_the_app_during_a_cut_puts_it_on_the_map(self):
        self.emu.set(rate=1)
        self.m.connect("127.0.0.1")
        self.load()
        self.wait("ready")
        self.emu.press()
        self.wait("cutting")
        self.m.leave()
        self.assertEqual([w[1] for w in self.written], ["unknown"])
        self.assertEqual(self.emu.mode, "Work")                 # and the cut itself carries on
        self.emu.stop()
        self.wait("stopped")
        self.assertEqual(len(self.written), 1)

    def test_height_sensor(self):
        """It's calibrated from the app, a job is refused without it, and one that stops because of it isn't written down as cut."""
        self.m.connect("127.0.0.1")
        self.emu.calibrated = False
        with self.assertRaisesRegex(g.JobError, "height sensor"):
            self.load()
        self.m.move(dict(calibrate=[300, 200]))
        self.assertTrue(self.emu.calibrated and self.m.now["calibrated"])
        self.assertEqual(self.emu.head[:2], [300, 200])
        self.emu.bad_sensor = True
        with self.assertRaises(g.JobError):
            self.m.move(dict(calibrate=[300, 200]))
        self.emu.bad_sensor, self.emu.calibrated = False, True
        self.load()
        self.wait("ready")
        self.emu.calibrated = False
        self.emu.press()
        self.wait("failed")
        self.assertIn("Nothing was cut", self.m.log[-1]["text"])
        self.assertEqual(self.written, [])

    def test_browser_closed(self):
        """A job that's waiting comes off, unless a page asks again, as after a refresh. A cut that's running carries on."""
        self.m.connect("127.0.0.1")
        self.load()
        self.wait("ready")
        self.m.left(0.6)
        time.sleep(0.4)
        self.m.asked = time.time()                      # a refresh
        time.sleep(0.6)
        self.assertEqual(self.m.state, "ready")
        self.m.left(0.4)
        self.wait("cancelled")
        self.assertEqual(self.written, [])
        while self.m.c is None:
            time.sleep(0.05)
        self.emu.set(rate=1)
        self.load()
        self.wait("ready")
        self.emu.press()
        self.wait("cutting")
        self.m.left(0.2)
        time.sleep(0.8)
        self.assertEqual(self.m.state, "cutting")

    def test_photo_after_a_pause(self):
        """The cutter hangs up on an idle file connection, so the next photo gets a new one."""
        self.m.connect("127.0.0.1")
        self.m.look("main")
        self.m.c.files.s.close()
        self.assertEqual(self.m.look("main")["count"], 1)

    @unittest.skipIf(sys.platform == "win32", "Windows ends it at once, with no goodbye")
    def test_told_to_end(self):
        """Ended the way a service or a closed terminal ends it, the program still goes through its goodbyes."""
        p = subprocess.Popen([sys.executable, "-B", "app/server.py", "--no-browser", "--port", "0"], cwd=s.ROOT, stdout=subprocess.PIPE, text=True)
        self.assertIn("running", p.stdout.readline())
        p.stdout.readline()
        time.sleep(0.5)
        p.terminate()
        self.assertEqual(p.wait(20), 0)
        p.stdout.close()

    def test_lost_connection(self):
        self.m.connect("127.0.0.1")
        self.emu.set(offline=True)
        end = time.time() + 10
        while self.m.c and time.time() < end:
            time.sleep(0.05)
        self.assertFalse(self.m.info()["connected"])
        with self.assertRaisesRegex(g.JobError, "nothing answered"):
            self.m.connect("127.0.0.1")
        self.emu.set(offline=False)
        self.m.connect("127.0.0.1")
        self.assertEqual(json.loads(self.m.conf.read_text()), {"ip": "127.0.0.1"})


class Web(unittest.TestCase):
    def test_from_the_network(self):
        with tempfile.TemporaryDirectory() as t:
            old, s.JOBS = s.JOBS, Path(t)
            srv = s.start(0, host="0.0.0.0")
            s.Handler.bed = sheets.Bed(s.ROOT, s.JOBS, s.ROOT / "app/test_data/bed.json")        # a used sheet
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                def ask(method, path, body=None, host=None):
                    c = http.client.HTTPConnection("127.0.0.1", s.Handler.port, timeout=30)
                    c.request(method, path, body and json.dumps(body), {"X-Token": s.TOKEN, "Host": f"{host or '127.0.0.1'}:{s.Handler.port}"})
                    r = c.getresponse()
                    out = r.status, json.loads(r.read())
                    c.close()
                    return out
                self.assertTrue(ask("GET", "/state")[1]["local"])
                self.assertFalse(ask("GET", "/state", host="192.168.1.5")[1]["local"])       # its drawing isn't the one the phone shows
                for host in (None, "192.168.1.5"):                                           # any PC on the network may use the cutter, but not another website
                    self.assertEqual(ask("GET", "/machine", host=host)[0], 200)
                self.assertEqual(ask("GET", "/machine", host="evil.example")[0], 403)
                self.assertEqual(ask("POST", "/machine", dict(do="cancel"), host="evil.example")[0], 403)
                self.assertEqual(ask("POST", "/machine", dict(do="connect", ip="127.0.0.1"))[0], 200)
                q = dict(geos={"0": square(460, 220, 20)["paths"]}, shapes=[dict(geo=0, m=[1, 0, 0, 1, 0, 0], layer="1")], layers={"1": LAYER}, do="load", psi=100)
                code, r = ask("POST", "/machine", q)
                self.assertEqual(code, 400)
                self.assertIn("already cut out", r["error"])        # it's over the first square
                self.assertEqual(ask("POST", "/machine", dict(do="press"))[0], 400)
                s.Handler.cutter.disconnect()
            finally:
                srv.shutdown()
                srv.server_close()
                s.JOBS = old


class Sheets(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name)
        for d in ("examples", "app/data", "captures/2026-12-27-square"):
            (self.root / d).mkdir(parents=True)
            for f in (s.ROOT / d).glob("*.txt"):
                (self.root / d / f.name).write_bytes(f.read_bytes())
        self.b = self.bed()

    def tearDown(self):
        self.t.cleanup()

    def bed(self):
        return sheets.Bed(self.root, self.root / "jobs", s.ROOT / "app/test_data/bed.json")        # a used sheet

    def test_first_sheet_is_never_written_to(self):
        was = self.b.first.read_bytes()
        self.b.do(dict(do="outline", stock=[[0, 0], [100, 0], [100, 100], [0, 100]]))
        self.assertEqual(self.b.first.read_bytes(), was)
        self.assertEqual(self.bed().conf["stock"][1], [100, 0])
        self.assertEqual(len(self.bed().real), len(json.loads(was)["cuts"]))

    def test_a_new_copy_starts_blank(self):
        b = sheets.Bed(self.root, self.root / "jobs")
        self.assertEqual((b.real, b.info()["photo"], b.info()["trouble"], b.conf["name"]), ([], False, "", "New sheet"))

    def test_new_switch_and_back(self):
        old = len(self.b.real)
        r = self.b.do(dict(do="new", name="16 ga / half ../sheet", stock=[[0, 0], [600, 0], [600, 300], [0, 300]]))
        self.assertEqual((r["cuts"], r["photo"]), ([], False))
        self.assertEqual({f.parent for f in self.root.joinpath("jobs").rglob("*.*")}, {self.b.dir})
        self.assertEqual(self.bed().conf["name"], "16 ga / half ../sheet")
        self.assertEqual(len(self.b.do(dict(do="switch", id="first"))["cuts"]), old)
        self.assertEqual([x["now"] for x in self.b.list()], [False, True])
        for bad in ("../bed", "nope", "", None):
            with self.assertRaises((g.JobError, OSError)):
                self.b.do(dict(do="switch", id=bad))
        self.b.dir.joinpath("first.json").write_text("{broken")
        again = self.bed()
        again.do(dict(do="outline", stock=[[0, 0], [100, 0], [100, 100]]))
        self.assertEqual((again.conf["id"], self.b.dir.joinpath("first.json").read_text()), ("first-again", "{broken"))

    def test_damaged_sheet_says_so(self):
        self.b.do(dict(do="new", name="x", stock=[[0, 0], [600, 0], [600, 300]]))
        self.b.file(self.b.conf["id"]).write_text("{broken")
        b = self.bed()
        self.assertIn("couldn't be opened", b.info()["trouble"])
        self.assertEqual(b.conf["id"], "first")

    def test_line_up(self):
        t = math.radians(30)
        put = lambda x, y: (round(math.cos(t) * x - math.sin(t) * y + 200, 3), round(math.sin(t) * x + math.cos(t) * y - 90, 3))
        solid, used = self.b.real[3]["solid"][0], self.b.used().sum()
        r = self.b.do(dict(do="align", pairs=[[300, 300, *put(300, 300)], [560, 340, *put(560, 340)]]))
        self.assertAlmostEqual(r["turn"], 30, places=2)
        self.assertLess(r["off"], 0.01)
        new = self.b.real[3]["solid"][0]
        for i in range(0, len(solid), 2):
            self.assertLess(math.dist(put(*solid[i:i + 2]), new[i:i + 2]), 0.01)
        self.b.do(dict(do="align", pairs=[[*put(300, 300), 300, 300], [*put(560, 340), 560, 340]]))        # and back again
        self.assertLess(max(abs(a - b) for a, b in zip(self.b.real[3]["solid"][0], solid)), 0.01)
        self.assertLess(abs(int(self.b.used().sum()) - int(used)), used * 0.01)
        for bad, why in (([[0, 0, 0, 0], [100, 0, 120, 0]], "same spot"), ([[0, 0, 0, 0], [5, 0, 5, 0]], "close together"), ([[0, 0, 0, 0]], "two points")):
            with self.assertRaisesRegex(g.JobError, why):
                self.b.do(dict(do="align", pairs=bad))
        self.b.do(dict(do="align", pairs=[[300, 300, 20, 20], [560, 340, 280, 60]]))      # partly off the bed is fine
        self.b.used()

    def test_record_and_notes(self):
        job = dict(name="a/b: plate", data=DATA, began=time.time() - 5, psi=[98.2, 101.0], set={"focus": -3}, layers=[{"speed": 120}])
        n = len(self.b.real)
        self.b.record(job, "finished", True)
        self.assertEqual(len(self.b.real), n)               # the practice cutter's cuts aren't kept
        before = self.b.used().sum()
        self.b.record(job, "stopped", False)
        self.assertGreater(self.b.used().sum(), before)
        h = self.b.info()["history"][-1]
        self.assertEqual((h["result"], h["psi"], h["set"]), ("stopped", [98.2, 101.0], {"focus": -3}))
        self.assertTrue(5 <= h["seconds"] <= 10, h["seconds"])          # a slow PC adds a second or so
        self.assertEqual((self.root / h["file"]).read_bytes(), DATA)
        self.b.do(dict(do="cut", id=h["id"], note="ridge on the left", verdict="ridge", off=True))
        self.assertEqual(self.b.used().sum(), before)
        b = self.bed()
        self.assertEqual((b.info()["history"][-1]["note"], b.used().sum()), ("ridge on the left", before))

    def test_found_holes_and_photo(self):
        n = len(self.b.conf["cuts"])
        hole = [[250, 480], [270, 480], [270, 500], [250, 500]]
        self.b.do(dict(do="found", holes=[hole, hole]))
        self.b.do(dict(do="found", holes=[hole], stock=[[230, 190], [610, 190], [610, 540], [230, 540]]))
        self.assertEqual((len(self.b.conf["cuts"]), self.b.conf["stock"][0]), (n + 1, [230, 190]))       # the last look replaces the one before
        self.assertTrue(self.b.used()[980, 520])
        import base64
        self.b.do(dict(do="photo", jpeg=base64.b64encode(b"\xff\xd8\xff rest").decode()))
        self.assertEqual(self.b.image(), b"\xff\xd8\xff rest")
        with self.assertRaises(g.JobError):
            self.b.do(dict(do="photo", jpeg=base64.b64encode(b"<svg>").decode()))


if __name__ == "__main__":
    unittest.main()
