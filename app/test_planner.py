"""Tests for the job planner, the stock and automatic placement."""
import math
import random
import re
import sys
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip
import drawio as d
import fonts
import planner
import stock
from test_files import ROOT, SKULL, far, needs_skull

g = d.g
LAYER = dict(name="Cut", speed=120, power=100, height=0.3, kerf=0.084, lead=1, tabs=0, tab_size=0.5, overcut=0, start="corner", side="auto")
square = lambda x, y, w, h=None, **k: dict(paths=[d.polyline([(x, y), (x + w, y), (x + w, y + (h or w)), (x, y + (h or w))], True)], layer=1, **k)
disc = lambda x, y, r, **k: dict(paths=[d.joined(d.arc(x, y, r, 0, 2 * math.pi), True)], layer=1, **k)


def make(*shapes, **kw):
    return planner.make(list(shapes), {1: {**LAYER, **kw}})


def at(shapes, x, y, scale=1.0):
    ss = [{"paths": [d.moved(p, lambda a, b: (a * scale, b * scale)) for p in s]} for s in shapes]
    x0, y0, _, _ = d.extent(ss)
    return [dict(paths=[d.moved(p, lambda a, b: (a - x0 + x, b - y0 + y)) for p in s["paths"]], layer=1) for s in ss]


def cut_paths(data):
    out = []
    for m in planner.lines(g.check(data)[0]):
        if m[0] == "cut":
            out.append(list(zip(m[2::2], m[3::2])))
    return out


def size(data):
    P = np.array([q for p in cut_paths(data) for q in p[1:]])
    return P.min(0), P.max(0)


class SameAsToday(unittest.TestCase):
    """The new planner must cut the same lines as the files that were really cut on 2026-12-27."""

    def same(self, data, file, starts=True):
        a, b = cut_paths(data), cut_paths((ROOT / file).read_bytes())
        self.assertEqual(len(a), len(b))
        loops = lambda ps: [p[1:-1] if math.dist(p[1], p[-1]) < 0.002 else p[:-1] for p in ps]
        self.assertLess(max(far(loops(a), loops(b)), far(loops(b), loops(a))), 0.012)
        return a, b

    def test_coupon(self):
        s, _ = d.read("c.dxf", (ROOT / "examples/22ga-coupon.dxf").read_text())
        a, b = self.same(make(*at(s, 287.5, 365))[0], "examples/22ga-coupon-new-preset.gcode.txt")
        corners = [(287.458 + i * 76.284, 364.958 + j * 25.484) for i in (0, 1) for j in (0, 1)]
        for p in (a[-1], b[-1]):                                    # both start at one of the four corners
            self.assertLess(min(math.dist(p[1], c) for c in corners), 0.003)

    def test_corner_start_rectangle(self):
        lo, hi = size((ROOT / "examples/22ga-corner-start.gcode.txt").read_bytes())
        w, h = hi - lo - 0.084
        a, b = size(make(square(*(lo + 0.042), w, h))[0])
        self.assertTrue(np.allclose([a, b], [lo, hi], atol=2e-3))

    @needs_skull
    def test_skull(self):
        s, _ = d.read(SKULL.name, SKULL.read_text(encoding="utf8"))
        x0, _, x1, _ = d.extent([{"paths": p} for p in s])
        self.same(make(*at(s, 276, 410, 100 / (x1 - x0)), kerf=0)[0], "parts/skull-roses-100mm.gcode.txt")

    @needs_skull
    def test_skull_now_works_with_the_kerf(self):
        s, _ = d.read(SKULL.name, SKULL.read_text(encoding="utf8"))
        x0, _, x1, _ = d.extent([{"paths": p} for p in s])
        parts = at(s, 276, 410, 100 / (x1 - x0))
        data, info = make(*parts)
        lo, hi = size(data)
        self.assertAlmostEqual(hi[0] - lo[0], 100.084, delta=0.02)
        drawn = [d.flatten(p) for s in parts for p in s["paths"]]
        cut = [p[1:-1] for p in cut_paths(data)]
        self.assertLess(far(cut, drawn), 0.12)
        print("\nskull with kerf:", info["cuts"], "cuts;", info["notes"])


