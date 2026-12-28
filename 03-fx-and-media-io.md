# 03 - 特效节点图与媒体 I/O 管线

> 分析范围：`toonz/sources/stdfx/`、`toonz/sources/colorfx/`、`toonz/sources/image/`、`toonz/sources/sound/`、`plugins/` 以及 `toonz/sources/include/` 与相关 `CMakeLists.txt`。本文按当前仓库真实源码描述；特别注意，外部 FX 插件宿主并不在 `stdfx/` 下，而是位于 `toonz/sources/toonzqt/pluginhost.*`，SDK 头文件也位于 `toonz/sources/toonzqt/`。

## 1. 子系统定位与职责边界

### 1.1 五个子系统的职责

| 子系统 / 构建目标 | 主要目录与入口 | 在整体架构中的职责 | 关键边界 |
|---|---|---|---|
| `stdfx` / `tnzstdfx` | `toonz/sources/stdfx/`；`stdfx.h`、`stdfx.cpp`、`iwa_*.cpp`、`ino_*.cpp`、`igs_*.cpp`、`shaderfx.cpp` | OpenToonz 内置标准特效节点库。提供图像滤镜、生成器、合成/混合、粒子、Iwa 系列、OpenGL/GLSL Shader FX 等 `TRasterFx` 派生实现；通过 `FX_PLUGIN_IDENTIFIER` 注册到 `TFxFactory` | 不实现插件宿主；不直接链接 `image`、`sound`、`colorfx`。通过 `tnzcore` / `tnzbase` / `toonzlib` 使用渲染核心、缓存、媒体抽象 |
| `colorfx` | `toonz/sources/colorfx/`；`colorfx.cpp`、`strokestyles.*`、`regionstyles.*`、`rasterstyles.*`、`flowlinestrokestyle.*` | 具体颜色/笔刷风格实现库：`TColorStyle` 的描边风格、区域风格、光栅风格及渐变/纹理类风格。`initColorFx()` 将具体风格实例声明到 `TColorStyle` 的独立注册表 | `TColorStyle` 基类和注册表实现在 `tnzcore` 的 `toonz/sources/common/tvrender/tcolorstyles.cpp`；`colorfx` 只提供具体派生类和 `initColorFx()`。与 FX DAG 无关 |
| `image` / `image` | `toonz/sources/image/`；`tiio.cpp`、`CMakeLists.txt` 及各格式子目录 | 图像、序列、视频编解码库。实现 `Tiio::Reader` / `Tiio::Writer`、`TLevelReader` / `TLevelWriter`、`TImageReader` / `TImageWriter` 及其工厂函数；`initImageIo()` 负责按扩展名注册格式 | 基础抽象和分派在 `tnzcore`（`common/timage_io/timage_io.cpp`、`tlevel_io.cpp`）及 `common/tiio/tiio.cpp`；`image` 提供具体格式实现和 `initImageIo()` 注册入口。它不直接依赖 `stdfx` / `colorfx` |
| `sound` / `sound` | `toonz/sources/sound/`；`tsio.cpp`、`wav/`、`aiff/`、`raw/`、`ffmpeg/` | 音频读写库。实现 `TSoundTrackReader` / `TSoundTrackWriter` 具体格式；`initSoundIo()` 按扩展名注册 WAV/AIFF/RAW 及 FFmpeg 音频读取器 | 音频基类、查找表和 `TSoundTrackReaderP` / `TSoundTrackWriterP` 在 `tnzcore` 的 `toonz/sources/common/tsound/tsound_io.cpp`；`sound` 依赖 `toonzlib` 的 `ThirdParty` 调起外部 FFmpeg |
| `plugins` + 宿主 | `plugins/blur/`、`plugins/geom/`、`plugins/multiplugin/`、`plugins/utils/`；宿主在 `toonz/sources/toonzqt/pluginhost.*` | 外部 C/C++ FX 插件 SDK 与示例插件。插件是独立编译的 `.plugin` 动态库，通过 C ABI 结构体和宿主接口表与 OpenToonz 交互 | SDK 头文件 `toonz_plugin.h`、`toonz_hostif.h`、`toonz_params.h` 在 `toonz/sources/toonzqt/`；插件宿主和接口桥接在 `toonzqt`；`plugins/` 不含宿主实现 |

### 1.2 与底层库及第三方依赖的关系

`toonz/sources/CMakeLists.txt` 的构建顺序为：

```text
tnzcore -> tnzbase -> tnzext -> toonzlib -> tfarm -> stdfx -> sound -> colorfx -> image -> toonzqt -> tnztools -> ...
```

主要目标依赖如下：

- `tnzcore`（`toonz/sources/tnzcore/CMakeLists.txt`）
  - 提供持久化与引用计数（`TPersist`、`TSmartObject`）、光栅/矢量/音频基础类型、`TImageReader` / `TImageWriter`、`TLevelReader` / `TLevelWriter`、`TSoundTrackReader` / `TSoundTrackWriter`、`TColorStyle` 基类与注册表、`Tiio` 注册表，以及 `TPixel` / `TRaster` / `TPalette` / `TTile` 等核心数据结构。
  - `Tiio::defineStd()` 在 `toonz/sources/common/tiio/tiio_std.cpp` 中注册了 JPG/JPEG、BMP 的默认实现；这也是 `toonz/sources/image/bmp/` 中旧实现没有被 `image` 目标编入的原因。
  - 链接 Qt5 Core/OpenGL/Network/Multimedia、GL/GLUT、zlib、libjpeg、LZ4 等。
- `tnzbase`（`toonz/sources/tnzbase/CMakeLists.txt`）
  - 提供 FX 与渲染核心：`TFx`、`TFxPort`、`TRasterFx`、`TZeraryFx`、`TGeometryFx`、`TFxCacheManager`、`TPassiveCacheManager`、`TPredictiveCacheManager`、`TRenderer`、`TRenderSettings` 等。
  - 链接 `tnzcore` 与 Qt5 Core/Gui。
- `tnzext`（`toonz/sources/tnzext/CMakeLists.txt`）
  - 提供塑性变形、变形器、线性代数与 SuperLU/OpenBLAS 支持；`toonzlib` 与 `toonzqt` 依赖它。`stdfx` 的 CMake 列表不直接列出 `tnzext`，而是通过 `toonzlib` 的依赖链间接可见。
- `toonzlib`（`toonz/sources/toonzlib/CMakeLists.txt`）
  - 提供场景与 Xsheet 层：`FxDag`（`toonz/sources/toonzlib/fxdag.cpp`）、`scenefx.cpp`、`tcolumnfx.cpp`、`movierenderer.cpp`、`ThirdParty`（`toonz/sources/toonzlib/thirdparty.cpp`）等。
  - 链接 `tnzcore`、`tnzbase`、`tnzext`，以及 Qt5 Core/Gui/OpenGL/Script/Multimedia、GL/GLUT/GLEW 等。
- `tnzstdfx`（`toonz/sources/stdfx/CMakeLists.txt`）
  - 目标名 `tnzstdfx`，类型为 `SHARED`。
  - `target_link_libraries`：`Qt5::Core Qt5::Gui Qt5::OpenGL ${GL_LIB} ${GLEW_LIB} ${TNZLIBS} ${PTHREAD_LIBRARY}`，其中 `TNZLIBS` 由 `_find_toonz_library(TNZLIBS "tnzcore;tnzbase;toonzlib")` 展开。
  - 定义 `TNZSTDFX_EXPORTS`、`_USRDLL`；当存在 `GLEW` 时加入 GLEW 头文件；当 `OpenCV_FOUND` 时追加 `OpenCV_LIBS`，并将 `iwa_bloomfx.cpp` / `iwa_bloomfx.h` 条件加入源文件列表。`naru_lazybrush.cpp` 固定位于 `SOURCES` 中并直接包含 OpenCV 头文件。
  - `toonz/sources/CMakeLists.txt` 在 64 位平台执行 `find_package(OpenCV REQUIRED)`（Linux 下直接 required，Windows/macOS 要求 4.1），因此 Iwa/GLEW 相关构建通常带有 OpenCV 和 GLEW 依赖。
- `colorfx`（`toonz/sources/colorfx/CMakeLists.txt`）
  - 目标名 `colorfx`，`SHARED`；定义 `COLORFX_EXPORTS`、`USE_MESA`。
  - 链接 `Qt5::Core Qt5::Gui ${GL_LIB}` 与 `tnzcore;tnzbase`。它不链接 `tnzstdfx`、`image` 或 `toonzlib`。
- `image`（`toonz/sources/image/CMakeLists.txt`）
  - 目标名 `image`，`SHARED`；定义 `IMAGE_EXPORTS`、`TNZIMAGE_DLL`。
  - 链接 `Qt5::Core Qt5::Gui Qt5::Network`、`${Z_LIB}`、`${GLUT_LIB}`、`${GL_LIB}`、`${JPEG_LIB}`、`${TIFF_LIB}`、`${PNG_LIB}`，以及 `tnzcore;tnzbase;toonzlib`。
  - 头文件目录加入 `tinyexr`、`libjpeg`、`libpng`、`libtiff` 等；EXR 使用仓库内 `toonz/sources/image/exr/tinyexr_otmod.h` 与 `thirdparty/tinyexr`。
  - `ffmpeg` 子目录本身不链接 `libav*`，只通过 `QProcess` 调用外部 `ffmpeg` / `ffprobe`（详见 4.3.3）。
- `sound`（`toonz/sources/sound/CMakeLists.txt`）
  - 目标名 `sound`，`SHARED`；定义 `SOUND_EXPORTS`。
  - 源文件列表只包含 `tsio.cpp`、`tsioutils.cpp`、`wav/tsio_wav.cpp`、`aiff/tsio_aiff.cpp`、`raw/tsio_raw.cpp`、`ffmpeg/tsio_ffmpeg.cpp`。`toonz/sources/sound/mp3/` 目录仍存在，但未纳入该 CMake 目标。
  - 链接 `Qt5::Core` 与 `tnzcore;tnzbase;toonzlib`。
- `toonzqt` 与 `OpenToonz`
  - `toonzqt` 的 `CMakeLists.txt` 将 `pluginhost.cpp`、`plugin_*_interface.cpp` 等编译进 `toonzqt`；`toonzqt` 链接 `tnzcore;tnzbase;tnzext;toonzlib;sound`。
  - `toonz/sources/toonz/CMakeLists.txt` 中 `OpenToonz` 链接 `tnzcore tnzbase toonzlib colorfx tnzext image sound toonzqt tnztools tnzstdfx tfarm`，并在启动时调用 `initImageIo()`、`initSoundIo()`、`initStdFx()`、`initColorFx()`（`toonz/sources/toonz/main.cpp`）。
- 外部插件 `plugins/*`
  - `plugins/blur/CMakeLists.txt`、`plugins/geom/CMakeLists.txt`、`plugins/multiplugin/CMakeLists.txt` 都设置 `PLUGINSDK_ROOT ../../toonz/sources/toonzqt`，将 `toonz_plugin.h`、`toonz_hostif.h` 加入头文件；目标为 `SHARED`，`PREFIX ""`、`SUFFIX ".plugin"`。
  - 插件不链接 `tnzcore` / `tnzbase` 等 OpenToonz 库，仅依赖 C ABI 结构体、宿主函数表和标准 C++ 运行库。

**GPU/OpenCL 说明**：在当前 `stdfx`、`tnzbase`、`toonzlib`、`include` 源码中未检索到 OpenCL 调用或 `cl_*` API；当前 GPU 相关实现是 OpenGL/GLSL 路径：

- `toonz/sources/stdfx/shaderfx.cpp`：`ShaderFx` 基于 `ShaderInterface` 与 `ShadingContext`，使用 `QOpenGLShaderProgram`、`QOpenGLFramebufferObject`、GLEW 与 GLSL。
- `toonz/sources/stdfx/shadingcontext.cpp`：`ShadingContext` 管理 `QOpenGLContext`、FBO、纹理上传、`glReadPixels`、transform feedback。
- `toonz/sources/stdfx/offscreengl.h`：旧的 `OffScreenGL` 辅助类，在 Windows 使用 `wglCreateContext`，Unix 系使用 `TOfflineGL`。
- `toonz/sources/stdfx/iwa_flowpaintbrushfx.cpp`：使用 `QOpenGLContext`、`QOpenGLTexture`、`QOpenGLFramebufferObject` 进行离屏绘制。
- `toonz/sources/stdfx/iwa_bloomfx.cpp`：使用 OpenCV 的 `cv::Mat`、`cv::resize`、`cv::GaussianBlur` 等 CPU 算法，非 GPU。
- `toonz/sources/stdfx/shaderfx.cpp` 末尾的 `loadShaderInterfaces()` 由 `toonz/sources/toonz/main.cpp` 从 `$Stuff/library/shaders` 加载 XML/GLSL 定义的动态 Shader FX；对应布局文件位于 `stuff/profiles/layouts/fxs/SHADER_*.xml`。

## 2. 目录与核心模块地图

### 2.1 `stdfx/`（构建目标：`tnzstdfx`）

| 目录 / 文件模式 | 核心文件示例 | 职责 |
|---|---|---|
| `toonz/sources/stdfx/` 根 | `stdfx.h`、`stdfx.cpp` | `TStandardRasterFx`、`TStandardZeraryFx`、`PLUGIN_PREFIX`、`FX_PLUGIN_DECLARATION`、`FX_PLUGIN_IDENTIFIER`、`initStdFx()` |
| 传统标准 FX | `blurfx.cpp`、`glowfx.cpp`、`ripplefx.cpp`、`warpfx.cpp`、`texturefx.cpp`、`dropshadowfx.cpp`、`motionblurfx.cpp` | 内置图像处理/合成/变形/光照节点，继承 `TStandardRasterFx` 或 `TStandardZeraryFx` |
| Ino 系列 | `ino_blur.cpp`、`ino_blend_over.cpp`、`ino_level_auto.cpp`、`ino_density.cpp`、`ino_hsv_adjust.cpp` 等 `ino_*.cpp` | 新版内置节点，采用 `TStandardRasterFx` / `TStandardZeraryFx` 组合的 Ino 命名族 |
| Iwa 系列 | `iwa_adjustexposurefx.cpp`、`iwa_bokehfx.cpp`、`iwa_flowpaintbrushfx.cpp`、`iwa_particlesfx.cpp`、`iwa_bokehreffx.cpp`、`iwa_spectrumfx.cpp`、`iwa_glarefx.cpp` 等 `iwa_*.cpp` | Iwa 节点族，包括粒子、Bokeh、流场、模糊、渐变、光照等；部分依赖 GLEW/OpenGL 或 OpenCV |
| IGS 共享内核 | `igs_color_blend.cpp`、`igs_color_rgb_hls.cpp`、`igs_gaussian_blur.cpp`、`igs_median_filter.cpp`、`igs_motion_blur.cpp`、`igs_maxmin.cpp` 等 `igs_*.cpp` | Ino/Iwa 复用的图像处理算法实现与辅助头文件（如 `igs_ifx_common.h`、`igs_resource_*`） |
| 粒子 | `particles.cpp`、`particlesengine.cpp`、`particlesfx.cpp`、`particlesmanager.cpp`、`iwa_particles*.cpp` | 旧粒子与 Iwa 粒子系统、粒子管理器和多线程/渲染支持 |
| Shader / GPU | `shaderfx.cpp`、`shaderinterface.cpp`、`shadingcontext.cpp`、`toonz/sources/include/stdfx/shaderfx.h`、`shaderinterface.h`、`shadingcontext.h` | GLSL Shader FX 动态定义、参数/端口映射、离屏 OpenGL 上下文 |
| 旧 Offscreen GL | `offscreengl.h` | Windows / Unix 离屏 OpenGL 辅助封装 |
| OpenCV / 特殊算法 | `iwa_bloomfx.cpp`、`iwa_bloomfx.h`、`naru_lazybrush.cpp`、`naru_graph.h`、`naru_maxflow.cpp` | Bloom 与 LazyBrush（`naru_lazybrush.cpp` 使用 `opencv2/opencv.hpp`） |
| 测试/辅助 | `stdfx.cpp` 中的 `FadeFx`、`SpiralFx`、`MultiLinearGradientFx`、`LinearGradientFx`、`RadialGradientFx`、`MultiRadialGradientFx`、`LightSpotFx` | 一些典型内置 FX 与示例注册；`test_boxfx.cpp` 不是 `CMakeLists.txt` 的 `SOURCES` 成员 |

### 2.2 `colorfx/`（构建目标：`colorfx`）

| 核心文件 | 主要类 / 功能 | 职责 |
|---|---|---|
| `toonz/sources/colorfx/colorfx.cpp` | `initColorFx()` | 以 `add(new ...)` 形式批量调用 `TColorStyle::declare`，注册所有内置颜色风格 |
| `toonz/sources/colorfx/strokestyles.h` / `.cpp` | `TOptimizedStrokeStyleT<T>`、`TFurStrokeStyle`、`TChainStrokeStyle`、`TRopeStrokeStyle`、`TSprayStrokeStyle`、`TGraphicPenStrokeStyle`、`TDottedLineStrokeStyle`、`TBraidStrokeStyle`、`TSketchStrokeStyle`、`TBubbleStrokeStyle`、`TCrystallizeStrokeStyle`、`TTissueStrokeStyle`、`TBiColorStrokeStyle`、`TNormal2StrokeStyle`、`TChalkStrokeStyle2`、`TBlendStrokeStyle2`、`TTwirlStrokeStyle`、`TMultiLineStrokeStyle2`、`TZigzagStrokeStyle`、`TSinStrokeStyle`、`TFriezeStrokeStyle2`、`TDualColorStrokeStyle2`、`TLongBlendStrokeStyle2`、`TMatrioskaStrokeStyle` 等 | 矢量描边风格；覆盖 `makeStrokeProp()` / `drawStroke()` / `computeData()` / 参数读写 / `getTagId()` |
| `toonz/sources/colorfx/regionstyles.h` / `.cpp` | `MovingSolidColor`、`ShadowStyle`、`ShadowStyle2`、`TRubberFillStyle`、`TPointShadowFillStyle`、`TDottedFillStyle`、`TCheckedFillStyle`、`ArtisticSolidColor`、`TChalkFillStyle`、`TChessFillStyle`、`TStripeFillStyle`、`TLinGradFillStyle`、`TRadGradFillStyle`、`TCircleStripeFillStyle`、`TMosaicFillStyle`、`TPatchFillStyle`、`MovingModifier`、`RubberModifier`、`ArtisticModifier` | 矢量区域填充风格；实现 `makeRegionProp()`、`drawRegion()` 及 `TOutlineStyle::RegionOutlineModifier` |
| `toonz/sources/colorfx/rasterstyles.h` / `.cpp` | `TAirbrushRasterStyle`、`TBlendRasterStyle`、`TNoColorRasterStyle`、`TRasterStyleFx` 实现 | 光栅风格，实现 `compute(const Params&)` / `getEnlargement()` / `isInkStyle()` / `isPaintStyle()` |
| `toonz/sources/colorfx/flowlinestrokestyle.h` / `.cpp` | `FlowLineStrokeStyle` | Flow Line 描边风格，依赖 `toonz/imagestyles.h` 与 Qt 图像处理 |
| `toonz/sources/colorfx/zigzagstyles.h` / `.cpp` | `TZigzagStrokeStyle`、`TImageBasedZigzagStrokeStyle` | 另一组 zigzag 描边风格定义 |
| `toonz/sources/colorfx/colorfxutils.h` / `.cpp` | 颜色/几何工具函数 | 风格实现共用的辅助计算 |

