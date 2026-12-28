---
name: opentoonz-architecture
description: >-
  Source-verified architecture guide and codebase navigation skill for
  OpenToonz (opentoonz/opentoonz, C++/Qt5/OpenGL, ~905k LOC). Use when
  investigating OpenToonz subsystems, planning C++ features or bug fixes,
  developing FX plugins, interactive tools, UI panels, or headless tcomposer
  render pipelines. Routes progressively to detailed subsystem docs without
  bloating context.
license: MIT
metadata:
  baseline_commit: "376c65e"
  version: "2.1.1"
---

# OpenToonz Architecture Navigation Skill

Use this skill to orient quickly in the `opentoonz/opentoonz` codebase (`toonz/sources/`, 2,282 files / 905,516 LOC at commit `376c65e`) before reading raw C++ files.

## Progressive Disclosure Rule (Conserve Context!)

**Do NOT load all subsystem docs at once** (~1.05 MB total). Always:
1. Start with the routing table below to identify the **1 or 2 relevant subsystem docs**.
2. Read only the needed sections of those docs (using line ranges or targeted search).
3. Verify symbols directly in the live OpenToonz repository before editing code.

## Subsystem Routing Table

> **Path Resolution Note**: The `../../` relative links below work out of the box when this repository is installed as a **whole-repo plugin** (recommended). If you installed only `skills/opentoonz-architecture/` as a standalone skill (e.g. via `npx skills add ... --skill opentoonz-architecture` or single-folder copy), `../../` local files will not exist; fall back to fetching `https://github.com/haichangjyue/OpenToonz-Architecture-Doc/blob/main/<filename>` (replacing `../../` with that base URL).

| Task / Question Domain | Read This Doc (relative to repo root) | Key Symbols & Modules |
| :--- | :--- | :--- |
| Global layering, CMake link rules, cross-module flows | `../../00-architecture-overview.md` | 6-layer DAG, `CMakeLists.txt`, 3 end-to-end pipelines |
| Smart pointers, pixels, rasters, vectors, memory cache, threads, keyframe params, plastic mesh math | `../../01-foundation-core.md` | `TSmartObject`, `TRasterT`, `TPixelCM32`, `TVectorImage`, `TImageCache`, `TBigMemoryManager`, `TRenderer`, `TDoubleParam`, `tnzext` |
| Scene graph, Xsheet/columns/cells, levels, palettes, Stage preview, `.tnz` I/O, Undo, Handles | `../../02-scene-and-animation-engine.md` | `ToonzScene`, `TXsheet`, `TXshSimpleLevel`, `TStageObjectTree`, `Stage::visit`, `FxDag`, `TUndoManager`, `T*Handle` |
| Built-in FX nodes, GLSL shaders, external `.plugin` C ABI, color styles, image/video/audio codecs | `../../03-fx-and-media-io.md` | `TRasterFx`, `TStandardRasterFx`, `TPassiveCacheManager`, `ShaderFx`, `toonzqt/pluginhost.*`, `TLevelReader/Writer`, FFmpeg |
| Drawing/editing tools, tablet input smoothing, tool properties, Plastic tool | `../../04-interactive-tools.md` | `TTool`, `TTool::Application`, `TToolViewer`, `TInputManager`, `TInputModifier`, `TModifierSmooth`, `TPropertyGroup`, `PlasticTool` |
| Main window, Rooms/Panels docking, shortcuts/commands, Qt views, Stop Motion | `../../05-ui-and-application-shell.md` | `TApp`, `MainWindow`, `Room`, `TPanel`, `TPanelFactory`, `CommandManager`, `SceneViewer`, `XsheetViewer`, `stopmotion` |
| Render farm, headless CLI rendering, batch cleanup, format conversion, 32-bit bridge, thumbnails | `../../06-render-farm-and-cli-tools.md` | `TFarmController`, `TFarmServer`, `TFarmTaskGroup`, `tcomposer`, `tcleanup`, `tconverter`, `t32bitsrv`, `toonzpreview` |
| Scan cleanup HSV separation, polygonization, 3D straight skeleton, centerline vectorization | `../../07-algo-cleanup-and-centerline-vectorization.md` | `TCleanupper`, `TCleanupStyle`, `tcenterlinepolygonizer`, `tcenterlineskeletonizer`, `SequenceConverter`, `TStroke` |
| `TPixelCM32` bitfields, palette LUT blending, anti-aliased flood fill, two-stage Autoclose | `../../08-algo-tlv-palette-and-antialiased-fill.md` | `TPixelCM32`, `tropcm`, `TRop::fill`, `AreaFiller`, `Autoclose`, `RefImageGuard` |
| Plastic mesh triangulation, two-stage ARAP KKT math, `SuperLU` solve, geodesic SO, tiled GL textures | `../../09-algo-plastic-mesh-deformation.md` | `tcg::gluTriangulate`, `PlasticDeformer`, `tlin::superlu`, `PlasticDeformerStorage`, `MeshTexturizer` |
| `.tnz` scene XML schema, `TIStream`/`TOStream` lexer, `.tpl` palette grammar & keyframes | `../../10-format-tnz-and-tpl-spec.md` | `TIStream`, `TOStream`, `ToonzScene`, `TXsheet`, `TDoubleKeyframe`, `TPalette` |
| `.tlv` (TZL) binary container, LZO1X-1 frames, `.tzp` TIFF private tags, `.pli` (PLIM) vector chunks | `../../11-format-tlv-and-pli-binary-spec.md` | `TLV14B1a`/`TLV15B1a`, `lzo1x_1`, `toonztags.h` (`34750`..`34753`), `PLIM`, `PliTag`, `THICK_QUADRATIC_CHAIN_GOBJ` |
| Inspecting/parsing `.tnz`/`.tpl`/`.pli`/`.tlv`/`.tzp` files from Python or CLI | `../../tools/pyopentoonz/README.md` | `pyopentoonz` (`parse_tnz`, `parse_tpl`, `parse_pli`, `parse_tlv`, `python3 -m pyopentoonz inspect`) |
| Vector planar graph, quartic Bezier intersections, `TRegion` holes, vector Autoclose, GLU tessellation | `../../12-algo-vector-regions-and-planar-graph.md` | `tcomputeregions`, `TRegion`, `TL2LAutocloser`, `OutlineRegionProp`, `TglTessellator` |
| Vector auto-inbetweening, global affine optimal pivot, corner matching, traditional 2D easing | `../../13-algo-vector-inbetweening.md` | `TInbetween`, `detectCorners`, `findBestSolution`, `TInbetween::interpolation`, `transferColors` |
| Hand-drawn input smoothing, `TTrack` dual tracks, `TModifierSmooth`, `libmypaint` CM32 brush rendering | `../../14-algo-input-smoothing-and-mypaint-brush.md` | `TInputManager`, `TTrack`, `TModifierSmooth`, `TMyPaintBrushStyle`, `MyPaintToonzBrush`, `putOnRasterCM` |