class Rules(unittest.TestCase):
    def test_inside_and_outside(self):
        data, info = make(square(100, 100, 40), disc(120, 120, 10))
        a, b = cut_paths(data)
        self.assertAlmostEqual(np.ptp([p[0] for p in a[1:]]), 20 - 0.084, delta=0.012)      # hole first, cut smaller
        self.assertAlmostEqual(np.ptp([p[0] for p in b[1:]]), 40 + 0.084, delta=0.002)
        self.assertLess(math.dist(a[0], (120, 120)), 10)                                    # each lead-in is in the scrap
        self.assertFalse(100 < b[0][0] < 140 and 100 < b[0][1] < 140)
        self.assertEqual((info["parts"], info["holes"]), (1, 1))
        self.assertEqual(len(info["leads"]), 2)

    def test_an_island_in_a_hole_is_a_part_again(self):
        _, info = make(square(100, 100, 60), square(110, 110, 40), square(120, 120, 20))
        self.assertEqual((info["parts"], info["holes"]), (2, 1))

    def test_side_can_be_forced(self):
        w = lambda **k: np.ptp([p[0] for p in cut_paths(make(square(100, 100, 40, **k))[0])[0][1:]])
        self.assertAlmostEqual(w(side="inside"), 39.916, delta=1e-3)
        self.assertAlmostEqual(w(side="line"), 40, delta=1e-3)
        self.assertAlmostEqual(w(), 40.084, delta=1e-3)

    def test_chosen_start(self):
        for c in ((100, 100), (140, 100), (140, 140), (100, 140)):
            p = cut_paths(make(square(100, 100, 40, start=list(c)))[0])[0]
            self.assertLess(math.dist(p[1], c), 0.1)

    def test_curved_lead_in(self):
        for shapes, k in (([square(100, 100, 80), disc(140, 140, 20)], 0), ([disc(140, 140, 20)], 0)):      # a hole; a round part
            for lead in (1, 3):
                old, new = (make(*shapes, lead=lead, lead_shape=x) for x in ("straight", "curved"))
                a, b = cut_paths(old[0])[k], cut_paths(new[0])[k]
                self.assertLess(far([a[1:]], [b[8:]]), 0.01)                                                # the same outline
                self.assertLess(far([b[8:]], [a[1:]]), 0.01)
                way = [math.atan2(q[1] - p[1], q[0] - p[0]) for p, q in zip(b[:10], b[1:10])]
                turn = [abs((v - u + math.pi) % (2 * math.pi) - math.pi) for u, v in zip(way, way[1:])]
                self.assertLess(max(turn), math.radians(8))                                                 # no corner where it joins
                self.assertAlmostEqual(sum(math.dist(p, q) for p, q in zip(b[:8], b[1:9])), lead, delta=0.01)
                r = [math.dist(p, (140, 140)) for p in b[:8]]
                self.assertTrue(all(v < 19.96 for v in r) if len(shapes) == 2 else all(v > 20.04 for v in r))   # all in the scrap
        for r, lead, why in ((8, 3, []), (3.175, 1, []), (3.175, 3, ["shortened"]), (0.8, 1, ["straight"])):     # how it gives way as holes get smaller
            notes = make(disc(140, 140, r, side="inside"), lead=lead, lead_shape="curved")[1]["notes"]
            self.assertEqual([w for w in ("shortened", "straight") if any(w in n for n in notes)], why, (r, lead, notes))
        same = [cut_paths(make(square(100, 100, 80), lead_shape=x)[0]) for x in ("straight", "curved")]
        self.assertEqual(*same)                                                                             # a corner start is left alone
        data, info = make(square(100, 100, 40), disc(120, 120, 0.8), lead_shape="curved", tabs=2, overcut=0.5)
        self.assertEqual(data.count(b"breakPointStart"), 2)
        with self.assertRaisesRegex(g.JobError, "lead-in shape"):
            make(square(10, 10, 20), lead_shape="wavy")

    def test_refusals_say_where(self):
        for shapes, why in (((square(10, 10, 20), square(20, 20, 20)), "touch or cross"), ((square(600, 10, 20),), "off the bed"),
                            ((square(10, 10, 20), square(30.05, 10, 20)), "thinner than the kerf"), ((), "nothing to cut"),
                            ((dict(paths=[d.polyline([(10, 10), (30, 30), (30, 10), (10, 30)], True)], layer=1),), "crosses itself")):
            with self.assertRaisesRegex(g.JobError, why) as e:
                make(*shapes)
            if shapes:
                self.assertTrue(e.exception.shapes)
        with self.assertRaisesRegex(g.JobError, "speed"):
            make(square(10, 10, 20), speed=None)

    def test_loose_lines_join(self):
        L = lambda *p: dict(paths=[d.polyline(p, False)], layer=1)
        _, info = make(L((10, 10), (50, 10)), L((50, 40), (50, 10)), L((50, 40), (10, 40)), L((10, 40), (10, 10)))
        self.assertEqual((info["parts"], info["opened"]), (1, 0))

    def test_layers_keep_their_own_settings_and_order(self):
        layers = {2: {**LAYER, "speed": 50}, 1: LAYER}
        data, _ = planner.make([square(10, 10, 20), {**square(100, 100, 20), "layer": 2}], layers)
        self.assertEqual([int(x) for x in re.findall(r"^G1 .*F(\d+)", data.decode(), re.M)], [3000, 7200])

    def test_a_line_inside_a_part_is_cut_before_the_part_comes_loose(self):
        line = dict(paths=[d.polyline([(110, 120), (130, 120)], False)], layer=2)
        for layers in ({1: LAYER, 2: {**LAYER, "speed": 50}}, {2: {**LAYER, "speed": 50}, 1: LAYER}):
            data, info = planner.make([square(100, 100, 40), line], layers)
            self.assertEqual(info["opened"], 1)
            self.assertEqual([int(x) for x in re.findall(r"^G1 .*F(\d+)", data.decode(), re.M)], [3000, 7200])

    def test_tabs_and_overcut(self):
        data, _ = make(square(100, 100, 60), tabs=4, overcut=0.5)
        self.assertEqual(data.count(b"breakPointStart"), 4)