### 2.3 `image/`（构建目标：`image`）

| 子目录 | 核心文件 | 关键类 / 工厂 | 说明 |
|---|---|---|---|
| `toonz/sources/image/` 根 | `tiio.cpp`、`CMakeLists.txt` | `initImageIo(bool lightVersion)` | 所有格式的统一注册入口；`!lightVersion` 块中的格式为“完整模式”格式，`lightVersion` 仅保留高频/轻量格式 |
| `toonz/sources/image/tzl/` | `tiio_tzl.h`、`tiio_tzl.cpp` | `TLevelWriterTzl`、`TLevelReaderTzl`、`TImageWriterTzl`、`TImageReaderTzl`、`TzlChunk`、`TRasterCodecLZO` | `.tlv` / `.tzl` 多帧 Toonz Raster Level；CM32 光栅帧 + LZO 压缩 + 偏移表 + 内嵌缩略图；调色板写入同名 `.tpl` |
| `toonz/sources/image/tzp/` | `tiio_tzp.h/.cpp`、`tiio_plt.h/.cpp`、`toonzrle.cpp`、`toonzrle` 相关 C 文件、`avl.c` | `TzpReader`、`Tiio::makeTzpReader()`、`Tiio::makeTziReader()`、`Tiio::makePltReader()`、`TzpWriter`（`makeTzpWriter` 当前 `assert(0)`） | `.tzp` / `.tzu` CM32 TIFF 封装图像；读取 Toonz 私有 TIFF 标签；`TzpReader` 将 TIFF 像素转为 `TPixelCM32`；`.plt` 为旧 TIFF 调色板/颜色映射读取；`toonzrle.cpp` 提供 Toonz RLE 编解码 |
| `toonz/sources/image/pli/` | `tiio_pli.h/.cpp`、`pli_io.h/.cpp`、`tags.cpp` | `TLevelReaderPli`、`TLevelWriterPli`、`TImageReaderPli`、`TImageWriterPli`、`ParsedPli`、`PliTag` 及各 Tag 子类 | `.pli` Toonz Vector Level；矢量笔画、厚度二次曲线、区域/交点数据、调色板与风格参数序列化 |
| `toonz/sources/image/ffmpeg/` | `tiio_ffmpeg.h/.cpp`、`tiio_mp4.h/.cpp`、`tiio_gif.h/.cpp`、`tiio_webm.h/.cpp`、`tiio_apng.h/.cpp`、`tiio_ff_mov.h/.cpp` | `Ffmpeg`、`TLevelReaderFFmpeg`、`TLevelWriterMp4` / `TLevelReaderMp4`、`TLevelWriterGif` / `TLevelReaderGif`、`TLevelWriterWebm` / `TLevelReaderWebm`、`TLevelWriterAPng` / `TLevelReaderAPng`、`TLevelWriterFFMov` / `TLevelReaderFFMov`，以及各 `*WriterProperties` | 外部 `ffmpeg` / `ffprobe` 进程封装；编码端按帧输出中间 PNG，关闭 writer 时调用 FFmpeg 合成视频；解码端用 ffprobe 查信息、用 ffmpeg 抽帧为 PNG |
| `toonz/sources/image/png/` | `tiio_png.h/.cpp` | `PngReader`、`PngWriter`、`PngWriterProperties` | libpng 编解码，支持 8/16 位、alpha、属性“Bits Per Pixel”等 |
| `toonz/sources/image/tif/` | `tiio_tif.h/.cpp` | `TifReader`、`TifWriter`、`TifWriterProperties`、`Tiio::makeTifReader`、`Tiio::makeTifWriter`、`Tiio::makeTziReader` | libtiff 编解码，支持压缩、字节序、方向、bpp 等；`.tzi` 为 Toonz 内部 TIFF 变体读取 |
| `toonz/sources/image/tga/` | `tiio_tga.h/.cpp`、`filetga.c`、`filetga.h` | `TgaReader`、`TgaWriter`、`TgaWriterProperties` | TGA 文件读写，支持 RLE、方向、alpha |
| `toonz/sources/image/sgi/` | `tiio_sgi.h`、`filesgi.cpp` | `SgiReader`、`SgiWriter`、`SgiWriterProperties`、`Tiio::makeSgiReader/Writer` | SGI RGB 文件读写 |
| `toonz/sources/image/exr/` | `tiio_exr.h/.cpp`、`tinyexr_otmod.h` | `ExrReader`、`ExrWriter`、`ExrWriterProperties`、`Tiio::makeExrReader/Writer` | OpenEXR 读写，使用仓库内 tinyexr；支持 float/half、ZIP/PIZ 压缩、scanline/tile、线性色彩空间 |
| `toonz/sources/image/psd/` | `tiio_psd.h/.cpp` | `TLevelReaderPsd`、`TLevelWriterPsd`、`TImageReaderLayerPsd`、`TImageWriterPsd` | PSD 分层读取；路径 `name#layerId.psd` 等控制层/组；`TLevelWriterPsd::save` 当前为空实现 |
| `toonz/sources/image/svg/` | `tiio_svg.h/.cpp` | `TLevelReaderSvg`、`TLevelWriterSvg`、`TImageReaderSvg`、`TImageWriterSvg`、`SvgWriterProperties` | SVG 矢量导入（内嵌 nanosvg 风格解析器 `nsvg__*`）与矢量导出 |
| `toonz/sources/image/sprite/` | `tiio_sprite.h/.cpp` | `TLevelWriterSprite`、`TImageWriterSprite`、`SpriteWriterProperties` | `.spritesheet` 导出：按 Grid/Vertical/Horizontal/Individual 排布 PNG 拼图，并写出同名 `.txt` 元信息；无 reader |
| `toonz/sources/image/mesh/` | `tiio_mesh.h/.cpp` | `TLevelReaderMesh`、`TLevelWriterMesh`、`TImageReaderMesh`、`TImageWriterMesh` | `.mesh` 网格层级，经 `TOStream`/`TIStream` 序列化 `TMeshImage` 与 `TTextureMesh` |
| `toonz/sources/image/tzm/` | `tiio_tzm.h/.cpp` | `TLevelReaderTzm`、`TLevelWriterTzm`、`TImageReaderTzm`、`TImageWriterTzm` | `.tzm` 元数据层级，经 `TVariant` 保存每帧 `TMetaObject` 类型与数据 |
| `toonz/sources/image/mov/` | `tiio_mov.h`、`tiio_movW.cpp`、`tiio_movM.cpp`、`tiio_movL.*`、`tiio_mov_proxy.h/.cpp` | `TLevelReaderMov`、`TLevelWriterMov`、`TImageReaderMov`、`TImageWriterMov` | MOV 平台实现：Windows QuickTime、macOS QuickTime、Linux/Unix 通过 `TLevelReaderMov`/`TLevelWriterMov` 代理或 FFmpeg 回退 |
| `toonz/sources/image/3gp/` | `tiio_3gp.h`、`tiio_3gp_proxy.h/.cpp`、`tiio_3gpW.cpp`、`tiio_3gpM.cpp` | `TLevelReader3gp`、`TLevelWriter3gp`、代理类 | 3GP 平台实现；Linux 下仅 reader 注册到 FFmpeg（`TLevelReaderFFmpeg`） |
| `toonz/sources/image/avi/` | `tiio_avi.h/.cpp` | `TLevelWriterAvi`、`TLevelReaderAvi`、`AviWriterProperties` | Windows 平台 VfW AVI 读写；只在 `_WIN32` 的 `initImageIo()` 分支注册 |
| `toonz/sources/image/quantel/` | `tiio_quantel.h/.cpp`、`filequantel.c` | `Tiio::makeQntReader/Writer`（当前实现大段注释，且 `tiio.cpp` 未注册） | 历史 Quantel 格式代码，保留未启用 |
| `toonz/sources/image/zcc/` | `tiio_zcc.h/.cpp`、`tfile.h/.cpp` | `TLevelReaderWriterZCC` | Windows 旧 ZCC 格式；未列入当前 `image/CMakeLists.txt` |
| `toonz/sources/image/bmp/` | `tiio_bmp.h/.cpp`、`filebmp.c` | `TImageReaderBmp`、`TImageWriterBmp` | 旧 BMP 类；当前实际 BMP/JPG 注册由 `tnzcore` 的 `toonz/sources/common/tiio/tiio_std.cpp` 完成，`image/bmp/` 未被 `image/CMakeLists.txt` 编入 |
| `toonz/sources/image/compatibility/` | `inforegion.h/.c`、`tfile_io.h/.c`、`tnz4.h/.c`、`tnz4_cpp.cpp` | 兼容层 C/C++ 辅助 | 旧版 I/O 兼容与区域信息辅助；其中 `tfile_io.c`、`tnz4.c`、`tnz4_cpp.cpp`、`inforegion.c` 被 `image/CMakeLists.txt` 编入 |

### 2.4 `sound/`（构建目标：`sound`）

| 子目录 / 文件 | 核心类 / 函数 | 职责 |
|---|---|---|
| `toonz/sources/sound/tsio.cpp` | `initSoundIo()` | 按扩展名注册 WAV/AIFF/AIF/RAW 读写，以及 FFmpeg 音频读取器 |
| `toonz/sources/sound/tsioutils.h/.cpp` | `swapAndCopy16Bits`、`swapAndCopy32Bits`、`swapAndCopy24Bits` | 音频字节序与位深转换辅助 |
| `toonz/sources/sound/wav/` | `tsio_wav.h/.cpp` 中的 `TSoundTrackReaderWav`、`TSoundTrackWriterWav` | RIFF/WAVE 解析与写出，读取 `fmt `、`data` chunk，支持 8/16/24/32 位与字节序处理 |
| `toonz/sources/sound/aiff/` | `tsio_aiff.h/.cpp` 中的 `TSoundTrackReaderAiff`、`TSoundTrackWriterAiff` | AIFF/AIFC 解析与写出，处理 `COMM`、`SSND` chunk |
| `toonz/sources/sound/raw/` | `tsio_raw.h/.cpp` 中的 `TSoundTrackReaderRaw`、`TSoundTrackWriterRaw` | 裸样本流读写 |
| `toonz/sources/sound/ffmpeg/` | `tsio_ffmpeg.h/.cpp` 中的 `TSoundTrackReaderFFmpeg` | 通过 `ThirdParty::runFFmpegAudio` 将任意 ffmpeg 支持的音频转为 stdout 的 `s16le` 立体声 44100 Hz 原始数据，再构造 `TSoundTrackStereo16` |
| `toonz/sources/sound/mp3/` | `tsio_mp3.h`（目录保留） | 旧 MP3 解码器头文件/实现目录；当前 `sound/CMakeLists.txt` 未编入 |

### 2.5 `plugins/` 与插件 SDK

| 路径 | 内容 | 说明 |
|---|---|---|
| `plugins/blur/` | `blur.cpp`、`pixelop.hpp`、`CMakeLists.txt` | 单插件示例：`TOONZ_PLUGIN_PROBE_BEGIN` 导出 `toonz_plugin_info_list`；`node_setup()` 声明 10 类参数和 `IPort`；`do_compute()` 调用上游 `fxnode->compute_to_tile` 后再做 3x3 均值处理 |
| `plugins/geom/` | `geom.cpp`、`CMakeLists.txt` | 几何/生成类插件示例，演示 `TOONZ_PLUGIN_CLASS_MODIFIER_GEOMETRIC`、`can_handle` 返回 1、按 `rs->affine` 逆变换绘制圆形 |
| `plugins/multiplugin/` | `multi.cpp`、`CMakeLists.txt` | 单动态库内注册多个 probe 的示例；同时演示函数形式 `toonz_plugin_probe()` 返回 `toonz_plugin_probe_list_t` |
| `plugins/utils/` | `affine.hpp`、`rect.hpp`、`interf_holder.hpp`、`param_traits.hpp` | 插件侧辅助：`grab_interf<T>()` 封装 `query_interface`、参数描述表构造器 `param_desc_ctor` / `param_group_ctor` / `param_page_ctor`、仿射/矩形工具 |
| `toonz/sources/toonzqt/toonz_plugin.h` | probe 结构体、版本宏、`TOONZ_PLUGIN_PROBE_BEGIN/DEFINE/END`、错误码、`toonz_param_type_enum` | 插件 SDK 的 C ABI 探测与导出协议 |
| `toonz/sources/toonzqt/toonz_hostif.h` | `toonz_host_interface_t`、`toonz_node_interface_t`、`toonz_port_interface_t`、`toonz_tile_interface_t`、`toonz_fxnode_interface_t`、`toonz_param_interface_t`、`toonz_setup_interface_t`、`toonz_nodal_rasterfx_handler_t`、UUID 常量 | 宿主与插件之间的接口表结构体、回调表及版本/句柄约定 |
| `toonz/sources/toonzqt/toonz_params.h` | `toonz_param_desc_t`、`toonz_param_group_t`、`toonz_param_page_t` 及各 `traits` 结构体 | 插件参数树描述（页/组/参数、默认值、范围、枚举、spectrum、tonecurve、color 等） |
| `toonz/sources/toonzqt/pluginhost.h/.cpp` | `PluginDescription`、`PluginInformation`、`PluginDeclaration`、`Loader`、`PluginLoadController`、`RasterFxPluginHost`、`PluginLoader` | 插件加载、探测、注册、RasterFx 适配、参数/端口映射和接口分发 |
| `toonz/sources/toonzqt/plugin_fxnode_interface.cpp`、`plugin_port_interface.cpp`、`plugin_tile_interface.cpp`、`plugin_param_interface.cpp`、`plugin_param_view_interface.cpp`、`plugin_ui_page_interface.cpp`、`plugin_fxnode_interface.h`、`plugin_port_interface.h`、`plugin_tile_interface.h`、`plugin_param_interface.h`、`plugin_param_view_interface.h`、`plugin_ui_page_interface.h`、`plugin_utilities.h` | 宿主侧接口实现 | 实现插件回调 `query_interface` 返回的各接口表，完成 `TTile`/`TRaster`/`TFxPort`/`TParam` 与 C ABI 结构体之间的转换 |

### 2.6 核心头文件索引（`toonz/sources/include/`）

| 头文件 | 作用 |
|---|---|
| `tfx.h` | `TFx`、`TFxPort`、`TFxPortT<T>`、`TFxTimeRegion`、`TFxChange`/观察者、`TFxDeclaration`/`TFxDeclarationT<T>`、`FX_DECLARATION`、`FX_IDENTIFIER`、`FX_IDENTIFIER_IS_HIDDEN`、`TFxInfo` |
| `trasterfx.h` | `TRenderSettings`、`TRasterFx`、`TGeometryFx`、`TGeometryPort`、`TRasterFxP`、`NaAffineFx`、`TRasterFxRenderData`、`addRenderCache`/`removeRenderCache` |
| `tzeraryfx.h` | `TZeraryFx`，以及与 `TZeraryColumnFx` 的关联 |
| `tfxparam.h` | `bindParam<T>()`、`bindPluginParam<T>()` 模板 |
| `tparam.h` | `TParam` 基类、`TParamP`、关键帧与观察者接口 |
| `tfxcachemanager.h` | `ResourceBuilder`、`ResourceDeclaration`、`TFxCacheManager`、`TFxCacheManagerDelegate` |
| `tpassivecachemanager.h` | `TPassiveCacheManager`、`StorageFlag`、`TreeDescriptor` |
| `trenderer.h` | `TRenderer`、`TRenderPort`、`RenderData`、`RenderStatus`、`TFxPair` |
| `timage_io.h` | `TImageReader`、`TImageWriter`、`TImageException`、`TImageVersionException`、`TImageReaderP`/`TImageWriterP` |
| `tlevel_io.h` | `TLevelReader`、`TLevelWriter`、`LevelReaderTable`/`LevelWriterTable` 注册接口、`isMovieType` / `isMultipleFrameType` 等辅助内联 |
| `tsound_io.h` | `TSoundTrackReader`、`TSoundTrackWriter` 及智能指针 |
| `tiio.h` | `Tiio::Reader`、`Writer`、`VectorReader`、`VectorWriter`、`makeReader` / `makeWriter`、`defineReaderMaker` / `defineWriterMaker` 等 |
| `tcolorstyles.h` | `TColorStyle`、`TRasterStyleFx`、`Declaration`、参数与序列化接口 |
| `tfxattributes.h` | `TFxAttributes`：节点使能、DAG 位置、分组、被动缓存索引等 |
| `tpluginmanager.h` | 旧 `TLIBMAIN` / `TPluginInfo` 插件管理器；与 FX `.plugin` 宿主是两套体系 |
| `thirdparty.h` | `ThirdParty::checkFFmpeg()`、`runFFmpeg()`、`runFFprobe()`、`runFFmpegAudio()` 等外部进程接口 |
| `tfxdef.h` | 历史遗留的 FX 接口声明（`ITFxArguments`、旧 `TRasterFx` 等）；当前主 FX 继承体系以 `tfx.h` / `trasterfx.h` 为准 |

## 3. 核心架构图

### 3.1 FX 节点继承与注册体系

