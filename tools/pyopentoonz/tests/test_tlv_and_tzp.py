"""Tests for .tlv (v14 & v15) binary container + LZO1X-1 + TPixelCM32 + TIFF private tags."""

from __future__ import annotations

import struct
import unittest

from pyopentoonz import (
    compress_lzo1x_pure,
    decompress_lzo1x_pure,
    pack_cm32,
    parse_tlv_bytes,
    parse_tzp_tiff_tags_bytes,
    unpack_cm32,
)
from pyopentoonz.tlv import (
    COMPRESSION_TOONZ1,
    DEFAULT_CM32_PIXEL,
    RASTER_32_CM,
    TIFFTAG_BITSPERSAMPLE,
    TIFFTAG_COMPRESSION,
    TIFFTAG_IMAGELENGTH,
    TIFFTAG_IMAGEWIDTH,
    TIFFTAG_TOONZCOLORNAMES,
    TIFFTAG_TOONZHISTORY,
    TIFFTAG_TOONZPALETTE,
    TIFFTAG_TOONZWINDOW,
)


def _build_tlv_fixture(version: int, frames: list[tuple[int, str, tuple[int, int, int, int], list[int]]]) -> bytes:
    """Build a spec-compliant .tlv v14 or v15 binary buffer with frame + icon tables."""
    lx, ly = 8, 6
    buf = bytearray()
    magic = f"TLV{version}B1a".encode("ascii")
    buf.extend(magic)
    creator = b"pyopentoonz-test".ljust(40, b"\x00")
    buf.extend(creator)
    hdr_pos = len(buf)
    buf.extend(struct.pack("<6i", 16, lx, ly, len(frames), 0, 0))
    buf.extend(b"LZO ")
    assert len(buf) == 76

    frame_entries: list[tuple[int, str, int, int]] = []
    icon_entries: list[tuple[int, str, int, int]] = []

    for fnum, suffix, (sbx0, sby0, sblx, sbly), pixels in frames:
        # Frame chunk
        foff = len(buf)
        ras_lx = max(1, sblx)
        ras_ly = max(1, sbly)
        raw_cm32 = struct.pack(f"<{len(pixels)}I", *pixels)
        lzo_payload = compress_lzo1x_pure(raw_cm32)
        codec_block = struct.pack("<3i", ras_lx, ras_ly, RASTER_32_CM) + lzo_payload
        buf.extend(struct.pack("<5i2d", sbx0, sby0, sblx, sbly, len(codec_block), 120.0, 120.0))
        buf.extend(codec_block)
        frame_entries.append((fnum, suffix, foff, len(buf) - foff))

        # Icon chunk (2x2 dummy)
        ioff = len(buf)
        icon_raw = struct.pack("<4I", DEFAULT_CM32_PIXEL, DEFAULT_CM32_PIXEL, DEFAULT_CM32_PIXEL, DEFAULT_CM32_PIXEL)
        icon_lzo = compress_lzo1x_pure(icon_raw)
        icon_block = struct.pack("<3i", 2, 2, RASTER_32_CM) + icon_lzo
        buf.extend(struct.pack("<3i", 2, 2, len(icon_block)))
        buf.extend(icon_block)
        icon_entries.append((fnum, suffix, ioff, len(buf) - ioff))

    offset_table_pos = len(buf)
    for fnum, suffix, off, length in frame_entries:
        buf.extend(struct.pack("<i", fnum))
        if version >= 15:
            sb = suffix.encode("utf-8")
            buf.extend(struct.pack("<i", len(sb)))
            buf.extend(sb)
        else:
            buf.append(ord(suffix[0]) if suffix else 0)
        buf.extend(struct.pack("<2i", off, length))

    icon_table_pos = len(buf)
    for fnum, suffix, off, length in icon_entries:
        buf.extend(struct.pack("<i", fnum))
        if version >= 15:
            sb = suffix.encode("utf-8")
            buf.extend(struct.pack("<i", len(sb)))
            buf.extend(sb)
        else:
            buf.append(ord(suffix[0]) if suffix else 0)
        buf.extend(struct.pack("<2i", off, length))

    struct.pack_into("<2i", buf, hdr_pos + 16, offset_table_pos, icon_table_pos)
    return bytes(buf)