class LeadOut(unittest.TestCase):
    def test_leaves_without_a_turn_into_the_scrap(self):
        whole = lambda p: next(j for j in range(len(p) - 1, 0, -1) if any(math.dist(p[i], p[j]) < 2e-4 for i in range(j - 2)))
        for shapes, k, scrap in (([square(100, 100, 80), disc(140, 140, 20)], 0, lambda q: math.dist(q, (140, 140)) < 19.96), ([disc(140, 140, 20)], 0, lambda q: math.dist(q, (140, 140)) > 20.04),
                                 ([square(100, 100, 80), disc(140, 140, 20)], 1, lambda q: not (99.957 < q[0] < 180.043 and 99.957 < q[1] < 180.043)), ([square(100, 100, 40)], 0, lambda q: not (99.957 < q[0] < 140.043 and 99.957 < q[1] < 140.043))):
            for kw in (dict(lead_out=1), dict(lead_out=3), dict(lead_out=3, lead=3, lead_shape="curved"), dict(lead_out=2, overcut=1), dict(lead_out=2, lead=0, overcut=0)):
                p = cut_paths(make(*shapes, **kw)[0])[k]
                old = cut_paths(make(*shapes, **{**kw, "lead_out": 0})[0])[k]
                self.assertEqual(p[:len(old)], old)                         # only something added at the end
                out = p[len(old):]
                self.assertEqual(len(out), 8, kw)
                self.assertTrue(all(scrap(q) for q in out), (kw, out))
                self.assertAlmostEqual(sum(math.dist(a, b) for a, b in zip(p[len(old) - 1:], out)), kw["lead_out"], delta=0.02)
                way = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in zip(p[len(old) - 2:], p[len(old) - 1:])]
                self.assertLess(max(abs((v - u + math.pi) % (2 * math.pi) - math.pi) for u, v in zip(way, way[1:])), math.radians(8))
                self.assertEqual(len(stock.rings([p])), 1)

    def test_with_tabs(self):
        long = lambda **kw: sum(math.dist(a, b) for k, a, b, _ in g.check(make(square(100, 100, 40), tabs=2, **kw)[0])[0] if k == "cut")
        self.assertAlmostEqual(long(lead_out=2) - long(), 2, delta=0.02)

    def test_gives_way_where_there_is_no_room(self):
        data, info = make(disc(140, 140, 0.6, side="inside"), lead_out=3)
        self.assertTrue([n for n in info["notes"] if "no room for a lead-out" in n])
        with self.assertRaisesRegex(g.JobError, "lead-out"):
            make(square(10, 10, 20), lead_out=-1)

    def test_off_changes_nothing(self):
        shapes = square(100, 100, 40), disc(120, 120, 10)
        body = lambda d: d.split(b"G17")[1]
        self.assertEqual(body(make(*shapes)[0]), body(make(*shapes, lead_out=0)[0]))