```mermaid
flowchart TD
    subgraph Core["核心基类与持久化"]
        TPersist["TPersist / TSmartObject"]
        TFx["TFx (参数、输入端口、观察者、持久化)"]
        TRasterFx["TRasterFx (compute / dryCompute / getBBox)"]
        TGeometryFx["TGeometryFx (几何变换节点)"]
        TZeraryFx["TZeraryFx (零元生成节点)"]
        TStandardRasterFx["TStandardRasterFx (stdfx.h)"]
        TStandardZeraryFx["TStandardZeraryFx (stdfx.h)"]
    end

    subgraph Registry["TFxFactory 静态注册体系"]
        TFxDeclBase["TFxDeclaration"]
        TFxDeclT["TFxDeclarationT&lt;T&gt; (create 返回 new T)"]
        MacroDecl["FX_PLUGIN_DECLARATION(T)"]
        MacroId["FX_PLUGIN_IDENTIFIER(T, I)"]
        Factory["TFxFactory::instance (name 到 TFxDeclaration 的映射)"]
        Create["TFx::create(name)"]
        ExtFallback["TExternFx::create(name) (旧外部 FX 回退)"]
    end

    subgraph PluginHost["外部插件宿主 (toonzqt)"]
        TPluginInterface["TPluginInterface"]
        RasterFxPluginHost["RasterFxPluginHost (TRasterFx + TPluginInterface)"]
        PluginDecl["PluginDeclaration (TFxDeclaration 派生)"]
        PluginInfo["PluginInformation (库句柄、handler、host、参数页、端口描述)"]
        PluginLoader["PluginLoader / PluginLoadController / Loader"]
        PluginDesc["PluginDescription (id、name、vendor、class)"]
    end

    subgraph ColorStyleReg["ColorStyle 独立注册体系 (tnzcore + colorfx)"]
        TColorStyle["TColorStyle (抽象颜色风格)"]
        ColorStyleList["ColorStyleList (tagId 到原型克隆的映射)"]
        ConcreteStyles["strokestyles / regionstyles / rasterstyles / flowlinestrokestyle"]
        InitColorFx["initColorFx()"]
        ColorDecl["TColorStyle::declare(style)"]
    end

    TPersist --> TFx
    TFx --> TRasterFx
    TRasterFx --> TGeometryFx
    TRasterFx --> TZeraryFx
    TRasterFx --> TStandardRasterFx
    TZeraryFx --> TStandardZeraryFx

    MacroDecl --> MacroId
    MacroId --> TFxDeclT
    TFxDeclT --> TFxDeclBase
    TFxDeclBase --> Factory
    Factory --> Create
    Create --> ExtFallback

    TPluginInterface --> RasterFxPluginHost
    TRasterFx --> RasterFxPluginHost
    PluginInfo --> PluginDesc
    PluginInfo --> PluginDecl
    PluginDecl --> TFxDeclBase
    RasterFxPluginHost --> PluginInfo
    PluginLoader --> PluginInfo

    TColorStyle --> ConcreteStyles
    InitColorFx --> ColorDecl
    ColorDecl --> ColorStyleList
    ConcreteStyles --> ColorStyleList
    Factory -.->|"两套注册机制互不复用"| ColorStyleList
```

**关键解析**

- **`TFx` 的职责**：`toonz/sources/include/tfx.h` 中的 `TFx` 继承 `TSmartObject`、`TPersist`、`TParamObserver`，持有：
  - 参数容器 `TParamContainer`，由 `bindParam(this, name, param)` 向容器注册 `TParamVarT`；
  - 命名输入端口表 `TFxImp::m_portTable` / `m_portArray`，端口类型由 `TFxPortT<T>` 做 `dynamic_cast<T*>` 类型检查；
  - 反向输出连接集合 `m_outputPort`，用于监听上下游变更、克隆与 DAG 检查；
  - 观察者集合 `m_observers` 与 `TFxChange` / `TFxParamChange` 通知体系；
  - `TFxAttributes`（`toonz/sources/include/tfxattributes.h`）保存节点使能、DAG 位置、分组、`passiveCacheDataIdx` 等。
- **`TRasterFx` 的职责**：在 `TFx` 基础上增加可渲染接口：
  - `compute(TTile&, double, const TRenderSettings&)` 是对外入口，真正由派生类实现的是 `doCompute(...)`；
  - `dryCompute(...)` 是预测/缓存预计算入口，派生类实现 `doDryCompute(...)`；
  - `getBBox(...)` 调用 `doGetBBox(...)`，并在返回前统一应用 `info.m_affine` 与整数化；
  - `canHandle(...)` / `handledAffine(...)` 决定节点是否能自行处理仿射变换，不能处理的部分自动交由内部 `TrFx` 节点完成；
  - `getMemoryRequirement(...)` 声明额外内存需求，供 `TFxCacheManager` 切分 tile。
- **内置 FX 注册宏展开**：
  - `toonz/sources/stdfx/stdfx.h` 定义 `PLUGIN_PREFIX("STD")` 和 `FX_PLUGIN_IDENTIFIER(T, I)`：在匿名命名空间声明静态 `TFxDeclarationT<T> info##T(TFxInfo(PLUGIN_PREFIX + "_" + I, false));`，并实现 `T::getDeclaration()` 返回其地址。
  - `TFxDeclaration` 的构造函数（`toonz/sources/common/tfx/tfx.cpp`）调用 `TFxFactory::instance()->add(info, this)` 写入全局 `TFxFactory::m_table`。
  - `TFx::create(name)` 查表后调用 `decl->create()`；对于 `TFxDeclarationT<T>`，`create()` 就是 `new T`。未找到时回退到 `TExternFx::create(name)`。
  - `FX_PLUGIN_DECLARATION(T)` 仅声明 `getDeclaration() const override`；`FX_PLUGIN_IDENTIFIER_IS_HIDDEN`（在 `tfx.h` 中）用于隐藏 FX。
  - `TStandardRasterFx` / `TStandardZeraryFx` 仅额外把 `getPluginId()` 固定为 `"STD"`；具体业务实现完全由各 `stdfx` 子类承担。
- **零元 FX**：`TStandardZeraryFx` 继承 `TZeraryFx`，后者继承 `TRasterFx` 并保存 `m_columnFx` 指向关联的 `TZeraryColumnFx`；`TFx::isZerary()` 默认按 `getInputPortCount() == 0` 判断，`RasterFxPluginHost` 等子类可重写该判断。
- **外部插件宿主不是 `stdfx` 子类体系的一部分**：`RasterFxPluginHost` 同时继承 `TRasterFx` 和 `TPluginInterface`，`getPluginId()` 返回插件描述中的 `id`，`getDeclaration()` 返回 `PluginInformation::decl_`（`PluginDeclaration` 对象）；`PluginDeclaration` 也继承 `TFxDeclaration`，因此同样注册进 `TFxFactory`。
- **`TColorStyle` 是独立注册体系**：
  - `TColorStyle` 定义在 `toonz/sources/include/tcolorstyles.h`，实现与 `ColorStyleList` 在 `toonz/sources/common/tvrender/tcolorstyles.cpp`（属于 `tnzcore`）。
  - `ColorStyleList` 是函数局部静态单例，内部 `std::map<int, Item>` 按 `getTagId()` 存储“原型风格对象”；`TColorStyle::declare(style)` 检查重复 tagId，并通过 `getObsoleteTagIds()` 注册旧 tag 兼容项。
  - `TColorStyle::create(int tagId)` 克隆对应原型；`create(std::string brushIdName)` 遍历 `getBrushIdName()` 前缀匹配并调用 `clone(brushIdName)`。
  - `TColorStyle::save()` 写出名称、flags、global name、original name、`getTagId()`，再调用虚函数 `saveData()`；`load()` 读回后通过 `ColorStyleList::create(id, isObsolete)` 构造，再调用 `loadData()`。
  - `initColorFx()`（`toonz/sources/colorfx/colorfx.cpp`）不依赖静态声明宏，而是显式 `add(new T...)` 调用 `TColorStyle::declare`；这就是与 `FX_PLUGIN_IDENTIFIER` / `TFxFactory` 完全不同的注册路径。

### 3.2 媒体 I/O 插件注册体系

```mermaid
flowchart TB
    subgraph Startup["应用启动初始化 (toonz/sources/toonz/main.cpp)"]
        Main["main()"]
        DefineStd["Tiio::defineStd() (tnzcore 内置 JPG/BMP)"]
        InitImageIo["initImageIo(lightVersion) (image/tiio.cpp)"]
        InitSoundIo["initSoundIo() (sound/tsio.cpp)"]
    end

    subgraph Tables["全局注册表"]
        LevelReaderTable["LevelReaderTable (扩展名, readerId) 到 TLevelReaderCreateProc"]
        LevelWriterTable["LevelWriterTable 扩展名到 TLevelWriterCreateProc + isRenderFormat"]
        TiioTables["Tiio::TiioTable (Reader / Writer / VectorReader / VectorWriter / WriterProperties)"]
        SoundReaderTable["SoundTrackReaderTable 扩展名到 TSoundTrackReaderCreateProc"]
        SoundWriterTable["SoundTrackWriterTable 扩展名到 TSoundTrackWriterCreateProc"]
        FileType["TFileType::declare (扩展名分类)"]
    end

    subgraph ImageAbstraction["图像与层级读取链 (tnzcore 抽象)"]
        TLevelReaderP["TLevelReaderP(path, readerId)"]
        TLevelReader["TLevelReader (TLevel 级抽象)"]
        TLevelWriterP["TLevelWriterP(path, properties)"]
        TLevelWriter["TLevelWriter (TLevel 级抽象)"]
        TImageReaderP["TImageReaderP(path)"]
        TImageReader["TImageReader (单帧读取)"]
        TImageWriterP["TImageWriterP(path)"]
        TImageWriter["TImageWriter (单帧写入)"]
        TiioReader["Tiio::Reader / Tiio::VectorReader"]
        TiioWriter["Tiio::Writer / Tiio::VectorWriter"]
    end

    subgraph SoundAbstraction["音频抽象 (tnzcore)"]
        TSoundReaderP["TSoundTrackReaderP(path)"]
        TSoundReader["TSoundTrackReader"]
        TSoundWriterP["TSoundTrackWriterP(path)"]
        TSoundWriter["TSoundTrackWriter"]
    end

    Main --> DefineStd
    Main --> InitImageIo
    Main --> InitSoundIo
    DefineStd --> TiioTables
    InitImageIo --> LevelReaderTable
    InitImageIo --> LevelWriterTable
    InitImageIo --> TiioTables
    InitImageIo --> FileType
    InitSoundIo --> SoundReaderTable
    InitSoundIo --> SoundWriterTable
    InitSoundIo --> FileType

    TLevelReaderP --> LevelReaderTable
    LevelReaderTable --> TLevelReader
    TLevelReader --> TImageReaderP
    TImageReaderP --> TImageReader
    TImageReader --> TiioReader
    TImageReader --> TiioTables

    TLevelWriterP --> LevelWriterTable
    LevelWriterTable --> TLevelWriter
    TLevelWriter --> TImageWriterP
    TImageWriterP --> TImageWriter
    TImageWriter --> TiioWriter
    TImageWriter --> TiioTables

    TSoundReaderP --> SoundReaderTable
    SoundReaderTable --> TSoundReader
    TSoundWriterP --> SoundWriterTable
    SoundWriterTable --> TSoundWriter
```

**分层与查找语义**

1. **扩展名注册表**
   - `initImageIo(bool lightVersion)`（`toonz/sources/image/tiio.cpp`）调用：
     - `TLevelReader::define(ext, [readerId,] createProc)`：写入 `LevelReaderTable`，键为 `(QString extension, int reader)`；`TLevelReaderP(path, reader)` 查表构造具体 `TLevelReader`，未命中时构造基类 `TLevelReader`。
     - `TLevelWriter::define(ext, createProc, isRenderFormat)`：写入 `LevelWriterTable`；`TLevelWriterP(path, winfo)` 查表，未命中时构造基类 `TLevelWriter`。
     - `Tiio::defineReaderMaker` / `defineWriterMaker` / `defineWriterProperties`：写入 `Tiio::TiioTable` 的 `m_readers` / `m_writers` / `m_writerProperties` 等映射。
     - `TFileType::declare(ext, type)`：声明扩展名类别（`CMAPPED_LEVEL`、`RASTER_LEVEL`、`RASTER_IMAGE`、`VECTOR_LEVEL`、`MESH_IMAGE`、`META_LEVEL`、`PALETTE_LEVEL` 等）。
   - `initSoundIo()`（`toonz/sources/sound/tsio.cpp`）调用 `TSoundTrackReader::define` / `TSoundTrackWriter::define`，写入 `SoundTrackReaderTable` / `SoundTrackWriterTable`。

2. **`TLevelReader` / `TLevelWriter`**
   - 默认 `TLevelReader::loadInfo()`（`toonz/sources/common/timage_io/tlevel_io.cpp`）会扫描 level 所在目录，按 `levelName` 匹配所有帧文件并填充 `TLevel`；`getFrameReader(fid)` 通过 `m_path.withFrame(fid, m_frameFormat)` 构造单帧路径，再由 `TImageReaderP` 打开。
   - 默认 `TLevelWriter::save(level)` 遍历 `TLevel`，对每帧调用 `getFrameWriter(fid)->save(image)`；`getFrameWriter(fid)` 由 `m_path.withFrame(fid)` 得到单帧路径，并调用 `TImageWriterP`。
   - 多帧容器格式（`.tlv` / `.tzl`、`.pli`、`.psd`、`.mesh`、`.tzm`、`.svg`、`.spritesheet`、`.mp4` / `.gif` / `.webm` / `.apng` 等）继承 `TLevelReader` / `TLevelWriter`，覆写 `loadInfo()`、`getFrameReader()`、`getFrameWriter()`，直接管理帧表、偏移表或内部容器。
   - 单帧格式（`.png` / `.tga` / `.tif` / `.sgi` / `.exr` / `.tzp` 等）通常不单独实现 `TLevelReader`，而是通过 `Tiio::Reader` / `Tiio::Writer` 由基类 `TLevelReader` / `TLevelWriter` 逐文件处理。

3. **`TImageReader` / `TImageWriter` 与 `Tiio`**
   - `TImageReader::open()`（`toonz/sources/common/timage_io/timage_io.cpp`）实际只查询：
     - `Tiio::makeReader(type)` → 找到 `Tiio::Reader` 后 `m_reader->open(m_file)`；
     - 若不存在，再查 `Tiio::makeVectorReader(type)` → `m_vectorReader->open(m_file)`；
     - 都没有则抛出 `TImageException(path, "Image format not supported")`。
   - `TImageReader::load0()` 根据 `Tiio::Reader::getImageInfo()` 的位深、通道数、类型分派：
     - `.tzp` / `.tzu` 走 `TRasterCM32P`，返回 `TToonzImageP`；
     - 灰度图、8/16/32 位光栅、float EXR、黑白位图返回 `TRasterImageP`；
     - `TVectorImage` 走 `VectorReader::read()` 返回 `TVectorImageP`。
   - `TImageWriter::save(const TImageP&)`（`toonz/sources/common/timage_io/timage_io.cpp`）：
     - 光栅图像调用 `Tiio::makeWriter(type)`，按属性中的 “Bits Per Pixel” 选择/转换光栅类型（`TRop::convert` / `convertForWriting`），对不支持 alpha 的格式用 `TImageWriter::getBackgroundColor()` 做 `TRop::addBackground`，按 `getRowOrder()` 逐行调用 `writeLine(char*/short*/float*)`；
     - 矢量图像调用 `Tiio::makeVectorWriter(type)`，逐帧 `write(TVectorImage*)`。
   - **重要源码事实**：`TImageReader::define()` / `TImageWriter::define()` 维护的 `ImageReaderTable` / `ImageWriterTable` 在当前源码中只被 `getSupportedFormats()` 读取；`TImageReader::open()` / `TImageWriter::save()` 并不查询这两个表。因此当前 `initImageIo()` 注册新格式主要使用 `Tiio::defineReaderMaker` / `defineWriterMaker` 或 `TLevelReader/Writer::define`，而不是旧 `TImageReader/Writer::define`。

4. **`TSoundTrackReader` / `TSoundTrackWriter`**
   - `TSoundTrackReaderP(path)` 在 `toonz/sources/common/tsound/tsound_io.cpp` 中按小写扩展名查询 `SoundTrackReaderTable`；命中则调用 `create` 构造函数并 `addRef`，否则抛 `TException`。
   - `TSoundTrackReader::load(path, track)` 是便捷静态封装；`TSoundTrackWriter::save(path, track)` 同理。
   - `TSoundTrackReaderFFmpeg` 属于 `sound` 库，调用 `ThirdParty::runFFmpegAudio` / `readFFmpegAudio`，不实现 `TSoundTrackWriter`。

## 4. 核心管线与执行流

### 4.1 FX DAG 求值与渲染计算链路

#### 4.1.1 图结构、端口与 DAG 管理

- 编辑时的 FX 图由 `FxDag`（`toonz/sources/include/toonz/fxdag.h`、`toonz/sources/toonzlib/fxdag.cpp`）管理，由 `TXsheet` 持有：
  - `m_internalFxs` / `m_terminalFxs`：内部节点与终端节点集合；
  - `m_xsheetFx`：Xsheet 根 `TXsheetFx`；
  - `m_outputFxs`：`TOutputFx` 输出节点；
  - `m_typeTable` / `m_idTable`：按 FX 类型与唯一 ID 索引节点，供序列化和 UI 查找；
  - `checkLoop(inputFx, fx)`：检查连接是否成环；`isRendered` / `isControl` 判定节点是否处于渲染路径或控制端口路径。
- 实际的输入连接保存在每个 `TFx` 的端口上：`TFxPortT<TRasterFx>` typedef 为 `TRasterFxPort`（`trasterfx.h`）。`setFx()` 做类型检查、增引用计数并调用 `addOutputConnection`；`TFx` 析构时主动断开所有输出连接。
- 渲染开始时，`TRendererImp::startRendering()`（`toonz/sources/common/tfx/trenderer.cpp`）中的 `calculateSortedFxs(TRasterFxP rootFx)` 从根节点沿输入端口做 BFS，构造反向边集合 `E`，再做 DFS 后序插入得到拓扑序 `L`，用于在渲染前后调用各节点的 `callStartRenderHandler()` / `callStartRenderFrameHandler()` / `callEndRenderFrameHandler()` / `callEndRenderHandler()` 等插件或资源生命周期钩子。

#### 4.1.2 干跑、内存预算与分块

