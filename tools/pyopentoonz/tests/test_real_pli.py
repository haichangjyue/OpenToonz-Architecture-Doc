"""Tests for .pli binary vector parsing against ALL 84 real OpenToonz .pli files + edge cases."""

from __future__ import annotations

import os
import struct
import unittest
from pathlib import Path
from typing import Optional

from pyopentoonz import parse_pli, parse_pli_bytes
from pyopentoonz.pli import (
    COLOR_NGOBJ,
    END_CNTRL,
    GROUP_GOBJ,
    GROUP_PALETTE,
    IMAGE_BEGIN_GOBJ,
    IMAGE_GOBJ,
    SET_DATA_8_CNTRL,
    SP_BYTE,
    SP_INT,
    SP_STRING,
    STYLE_NGOBJ,
    THICK_QUADRATIC_CHAIN_GOBJ,
    _read_dyn_int,
    _read_float_data,
)


def _get_opentoonz_stuff_dir() -> Optional[Path]:
    stuff = os.environ.get("OPENTOONZ_STUFF_DIR")
    if stuff:
        return Path(stuff)
    repo = os.environ.get("OPENTOONZ_REPO")
    if repo:
        return Path(os.path.join(repo, "stuff"))
    return None


OPENTOONZ_STUFF = _get_opentoonz_stuff_dir()
HAS_OPENTOONZ_STUFF = OPENTOONZ_STUFF is not None and OPENTOONZ_STUFF.is_dir()


@unittest.skipUnless(
    HAS_OPENTOONZ_STUFF,
    "Set OPENTOONZ_STUFF_DIR to run real OpenToonz asset tests",
)
class TestRealPliFiles(unittest.TestCase):
    def test_all_84_real_pli_files_parse_cleanly(self) -> None:
        assert OPENTOONZ_STUFF is not None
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
        assert OPENTOONZ_STUFF is not None
        vector_brushes_dir = OPENTOONZ_STUFF / "library" / "vector brushes"
        circle = parse_pli(vector_brushes_dir / "circle.pli")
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
        assert OPENTOONZ_STUFF is not None
        vector_brushes_dir = OPENTOONZ_STUFF / "library" / "vector brushes"
        logo = parse_pli(vector_brushes_dir / "otlogo.pli")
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

    def test_refimage_animated_palette_shared_stroke_and_image_begin_reset(self) -> None:
        def _pack_tag(tag_type: int, payload: bytes) -> bytes:
            n = len(payload)
            if n == 0:
                return bytes([tag_type])
            if n < 256:
                return bytes([(1 << 6) | tag_type, n]) + payload
            return bytes([(2 << 6) | tag_type]) + struct.pack("<H", n) + payload

        def _sp_string(s: str) -> bytes:
            b = s.encode("latin1")
            return bytes([SP_STRING]) + struct.pack("<H", len(b)) + b

        def _sp_solid_params(name: str, r: int, g: int, b: int, a: int) -> bytes:
            # name(SP_STRING), tag_id=3(SP_INT as FloatData 2B+2B), rgba(4x SP_BYTE)
            return (
                _sp_string(name)
                + bytes([SP_INT])
                + struct.pack("<HH", 3, 0)
                + bytes([SP_BYTE, r, SP_BYTE, g, SP_BYTE, b, SP_BYTE, a])
            )

        data = bytearray()
        data.extend(b"PLIM")
        data.extend(bytes([120, 0]))
        data.extend(struct.pack("<H", 0))  # creator len
        data.extend(struct.pack("<I", 0))  # fileLength
        data.extend(struct.pack("<H", 2))  # framesNumber
        data.extend(bytes([2, 1, 14]))  # autoclose

        # Palette tags: refimage, page names, base style 1, animated frame 5 marker, override style 1
        off_ref = len(data)
        data.extend(_pack_tag(STYLE_NGOBJ, struct.pack("<HH", 0, 0) + _sp_string("refimage+extras/ref.png")))
        off_pages = len(data)
        data.extend(_pack_tag(STYLE_NGOBJ, struct.pack("<HH", 0, 0) + _sp_string("colors")))
        off_s1 = len(data)
        data.extend(_pack_tag(STYLE_NGOBJ, struct.pack("<HH", 1, 0) + _sp_solid_params("ink", 10, 20, 30, 255)))
        off_anim_marker = len(data)
        data.extend(_pack_tag(STYLE_NGOBJ, struct.pack("<HH", 5, 0)))
        off_anim_override = len(data)
        data.extend(_pack_tag(STYLE_NGOBJ, struct.pack("<HH", 1, 0) + _sp_solid_params("ink", 200, 10, 10, 255)))

        data.extend(
            _pack_tag(
                GROUP_GOBJ,
                bytes([GROUP_PALETTE])
                + struct.pack("<5H", off_ref, off_pages, off_s1, off_anim_marker, off_anim_override),
            )
        )

        # Shared stroke + two COLOR_NGOBJs; switch to 8-bit before IMAGE_BEGIN_GOBJ to verify dyn_w reset to 2
        data.extend(_pack_tag(SET_DATA_8_CNTRL, b""))
        data.extend(_pack_tag(IMAGE_BEGIN_GOBJ, struct.pack("<HB", 1, 0)))
        # Now dyn_w must be 2! Write stroke + color 1 + color 2 using 16-bit dyn ints
        off_stroke = len(data)
        # max_thick=10, x0=0, y0=0, w0=128, 1 quad: dx1=128, dy1=0, w1=128, dx2=128, dy2=0, w2=128
        stroke_payload = struct.pack("<BHHBHHBHHB", 10, 0, 0, 128, 128, 0, 128, 128, 0, 128)
        data.extend(_pack_tag(THICK_QUADRATIC_CHAIN_GOBJ, stroke_payload))

        off_c1 = len(data)
        data.extend(_pack_tag(COLOR_NGOBJ, bytes([0, 0]) + struct.pack("<H", 1)))
        off_c2 = len(data)
        data.extend(_pack_tag(COLOR_NGOBJ, bytes([0, 0]) + struct.pack("<H", 2)))

        # Frame 1 uses color 1 + shared stroke; Frame 2 uses color 2 + same shared stroke offset
        data.extend(_pack_tag(IMAGE_GOBJ, struct.pack("<HBHH", 1, 0, off_c1, off_stroke)))
        data.extend(_pack_tag(IMAGE_GOBJ, struct.pack("<HBHH", 2, 0, off_c2, off_stroke)))
        data.extend(_pack_tag(END_CNTRL, b""))

        pli = parse_pli_bytes(bytes(data))
        self.assertEqual(pli.ref_images, ["+extras/ref.png"])
        self.assertEqual(pli.palette_pages, ["colors"])
        self.assertEqual(len(pli.styles), 1)
        self.assertEqual(pli.styles[0].rgba, (10, 20, 30, 255))
        self.assertEqual(len(pli.animated_style_tags), 2)
        self.assertEqual(pli.animated_style_tags[0].style_id, 5)
        self.assertEqual(pli.animated_style_tags[1].rgba, (200, 10, 10, 255))

        self.assertEqual(len(pli.frames), 2)
        self.assertEqual(pli.frames[0].strokes[0].style_id, 1)
        self.assertEqual(pli.frames[1].strokes[0].style_id, 2)
        self.assertIsNot(pli.frames[0].strokes[0], pli.frames[1].strokes[0])


if __name__ == "__main__":
    unittest.main()
