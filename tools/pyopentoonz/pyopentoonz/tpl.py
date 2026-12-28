"""Parser for OpenToonz .tpl palette files (TPalette / TColorStyle).

Follows the source-verified schema from toonz/sources/common/tvrender/tpalette.cpp,
tcolorstyles.cpp, tsimplecolorstyles.cpp, imagestyles.cpp, cleanupcolorstyles.cpp,
and mypaintbrushstyle.cpp.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

from .tstream import TStreamError, TStreamReader


@dataclass
class ColorStyle:
    """A single TColorStyle entry in a .tpl palette."""

    style_id: int
    tag_id: int
    name: str
    flags: int = 0
    global_name: str = ""
    original_name: str = ""
    is_edited: bool = False
    rgba: tuple[int, int, int, int] = (0, 0, 0, 255)
    attrs: dict[str, str] = field(default_factory=dict)
    texture_path: str = ""
    brush_path: str = ""
    raw_payload: list[str] = field(default_factory=list)


@dataclass
class StylePage:
    """A palette page grouping style indices."""

    name: str
    indices: list[int] = field(default_factory=list)


@dataclass
class PaletteKeyframe:
    """A single animation keyframe for a style."""

    frame: int
    style: ColorStyle


@dataclass
class Palette:
    """Parsed OpenToonz .tpl palette."""

    version: tuple[int, int] = (0, 0)
    global_name: str = ""
    persist_id: Optional[int] = None
    ref_img_path: str = ""
    ref_img_fids: str = ""
    locked: bool = False
    styles: list[ColorStyle] = field(default_factory=list)
    pages: list[StylePage] = field(default_factory=list)
    shortcuts: dict[int, int] = field(default_factory=lambda: {i: i for i in range(10)})
    animation: dict[int, list[PaletteKeyframe]] = field(default_factory=dict)

    def get_style(self, style_id: int) -> Optional[ColorStyle]:
        if 0 <= style_id < len(self.styles):
            return self.styles[style_id]
        return None


def _is_int_token(tok: str) -> bool:
    if not tok:
        return False
    if tok[0] in ("-", "+"):
        return len(tok) > 1 and tok[1:].isdigit()
    return tok.isdigit()


def _parse_style_tokens(
    tokens: list[str],
    style_id: int,
    version: tuple[int, int],
    attrs: Optional[dict[str, str]] = None,
) -> ColorStyle:
    """Parse TColorStyle token stream: [_flags] [|global [@orig|@@orig]] [name] tagId payload..."""
    idx = 0
    n = len(tokens)
    flags = 0
    global_name = ""
    original_name = ""
    is_edited = False
    name = "color"

    if idx < n and len(tokens[idx]) == 2 and tokens[idx][0] == "_" and tokens[idx][1].isdigit():
        flags = int(tokens[idx][1])
        idx += 1

    if idx < n and tokens[idx].startswith("|"):
        global_name = tokens[idx][1:]
        idx += 1
        if idx < n and tokens[idx].startswith("@"):
            if tokens[idx].startswith("@@"):
                is_edited = True
                original_name = tokens[idx][2:]
            else:
                original_name = tokens[idx][1:]
            idx += 1

    if idx >= n:
        raise TStreamError(f"Empty style definition at style_id={style_id}")

    if _is_int_token(tokens[idx]):
        tag_id = int(tokens[idx])
        idx += 1
    else:
        raw_name = tokens[idx]
        idx += 1
        if len(raw_name) >= 2 and raw_name[0] == "_" and (raw_name[1].isdigit() or raw_name[1] == "_"):
            name = raw_name[1:]
        else:
            name = raw_name
        if idx >= n or not _is_int_token(tokens[idx]):
            raise TStreamError(
                f"Expected numeric tagId after style name {raw_name!r} at style_id={style_id}"
            )
        tag_id = int(tokens[idx])
        idx += 1

    payload = tokens[idx:]
    rgba = (0, 0, 0, 255)
    texture_path = ""
    brush_path = ""

    if tag_id == 3 and len(payload) >= 4:
        # TSolidColorStyle: r g b m
        rgba = (int(payload[0]), int(payload[1]), int(payload[2]), int(payload[3]))
    elif tag_id == 4 and payload:
        # TTextureStyle
        texture_path = payload[0]
        if version >= (71, 0) and len(payload) >= 5 and all(_is_int_token(t) for t in payload[1:5]):
            rgba = (int(payload[1]), int(payload[2]), int(payload[3]), int(payload[4]))
    elif tag_id in (2001, 2002) and len(payload) >= 4 and all(_is_int_token(t) for t in payload[:4]):
        # TColorCleanupStyle / TBlackCleanupStyle
        rgba = (int(payload[0]), int(payload[1]), int(payload[2]), int(payload[3]))
    elif tag_id == 4001 and len(payload) >= 5:
        # TMyPaintBrushStyle: brushPath r g b m count [k v]*
        brush_path = payload[0]
        if all(_is_int_token(t) for t in payload[1:5]):
            rgba = (int(payload[1]), int(payload[2]), int(payload[3]), int(payload[4]))
    elif len(payload) >= 4 and all(_is_int_token(t) for t in payload[:4]):
        # Many vector/raster styles start with main color TPixel32
        vals = [int(t) for t in payload[:4]]
        if all(0 <= v <= 255 for v in vals):
            rgba = (vals[0], vals[1], vals[2], vals[3])

    return ColorStyle(
        style_id=style_id,
        tag_id=tag_id,
        name=name,
        flags=flags,
        global_name=global_name,
        original_name=original_name,
        is_edited=is_edited,
        rgba=rgba,
        attrs=dict(attrs) if attrs else {},
        texture_path=texture_path,
        brush_path=brush_path,
        raw_payload=payload,
    )


def parse_tpl_stream(reader: TStreamReader) -> Palette:
    """Parse a .tpl palette from an initialized TStreamReader."""
    root = reader.match_tag()
    if root is None or root.name != "palette":
        got = root.name if root else None
        raise TStreamError(f"Expected <palette> root tag, got {got!r}")

    palette = Palette(
        global_name=root.attrs.get("name", ""),
        persist_id=root.get_int_attr("id"),
    )
    if root.is_self_closing:
        return palette

    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            # Consume stray text if any
            if not reader.read_token():
                break
            continue

        if tag.name == "version":
            if not tag.is_self_closing:
                major = reader.read_int()
                minor = reader.read_int()
                palette.version = (major, minor)
                reader.match_end_tag()

        elif tag.name == "refImgPath":
            palette.ref_img_fids = tag.attrs.get("fids", "")
            if not tag.is_self_closing:
                palette.ref_img_path = reader.read_filepath()
                reader.match_end_tag()

        elif tag.name == "styles":
            if not tag.is_self_closing:
                while not reader.eos():
                    stag = reader.match_tag()
                    if stag is None:
                        if not reader.read_token():
                            break
                        continue
                    if stag.name == "style":
                        if not stag.is_self_closing:
                            tokens = _read_style_token_list(reader)
                            reader.match_end_tag()
                            style_id = len(palette.styles)
                            palette.styles.append(
                                _parse_style_tokens(tokens, style_id, palette.version, stag.attrs)
                            )
                    else:
                        if not stag.is_self_closing:
                            reader.skip_current_tag()
                reader.match_end_tag()

        elif tag.name == "stylepages":
            if not tag.is_self_closing:
                while not reader.eos():
                    ptag = reader.match_tag()
                    if ptag is None:
                        if not reader.read_token():
                            break
                        continue
                    if ptag.name == "page" and not ptag.is_self_closing:
                        page_name = ""
                        indices: list[int] = []
                        while not reader.eos():
                            sub = reader.match_tag()
                            if sub is None:
                                if not reader.read_token():
                                    break
                                continue
                            if sub.name == "name" and not sub.is_self_closing:
                                page_name = reader.read_string()
                                # Consume any extra tokens if unquoted name had spaces
                                rest = reader.read_all_tokens()
                                if rest:
                                    page_name = " ".join([page_name, *rest])
                                reader.match_end_tag()
                            elif sub.name == "indices" and not sub.is_self_closing:
                                for tok in reader.read_all_tokens():
                                    if _is_int_token(tok):
                                        indices.append(int(tok))
                                reader.match_end_tag()
                            elif not sub.is_self_closing:
                                reader.skip_current_tag()
                        reader.match_end_tag()
                        palette.pages.append(StylePage(name=page_name, indices=indices))
                    elif not ptag.is_self_closing:
                        reader.skip_current_tag()
                reader.match_end_tag()

        elif tag.name == "shortcuts":
            if not tag.is_self_closing:
                toks = reader.read_all_tokens()
                reader.match_end_tag()
                shortcuts: dict[int, int] = {}
                for i, tok in enumerate(toks[:10]):
                    if _is_int_token(tok):
                        shortcuts[i] = int(tok)
                if shortcuts:
                    palette.shortcuts = shortcuts

        elif tag.name == "lock":
            if not tag.is_self_closing:
                toks = reader.read_all_tokens()
                reader.match_end_tag()
                palette.locked = bool(toks and toks[0] != "0")

        elif tag.name == "animation":
            if not tag.is_self_closing:
                while not reader.eos():
                    atag = reader.match_tag()
                    if atag is None:
                        if not reader.read_token():
                            break
                        continue
                    if atag.name == "style" and not atag.is_self_closing:
                        sid = atag.get_int_attr("id", 0) or 0
                        keyframes: list[PaletteKeyframe] = []
                        while not reader.eos():
                            ktag = reader.match_tag()
                            if ktag is None:
                                if not reader.read_token():
                                    break
                                continue
                            frame = ktag.get_int_attr("frame", 0) or 0
                            if ktag.name == "keyframe" and not ktag.is_self_closing:
                                tokens = _read_style_token_list(reader)
                                reader.match_end_tag()
                                kstyle = _parse_style_tokens(tokens, sid, palette.version, ktag.attrs)
                                keyframes.append(PaletteKeyframe(frame=frame, style=kstyle))
                            elif ktag.name == "keycolor" and not ktag.is_self_closing:
                                rgba = reader.read_pixel32()
                                reader.match_end_tag()
                                base = palette.get_style(sid)
                                kstyle = ColorStyle(
                                    style_id=sid,
                                    tag_id=base.tag_id if base else 3,
                                    name=base.name if base else f"color_{sid}",
                                    rgba=rgba,
                                )
                                keyframes.append(PaletteKeyframe(frame=frame, style=kstyle))
                            elif not ktag.is_self_closing:
                                reader.skip_current_tag()
                        reader.match_end_tag()
                        palette.animation[sid] = keyframes
                    elif not atag.is_self_closing:
                        reader.skip_current_tag()
                reader.match_end_tag()

        else:
            if not tag.is_self_closing:
                reader.skip_current_tag()

    reader.match_end_tag()
    return palette


def _read_style_token_list(reader: TStreamReader) -> list[str]:
    """Read all tokens inside <style> or <keyframe>, respecting quoted adjacency."""
    tokens: list[str] = []
    while not reader.eos():
        if reader.is_next_tag():
            tag = reader.match_tag()
            if tag is not None and not tag.is_self_closing:
                reader.skip_current_tag()
            continue
        tok = reader.read_token()
        if not tok:
            break
        tokens.append(tok)
    return tokens


def parse_tpl_str(text: str) -> Palette:
    """Parse a .tpl palette from a string."""
    return parse_tpl_stream(TStreamReader(text))


def parse_tpl_bytes(data: bytes) -> Palette:
    """Parse a .tpl palette from raw bytes (plaintext or compressed)."""
    return parse_tpl_stream(TStreamReader.from_bytes(data))


def parse_tpl(path: Union[str, Path]) -> Palette:
    """Parse a .tpl palette file from disk."""
    return parse_tpl_stream(TStreamReader.from_path(path))