- `TRenderer::startRendering()` 会先把 `RenderData` 排队到主线程事件循环，再在 `TRendererImp::startRendering()` 中按根节点 `getAlias(frame, info)` 对帧进行聚类（相同别名合并到同一 `RenderTask`），并依次进入三个状态：
  1. `TRenderer::FIRSTRUN`：`RenderTask::preRun()` 对该任务根节点调用 `TRasterFx::dryCompute(geom, frame, info)`。`TRasterFx::dryCompute()`：
     - 检查 `activeTimeRegion`、节点使能；禁用时若存在输入端口，则向首选输入端口透传（`getPreferredInputPort()`）；
     - 把 tile / `TRenderSettings::m_affine` 中的小数平移归一化到整数；
     - 若 `!canHandle(info, frame)` 且 `handledAffine(info, frame) != info.m_affine`，构造临时 `TrFx` 节点包裹当前节点并转调；
     - 计算完整 alias，并用 `getBBox()` 与请求矩形求交得到 `interestingRect`；
     - `FIRSTRUN` 分支调用 `ResourceBuilder::declareResource(alias, this, interestingRect, frame, info)` 声明缓存资源，再调用 `doDryCompute(interestingRect, ...)`。
  2. `TRenderer::TESTRUN`：`RenderTask::preRun()` 再次执行 `dryCompute`。此时走 `FxResourceBuilder rBuilder(alias, this, info, frame); rBuilder.simBuild(interestingRect)`；`ResourceBuilder::simBuild()` 在 `TESTRUN` 阶段对 `ResourceDeclaration` 中的每个预测 tile 递增 `m_refCount`、必要时调用 `simCompute`（最终执行 `doDryCompute`）。这两个状态结束时，`TFxCacheManager::onRenderStatusEnd()`（`toonz/sources/common/tfx/tfxcachemanager.cpp`）会调用 `prepareTilesToCalculate()`，按 `getMemoryRequirement()` 与 `TRenderSettings::m_maxTileSize` 对区域递归细分：
     - `recursiveRectSubdivide()` 先看 `fx->getMemoryRequirement(rect, frame, info)`；
     - 若返回负值（如 `-1`）视为显式禁止细分；
     - 若内存需求超过 `m_maxTileSize`，或 `TRasterFx::memorySize(rect, bpp) > m_maxTileSize`，沿较长边一分为二递归细分，直到满足预算；
     - 结果写入 `ResourceDeclaration::m_tiles`，供 `COMPUTING` 阶段按 tile 缓存/计算。
  3. `TRenderer::COMPUTING`：`RenderTask::run()` 为每帧从 `RasterPool` 取得输出 `TRasterP` 并设置 `TTile::m_pos`，调用根节点的 `compute()`。
- `TRasterFx::compute()` 的关键步骤（`toonz/sources/tnzbase/trasterfx.cpp`）：
  1. 时间区域、使能/透传处理同 `dryCompute`；
  2. 归一化 tile 位置小数部分到 `m_affine`；
  3. 处理 `canHandle` / `handledAffine`，必要时以 `TrFx` 包装；
  4. 计算 `tilePlacement`，调用 `getBBox()` 并 `enlargeToI()`，与 tile 求交得到 `interestingRect`；
  5. 根据 `info.m_bpp` 与 `canComputeInFloat()` 调整 raster 类型（32/64/128 bpp 转换），根据 `toBeComputedInLinearColorSpace()` 做 `TRop::toLinearRGB` / `TRop::tosRGB`；
  6. 构建 alias：`getAlias(frame, info)` + 仿射矩阵字符串 + `m_bpp` + 线性标志 + `m_colorSpaceGamma`；
  7. 从输出 raster 中 `extract()` 出 `interestingTile`，构造 `FxResourceBuilder rBuilder(alias, this, info, frame)`，调用 `rBuilder.build(interestingTile)`；
  8. 计算结束后按需要反向转换色彩空间/raster 类型。`FxResourceBuilder::build()` 内部若资源命中则 `download`，否则调用 `TRasterFx::doCompute()` 并把结果 `upload` 到 `TCacheResource`。

#### 4.1.3 渲染主流程 sequenceDiagram

```mermaid
sequenceDiagram
    autonumber
    participant App as 调用方
    participant R as TRenderer
    participant RT as RenderTask
    participant FX as TRasterFx 根节点
    participant CM as TFxCacheManager
    participant PC as TPassiveCacheManager
    participant T as TTile
    App->>R: startRendering(renderDatas)
    R->>RT: 按根别名聚类并创建 RenderTask
    Note over R,RT: 状态 FIRSTRUN
    RT->>FX: preRun 调用 dryCompute(geom, frame, info)
    FX->>CM: ResourceBuilder::declareResource(alias, fx, rect, frame, info)
    FX->>FX: doDryCompute 递归输入端口
    Note over R,RT: 状态 TESTRUN
    RT->>FX: preRun 再次调用 dryCompute(geom, frame, info)
    FX->>CM: FxResourceBuilder::simBuild(interestingRect)
    CM->>PC: getResource(alias, fx, frame, info)
    PC-->>CM: 返回 TCacheResourceP 或空
    Note over CM: onRenderStatusEnd 按 m_maxTileSize 细分 tile
    Note over R,RT: 状态 COMPUTING
    RT->>T: buildTile 从 RasterPool 取输出光栅
    RT->>FX: compute(tileA, frame, info)
    FX->>FX: getAlias / getBBox / canHandle
    FX->>CM: FxResourceBuilder::build(interestingTile)
    CM->>PC: getResource(alias, fx, frame, info)
    alt 缓存命中
        PC-->>CM: TCacheResourceP
        CM-->>FX: download 到输出 raster
    else 缓存未命中
        CM->>FX: FxResourceBuilder::compute 转调 doCompute
        FX->>FX: 输入端口 compute 或 allocateAndCompute
        FX-->>CM: 输出光栅
        CM->>CM: upload 到 TCacheResource
    end
    FX-->>RT: tile 计算完成
    RT-->>App: TRenderPort::onRenderRasterCompleted 通知输出
```

#### 4.1.4 别名、缓存命中与 `TPassiveCacheManager`

- **`getAlias`**：`TRasterFx::getAlias(double frame, const TRenderSettings&)`（`toonz/sources/tnzbase/trasterfx.cpp`）递归拼接：
  - 当前节点 `getFxType()`；
  - 每个已连接输入端口的子节点 `getAlias(frame, info)`，未连接端口为空串；
  - 每个参数的 `param->getName() + "=" + param->getValueAlias(frame, 3)`；
  - 若节点 `requiresFullPrecisionSerialization()` 返回 true，对 `TSpectrumParam` 使用 `preciseSpectrumAlias`（`max_digits10` 精度）避免缓存误命中。
- 有些 FX 会重写 `getAlias` 追加帧相关或特殊数据，例如：
  - `toonz/sources/stdfx/noisefx.cpp` 中 `NoiseFx::getAlias` 在 `Animate` 开启时追加 `frame`；
  - `toonz/sources/stdfx/celcolorkeepfx.cpp` 在基础 alias 后追加全精度 RGB 值；
  - `TRasterFx` 内部 `TrFx::getAlias` 只包装来源节点 alias。
- **`TCacheResource` 与 `ResourceBuilder`**：
  - `TCacheResource`（`toonz/sources/include/tcacheresource.h`）以 alias 字符串为键，内部保存 `QRegion m_region`、类型（`RGBM32` / `RGBM64` / `RGBMFloat` / `CM32` 等）及分块引用计数；支持 `upload(TTile)`、`downloadAll(TTile&)`、`canDownloadAll` 等。
  - `TFxCacheManager::getResource(alias, fx, frame, rs)`（`toonz/sources/common/tfx/tfxcachemanager.cpp`）会遍历 `m_delegates` 中的缓存委托（`TFxCacheManagerDelegate` 派生类）；`TPassiveCacheManager` 和 `TPredictiveCacheManager` 都参与该委托链。
- **`TPassiveCacheManager`**（`toonz/sources/common/tfx/tpassivecachemanager.cpp`）：
  - 用于**跨渲染请求保留**用户指定节点的结果，而不是单次渲染内部的预测缓存；
  - `setStorageMode` 设置 `NONE` / `IN_MEMORY` / `ON_DISK`；UI 通过 `TPassiveCacheManager::enableCache(fx)` / `disableCache(fx)` 在 `fx->getAttributes()->passiveCacheDataIdx()` 中登记 `FxData`，并分配持久化 `m_passiveCacheId`；
  - `getResource(resource, alias, fx, frame, rs, resData)` 的判定顺序：`m_enabled && fx && rs.m_userCachable`，再取 `getStorageMode(fx)`（非 `NONE`），再取当前渲染上下文名 `getContextName()`；随后 `TCacheResourceP(alias, true)` 并登记到 `ResourcesContainer` 的上下文表中；
  - 资源按“渲染上下文”组织（swatch、Preview、单帧 SceneViewer、File Preview 等），上下文切换/释放时通过 `releaseOldResources()` 将未再访问的资源转移到临时区或回收；
  - 失效机制包括 `onFxChanged()`、`onXsheetChanged()`（基于 `TreeDescriptor` 回调生成的节点树描述比较，描述变化即丢弃资源）、`invalidateLevel(levelName)`（按 alias 中包含的 level 名清理资源）以及 `forceInvalidate()`；
  - `TFxCacheManagerDelegate::onRenderInstanceStart()` 会把当前委托安装到 `TFxCacheManager`；`TPassiveCacheManager` 在 `onRenderInstanceStart/End` 与 `onRenderStatusEnd(TESTRUN)` 中维护上下文与旧资源释放。

### 4.2 外部 FX 插件机制

#### 4.2.1 实际文件位置与生命周期

- **宿主实现不在 `stdfx`**：`RasterFxPluginHost`、`PluginInformation`、`PluginDeclaration`、`Loader`、`PluginLoadController` 都在 `toonz/sources/toonzqt/pluginhost.h` 与 `pluginhost.cpp`。`toonz/sources/stdfx/` 下没有 `pluginhost.*`。
- **SDK 头文件**：`toonz/sources/toonzqt/toonz_plugin.h`、`toonz_hostif.h`、`toonz_params.h`。
- **启动加载入口**：
  - `toonz/sources/toonz/main.cpp` 启动阶段调用 `PluginLoader::load_entries("")`；
  - `PluginLoader::load_entries`（`pluginhost.cpp`）在首次调用时创建 `PluginLoadController`，并用 `wait(16 ms)` 轮询等待加载完成；
  - `PluginLoadController` 构造时会创建 `Loader` 并移入工作 `QThread`，扫描目录固定为 `TEnv::getStuffDir() + "plugins"`；
  - `Loader::walkDirectory_()` 递归扫描所有 `*.plugin` 文件；`AddFxContextMenu` 通过 `PluginLoadController` 的 `load_finished` 信号/直接往全局 `plugin_dict_` 写结果构建菜单。

#### 4.2.2 动态库加载、符号解析与校验

`Loader::doLoad(const QString& file)`（`toonz/sources/toonzqt/pluginhost.cpp`）流程：

1. **动态库句柄**：
   - Windows：`LoadLibraryA(file.toLocal8Bit().data())`；
   - 非 Windows：`dlopen(file.toUtf8().data(), RTLD_LOCAL)`；
   - 使用 `std::shared_ptr` 保存库句柄，退出时调用 `FreeLibrary` / `dlclose`（`end_library` 辅助函数）。
2. **符号解析**：
   - `toonz_plugin_init`：必填，类型 `int (*)(toonz::host_interface_t*)`；
   - `toonz_plugin_exit`：可选，类型 `void (*)(void)`；
   - `toonz_plugin_info_list`：静态数据符号，类型 `const toonz_plugin_probe_list_t*`；
   - 若 `toonz_plugin_info_list` 为空，则回退查找函数符号 `toonz_plugin_probe`，调用后返回 `const toonz_plugin_probe_list_t*`。
3. **版本与结构校验**：
   - `is_compatible<plugin_probe_list_t, 1, 0>` 检查 `ver.major/minor` 是否为 `1.0`；
   - `check(begin, end)` 对每个 `plugin_probe_t` 检查：
     - `ver` 必须全为 `1.0`；
     - `clss` 非零；低 8 位修饰符必须是 `0` 或 `TOONZ_PLUGIN_CLASS_MODIFIER_GEOMETRIC`；主体类必须是 `TOONZ_PLUGIN_CLASS_POSTPROCESS_SLAB`；
     - `reserved_ptr_[3]`、`reserved_int_[7]`、`reserved_ptr_trail_[3]` 必须全零；
     - `handler` 非空；
     - 末尾哨兵结构必须全零。
4. **初始化宿主接口**：
   - 为每个插件 probe 分配 `host_interface_t`：`ver = {1,0}`、`query_interface = query_interface`、`release_interface = release_interface`；
   - 调用 `pi->ini_(host)`；返回非零则视为初始化失败；
   - 创建 `pi->decl_ = new PluginDeclaration(pi)`，其构造函数 `TFxDeclaration(TFxInfo(pi->desc_->id_, false), pi)` 把插件注册进 `TFxFactory`。
5. **`setup` 阶段**：
   - 若 `handler_->setup` 存在，调用 `PluginSetupMessage(pi).sendBlocking()`，在**主线程**构造一个临时 `RasterFxPluginHost` 并调用 `handler_->setup(fx)`，随后删除该临时对象；
   - `setup` 通常通过 `toonz_setup_interface_t::set_parameter_pages_with_error` 和 `add_input_port` 声明参数页与输入端口；宿主把深拷贝后的参数描述保存到 `PluginInformation::param_pages_`，把端口描述存入 `port_mapper_`。
6. **注册表**：
   - `Loader::doLoad` 发射 `load_finished(pi)`；`PluginLoadController::result(pi)` 将 `pi` 按 `pi->desc_->id_` 插入 `plugin_dict_`；
   - `PluginDescription` 从 `plugin_probe_t` 读取 `name_`、`vendor_`、`id_`、`note_`、`url_`、`clss_`、`plugin_ver_`，其中 `is_geometric()` 检查 `TOONZ_PLUGIN_CLASS_MODIFIER_GEOMETRIC`；
   - UI 菜单在 `AddFxContextMenu::loadFxPluginGroup()` / `loadFxPlugins()`（`toonz/sources/toonzqt/addfxcontextmenu.cpp`）中遍历 `plugin_dict_`，按 vendor 生成 `Plugins` 子菜单，动作 data 使用前缀 `_plg_` + 插件 id；`createFxByName` 识别 `_plg_` 并调用 `new RasterFxPluginHost(pi)` + `notify()`。

#### 4.2.3 `RasterFxPluginHost` 对 Toonz 的适配

- **构造与 `notify()`**：
  - `RasterFxPluginHost(PluginInformation *pinfo)` 增加 `pi_` 引用计数；
  - `notify()` 设置 `setName`、`createParamsByDesc()`、`createPortsByDesc()`，最后调用 `handler_->create(this)`。
- **参数映射**：
  - `createParamsByDesc()` 遍历 `param_pages_`：每个 page/group 通过 `UIPage`、`begin_group` / `end_group` 绑定 UI，每个 `toonz_param_desc_t` 调用 `createParam(desc)`；
  - `createParam` 使用 `parameter_factory(desc)`（`toonz/sources/toonzqt/plugin_param_traits.h` 等）把 `toonz_param_desc_t` 转换为 `TDoubleParamP` / `TIntParamP` / `TIntEnumParamP` / `TPixelParamP` / `TPointParamP` / `TSpectrumParamP` / `TStringParamP` / `TToneCurveParamP` 等 `TParamP`；
  - 通过 `bindPluginParam(this, desc->key, p)` 将参数放入 `TFx` 的 `TParamContainer`，并封装为插件侧 `Param` 句柄；
  - `setParamStructure` 在宿主侧对插件原始描述做版本、label、类型、key 命名、重复 key、reserved 字段等校验并深拷贝，防止插件卸载后悬空指针。
- **端口映射**：
  - `createPortsByDesc()` 遍历 `port_mapper_`，对输入端口分配 `std::shared_ptr<TRasterFxPort>` 并调用重载的 `addInputPort(name, shared_ptr)`；对输出端口分配 `new TRasterFxPort` 并调用 `addOutputPort(name, port)`，内部 `port->setFx(this)` 后挂到 `TFx::addOutputConnection`；
  - `addPortDesc` 记录端口方向与类型（`TOONZ_PORT_TYPE_RASTER`）。
- **渲染回调映射**：
  - `doGetBBox`：将 `TRenderSettings` 通过 `copy_rendering_setting()` 转为 `toonz_rendering_setting_t`，`TRectD` 转为 `toonz_rect_t`，调用 `handler_->do_get_bbox(this, &info_, frame, &rc)`，再把 rc 写回 `bbox`；
  - `doCompute`：`handler_->do_compute(this, &info_, frame, &tile)`；
  - `getMemoryRequirement`：调用 `handler_->get_memory_requirement`，当前宿主忽略其返回值并返回 0（源码注释注明 `Toonz core` 未使用该值）；
  - `canHandle`：调用 `handler_->can_handle`；若未提供，返回 `isPluginZerary()`；
  - 生命周期：`TFx` 钩子 `callStartRenderHandler()`、`callEndRenderHandler()`、`callStartRenderFrameHandler(rs, frame)`、`callEndRenderFrameHandler(rs, frame)` 分别转调 `handler_->start_render`、`end_render`、`on_new_frame`、`on_end_frame`。
  - `getMemoryRequirement` 之外，`clone()` 先复制端口与参数，再 `TFx::clone(plugin, recursive)`；`PluginDeclaration::create()` 返回 `new RasterFxPluginHost(pi_)` 并调用 `notify()`。
- **插件接口查询**：
  - `query_interface(const toonz_UUID*, void**)` 比较 UUID，使用静态接口对象返回：
    - `TOONZ_UUID_NODE` → `toonz_node_interface_t`：`get_input_port`、`get_rect`、`set_rect`、`get_param`、`set_user_data`、`get_user_data`；
    - `TOONZ_UUID_PORT` → `toonz_port_interface_t`：`is_connected`、`get_fx`；
    - `TOONZ_UUID_TILE` → `toonz_tile_interface_t`：`get_raw_address_unsafe`、`get_raw_stride`、`get_element_type`、`copy_rect`、`create_from`、`create`、`destroy`、`get_rectangle`、`safen`；
    - `TOONZ_UUID_FXNODE` → `toonz_fxnode_interface_t`：`get_bbox`、`can_handle`、`get_input_port_count`、`get_input_port`、`compute_to_tile`；
    - `TOONZ_UUID_PARAM` → `toonz_param_interface_t`：`get_type`、`get_value`、`get_string_value`、`get_spectrum_value`（结构体声明中还有 `set_value`，宿主工厂需按版本确认其可用性）；
    - `TOONZ_UUID_SETUP` → `toonz_setup_interface_t`：`set_parameter_pages`、`set_parameter_pages_with_error`、`add_input_port`。
  - 各接口函数通过 `reinterpret_cast<TTile*>`、`reinterpret_cast<TFx*>` 等将 C 句柄还原为宿主对象；`fxnode_compute_to_tile`（`toonz/sources/toonzqt/plugin_fxnode_interface.cpp`）从 `rendering_setting->context` 还原原始 `TRenderSettings`，调用上游 `TRasterFx::allocateAndCompute`。