class Jogs(unittest.TestCase):
    """Re-reads the finished file and walks every jog, looking for metal that's already loose under it. The last move is made with the head up."""

    def over(self, shapes, **kw):
        data, info = make(*shapes, **kw)
        loose, hits, run, last = [], [], [], None
        for kind, a, b, _ in [*g.check(data)[0][:-1], ("rapid", (0, 0), (0, 0.001), 0)]:
            if kind != "rapid":
                run += [b] if run else [a, b]
                continue
            if run:
                r = stock.loop(run)
                if r and not kw.get("tabs"):
                    P = np.asarray(r)
                    loose.append((P.min(0), P.max(0), P))
                run, last = [], a
            d = math.dist(a, b)
            if d < 0.01 or b == (0, 0.001):
                continue
            for t in np.linspace(0, 1, max(3, int(d / 0.5))):
                p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                if math.dist(p, last) < 1.4 * kw.get("lead_out", 0) + 0.3:         # still leaving the piece just cut
                    continue
                for lo, hi, P in loose:
                    if (p > lo + 0.1).all() and (p < hi - 0.1).all() and min(g.seg_dist(p, u, v) for u, v in zip(P, np.roll(P, -1, 0))) > 0.1 and planner.within(P, p):
                        hits.append(p)
        return hits, info

    def test_none_pass_over_loose_pieces(self):
        rng = random.Random(4)
        mixed = [s for i in range(7) for j in range(7) for s in (square(10 + i * 50, 10 + j * 50, 40, rng.uniform(20, 45)), disc(30 + i * 50, 22 + j * 50, rng.uniform(4, 7)))]
        rng.shuffle(mixed)
        layouts = dict(row=[square(10 + i * 33, 100, 30) for i in range(12)], holes=[square(50, 50, 300)] + [disc(80 + i * 45, 80 + j * 45, 18) for i in range(6) for j in range(6)], mixed=mixed)
        for name, shapes in layouts.items():
            for kw in (dict(), dict(start="side"), dict(lead=3, lead_shape="curved", lead_out=2), dict(overcut=2)):
                hits, info = self.over(shapes, **kw)
                self.assertEqual((hits, info["over"]), ([], []), (name, kw))

    def test_goes_round_when_it_must(self):
        # two strips far apart with a wall of plates between them that has to be cut first, being on an earlier layer
        shapes = [square(100, 100 + i * 60, 200, 50) for i in range(3)] + [{**square(60, 180, 20), "layer": 2}, {**square(320, 180, 20), "layer": 2}]
        data, info = planner.make(shapes, {1: LAYER, 2: LAYER})
        self.assertGreater(info["around"], 0)
        self.assertEqual(info["over"], [])
        self.assertTrue([m for m in info["moves"] if m[0] == "rapid" and len(m) > 6])            # shown as one jog with corners
        self.assertTrue([n for n in info["notes"] if "go round" in n])

    def test_says_when_there_is_no_way(self):
        # a slot in a loose ring of metal: the next cut is inside the bay of a piece that's already free
        c = [(100, 100), (200, 100), (200, 200), (100, 200), (100, 151), (190, 151), (190, 110), (110, 110), (110, 148), (185, 148), (185, 149.2), (100, 149.2)]
        bay = dict(paths=[d.polyline(c, True)], layer=1)
        data, info = planner.make([bay, {**square(140, 120, 15), "layer": 2}, square(300, 300, 20)], {1: LAYER, 2: {**LAYER, "lead": 0.5}})
        self.assertEqual(len(info["warnings"]), 1 if info["over"] else 0)
        self.assertTrue(info["over"] or info["around"])

    def test_the_chosen_start_is_kept(self):
        shapes = [square(100 + i * 33, 100, 30, start=[130 + i * 33, 130]) for i in range(5)]
        for p in cut_paths(make(*shapes)[0]):
            self.assertLess(min(math.dist(p[1], (130 + i * 33, 130)) for i in range(5)), 0.1)


