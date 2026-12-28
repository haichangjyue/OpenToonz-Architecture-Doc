"""Parser for OpenToonz .tnz scene files (ToonzScene).

Follows the source-verified schema from toonzscene.cpp, sceneproperties.cpp,
tcamera.cpp, levelset.cpp, txsheet.cpp, txshlevelcolumn.cpp, tstageobject.cpp,
tdoubleparam.cpp, tdoublekeyframe.cpp, fxdag.cpp, and tfx.cpp.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union

from .tstream import TStreamError, TStreamReader, TTag


@dataclass
class Camera:
    size: tuple[float, float] = (16.0, 9.0)
    res: tuple[int, int] = (1920, 1080)
    x_prevalence: bool = True
    interest_rect: tuple[int, int, int, int] = (0, 0, -1, -1)

    @property
    def dpi(self) -> tuple[float, float]:
        sx = self.size[0] if self.size[0] != 0 else 1.0
        sy = self.size[1] if self.size[1] != 0 else 1.0
        return (self.res[0] / sx, self.res[1] / sy)


@dataclass
class OutputSettings:
    name: str = "main"
    frame_range: tuple[int, int] = (0, -1)
    step: int = 1
    shrink: int = 1
    fps: float = 24.0
    path: str = ""
    bpp: int = 32
    gamma: float = 1.0
    resquality: int = 0
    field_prevalence: int = 0
    timestretch: tuple[float, float] = (24.0, 24.0)
    offset: int = 0


@dataclass
class SceneProperties:
    cameras: list[Camera] = field(default_factory=list)
    outputs: dict[str, OutputSettings] = field(default_factory=dict)
    bg_color: tuple[int, int, int, int] = (255, 255, 255, 0)
    markers: tuple[int, int] = (6, 0)
    subsampling: tuple[int, int] = (1, 1)
    field_guide: tuple[int, float] = (12, 1.38)
    h_guides: list[float] = field(default_factory=list)
    v_guides: list[float] = field(default_factory=list)


@dataclass
class Level:
    persist_id: Optional[int]
    tag: str  # "level", "childLevel", "soundLevel", "paletteLevel", "soundTextLevel"
    name: str = ""
    path: str = ""
    scanned_path: str = ""
    level_type: str = "UNKNOWN"
    info_attrs: dict[str, str] = field(default_factory=dict)
    child_xsheet: Optional["Xsheet"] = None
    frames_text: list[str] = field(default_factory=list)


@dataclass
class LevelFolder:
    name: str
    folder_type: str = ""
    level_ids: list[int] = field(default_factory=list)
    subfolders: list["LevelFolder"] = field(default_factory=list)


@dataclass
class CellRun:
    start_row: int
    count: int
    level_id: Optional[int] = None
    start_fid: str = ""
    increment: int = 0


@dataclass
class ExpandedCell:
    row: int
    level_id: Optional[int]
    fid: str


@dataclass
class SoundCell:
    start_offset: int
    end_offset: int
    start_frame: int
    level_id: Optional[int] = None


@dataclass
class Column:
    index: int
    column_type: str  # levelColumn, paletteColumn, zeraryFxColumn, soundColumn, meshColumn, soundTextColumn
    persist_id: Optional[int] = None
    status: int = 0
    opacity: int = 255
    filter_color_id: int = 0
    cell_runs: list[CellRun] = field(default_factory=list)
    sound_cells: list[SoundCell] = field(default_factory=list)
    volume: float = 1.0
    fx_node: Optional["FxNode"] = None
    cell_marks: dict[int, list[int]] = field(default_factory=dict)

    def expand_cells(self) -> list[ExpandedCell]:
        """Expand RLE + arithmetic progression cell runs into per-row cells."""
        out: list[ExpandedCell] = []
        for run in self.cell_runs:
            if not run.start_fid or run.start_fid in ("-", "-1"):
                for i in range(run.count):
                    out.append(ExpandedCell(row=run.start_row + i, level_id=run.level_id, fid=run.start_fid))
                continue

            m = re.fullmatch(r"(\d+)([A-Za-z]*)", run.start_fid)
            if m and not m.group(2):
                num_str = m.group(1)
                width = len(num_str)
                base_num = int(num_str)
                for i in range(run.count):
                    val = base_num + i * run.increment
                    fid = str(val).zfill(width) if val >= 0 else str(val)
                    out.append(ExpandedCell(row=run.start_row + i, level_id=run.level_id, fid=fid))
            else:
                # Letter-suffixed fid (e.g. "0001a") or non-numeric: not incremented
                for i in range(run.count):
                    out.append(ExpandedCell(row=run.start_row + i, level_id=run.level_id, fid=run.start_fid))
        return out


@dataclass
class DoubleKeyframe:
    seg_type: str  # "L", "S", "E", "Ep", "C", "Exp", "Ex", "F", "SimShape"
    frame: float
    value: float = 0.0
    prev_value: Optional[float] = None
    speed_in: tuple[float, float] = (0.0, 0.0)
    speed_out: tuple[float, float] = (0.0, 0.0)
    linked: bool = True
    step: int = 1
    expression: str = ""
    unit: str = ""
    file_path: str = ""
    field_index: int = 0
    similar_shape_offset: float = 0.0


@dataclass
class DoubleParam:
    default: float = 0.0
    cycle: bool = False
    keyframes: list[DoubleKeyframe] = field(default_factory=list)


@dataclass
class StageSpline:
    persist_id: Optional[int]
    spline_id: int = 0
    name: str = ""
    is_opened: bool = False
    pos: tuple[float, float] = (0.0, 0.0)
    points: list[tuple[float, float, float]] = field(default_factory=list)


@dataclass
class StageObject:
    object_id: str  # "Camera1", "Table", "Peg1", "Col1", etc.
    parent_id: str = "Table"
    handle: str = "B"
    parent_handle: str = "B"
    name: str = ""
    is_opened: bool = False
    center: tuple[float, float] = (0.0, 0.0)
    offset: tuple[float, float] = (0.0, 0.0)  # Sign-negated from <center> per spec!
    status: int = 0
    no_scale_z: int = 0
    spline_id: Optional[int] = None
    channels: dict[str, DoubleParam] = field(default_factory=dict)
    node_pos: Optional[tuple[float, float]] = None
    camera: Optional[Camera] = None
    attrs: dict[str, str] = field(default_factory=dict)


@dataclass
class FxNode:
    tag: str
    persist_id: Optional[int] = None
    name: str = ""
    fx_id: str = ""
    number_id: int = 0
    enabled: bool = True
    opened: bool = False
    dag_node_pos: Optional[tuple[float, float]] = None
    ports: dict[str, Optional[int]] = field(default_factory=dict)  # port_name -> upstream persist_id
    params_linked_to: Optional[int] = None


@dataclass
class FxDag:
    internal: list[FxNode] = field(default_factory=list)
    terminal_ids: list[int] = field(default_factory=list)
    xsheet_fx: Optional[FxNode] = None
    outputs: list[FxNode] = field(default_factory=list)
    grid_dimension: int = 1


@dataclass
class Xsheet:
    columns: list[Column] = field(default_factory=list)
    splines: list[StageSpline] = field(default_factory=list)
    pegbars: list[StageObject] = field(default_factory=list)
    pegbar_grid_dimension: int = 1
    fx_dag: FxDag = field(default_factory=FxDag)


@dataclass
class Scene:
    version: tuple[int, int] = (0, 0)
    frame_count: int = 0
    generator: str = ""
    properties: SceneProperties = field(default_factory=SceneProperties)
    levels: list[Level] = field(default_factory=list)
    folders: list[LevelFolder] = field(default_factory=list)
    xsheet: Xsheet = field(default_factory=Xsheet)
    history: str = ""
    persist_table: dict[int, Any] = field(default_factory=dict)

    def get_level_by_id(self, persist_id: int) -> Optional[Level]:
        obj = self.persist_table.get(persist_id)
        return obj if isinstance(obj, Level) else None


_CHANNEL_TAGS = frozenset({"x", "y", "z", "so", "sx", "sy", "sc", "rot", "pos", "shx", "shy"})


def _infer_level_type(path: str, info_attrs: dict[str, str]) -> str:
    if info_attrs.get("type") == "s":
        return "TZI_XSHLEVEL"
    ext = Path(path).suffix.lower().lstrip(".")
    if ext in ("pli", "svg"):
        return "PLI_XSHLEVEL"
    if ext in ("tlv", "tzu", "tzp", "tzl"):
        return "TZP_XSHLEVEL"
    if ext == "tzi":
        return "TZI_XSHLEVEL"
    if ext == "mesh":
        return "MESH_XSHLEVEL"
    if ext == "tzm":
        return "META_XSHLEVEL"
    return "OVL_XSHLEVEL"


def _parse_version_attr(ver_str: str) -> tuple[int, int]:
    if "." not in ver_str:
        raise TStreamError(f"Invalid .tnz version attribute: {ver_str!r}")
    parts = ver_str.split(".", 1)
    return (int(parts[0]), int(parts[1]))


def _parse_camera(reader: TStreamReader) -> Camera:
    cam = Camera()
    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.is_self_closing:
            continue
        if tag.name == "cameraSize":
            cam.size = (reader.read_float(), reader.read_float())
            reader.match_end_tag()
        elif tag.name == "cameraRes":
            cam.res = (reader.read_int(), reader.read_int())
            reader.match_end_tag()
        elif tag.name == "cameraXPrevalence":
            cam.x_prevalence = bool(reader.read_int())
            reader.match_end_tag()
        elif tag.name == "interestRect":
            cam.interest_rect = (
                reader.read_int(),
                reader.read_int(),
                reader.read_int(),
                reader.read_int(),
            )
            reader.match_end_tag()
        else:
            reader.skip_current_tag()
    reader.match_end_tag()
    return cam


def _parse_output(reader: TStreamReader, name: str) -> OutputSettings:
    out = OutputSettings(name=name)
    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.is_self_closing:
            continue
        if tag.name == "range":
            out.frame_range = (reader.read_int(), reader.read_int())
            reader.match_end_tag()
        elif tag.name == "step":
            out.step = reader.read_int()
            reader.match_end_tag()
        elif tag.name == "shrink":
            out.shrink = reader.read_int()
            reader.match_end_tag()
        elif tag.name == "fps":
            out.fps = reader.read_float()
            reader.match_end_tag()
        elif tag.name == "path":
            out.path = reader.read_filepath()
            reader.match_end_tag()
        elif tag.name == "bpp":
            out.bpp = reader.read_int()
            reader.match_end_tag()
        elif tag.name == "gamma":
            out.gamma = reader.read_float()
            reader.match_end_tag()
        elif tag.name == "resquality":
            out.resquality = reader.read_int()
            reader.match_end_tag()
        elif tag.name == "fieldprevalence":
            out.field_prevalence = reader.read_int()
            reader.match_end_tag()
        elif tag.name == "timestretch":
            out.timestretch = (reader.read_float(), reader.read_float())
            reader.match_end_tag()
        elif tag.name == "offset":
            out.offset = reader.read_int()
            reader.match_end_tag()
        else:
            reader.skip_current_tag()
    reader.match_end_tag()
    return out


def _parse_properties(reader: TStreamReader) -> SceneProperties:
    props = SceneProperties()
    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.is_self_closing:
            continue
        if tag.name == "cameras":
            while not reader.eos():
                ctag = reader.match_tag()
                if ctag is None:
                    if not reader.read_token():
                        break
                    continue
                if ctag.name == "camera" and not ctag.is_self_closing:
                    props.cameras.append(_parse_camera(reader))
                elif not ctag.is_self_closing:
                    reader.skip_current_tag()
            reader.match_end_tag()
        elif tag.name == "outputs":
            while not reader.eos():
                otag = reader.match_tag()
                if otag is None:
                    if not reader.read_token():
                        break
                    continue
                if otag.name == "output" and not otag.is_self_closing:
                    oname = otag.attrs.get("name", "main")
                    props.outputs[oname] = _parse_output(reader, oname)
                elif not otag.is_self_closing:
                    reader.skip_current_tag()
            reader.match_end_tag()
        elif tag.name == "bgColor":
            props.bg_color = reader.read_pixel32()
            reader.match_end_tag()
        elif tag.name == "markers":
            props.markers = (reader.read_int(), reader.read_int())
            reader.match_end_tag()
        elif tag.name == "subsampling":
            props.subsampling = (reader.read_int(), reader.read_int())
            reader.match_end_tag()
        elif tag.name == "fieldguide":
            props.field_guide = (reader.read_int(), reader.read_float())
            reader.match_end_tag()
        elif tag.name == "hGuides":
            props.h_guides = [float(t) for t in reader.read_all_tokens()]
            reader.match_end_tag()
        elif tag.name == "vGuides":
            props.v_guides = [float(t) for t in reader.read_all_tokens()]
            reader.match_end_tag()
        else:
            reader.skip_current_tag()
    reader.match_end_tag()
    return props


def _parse_level(reader: TStreamReader, tag: TTag) -> Level:
    pid, existing, is_ref = reader.resolve_persist(tag)
    if is_ref and isinstance(existing, Level):
        return existing

    lvl = Level(persist_id=pid, tag=tag.name)
    reader.register_persist(pid, lvl)
    if tag.is_self_closing:
        return lvl

    if tag.name == "level":
        # Leading bare/quoted name before subtags
        if not reader.eos() and not reader.is_next_tag():
            lvl.name = reader.read_string()
        while not reader.eos():
            sub = reader.match_tag()
            if sub is None:
                if not reader.read_token():
                    break
                continue
            if sub.name == "info":
                lvl.info_attrs = dict(sub.attrs)
                if not sub.is_self_closing:
                    reader.skip_current_tag()
            elif sub.name == "path" and not sub.is_self_closing:
                lvl.path = reader.read_filepath()
                reader.match_end_tag()
            elif sub.name == "scannedPath" and not sub.is_self_closing:
                lvl.scanned_path = reader.read_filepath()
                reader.match_end_tag()
            elif not sub.is_self_closing:
                reader.skip_current_tag()
        lvl.level_type = _infer_level_type(lvl.path, lvl.info_attrs)

    elif tag.name == "childLevel":
        lvl.level_type = "CHILD_XSHLEVEL"
        while not reader.eos():
            sub = reader.match_tag()
            if sub is None:
                if not reader.read_token():
                    break
                continue
            if sub.name == "xsheet" and not sub.is_self_closing:
                lvl.child_xsheet = _parse_xsheet(reader)
            elif sub.name == "name" and not sub.is_self_closing:
                lvl.name = reader.read_string()
                reader.match_end_tag()
            elif not sub.is_self_closing:
                reader.skip_current_tag()

    elif tag.name == "soundLevel":
        lvl.level_type = "SND_XSHLEVEL"
        if not reader.eos() and not reader.is_next_tag():
            lvl.name = reader.read_string()
        while not reader.eos():
            sub = reader.match_tag()
            if sub is None:
                if not reader.read_token():
                    break
                continue
            if sub.name == "path" and not sub.is_self_closing:
                lvl.path = reader.read_filepath()
                reader.match_end_tag()
            elif not sub.is_self_closing:
                reader.skip_current_tag()

    elif tag.name == "paletteLevel":
        lvl.level_type = "PLT_XSHLEVEL"
        while not reader.eos():
            sub = reader.match_tag()
            if sub is None:
                if not reader.read_token():
                    break
                continue
            if sub.name == "path" and not sub.is_self_closing:
                lvl.path = reader.read_filepath()
                reader.match_end_tag()
            elif sub.name == "name" and not sub.is_self_closing:
                lvl.name = reader.read_string()
                reader.match_end_tag()
            elif not sub.is_self_closing:
                reader.skip_current_tag()

    elif tag.name == "soundTextLevel":
        lvl.level_type = "SND_TXT_XSHLEVEL"
        if not reader.eos() and not reader.is_next_tag():
            lvl.name = reader.read_string()
        while not reader.eos():
            sub = reader.match_tag()
            if sub is None:
                if not reader.read_token():
                    break
                continue
            if sub.name == "frame" and not sub.is_self_closing:
                lvl.frames_text.append(reader.read_string())
                reader.match_end_tag()
            elif sub.name == "type" and not sub.is_self_closing:
                reader.read_string()
                reader.match_end_tag()
            elif not sub.is_self_closing:
                reader.skip_current_tag()
    else:
        reader.skip_current_tag()
        return lvl

    reader.match_end_tag()
    return lvl


def _parse_folder(reader: TStreamReader, tag: TTag) -> LevelFolder:
    folder = LevelFolder(
        name=tag.attrs.get("name", ""),
        folder_type=tag.attrs.get("type", ""),
    )
    if tag.is_self_closing:
        return folder

    while not reader.eos():
        sub = reader.match_tag()
        if sub is None:
            if not reader.read_token():
                break
            continue
        if sub.name == "levels" and not sub.is_self_closing:
            while not reader.eos():
                ltag = reader.match_tag()
                if ltag is None:
                    if not reader.read_token():
                        break
                    continue
                pid = ltag.get_int_attr("id")
                if pid is not None:
                    folder.level_ids.append(pid)
                if not ltag.is_self_closing:
                    _parse_level(reader, ltag)
            reader.match_end_tag()
        elif sub.name == "folder":
            folder.subfolders.append(_parse_folder(reader, sub))
        elif not sub.is_self_closing:
            reader.skip_current_tag()

    reader.match_end_tag()
    return folder


def _parse_level_set(reader: TStreamReader) -> tuple[list[Level], list[LevelFolder]]:
    levels: list[Level] = []
    folders: list[LevelFolder] = []
    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.name == "levels" and not tag.is_self_closing:
            while not reader.eos():
                ltag = reader.match_tag()
                if ltag is None:
                    if not reader.read_token():
                        break
                    continue
                levels.append(_parse_level(reader, ltag))
            reader.match_end_tag()
        elif tag.name == "folder":
            folders.append(_parse_folder(reader, tag))
        elif not tag.is_self_closing:
            reader.skip_current_tag()
    reader.match_end_tag()
    return levels, folders


def _parse_fx_node(reader: TStreamReader, tag: TTag) -> FxNode:
    pid, existing, is_ref = reader.resolve_persist(tag)
    if is_ref and isinstance(existing, FxNode):
        return existing

    node = FxNode(tag=tag.name, persist_id=pid)
    reader.register_persist(pid, node)
    if tag.is_self_closing:
        return node

    while not reader.eos():
        sub = reader.match_tag()
        if sub is None:
            if not reader.read_token():
                break
            continue
        if sub.is_self_closing:
            continue
        if sub.name == "name":
            node.name = reader.read_string()
            reader.match_end_tag()
        elif sub.name == "fxId":
            node.fx_id = reader.read_string()
            reader.match_end_tag()
        elif sub.name == "numberId":
            node.number_id = reader.read_int()
            reader.match_end_tag()
        elif sub.name == "enabled":
            node.enabled = bool(reader.read_int())
            reader.match_end_tag()
        elif sub.name == "opened":
            node.opened = bool(reader.read_int())
            reader.match_end_tag()
        elif sub.name == "dagNodePos":
            node.dag_node_pos = (reader.read_float(), reader.read_float())
            reader.match_end_tag()
        elif sub.name == "paramsLinkedTo":
            if not reader.eos() and reader.is_next_tag():
                ptag = reader.match_tag()
                if ptag is not None:
                    node.params_linked_to = ptag.get_int_attr("id")
                    if not ptag.is_self_closing:
                        reader.skip_current_tag()
            reader.match_end_tag()
        elif sub.name == "ports":
            while not reader.eos():
                ptag = reader.match_tag()
                if ptag is None:
                    if not reader.read_token():
                        break
                    continue
                if ptag.is_self_closing:
                    node.ports[ptag.name] = None
                    continue
                upstream_id: Optional[int] = None
                while not reader.eos():
                    utag = reader.match_tag()
                    if utag is None:
                        if not reader.read_token():
                            break
                        continue
                    upstream_node = _parse_fx_node(reader, utag)
                    upstream_id = upstream_node.persist_id
                reader.match_end_tag()
                node.ports[ptag.name] = upstream_id
            reader.match_end_tag()
        else:
            reader.skip_current_tag()

    reader.match_end_tag()
    return node


def _parse_cell_marks(reader: TStreamReader) -> dict[int, list[int]]:
    marks: dict[int, list[int]] = {}
    while not reader.eos():
        mtag = reader.match_tag()
        if mtag is None:
            if not reader.read_token():
                break
            continue
        if mtag.name == "cellMark" and not mtag.is_self_closing:
            mid = mtag.get_int_attr("id", 0) or 0
            raw = reader.read_string()
            frames = [int(x) for x in raw.split() if x.lstrip("-").isdigit()]
            marks[mid] = frames
            reader.match_end_tag()
        elif not mtag.is_self_closing:
            reader.skip_current_tag()
    reader.match_end_tag()
    return marks


def _parse_column(reader: TStreamReader, tag: TTag, index: int) -> Column:
    pid, existing, is_ref = reader.resolve_persist(tag)
    if is_ref and isinstance(existing, Column):
        return existing

    col = Column(index=index, column_type=tag.name, persist_id=pid)
    reader.register_persist(pid, col)
    if tag.is_self_closing:
        return col

    if tag.name == "soundColumn":
        if reader.version < (1, 17):
            reader.skip_current_tag()
            return col
        col.volume = reader.read_float()
        level_count = reader.read_int()
        for _ in range(level_count):
            sctag = reader.match_tag()
            if sctag is None:
                break
            if sctag.name == "SoundCells" and not sctag.is_self_closing:
                start_off = reader.read_int()
                end_off = reader.read_int()
                start_frame = reader.read_int()
                lvl_id: Optional[int] = None
                if not reader.eos() and reader.is_next_tag():
                    ltag = reader.match_tag()
                    if ltag is not None:
                        lvl_id = ltag.get_int_attr("id")
                        if not ltag.is_self_closing:
                            _parse_level(reader, ltag)
                reader.match_end_tag()
                col.sound_cells.append(
                    SoundCell(
                        start_offset=start_off,
                        end_offset=end_off,
                        start_frame=start_frame,
                        level_id=lvl_id,
                    )
                )
            elif not sctag.is_self_closing:
                reader.skip_current_tag()
        if not reader.eos() and not reader.is_next_tag():
            col.status = reader.read_int()
        while not reader.eos():
            sub = reader.match_tag()
            if sub is None:
                if not reader.read_token():
                    break
                continue
            if sub.name == "cellMarks" and not sub.is_self_closing:
                col.cell_marks = _parse_cell_marks(reader)
            elif not sub.is_self_closing:
                reader.skip_current_tag()
        reader.match_end_tag()
        return col

    while not reader.eos():
        sub = reader.match_tag()
        if sub is None:
            if not reader.read_token():
                break
            continue
        if sub.is_self_closing:
            continue

        if sub.name == "status":
            col.status = reader.read_int()
            if col.status & 0x20:
                col.opacity = 128
            reader.match_end_tag()
        elif sub.name == "camerastand_opacity":
            col.opacity = reader.read_int()
            reader.match_end_tag()
        elif sub.name == "filter_color_id":
            col.filter_color_id = reader.read_int()
            reader.match_end_tag()
        elif sub.name == "cells":
            while not reader.eos():
                ctag = reader.match_tag()
                if ctag is None:
                    if not reader.read_token():
                        break
                    continue
                if ctag.name == "cell" and not ctag.is_self_closing:
                    if tag.name == "soundTextColumn":
                        row_range = reader.read_string()
                        fid_num = reader.read_int()
                        lvl_id = None
                        if not reader.eos() and reader.is_next_tag():
                            ltag = reader.match_tag()
                            if ltag is not None:
                                lvl_id = ltag.get_int_attr("id")
                                if not ltag.is_self_closing:
                                    _parse_level(reader, ltag)
                        if "-" in row_range:
                            parts = row_range.split("-", 1)
                            start_r = int(parts[0])
                            end_r = int(parts[1])
                            count = max(0, end_r - start_r + 1)
                        else:
                            start_r = int(row_range)
                            count = 1
                        col.cell_runs.append(
                            CellRun(
                                start_row=start_r,
                                count=count,
                                level_id=lvl_id,
                                start_fid=str(fid_num),
                                increment=0,
                            )
                        )
                    elif tag.name == "zeraryFxColumn":
                        r = reader.read_int()
                        n = reader.read_int()
                        col.cell_runs.append(CellRun(start_row=r, count=n))
                        reader.read_all_tokens()
                    else:
                        r = reader.read_int()
                        n = reader.read_int()
                        lvl_id = None
                        if reader.is_next_tag():
                            ltag = reader.match_tag()
                            if ltag is not None:
                                lvl_id = ltag.get_int_attr("id")
                                if not ltag.is_self_closing:
                                    _parse_level(reader, ltag)
                        fid = reader.read_string() if not reader.eos() else ""
                        inc = reader.read_int() if not reader.eos() else 0
                        col.cell_runs.append(
                            CellRun(
                                start_row=r,
                                count=n,
                                level_id=lvl_id,
                                start_fid=fid,
                                increment=inc,
                            )
                        )
                    reader.match_end_tag()
                elif not ctag.is_self_closing:
                    reader.skip_current_tag()
            reader.match_end_tag()
        elif sub.name == "fx":
            while not reader.eos():
                fxtag = reader.match_tag()
                if fxtag is None:
                    if not reader.read_token():
                        break
                    continue
                col.fx_node = _parse_fx_node(reader, fxtag)
            reader.match_end_tag()
        elif sub.name == "zeraryColumnFx":
            col.fx_node = _parse_fx_node(reader, sub)
        elif sub.name == "cellMarks":
            col.cell_marks = _parse_cell_marks(reader)
        else:
            reader.skip_current_tag()

    reader.match_end_tag()
    return col


def _parse_double_param(reader: TStreamReader) -> DoubleParam:
    param = DoubleParam()
    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.is_self_closing:
            continue
        if tag.name == "default":
            param.default = reader.read_float()
            reader.match_end_tag()
        elif tag.name == "cycle":
            tok = reader.read_token()
            param.cycle = tok not in ("0", "disabled", "false", "")
            reader.match_end_tag()
        elif tag.name == "keyframes":
            prev_seg_type: Optional[str] = None
            while not reader.eos():
                ktag = reader.match_tag()
                if ktag is None:
                    if not reader.read_token():
                        break
                    continue
                if ktag.is_self_closing:
                    continue
                seg = ktag.name
                if seg == "n":
                    reader.skip_current_tag()
                    continue

                kf = DoubleKeyframe(
                    seg_type=seg,
                    frame=0.0,
                    linked=ktag.attrs.get("lnk", "yes") != "no",
                    step=int(ktag.attrs.get("step", "1")),
                )

                # Optional <prev> subtag
                if reader.is_next_tag():
                    ptag = reader.peek_tag()
                    if ptag is not None and ptag.name == "prev":
                        ptag = reader.match_tag()
                        assert ptag is not None
                        if not ptag.is_self_closing:
                            ptoks = [float(t) for t in reader.read_all_tokens()]
                            reader.match_end_tag()
                            if len(ptoks) >= 1:
                                kf.prev_value = ptoks[0]
                            if len(ptoks) >= 3:
                                kf.speed_in = (ptoks[1], ptoks[2])
                            elif len(ptoks) == 2:
                                kf.speed_in = (ptoks[1], 0.0)

                if seg in ("C", "L", "Exp"):
                    kf.frame = reader.read_float()
                    kf.value = reader.read_float()
                elif seg == "S":
                    kf.frame = reader.read_float()
                    kf.value = reader.read_float()
                    sx = reader.read_float()
                    sy = reader.read_float()
                    kf.speed_out = (sx, sy)
                elif seg in ("E", "Ep"):
                    kf.frame = reader.read_float()
                    kf.value = reader.read_float()
                    sx = reader.read_float()
                    kf.speed_out = (sx, 0.0)
                elif seg == "Ex":
                    kf.frame = reader.read_float()
                    kf.expression = reader.read_string()
                    if not reader.eos():
                        kf.unit = reader.read_string()
                elif seg == "F":
                    kf.frame = reader.read_float()
                    kf.file_path = reader.read_filepath()
                    if not reader.eos():
                        kf.field_index = reader.read_int()
                    if not reader.eos():
                        kf.unit = reader.read_string()
                elif seg == "SimShape":
                    kf.frame = reader.read_float()
                    kf.value = reader.read_float()
                    kf.expression = reader.read_string()
                    if not reader.eos():
                        kf.similar_shape_offset = reader.read_float()
                else:
                    reader.read_all_tokens()

                # Consume any trailing tokens before end tag
                if not reader.eos():
                    reader.read_all_tokens()
                reader.match_end_tag()
                param.keyframes.append(kf)
                prev_seg_type = seg
            _ = prev_seg_type
            reader.match_end_tag()
        else:
            reader.skip_current_tag()
    reader.match_end_tag()
    return param


def _parse_spline(reader: TStreamReader, tag: TTag) -> StageSpline:
    pid, existing, is_ref = reader.resolve_persist(tag)
    if is_ref and isinstance(existing, StageSpline):
        return existing
    sp = StageSpline(persist_id=pid)
    reader.register_persist(pid, sp)
    if tag.is_self_closing:
        return sp

    if reader.version < (1, 16) and not reader.is_next_tag():
        toks = [float(t) for t in reader.read_all_tokens()]
        for i in range(0, len(toks) - 2, 3):
            sp.points.append((toks[i], toks[i + 1], toks[i + 2]))
        reader.match_end_tag()
        return sp

    while not reader.eos():
        sub = reader.match_tag()
        if sub is None:
            if not reader.read_token():
                break
            continue
        if sub.is_self_closing:
            continue
        if sub.name == "splineId":
            sp.spline_id = reader.read_int()
            reader.match_end_tag()
        elif sub.name == "name":
            sp.name = reader.read_string()
            reader.match_end_tag()
        elif sub.name == "isOpened":
            sp.is_opened = bool(reader.read_int())
            reader.match_end_tag()
        elif sub.name == "pos":
            sp.pos = (reader.read_float(), reader.read_float())
            reader.match_end_tag()
        elif sub.name == "stroke":
            count = reader.read_int()
            for _ in range(count):
                if reader.eos():
                    break
                sp.points.append((reader.read_float(), reader.read_float(), reader.read_float()))
            reader.read_all_tokens()
            reader.match_end_tag()
        else:
            reader.skip_current_tag()
    reader.match_end_tag()
    return sp


def _parse_pegbar(reader: TStreamReader, tag: TTag) -> StageObject:
    obj = StageObject(
        object_id=tag.attrs.get("id", ""),
        attrs=dict(tag.attrs),
    )
    if tag.is_self_closing:
        return obj

    while not reader.eos():
        sub = reader.match_tag()
        if sub is None:
            if not reader.read_token():
                break
            continue
        if sub.name == "parent":
            obj.parent_id = sub.attrs.get("id", "Table")
            obj.handle = sub.attrs.get("handle", "B")
            obj.parent_handle = sub.attrs.get("parentHandle", "B")
            if not sub.is_self_closing:
                reader.skip_current_tag()
            continue
        if sub.is_self_closing:
            continue

        if sub.name == "name":
            obj.name = reader.read_string()
            reader.match_end_tag()
        elif sub.name == "isOpened":
            obj.is_opened = bool(reader.read_int())
            reader.match_end_tag()
        elif sub.name == "center":
            cx = reader.read_float()
            cy = reader.read_float()
            neg_ox = reader.read_float()
            neg_oy = reader.read_float()
            obj.center = (cx, cy)
            # Spec: TOStream writes -m_offset.x, -m_offset.y; TIStream negates on load
            obj.offset = (-neg_ox, -neg_oy)
            reader.match_end_tag()
        elif sub.name == "status":
            obj.status = reader.read_int()
            reader.match_end_tag()
        elif sub.name == "noScaleZ":
            obj.no_scale_z = reader.read_int()
            reader.match_end_tag()
        elif sub.name == "splinep":
            if reader.is_next_tag():
                sptag = reader.match_tag()
                if sptag is not None:
                    obj.spline_id = sptag.get_int_attr("id")
                    if not sptag.is_self_closing:
                        _parse_spline(reader, sptag)
            reader.match_end_tag()
        elif sub.name in _CHANNEL_TAGS:
            obj.channels[sub.name] = _parse_double_param(reader)
        elif sub.name == "nodePos":
            obj.node_pos = (reader.read_float(), reader.read_float())
            reader.match_end_tag()
        elif sub.name == "camera":
            obj.camera = _parse_camera(reader)
        else:
            reader.skip_current_tag()

    reader.match_end_tag()
    return obj


def _parse_fx_dag(reader: TStreamReader) -> FxDag:
    dag = FxDag()
    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.is_self_closing:
            continue

        if tag.name == "internal":
            while not reader.eos():
                ftag = reader.match_tag()
                if ftag is None:
                    if not reader.read_token():
                        break
                    continue
                if ftag.name == "fxnode" and not ftag.is_self_closing:
                    while not reader.eos():
                        ntag = reader.match_tag()
                        if ntag is None:
                            if not reader.read_token():
                                break
                            continue
                        dag.internal.append(_parse_fx_node(reader, ntag))
                    reader.match_end_tag()
                elif not ftag.is_self_closing:
                    reader.skip_current_tag()
            reader.match_end_tag()

        elif tag.name == "terminal":
            while not reader.eos():
                ftag = reader.match_tag()
                if ftag is None:
                    if not reader.read_token():
                        break
                    continue
                if ftag.name == "fxnode" and not ftag.is_self_closing:
                    while not reader.eos():
                        ntag = reader.match_tag()
                        if ntag is None:
                            if not reader.read_token():
                                break
                            continue
                        node = _parse_fx_node(reader, ntag)
                        if node.persist_id is not None:
                            dag.terminal_ids.append(node.persist_id)
                    reader.match_end_tag()
                elif not ftag.is_self_closing:
                    reader.skip_current_tag()
            reader.match_end_tag()

        elif tag.name == "xsheet":
            while not reader.eos():
                ntag = reader.match_tag()
                if ntag is None:
                    if not reader.read_token():
                        break
                    continue
                dag.xsheet_fx = _parse_fx_node(reader, ntag)
            reader.match_end_tag()

        elif tag.name == "output":
            while not reader.eos():
                ntag = reader.match_tag()
                if ntag is None:
                    if not reader.read_token():
                        break
                    continue
                dag.outputs.append(_parse_fx_node(reader, ntag))
            reader.match_end_tag()

        elif tag.name == "grid_dimension":
            dag.grid_dimension = reader.read_int()
            reader.match_end_tag()
        else:
            reader.skip_current_tag()

    reader.match_end_tag()
    return dag


def _parse_xsheet(reader: TStreamReader) -> Xsheet:
    xsh = Xsheet()
    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.is_self_closing:
            continue

        if tag.name == "columns":
            col_idx = 0
            while not reader.eos():
                ctag = reader.match_tag()
                if ctag is None:
                    if not reader.read_token():
                        break
                    continue
                xsh.columns.append(_parse_column(reader, ctag, col_idx))
                col_idx += 1
            reader.match_end_tag()

        elif tag.name == "pegbars":
            while not reader.eos():
                ptag = reader.match_tag()
                if ptag is None:
                    if not reader.read_token():
                        break
                    continue
                if ptag.is_self_closing:
                    continue
                if ptag.name == "splines":
                    while not reader.eos():
                        stag = reader.match_tag()
                        if stag is None:
                            if not reader.read_token():
                                break
                            continue
                        xsh.splines.append(_parse_spline(reader, stag))
                    reader.match_end_tag()
                elif ptag.name == "pegbar":
                    xsh.pegbars.append(_parse_pegbar(reader, ptag))
                elif ptag.name == "grid_dimension":
                    xsh.pegbar_grid_dimension = reader.read_int()
                    reader.match_end_tag()
                else:
                    reader.skip_current_tag()
            reader.match_end_tag()

        elif tag.name == "fxnodes":
            xsh.fx_dag = _parse_fx_dag(reader)
        else:
            reader.skip_current_tag()

    reader.match_end_tag()
    return xsh


def parse_tnz_stream(reader: TStreamReader) -> Scene:
    """Parse a .tnz scene from an initialized TStreamReader."""
    root = reader.match_tag()
    if root is None or root.name not in ("tnz", "tab"):
        got = root.name if root else None
        raise TStreamError(f"Expected <tnz> or <tab> root tag, got {got!r}")

    ver_str = root.attrs.get("version", "0.0")
    version = _parse_version_attr(ver_str)
    reader.version = version

    scene = Scene(
        version=version,
        frame_count=root.get_int_attr("framecount", 0) or 0,
    )
    if root.is_self_closing:
        scene.persist_table = reader.persist_table
        return scene

    while not reader.eos():
        tag = reader.match_tag()
        if tag is None:
            if not reader.read_token():
                break
            continue
        if tag.is_self_closing:
            continue

        if tag.name == "generator":
            scene.generator = reader.read_string()
            rest = reader.read_all_tokens()
            if rest:
                scene.generator = " ".join([scene.generator, *rest])
            reader.match_end_tag()
        elif tag.name == "properties":
            scene.properties = _parse_properties(reader)
        elif tag.name == "levelSet":
            scene.levels, scene.folders = _parse_level_set(reader)
        elif tag.name == "xsheet":
            scene.xsheet = _parse_xsheet(reader)
        elif tag.name == "history":
            parts: list[str] = []
            while not reader.eos():
                s = reader.read_string()
                if not s:
                    break
                parts.append(s)
            scene.history = "".join(parts)
            reader.match_end_tag()
        else:
            reader.skip_current_tag()

    reader.match_end_tag()
    scene.persist_table = reader.persist_table
    return scene


def parse_tnz_str(text: str) -> Scene:
    """Parse a .tnz scene from a string."""
    return parse_tnz_stream(TStreamReader(text))


def parse_tnz_bytes(data: bytes) -> Scene:
    """Parse a .tnz scene from raw bytes (plaintext or TABc/TNZC compressed)."""
    return parse_tnz_stream(TStreamReader.from_bytes(data))


def parse_tnz(path: Union[str, Path]) -> Scene:
    """Parse a .tnz scene file from disk."""
    return parse_tnz_stream(TStreamReader.from_path(path))