- **示例插件**：
  - `plugins/blur/blur.cpp` 导出 `toonz_plugin_init` / `toonz_plugin_exit` 与 `TOONZ_PLUGIN_PROBE_BEGIN/END`；`handler` 表提供 `do_compute`、`do_get_bbox`、`can_handle`、`get_memory_requirement`、`node_setup` 等；`node_setup()` 使用 `set_parameter_pages_with_error` + `add_input_port(node, "IPort", TOONZ_PORT_TYPE_RASTER)`；`do_compute` 通过 `nodeif->get_input_port` / `portif->get_fx` 取得上游 `fxnode_handle_t`，再 `fxif->compute_to_tile` 计算上游 tile；
  - `plugins/geom/geom.cpp` 展示 `TOONZ_PLUGIN_CLASS_MODIFIER_GEOMETRIC` 与 `can_handle` 返回 1 的几何插件；
  - `plugins/multiplugin/multi.cpp` 展示一个库内多个 probe（`multi1.plugin` / `multi2.plugin`），并额外导出 `toonz_plugin_probe()` 函数形式。

#### 4.2.4 插件加载 sequenceDiagram

```mermaid
sequenceDiagram
    autonumber
    participant Main as 主线程
    participant PL as PluginLoader
    participant PLC as PluginLoadController
    participant L as Loader 工作线程
    participant OS as 动态库加载器
    participant P as 插件模块
    participant Dict as plugin_dict_
    Main->>PL: load_entries("")
    PL->>PLC: 创建一次加载控制器并启动
    PLC->>L: walkDirectory 扫描 $Stuff/plugins
    L->>L: 递归匹配 *.plugin
    L->>OS: dlopen 或 LoadLibraryA
    OS-->>L: 模块句柄
    L->>OS: dlsym 或 GetProcAddress 查符号
    OS-->>L: toonz_plugin_info_list / toonz_plugin_probe / init / exit
    L->>L: 校验版本、class、reserved 字段
    L->>P: toonz_plugin_init(host_interface_t)
    P-->>L: 返回 TOONZ_OK
    L->>L: 创建 PluginDeclaration(pi)
    L->>P: 主线程执行 setup(临时 RasterFxPluginHost)
    P-->>L: 声明参数页与输入端口
    L-->>PLC: load_finished(pi)
    PLC->>Dict: 按 plugin id 写入 PluginInformation
    Main->>Dict: AddFxContextMenu 构建 Plugins 菜单
```

#### 4.2.5 插件运行期计算 sequenceDiagram

```mermaid
sequenceDiagram
    autonumber
    participant RT as RenderTask
    participant H as RasterFxPluginHost
    participant P as 插件实现
    participant IF as 宿主接口对象
    participant UP as 上游 TRasterFx
    participant T as TTile
    RT->>H: doCompute(tile, frame, info)
    H->>H: copy_rendering_setting 转换 TRenderSettings
    H->>P: handler.do_compute(node, rs, frame, tile)
    P->>IF: query_interface 获取 node/param/port/tile/fxnode 接口
    IF-->>P: 返回对应接口表指针
    P->>IF: node.get_param + param.get_type/get_value
    P->>IF: node.get_input_port + port.get_fx
    P->>IF: fxnode.compute_to_tile(fx, rs, frame, rect, intile, outtile)
    IF->>UP: allocateAndCompute
    UP-->>IF: 上游输出 tile
    P->>IF: tile.get_raw_address_unsafe / get_raw_stride / get_element_type
    P->>P: 按 affine、bbox、参数处理像素
    P->>IF: tile.safen 解锁
    P-->>H: 回调返回
    H-->>RT: tile 输出完成
```

### 4.3 OpenToonz 专属格式与 FFmpeg 视频编解码流程

#### 4.3.1 `.tlv` / `.tzl` 与 `.tpl` 调色板管线

`.tlv` / `.tzl` 由 `toonz/sources/image/tzl/tiio_tzl.cpp` 的 `TLevelReaderTzl` / `TLevelWriterTzl` 处理；每帧是 `TRasterCM32`（`TPixelCM32`：ink / paint / tone 三通道），压缩器为 `TRasterCodecLZO`（LZO）。

**写管线**

1. `TLevelWriterTzl` 构造（`tiio_tzl.cpp`）：
   - 保存 `m_path`，并设置 `m_palettePath = path.withNoFrame().withType("tpl")`；
   - 初始化 `m_codec = new TRasterCodecLZO("LZO", true)`；
   - 对已存在的文件版本执行 `convertToLatestVersion()`（`currentVersion()` 返回 14 或 15，取决于 `TFilePath::useStandard()`）。
2. `TLevelWriterTzl::getFrameWriter(fid)` 返回 `TImageWriterTzl(this, fid)`；`TImageWriterTzl::save(img)` 调用 `TLevelWriterTzl::save(img, fid)` → `doSave()`：
   - `saveImage(img, fid)` 写主帧；
   - `createIcon(img, icon)` 生成缩略图：从 `TToonzImageP` 取得 CM32 光栅，调用 `TRop::makeIcon(...)`；
   - `saveImage(icon, fid, true)` 写缩略图块。
3. `saveImage()`：
   - 首次写入调用 `writeHeader(size)`，写入 `hdrSize`、`lx`、`ly`，预留 `frameCount`、偏移表位置、图标偏移表位置，最后写入 codec 标识 `"LZO "`；文件头魔数为 `TLV10`…`TLV15`；
   - 若版本较老先转换到最新版本；对 `TRasterCM32` 按 `ti->getSavebox()` 裁切；
   - `m_codec->compress(cmras, 1, buffSize)` 生成 `TRasterGR8P` 压缩缓冲；
   - 写入帧块：`savebox x0/y0/lx/ly`、压缩数据长度、`xdpi`/`ydpi`、压缩数据；
   - 在 `m_frameOffsTable` / `m_iconOffsTable` 中记录 `TzlChunk(offset, length)`；若文件已存在，则通过 `findSavingChunk()` 复用空洞并在 `m_freeChunks` 中维护空闲区域。
4. `TLevelWriterTzl::~TLevelWriterTzl()`（析构时收尾）：
   - 回写帧数、帧偏移表、图标偏移表；
   - 如果 `m_palette` 非空、`m_overwritePaletteFlag` 为真且（调色板 dirty 或 `.tpl` 不存在），用 `TOStream os(m_palettePath); os << m_palette;` 写出 `.tpl`；
   - 如果存在 `m_contentHistory`，另存同名 `.hst`；
   - 当空闲空间比例 `getFreeSpace() > 0.3` 或已删除帧时调用 `optimize()` 重写紧凑文件。

**读管线**

1. `TLevelReaderTzl` 构造时 `fopen` 并调用 `readHeaderAndOffsets()`：
   - `readVersion()` 识别 `TLV10`~`TLV15`；
   - 读取 creator（v14+ 40 字节）、`hdrSize`、`lx`、`ly`、`frameCount`、偏移表位置、图标偏移表位置、codec；
   - 按版本读取帧偏移表（v12+ 带长度字段，v15 支持多字符 suffix）与图标偏移表（v13+），并填充 `TLevel` 的帧表；
   - v10/v11 没有显式偏移表，使用连续块长度推导。
2. `loadInfo()`：若 `m_level` 尚无调色板且 `m_readPalette` 为真，调用 `readPalette()`：打开 `m_path.withNoFrame().withType("tpl")`，用 `TIStream` 查找 `<palette>` 标签并调用 `TPalette::loadData(is)`；若 `.tpl` 不存在则构造默认调色板。
3. `getFrameReader(fid)` 返回 `TImageReaderTzl(getFilePath(), fid, this)`；`TImageReaderTzl::load()` 按 `m_lrp->m_version` 分派至 `load10`、`load11`、`load13`、`load14`（v15 与 v14 相同）：
   - 读取帧块 header（savebox、dpi、压缩长度）与压缩数据；
   - `TRasterCodecLZO codec("LZO", false)` → `codec.decompress(...)`；
   - 构造 `TRasterCM32P` 与 `TToonzImageP`，设置 `savebox`、dpi，并应用 `m_region` / `m_shrink`。
   - `loadIcon()` 将 `m_isIcon = true` 后调用 `load()` 返回内嵌缩略图。

**`.tzp` / `.tpl` 的关系与差异**

- `.tzp` / `.tzu` 是**单帧 CM32 图像**，由 `toonz/sources/image/tzp/tiio_tzp.cpp` 的 `TzpReader` 通过 libtiff 自定义标签读取：`TIFFTAG_TOONZWINDOW`（savebox 窗口）、`TIFFTAG_TOONZPALETTE`（颜色数/铅笔数）、`TIFFTAG_TOONZHISTORY`；将 16/32 位 TIFF 数据转换为 `TPixelCM32`。当前 `Tiio::makeTzpWriter()` 直接 `assert(0); return 0;`，即写入路径未实现。
- `.plt` 由 `toonz/sources/image/tzp/tiio_plt.cpp` 的 `PltReader` 读取，为旧 TIFF 调色板/颜色映射；`makePltWriter()` 同样为 `assert(0)`。
- `.tlv` 的调色板 `.tpl` 不是 `Tiio` 图像格式，而是 `TPalette` 经 `TOStream` 序列化的伴随文件；`initImageIo` 只执行 `TFileType::declare("tpl", TFileType::PALETTE_LEVEL)`，并没有为 `.tpl` 注册 `Tiio::Reader`。
- `TLevelWriterTzl` / `TLevelReaderTzl` 也负责 `.tzl`（`initImageIo` 同时注册 `tzl` 与 `tlv`）。

#### 4.3.2 `.tlv` 读写 sequenceDiagram

```mermaid
sequenceDiagram
    autonumber
    participant W as TLevelWriterTzl
    participant IW as TImageWriterTzl
    participant LZO as TRasterCodecLZO
    participant PAL as TPalette 与 .tpl
    participant R as TLevelReaderTzl
    participant IR as TImageReaderTzl
    participant S as TIStream/TOStream
    W->>W: 构造时设置 m_palettePath 为同名 .tpl
    W->>IW: getFrameWriter(fid) 返回 TImageWriterTzl
    IW->>W: save(img, fid)
    W->>W: doSave 调用 saveImage 写主帧
    W->>LZO: compress(TRasterCM32)
    LZO-->>W: GR8 压缩缓冲
    W->>W: 写 savebox/dpi/长度/压缩数据并更新 TzlChunk 表
    W->>LZO: createIcon 后再次 compress 缩略图
    W->>S: 析构时回写帧数、帧偏移表、图标偏移表
    W->>PAL: 析构时 TOStream 写出 palette 到 .tpl
    R->>R: 构造时 readHeaderAndOffsets 解析版本与偏移表
    R->>S: loadInfo 时 TIStream 读取同名 .tpl
    R->>IR: getFrameReader(fid) 返回 TImageReaderTzl
    IR->>R: 读取帧块并按版本 load10/11/13/14
    IR->>LZO: decompress 得到 TRasterCM32
    LZO-->>IR: 构造 TToonzImageP
```

#### 4.3.3 `.pli` 矢量层级管线

`.pli` 由 `toonz/sources/image/pli/tiio_pli.cpp` 与 `pli_io.cpp` / `tags.cpp` 处理，核心是 `ParsedPli` 及其内部的 `ParsedPliImp`。文件内容是由 `PliTag` 派生标签组成的流，`PliTag::Type`（`pli_io.h`）包含：

- `PALETTE` / `PALETTE_WITH_ALPHA`、`STYLE_NGOBJ`、`COLOR_NGOBJ`；
- `THICK_QUADRATIC_CHAIN_GOBJ` / `THICK_QUADRATIC_LOOP_GOBJ`（`ThickQuadraticChainTag`，保存 `TThickQuadratic` 链与 `TStroke::OutlineOptions`）；
- `GROUP_GOBJ`（`GroupTag`，类型有 `STROKE`、`SKETCH_STROKE`、`LOOP`、`FILL_SEED`、`PALETTE`）；
- `IMAGE_GOBJ` / `IMAGE_BEGIN_GOBJ`（帧数据与帧起始标记）；
- `INTERSECTION_DATA_GOBJ`（`IntersectionDataTag`，保存 `TVectorImage::IntersectionBranch` 数组，用于区域填充结果）；
- `PRECISION_SCALE_GOBJ`、`AUTOCLOSE_TOLERANCE_GOBJ`、`OUTLINE_OPTIONS_GOBJ`、`GEOMETRIC_TRANSFORMATION_GOBJ`、`TEXT` 等。

**写管线**

1. `TLevelWriterPli::getFrameWriter(fid)` 返回 `TImageWriterPli(path, fid, this)`；`TImageWriterPli::save(img)`：
   - 要求 `TVectorImageP`；
   - 递增 `m_lwp->m_frameNumber`，按需创建 `ParsedPli` 并设置 creator；
   - `buildPalette()` 遍历 `TVectorImage` 的 `TPalette`，把页面名、风格参数用 `TColorStyle::save()` 经 `PliOutputStream` 转为 `TStyleParam` 列表，构造 `StyleTag` 与 `PALETTE` 分组；
   - 写入 `PrecisionScaleTag`、`AutoCloseToleranceTag`（按需）；
   - 遍历 `TVectorImage` 的每条 `TStroke`：若未分组，`putStroke()` 将 `TStroke::getChunk()` 的每条 `TThickQuadratic` 收集为 `ThickQuadraticChainTag`，若描边 `outlineOptions` 非默认则插入 `StrokeOutlineOptionsTag`；若成组则递归 `makeGroup()` 生成 `GroupTag`；
   - 若 `getFillData()` 得到非空 `IntersectionBranch[]`，附加 `IntersectionDataTag`；
   - 将整帧 tags 包成 `ImageTag` 并 `pli->addTag(...)`。
2. **最终文件写入在析构阶段**：`TLevelWriterPli::~TLevelWriterPli()` 在 `m_pli` 存在时：
   - 构造并前置添加 `GroupTag(GroupTag::PALETTE, ...)`（调色板标签组）；
   - 若 `m_contentHistory` 非空，添加 `TextTag` 保存序列化历史；
   - 调用 `m_pli->writePli(m_path)`。`ParsedPliImp::writePli()` 写入魔数、主/次版本、creator、文件长度占位、帧数、autoclose tolerance，然后按 tag 链表调用 `writeTag()`，最后写 `END_CNTRL`。

**读管线**

1. `TLevelReaderPli::loadInfo()` 构造 `ParsedPli(getFilePath())` 后调用 `m_pli->loadInfo(m_readPalette, palette, history)`：
   - `ParsedPliImp::loadInfo()` 读取文件头、帧数、autoclose tolerance；
   - 流式遍历 tags：遇到 `IMAGE_BEGIN_GOBJ` 记录 `TFrameId → 帧数据起始偏移`（v150 支持 suffix 长度）；遇到 `STYLE_NGOBJ` / `PALETTE` 分组时读入调色板；遇到 `TEXT` 读入 `TContentHistory`；
   - `readPalette()`（`tiio_pli.cpp`）解析 `GroupTag(PALETTE)` 中的 `StyleTag`，对每个 `StyleTag` 用 `PliInputStream` + `TColorStyle::load()` 还原风格，特殊处理参考图路径、页名、多调色板帧、旧版/新版 PLI 差异与 TrailCycle 扩展字段；
   - 返回 `TLevel` 帧表并设置 palette。
2. `TLevelReaderPli::getFrameReader(fid)` 返回 `TImageReaderPli(path, fid, this)`；`TImageReaderPli::load()` → `doLoad()`：
   - 调用 `ParsedPli::loadFrame(fid)` 定位并读出 `ImageTag`；
   - 新建 `TVectorImage`，设置 `autocloseTolerance`；
   - 遍历 `ImageTag` 子对象：
     - `GROUP_GOBJ` → `createGroup()` 递归处理 `COLOR_NGOBJ`、`OUTLINE_OPTIONS_GOBJ`、`GROUP_GOBJ`、`THICK_QUADRATIC_CHAIN_GOBJ`；
     - `THICK_QUADRATIC_CHAIN_GOBJ` → `createStroke()` 通过 `TStroke::create(chunks)` 重建笔画，设置 `styleId`、`outlineOptions`、`selfLoop`，调用 `TVectorImage::addStroke()`；
     - `COLOR_NGOBJ` / `OUTLINE_OPTIONS_GOBJ` 更新当前 `CreateStrokeData`；
     - `INTERSECTION_DATA_GOBJ` → `readRegionVersion4x()` 设置 `TVectorImage` 的 fill data；
     - `AUTOCLOSE_TOLERANCE_GOBJ` 更新容差；
   - 最后调用 `outVectImage->findRegions()` 重建区域，返回 `TVectorImageP`。

#### 4.3.4 FFmpeg 视频编解码流程（外部进程，不是 libav）

当前 `toonz/sources/image/ffmpeg/` 不使用 `libavcodec` / `libavformat` 链接，而是通过 `toonz/sources/toonzlib/thirdparty.cpp` 的 `ThirdParty` 封装启动外部 `ffmpeg` / `ffprobe` 可执行文件：

- `ThirdParty::runFFmpeg(QProcess&, QStringList)` / `runFFprobe(...)`：根据 Preferences 中的 `ffmpegPath` 拼接 `ffmpeg` / `ffprobe` 可执行路径，调用 `process.start()`；
- `ThirdParty::checkFFmpeg()`：检查该目录同时存在 `ffmpeg` 与 `ffprobe`；
- `ThirdParty::autodetectFFmpeg()` / `initialize()`：自动搜索 PATH、当前目录、`./ffmpeg`、`./ffmpeg/bin`、`/usr/bin` 等并写回偏好（`toonz/sources/toonzlib/preferences.cpp` 定义 `ffmpegPath`、`ffmpegTimeout`、`ffmpegMultiThread`）；
- `initImageIo()` 注册自编 FFmpeg 格式前会检查 `ThirdParty::checkFFmpeg()` 与 `Ffmpeg::checkFormat(...)`；
- `Ffmpeg::checkFormat(format)` 执行 `ffmpeg -formats`，输出缓存 1 小时；
- 所有中间文件在 `ToonzFolder::getCacheRootFolder() + "/ffmpeg"` 下，使用 `QFileInfo` 全路径 MD5 前 6 位作为 `m_tempBaseName`，中间图像为 PNG（`m_intermediateFormat = "png"`），命名的格式为 `m_tempBaseName + "_in%06d.png"`。

