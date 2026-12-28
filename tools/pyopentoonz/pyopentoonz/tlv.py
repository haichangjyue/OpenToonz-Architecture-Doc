"""Binary parser for OpenToonz .tlv (TZL) multi-frame colormap levels and
.tzp / .tzu / .plt private TIFF tags (34750..34753).

Includes a pure-Python LZO1X-1 decompressor (and minimal LZO1X-1 compressor)
so .tlv decompression works out-of-the-box with zero C dependencies, while
automatically using python-lzo if installed.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

# TRasterCodecLZO raster type enum (tcodec.cpp)
RASTER_32_RGBM = 0
RASTER_64_RGBM = 1
RASTER_32_CM = 2
RASTER_GR8 = 3
RASTER_GR16 = 4
RASTER_UNKNOWN = 5

# Default empty TPixelCM32 value: ink=0, paint=0, tone=255
DEFAULT_CM32_PIXEL = 0x000000FF

# OpenToonz private TIFF tags (toonztags.h)
TIFFTAG_TOONZPALETTE = 34750
TIFFTAG_TOONZCOLORNAMES = 34751
TIFFTAG_TOONZWINDOW = 34752
TIFFTAG_TOONZHISTORY = 34753

# Standard TIFF tags
TIFFTAG_IMAGEWIDTH = 256
TIFFTAG_IMAGELENGTH = 257
TIFFTAG_BITSPERSAMPLE = 258
TIFFTAG_COMPRESSION = 259
COMPRESSION_TOONZ1 = 32881


class TlvError(ValueError):
    """Raised when a .tlv or .tzp/.tzu/.plt binary file is invalid."""


def _copy_match(out: bytearray, m_pos: int, length: int) -> None:
    """Copy `length` bytes from `m_pos` inside `out`, safely handling overlap."""
    if m_pos < 0 or m_pos >= len(out):
        raise TlvError(f"LZO1X invalid match offset {m_pos} (out_len={len(out)})")
    dist = len(out) - m_pos
    if dist >= length:
        out.extend(out[m_pos : m_pos + length])
    else:
        for _ in range(length):
            out.append(out[m_pos])
            m_pos += 1


def decompress_lzo1x_pure(src: bytes, expected_size: Optional[int] = None) -> bytes:
    """Pure-Python Raw LZO1X-1 decompressor (compatible with lzo1x_decompress_safe)."""
    n = len(src)
    if n == 0:
        return b""

    out = bytearray()
    ip = 0
    state = "top"
    t = 0

    if src[0] > 17:
        t = src[0] - 17
        ip = 1
        if t < 4:
            state = "match_next"
        else:
            if ip + t > n:
                raise TlvError("LZO1X truncated initial literal run")
            out.extend(src[ip : ip + t])
            ip += t
            state = "first_literal_run"

    while True:
        if state == "top":
            if ip >= n:
                raise TlvError("LZO1X unexpected EOF before EOF marker")
            t = src[ip]
            ip += 1
            if t >= 16:
                state = "match"
                continue
            if t == 0:
                while ip < n and src[ip] == 0:
                    t += 255
                    ip += 1
                if ip >= n:
                    raise TlvError("LZO1X truncated literal length")
                t += 15 + src[ip]
                ip += 1
            lit_len = t + 3
            if ip + lit_len > n:
                raise TlvError("LZO1X truncated literal run")
            out.extend(src[ip : ip + lit_len])
            ip += lit_len
            state = "first_literal_run"

        if state == "first_literal_run":
            if ip >= n:
                raise TlvError("LZO1X unexpected EOF after literal run")
            t = src[ip]
            ip += 1
            if t >= 16:
                state = "match"
            else:
                if ip >= n:
                    raise TlvError("LZO1X truncated M1 match")
                m_pos = len(out) - (1 + 0x0800) - (t >> 2) - (src[ip] << 2)
                ip += 1
                _copy_match(out, m_pos, 3)
                state = "match_done"

        if state == "match":
            if t >= 64:
                # M2 match
                if ip >= n:
                    raise TlvError("LZO1X truncated M2 match")
                m_pos = len(out) - 1 - ((t >> 2) & 7) - (src[ip] << 3)
                ip += 1
                m_len = (t >> 5) + 1
                _copy_match(out, m_pos, m_len)
            elif t >= 32:
                # M3 match
                t &= 31
                if t == 0:
                    while ip < n and src[ip] == 0:
                        t += 255
                        ip += 1
                    if ip >= n:
                        raise TlvError("LZO1X truncated M3 length")
                    t += 31 + src[ip]
                    ip += 1
                if ip + 2 > n:
                    raise TlvError("LZO1X truncated M3 offset")
                m_pos = len(out) - 1 - ((src[ip] >> 2) + (src[ip + 1] << 6))
                ip += 2
                _copy_match(out, m_pos, t + 2)
            elif t >= 16:
                # M4 match or EOF marker
                m_pos = len(out) - ((t & 8) << 11)
                t &= 7
                if t == 0:
                    while ip < n and src[ip] == 0:
                        t += 255
                        ip += 1
                    if ip >= n:
                        raise TlvError("LZO1X truncated M4 length")
                    t += 7 + src[ip]
                    ip += 1
                if ip + 2 > n:
                    raise TlvError("LZO1X truncated M4 offset")
                m_pos -= (src[ip] >> 2) + (src[ip + 1] << 6)
                ip += 2
                if m_pos == len(out):
                    # End of stream marker (0x11 0x00 0x00)
                    result = bytes(out)
                    if expected_size is not None and len(result) != expected_size:
                        raise TlvError(
                            f"LZO1X output size mismatch: got {len(result)}, expected {expected_size}"
                        )
                    return result
                m_pos -= 0x4000
                _copy_match(out, m_pos, t + 2)
            else:
                # M1 match
                if ip >= n:
                    raise TlvError("LZO1X truncated M1 match")
                m_pos = len(out) - 1 - (t >> 2) - (src[ip] << 2)
                ip += 1
                _copy_match(out, m_pos, 2)
            state = "match_done"

        if state == "match_done":
            t = src[ip - 2] & 3
            if t == 0:
                state = "top"
                continue
            state = "match_next"

        if state == "match_next":
            if ip + t + 1 > n:
                raise TlvError("LZO1X truncated match_next literals")
            out.extend(src[ip : ip + t])
            ip += t
            t = src[ip]
            ip += 1
            state = "match"


def decompress_lzo1x(src: bytes, expected_size: Optional[int] = None) -> bytes:
    """Decompress Raw LZO1X-1 payload using python-lzo if available, else pure Python."""
    if expected_size is not None:
        try:
            import lzo  # type: ignore[import-not-found]

            return lzo.decompress(src, False, expected_size)
        except ImportError:
            pass
    return decompress_lzo1x_pure(src, expected_size)


def compress_lzo1x_pure(data: bytes) -> bytes:
    """Minimal spec-compliant pure-Python LZO1X-1 compressor (supports RLE/matches + literals).

    Produces valid Raw LZO1X-1 streams decompressible by both official lzo1x_decompress_safe
    and decompress_lzo1x_pure().
    """
    out = bytearray()
    n = len(data)
    if n == 0:
        out.extend(b"\x11\x00\x00")
        return bytes(out)

    def _emit_literals(lit: bytes, is_first: bool) -> None:
        length = len(lit)
        if length == 0:
            return
        if is_first and length <= 238:
            out.append(length + 17)
            out.extend(lit)
            return
        if length <= 18:
            out.append(length - 3)
        else:
            rem = length - 18
            out.append(0)
            while rem > 255:
                out.append(0)
                rem -= 255
            out.append(rem)
        out.extend(lit)

    # Simple greedy hash-based compressor for repeating patterns + literal runs
    ip = 0
    lit_start = 0
    first_chunk = True
    seen: dict[bytes, int] = {}

    while ip < n:
        match_pos = -1
        match_len = 0
        if ip + 4 <= n:
            key = data[ip : ip + 4]
            prev = seen.get(key)
            seen[key] = ip
            if prev is not None:
                dist = ip - prev
                if 1 <= dist <= 16384:
                    ml = 4
                    while ip + ml < n and data[prev + ml] == data[ip + ml] and ml < 264:
                        ml += 1
                    match_pos = prev
                    match_len = ml

        if match_len >= 4 and (ip - lit_start == 0 or ip - lit_start >= 4):
            if ip > lit_start:
                _emit_literals(data[lit_start:ip], first_chunk)
                first_chunk = False
            dist = ip - match_pos
            # Encode as M3 match (dist in 1..16384, length >= 3)
            m_len = match_len - 2
            if m_len <= 31:
                out.append(32 | m_len)
            else:
                out.append(32)
                rem = m_len - 31
                while rem > 255:
                    out.append(0)
                    rem -= 255
                out.append(rem)
            d_enc = dist - 1
            out.append((d_enc & 0x3F) << 2)
            out.append(d_enc >> 6)
            ip += match_len
            lit_start = ip
            first_chunk = False
        else:
            ip += 1

    if lit_start < n:
        rem_lit = data[lit_start:n]
        if first_chunk or len(rem_lit) >= 4:
            _emit_literals(rem_lit, first_chunk)
        else:
            # Remaining 1..3 bytes after a match: patch previous match's trailing-lit bits (ip-2 & 3)
            # Only safe if previous token was an M3 match whose second-to-last byte has low 2 bits == 0
            out[-2] |= len(rem_lit)
            out.extend(rem_lit)

    # EOF marker: M4 with m_pos == out_len -> 0x11 0x00 0x00
    out.extend(b"\x11\x00\x00")
    return bytes(out)


def unpack_cm32(pixel: int) -> tuple[int, int, int]:
    """Unpack a 32-bit TPixelCM32 integer into (ink, paint, tone)."""
    ink = (pixel >> 20) & 0xFFF
    paint = (pixel >> 8) & 0xFFF
    tone = pixel & 0xFF
    return (ink, paint, tone)


def pack_cm32(ink: int, paint: int, tone: int) -> int:
    """Pack (ink, paint, tone) into a 32-bit TPixelCM32 integer."""
    return ((ink & 0xFFF) << 20) | ((paint & 0xFFF) << 8) | (tone & 0xFF)


@dataclass
class TlvFrameInfo:
    frame_number: int
    suffix: str
    offset: int
    length: int
    icon_offset: Optional[int] = None
    icon_length: Optional[int] = None

    @property
    def frame_id(self) -> str:
        return f"{self.frame_number}{self.suffix}"


@dataclass
class TlvFrame:
    frame_number: int
    suffix: str
    savebox: tuple[int, int, int, int]  # (sbx0, sby0, sblx, sbly)
    dpi: tuple[float, float]
    ras_size: tuple[int, int]
    ras_type: int
    raw_cm32: bytes  # Bottom-to-top little-endian uint32 pixels of savebox

    @property
    def frame_id(self) -> str:
        return f"{self.frame_number}{self.suffix}"

    def unpack_pixels(self) -> list[tuple[int, int, int]]:
        """Unpack savebox CM32 bytes into a list of (ink, paint, tone) tuples."""
        count = len(self.raw_cm32) // 4
        vals = struct.unpack(f"<{count}I", self.raw_cm32)
        return [unpack_cm32(v) for v in vals]

    def reconstruct_canvas(self, canvas_lx: int, canvas_ly: int) -> list[int]:
        """Reconstruct full (canvas_lx * canvas_ly) uint32 CM32 canvas (bottom-to-top)."""
        canvas = [DEFAULT_CM32_PIXEL] * (canvas_lx * canvas_ly)
        sbx0, sby0, sblx, sbly = self.savebox
        if sblx <= 0 or sbly <= 0:
            return canvas
        sb_vals = struct.unpack(f"<{sblx * sbly}I", self.raw_cm32[: sblx * sbly * 4])
        for row in range(sbly):
            dst_y = sby0 + row
            if 0 <= dst_y < canvas_ly:
                dst_start = dst_y * canvas_lx + sbx0
                src_start = row * sblx
                copy_w = min(sblx, canvas_lx - sbx0)
                if copy_w > 0:
                    canvas[dst_start : dst_start + copy_w] = sb_vals[src_start : src_start + copy_w]
        return canvas


@dataclass
class TlvIcon:
    frame_number: int
    suffix: str
    size: tuple[int, int]
    ras_type: int
    raw_bytes: bytes


@dataclass
class TlvFile:
    magic: str
    version: int
    creator: str
    size: tuple[int, int]  # (lx, ly)
    frame_count: int
    codec: str
    offset_table_pos: int
    icon_offset_table_pos: int
    frame_table: list[TlvFrameInfo] = field(default_factory=list)
    frames: dict[str, TlvFrame] = field(default_factory=dict)
    icons: dict[str, TlvIcon] = field(default_factory=dict)


def _raster_bpp(ras_type: int) -> int:
    """Return bytes-per-pixel for a TRasterCodecLZO raster type enum."""
    return {
        RASTER_32_RGBM: 4,
        RASTER_64_RGBM: 8,
        RASTER_32_CM: 4,
        RASTER_GR8: 1,
        RASTER_GR16: 2,
    }.get(ras_type, 4)


def parse_tlv_bytes(data: bytes, decode_frames: bool = True, decode_icons: bool = False) -> TlvFile:
    """Parse an OpenToonz .tlv (TZL v10..v15) container from raw bytes."""
    if len(data) < 28:
        raise TlvError("File too small to be a valid .tlv file")

    magic_bytes = data[:8]
    if magic_bytes[:3] != b"TLV" or not magic_bytes[3:5].isdigit():
        raise TlvError(f"Invalid .tlv magic: {magic_bytes!r}")

    magic = magic_bytes.decode("ascii", errors="replace")
    version = int(magic_bytes[3:5])
    if not (10 <= version <= 15):
        raise TlvError(f"Unsupported .tlv version: {version}")

    pos = 8
    creator = ""
    if version >= 14:
        if len(data) < 76:
            raise TlvError("Truncated .tlv v14+ header")
        creator = data[pos : pos + 40].split(b"\x00", 1)[0].decode("latin1", errors="replace")
        pos += 40

    _hdr_size, lx, ly, frame_count = struct.unpack_from("<4i", data, pos)
    pos += 16

    offset_table_pos = 0
    icon_offset_table_pos = 0
    if version > 10:
        offset_table_pos, icon_offset_table_pos = struct.unpack_from("<2i", data, pos)
        pos += 8

    codec = data[pos : pos + 4].decode("ascii", errors="replace")
    pos += 4

    tlv = TlvFile(
        magic=magic,
        version=version,
        creator=creator,
        size=(lx, ly),
        frame_count=frame_count,
        codec=codec,
        offset_table_pos=offset_table_pos,
        icon_offset_table_pos=icon_offset_table_pos,
    )

    # Parse Frame Offset Table (v11+)
    if version > 10 and offset_table_pos > 0:
        tpos = offset_table_pos
        for _ in range(frame_count):
            fnum = struct.unpack_from("<i", data, tpos)[0]
            tpos += 4
            if version >= 15:
                slen = struct.unpack_from("<i", data, tpos)[0]
                tpos += 4
                suffix = data[tpos : tpos + slen].decode("utf-8", errors="replace")
                tpos += slen
            else:
                ch = data[tpos]
                tpos += 1
                suffix = "" if ch == 0 else chr(ch)
            offs = struct.unpack_from("<i", data, tpos)[0]
            tpos += 4
            length = 0
            if version >= 12:
                length = struct.unpack_from("<i", data, tpos)[0]
                tpos += 4
            tlv.frame_table.append(
                TlvFrameInfo(frame_number=fnum, suffix=suffix, offset=offs, length=length)
            )

        # Derive lengths for v11 if needed
        if version == 11 and tlv.frame_table:
            for i, info in enumerate(tlv.frame_table):
                nxt = tlv.frame_table[i + 1].offset if i + 1 < len(tlv.frame_table) else offset_table_pos
                info.length = max(0, nxt - info.offset)

        # Parse Icon Offset Table (v13+)
        if version >= 13 and icon_offset_table_pos > 0:
            ipos = icon_offset_table_pos
            icon_map: dict[tuple[int, str], tuple[int, int]] = {}
            for _ in range(frame_count):
                if ipos + 4 > len(data):
                    break
                fnum = struct.unpack_from("<i", data, ipos)[0]
                ipos += 4
                if version >= 15:
                    slen = struct.unpack_from("<i", data, ipos)[0]
                    ipos += 4
                    suffix = data[ipos : ipos + slen].decode("utf-8", errors="replace")
                    ipos += slen
                else:
                    ch = data[ipos]
                    ipos += 1
                    suffix = "" if ch == 0 else chr(ch)
                ioffs, ilen = struct.unpack_from("<2i", data, ipos)
                ipos += 8
                icon_map[(fnum, suffix)] = (ioffs, ilen)
            for info in tlv.frame_table:
                if (info.frame_number, info.suffix) in icon_map:
                    info.icon_offset, info.icon_length = icon_map[(info.frame_number, info.suffix)]
    else:
        # Sequential mode fallback (v10 or missing offset table)
        cur = pos
        for idx in range(frame_count):
            if cur + 36 > len(data):
                break
            _sbx0, _sby0, _sblx, _sbly, buff_size = struct.unpack_from("<5i", data, cur)
            chunk_len = 36 + buff_size
            tlv.frame_table.append(
                TlvFrameInfo(frame_number=idx + 1, suffix="", offset=cur, length=chunk_len)
            )
            cur += chunk_len

    if decode_frames:
        for info in tlv.frame_table:
            fpos = info.offset
            if fpos + 36 > len(data):
                raise TlvError(f"Truncated frame chunk for frame {info.frame_id} at offset {fpos}")
            sbx0, sby0, sblx, sbly, buff_size, xdpi, ydpi = struct.unpack_from("<5i2d", data, fpos)
            buf = data[fpos + 36 : fpos + 36 + buff_size]
            if len(buf) < 12:
                raise TlvError(f"Truncated TRasterCodecLZO header for frame {info.frame_id}")
            ras_lx, ras_ly, ras_type = struct.unpack_from("<3i", buf, 0)
            bpp = _raster_bpp(ras_type)
            expected = ras_lx * ras_ly * bpp
            raw_cm32 = decompress_lzo1x(buf[12:], expected)
            tlv.frames[info.frame_id] = TlvFrame(
                frame_number=info.frame_number,
                suffix=info.suffix,
                savebox=(sbx0, sby0, sblx, sbly),
                dpi=(xdpi, ydpi),
                ras_size=(ras_lx, ras_ly),
                ras_type=ras_type,
                raw_cm32=raw_cm32,
            )

    if decode_icons:
        for info in tlv.frame_table:
            if info.icon_offset is None:
                continue
            ipos = info.icon_offset
            if ipos + 12 > len(data):
                continue
            icon_lx, icon_ly, buff_size = struct.unpack_from("<3i", data, ipos)
            buf = data[ipos + 12 : ipos + 12 + buff_size]
            if len(buf) < 12:
                continue
            ras_lx, ras_ly, ras_type = struct.unpack_from("<3i", buf, 0)
            bpp = _raster_bpp(ras_type)
            raw_icon = decompress_lzo1x(buf[12:], ras_lx * ras_ly * bpp)
            tlv.icons[info.frame_id] = TlvIcon(
                frame_number=info.frame_number,
                suffix=info.suffix,
                size=(icon_lx, icon_ly),
                ras_type=ras_type,
                raw_bytes=raw_icon,
            )

    return tlv


def parse_tlv(
    path: Union[str, Path], decode_frames: bool = True, decode_icons: bool = False
) -> TlvFile:
    """Parse an OpenToonz .tlv file from disk."""
    return parse_tlv_bytes(Path(path).read_bytes(), decode_frames=decode_frames, decode_icons=decode_icons)


# ---------------------------------------------------------------------------
# .tzp / .tzu / .plt Private TIFF Tag Reader (34750..34753)
# ---------------------------------------------------------------------------

_TIFF_TYPE_SIZES = {
    1: 1,  # BYTE
    2: 1,  # ASCII
    3: 2,  # SHORT
    4: 4,  # LONG
    5: 8,  # RATIONAL
    6: 1,  # SBYTE
    7: 1,  # UNDEFINED
    8: 2,  # SSHORT
    9: 4,  # SLONG
    10: 8,  # SRATIONAL
    11: 4,  # FLOAT
    12: 8,  # DOUBLE
}


@dataclass
class TzpTiffInfo:
    """Parsed standard & OpenToonz private TIFF tags (34750..34753) for .tzp/.tzu/.plt."""

    endian: str  # "<" or ">"
    width: int = 0
    height: int = 0
    bits_per_sample: int = 0
    compression: int = 0
    toonz_palette_raw: list[int] = field(default_factory=list)  # Tag 34750 (16 uint16)
    toonz_color_names: str = ""  # Tag 34751 (ASCII)
    toonz_window_raw: list[int] = field(default_factory=list)  # Tag 34752 (16 uint16)
    toonz_history: str = ""  # Tag 34753 (ASCII)

    @property
    def n_colors(self) -> int:
        return self.toonz_palette_raw[10] if len(self.toonz_palette_raw) > 10 else 0

    @property
    def n_pencils(self) -> int:
        return self.toonz_palette_raw[11] if len(self.toonz_palette_raw) > 11 else 0

    @property
    def savebox_origin(self) -> tuple[int, int]:
        if len(self.toonz_window_raw) >= 2:
            return (self.toonz_window_raw[0], self.toonz_window_raw[1])
        return (0, 0)

    @property
    def canvas_size(self) -> tuple[int, int]:
        if len(self.toonz_window_raw) >= 4:
            return (self.toonz_window_raw[2], self.toonz_window_raw[3])
        return (self.width, self.height)

    @property
    def is_toonz1_compressed(self) -> bool:
        return self.compression == COMPRESSION_TOONZ1


def parse_tzp_tiff_tags_bytes(data: bytes) -> TzpTiffInfo:
    """Read classic TIFF IFD0 standard + OpenToonz private tags (34750..34753)."""
    if len(data) < 8:
        raise TlvError("File too small to be a TIFF (.tzp/.tzu/.plt)")

    bom = data[:2]
    if bom == b"II":
        e = "<"
    elif bom == b"MM":
        e = ">"
    else:
        raise TlvError(f"Invalid TIFF byte order mark: {bom!r}")

    magic = struct.unpack_from(e + "H", data, 2)[0]
    if magic != 42:
        raise TlvError(f"Invalid TIFF magic number: {magic} (expected 42)")

    ifd_offset = struct.unpack_from(e + "I", data, 4)[0]
    if ifd_offset + 2 > len(data):
        raise TlvError(f"Invalid TIFF IFD offset: {ifd_offset}")

    num_entries = struct.unpack_from(e + "H", data, ifd_offset)[0]
    info = TzpTiffInfo(endian=e)
    pos = ifd_offset + 2

    for _ in range(num_entries):
        if pos + 12 > len(data):
            break
        tag_id, field_type, count = struct.unpack_from(e + "HHI", data, pos)
        val_or_off_bytes = data[pos + 8 : pos + 12]
        pos += 12

        unit_size = _TIFF_TYPE_SIZES.get(field_type, 1)
        total_bytes = unit_size * count
        if total_bytes <= 4:
            raw = val_or_off_bytes[:total_bytes]
        else:
            val_off = struct.unpack(e + "I", val_or_off_bytes)[0]
            if val_off + total_bytes > len(data):
                continue
            raw = data[val_off : val_off + total_bytes]

        def _read_ints() -> list[int]:
            if field_type == 3:  # SHORT
                return list(struct.unpack(f"{e}{count}H", raw))
            if field_type == 4:  # LONG
                return list(struct.unpack(f"{e}{count}I", raw))
            if field_type == 1:  # BYTE
                return list(raw)
            return []

        if tag_id == TIFFTAG_IMAGEWIDTH:
            vals = _read_ints()
            if vals:
                info.width = vals[0]
        elif tag_id == TIFFTAG_IMAGELENGTH:
            vals = _read_ints()
            if vals:
                info.height = vals[0]
        elif tag_id == TIFFTAG_BITSPERSAMPLE:
            vals = _read_ints()
            if vals:
                info.bits_per_sample = vals[0]
        elif tag_id == TIFFTAG_COMPRESSION:
            vals = _read_ints()
            if vals:
                info.compression = vals[0]
        elif tag_id == TIFFTAG_TOONZPALETTE:
            info.toonz_palette_raw = _read_ints()
        elif tag_id == TIFFTAG_TOONZCOLORNAMES:
            info.toonz_color_names = raw.rstrip(b"\x00").decode("latin1", errors="replace")
        elif tag_id == TIFFTAG_TOONZWINDOW:
            info.toonz_window_raw = _read_ints()
        elif tag_id == TIFFTAG_TOONZHISTORY:
            info.toonz_history = raw.rstrip(b"\x00").decode("latin1", errors="replace")

    return info


def parse_tzp_tiff_tags(path: Union[str, Path]) -> TzpTiffInfo:
    """Read OpenToonz private TIFF tags (34750..34753) from a .tzp/.tzu/.plt file."""
    return parse_tzp_tiff_tags_bytes(Path(path).read_bytes())
