# pyopentoonz

Lightweight, zero-required-external-dependency Python 3 parser library for OpenToonz file formats:

- **`.tnz`** — Toonz Scene files (camera, outputs, levels, Xsheet columns & RLE cells, stage pegbar hierarchy & `TDoubleKeyframe` curves, FX DAG topology)
- **`.tpl`** — Toonz Palette files (styles, flags, Studio Palette global/original names, pages, shortcuts, lock, animation keyframes)
- **`.pli`** — PaperLess Image binary vector levels (`PLIM`/`MILP`, dynamic Sign-Magnitude integers, quadratic Bézier strokes with thickness, palette styles, groups, intersection data)
- **`.tlv`** — Toonz Raster multi-frame containers (`TLV10B1a`..`TLV15B1a`, frame/icon offset tables, v15 UTF-8 suffixes, pure-Python LZO1X-1 decompression, `TPixelCM32` ink/paint/tone unpacking)
- **`.tzp` / `.tzu` / `.plt`** — Legacy TIFF private tag reader (`34750`..`34753`)

## Installation

```bash
pip install -e ./tools/pyopentoonz
```

No external packages are required. Optional C acceleration is automatically used if `python-lzo` (for `.tlv`) or `lz4` (for legacy `TABc`/`TNZC` compressed `.tnz`/`.tpl`) is installed.

## Python API

```python
from pyopentoonz import parse_tnz, parse_tpl, parse_pli, parse_tlv, parse_tzp_tiff_tags

palette = parse_tpl("skin.tpl")
print(palette.version, len(palette.styles), palette.styles[1].rgba)

pli = parse_pli("circle.pli")
print(pli.version, len(pli.frames), len(pli.frames[0].strokes[0].curves))

scene = parse_tnz("scene.tnz")
print(scene.version, scene.frame_count, len(scene.xsheet.columns))

tlv = parse_tlv("A.tlv")
pixels = tlv.frames["1"].unpack_pixels()  # list of (ink, paint, tone)

tzp = parse_tzp_tiff_tags("A.0001.tzp")
print(tzp.canvas_size, tzp.n_colors, tzp.n_pencils)
```

## CLI

```bash
python3 -m pyopentoonz inspect path/to/file.pli
python3 -m pyopentoonz inspect path/to/skin.tpl --json
```

## Running Tests

```bash
# Synthetic unit tests only (no OpenToonz checkout required)
python3 -m unittest discover -s tests -v

# Include real OpenToonz asset tests (9 .tpl + 84 .pli files)
OPENTOONZ_STUFF_DIR=/path/to/OpenToonz/stuff python3 -m unittest discover -s tests -v
# Alternatively: OPENTOONZ_REPO=/path/to/OpenToonz
```

## Known Limitations

- Legacy LZ4-compressed `.tnz`/`.tpl` containers (`TABc`/`TNZC`) require the optional `lz4` package (`pip install lz4`).
- Exotic/custom `TColorStyle` tag IDs (beyond solid, texture, cleanup, and MyPaint styles) and `TFx` plugin parameters are preserved as raw payloads or skipped rather than fully decoded.
- Project path aliases (`+drawings/`, `+extras/`, etc.) are returned verbatim without resolving `*_otprj.xml`.