**编码（`TLevelWriterMp4` / `TLevelWriterGif` / `TLevelWriterWebm` / `TLevelWriterAPng` / `TLevelWriterFFMov`）**

- 各 writer 构造函数持有 `Ffmpeg *ffmpegWriter`，并在 `saveSoundTrack(TSoundTrack*)` 中调用 `Ffmpeg::saveSoundTrack()`；
- 每帧 `TImageWriter*::save(img)` 调用 writer 的 `save(img, frameIndex)`，最终调用 `Ffmpeg::createIntermediateImage(img, frameIndex)`：
  - 将 `TImageP` 转为 `TRasterImageP`，按 `m_bpp` 转为 32 位 ARGB（float/64 位先做 clamp 或 `TRop::convert`），`yMirror()` 调整行序；
  - 用 `QImage(raster32->getRawData(), m_lx, m_ly, stride, QImage::Format_ARGB32)` 包装并 `QImage::save(tempPath, "PNG")`；
  - 将临时文件路径加入 `m_cleanUpList`；
- 各 writer **在析构函数中**调用 `Ffmpeg::runFfmpeg(preArgs, postArgs, ...)`，由 `runFfmpeg()` 组装参数并 `QProcess` 启动 `ffmpeg`：
  - mp4（`tiio_mp4.cpp`）：`-framerate`、`-pix_fmt yuv420p`、`-s WxH`、`-b bitrate`，按 Quality 设置码率/CRF，并在 `saveSoundTrack` 时附加原始 PCM 输入；
  - gif（`tiio_gif.cpp`）：`-r`、`-filter_complex` 中的 `palettegen` / `paletteuse`、帧率、缩放、调色板模式、`-gifflags`、循环选项；
  - webm（`tiio_webm.cpp`）：VP8/VP9 参数、CRF、关键帧间隔、`-cpu-used`、alpha/无损选项；
  - apng（`tiio_apng.cpp`）：APNG 格式参数与缩放/循环/扩展 PNG 选项；
  - ffmov（`tiio_ff_mov.cpp`）：`-c:v prores_ks`、`-pix_fmt yuva444p10le`、`-profile:v 4` 等；
- `runFfmpeg()` 默认 `asynchronous=true`，通过 `ThirdParty::waitAsyncProcess(process, timeout)` 在事件循环中等待并处理错误/超时；`waitFfmpeg` 超时来自 `ThirdParty::getFFmpegTimeout()`；
- 音频侧：`Ffmpeg::saveSoundTrack()` 把 `TSoundTrack` 原始数据写入 `m_tempBaseName_in.raw`，格式按样本类型/位深生成 `s16le` / `s24le` / `f32le` 等，并构造 `-f <format> -ar <rate> -ac <channels> -i <raw>` 参数追加到 ffmpeg 命令；
- `cleanUpFiles()` 删除 `m_cleanUpList` 中的中间 PNG、原始音频和缓存文件；`FfmpegTempFileGuard` 用于 RAII 清理。

**解码（`TLevelReaderMp4` / `TLevelReaderGif` / `TLevelReaderWebm` / `TLevelReaderAPng` / `TLevelReaderFFMov` / 通用 `TLevelReaderFFmpeg`）**

- 各 `TLevelReader*` 构造时创建 `Ffmpeg`、`setPath(m_path)`、`disablePrecompute()`，并调用 `getInfo()`：
  - `getInfo()` 先查缓存 `<hash>.txt`（内容为 `lx ly fps frameCount`）；不存在则调用 `getSize()`、`getFrameRate()`、`getFrameCount()`；
  - `getSize()` 通过 `ffprobe -v error -of flat=s=_ -select_streams v:0 -show_entries stream=height,width <path>` 获取宽高；
  - `getFrameRate()` 先查 `r_frame_rate`，失败再查 `avg_frame_rate`，解析 `num/den`；
  - `getFrameCount()` 先按 `duration * frameRate` 估算，失败再用 `-count_frames -show_entries stream=nb_read_frames`；
- 首次 `load(frameIndex)` 调用 `Ffmpeg::getFramesFromMovie()`：
  - 若缓存 PNG 不存在，通过 `ffprobe` 查 `codec_name`，对 VP9/VP8/AV1 追加对应 `-vcodec libvpx-vp9/libvpx/libaom-av1` 以兼容解码，再执行 `ffmpeg -threads auto -i <movie> -y -f image2 <cache>/<hash>_in%06d.png` 将整部影片解为 PNG 序列（`checkFormat` 已确认 ffmpeg 支持该格式）；
  - 把所有帧文件加入清理列表；
- `getImage(frameIndex)` 读取对应的缓存 PNG：`QImage::load(..., "PNG")`，转换为 `Format_ARGB32`，拷贝到 `TRasterPT<TPixelRGBM32>`，`yMirror()` 后返回 `TRasterImageP`；
- `TLevelReaderFFmpeg::getFrameReader(fid)` 返回 `TImageReaderFFmpeg`，其 `load()` 调用 `TLevelReaderFFmpeg::load(frameIndex)`；`loadInfo()` 按 `frameCount` 生成 `TLevel` 空帧表；
- `initImageIo()` 在 `ThirdParty::checkFFmpeg()` 成立时注册：
  - `webm` / `gif` / `mp4` / `apng`（`TLevelWriter::define(..., true)` + `TLevelReader::define` + `Tiio::defineWriterProperties`）；
  - 通用 reader：`webp`、`ffvideo` 映射到 `TLevelReaderFFmpeg::create`；
  - 若 QuickTime 不可用且 ffmpeg 支持 `mov` / `3gp`，注册 `TLevelWriterFFMov` / `TLevelReaderFFMov`，以及 3gp 的 `TLevelReaderFFmpeg`。

**FFmpeg 编解码 sequenceDiagram**

```mermaid
sequenceDiagram
    autonumber
    participant RT as 调用方或 RenderTask
    participant LWM as TLevelWriterMp4
    participant F as Ffmpeg
    participant Q as QProcess
    participant X as 外部 ffmpeg/ffprobe
    participant FS as ffmpeg 缓存目录
    participant LWR as TLevelReaderMp4
    RT->>LWM: 逐帧 save(img, frameIndex)
    LWM->>F: createIntermediateImage(img, frameIndex)
    F->>FS: QImage 保存为 PNG 序列
    RT->>LWM: 析构 writer
    LWM->>F: runFfmpeg(preArgs, postArgs)
    F->>Q: ThirdParty::runFFmpeg
    Q->>X: 启动 ffmpeg 合成视频
    X->>FS: 读取 PNG 序列
    X-->>LWM: 写出 mp4/gif/webm/apng/mov
    F->>FS: cleanUpFiles 清理中间文件
    Note over LWR,X: 读取流程
    LWR->>F: getInfo()
    F->>Q: runFfprobe
    Q->>X: 查询宽高/帧率/帧数
    X-->>F: 返回文本并写入 .txt 缓存
    LWR->>F: getFramesFromMovie()
    F->>Q: ffmpeg -i movie -f image2
    Q->>X: 解码全片为 PNG 序列
    LWR->>F: getImage(frameIndex)
    F->>FS: 读取 PNG
    F-->>LWR: TRasterImageP
```

**音频 FFmpeg 读取补充**

`toonz/sources/sound/ffmpeg/tsio_ffmpeg.cpp` 的 `TSoundTrackReaderFFmpeg::load()`：

- `ThirdParty::runFFmpegAudio(ffmpeg, m_path.getQString(), "-")` 构造类似 `ffmpeg -y -i <src> -f s16le -ac 2 -ar 44100 -` 的命令；
- `ThirdParty::readFFmpegAudio()` 读取 stdout 的原始字节；
- 以 `sampleCount = rawAudio.size() / 4` 构造 `TSoundTrackStereo16(44100, 2, sampleCount)` 并 `memcpy` 样本；
- 对应扩展名在 `initSoundIo()` 中注册为 `mp3`、`ogg`、`flac`、`m4a`、`aac`、`ffaudio`，仅读取、不写出。

## 5. 关键类与源码文件索引

### 5.1 FX 与颜色风格核心

| 类 / 结构体 | 精确源码路径 | 关键方法 / 字段 | 职责 |
|---|---|---|---|
| `TFx` | `toonz/sources/include/tfx.h`、`toonz/sources/common/tfx/tfx.cpp` | `addInputPort`、`connect`、`disconnect`、`clone`、`getAlias`、`loadData`/`saveData`、`getParams`、`getAttributes` | FX 基类；端口、参数容器、持久化、克隆、观察者 |
| `TFxPortT<T>` / `TRasterFxPort` | `toonz/sources/include/tfx.h`、`trasterfx.h` | `setFx`、`getFx`、`isConnected`、`operator->` | 类型安全输入端口；引用计数与输出连接维护 |
| `TFxDeclaration` / `TFxDeclarationT<T>` | `toonz/sources/include/tfx.h`、`toonz/sources/common/tfx/tfx.cpp` | `create()`、`getDeclaration()` | 将 FX 类型注册进 `TFxFactory` 的静态工厂声明 |
| `TFxFactory` | `toonz/sources/common/tfx/tfx.cpp` | `add`、`create`、`getFxInfos`、`getFxInfo` | 全局“FX identifier 到声明”映射 |
| `TParam` / `TParamContainer` | `toonz/sources/include/tparam.h`、`toonz/sources/include/tparamcontainer.h` | `getValueAlias`、`addObserver`、`bindParam` | 参数值、关键帧、观察者与参数序列化 |
| `TRasterFx` | `toonz/sources/include/trasterfx.h`、`toonz/sources/tnzbase/trasterfx.cpp` | `compute`、`dryCompute`、`doCompute`、`doDryCompute`、`getBBox`、`doGetBBox`、`getMemoryRequirement`、`canHandle`、`handledAffine`、`applyAffine`、`getAlias` | 可渲染 FX 核心接口与通用渲染/缓存流程 |
| `TRenderSettings` | `toonz/sources/include/trasterfx.h` | `m_affine`、`m_bpp`、`m_maxTileSize`、`m_linearColorSpace`、`m_colorSpaceGamma`、`m_quality`、`m_isCanceled`、`m_offScreenSurface` | 单次 FX 计算上下文（仿射、bpp、tile 预算、色彩空间、取消标志等） |
| `TZeraryFx` | `toonz/sources/include/tzeraryfx.h` | `getColumnFx()` | 零元 FX 基类，关联 `TZeraryColumnFx` |
| `TStandardRasterFx` / `TStandardZeraryFx` | `toonz/sources/stdfx/stdfx.h` | `getPluginId()`、`FX_PLUGIN_DECLARATION`、`FX_PLUGIN_IDENTIFIER` | 内置 FX 基类与 `"STD"` 前缀注册宏 |
| `TGeometryFx` / `TGeometryPort` | `toonz/sources/include/trasterfx.h` | `getPlacement`、`getParentPlacement`、`doCompute`、`doGetBBox` | 参与几何放置的 FX 基类 |
| `FxDag` | `toonz/sources/include/toonz/fxdag.h`、`toonz/sources/toonzlib/fxdag.cpp` | `checkLoop`、`isRendered`、`isControl`、`assignUniqueId`、`saveData`/`loadData` | Xsheet 级 FX 图结构、唯一 ID、连接与序列化 |
| `TRenderer` / `RenderTask` | `toonz/sources/include/trenderer.h`、`toonz/sources/common/tfx/trenderer.cpp` | `startRendering`、`stopRendering`、`abortRendering`、`RenderTask::preRun/run/buildTile` | 多线程渲染调度、状态机（FIRSTRUN/TESTRUN/COMPUTING）、tile 池 |
| `TFxCacheManager` / `ResourceBuilder` | `toonz/sources/include/tfxcachemanager.h`、`toonz/sources/common/tfx/tfxcachemanager.cpp` | `getResource`、`declareResource`、`simBuild`、`build`、`recursiveRectSubdivide` | 渲染期缓存协调、tile 细分与缓存上传/下载 |
| `TPassiveCacheManager` | `toonz/sources/include/tpassivecachemanager.h`、`toonz/sources/common/tfx/tpassivecachemanager.cpp` | `getResource`、`enableCache`、`disableCache`、`onFxChanged`、`onXsheetChanged`、`invalidateLevel` | 用户显式指定节点的持久被动缓存与上下文管理 |
| `TColorStyle` / `TRasterStyleFx` | `toonz/sources/include/tcolorstyles.h`、`toonz/sources/common/tvrender/tcolorstyles.cpp` | `clone`、`getTagId`、`getBrushIdName`、`save/load`、`makeStrokeProp`、`makeRegionProp`、`getRasterStyleFx` | 颜色风格抽象与独立 tagId 注册体系 |
| `TColorStyle::ColorStyleList` | `toonz/sources/common/tvrender/tcolorstyles.cpp` | `declare`、`create(int)`、`create(string)`、`getAllTags` | 颜色风格原型表（文件内匿名命名空间单例） |
| `ShaderInterface` | `toonz/sources/include/stdfx/shaderinterface.h`、`toonz/sources/stdfx/shaderinterface.cpp` | `isValid`、`parameters`、`inputPorts`、`makeProgram` | 解析 XML 定义的 GLSL Shader FX 接口 |
| `ShadingContext` | `toonz/sources/include/stdfx/shadingcontext.h`、`toonz/sources/stdfx/shadingcontext.cpp` | `makeCurrent`、`resize`、`loadTexture`、`draw`、`transformFeedback` | 离屏 OpenGL 渲染上下文与 FBO 管理 |
| `ShaderFx` / `ShaderFxDeclaration` | `toonz/sources/stdfx/shaderfx.cpp` | `initialize`、`doGetBBox`、`doCompute`、`doDryCompute`、`ShaderFxDeclaration::create` | 把 GLSL shader 包装成 `TStandardZeraryFx` 并注册到 `TFxFactory` |
| `Iwa_BloomFx` | `toonz/sources/stdfx/iwa_bloomfx.h`、`toonz/sources/stdfx/iwa_bloomfx.cpp` | `doCompute`、`computeAutoGain`、`setSourceTileToMat` | OpenCV 实现的 Bloom FX（条件加入 CMake） |
| `naru_lazybrush` | `toonz/sources/stdfx/naru_lazybrush.cpp` | `doCompute` 等 | 基于 OpenCV 的 LazyBrush 节点 |

### 5.2 媒体 I/O 核心