def _build_tiff_fixture(endian: str) -> bytes:
    """Build a minimal classic TIFF with standard + OpenToonz private tags 34750..34753."""
    bom = b"II" if endian == "<" else b"MM"
    # Payload data placed after header (8) + IFD (2 + 8*12 + 4 = 102) => offset 112
    pal_vals = [3, 0, 256, 0, 8, 8, 8, 16, 8, 0, 128, 32, 0, 0, 0, 0]
    win_vals = [10, 20, 1920, 1080, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    names_bytes = b"color_1\x00color_2\x00"
    hist_bytes = b"| # DATE: 2026-01-01\x00"

    pal_bytes = struct.pack(f"{endian}16H", *pal_vals)
    win_bytes = struct.pack(f"{endian}16H", *win_vals)

    ifd_offset = 8
    entries = [
        (TIFFTAG_IMAGEWIDTH, 4, 1, struct.pack(endian + "I", 640)),
        (TIFFTAG_IMAGELENGTH, 4, 1, struct.pack(endian + "I", 480)),
        (TIFFTAG_BITSPERSAMPLE, 3, 1, struct.pack(endian + "HH", 16, 0)),
        (TIFFTAG_COMPRESSION, 3, 1, struct.pack(endian + "HH", COMPRESSION_TOONZ1, 0)),
        (TIFFTAG_TOONZPALETTE, 3, 16, pal_bytes),
        (TIFFTAG_TOONZCOLORNAMES, 2, len(names_bytes), names_bytes),
        (TIFFTAG_TOONZWINDOW, 3, 16, win_bytes),
        (TIFFTAG_TOONZHISTORY, 2, len(hist_bytes), hist_bytes),
    ]

    out = bytearray()
    out.extend(bom)
    out.extend(struct.pack(endian + "HI", 42, ifd_offset))
    out.extend(struct.pack(endian + "H", len(entries)))

    data_offset = ifd_offset + 2 + len(entries) * 12 + 4
    extra = bytearray()
    for tag_id, ftype, count, raw in entries:
        if len(raw) <= 4:
            val_field = raw.ljust(4, b"\x00")
        else:
            val_field = struct.pack(endian + "I", data_offset + len(extra))
            extra.extend(raw)
        out.extend(struct.pack(endian + "HHI", tag_id, ftype, count))
        out.extend(val_field)

    out.extend(struct.pack(endian + "I", 0))  # next IFD = 0
    out.extend(extra)
    return bytes(out)


class TestLzoAndTlv(unittest.TestCase):
    def test_pure_lzo1x_roundtrip_patterns(self) -> None:
        samples = [
            b"",
            b"A",
            b"ABCD",
            b"Hello OpenToonz!" * 50,
            bytes(range(256)) * 4 + b"\x00\x00\x00\xff" * 200 + b"XYZ",
        ]
        for s in samples:
            comp = compress_lzo1x_pure(s)
            decomp = decompress_lzo1x_pure(comp, len(s))
            self.assertEqual(decomp, s)

    def test_tlv_v14_and_v15_cm32_roundtrip(self) -> None:
        p_ink = pack_cm32(ink=5, paint=0, tone=0)
        p_aa = pack_cm32(ink=5, paint=12, tone=128)
        p_paint = pack_cm32(ink=0, paint=12, tone=255)
        p_bg = pack_cm32(ink=0, paint=0, tone=255)
        self.assertEqual(unpack_cm32(p_aa), (5, 12, 128))

        # 2x2 savebox at (1, 1) + an empty savebox frame
        sb_pixels = [p_ink, p_aa, p_paint, p_bg]
        v14_bytes = _build_tlv_fixture(
            14,
            [
                (1, "", (1, 1, 2, 2), sb_pixels),
                (2, "a", (0, 0, 0, 0), [DEFAULT_CM32_PIXEL]),
            ],
        )
        tlv14 = parse_tlv_bytes(v14_bytes, decode_frames=True, decode_icons=True)
        self.assertEqual(tlv14.version, 14)
        self.assertEqual(tlv14.creator, "pyopentoonz-test")
        self.assertEqual(tlv14.size, (8, 6))
        self.assertEqual(tlv14.codec, "LZO ")
        self.assertEqual([f.frame_id for f in tlv14.frame_table], ["1", "2a"])

        f1 = tlv14.frames["1"]
        self.assertEqual(f1.savebox, (1, 1, 2, 2))
        self.assertEqual(f1.dpi, (120.0, 120.0))
        self.assertEqual(f1.unpack_pixels(), [(5, 0, 0), (5, 12, 128), (0, 12, 255), (0, 0, 255)])

        canvas = f1.reconstruct_canvas(8, 6)
        self.assertEqual(len(canvas), 48)
        self.assertEqual(canvas[0], DEFAULT_CM32_PIXEL)
        self.assertEqual(canvas[1 * 8 + 1], p_ink)
        self.assertEqual(canvas[1 * 8 + 2], p_aa)
        self.assertEqual(canvas[2 * 8 + 1], p_paint)

        # Empty savebox frame reconstructs to pure background
        f2 = tlv14.frames["2a"]
        self.assertTrue(all(px == DEFAULT_CM32_PIXEL for px in f2.reconstruct_canvas(8, 6)))
        self.assertIn("1", tlv14.icons)

        # v15 with multi-char UTF-8 suffix
        v15_bytes = _build_tlv_fixture(15, [(1, "原画", (0, 0, 2, 2), sb_pixels)])
        tlv15 = parse_tlv_bytes(v15_bytes, decode_frames=True)
        self.assertEqual(tlv15.version, 15)
        self.assertIn("1原画", tlv15.frames)
        self.assertEqual(tlv15.frames["1原画"].unpack_pixels()[1], (5, 12, 128))


class TestTzpTiffTags(unittest.TestCase):
    def test_little_and_big_endian_tiff_private_tags(self) -> None:
        for endian in ("<", ">"):
            with self.subTest(endian=endian):
                raw = _build_tiff_fixture(endian)
                info = parse_tzp_tiff_tags_bytes(raw)
                self.assertEqual(info.endian, endian)
                self.assertEqual((info.width, info.height), (640, 480))
                self.assertEqual(info.bits_per_sample, 16)
                self.assertTrue(info.is_toonz1_compressed)
                self.assertEqual(info.n_colors, 128)
                self.assertEqual(info.n_pencils, 32)
                self.assertEqual(info.savebox_origin, (10, 20))
                self.assertEqual(info.canvas_size, (1920, 1080))
                self.assertIn("color_1", info.toonz_color_names)
                self.assertIn("2026-01-01", info.toonz_history)


if __name__ == "__main__":
    unittest.main()
