"""Tests for .pli binary vector parsing against ALL 84 real OpenToonz .pli files + edge cases."""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

from pyopentoonz import parse_pli, parse_pli_bytes
from pyopentoonz.pli import _read_dyn_int, _read_float_data

OPENTOONZ_STUFF = Path("/home/changjyue/projects/OpenToonz/stuff")
VECTOR_BRUSHES_DIR = OPENTOONZ_STUFF / "library" / "vector brushes"


class TestRealPliFiles(unittest.TestCase):
    def test_all_84_real_pli_files_parse_cleanly(self) -> None:
        pli_files = sorted(OPENTOONZ_STUFF.rglob("*.pli"))
        self.assertEqual(len(pli_files), 84, f"Expected 84 real .pli files, found {len(pli_files)}")

        for pli_path in pli_files:
            with self.subTest(file=str(pli_path.relative_to(OPENTOONZ_STUFF))):
                pli = parse_pli(pli_path)
                self.assertIn(pli.magic, ("PLIM", "MILP"))
                self.assertGreater(len(pli.frames), 0, f"{pli_path.name} had 0 frames")
                total_strokes = sum(len(f.strokes) for f in pli.frames)
                self.assertGreater(total_strokes, 0, f"{pli_path.name} had 0 strokes")
                for frame in pli.frames:
                    for stroke in frame.strokes:
                        self.assertGreater(len(stroke.curves), 0)

    def test_circle_pli_matches_spec_exact(self) -> None:
        circle = parse_pli(VECTOR_BRUSHES_DIR / "circle.pli")
        self.assertEqual(circle.magic, "PLIM")
        self.assertEqual(circle.version, (120, 0))
        self.assertAlmostEqual(circle.autoclose_tolerance, 1.14, places=4)
        self.assertEqual(circle.palette_pages, ["colors"])
        self.assertEqual(len(circle.styles), 1)
        self.assertEqual(circle.styles[0].rgba, (0, 0, 0, 255))

        self.assertEqual(len(circle.frames), 1)
        frame = circle.frames[0]
        self.assertEqual(frame.frame_id, "1")
        self.assertEqual(frame.precision_scale, 16384)
        self.assertAlmostEqual(frame.autoclose_tolerance or 0.0, 1.14, places=4)

        self.assertEqual(len(frame.strokes), 1)
        stroke = frame.strokes[0]
        self.assertTrue(stroke.is_loop)
        self.assertEqual(stroke.style_id, 1)
        self.assertEqual(len(stroke.curves), 8)

        # Verify P0 and Q[0].P2 against spec table
        q0 = stroke.curves[0]
        self.assertAlmostEqual(q0.p0.x, 107.2188, places=3)
        self.assertAlmostEqual(q0.p0.y, 107.2109, places=3)
        self.assertAlmostEqual(q0.p0.thickness, 7.4980, places=3)
        self.assertAlmostEqual(q0.p2.x, 0.0, places=3)
        self.assertAlmostEqual(q0.p2.y, 151.6484, places=3)

        # Verify loop closure (Q[7].P2 == Q[0].P0)
        q7 = stroke.curves[7]
        self.assertAlmostEqual(q7.p2.x, q0.p0.x, places=3)
        self.assertAlmostEqual(q7.p2.y, q0.p0.y, places=3)

        # Verify INTERSECTION_DATA_GOBJ (2 branches: w=0.0 out=True, w=1.0 out=False)
        self.assertEqual(len(frame.intersections), 2)
        self.assertTrue(frame.intersections[0].getting_out)
        self.assertEqual(frame.intersections[0].w, 0.0)
        self.assertFalse(frame.intersections[1].getting_out)
        self.assertEqual(frame.intersections[1].w, 1.0)

    def test_otlogo_pli_matches_spec_exact(self) -> None:
        logo = parse_pli(VECTOR_BRUSHES_DIR / "otlogo.pli")
        self.assertEqual(logo.magic, "PLIM")
        self.assertEqual(logo.version, (120, 0))
        self.assertEqual(len(logo.frames), 1)
        self.assertEqual(len(logo.styles), 6)

        rgbas = {s.rgba for s in logo.styles}
        self.assertIn((229, 44, 137, 255), rgbas)  # magenta
        self.assertIn((116, 180, 27, 255), rgbas)  # green
        self.assertIn((232, 1, 29, 255), rgbas)    # red
        self.assertIn((90, 144, 196, 255), rgbas)  # blue
        self.assertIn((244, 234, 2, 255), rgbas)   # yellow

        frame = logo.frames[0]
        self.assertGreater(len(frame.strokes), 1)
        first = frame.strokes[0]
        self.assertTrue(first.is_loop)
        self.assertEqual(len(first.curves), 11)
        self.assertAlmostEqual(first.curves[0].p0.x, -95.0156, places=3)
        self.assertAlmostEqual(first.curves[0].p0.y, 6.1562, places=3)
        self.assertAlmostEqual(first.curves[-1].p2.x, -95.0156, places=3)
        self.assertAlmostEqual(first.curves[-1].p2.y, 6.1562, places=3)


class TestPliPrimitives(unittest.TestCase):
    def test_sign_magnitude_and_negative_zero_float_data(self) -> None:
        # 16-bit sign-magnitude: 0x8000 => val=0, is_neg=True; dec=32768 => -0.5
        buf = struct.pack("<HH", 0x8000, 32768)
        val, is_neg, off = _read_dyn_int(buf, 0, 2, "<")
        self.assertEqual(val, 0)
        self.assertTrue(is_neg)
        self.assertEqual(off, 2)

        fval, foff = _read_float_data(buf, 0, 2, "<")
        self.assertAlmostEqual(fval, -0.5, places=6)
        self.assertEqual(foff, 4)

    def test_big_endian_milp_minimal_stream(self) -> None:
        # Build a minimal MILP (Big-Endian) v71.0 file with 0 frames + END_CNTRL
        creator = b"IRIX"
        data = bytearray()
        data.extend(b"MILP")
        data.extend(bytes([71, 0]))
        data.extend(struct.pack(">H", len(creator)))
        data.extend(creator)
        data.extend(struct.pack(">I", 0xDEADBEEF))  # ignored fileLength
        data.extend(struct.pack(">H", 0))  # framesNumber
        data.extend(bytes([2, 1, 50]))  # autoclose = +1.50
        data.append(0x00)  # END_CNTRL

        pli = parse_pli_bytes(bytes(data))
        self.assertEqual(pli.magic, "MILP")
        self.assertEqual(pli.endian, ">")
        self.assertEqual(pli.creator, "IRIX")
        self.assertAlmostEqual(pli.autoclose_tolerance, 1.50, places=4)


if __name__ == "__main__":
    unittest.main()