| 类 / 结构体 | 精确源码路径 | 关键方法 | 职责 |
|---|---|---|---|
| `TImageReader` / `TImageWriter` | `toonz/sources/include/timage_io.h`、`toonz/sources/common/timage_io/timage_io.cpp` | `open`、`load`、`load0`、`save`、`setProperties` | 单帧图像读取/写入，`Tiio` 分派，像素格式与行序转换 |
| `TLevelReader` / `TLevelWriter` | `toonz/sources/include/tlevel_io.h`、`toonz/sources/common/timage_io/tlevel_io.cpp` | `loadInfo`、`getFrameReader`、`getFrameWriter`、`save`、`define`、`renumberFids` | 多帧 level 抽象、格式工厂表、默认目录扫描/多文件帧管理 |
| `Tiio::Reader` / `Writer` / `VectorReader` / `VectorWriter` | `toonz/sources/include/tiio.h`、`toonz/sources/common/tiio/tiio.cpp` | `open`、`readLine`、`writeLine`、`skipLines`、`read`、`write`、`makeReader` / `makeWriter` | 单帧像素/矢量流式编解码抽象与 `TiioTable` |
| `TLevelReaderTzl` / `TLevelWriterTzl` | `toonz/sources/image/tzl/tiio_tzl.h`、`tiio_tzl.cpp` | `loadInfo`、`getFrameReader`、`saveImage`、`save`、`readPalette`、`writeHeader` | `.tlv` / `.tzl` 文件容器、LZO 压缩帧、偏移表、`.tpl` 调色板 |
| `TImageReaderTzl` / `TImageWriterTzl` | `toonz/sources/image/tzl/tiio_tzl.cpp` | `load`（按版本分派）、`loadIcon`、`save` | `.tlv` 单帧读取/写入与缩略图 |
| `TzpReader` / `PltReader` | `toonz/sources/image/tzp/tiio_tzp.cpp`、`tiio_plt.cpp` | `open`、`readLine`、`getTzpPaletteColorNames` | `.tzp` / `.tzu` CM32 TIFF 读取、旧 `.plt` 调色板读取 |
| `TLevelReaderPli` / `TLevelWriterPli` | `toonz/sources/image/pli/tiio_pli.h`、`tiio_pli.cpp` | `loadInfo`、`getFrameReader`、`getFrameWriter` | `.pli` 层级入口与调色板协同 |
| `TImageReaderPli` / `TImageWriterPli` | `toonz/sources/image/pli/tiio_pli.cpp` | `load`、`doLoad`、`save` | `.pli` 帧读取/写入、**写入延迟到 `TLevelWriterPli` 析构** |
| `ParsedPli` / `ParsedPliImp` | `toonz/sources/image/pli/pli_io.h`、`pli_io.cpp` | `loadInfo`、`loadFrame`、`writePli`、`addTag` | `.pli` 标签树解析、帧偏移索引、整体写出 |
| `ThickQuadraticChainTag` / `GroupTag` / `ImageTag` / `ColorTag` / `StyleTag` / `IntersectionDataTag` | `toonz/sources/image/pli/pli_io.h`、`pli_io.cpp`、`tags.cpp` | 读/写 tag 字段 | PLI 几何、颜色、分组、填充区域数据模型 |
| `Ffmpeg` | `toonz/sources/image/ffmpeg/tiio_ffmpeg.h`、`tiio_ffmpeg.cpp` | `checkFormat`、`createIntermediateImage`、`runFfmpeg`、`runFfprobe`、`getInfo`、`getFramesFromMovie`、`getImage`、`cleanUpFiles` | 外部 FFmpeg/ffprobe 进程封装、缓存与中间 PNG 管理 |
| `TLevelWriterMp4` / `TLevelReaderMp4` | `toonz/sources/image/ffmpeg/tiio_mp4.h`、`tiio_mp4.cpp` | `save`、`saveSoundTrack`、`load`、`getFrameReader` | MP4 编码/解码包装 |
| `TLevelWriterGif` / `TLevelReaderGif` | `toonz/sources/image/ffmpeg/tiio_gif.h`、`tiio_gif.cpp` | 同上 | GIF 调色板/滤镜链编码与解码 |
| `TLevelWriterWebm` / `TLevelReaderWebm` | `toonz/sources/image/ffmpeg/tiio_webm.h`、`tiio_webm.cpp` | 同上 | WebM/VP8/VP9 编码与解码 |
| `TLevelWriterAPng` / `TLevelReaderAPng` | `toonz/sources/image/ffmpeg/tiio_apng.h`、`tiio_apng.cpp` | 同上 | APNG 编码与解码 |
| `TLevelWriterFFMov` / `TLevelReaderFFMov` | `toonz/sources/image/ffmpeg/tiio_ff_mov.h`、`tiio_ff_mov.cpp` | 同上 | QuickTime 不可用时的 MOV 编解码回退 |
| `TLevelReaderFFmpeg` | `toonz/sources/image/ffmpeg/tiio_ffmpeg.h`、`tiio_ffmpeg.cpp` | `loadInfo`、`getFrameReader`、`load`、`getSize` | 通用 FFmpeg 视频读取器（`webp`、`ffvideo`、部分 `3gp`） |
| `PngReader` / `PngWriter` | `toonz/sources/image/png/tiio_png.cpp` | `open`、`readLine`、`writeLine` | libpng 编解码 |
| `TifReader` / `TifWriter` | `toonz/sources/image/tif/tiio_tif.cpp` | `open`、`readLine`、`writeLine` | libtiff 编解码；`.tzi` 读取 |
| `ExrReader` / `ExrWriter` | `toonz/sources/image/exr/tiio_exr.cpp` | `open`、`readLine`、`writeLine` | tinyexr 读写、线性色彩空间 |
| `TLevelReaderPsd` / `TLevelWriterPsd` | `toonz/sources/image/psd/tiio_psd.h`、`tiio_psd.cpp` | `loadInfo`、`getFrameReader`、`save` | PSD 分层读取；写入当前为骨架 |
| `TLevelReaderSvg` / `TLevelWriterSvg` | `toonz/sources/image/svg/tiio_svg.h`、`tiio_svg.cpp` | `loadInfo`、`getFrameReader`、`getFrameWriter` | SVG 矢量导入/导出，内嵌解析器 |
| `TLevelWriterSprite` | `toonz/sources/image/sprite/tiio_sprite.h`、`tiio_sprite.cpp` | `save`、`getFrameWriter`、析构拼图 | Spritesheet 导出（PNG + TXT） |
| `TLevelReaderMesh` / `TLevelWriterMesh` | `toonz/sources/image/mesh/tiio_mesh.h`、`tiio_mesh.cpp` | `getFrameReader`、`getFrameWriter` | `.mesh` 网格层级序列化 |
| `TLevelReaderTzm` / `TLevelWriterTzm` | `toonz/sources/image/tzm/tiio_tzm.cpp` | `loadInfo`、`getFrameReader`、析构写 `TVariant` | `.tzm` 元数据层级 |
| `TSoundTrackReader` / `Writer` | `toonz/sources/include/tsound_io.h`、`toonz/sources/common/tsound/tsound_io.cpp` | `load`、`save`、`define` | 音频格式抽象与查找表 |
| `TSoundTrackReaderWav` / `WriterWav` | `toonz/sources/sound/wav/tsio_wav.h`、`tsio_wav.cpp` | `load`、`save` | WAV RIFF 读写 |
| `TSoundTrackReaderAiff` / `WriterAiff` | `toonz/sources/sound/aiff/tsio_aiff.h`、`tsio_aiff.cpp` | `load`、`save` | AIFF/AIFC 读写 |
| `TSoundTrackReaderFFmpeg` | `toonz/sources/sound/ffmpeg/tsio_ffmpeg.h`、`tsio_ffmpeg.cpp` | `load` | MP3/OGG/FLAC/M4A/AAC 经 ffmpeg 转原始 PCM |
| `ThirdParty` | `toonz/sources/include/thirdparty.h`、`toonz/sources/toonzlib/thirdparty.cpp` | `checkFFmpeg`、`runFFmpeg`、`runFFprobe`、`runFFmpegAudio`、`waitAsyncProcess` | 外部工具路径发现、QProcess 执行、超时等待 |

### 5.3 外部插件核心

| 类 / 结构体 | 精确源码路径 | 关键方法 / 字段 | 职责 |
|---|---|---|---|
| `toonz_plugin_probe_t` / `toonz_nodal_rasterfx_handler_t` | `toonz/sources/toonzqt/toonz_plugin.h`、`toonz_hostif.h` | `ver`、`name`、`vendor`、`id`、`clss`、`handler`；`create/destroy/setup`、`do_compute`、`do_get_bbox`、`can_handle`、`get_memory_requirement`、`on_new_frame/on_end_frame`、`start_render/end_render` | 插件导出探测信息与节点回调表 |
| `toonz_host_interface_t` 与各接口表 | `toonz/sources/toonzqt/toonz_hostif.h` | `query_interface`、`release_interface`；node/port/tile/fxnode/param/setup 接口函数 | 插件通过 UUID 从宿主取得 C ABI 接口 |
| `toonz_param_page_t` / `group` / `desc` | `toonz/sources/toonzqt/toonz_params.h` | 版本、label、key、`traits_tag`、union `traits` | 参数树描述结构 |
| `PluginDescription` | `toonz/sources/toonzqt/pluginhost.h`、`pluginhost.cpp` | `is_geometric`、`fullname_`、`plugin_ver_` | 静态插件描述 |
| `PluginInformation` | `toonz/sources/toonzqt/pluginhost.h`、`pluginhost.cpp` | `library_`、`handler_`、`host_`、`decl_`、`param_pages_`、`port_mapper_`、`add_ref`/`release` | 单个被加载插件的宿主侧元数据与生命周期 |
| `PluginDeclaration` | `toonz/sources/toonzqt/pluginhost.h`、`pluginhost.cpp` | `create()` | 把插件节点挂入 `TFxFactory` 的声明对象 |
| `RasterFxPluginHost` | `toonz/sources/toonzqt/pluginhost.h`、`pluginhost.cpp` | `notify`、`createParamsByDesc`、`createPortsByDesc`、`doGetBBox`、`doCompute`、`canHandle`、`clone` | `TRasterFx` 与外部插件的适配器、参数/端口/渲染桥接 |
| `Loader` / `PluginLoadController` / `PluginLoader` | `toonz/sources/toonzqt/pluginhost.h`、`pluginhost.cpp` | `walkDirectory_`、`doLoad`、`load_entries`、`create_host`、`create_menu_items` | 工作线程扫描 `.plugin`、动态库加载、符号解析、结果回主线程 |
| `Plugin_*_interface` 实现 | `toonz/sources/toonzqt/plugin_fxnode_interface.cpp`、`plugin_port_interface.cpp`、`plugin_tile_interface.cpp`、`plugin_param_interface.cpp`、`plugin_param_view_interface.cpp`、`plugin_ui_page_interface.cpp` | 各类句柄转换与函数回调 | C ABI 与 C++ 对象模型之间的桥接 |
| 示例插件 | `plugins/blur/blur.cpp`、`plugins/geom/geom.cpp`、`plugins/multiplugin/multi.cpp` | `toonz_plugin_init`、`toonz_plugin_exit`、`TOONZ_PLUGIN_PROBE_*`、`node_setup`、`do_compute` | 插件开发参考模板 |

## 6. 二次开发指南与扩展点

### 6.1 开发一个内置 `stdfx` 特效节点

#### 步骤清单

1. 在 `toonz/sources/stdfx/` 新建 `myfx.cpp`（如包含辅助算法，可增加头文件到 `HEADERS`）。包含：
   - `#include "stdfx.h"`
   - `#include "tfxparam.h"`
   - 按需 `#include "trop.h"`、`"texception.h"`、`"tparam.h"` 等。
2. 定义 `class MyFx final : public TStandardRasterFx`，放入 `FX_PLUGIN_DECLARATION(MyFx)`，声明 `TRasterFxPort` 与参数成员（如 `TDoubleParamP m_amount`）。
3. 构造函数中：
   - `bindParam(this, "amount", m_amount);`（若参数不宜暴露给 UI，可传 `hidden=true`）；
   - `addInputPort("Source", m_input);`；
   - 设置 `setValueRange`、`setMeasureName("fxLength")` 等；
   - 需要浮点精度时调用 `enableComputeInFloat(true)`。
4. 实现纯虚函数：
   - `doGetBBox`：返回该节点可能输出的最大包围盒；**不要应用 `info.m_affine`**（`TRasterFx::getBBox` 会统一应用）；
   - `doCompute`：对目标 `tile` 计算输出；可通过 `m_input->compute(tile, frame, info)` 直接让上游填充同一 `TTile`，或通过 `m_input->allocateAndCompute(...)` 计算更大的输入 tile 后再采样/模糊；
   - `canHandle`：若节点能自行处理仿射（旋转/缩放/透视等）则返回 `true`，否则返回 `false`，由 `TrFx` 节点补做仿射重采样；常见简单滤镜返回 `true` 即可。
5. 若节点会读取超出输出 tile 的输入邻域（如 Blur），**必须**重写：
   - `transform(...)`：把输出矩形/设置映射到输入矩形/设置；
   - `doDryCompute(...)`：按与 `doCompute` 相同的输入调用关系递归调用子节点的 `dryCompute`（默认实现会对每个输入端口直接调用 `transform` 后递归，简单节点可不重写）；
   - `getMemoryRequirement(...)`：按最大临时分配返回 MB 数；返回负值可禁止缓存细分。
6. 在 `.cpp` 文件末尾用宏注册：`FX_PLUGIN_IDENTIFIER(MyFx, "myFx")`；实际类型为 `"STD_myFx"`（`PLUGIN_PREFIX` 为 `"STD"`）。
7. 在 `toonz/sources/stdfx/CMakeLists.txt`：
   - 将 `myfx.cpp` 加入 `set(SOURCES ...)`；
   - 若新增头文件，将 `myfx.h` 加入 `set(HEADERS ...)`；
   - 若使用额外第三方库，按现有 `GLEW` / `OpenCV` 模式追加 `include_directories` / `target_link_libraries`。`tnzstdfx` 已链接 `tnzcore`、`tnzbase`、`toonzlib` 与 Qt5/OpenGL/GLEW。
8. 在 UI 分类列表 `stuff/profiles/layouts/fxs/fxs.lst` 中加入 `STD_myFx` 到所需分类（如 `Blur`、`Image_Adjust`、`Light` 等，文件按 `<Background> ... </Background>` 形式组织）；若需要自定义 FX 设置页布局，可新增 `stuff/profiles/layouts/fxs/STD_myFx.xml`（例如 `STD_blurFx.xml` 的 `<fxlayout><page ...><control>value</control>...</page></fxlayout>` 结构）；图标映射可在 `toonz/sources/include/toonzqt/fxiconmanager.h` 中按现有 `{"STD_xxx", "fx_xxx"}` 方式追加。
9. 构建并验证：`TNZSTDFX_EXPORTS` 由 CMake 定义；`initStdFx()` 当前为空函数（`toonz/sources/stdfx/stdfx.cpp`），因为静态 `TFxDeclarationT` 在共享库加载时即完成注册；`toonz/sources/toonz/main.cpp` 会调用 `initStdFx()` 作为接口占位。可用 `TFx::create("STD_myFx")` 验证注册结果。

#### 最小骨架示例

```cpp
// toonz/sources/stdfx/myfx.cpp
#include "stdfx.h"
#include "tfxparam.h"
#include "trop.h"

class MyFx final : public TStandardRasterFx {
  FX_PLUGIN_DECLARATION(MyFx)

  TRasterFxPort m_input;
  TDoubleParamP m_amount;

public:
  MyFx() : m_amount(50) {
    m_amount->setValueRange(0, 100);
    bindParam(this, "amount", m_amount);
    addInputPort("Source", m_input);
    enableComputeInFloat(true);
  }

  ~MyFx() {}

  bool doGetBBox(double frame, TRectD &bBox,
                 const TRenderSettings &info) override {
    if (m_input.isConnected())
      return m_input->doGetBBox(frame, bBox, info);
    bBox = TRectD();
    return false;
  }

  void doCompute(TTile &tile, double frame,
                 const TRenderSettings &info) override {
    if (!m_input.isConnected()) return;
    m_input->compute(tile, frame, info);

    double k = m_amount->getValue(frame) / 100.0;
    // 示例：使用 TRop 对当前 tile 做 RGBM 缩放；实际像素级算法可按
    // TRaster32P / TRaster64P / TRasterFP 分派处理。
    TRop::rgbmScale(tile.getRaster(), tile.getRaster(), 1, 1, 1, k);
  }

  bool canHandle(const TRenderSettings &info, double frame) override {
    return true;
  }

  // 若需要读取邻域输入或限制临时内存，请实现：
  // void transform(double frame, int port, const TRectD &rectOnOutput,
  //                const TRenderSettings &infoOnOutput,
  //                TRectD &rectOnInput, TRenderSettings &infoOnInput) override;
  // int getMemoryRequirement(const TRectD &rect, double frame,
  //                          const TRenderSettings &info) override;
};

FX_PLUGIN_IDENTIFIER(MyFx, "myFx")
```

#### 扩展要点

- 输出通道类型应兼容 `TRaster32P`、`TRaster64P`、`TRasterFP`；若开启 `enableComputeInFloat(true)`，`TRasterFx::compute()` 会在需要时自动把 tile 转为 `TRasterFP`。
- `doCompute` 必须把输出写入 `tile.getRaster()`；若只处理“感兴趣矩形”，`TRasterFx::compute()` 已经把 `interestingTile` 裁出，但输入读取范围仍需通过 `transform` / `allocateAndCompute` 正确声明，否则预测缓存和 `dryCompute` 会漏算相邻像素。
- 如果节点依赖 `info.m_affine` 计算采样，`canHandle` 返回 `true` 时应自行处理完整仿射；否则返回 `false`，`TRasterFx::compute()` 会用 `TrFx` 包装并自动应用 `handledAffine` 之外的仿射部分。
- 对确定性缓存，`getAlias` 需包含所有影响输出的参数/输入；默认实现已按 3 位小数格式化参数值。若参数有高精度或帧相关逻辑，可参照 `NoiseFx::getAlias` 或 `CelColorKeepFx::getAlias` 覆写。
- 若采用动态 `ShaderInterface` 路径而非 C++ 类，可参考 `toonz/sources/stdfx/shaderfx.cpp`：`ShaderFxDeclaration` 直接继承 `TFxDeclaration`，以 XML 中的 shader 名称注册；XML/GLSL 放在 `$Stuff/library/shaders`，由 `loadShaderInterfaces()` 在启动时扫描（`toonz/sources/toonz/main.cpp`）。

### 6.2 编写一个外部 C/C++ FX 插件

#### 步骤清单

1. **创建插件目录与源代码**：例如 `plugins/myplugin/myplugin.cpp`，包含：
   - `#include <toonz_plugin.h>`
   - `#include <toonz_hostif.h>`
   - `#include <toonz_params.h>`
   - 可选 `#include <utils/interf_holder.hpp>`、`<utils/param_traits.hpp>`、`<utils/rect.hpp>`、`<utils/affine.hpp>`。
2. **实现导出入口**：
   - `extern "C" TOONZ_EXPORT int toonz_plugin_init(toonz::host_interface_t *hostif);`：保存 `hostif` 指针，返回 `TOONZ_OK`；
   - `extern "C" TOONZ_EXPORT void toonz_plugin_exit();`：可选清理；
   - 导出 probe：使用 `TOONZ_PLUGIN_PROBE_BEGIN(TOONZ_IF_VER(1, 0))` + `TOONZ_PLUGIN_PROBE_DEFINE(...)` + `TOONZ_PLUGIN_PROBE_END;`，或提供 `toonz_plugin_probe()` 函数返回 `toonz_plugin_probe_list_t*`（参考 `plugins/multiplugin/multi.cpp`）。
3. **定义处理器表** `toonz_nodal_rasterfx_handler_t_`：
   - `ver = TOONZ_IF_VER(1, 0)`；
   - 提供 `do_compute`、`do_get_bbox`、`can_handle`、`get_memory_requirement`、`create`、`destroy`、`setup`；
   - `on_new_frame`、`on_end_frame`、`start_render`、`end_render` 可选，未实现可置 `nullptr`。
4. **`setup(node)` 中声明参数页和端口**：
   - `auto setup = grab_interf<toonz::setup_interface_t>(TOONZ_UUID_SETUP);`（或直接 `ifactory_->query_interface(TOONZ_UUID_SETUP, ...)`）；
   - 用 `toonz_param_page_t` / `toonz_param_group_t` / `toonz_param_desc_t` 静态数组描述参数（可用 `plugins/utils/param_traits.hpp` 的 `param_desc_ctor` / `param_group_ctor` / `param_page_ctor`）；
   - 调用 `setup->set_parameter_pages_with_error(node, pageCount, pages, &err, &pos)`；
   - 调用 `setup->add_input_port(node, "Source", TOONZ_PORT_TYPE_RASTER)`。
5. **`do_compute(node, rs, frame, tile)` 中处理渲染**：
   - 通过 `node` 接口 `get_param` 取参数句柄，再用 `param` 接口 `get_type` / `get_value` 读取当前帧参数值（如 double、point、color、spectrum、string、tonecurve）；
   - 通过 `node` 接口 `get_input_port(node, "Source", &port)` 取输入端口，再用 `port` 接口 `is_connected` / `get_fx` 获取上游 `toonz_fxnode_handle_t`；
   - 取 `tile` 接口，用 `get_rectangle(tile, &rect)` 获取当前输出 tile 的矩形；
   - 取 `fxnode` 接口；若上游存在，可 `tile_interface_t::create(&result)` 创建临时输出 tile，调用 `fxnode_interface_t::compute_to_tile(upstreamFx, rs, frame, &inRect, tile, result)` 让上游填充 `result`；注意该函数签名以 `intile` 为模板光栅、以 `tile` 为输出目标（`plugin_fxnode_interface.cpp` 中 `allocateAndCompute` 的 `templateRas` 来自 `intile`，`t` 为输出 tile）；
   - 通过 `tile` 接口的 `get_raw_address_unsafe` / `get_raw_stride` / `get_element_type` 获取像素地址、字节跨距、像素类型（`TOONZ_TILE_TYPE_32P` 等），完成处理后调用 `safen` 解锁；
   - `do_get_bbox` 应返回修改标志（宿主侧 `RasterFxPluginHost::doGetBBox` 以 `!ret` 转换；可参考 `plugins/blur/blur.cpp` / `plugins/geom/geom.cpp` 的写法）；`can_handle` 返回 1 表示插件自行处理仿射，返回 0 表示由宿主 `TrFx` 处理。