## Non-Negotiable Architecture Guardrails (Verified in Source)

1. **Preserve the strict CMake DAG (no circular links)**:
   - `tnzcore` <- `tnzbase` <- `tnzext` <- `toonzlib` <- (`tnzstdfx`, `colorfx`, `image`, `sound`, `tfarm`) <- `toonzqt` <- `tnztools` <- `OpenToonz`.
   - Never link `toonz` (`TApp`) from `tnztools` or `toonzlib`. Use `TTool::Application` / `TToolViewer` bridges (`GLInvalidateRect` / `GLInvalidateAll`) and `toonzlib` `QObject` Handles (`notify*Changed()`).
2. **Avoid these 8 common codebase misconceptions**:
   - `toonz/sources/tnzcore/` contains **only `CMakeLists.txt`**; its actual C++ sources live in `toonz/sources/common/`.
   - There is **no `Stage::VectorPainter`**; vector rendering is dispatched via `onVectorImage()` inside `Stage::RasterPainter` / `OpenGlPainter`.
   - The **external FX plugin host** (pure C ABI: `toonz_plugin.h`, `toonz_hostif.h`, `toonz_params.h`) lives in **`toonzqt/pluginhost.{h,cpp}`**, not `stdfx` or `toonzlib`.
   - **FFmpeg integration** (`image/ffmpeg/`, `sound/ffmpeg/`) invokes external `ffmpeg`/`ffprobe` binaries via `QProcess`, not linked `libav*` libraries.
   - `mousedragfilter` is a **macOS-only Objective-C++ event filter** (67 LOC); cross-platform stroke smoothing lives in `tnztools` (`TInputManager`, `TInputModifier`, `TModifierSmooth`).
   - `toonzfarm/tfarmclient` is **legacy and excluded from CMake**; the active farm UI is inside `toonz` (`BatchesController`, `TasksViewer`, `BatchServersViewer`).
   - `stopmotion/` has no standalone `CMakeLists.txt`; it is compiled directly into `OpenToonz` on 64-bit builds.
   - `toonzpreview` is a **Windows Explorer COM thumbnail DLL** (`IThumbnailProvider`), not a scene renderer; `t32bitsrv` is a 32-bit Win/macOS IPC bridge skipped on 64-bit Linux.
3. **UI & Undo Hygiene**:
   - Every mutation to `TXsheet` / `TXshLevel` / `TPalette` should push a `TUndo` subclass to `TUndoManager` and emit the matching Handle signal (`notifyXsheetChanged()`, `notifyImageChanged()`, etc.) in both `redo()` and `undo()`.
   - New `TPanel` subclasses should lazily connect/disconnect `TApp` Handle signals in `showEvent()` / `hideEvent()` to avoid background UI churn.
   - Headless Linux `tcomposer` runs require `QT_QPA_PLATFORM=offscreen` or `xvfb-run` because `tcomposer` instantiates `QApplication`.
