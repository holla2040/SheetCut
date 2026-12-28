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


class TextOnPath(unittest.TestCase):
    font = next((n for n in ("Arial", "Liberation Sans", "DejaVu Sans") if n in fonts.names()), None) or fonts.names()[0]

    def lay(self, pts, closed, **k):
        along = dict(dict(pts=pts, closed=closed, at=0, flip=False, lift=0), **k)
        got, _ = fonts.text("HHH", self.font, 10, align=k.pop("align", "center"), along=along)
        return [d.flatten(s[0]) for s in got], along["over"]

    def test_round_a_circle(self):
        ring = [(50 * math.cos(t / 100 * math.pi), 50 * math.sin(t / 100 * math.pi)) for t in range(200)]
        mid = lambda L: tuple(sum(v) / len(L) for v in zip(*L))
        for pts in (ring, ring[::-1]):                  # either way round
            out, over = self.lay(pts, True, lift=1)
            self.assertFalse(over)
            r = [math.hypot(*p) for s in out for p in s]
            self.assertTrue(50.8 < min(r) and max(r) < 61.8, (min(r), max(r)))
            self.assertAlmostEqual(mid(out[1])[0], 0, delta=0.4)
            self.assertLess(mid(out[1])[1], -50)
            self.assertLess(mid(out[0])[0], mid(out[2])[0])         # reads left to right over the top
            inn, _ = self.lay(pts, True, lift=1, flip=True)
            r = [math.hypot(*p) for s in inn for p in s]
            self.assertTrue(38 < min(r) and max(r) < 49.5, (min(r), max(r)))
            self.assertGreater(mid(inn[1])[1], 35)
            self.assertLess(mid(inn[0])[0], mid(inn[2])[0])

    def test_along_an_open_line(self):
        for pts in ([(0, 0), (100, 0)], [(100, 0), (0, 0)]):
            up, over = self.lay(pts, False, lift=1)
            Y = [y for s in up for _, y in s]
            self.assertFalse(over)
            self.assertAlmostEqual(max(Y), -1, places=3)
            down, _ = self.lay(pts, False, lift=1, flip=True)
            Y = [y for s in down for _, y in s]
            self.assertAlmostEqual(min(Y), 1, delta=0.01)
        self.assertTrue(self.lay([(0, 0), (10, 0)], False)[1])


