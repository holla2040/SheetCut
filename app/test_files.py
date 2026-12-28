"""Tests for drawings in and out, and for fonts."""
import math
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip
import drawio as d
import fonts

ROOT = Path(__file__).resolve().parent.parent
SKULL = ROOT.parents[2] / "jobs/3rmzr-skull-with-rose-wall-decorskull.svg"
if not SKULL.exists():
    SKULL = ROOT / "parts/skull-roses-100mm.svg"
needs_skull = unittest.skipUnless(SKULL.exists(), "the skull artwork isn't in the public repository")


def far(P, Q):
    """Largest distance from a point of P to the lines of Q."""
    A, B, _ = clip.edges(Q)
    import numpy as np
    worst = 0
    for p in [q for path in P for q in path][::7]:
        v, e = np.array(p) - A, B - A
        t = np.clip((v * e).sum(1) / np.maximum((e * e).sum(1), 1e-18), 0, 1)
        worst = max(worst, float(np.hypot(*(v - e * t[:, None]).T).min()))
    return worst


class Files(unittest.TestCase):
    def test_same_as_the_proven_readers(self):
        for f in [ROOT / "examples/22ga-coupon.dxf", ROOT / "examples/22ga-coupon.svg", *([SKULL] if SKULL.exists() else [])]:
            got, _ = d.read(f.name, f.read_text(encoding="utf8"))
            mine = [d.flatten(p) for s in got for p in s]
            old = [[(x, -y) for x, y in p][:-1] for p in d.g.read_drawing(f)[0]]
            self.assertEqual(len(mine), len(old), f.name)
            self.assertLess(far(mine, old), 0.011, f.name)
            self.assertLess(far(old, mine), 0.011, f.name)

    @needs_skull
    def test_there_and_back(self):
        got, _ = d.read(SKULL.name, SKULL.read_text(encoding="utf8"))
        shapes = [{"paths": s, "layer": "A & B", "color": "#ff0000"} for s in got]
        x0, y0, x1, y1 = d.extent(shapes)
        first = [[(x - x0, y - y0) for x, y in d.flatten(p)] for s in got for p in s]
        svg, dxf = d.write_svg(shapes), d.write_dxf(shapes)
        for name, text, dy in (("a.svg", svg, 0), ("a.dxf", dxf, y1 - y0)):
            back = [[(x, y + dy) for x, y in d.flatten(p)] for s in d.read(name, text)[0] for p in s]
            self.assertEqual(len(back), len(first))
            self.assertLess(max(far(back, first), far(first, back)), 0.02, name)
        self.assertLess(far([[(x, -y) for x, y in p][:-1] for p in self.proven(dxf)], [[(x, y - (y1 - y0)) for x, y in p] for p in first]), 0.02)

    def proven(self, dxf):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "a.dxf").write_text(dxf)
            return d.g.read_dxf(Path(t) / "a.dxf")[0]

    def test_dxf_blocks_splines_circles(self):
        t = lambda *v: "\n".join(map(str, v)) + "\n"
        dxf = t(0, "SECTION", 2, "HEADER", 9, "$INSUNITS", 70, 4, 0, "ENDSEC", 0, "SECTION", 2, "BLOCKS", 0, "BLOCK", 2, "B", 10, 0, 20, 0,
                0, "CIRCLE", 10, 5, 20, 0, 40, 1, 0, "ENDBLK", 0, "ENDSEC", 0, "SECTION", 2, "ENTITIES",
                0, "INSERT", 2, "B", 10, 10, 20, 20, 41, 2, 42, 2, 50, 90,
                0, "SPLINE", 70, 0, 71, 3, 11, 0, 21, 0, 11, 5, 21, 5, 11, 10, 21, 0,
                0, "LWPOLYLINE", 70, 1, 10, 0, 20, 0, 42, 1, 10, 10, 20, 0, 42, 1, 0, "ENDSEC", 0, "EOF")
        got = d.read("a.dxf", dxf)[0]
        c = d.circle(d.flatten(got[0][0]))
        self.assertTrue(all(abs(a - b) < 0.01 for a, b in zip(c, (10, -30, 2))), c)
        self.assertTrue(any(math.dist(p, (5, -5)) < 1e-6 for p in d.flatten(got[1][0])))
        self.assertAlmostEqual(abs(clip.area(d.flatten(got[2][0]))), math.pi * 25, delta=0.1)

    def test_dxf_mirrored(self):
        """Seen from behind (230 = -1), flat entities count X backwards; ellipses, splines and 3D polylines give their real place."""
        t = lambda *v: "\n".join(map(str, v)) + "\n"
        one = lambda *e: d.read("a.dxf", t(0, "SECTION", 2, "HEADER", 9, "$INSUNITS", 70, 4, 0, "ENDSEC", 0, "SECTION", 2, "ENTITIES", *e, 0, "ENDSEC", 0, "EOF"))[0][0][0]
        box = lambda p: [round(f(v), 2) + 0.0 for f in (min, max) for v in zip(*d.flatten(p, 0.001))]
        z = (210, 0, 220, 0, 230, -1)
        old = lambda flags, *head: (0, "POLYLINE", 70, flags, *head, 0, "VERTEX", 10, 10, 20, 0, 0, "VERTEX", 10, 30, 20, 0, 0, "VERTEX", 10, 30, 20, 5, 0, "SEQEND")
        self.assertEqual(box(one(0, "CIRCLE", 10, 20, 20, 0, 40, 5, *z)), [-25, -5, -15, 5])
        self.assertEqual(box(one(0, "LWPOLYLINE", 70, 0, *z, 10, 10, 20, 0, 10, 30, 20, 5)), [-30, -5, -10, 0])
        self.assertEqual(box(one(*old(1, *z))), [-30, -5, -10, 0])
        self.assertEqual(box(one(*old(1))), [10, -5, 30, 0])
        self.assertEqual(box(one(*old(9, *z))), [10, -5, 30, 0])
        self.assertEqual(box(one(0, "SPLINE", 70, 0, 71, 3, *z, 11, 10, 21, 0, 11, 20, 21, 0, 11, 30, 21, 0)), [10, 0, 30, 0])
        self.assertEqual(box(one(0, "LINE", 10, 10, 20, 0, 11, 30, 21, 5, *z)), [10, -5, 30, 0])
        whole = (0, "ELLIPSE", 10, 20, 20, 0, 11, 10, 21, 0, 40, 0.5)
        self.assertEqual(box(one(*whole, 41, 0, 42, 2 * math.pi, *z)), [10, -5, 30, 5])
        quarter = lambda *more: [tuple(round(v, 3) + 0.0 for v in p) for p in d.flatten(one(*whole, 41, 0, 42, math.pi / 2, *more))[::1000] + d.flatten(one(*whole, 41, 0, 42, math.pi / 2, *more))[-1:]]
        self.assertEqual(quarter(), [(30, 0), (20, -5)])
        self.assertEqual(quarter(*z), [(30, 0), (20, 5)])           # the same angles, the other way round

    def test_svg_clones(self):
        s = ('<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="50mm" viewBox="0 0 50 50"><defs><circle id="c" r="2"/></defs>'
             '<use href="#c" x="10" y="20"/><use href="#c" x="30" y="20" transform="translate(1 1)"/></svg>')
        got = d.read("a.svg", s)[0]
        self.assertEqual([[round(v, 2) for v in d.circle(d.flatten(p[0]))] for p in got], [[10, 20, 2], [31, 21, 2]])

    def test_refusals(self):
        for n, t, why in (("a.svg", "<!ENTITY", "entities"), ("a.svg", "<svg", "readable"), ("a.txt", "", "open a"), ("a.dxf", "x\ny\n", "valid DXF")):
            with self.assertRaisesRegex(d.g.JobError, why):
                d.read(n, t)


