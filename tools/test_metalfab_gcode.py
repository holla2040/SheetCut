"""Checks for metalfab_gcode.py. Run: python test_metalfab_gcode.py

Part 1 rebuilds Studio's saved files and compares them byte for byte.
Part 2 checks DXF and SVG reading, geometry and the refusals.
"""
import contextlib
import io
import math
import re
import tempfile
import unittest
from pathlib import Path

import metalfab_gcode as m

ROOT = Path(__file__).resolve().parent.parent / "captures"
OPT = ROOT / "2026-12-27-options"

# the captured square, in Studio's own point order
X0, Y0 = 455.4663, 283.014057
X1, Y1 = X0 + 30, Y0 + 30
MID = (470.466003, Y0)
WITH_LEAD = [(470.466003, 284.014008), MID, (X0, Y0), (X0, Y1), (X1, Y1), (X1, Y0), MID]
NO_LEAD = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1), (X0, Y0)]
BASE = m.Settings(speed=251, height=0.5)


class MatchesStudio(unittest.TestCase):
    def same(self, folder, settings=BASE, pts=WITH_LEAD, tabs=()):
        f = next(OPT.glob(folder + "-*")) / "gcode.txt"
        want = f.read_bytes()
        date = re.search(rb"date=(\S+)", want)[1].decode()
        got = m.write_gcode([m.Path_(pts, tabs)], settings, date)
        self.assertEqual(got.decode().split("\r\n"), want.decode().split("\r\n"))
        self.assertEqual(got, want)
        m.check(got)

    def test_baseline(self):
        self.same("150203")

    def test_duty(self):
        self.same("150537", m.replace(BASE, duty=73))

    def test_frequency(self):
        self.same("150626", m.replace(BASE, hz=2300))

    def test_kerf(self):
        a, b, c, d = 455.346, 282.894, 485.586, 313.134
        self.same("150837", pts=[(c, d), (a, d), (a, b), (c, b), (c, d)])

    def test_tabs(self):
        lead = math.dist(*WITH_LEAD[:2])
        c1 = lead + (MID[0] - X0) + 30 - 0.000057
        c2 = lead + (MID[0] - X0) + 90 + 0.0003
        self.same("151223", tabs=((c1 - .25, c1 + .25), (c2 - .25, c2 + .25)))

    def test_pierce(self):
        one = m.Pierce(91, 137, 3, 83, 210, 460)
        two = m.Pierce(71, 153, 4, 61, 320, 270)
        self.same("151621", m.replace(BASE, pierces=(one,)))
        self.same("151714", m.replace(BASE, pierces=(one, two)))

    def test_soft_start(self):
        n = math.dist(*WITH_LEAD[:2])
        self.same("151755", m.replace(BASE, soft_len=n, soft_speed=7, soft_height=4.5))

    def test_overcut(self):
        self.same("151913", pts=NO_LEAD + [(X0 + 0.7, Y0)])

    def test_the_file_the_cutter_ran(self):
        want = (ROOT / "2026-12-27-square" / "job2-gcode-verified.txt").read_bytes()
        x, y = 457.20747651383704, 250.84002561430896
        q = (472.207203, y)
        pts = [(472.207203, 251.839433), q, (x, y), (x, y + 30), (x + 30, y + 30), (x + 30, y), q]
        self.assertEqual(m.write_gcode([m.Path_(pts)], BASE, "2026_12_27_14_48_52"), want)


def dxf(entities, units=4):
    head = f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{units}\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n"
    f = Path(tempfile.mkdtemp()) / "t.dxf"
    f.write_text(head + entities + "0\nENDSEC\n0\nEOF\n")
    return f


def rect(x, y, w, h):
    v = "".join(f"10\n{a}\n20\n{b}\n" for a, b in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)))
    return f"0\nLWPOLYLINE\n8\n0\n90\n4\n70\n1\n{v}"


def circle(x, y, r):
    return f"0\nCIRCLE\n8\n0\n10\n{x}\n20\n{y}\n40\n{r}\n"


def line(*p):
    return "0\nLINE\n8\n0\n10\n{}\n20\n{}\n11\n{}\n21\n{}\n".format(*p)


