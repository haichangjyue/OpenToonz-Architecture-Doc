"""Binary parser for OpenToonz .pli (PaperLess Image) vector level files.

Implements the source-verified PLIM/MILP chunk stream specification from
toonz/sources/image/pli/pli_io.h, pli_io.cpp, and tiio_pli.cpp:
- Little-Endian ("PLIM") and Big-Endian/IRIX ("MILP") support
- 2-bit length-class chunk header reader (short 6-bit and extended 14-bit tags)
- SET_DATA_8/16/32_CNTRL dynamic integer width state machine
- Sign-Magnitude signed integer & FloatData decoding (preserving -0.x)
- Precision scaling & THICK_QUADRATIC_CHAIN_GOBJ / THICK_QUADRATIC_LOOP_GOBJ strokes
- STYLE_NGOBJ (with temporary dynW=2 isolation), GROUP_GOBJ, IMAGE_GOBJ back-references
- INTERSECTION_DATA_GOBJ mixed-endian branch table
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Optional, Union

# PliTag::Type constants (pli_io.h:54-83)
END_CNTRL = 0
SET_DATA_8_CNTRL = 1
SET_DATA_16_CNTRL = 2
SET_DATA_32_CNTRL = 3
TEXT = 4
PALETTE = 5
PALETTE_WITH_ALPHA = 6
THICK_QUADRATIC_CHAIN_GOBJ = 10
BITMAP_GOBJ = 13
GROUP_GOBJ = 14
TRANSFORMATION_GOBJ = 15
IMAGE_GOBJ = 16
COLOR_NGOBJ = 17
GEOMETRIC_TRANSFORMATION_GOBJ = 18
DOUBLEPAIR_OBJ = 19
STYLE_NGOBJ = 20
INTERSECTION_DATA_GOBJ = 21
IMAGE_BEGIN_GOBJ = 22
THICK_QUADRATIC_LOOP_GOBJ = 23
OUTLINE_OPTIONS_GOBJ = 24
PRECISION_SCALE_GOBJ = 25
AUTOCLOSE_TOLERANCE_GOBJ = 26

# Group types
GROUP_NONE = 0
GROUP_STROKE = 1
GROUP_SKETCH_STROKE = 2
GROUP_LOOP = 3
GROUP_FILL_SEED = 4
GROUP_PALETTE = 5

# Style parameter types
SP_BYTE = 1
SP_INT = 2
SP_DOUBLE = 3
SP_USHORT = 4
SP_RASTER = 5
SP_STRING = 6

DEFAULT_PRECISION_SCALE = 128


class PliError(ValueError):
    """Raised when a .pli binary file is malformed or unsupported."""


@dataclass
class ThickPoint:
    x: float
    y: float
    thickness: float


@dataclass
class QuadraticSegment:
    p0: ThickPoint
    p1: ThickPoint
    p2: ThickPoint


@dataclass
class OutlineOptions:
    cap_style: int = 1
    join_style: int = 1
    miter_lower: float = 0.0
    miter_upper: float = 4.0
    frame_offset: int = 0
    frame_step: int = 0


@dataclass
class PliStroke:
    offset: int
    is_loop: bool
    max_thickness: int
    curves: list[QuadraticSegment] = field(default_factory=list)
    style_id: int = 1
    outline: Optional[OutlineOptions] = None


@dataclass
class PliStyle:
    offset: int
    style_id: int
    page_index: int = 0
    params: list[tuple[int, Any]] = field(default_factory=list)
    name: str = ""
    tag_id: Optional[int] = None
    rgba: Optional[tuple[int, int, int, int]] = None
    is_page_names: bool = False
    page_names: list[str] = field(default_factory=list)


@dataclass
class PliIntersectionBranch:
    stroke_index: int
    curr_inter: int
    getting_out: bool
    next_branch: int
    style_id: int
    w: float


@dataclass
class PliFrame:
    frame_number: int
    suffix: str = ""
    precision_scale: int = DEFAULT_PRECISION_SCALE
    autoclose_tolerance: Optional[float] = None
    strokes: list[PliStroke] = field(default_factory=list)
    intersections: list[PliIntersectionBranch] = field(default_factory=list)
    object_offsets: list[int] = field(default_factory=list)

    @property
    def frame_id(self) -> str:
        return f"{self.frame_number}{self.suffix}"


@dataclass
class PliFile:
    magic: str
    endian: str  # "<" or ">"
    version: tuple[int, int]
    creator: str = ""
    declared_frame_count: int = 0
    autoclose_tolerance: float = 0.0
    history_text: str = ""
    palette_pages: list[str] = field(default_factory=list)
    ref_images: list[str] = field(default_factory=list)
    styles: list[PliStyle] = field(default_factory=list)
    animated_style_tags: list[PliStyle] = field(default_factory=list)
    frames: list[PliFrame] = field(default_factory=list)
    tag_count: int = 0


def _read_dyn_uint(buf: bytes, off: int, w: int, e: str) -> tuple[int, int]:
    if w == 1:
        return buf[off], off + 1
    if w == 2:
        return struct.unpack_from(e + "H", buf, off)[0], off + 2
    if w == 4:
        return struct.unpack_from(e + "I", buf, off)[0], off + 4
    raise PliError(f"Invalid dynamic integer width: {w}")


def _read_dyn_int(buf: bytes, off: int, w: int, e: str) -> tuple[int, bool, int]:
    """Decode Sign-Magnitude integer (NOT two's complement) per pli_io.cpp:1022-1071."""
    u, next_off = _read_dyn_uint(buf, off, w, e)
    sign_bit = 1 << (w * 8 - 1)
    is_neg = bool(u & sign_bit)
    mag = u & (sign_bit - 1)
    val = -mag if is_neg else mag
    return val, is_neg, next_off


def _read_float_data(buf: bytes, off: int, w: int, e: str) -> tuple[float, int]:
    """Decode PLI FloatData (signed int + unsigned dec/65536), preserving -0.x sign."""
    val_int, is_neg, off = _read_dyn_int(buf, off, w, e)
    val_dec, off = _read_dyn_uint(buf, off, w, e)
    frac = val_dec / 65536.0
    if is_neg:
        return float(val_int) - frac, off
    return float(val_int) + frac, off


def _read_tag_header(data: bytes, pos: int, e: str) -> tuple[int, int, int]:
    """Read a PLI chunk header. Returns (tag_type, tag_length, payload_pos)."""
    if pos >= len(data):
        raise PliError(f"Unexpected EOF reading tag header at offset {pos}")
    b0 = data[pos]
    pos += 1
    if b0 != 0xFF:
        len_id = (b0 >> 6) & 0x03
        tag_type = b0 & 0x3F
    else:
        if pos + 2 > len(data):
            raise PliError(f"Truncated extended tag header at offset {pos - 1}")
        t16 = struct.unpack_from(e + "H", data, pos)[0]
        pos += 2
        len_id = (t16 >> 14) & 0x03
        tag_type = t16 & 0x3FFF

    if len_id == 0:
        tag_len = 0
    elif len_id == 1:
        tag_len = data[pos]
        pos += 1
    elif len_id == 2:
        tag_len = struct.unpack_from(e + "H", data, pos)[0]
        pos += 2
    else:
        tag_len = struct.unpack_from(e + "I", data, pos)[0]
        pos += 4

    return tag_type, tag_len, pos


def _decode_frame_header(payload: bytes, ver: tuple[int, int], e: str) -> tuple[int, str, int]:
    """Decode frame number and optional suffix from IMAGE_BEGIN_GOBJ or IMAGE_GOBJ."""
    if len(payload) < 2:
        return 0, "", len(payload)
    frame_num = struct.unpack_from(e + "H", payload, 0)[0]
    off = 2
    suffix = ""
    if ver >= (150, 0) and off + 4 <= len(payload):
        slen = struct.unpack_from(e + "I", payload, off)[0]
        off += 4
        if off + slen <= len(payload):
            suffix = payload[off : off + slen].decode("utf-8", errors="replace")
            off += slen
    elif ver >= (6, 6) and off + 1 <= len(payload):
        b = payload[off]
        off += 1
        suffix = "" if b == 0 else chr(b)
    return frame_num, suffix, off


def _decode_stroke(
    payload: bytes,
    offset: int,
    dyn_w: int,
    e: str,
    precision_scale: int,
    is_loop: bool,
    ver: tuple[int, int],
    header_thick_ratio: float,
) -> PliStroke:
    """Decode THICK_QUADRATIC_CHAIN_GOBJ (10) or THICK_QUADRATIC_LOOP_GOBJ (23)."""
    new_thick = ver >= (5, 7)
    scale = 1.0 / float(precision_scale if precision_scale != 0 else DEFAULT_PRECISION_SCALE)
    off = 0

    if new_thick:
        if off >= len(payload):
            return PliStroke(offset=offset, is_loop=is_loop, max_thickness=0)
        max_thick = payload[off]
        off += 1
        thick_ratio = max_thick / 255.0
    else:
        max_thick = int(round(header_thick_ratio * 255.0))
        thick_ratio = header_thick_ratio

    if off + 2 * dyn_w + 1 > len(payload):
        return PliStroke(offset=offset, is_loop=is_loop, max_thickness=max_thick)

    x0, _, off = _read_dyn_int(payload, off, dyn_w, e)
    y0, _, off = _read_dyn_int(payload, off, dyn_w, e)
    px = x0 * scale
    py = y0 * scale
    pw = payload[off] * thick_ratio
    off += 1

    stride = 4 * dyn_w + (2 if new_thick else 3)
    num_q = (len(payload) - off) // stride if stride > 0 else 0
    curves: list[QuadraticSegment] = []

    for _ in range(num_q):
        p0 = ThickPoint(px, py, pw)
        dx1_r, _, off = _read_dyn_int(payload, off, dyn_w, e)
        dy1_r, _, off = _read_dyn_int(payload, off, dyn_w, e)
        if new_thick:
            w1 = payload[off] * thick_ratio
            off += 1
        else:
            w1_raw, _, off = _read_dyn_int(payload, off, 2, e)
            w1 = w1_raw * thick_ratio

        dx2_r, _, off = _read_dyn_int(payload, off, dyn_w, e)
        dy2_r, _, off = _read_dyn_int(payload, off, dyn_w, e)
        w2 = payload[off] * thick_ratio
        off += 1

        dx1 = dx1_r * scale
        dy1 = dy1_r * scale
        dx2 = dx2_r * scale
        dy2 = dy2_r * scale

        # Degenerate tangent adjustment (pli_io.cpp:1194-1210)
        if dx1 == 0.0 and dy1 == 0.0 and (dx2 != 0.0 or dy2 != 0.0):
            dx1 = 0.001 * dx2
            dy1 = 0.001 * dy2
            dx2 *= 0.999
            dy2 *= 0.999
        elif dx2 == 0.0 and dy2 == 0.0 and (dx1 != 0.0 or dy1 != 0.0):
            dx2 = 0.001 * dx1
            dy2 = 0.001 * dy1
            dx1 *= 0.999
            dy1 *= 0.999

        px += dx1
        py += dy1
        p1 = ThickPoint(px, py, w1)
        px += dx2
        py += dy2
        pw = w2
        p2 = ThickPoint(px, py, pw)
        curves.append(QuadraticSegment(p0=p0, p1=p1, p2=p2))

    return PliStroke(
        offset=offset,
        is_loop=is_loop,
        max_thickness=max_thick,
        curves=curves,
    )


def _decode_style_tag(payload: bytes, offset: int, ver: tuple[int, int], e: str) -> PliStyle:
    """Decode STYLE_NGOBJ (20) with isolated dynW=2 per pli_io.cpp:1330-1396."""
    off = 0
    if len(payload) < 2:
        return PliStyle(offset=offset, style_id=0)
    style_id = struct.unpack_from(e + "H", payload, off)[0]
    off += 2
    page_index = 0
    if ver >= (5, 6) and off + 2 <= len(payload):
        page_index = struct.unpack_from(e + "H", payload, off)[0]
        off += 2

    params: list[tuple[int, Any]] = []
    while off < len(payload):
        ptype = payload[off]
        off += 1
        if ptype == SP_BYTE:
            if off + 1 > len(payload):
                break
            params.append((SP_BYTE, payload[off]))
            off += 1
        elif ptype in (SP_INT, SP_DOUBLE):
            if off + 4 > len(payload):
                break
            val, off = _read_float_data(payload, off, 2, e)
            params.append((ptype, int(round(val)) if ptype == SP_INT else val))
        elif ptype == SP_USHORT:
            if off + 2 > len(payload):
                break
            val = struct.unpack_from(e + "H", payload, off)[0]
            off += 2
            params.append((SP_USHORT, val))
        elif ptype == SP_RASTER:
            if off + 4 > len(payload):
                break
            lx, ly = struct.unpack_from(e + "HH", payload, off)
            off += 4
            nbytes = lx * ly * 4
            raw = payload[off : off + nbytes]
            off += nbytes
            params.append((SP_RASTER, (lx, ly, raw)))
        elif ptype == SP_STRING:
            if off + 2 > len(payload):
                break
            slen = struct.unpack_from(e + "H", payload, off)[0]
            off += 2
            s = payload[off : off + slen].decode("latin1", errors="replace")
            off += slen
            params.append((SP_STRING, s))
        else:
            break

    style = PliStyle(offset=offset, style_id=style_id, page_index=page_index, params=params)

    # Interpret common style patterns (page names or solid color)
    if style_id == 0 and page_index == 0 and params and all(pt == SP_STRING for pt, _ in params):
        if not str(params[0][1]).startswith("refimage"):
            style.is_page_names = True
            style.page_names = [str(v) for _, v in params]
            return style

    # Extract style name, tag_id, and RGBA if present
    p_idx = 0
    if p_idx < len(params) and params[p_idx][0] == SP_STRING:
        tok = str(params[p_idx][1])
        if tok.startswith("_") and len(tok) == 2 and tok[1].isdigit():
            p_idx += 1
    if p_idx < len(params) and params[p_idx][0] == SP_STRING and str(params[p_idx][1]).startswith("|"):
        p_idx += 1
        if p_idx < len(params) and params[p_idx][0] == SP_STRING and str(params[p_idx][1]).startswith("@"):
            p_idx += 1
    if p_idx < len(params) and params[p_idx][0] == SP_STRING:
        style.name = str(params[p_idx][1])
        p_idx += 1
    if p_idx < len(params) and params[p_idx][0] == SP_INT:
        style.tag_id = int(params[p_idx][1])
        p_idx += 1
        # Next 4 SP_BYTE values are RGBA for TSolidColorStyle (3) and many others
        if p_idx + 4 <= len(params) and all(params[p_idx + k][0] == SP_BYTE for k in range(4)):
            style.rgba = (
                int(params[p_idx][1]),
                int(params[p_idx + 1][1]),
                int(params[p_idx + 2][1]),
                int(params[p_idx + 3][1]),
            )

    return style


def _decode_intersection_data(payload: bytes, dyn_w: int, e: str) -> list[PliIntersectionBranch]:
    """Decode INTERSECTION_DATA_GOBJ (21) with mixed-endian double w."""
    if len(payload) < 4:
        return []
    branch_count = struct.unpack_from(e + "I", payload, 0)[0]
    off = 4
    branches: list[PliIntersectionBranch] = []
    for _ in range(branch_count):
        if off + 3 * dyn_w + 3 > len(payload):
            break
        stroke_idx, _, off = _read_dyn_int(payload, off, dyn_w, e)
        curr_inter_signed, _, off = _read_dyn_int(payload, off, dyn_w, e)
        if curr_inter_signed < 0:
            getting_out = False
            curr_inter = -curr_inter_signed - 1
        else:
            getting_out = True
            curr_inter = curr_inter_signed - 1
        next_branch, off = _read_dyn_uint(payload, off, dyn_w, e)
        style_id = struct.unpack_from(e + "H", payload, off)[0]
        off += 2

        if off >= len(payload):
            break
        b = payload[off]
        off += 1
        if b & 0x80:
            w = 1.0 if (b & 0x01) else 0.0
        else:
            if off + 7 > len(payload):
                break
            hi_bytes = bytes([b]) + payload[off : off + 3]
            off += 3
            hi = struct.unpack(">I", hi_bytes)[0]
            lo = struct.unpack_from(e + "I", payload, off)[0]
            off += 4
            w = struct.unpack(">d", struct.pack(">II", hi, lo))[0]

        branches.append(
            PliIntersectionBranch(
                stroke_index=stroke_idx,
                curr_inter=curr_inter,
                getting_out=getting_out,
                next_branch=next_branch,
                style_id=style_id,
                w=w,
            )
        )
    return branches


def _decode_outline_options(payload: bytes, dyn_w: int, e: str) -> OutlineOptions:
    opts = OutlineOptions()
    if len(payload) < 2:
        return opts
    opts.cap_style = payload[0]
    opts.join_style = payload[1]
    off = 2
    if off + dyn_w <= len(payload):
        ml, _, off = _read_dyn_int(payload, off, dyn_w, e)
        opts.miter_lower = ml * 0.001
    if off + dyn_w <= len(payload):
        mu, _, off = _read_dyn_int(payload, off, dyn_w, e)
        opts.miter_upper = mu * 0.001
    if off + dyn_w <= len(payload):
        fo, _, off = _read_dyn_int(payload, off, dyn_w, e)
        opts.frame_offset = fo
    if off + dyn_w <= len(payload):
        fs, _, off = _read_dyn_int(payload, off, dyn_w, e)
        opts.frame_step = fs
    return opts


def parse_pli_bytes(data: bytes) -> PliFile:
    """Parse an OpenToonz .pli binary vector file from bytes."""
    if len(data) < 6:
        raise PliError("File too small to be a valid .pli file")

    magic_raw = data[:4]
    if magic_raw == b"PLIM":
        e = "<"
        magic = "PLIM"
    elif magic_raw == b"MILP":
        e = ">"
        magic = "MILP"
    else:
        raise PliError(f"Invalid .pli magic: {magic_raw!r} (expected b'PLIM' or b'MILP')")

    major, minor = data[4], data[5]
    ver = (major, minor)
    pos = 6

    creator = ""
    if ver >= (5, 8):
        if pos + 2 > len(data):
            raise PliError("Truncated .pli creator length")
        clen = struct.unpack_from(e + "H", data, pos)[0]
        pos += 2
        creator = data[pos : pos + clen].decode("latin1", errors="replace")
        pos += clen

    # Historical fileLength (4B): intentionally ignored per pli_io.cpp loadInfo()
    if pos + 6 > len(data):
        raise PliError("Truncated .pli header")
    _file_length = struct.unpack_from(e + "I", data, pos)[0]
    pos += 4
    frames_num = struct.unpack_from(e + "H", data, pos)[0]
    pos += 2

    header_thick_ratio = 1.0
    if ver < (5, 7):
        if pos < len(data):
            header_thick_ratio = data[pos] / 255.0
            pos += 1

    autoclose_tol = 0.0
    if ver >= (5, 0):
        if ver >= (6, 5):
            s = data[pos]
            pos += 1
        else:
            s = 2
        ii = data[pos]
        d = data[pos + 1]
        pos += 2
        autoclose_tol = (s - 1) * (ii + 0.01 * d)

    pli = PliFile(
        magic=magic,
        endian=e,
        version=ver,
        creator=creator,
        declared_frame_count=frames_num,
        autoclose_tolerance=autoclose_tol,
    )

    dyn_w = 2
    precision_scale = DEFAULT_PRECISION_SCALE
    tags_by_offset: dict[int, tuple[int, Any]] = {}
    image_gobj_entries: list[tuple[int, str, list[int]]] = []
    palette_group_offsets: list[int] = []
    history_parts: list[str] = []

    while pos < len(data):
        tag_offset = pos
        tag_type, tag_len, payload_pos = _read_tag_header(data, pos, e)
        if payload_pos + tag_len > len(data):
            raise PliError(
                f"Chunk tag={tag_type} at offset {tag_offset} declares length {tag_len} "
                f"exceeding EOF ({len(data)})"
            )
        payload = data[payload_pos : payload_pos + tag_len]
        pos = payload_pos + tag_len
        pli.tag_count += 1

        if tag_type == END_CNTRL:
            break
        elif tag_type == SET_DATA_8_CNTRL:
            dyn_w = 1
        elif tag_type == SET_DATA_16_CNTRL:
            dyn_w = 2
        elif tag_type == SET_DATA_32_CNTRL:
            dyn_w = 4
        elif tag_type == TEXT:
            history_parts.append(payload.decode("latin1", errors="replace"))
        elif tag_type == PRECISION_SCALE_GOBJ:
            if len(payload) >= dyn_w:
                val, _, _ = _read_dyn_int(payload, 0, dyn_w, e)
                if val > 0:
                    precision_scale = val
                tags_by_offset[tag_offset] = (tag_type, precision_scale)
        elif tag_type == AUTOCLOSE_TOLERANCE_GOBJ:
            if len(payload) >= dyn_w:
                val, _, _ = _read_dyn_int(payload, 0, dyn_w, e)
                tags_by_offset[tag_offset] = (tag_type, val / 1000.0)
        elif tag_type == COLOR_NGOBJ:
            if len(payload) >= 2:
                c_style = payload[0]
                c_attr = payload[1]
                c_ids: list[int] = []
                o = 2
                while o + dyn_w <= len(payload):
                    cid, o = _read_dyn_uint(payload, o, dyn_w, e)
                    c_ids.append(cid)
                tags_by_offset[tag_offset] = (tag_type, (c_style, c_attr, c_ids))
        elif tag_type == OUTLINE_OPTIONS_GOBJ:
            opts = _decode_outline_options(payload, dyn_w, e)
            tags_by_offset[tag_offset] = (tag_type, opts)
        elif tag_type in (THICK_QUADRATIC_CHAIN_GOBJ, THICK_QUADRATIC_LOOP_GOBJ):
            stroke = _decode_stroke(
                payload=payload,
                offset=tag_offset,
                dyn_w=dyn_w,
                e=e,
                precision_scale=precision_scale,
                is_loop=(tag_type == THICK_QUADRATIC_LOOP_GOBJ),
                ver=ver,
                header_thick_ratio=header_thick_ratio,
            )
            tags_by_offset[tag_offset] = (tag_type, stroke)
        elif tag_type == STYLE_NGOBJ:
            # STYLE_NGOBJ uses isolated dynW=2 without altering stream dyn_w
            style = _decode_style_tag(payload, tag_offset, ver, e)
            tags_by_offset[tag_offset] = (tag_type, style)
        elif tag_type == GROUP_GOBJ:
            if len(payload) >= 1:
                gtype = payload[0]
                child_offs: list[int] = []
                o = 1
                while o + dyn_w <= len(payload):
                    coff, o = _read_dyn_uint(payload, o, dyn_w, e)
                    child_offs.append(coff)
                tags_by_offset[tag_offset] = (tag_type, (gtype, child_offs))
                if gtype == GROUP_PALETTE:
                    palette_group_offsets.extend(child_offs)
        elif tag_type == INTERSECTION_DATA_GOBJ:
            branches = _decode_intersection_data(payload, dyn_w, e)
            tags_by_offset[tag_offset] = (tag_type, branches)
        elif tag_type == IMAGE_BEGIN_GOBJ:
            # Reset dynamic width to default 2 at frame start (matches pli_io.cpp:811)
            dyn_w = 2
            precision_scale = DEFAULT_PRECISION_SCALE
        elif tag_type == IMAGE_GOBJ:
            fnum, suffix, o = _decode_frame_header(payload, ver, e)
            obj_offs: list[int] = []
            while o + dyn_w <= len(payload):
                obj_off, o = _read_dyn_uint(payload, o, dyn_w, e)
                obj_offs.append(obj_off)
            image_gobj_entries.append((fnum, suffix, obj_offs))
            tags_by_offset[tag_offset] = (tag_type, (fnum, suffix, obj_offs))
        elif tag_type == PALETTE:
            styles_rgb: list[PliStyle] = []
            for idx in range(len(payload) // 3):
                r, g, b = payload[idx * 3 : idx * 3 + 3]
                styles_rgb.append(
                    PliStyle(offset=tag_offset, style_id=idx, tag_id=3, rgba=(r, g, b, 255))
                )
            pli.styles.extend(styles_rgb)
        elif tag_type == PALETTE_WITH_ALPHA:
            styles_rgba: list[PliStyle] = []
            for idx in range(len(payload) // 4):
                r, g, b, a = payload[idx * 4 : idx * 4 + 4]
                styles_rgba.append(
                    PliStyle(offset=tag_offset, style_id=idx, tag_id=3, rgba=(r, g, b, a))
                )
            pli.styles.extend(styles_rgba)
        else:
            tags_by_offset[tag_offset] = (tag_type, payload)

    pli.history_text = "".join(history_parts)

    # Resolve palette styles from GROUP_GOBJ(PALETTE)
    in_animated_section = False
    for idx, soff in enumerate(palette_group_offsets):
        entry = tags_by_offset.get(soff)
        if not (entry and entry[0] == STYLE_NGOBJ):
            continue
        st: PliStyle = entry[1]
        if (
            idx == 0
            and len(st.params) == 1
            and st.params[0][0] == SP_STRING
            and str(st.params[0][1]).startswith("refimage")
        ):
            pli.ref_images.append(str(st.params[0][1])[8:])
            continue
        if st.is_page_names:
            pli.palette_pages.extend(st.page_names)
            continue
        if len(st.params) == 0:
            in_animated_section = True
            pli.animated_style_tags.append(st)
            continue
        if in_animated_section:
            pli.animated_style_tags.append(st)
            continue
        pli.styles.append(st)

    # Resolve frames via IMAGE_GOBJ offset back-references
    for fnum, suffix, obj_offs in image_gobj_entries:
        frame = PliFrame(frame_number=fnum, suffix=suffix, object_offsets=obj_offs)
        state = {"style_id": 1, "outline": OutlineOptions()}
        visited: set[int] = set()

        def _collect(offsets: list[int]) -> None:
            for o in offsets:
                if o in visited:
                    continue
                entry = tags_by_offset.get(o)
                if entry is None:
                    continue
                ttype, val = entry
                if ttype == PRECISION_SCALE_GOBJ:
                    frame.precision_scale = val
                elif ttype == AUTOCLOSE_TOLERANCE_GOBJ:
                    frame.autoclose_tolerance = val
                elif ttype == COLOR_NGOBJ:
                    _cstyle, _cattr, cids = val
                    if cids:
                        state["style_id"] = cids[0]
                elif ttype == OUTLINE_OPTIONS_GOBJ:
                    state["outline"] = val
                elif ttype in (THICK_QUADRATIC_CHAIN_GOBJ, THICK_QUADRATIC_LOOP_GOBJ):
                    stroke = replace(
                        val,
                        style_id=state["style_id"],
                        outline=state["outline"],
                    )
                    frame.strokes.append(stroke)
                elif ttype == GROUP_GOBJ:
                    gtype, child_offs = val
                    if gtype in (GROUP_STROKE, GROUP_SKETCH_STROKE, GROUP_LOOP, GROUP_NONE):
                        visited.add(o)
                        _collect(child_offs)
                elif ttype == INTERSECTION_DATA_GOBJ:
                    frame.intersections.extend(val)

        _collect(obj_offs)
        pli.frames.append(frame)

    return pli


def parse_pli(path: Union[str, Path]) -> PliFile:
    """Parse an OpenToonz .pli binary vector file from disk."""
    return parse_pli_bytes(Path(path).read_bytes())