class Text(unittest.TestCase):
    def test_every_font_reads(self):
        t, n, bad = time.time(), fonts.names(), []
        self.assertIn("Arial", n)
        for f in n:
            try:
                fonts.text("Skull & Roses 123", f, 10)
            except Exception as e:
                bad.append((f, repr(e)))
        print(f"\n{len(n)} fonts read in {time.time() - t:.1f} s")
        self.assertEqual(bad, [])

    def test_shape_of_letters(self):
        got, missing = fonts.text("HOA\nI", "Arial", 20)
        self.assertEqual([len(x) for x in got], [1, 2, 2, 1])
        ys = [q[1] for q in got[0][0]["n"]]
        self.assertAlmostEqual(max(ys) - min(ys), 20, places=5)
        self.assertEqual(missing, [])
        self.assertEqual(fonts.text("\u4e2d", "Arial", 20)[1], ["\u4e2d"])
        kerned = fonts.load("Arial")
        self.assertLess(kerned.pair(kerned.cmap[65], kerned.cmap[86]), 0)
        up = fonts.text("OOOOO", "Arial", 10, bend=180)[0]
        mid = [sum(q[1] for q in s[0]["n"]) / len(s[0]["n"]) for s in up]
        self.assertLess(mid[2], mid[0] - 5)


if __name__ == "__main__":
    unittest.main()