class Geometry(unittest.TestCase):
    def job(self, ents, units=4, settings=BASE, **kw):
        paths, warn = m.read_dxf(dxf(ents, units))
        order, notes = m.plan(paths, (100, 100), **kw)
        moves, _ = m.check(m.write_gcode(order, settings))
        return order, notes + warn, moves

    def bbox(self, pts):
        return [f([p[i] for p in pts]) for f in (min, max) for i in (0, 1)]

    def test_inches_and_order(self):
        order, _, _ = self.job(rect(0, 0, 3, 1) + circle(1.5, .5, .125), units=1)
        self.assertAlmostEqual(self.bbox(order[0].pts)[2] - self.bbox(order[0].pts)[0], 6.35, 2)  # hole first
        self.assertEqual([round(v, 3) for v in self.bbox(order[1].pts)], [100, 100, 176.2, 125.4])

    def test_kerf_grows_part_and_shrinks_hole(self):
        order, _, _ = self.job(rect(0, 0, 50, 50) + circle(25, 25, 10), kerf=0.2)
        self.assertEqual([round(v, 3) for v in self.bbox(order[1].pts)], [99.9, 99.9, 150.1, 150.1])
        r = max(math.dist(p, (125, 125)) for p in order[0].pts)
        self.assertAlmostEqual(r, 9.9, 2)

    def test_y_is_flipped(self):
        # a hole near the TOP of the drawing must end up near the top of the bed (small Y)
        order, _, _ = self.job(rect(0, 0, 50, 50) + circle(10, 45, 2))
        self.assertAlmostEqual(sum(self.bbox(order[0].pts)[1::2]) / 2, 105, 2)
        self.assertAlmostEqual(sum(self.bbox(order[0].pts)[0::2]) / 2, 110, 2)

    def test_lead_in_on_scrap_side_with_kerf_and_overcut(self):
        order, _, _ = self.job(rect(0, 0, 50, 50) + circle(25, 25, 10), kerf=0.2, lead=2, overcut=0.7)
        hole, outer = order
        self.assertLess(math.dist(hole.pts[0], (125, 125)), 8)
        x, y = outer.pts[0]
        self.assertFalse(99.9 <= x <= 150.1 and 99.9 <= y <= 150.1)
        self.assertAlmostEqual(math.dist(outer.pts[1], outer.pts[-1]), 0.7, 5)

    def test_tiny_overshoot_at_the_seam_is_trimmed(self):
        ring = [(5 * math.cos(t / 50 * math.pi), 5 * math.sin(t / 50 * math.pi)) for t in range(100)]
        x, y = ring[-1]
        over = ring + [(5.0, 0.01), (5.01, 0.03)]             # runs a hair past its own start
        self.assertLess(len(m.trim_seam(over)), len(over))
        self.assertIsNone(m.crossing(m.trim_seam(over), m.trim_seam(over), same=True))
        self.assertIs(m.trim_seam(ring), ring)
        with self.assertRaises(m.JobError):                   # a real crossing is still refused
            m.plan([[(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)]], (100, 100))

    def test_tiny_cutout_starts_on_the_line(self):
        sq = [(0, 0), (50, 0), (50, 50), (0, 50), (0, 0)]
        ring = [(25 + 0.2 * math.cos(t / 20 * math.pi), 25 + 0.2 * math.sin(t / 20 * math.pi)) for t in range(40)]
        order, notes = m.plan([sq, ring + ring[:1]], (100, 100), lead=1)
        self.assertTrue(any("start right on the line" in n for n in notes))
        self.assertEqual(order[0].pts[0], order[0].pts[-1])

    def test_corner_start(self):
        for sq in ([(0, 0), (45, 0), (45, 60), (0, 60), (0, 0)], [(0, 0), (0, 60), (45, 60), (45, 0), (0, 0)]):
            order, _ = m.plan([sq], (100, 100), kerf=0.064, lead=1, corner=True)
            p = order[0].pts
            self.assertEqual(len(p), 6)                       # lead-in start, 4 corners, back to the first
            self.assertEqual(p[1], p[-1])
            self.assertAlmostEqual(math.dist(p[0], p[1]), 1)
            outside = [not (99.968 <= x <= 145.032 and 99.968 <= y <= 160.032) for x, y in p[:1]]
            self.assertEqual(outside, [True])                 # on the scrap side
            a, b, c = p[:3]                                   # straight into the first side
            self.assertAlmostEqual((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]), 0)
        ring = [(5 * math.cos(t / 50 * math.pi), 5 * math.sin(t / 50 * math.pi)) for t in range(100)]
        order, notes = m.plan([ring + ring[:1]], (100, 100), lead=1, corner=True)
        self.assertTrue(any("no corner" in n for n in notes))

    def test_22ga_preset_remakes_the_proven_piece(self):
        ex = Path(__file__).resolve().parent.parent / "examples"
        body = lambda f: [x for x in f.read_text().split("\n") if not x.startswith("# date")]
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            out = Path(d) / "a.gcode.txt"
            args = [str(ex / "rect-35x60.svg"), "--at", "573", "346", "--preset", "22ga", "-o", str(out)]
            m.main(args)
            self.assertEqual(body(out), body(ex / "22ga-corner-start.gcode.txt"))
            m.main(args + ["--lead", "0", "--kerf", "0"])       # typed values win
            self.assertIn("G0 X573.0000 Y", out.read_text().replace("G0 X608.0000", "G0 X573.0000"))
            with self.assertRaises(m.JobError):
                m.main(args + ["--lead", "0", "--start", "corner"])

    def test_tabs_avoid_corners_and_holes(self):
        order, _, moves = self.job(rect(0, 0, 50, 50) + circle(25, 25, 10), lead=2, tabs=4)
        self.assertEqual([len(p.tabs) for p in order], [0, 4])
        tabs = [t for t in moves if t[0] == "tab" and t[1] != t[2]]
        self.assertAlmostEqual(sum(math.dist(a, b) for _, a, b, _ in tabs), 2.0, 3)
        for _, a, b, _ in tabs:
            for c in ((100, 100), (100, 150), (150, 100), (150, 150)):
                self.assertGreater(min(math.dist(a, c), math.dist(b, c)), 0.99)

    def test_tabs_prefer_straight_edges(self):
        v = "".join(f"10\n{x}\n20\n{y}\n42\n{b}\n" for x, y, b in (
            (10, 0, 0), (50, 0, .41421356), (60, 10, 0), (60, 30, .41421356),
            (50, 40, 0), (10, 40, .41421356), (0, 30, 0), (0, 10, .41421356)))
        _, _, moves = self.job(f"0\nLWPOLYLINE\n8\n0\n70\n1\n{v}", lead=2, tabs=3)
        for _, a, b, _ in (t for t in moves if t[0] == "tab" and t[1] != t[2]):
            self.assertTrue(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3)

    def test_soft_start_covers_full_distance(self):
        s = m.replace(BASE, soft_len=6, soft_speed=7)
        order, _, moves = self.job(rect(0, 0, 50, 50), settings=s, lead=1, soft_len=6)
        slow = sum(math.dist(a, b) for k, a, b, v in moves if k == "cut" and v == 7)
        self.assertAlmostEqual(slow, 6, 3)

    def test_loose_lines_and_arcs_join(self):
        arc = "0\nARC\n8\n0\n10\n40\n20\n10\n40\n10\n50\n270\n51\n90\n"
        order, notes, _ = self.job(line(40, 0, 0, 0) + arc + line(0, 20, 40, 20) + line(0, 0, 0, 20))
        self.assertEqual(len(order), 1)
        self.assertAlmostEqual(abs(m.area(order[0].pts[:-1])), 800 + math.pi * 50, 0)

    def test_bulge_ellipse_spline(self):
        slot = "0\nLWPOLYLINE\n8\n0\n90\n4\n70\n1\n10\n0\n20\n0\n10\n20\n20\n0\n42\n1\n10\n20\n20\n10\n10\n0\n20\n10\n42\n1\n"
        order, _, _ = self.job(slot)
        self.assertAlmostEqual(abs(m.area(order[0].pts[:-1])), 200 + math.pi * 25, 0)
        order, _, _ = self.job("0\nELLIPSE\n8\n0\n10\n0\n20\n0\n11\n20\n21\n0\n40\n0.5\n41\n0\n42\n6.283185307179586\n")
        self.assertAlmostEqual(abs(m.area(order[0].pts[:-1])), math.pi * 200, 0)
        w = math.sqrt(.5)       # exact quarter circle, radius 10
        k = "".join(f"40\n{v}\n" for v in (0, 0, 0, 1, 1, 1)) + "".join(f"41\n{v}\n" for v in (1, w, 1))
        c = "".join(f"10\n{x}\n20\n{y}\n" for x, y in ((10, 0), (10, 10), (0, 10)))
        paths, _ = m.read_dxf(dxf("0\nSPLINE\n8\n0\n70\n12\n71\n2\n" + k + c))
        for p in paths[0]:
            self.assertAlmostEqual(math.hypot(*p), 10, 6)

    def test_inside_always_before_its_outline(self):
        ents = "".join(rect(x, 0, 40, 40) + circle(x + 20, 20, 5) for x in (0, 60, 120))
        order, _, _ = self.job(ents, lead=1)
        for i, p in enumerate(order):
            if len(p.pts) < 10:         # an outer square: its hole must already be cut
                cx = sum(self.bbox(p.pts[1:])[0::2]) / 2
                self.assertTrue(any(abs(sum(self.bbox(q.pts[1:])[0::2]) / 2 - cx) < 1 for q in order[:i]))

    def refuses(self, text, ents, **kw):
        with self.assertRaisesRegex(m.JobError, text):
            self.job(ents, **kw)

    def test_refusals(self):
        self.refuses("units", rect(0, 0, 10, 10), units=0)
        self.refuses("outside the 610", rect(0, 0, 600, 10))
        self.refuses("blocks", rect(0, 0, 10, 10) + "0\nINSERT\n8\n0\n2\nB\n")
        self.refuses("touch or cross", rect(0, 0, 10, 10) + rect(5, 5, 10, 10))
        self.refuses("crosses itself", "0\nLWPOLYLINE\n8\n0\n70\n1\n10\n0\n20\n0\n10\n10\n20\n10\n10\n10\n20\n0\n10\n0\n20\n9\n")
        self.refuses("kerf", rect(0, 0, 50, 50) + rect(10, 10, 0.3, 20), kerf=0.4)
        self.refuses("closer together", rect(0, 0, 10, 10) + rect(10.1, 0, 10, 10), kerf=0.2)
        self.refuses("three or more", line(0, 0, 10, 0) + line(10, 0, 20, 0) + line(10, 0, 10, 10))

    def test_warnings(self):
        _, notes, _ = self.job(rect(0, 0, 10, 10) + rect(0, 0, 10, 10) + "0\nTEXT\n8\n0\n1\nhi\n" + line(20, 0, 30, 0))
        text = " ".join(notes)
        for w in ("duplicate", "TEXT", "open line"):
            self.assertIn(w, text)

    def test_checker_rejects_bad_gcode(self):
        good = m.write_gcode([m.Path_(NO_LEAD)], BASE)
        for a, b in ((b"X485.4663", b"X685.4663"), (b"S1000 F15060", b"S2000 F15060"),
                     (b" S1000 F15060 H3000 E1000", b""), (b"G200.3 A0\r\n", b""), (b"G200.3 A1\r\n", b""),
                     (b"G17", b"G28")):
            with self.assertRaises(m.JobError):
                m.check(good.replace(a, b, 1))


