"""Command-line interface for pyopentoonz (`python3 -m pyopentoonz inspect <file> [--json]`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .pli import parse_pli
from .tlv import parse_tlv, parse_tzp_tiff_tags
from .tnz import parse_tnz
from .tpl import parse_tpl


def inspect_file(path: Path) -> dict[str, Any]:
    """Auto-detect OpenToonz format by extension/magic and return a structured summary dict."""
    ext = path.suffix.lower()
    if ext == ".tpl":
        pal = parse_tpl(path)
        return {
            "format": "tpl",
            "path": str(path),
            "version": list(pal.version),
            "global_name": pal.global_name,
            "persist_id": pal.persist_id,
            "locked": pal.locked,
            "style_count": len(pal.styles),
            "page_count": len(pal.pages),
            "pages": [{"name": p.name, "count": len(p.indices)} for p in pal.pages],
            "animated_styles": len(pal.animation),
            "sample_styles": [
                {"id": s.style_id, "name": s.name, "tag_id": s.tag_id, "rgba": list(s.rgba)}
                for s in pal.styles[:5]
            ],
        }

    if ext == ".tnz":
        sc = parse_tnz(path)
        cam = sc.properties.cameras[0] if sc.properties.cameras else None
        main_out = sc.properties.outputs.get("main")
        return {
            "format": "tnz",
            "path": str(path),
            "version": list(sc.version),
            "generator": sc.generator,
            "frame_count": sc.frame_count,
            "camera_res": list(cam.res) if cam else None,
            "camera_dpi": [round(cam.dpi[0], 2), round(cam.dpi[1], 2)] if cam else None,
            "fps": main_out.fps if main_out else None,
            "level_count": len(sc.levels),
            "column_count": len(sc.xsheet.columns),
            "pegbar_count": len(sc.xsheet.pegbars),
            "fx_internal_count": len(sc.xsheet.fx_dag.internal),
            "fx_output_count": len(sc.xsheet.fx_dag.outputs),
        }

    if ext == ".pli":
        pli = parse_pli(path)
        total_strokes = sum(len(f.strokes) for f in pli.frames)
        total_curves = sum(len(s.curves) for f in pli.frames for s in f.strokes)
        return {
            "format": "pli",
            "path": str(path),
            "magic": pli.magic,
            "version": list(pli.version),
            "creator": pli.creator,
            "autoclose_tolerance": round(pli.autoclose_tolerance, 4),
            "frame_count": len(pli.frames),
            "style_count": len(pli.styles),
            "palette_pages": pli.palette_pages,
            "total_strokes": total_strokes,
            "total_curves": total_curves,
            "frames": [
                {
                    "frame_id": f.frame_id,
                    "strokes": len(f.strokes),
                    "precision_scale": f.precision_scale,
                    "intersections": len(f.intersections),
                }
                for f in pli.frames[:10]
            ],
        }

    if ext == ".tlv":
        tlv = parse_tlv(path, decode_frames=False)
        return {
            "format": "tlv",
            "path": str(path),
            "magic": tlv.magic,
            "version": tlv.version,
            "creator": tlv.creator,
            "size": list(tlv.size),
            "codec": tlv.codec,
            "frame_count": tlv.frame_count,
            "frame_ids": [f.frame_id for f in tlv.frame_table[:20]],
        }

    if ext in (".tzp", ".tzu", ".plt"):
        info = parse_tzp_tiff_tags(path)
        return {
            "format": ext.lstrip("."),
            "path": str(path),
            "endian": info.endian,
            "size": [info.width, info.height],
            "canvas_size": list(info.canvas_size),
            "savebox_origin": list(info.savebox_origin),
            "bits_per_sample": info.bits_per_sample,
            "compression": info.compression,
            "is_toonz1_compressed": info.is_toonz1_compressed,
            "n_colors": info.n_colors,
            "n_pencils": info.n_pencils,
            "has_color_names": bool(info.toonz_color_names),
            "has_history": bool(info.toonz_history),
        }

    raise ValueError(f"Unsupported OpenToonz file extension: {ext!r}")


def _format_human(summary: dict[str, Any]) -> str:
    lines = [f"Format : {summary['format'].upper()}", f"Path   : {summary['path']}"]
    for key, val in summary.items():
        if key in ("format", "path"):
            continue
        lines.append(f"{key:20s}: {val}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pyopentoonz",
        description="Inspect OpenToonz .tnz, .tpl, .pli, .tlv, and .tzp/.tzu/.plt files.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_inspect = sub.add_parser("inspect", help="Inspect an OpenToonz file")
    p_inspect.add_argument("file", type=Path, help="Path to OpenToonz file")
    p_inspect.add_argument("--json", action="store_true", help="Output valid JSON")

    args = parser.parse_args(argv)
    if args.command == "inspect":
        try:
            summary = inspect_file(args.file)
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        else:
            print(_format_human(summary))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