class SharedLines(unittest.TestCase):
    K = LAYER["kerf"]

    def grid(self, n, m, w=30, h=20, **kw):
        return [square(50 + i * (w + self.K), 50 + j * (h + self.K), w, h, **kw) for i in range(n) for j in range(m)]

    def test_each_side_is_cut_once(self):
        for n, m in ((2, 1), (1, 3), (2, 2), (5, 4), (3, 3)):
            data, info = make(*self.grid(n, m))
            moves = g.check(data)[0]
            cut = sum(math.dist(a, b) for k, a, b, _ in moves if k == "cut")
            w, h = 30 + self.K, 20 + self.K
            self.assertAlmostEqual(cut, (m + 1) * n * w + (n + 1) * m * h + 1, delta=0.05)          # +1: the only lead-in
            self.assertEqual((info["parts"], info["over"]), (n * m, []))
            r = stock.rings(stock.chains(moves))
            self.assertEqual([round(abs(clip.area(p)), 1) for p in r], [round(w * h, 1)] * (n * m))  # and every part comes out whole

    def test_different_sizes_meeting_partway(self):
        k = self.K
        shapes = [square(50, 50, 60, 40), square(50, 90 + k, 20, 20), square(70 + k, 90 + k, 40 - k, 20), square(110 + k, 60, 30, 45)]
        moves = g.check(make(*shapes)[0])[0]
        self.assertEqual(sorted(round(abs(clip.area(p))) for p in stock.rings(stock.chains(moves))), [round((w + k) * (h + k)) for w, h in ((20, 20), (40 - k, 20), (30, 45), (60, 40))])

    def test_holes_come_first(self):
        shapes = self.grid(3, 2) + [disc(65 + i * (30 + self.K), 60 + j * (20 + self.K), 4) for i in range(3) for j in range(2)]
        random.Random(1).shuffle(shapes)
        P = cut_paths(make(*shapes)[0])
        self.assertTrue(all(len(p) > 20 for p in P[:6]) and all(len(p) < 20 for p in P[6:]))

    def test_refusals(self):
        with self.assertRaisesRegex(g.JobError, "tabs"):
            make(*self.grid(2, 1), tabs=2)
        with self.assertRaisesRegex(g.JobError, "thinner than the kerf"):
            make(square(50, 50, 30), square(80.05, 50, 30))
        self.assertTrue([n for n in make(*self.grid(2, 1))[1]["notes"] if "share cut lines" in n])
        self.assertFalse([n for n in make(square(50, 50, 30), square(83, 50, 30))[1]["notes"] if "share cut lines" in n])

    def test_leads_stay_out_of_the_neighbors(self):
        for kw in (dict(start="side", lead=3), dict(start="side", lead=3, lead_shape="curved", lead_out=2), dict(lead=3)):
            p = cut_paths(make(*self.grid(3, 3), **kw)[0])[0]
            for i in range(3):
                for j in range(3):
                    x, y = 50 + i * (30 + self.K), 50 + j * (20 + self.K)
                    self.assertFalse(x < p[0][0] < x + 30 and y < p[0][1] < y + 20, kw)


class Notes(unittest.TestCase):
    def has(self, text, *shapes, **kw):
        return [n for n in make(*shapes, **kw)[1]["notes"] if text in n]

    def test_thin_metal(self):
        self.assertTrue(self.has("thinner than 1 mm between cuts in 1 place(s); the thinnest is 0.33", square(100, 100, 40), square(140.5, 100, 40)))
        self.assertTrue(self.has("the thinnest is 0.70", square(100, 100, 40), disc(110, 120, 9.3)))        # a hole close to an edge
        self.assertFalse(self.has("thinner than 1 mm", square(100, 100, 40), square(141.2, 100, 40), disc(120, 120, 10)))
        self.assertEqual(len(make(square(100, 100, 40), square(140.5, 100, 40))[1]["marks"]), 1)

    def test_pieces_that_could_tip(self):
        self.assertTrue(self.has("tip up", square(100, 100, 30)))
        self.assertFalse(self.has("tip up", square(100, 100, 120)))
        self.assertFalse(self.has("tip up", square(100, 100, 30), tabs=2))

    def test_too_small_to_reach_speed(self):
        self.assertTrue(self.has("set speed", disc(100, 100, 1.5, side="inside")))
        self.assertFalse(self.has("set speed", square(100, 100, 100)))