class Svg(unittest.TestCase):
    def read(self, body, attrs='width="100mm" height="50mm" viewBox="0 0 100 50"', **kw):
        f = Path(tempfile.mkdtemp()) / "t.svg"
        f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {attrs}>{body}</svg>')
        return m.read_drawing(f, **kw)

    def span(self, paths):
        p = [q for x in paths for q in x]
        return [round(f(q[i] for q in p), 2) for f in (min, max) for i in (0, 1)]

    def test_scale(self):
        r = '<rect x="10" y="5" width="20" height="10"/>'
        self.assertEqual(self.span(self.read(r)[0]), [10, -15, 30, -5])
        self.assertEqual(self.span(self.read(r, 'width="4in" height="2in" viewBox="0 0 100 50"')[0]),
                         [10.16, -15.24, 30.48, -5.08])
        self.assertEqual(self.span(self.read(r, 'width="100mm" height="50mm"')[0])[0], round(10 * 25.4 / 96, 2))
        self.assertEqual(self.span(self.read(r, "", units="in")[0])[2], 762)
        for bad in ('width="100" height="50" viewBox="0 0 100 50"', "", 'width="100%"'):
            with self.assertRaisesRegex(m.JobError, "real-world size"):
                self.read(r, bad)
        with self.assertRaisesRegex(m.JobError, "unevenly"):
            self.read(r, 'width="100mm" height="100mm" viewBox="0 0 100 50"')

    def test_shapes(self):
        for body, want in (('<circle cx="20" cy="20" r="10"/>', math.pi * 100),
                           ('<ellipse cx="20" cy="20" rx="10" ry="5"/>', math.pi * 50),
                           ('<rect width="20" height="10" rx="2"/>', 200 - (4 - math.pi) * 4),
                           ('<polygon points="0,0 10,0 10,10"/>', 50),
                           ('<path d="M0 0h10v10h-10z"/>', 100),
                           ('<path d="M10,0A10 10 0 0110 20A10 10 0 01 10 0z"/>', math.pi * 100),
                           ('<path d="M0 0 C0 10 10 10 10 0 S20 -10 20 0 V20 H0Z"/>', 400),
                           ('<path d="M0 0Q5 10 10 0T20 0V20H0Z"/>', 400)):
            paths, _ = self.read(body)
            self.assertEqual(paths[0][0], paths[0][-1])
            self.assertAlmostEqual(abs(m.area(paths[0][:-1])), want, 0, body)

    def test_transforms_and_groups(self):
        p, _ = self.read('<g transform="translate(10 5)"><rect width="10" height="2" transform="rotate(90)"/></g>')
        self.assertEqual(self.span(p), [8, -15, 10, -5])
        p, _ = self.read('<g transform="matrix(2 0 0 1 0 0) translate(1,1)"><rect width="10" height="2"/></g>')
        self.assertEqual(self.span(p), [2, -3, 22, -1])

    def test_subpaths_layers_hidden_and_warnings(self):
        p, _ = self.read('<path d="M0 0h20v20h-20z m5 5h5v5h-5z"/>')
        self.assertEqual(self.span(p[1:]), [5, -10, 10, -5])
        body = '<g id="cut"><rect width="5" height="5"/></g><g id="notes"><rect width="9" height="9"/></g>'
        self.assertEqual(self.span(self.read(body, layers=["cut"])[0]), [0, -5, 5, 0])
        body = '<defs><circle r="50"/></defs><rect width="9" height="9" style="display: none"/>' \
               '<text>hi</text><rect width="100" height="50"/>'
        p, w = self.read(body)
        self.assertEqual(len(p), 1)
        self.assertIn("text", " ".join(w))
        self.assertIn("whole page", " ".join(w))
        with self.assertRaisesRegex(m.JobError, "clones"):
            self.read('<use href="#a"/>')

    def test_same_part_from_dxf_and_svg(self):
        a, _ = m.read_dxf(dxf(rect(0, 0, 60, 30) + circle(15, 20, 5)))
        b, _ = self.read('<rect width="60" height="30"/><circle cx="15" cy="10" r="5"/>')
        for x, y in zip(m.plan(a, (50, 50), kerf=.2)[0], m.plan(b, (50, 50), kerf=.2)[0]):
            self.assertAlmostEqual(abs(m.area(x.pts[:-1])), abs(m.area(y.pts[:-1])), 0)
            for i in (0, 1):
                self.assertAlmostEqual(min(q[i] for q in x.pts), min(q[i] for q in y.pts), 2)