def pdf_file(content, extra=(), page=b"", objstm=False, trailer=b""):
    """A small PDF: object 1 the catalog, 3 the page, 4 its content; extra = more objects from 5 up."""
    import zlib
    z = zlib.compress(content)
    objs = {1: b"<</Type/Catalog/Pages 2 0 R" + (b"/OCProperties<</OCGs[7 0 R]/D<</OFF[7 0 R]>>>>" if extra else b"") + b">>",
            2: b"<</Type/Pages/Kids[3 0 R]/Count 1/MediaBox[0 0 200 300]>>", 3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R" + page + b">>"}
    out = b"%PDF-1.5\n"
    if objstm:
        head, body = b"", b""
        for k, v in objs.items():
            head += b"%d %d " % (k, len(body))
            body += v + b" "
        s = zlib.compress(head + body)
        out += b"9 0 obj <</Type/ObjStm/N %d/First %d/Filter/FlateDecode/Length %d>>stream\n" % (len(objs), len(head), len(s)) + s + b"\nendstream endobj\n"
    else:
        out += b"".join(b"%d 0 obj " % k + v + b" endobj\n" for k, v in objs.items())
    out += b"4 0 obj <</Filter/FlateDecode/Length %d>>stream\n" % len(z) + z + b"\nendstream endobj\n"
    out += b"".join(b"%d 0 obj " % (5 + i) + v + b" endobj\n" for i, v in enumerate(extra))
    return out + b"trailer <</Root 1 0 R" + trailer + b">>\n%%EOF"


class OtherPrograms(unittest.TestCase):
    box = staticmethod(lambda s: [round(f(v), 3) + 0.0 for f in (min, max) for v in zip(*[q for p in s for q in d.flatten(p, 0.001)])])
    PT = 25.4 / 72

    def pdf(self, *a, **k):
        return d.read("a.pdf", pdf_file(*a, **k).decode("latin1"))

    def test_pdf(self):
        c = b"q 2 0 0 2 10 20 cm 0 0 72 36 re S Q 10 10 m 20 10 20 20 10 20 c s 5 5 m 50 5 l S 0 0 9 9 re W n BT (words) Tj ET"
        for objstm in (False, True):
            got, notes = self.pdf(c, objstm=objstm)
            self.assertEqual(len(got), 3)                       # the clipping box isn't drawn
            self.assertEqual(self.box(got[0]), [round(v * self.PT, 3) for v in (10, -92, 154, -20)])
            self.assertTrue(got[0][0]["closed"] and got[1][0]["closed"] and not got[2][0]["closed"])
            self.assertTrue(any("text" in n for n in notes))
        turned, _ = self.pdf(b"0 0 72 36 re S", page=b"/Rotate 90")
        self.assertEqual(self.box(turned[0]), [0, 0, 12.7, 25.4])

    def test_pdf_forms_and_hidden_layers(self):
        form = b"<</Type/XObject/Subtype/Form/Matrix[1 0 0 1 100 0]/Length 13>>stream\n0 0 10 10 re f\nendstream"
        got, _ = self.pdf(b"/F Do /OC /L BDC 0 0 50 50 re S EMC 0 0 5 5 re S", extra=(form, b"null", b"<</Type/OCG/Name(off)>>"),
                          page=b"/Resources<</XObject<</F 5 0 R>>/Properties<</L 7 0 R>>>>")
        self.assertEqual([self.box(s)[2] for s in got], [round(110 * self.PT, 3), round(5 * self.PT, 3)])

    def test_pdf_changed_after_saving(self):
        """A later copy of an object replaces the first, packed or not."""
        import zlib
        old, body = pdf_file(b"0 0 72 72 re S"), b"3 0 <</Type/Page/Parent 2 0 R/Contents 8 0 R>>"
        new = b"\n8 0 obj <</Length 14>>stream\n0 0 36 36 re S\nendstream endobj\n"
        z = zlib.compress(body)
        pack = b"9 0 obj <</Type/ObjStm/N 1/First 4/Filter/FlateDecode/Length %d>>stream\n" % len(z) + z + b"\nendstream endobj\n"
        for more in (new + b"3 0 obj " + body[4:] + b" endobj\n", new + pack):
            self.assertEqual(self.box(d.read("a.pdf", (old + more).decode("latin1"))[0][0]), [0, -12.7, 12.7, 0])

    def test_pdf_refusals(self):
        for data, why in ((pdf_file(b"BT (a) Tj ET"), "only text"), (pdf_file(b"0 0 1 1 re S", trailer=b"/Encrypt 8 0 R"), "protected"), (b"%PDF-1.4 nothing", "no pages")):
            with self.assertRaisesRegex(d.g.JobError, why):
                d.read("a.pdf", data.decode("latin1"))
        with self.assertRaisesRegex(d.g.JobError, "PDF Compatible"):
            d.read("a.ai", pdf_file(b"BT (This is an Adobe Illustrator File that was saved without PDF Content.) Tj ET").decode("latin1"))

    def test_old_illustrator(self):
        ai = "%!PS-Adobe-3.0\n%%Creator: Adobe Illustrator(TM) 7\n9 9 m 99 99 L S\n%%EndSetup\n0 0 m 72 0 L 72 72 L 0 72 L 0 0 L s\n*u 0 0 m 36 0 l 36 36 l f 5 5 m 9 5 l 9 9 l f *U\n3 3 m 4 4 L n\n%%PageTrailer\n9 9 m 0 0 L S"
        got, _ = d.read("a.ai", ai)
        self.assertEqual([len(s) for s in got], [1, 2])
        self.assertEqual(self.box(got[0]), [0, -25.4, 25.4, 0])
        self.assertTrue(got[0][0]["closed"] and len(got[0][0]["n"]) == 4)

    def test_lightburn(self):
        shape = lambda kind, more="", x="1 0 0 1 0 0", a="": f'<Shape Type="{kind}" CutIndex="0" {a}><XForm>{x}</XForm>{more}</Shape>'
        file = lambda body, m="False": f'<?xml version="1.0" encoding="UTF-8"?><LightBurnProject AppVersion="1.6" MirrorX="{m}" MirrorY="{m}">{body}</LightBurnProject>'
        tri = "<VertList>V0 0c0x1c1x1V10 0c0x1c1x1V10 5c0x10c0y9c1x1</VertList>"
        body = (shape("Rect", x="1 0 0 1 50 40", a='W="20" H="10" Cr="2"') + shape("Ellipse", a='Rx="5" Ry="3"')
                + shape("Group", f'<Children>{shape("Path", tri + "<PrimList>L0 1L1 2B2 0</PrimList>", "2 0 0 2 1 0", """VertID="4" PrimID="7" """)}</Children>', "1 0 0 1 100 0")
                + shape("Path", a='VertID="4" PrimID="7"') + '<Shape Type="Rect" CutIndex="30" W="5" H="5"/>'
                + '<Shape Type="Text" CutIndex="0" Str="x"/><Shape Type="Bitmap" CutIndex="0"/>')
        got, notes = d.read("a.lbrn2", file(body))
        self.assertEqual(len(got), 4)
        self.assertEqual(self.box(got[0]), [40, -45, 60, -35])
        self.assertAlmostEqual(abs(clip.area(d.flatten(got[0][0], 0.001))), 200 - (4 - math.pi) * 4, delta=0.01)
        self.assertAlmostEqual(abs(clip.area(d.flatten(got[1][0], 0.001))), math.pi * 15, delta=0.05)
        self.assertEqual(self.box(got[2])[:1] + self.box(got[2])[2:], [101, 121, 0])       # lists shared by number, moved with the group
        self.assertEqual([got[3][0]["n"][0][:2], got[3][0]["n"][2][4:]], [[0, 0], [10, -9]])
        self.assertEqual(sum("left out" in n for n in notes), 3)
        self.assertEqual(self.box(d.read("a.lbrn2", file(body, "True"))[0][0]), [-60, 35, -40, 45])     # zero in the other corner


if __name__ == "__main__":
    unittest.main()
