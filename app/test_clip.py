"""Tests for the shape arithmetic."""
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip

sq = lambda x, y, w, h=None: [(x, y), (x + w, y), (x + w, y + (h or w)), (x, y + (h or w))]
ring = lambda x, y, r, n=90: [(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
total = lambda ps: sum(clip.area(p) for p in ps)


class Clip(unittest.TestCase):
    def test_squares(self):
        a, b = [sq(0, 0, 10)], [sq(5, 5, 10)]
        for op, want in (("union", 175), ("subtract", 75), ("intersect", 25), ("exclude", 150)):
            self.assertAlmostEqual(total(clip.combine([a, b], op)), want, places=3, msg=op)

    def test_shared_sides_and_repeats(self):
        self.assertEqual([len(p) for p in clip.combine([[sq(0, 0, 10)], [sq(10, 0, 10)]], "union")], [4])
        self.assertAlmostEqual(total(clip.combine([[sq(0, 0, 10)]] * 3, "union")), 100, places=4)
        self.assertEqual(clip.combine([[sq(0, 0, 10)]] * 2, "subtract"), [])
        self.assertAlmostEqual(total(clip.combine([[sq(0, 0, 10)], [sq(2, 0, 4, 5)]], "subtract")), 80, places=3)

    def test_holes(self):
        donut = [ring(0, 0, 10), ring(0, 0, 5)]
        got = clip.combine([donut, [sq(-20, -1, 40, 2)]], "subtract")
        self.assertEqual(len(got), 2)
        self.assertEqual(len(clip.combine([donut, [ring(0, 0, 7)]], "union")), 1)

    def test_random_areas_add_up(self):
        random.seed(4)
        for _ in range(60):
            star = lambda x, y: [(x + math.cos(t * .3) * (r := random.uniform(3, 9)), y + math.sin(t * .3) * r) for t in range(21)]
            a, b = [star(0, 0)], [star(random.uniform(-9, 9), random.uniform(-9, 9))]
            u, i, s, x = (total(clip.combine([a, b], o)) for o in ("union", "intersect", "subtract", "exclude"))
            self.assertAlmostEqual(u + i, total(a) + total(b), delta=0.02)
            self.assertAlmostEqual(s, total(a) - i, delta=0.02)
            self.assertAlmostEqual(x, u - i, delta=0.02)

    def test_offsets(self):
        self.assertAlmostEqual(total(clip.offset([sq(0, 0, 10)], 1, "miter")), 144, places=3)
        self.assertAlmostEqual(total(clip.offset([sq(0, 0, 10)], -1, "miter")), 64, places=3)
        self.assertAlmostEqual(total(clip.offset([sq(0, 0, 10)], 1, "round")), 140 + math.pi, delta=0.03)
        self.assertEqual(clip.offset([sq(0, 0, 10)], -6), [])
        got = clip.offset([sq(0, 0, 20), sq(5, 5, 10)], 1, "miter")             # the hole gets smaller
        self.assertAlmostEqual(total(got), 22 * 22 - 64, places=3)
        bone = clip.combine([[sq(0, 0, 10)], [sq(9, 4.5, 12, 1)], [sq(20, 0, 10)]], "union")
        self.assertEqual(len(clip.offset(bone, -1)), 2)                         # the thin neck disappears

    def test_shrinking_a_wild_shape_stays_inside(self):
        random.seed(8)
        for _ in range(25):
            p = [(math.cos(t * .1) * (r := 20 + random.uniform(-3, 3)), math.sin(t * .1) * r) for t in range(62)]
            for d in (-2, -.3, .3, 2):
                got = clip.offset([p], d)
                self.assertFalse(clip.crossings(got))
                self.assertFalse(clip.crossings(got + [p]) if abs(d) > 1 else [])
                near = min(math.dist(a, b) for a in got[0] for b in p)
                self.assertGreater(near, abs(d) * 0.98 - 0.01)

    def test_crossings(self):
        self.assertEqual(clip.crossings([sq(0, 0, 10), sq(20, 0, 10), sq(2, 2, 3)]), [])
        self.assertEqual({c[:2] for c in clip.crossings([sq(0, 0, 10), sq(20, 0, 10), sq(5, 5, 10)])}, {(0, 2)})
        self.assertTrue(clip.crossings([[(0, 0), (10, 10), (10, 0), (0, 10)]]))
        self.assertEqual(clip.nesting([sq(0, 0, 10), sq(2, 2, 5), sq(3, 3, 1), sq(20, 0, 5)]), [[], [0], [0, 1], []])


if __name__ == "__main__":
    unittest.main()