class CornerPower(unittest.TestCase):
    def test_turned_down_only_near_corners(self):
        square = [(100, 100), (104, 104), (130, 104), (130, 130), (104, 130), (104, 104)]
        s = m.Settings(speed=60, corner_duty=60)
        for tabs in ((), ((40, 41),)):
            data = m.write_gcode([m.Path_(square, tabs=tabs, s=s)], s)
            m.check(data)
            duty, x, y, low = 0, 100, 100, 0
            for l in data.decode().split("\r\n"):
                if not (hit := re.match(r"G[01] X([\d.]+) Y([\d.]+)", l)):
                    continue
                new, was = (float(hit[1]), float(hit[2])), (x, y)
                duty = int(e[1]) if (e := re.search(r" E(\d+)", l)) else duty
                x, y = new
                if l.startswith("G0") or duty == 0 or new == was:
                    continue
                mid = ((new[0] + was[0]) / 2, (new[1] + was[1]) / 2)
                near = min(math.dist(mid, c) for c in square[1:5]) < 1.8
                self.assertEqual(duty, 600 if near else 1000, l)
                low += near
            self.assertEqual(low, 9)
        self.assertNotIn(b"E600", m.write_gcode([m.Path_(square)], m.Settings(speed=60)))


if __name__ == "__main__":
    unittest.main()