6. **构建与部署**：
   - 参考 `plugins/blur/CMakeLists.txt`：
     - `PLUGINSDK_ROOT ../../toonz/sources/toonzqt`；
     - `PLUGINSDK_UTILS_PATH ../`；
     - `add_library(myplugin SHARED ...)`；
     - `set_target_properties(myplugin PROPERTIES PREFIX "" SUFFIX ".plugin")`；
     - 包含 `PLUGINSDK_ROOT` 与 `PLUGINSDK_UTILS_PATH`。
   - 生成文件（如 `myplugin.plugin`）复制到 `$Stuff/plugins` 下；应用启动时 `PluginLoader::load_entries` 递归扫描 `$Stuff/plugins`，无需修改 OpenToonz 主程序。
7. **调试**：`pluginhost.cpp` 中 `Loader::doLoad` 和接口实现会 `printf` 调试信息；`TOONZ_ERROR_*` 错误码定义在 `toonz_plugin.h`；若 `check()` 失败会拒绝整个插件库，先检查版本、`clss`、reserved 是否全零。

#### 最小骨架示例

> 示例按 `toonz_hostif.h` 与官方 `plugins/` 样例核对签名，未经独立编译验证。

```cpp
// plugins/myplugin/myplugin.cpp
#include <toonz_plugin.h>
#include <toonz_hostif.h>
#include <toonz_params.h>
#include <utils/interf_holder.hpp>
#include <utils/rect.hpp>
#include <utils/param_traits.hpp>

extern "C" {
TOONZ_EXPORT int toonz_plugin_init(toonz::host_interface_t *hostif);
TOONZ_EXPORT void toonz_plugin_exit();
}

static toonz::host_interface_t *s_host = nullptr;

int toonz_plugin_init(toonz::host_interface_t *hostif) {
  s_host = hostif;
  return TOONZ_OK;
}

void toonz_plugin_exit() {}

static param_desc_t params[] = {
    param_desc_ctor<traits_double_t>(
        "amount", "Amount", {50.0 /* default */, 0.0 /* min */, 100.0 /* max */},
        "processing strength")};

static toonz_param_group_t groups[] = {
    param_group_ctor("Parameters", sizeof(params) / sizeof(param_desc_t), params)};

static toonz_param_page_t pages[] = {
    param_page_ctor("Main", sizeof(groups) / sizeof(toonz_param_group_t),
                    groups)};

static int my_setup(toonz::node_handle_t node) {
  auto setup = grab_interf<toonz::setup_interface_t>(TOONZ_UUID_SETUP);
  if (!setup) return TOONZ_ERROR_NOT_IMPLEMENTED;

  int err = 0;
  void *pos = nullptr;
  int ret = setup->set_parameter_pages_with_error(
      node, sizeof(pages) / sizeof(toonz_param_page_t), pages, &err, &pos);
  if (ret != TOONZ_OK) return ret;

  setup->add_input_port(node, "Source", TOONZ_PORT_TYPE_RASTER);
  return TOONZ_OK;
}

static void my_compute(toonz::node_handle_t node,
                       const toonz::rendering_setting_t *rs, double frame,
                       toonz::tile_handle_t tile) {
  auto nodeif = grab_interf<toonz::node_interface_t>(TOONZ_UUID_NODE);
  auto tileif = grab_interf<toonz::tile_interface_t>(TOONZ_UUID_TILE);
  auto portif = grab_interf<toonz::port_interface_t>(TOONZ_UUID_PORT);
  auto fxif   = grab_interf<toonz::fxnode_interface_t>(TOONZ_UUID_FXNODE);
  auto pif    = grab_interf<toonz::param_interface_t>(TOONZ_UUID_PARAM);

  if (!nodeif || !tileif || !portif || !fxif || !pif) return;

  // 1. 读取参数
  toonz::param_handle_t amount = nullptr;
  double amountValue = 0.0;
  if (nodeif->get_param(node, "amount", &amount) == TOONZ_OK) {
    int type = 0, counts = 0;
    pif->get_type(amount, frame, &type, &counts);
    pif->get_value(amount, frame, &counts, &amountValue);
  }

  // 2. 读取当前输出 tile 矩形
  toonz::rect_t outRect;
  tileif->get_rectangle(tile, &outRect);

  // 3. 若上游已连接，计算上游到临时 tile（tmp）
  toonz::tile_handle_t tmp = nullptr;
  toonz::port_handle_t port = nullptr;
  if (nodeif->get_input_port(node, "Source", &port) == TOONZ_OK && port) {
    int connected = 0;
    portif->is_connected(port, &connected);
    if (connected) {
      toonz::fxnode_handle_t upstream = nullptr;
      portif->get_fx(port, &upstream);
      if (upstream) {
        tileif->create(&tmp);
        toonz::rect_t inRect = outRect;
        // compute_to_tile(..., intile=tile, outtile=tmp) 将上游结果渲染到 tmp
        fxif->compute_to_tile(upstream, rs, frame, &inRect, tile, tmp);
      }
    }
  }

  // 4. 从上游 tmp 读取源像素并写入输出 tile（按 element type / stride 处理）
  void *dstAddr = nullptr;
  int dstStride = 0, dstElem = 0;
  tileif->get_raw_address_unsafe(tile, &dstAddr);
  tileif->get_raw_stride(tile, &dstStride);
  tileif->get_element_type(tile, &dstElem);

  if (tmp) {
    void *srcAddr = nullptr;
    int srcStride = 0, srcElem = 0;
    tileif->get_raw_address_unsafe(tmp, &srcAddr);
    tileif->get_raw_stride(tmp, &srcStride);
    tileif->get_element_type(tmp, &srcElem);
    // TODO: 校验 srcElem == dstElem（如 TOONZ_TILE_TYPE_32P）后，
    // 从 srcAddr (步长 srcStride) 读取上游像素，按 amountValue 计算写入 dstAddr (步长 dstStride)
    tileif->destroy(tmp);
  }
  tileif->safen(tile);
}

static int my_get_bbox(toonz::node_handle_t node,
                       const toonz::rendering_setting_t *rs, double frame,
                       toonz::rect_t *rect) {
  // 保守返回固定矩形；也可读取上游 get_bbox 后扩大
  rect->x0 = -64; rect->y0 = -64;
  rect->x1 = 64;  rect->y1 = 64;
  return 1;  // 修改标志；宿主按自身 negative logic 转换
}

static int my_can_handle(toonz::node_handle_t, const toonz::rendering_setting_t *,
                         double) {
  return 0;  // 非零表示自行处理仿射；0 交给宿主 TrFx
}

static size_t my_memory_requirement(toonz::node_handle_t,
                                    const toonz::rendering_setting_t *, double,
                                    const toonz::rect_t *) {
  return 0;
}

static int my_create(toonz::node_handle_t) { return TOONZ_OK; }
static int my_destroy(toonz::node_handle_t) { return TOONZ_OK; }

static toonz_nodal_rasterfx_handler_t_ s_handler = {
    TOONZ_IF_VER(1, 0),
    my_compute,
    my_get_bbox,
    my_can_handle,
    my_memory_requirement,
    nullptr,  // on_new_frame
    nullptr,  // on_end_frame
    my_create,
    my_destroy,
    my_setup};

extern "C" {
TOONZ_PLUGIN_PROBE_BEGIN(TOONZ_IF_VER(1, 0))
TOONZ_PLUGIN_PROBE_DEFINE(
    TOONZ_PLUGIN_VER(1, 0),
    "my-plugin",           // name
    "my-vendor",           // vendor
    "myplugin.plugin",     // id，必须全局唯一
    "example plugin",      // note
    "",                    // helpurl
    TOONZ_PLUGIN_CLASS_POSTPROCESS_SLAB,
    &s_handler)
TOONZ_PLUGIN_PROBE_END;
}
```

### 6.3 新增一种图像或视频格式读写器

#### 方案 A：单帧图像格式（新增 `Tiio::Reader` / `Tiio::Writer`）

1. 在 `toonz/sources/image/<myfmt>/` 新建 `tiio_<myfmt>.h/.cpp`；若使用第三方库，把库加入 `image` 的链接依赖。
2. 实现 `Tiio::Reader`：
   - `void open(FILE *file) override`：解析文件头，设置 `m_info.m_lx`、`m_info.m_ly`、`m_bitsPerSample`、`m_samplePerPixel`、`m_dpix`、`m_dpiy` 等；
   - `void readLine(char *buffer, int x0, int x1, int shrink) override`：按像素或扫描线读取；若支持 16 位或 float，重写 `readLine(short*, ...)` / `readLine(float*, ...)` 并实现 `enable16BitRead`；
   - `int skipLines(int lineCount) override`：返回实际跳过的行数；
   - `RowOrder getRowOrder() const override`：返回 `Tiio::BOTTOM2TOP` 或 `Tiio::TOP2BOTTOM`；
   - 读取端 `TImageReader::load0()` 会依据 `m_info` 自动选择 `TRaster32P` / `TRaster64P` / `TRasterFP` / `TRasterGR8P` 或 `TRasterCM32P`（仅 `tzp`/`tzu` 特判）。
3. 实现 `Tiio::Writer`：
   - `void open(FILE *file, const TImageInfo &info) override`；
   - `void writeLine(char *buffer) override`，需要时重载 `short*` / `float*`；
   - `void flush() override`；
   - 可选 `write64bitSupported()`、`writeAlphaSupported()`、`writeInLinearColorSpace()`、`getRowOrder()`；
   - 在属性类中继承 `TPropertyGroup`，用 `bind(...)` 绑定 `m_bpp` / 压缩 / alpha 等属性，并重写 `updateTranslation()`。
4. 提供工厂函数：
   ```cpp
   Tiio::Reader *Tiio::makeMyFmtReader() { return new MyFmtReader(); }
   Tiio::Writer *Tiio::makeMyFmtWriter() { return new MyFmtWriter(); }
   ```
5. 在 `toonz/sources/image/tiio.cpp` 的 `initImageIo(bool lightVersion)` 中注册：
   ```cpp
   Tiio::defineReaderMaker("myfmt", Tiio::makeMyFmtReader);
   Tiio::defineWriterMaker("myfmt", Tiio::makeMyFmtWriter, true); // true 表示可作为渲染输出格式
   TFileType::declare("myfmt", TFileType::RASTER_IMAGE);
   Tiio::defineWriterProperties("myfmt", new Tiio::MyFmtWriterProperties());
   ```
   - 若格式需要复杂初始化或不应出现在 light 版本，放入 `if (!lightVersion) { ... }` 分支；
   - 若依赖外部工具，仿照 `ffmpeg` 分支，在 `ThirdParty::checkFFmpeg()` 等条件成立时再注册。
6. 在 `toonz/sources/image/CMakeLists.txt` 中：
   - 将 `myfmt/tiio_myfmt.h` 加入 `HEADERS`；
   - 将 `myfmt/tiio_myfmt.cpp` 加入 `SOURCES`；
   - 若依赖第三方库，按现有 `TIFF` / `PNG` / `JPEG` 模式把库加入 `target_link_libraries(image ...)` 并配置 `include_directories`；平台相关代码放入 `BUILD_TARGET_WIN/APPLE/UNIX` 分支。

#### 方案 B：多帧层级或视频容器（新增 `TLevelReader` / `TLevelWriter`）

1. 实现 `TLevelReader` 派生类（参考 `TLevelReaderPli` / `TLevelReaderTzl` / `TLevelReaderFFmpeg`）：
   - 覆写 `TLevelP loadInfo()` 返回帧表；
   - 覆写 `TImageReaderP getFrameReader(TFrameId fid)` 返回自定义 `TImageReader` 派生对象；
   - 该 `TImageReader` 覆写 `TImageP load()`（必要时同时覆写 `getImageInfo()`）。
2. 实现 `TLevelWriter` 派生类（参考 `TLevelWriterPli` / `TLevelWriterTzl` / `TLevelWriterMp4`）：
   - 覆写 `TImageWriterP getFrameWriter(TFrameId fid)` 返回自定义 `TImageWriter` 派生对象；
   - 该 `TImageWriter` 覆写 `void save(const TImageP&)`；
   - 对容器格式，分配帧索引、缓冲所有帧并在析构或显式 finalize 时写出（OpenToonz 的 `.pli`、`.tlv`、`.mp4`、`.gif` 都是这种模式）。
3. 在 `initImageIo()` 中注册：
   ```cpp
   TLevelReader::define("myseq", TLevelReaderMy::create);
   TLevelWriter::define("myseq", TLevelWriterMy::create, true);
   TFileType::declare("myseq", TFileType::RASTER_LEVEL);
   // 若有多 reader 版本，可使用 TLevelReader::define(ext, readerId, createProc)
   ```
4. 加入 `toonz/sources/image/CMakeLists.txt` 的 `HEADERS` / `SOURCES`；平台分支与第三方库链接同上。

#### 方案 C：基于外部 FFmpeg 的新视频格式

若希望复用现有 FFmpeg 管线而不是直接链接 libav：

1. 参考 `toonz/sources/image/ffmpeg/tiio_mp4.h/.cpp` 或 `tiio_gif.h/.cpp`，实现新的 `TLevelWriterMyFormat` / `TLevelReaderMyFormat`：
   - writer 持有一个 `Ffmpeg *`，每帧调用 `createIntermediateImage`，析构时用 `runFfmpeg(preArgs, postArgs, ...)`；
   - reader 持有 `Ffmpeg *`，构造时 `getInfo()`，首次 `load()` 调 `getFramesFromMovie()`，用 `getImage(frame)` 返回 `TRasterImageP`；
2. 在 `initImageIo()` 的 FFmpeg 条件块中：
   ```cpp
   if (ThirdParty::checkFFmpeg()) {
     if (Ffmpeg::checkFormat("myext")) {
       TLevelWriter::define("myext", TLevelWriterMyFormat::create, true);
       TLevelReader::define("myext", TLevelReaderMyFormat::create);
       TFileType::declare("myext", TFileType::RASTER_LEVEL);
       Tiio::defineWriterProperties("myext", new Tiio::MyFormatWriterProperties());
     }
   }
   ```
3. 在 `image/CMakeLists.txt` 的 `HEADERS` / `SOURCES` 中加入新文件；无需新增 `libav*` 链接。

#### 最小读取器骨架

```cpp
// toonz/sources/image/myfmt/tiio_myfmt.cpp
#include "tiio.h"
#include "tiio_myfmt.h"
#include "tproperty.h"
#include "texception.h"

class MyFmtReader final : public Tiio::Reader {
  FILE *m_fp = nullptr;
  int m_y = 0;

public:
  void open(FILE *file) override {
    m_fp = file;
    // TODO: 解析文件头，填充 m_info
    m_info.m_lx = 0;
    m_info.m_ly = 0;
    m_info.m_bitsPerSample = 8;
    m_info.m_samplePerPixel = 4;
    m_info.m_dpix = 72;
    m_info.m_dpiy = 72;
  }

  Tiio::RowOrder getRowOrder() const override {
    return Tiio::BOTTOM2TOP;
  }

  int skipLines(int lineCount) override {
    m_y += lineCount;
    return 0;
  }

  void readLine(char *buffer, int x0, int x1, int shrink) override {
    // TODO: 读取第 m_y 行，按 x0..x1 与 shrink 写入 buffer（TPixel32 或按格式解码）
    ++m_y;
  }
};

class MyFmtWriter final : public Tiio::Writer {
public:
  void open(FILE *file, const TImageInfo &info) override {
    // TODO: 写文件头；保存 FILE* 与 info
  }

  void writeLine(char *buffer) override {
    // TODO: 写出一行 TPixel32
  }

  void flush() override {}
};

Tiio::Reader *Tiio::makeMyFmtReader() { return new MyFmtReader(); }
Tiio::Writer *Tiio::makeMyFmtWriter() { return new MyFmtWriter(); }
```

```cpp
// toonz/sources/image/tiio.cpp 中的注册片段
#include "./myfmt/tiio_myfmt.h"
// ...
Tiio::defineReaderMaker("myfmt", Tiio::makeMyFmtReader);
Tiio::defineWriterMaker("myfmt", Tiio::makeMyFmtWriter, true);
TFileType::declare("myfmt", TFileType::RASTER_IMAGE);
Tiio::defineWriterProperties("myfmt", new Tiio::MyFmtWriterProperties());
```

```cmake
# toonz/sources/image/CMakeLists.txt 中的追加
set(HEADERS
    ...
    myfmt/tiio_myfmt.h
)
set(SOURCES
    ...
    myfmt/tiio_myfmt.cpp
)
```

**实现注意事项**

- 行序（`RowOrder`）非常重要：`TImageReader::readRaster` / `TImageWriter::save` 会按 `BOTTOM2TOP` 或 `TOP2BOTTOM` 决定调用 `readLine` / `writeLine` 的方向；若格式内部是 top-down 扫描线，应返回 `TOP2BOTTOM`。
- 像素类型：`TImageReader::load0()` 对 8 位返回 `TRaster32P`（按灰度/彩色信息处理），16/32 位返回 `TRaster64P`，float EXR 或启用 float 时返回 `TRasterFP`；写入时 `TImageWriter::save()` 会根据属性 “Bits Per Pixel” 做 `convertForWriting`，并在输出格式不支持 alpha 时自动铺背景色。
- 属性：写入属性通过 `TPropertyGroup` + `bind()` 创建，`TLevelWriter` 构造时会调用 `Tiio::makeWriterProperties(ext)` 克隆默认属性；`TImageWriter::save()` 会把属性传给 `Tiio::Writer::setProperties()`。
- 旧 `TImageReader::define` / `TImageWriter::define` 表在当前代码中不参与 `open()` / `save()` 的实际分派；新增格式应使用 `Tiio::defineReaderMaker` / `defineWriterMaker` 或 `TLevelReader/Writer::define`。
- `initImageIo(bool lightVersion)` 的 `lightVersion` 为真时仅注册 PNG/TGA/TIF/SGI/EXR/FFmpeg 等轻量格式；若新格式依赖重量级库或非渲染场景不需要，应放入 `!lightVersion` 分支。
- 视频编码器若依赖外部工具，沿用 `ThirdParty` / `QProcess` 模式，避免直接引入 libav 链接；若依赖本机库，在 `image/CMakeLists.txt` 中按现有 `TIFF_LIB` / `PNG_LIB` / `JPEG_LIB` 方式增加链接项。