class PierceAndSlowStart(unittest.TestCase):
    P = [[80, 60, 3, 50, 1000, 20], [90, 40, 1.5, 60, 2000, 0]]

    def test_pierce(self):
        data, info = make(square(100, 100, 40), disc(120, 120, 10), pierces=self.P)
        self.assertEqual(data.count(b"G200.1 S500 F1000 W800 T60 C1 I800"), 2)
        self.assertEqual(data.count(b"G200.1 S600 F2000 W900 T40 C1 I800"), 2)
        self.assertEqual(len(g.check(data)[1]), 4)
        self.assertAlmostEqual(info["seconds"], make(square(100, 100, 40), disc(120, 120, 10))[1]["seconds"] + 0.24, delta=0.11)
        for bad in ([[80, 60, 3, 50, 1000]], self.P * 2, [[180, 60, 3, 50, 1000, 20]], "x", [[80, 60, 3, 50, 1000, None]]):
            with self.assertRaises(g.JobError):
                make(square(100, 100, 40), pierces=bad)

    def test_slow_start(self):
        data, _ = make(square(100, 100, 40), soft_len=5, soft_speed=10, soft_height=1.5, tabs=2)
        moves = g.check(data)[0]
        self.assertAlmostEqual(sum(math.dist(a, b) for k, a, b, v in moves if k == "cut" and v == 10), 5, delta=0.01)
        self.assertEqual(data.count(b"D1.50"), 1)
        make(disc(100, 100, 0.6, side="inside"), square(200, 200, 40), soft_len=5, soft_speed=10, soft_height=0)     # longer than the little hole
        with self.assertRaises(g.JobError):
            make(square(100, 100, 40), soft_len=5)
        self.assertNotIn(b"G200.1 ", make(square(100, 100, 40), pierces=[], soft_len=0)[0])


class UsedMetal(unittest.TestCase):
    """However a hole was cut, the metal inside it is gone."""

    def gone(self, *shapes, **kw):
        cuts = stock.chains(g.check(make(*shapes, **kw)[0])[0])
        return stock.rings(cuts), stock.used([cuts]).sum() * stock.STEP ** 2

    def test_every_way_of_cutting_a_disc(self):
        for kw in (dict(), dict(lead=3), dict(lead=0), dict(lead_shape="curved"), dict(lead=2, lead_shape="curved"), dict(lead=3, lead_shape="curved"), dict(lead=6, lead_shape="curved"),
                   dict(overcut=2), dict(lead=0, overcut=2), dict(tabs=2), dict(tabs=3, tab_size=2, overcut=2, lead=3, lead_shape="curved")):
            r, a = self.gone(disc(200, 200, 20), **kw)
            self.assertEqual(len(r), 1, kw)
            self.assertAlmostEqual(abs(clip.area(r[0])), math.pi * 20.042 ** 2, delta=2, msg=str(kw))    # the disc, without its lead-in
            self.assertTrue(1250 < a < 1360, (kw, a))

    def test_square_corners_and_holes(self):
        for kw in (dict(), dict(overcut=3), dict(tabs=4), dict(start="side", lead=3, lead_shape="curved")):
            r, _ = self.gone(square(100, 100, 40, 30), disc(120, 115, 5), **kw)
            self.assertEqual(sorted(round(abs(clip.area(p))) for p in r), [77, 1206], kw)

    def test_an_open_line_and_a_half_cut_outline_take_nothing_out(self):
        self.assertEqual(self.gone(dict(paths=[d.polyline([(10, 10), (50, 10), (50, 40)], False)], layer=1))[0], [])
        whole = stock.chains(g.check(make(square(100, 100, 40))[0])[0])[0]
        self.assertEqual(stock.rings([whole[:4]]), [])

    def test_a_shared_side_closes_along_the_neighbor(self):
        a = [(0, 0), (10, 0), (10, 30), (0, 30), (0, 0)]
        for cuts, want in (([a, [(10, 0), (25, 0), (25, 30), (10, 30)]], [300, 450]),                                     # one shared side
                           ([a, [(10, 5), (25, 5), (25, 20), (10, 20)]], [300, 225]),                                    # partway along it
                           ([a, [(10, 0), (20, 0), (20, 30), (10, 30)], [(0, 30), (0, 50), (10, 50), (10, 30)],
                             [(20, 30), (20, 50), (10, 50)]], [300, 300, 200, 200])):                                     # the last of four touches two
            self.assertEqual([round(abs(clip.area(r))) for r in stock.rings(cuts)], want)

    def test_nothing_is_placed_over_a_hole_with_tabs_or_overcut(self):
        sheet = [[(90, 90), (190, 90), (190, 190), (90, 190)]]
        for kw in (dict(tabs=2), dict(overcut=2), dict(lead=3, lead_shape="curved")):
            ok = stock.free(sheet, [stock.chains(g.check(make(disc(140, 140, 40), **kw)[0])[0])], 1)
            self.assertEqual(stock.nest([[[(0, 0), (40, 0), (40, 40), (0, 40)]]], ok, 1), [None], kw)


class Many(unittest.TestCase):
    def test_800_parts_with_holes(self):
        shapes = []
        for i in range(800):
            x, y = 10 + (i % 40) * 14.6, 10 + (i // 40) * 29
            shapes += [square(x, y, 12, 25), disc(x + 6, y + 6, 3), disc(x + 6, y + 18, 2)]
        t = time.time()
        data, info = make(*shapes)
        t = time.time() - t
        print(f"\n800 parts, {info['cuts']} cuts planned in {t:.1f} s; about {info['seconds'] / 60:.0f} min of cutting")
        self.assertEqual((info["parts"], info["holes"]), (800, 1600))
        seen, P = set(), cut_paths(data)
        for p in P:                                 # every hole is cut before the part that holds it
            x, y = np.mean(p[1:-1], 0)
            i = int((x - 10) // 14.6) + 40 * int((y - 10) // 29)
            outline = np.ptp([q[0] for q in p[1:]]) > 11
            self.assertFalse(i in seen)
            if outline:
                seen.add(i)
        self.assertEqual(len(seen), 800)
        self.assertLess(t, 30)


class Placing(unittest.TestCase):
    def check(self, parts, got, ok, gap):
        placed = []
        for p, r in zip(parts, got):
            if r:
                placed.append([[(x + r[1], y + r[2]) for x, y in q] for q in stock.spin(p, r[0])])
        m = np.zeros((stock.N, stock.N), int)
        for ps in placed:
            q = stock.outer(ps)
            m += stock.fill(q, 0, 0, stock.N, stock.N) | stock.edge(q, 0, 0, stock.N, stock.N)
        self.assertLessEqual(m.max(), 1)
        self.assertFalse((m.astype(bool) & ~ok).any())
        pts = [np.concatenate([np.asarray(q) for q in ps]) for ps in placed]
        for i, a in enumerate(pts[:25]):
            for b in pts[i + 1:i + 40]:
                self.assertGreater(np.hypot(*(a[:, None] - b[None]).transpose(2, 0, 1)).min(), gap - 0.01)
        return placed

    def test_mixed_parts_on_the_leftover_sheet(self):
        random.seed(2)
        sheet = [[(236, 195), (610, 195), (610, 541), (236, 541)]]
        cuts = [[[(300, 250), (400, 250), (400, 350), (300, 350), (300, 250)]]]
        ok = stock.free(sheet, cuts, 3)
        letters, _ = fonts.text("SKULLROSE", "Arial", 40)
        parts = [[d.flatten(p, 0.05) for p in s] for s in letters]
        parts += [[[(0, 0), (w, 0), (0, h)]] for w, h in ((random.uniform(8, 40), random.uniform(8, 40)) for _ in range(120))]
        t = time.time()
        got = stock.nest(parts, ok.copy(), 2)
        print(f"\nplaced {sum(r is not None for r in got)} of {len(parts)} mixed parts in {time.time() - t:.1f} s")
        self.assertTrue(all(got[:9]))
        self.check(parts, got, ok, 2)

    def test_hundreds_of_copies(self):
        ok = stock.free([[(0, 0), (610, 0), (610, 610), (0, 610)]], [], 3)
        parts = [[[(0, 0), (25, 0), (25, 12), (0, 12)]]] * 900
        t = time.time()
        got = stock.nest(parts, ok.copy(), 2)
        print(f"\nplaced {sum(r is not None for r in got)} copies in {time.time() - t:.1f} s")
        self.assertGreater(sum(r is not None for r in got), 800)
        self.check(parts, got, ok, 2)

    def test_too_big_is_reported(self):
        ok = stock.free([[(0, 0), (50, 0), (50, 50), (0, 50)]], [], 3)
        self.assertEqual(stock.nest([[[(0, 0), (60, 0), (60, 60)]]], ok, 1), [None])


if __name__ == "__main__":
    unittest.main()
