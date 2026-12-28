# 01 - 基础内核与图形基座

## 1. 子系统定位与职责边界

### 1.1 在整体分层架构中的位置

OpenToonz 的核心代码位于 `toonz/sources/`，其中 **01 基础内核与图形基座** 由三个 CMake 动态库目标和两类源码/头文件目录组成：

- **`tnzcore`**：最底层的图形与运行时核心库。它提供对象引用计数、像素与颜色、几何曲线、光栅与图像抽象、矢量图形（`TStroke` / `TRegion` / `TVectorImage`）、纹理网格图像（`TMeshImage` / `TTextureMesh`）、调色板与颜色样式（`TPalette` / `TColorStyle`）、光栅算子（`TRop`）、图像缓存（`TImageCache`）、大块内存管理（`TBigMemoryManager`）、文件与系统封装、图像/关卡 I/O 注册框架、OpenGL 封装（`tgl`）、音频基础类型（`TSoundTrack`）以及进程间通信基础（`tipc`）等。
- **`tnzbase`**：建立在 `tnzcore` 之上的动画参数、特效与渲染调度库。核心包括参数容器与关键帧曲线（`TParam` / `TDoubleParam` / `TParamSet` / `TParamContainer`）、表达式解析（`TExpression` / `TSyntax`）、单位换算（`TUnit` / `TMeasure`）、特效对象模型（`TFx` / `TRasterFx` / `TZeraryFx` / `TMacroFx`）、渲染器（`TRenderer` / `TRendererImp` / `TRenderPort`）、线程任务执行器（`TThread::Executor` / `TThread::Runnable`）、FX 缓存管理（`TFxCacheManager` / `TPredictiveCacheManager` / `TPassiveCacheManager` / `TCacheResource`）以及内置基础 FX。
- **`tnzext`**：建立在 `tnzcore` 与 `tnzbase` 之上的交互式变形与网格处理扩展库。包含笔画变形框架（`StrokeDeformation` / `StrokeDeformationImpl` / `DeformationSelector` / `Potential` / `StrokeParametricDeformer`）、网格构建与纹理化（`buildMesh` / `MeshTexturizer` / `TTexturesStorage`）、塑料网格变形（`PlasticDeformer` / `PlasticDeformerStorage` / `PlasticSkeleton` / `PlasticSkeletonDeformation`）以及线性代数与求解器封装（`tlin`）。
- **`toonz/sources/include/`**：对外公共头文件目录。顶层 `CMakeLists.txt` 通过 `include_directories(include)` 将其暴露给所有子目录；`tnzcore`、`tnzbase`、`tnzext` 的头文件均位于此目录（`tnzext` 的扩展头文件位于 `toonz/sources/include/ext/`，线性代数头文件位于 `toonz/sources/include/tlin/`，几何模板库位于 `toonz/sources/include/tcg/`）。这些头文件通过各模块的 `DVAPI` 导出宏区分 DLL 导出与导入。
- **`toonz/sources/common/`**：按传统功能目录组织的源码仓，**没有独立 CMakeLists.txt**。它不是独立库，而是由 `tnzcore` 与 `tnzbase` 的 `CMakeLists.txt` 显式列出其中源文件进行编译。`common/` 同时包含公共实现源文件和少量仅在内部使用的实现头文件（例如 `common/tvectorimage/tvectorimageP.h`、`common/tfx/trendererP.h`）。

下游库与 `tnzcore` / `tnzbase` / `tnzext` 的关系是：
- **`toonzlib`**：依赖 `tnzcore`、`tnzbase`、`tnzext`，承载场景、关卡、对象、Xsheet、渲染组合等更高层业务。
- **`colorfx`**、**`image`**、**`sound`**、**`stdfx`**（目标名 `tnzstdfx`）、**`toonzqt`**、**`tnztools`**、**`tfarm`**、**`OpenToonz`** 可执行程序逐层消费基础库。例如 `toonzqt` 链接 `tnzcore`、`tnzbase`、`tnzext`、`toonzlib`、`sound`；`tnztools` 进一步链接 `toonzqt`；`tnzstdfx` 链接 `tnzcore`、`tnzbase`、`toonzlib`；`OpenToonz` 链接全部动态库。

### 1.2 上游第三方依赖与目标间依赖（依据真实 CMakeLists）

顶层 `toonz/sources/CMakeLists.txt` 设置 C++17，查找并配置以下第三方依赖：

| 第三方依赖 | 在构建中的位置与用途 |
|---|---|
| **Qt5** | 顶层 `find_package(Qt5 REQUIRED ...)` 请求 `Core`、`Gui`、`Network`、`OpenGL`、`Svg`、`Xml`、`Script`、`Widgets`、`PrintSupport`、`LinguistTools`、`Multimedia`、`MultimediaWidgets`、`SerialPort`、`UiTools`。`tnzcore` 链接 `Qt5::Core`、`Qt5::OpenGL`、`Qt5::Network`、`Qt5::Multimedia`；`tnzbase` 链接 `Qt5::Core`、`Qt5::Gui`；`tnzext` 链接 `Qt5::Core`、`Qt5::Gui`、`Qt5::OpenGL`、`Qt5::Network`。 |
| **Boost** | 顶层 `find_package(Boost 1.55 REQUIRED)`（Windows/macOS 分支为预编译 Boost 指定搜索提示路径）。`tnzext` 的塑料骨骼与骨骼变形实现使用 `boost::bimap`、`boost::multi_index`、`boost::iterator` 等头文件能力，并在 `OpenToonz` 链接阶段使用 Boost 库。 |
| **OpenGL / GLU / GLUT / GLEW** | 顶层查找 `GL`、`GLU`、`GLUT`，并查找 `GLEW` 或通过 pkg-config 获取。`tnzcore` 链接 `${GL_LIB}`、`${GLUT_LIB}` 并使用 `Qt5::OpenGL`；`tnzext` 同样链接 `${GLUT_LIB}`、`${GL_LIB}`；`toonzlib` 等上层库继续链接 `${GLEW_LIB}`。 |
| **LZ4 / LZO** | `LZ4` 通过 pkg-config 或 SDK 路径引入（`LZ4_LIB`），`tnzcore` 的 `TRasterCodecLz4` 与 `TOStream` 压缩流使用 LZ4 帧格式；`LZO` 用于 `TRasterCodecLZO` 与 `lzodriver` 子目录，构建选项包含 `WITH_SYSTEM_LZO`。 |
| **SuperLU / OpenBLAS** | `find_package(SuperLU REQUIRED)`；`OpenBLAS` 通过 `OPENBLAS_LIB` 查找。`tnzext` 的 `tlin` 稀疏矩阵求解封装链接 `${SUPERLU_LIB}` 与 `${OPENBLAS_LIB}`，并包含 `tlin_superlu_wrap.cpp`、`tlin_cblas_wrap.cpp`。构建选项包含 `WITH_SYSTEM_SUPERLU`。 |
| **图像与压缩库** | `libjpeg-turbo`（`JPEG_LIB`、`TURBOJPEG_LIB`）、`libpng`（`PNG_LIB`）、`libtiff`（`TIFF_LIB`）、`zlib`（`Z_LIB`）；`image` 与 `tnzcore` 使用。64 位构建要求 `OpenCV`。 |
| **其他** | `libusb`、`freetype2`、`libmypaint`、`liblzma`（libtiff 链接）、`glut`、平台特定库（Windows `netapi32/mpr/winmm/opengl32/glu32/dbghelp/ole32/oleaut32/wiaguid`；macOS `AudioUnit/AudioToolbox/Carbon/IOKit/Cocoa/TWAIN/Accelerate` 等）。 |

基础库目标间依赖关系：

| 目标 | 构建定义位置 | 内部依赖 | 关键外部链接 |
|---|---|---|---|
| `tnzcore` | `toonz/sources/tnzcore/CMakeLists.txt` | 无基础库依赖 | `Qt5::Core`、`Qt5::OpenGL`、`Qt5::Network`、`Qt5::Multimedia`、GL/GLUT/Z/JPEG/LZ4 及平台附加库 |
| `tnzbase` | `toonz/sources/tnzbase/CMakeLists.txt` | `tnzcore` | `Qt5::Core`、`Qt5::Gui`、`tnzcore` 及平台附加库（Windows `wiaguid/ole32/oleaut32`；macOS USB/TWAIN/IOKit/Cocoa；UNIX `tnzcore`） |
| `tnzext` | `toonz/sources/tnzext/CMakeLists.txt` | `tnzcore`、`tnzbase` | `Qt5::Core`、`Qt5::Gui`、`Qt5::OpenGL`、`Qt5::Network`、GL/GLUT、SuperLU、OpenBLAS、`tnzcore`、`tnzbase` |

下游目标依赖汇总（均来自各自 `CMakeLists.txt` 的 `target_link_libraries` / `add_dependencies`）：

| 消费方 | 依赖的基础库 | 备注 |
|---|---|---|
| `toonzlib` | `tnzcore`、`tnzbase`、`tnzext` | 另链接 Qt Script/Multimedia、GLEW、mypaint 等 |
| `colorfx` | `tnzcore`、`tnzbase` | 仅需核心图像与参数/特效基础 |
| `image` | `tnzcore`、`tnzbase`、`toonzlib` | 图像 I/O 插件与格式实现 |
| `sound` | `tnzcore`、`tnzbase`、`toonzlib` | 音频格式读写 |
| `tnzstdfx` | `tnzcore`、`tnzbase`、`toonzlib` | 标准特效库，可选 OpenCV |
| `toonzqt` | `tnzcore`、`tnzbase`、`tnzext`、`toonzlib`、`sound` | Qt Widgets 界面基础 |
| `tnztools` | `tnzcore`、`tnzbase`、`tnzext`、`toonzlib`、`toonzqt` | 工具系统 |
| `tfarm` | `tnzcore`、`tnzbase`、`toonzlib` | UNIX/macOS 链接或依赖中还会涉及 `tnzext`；Windows 分支链接前三个库 |
| `OpenToonz` | `tnzcore`、`tnzbase`、`toonzlib`、`colorfx`、`tnzext`、`image`、`sound`、`toonzqt`、`tnztools`、`tnzstdfx`、`tfarm` | 顶层应用程序 |
| `toonzpreview` | `tnzcore`、`image`、`toonzqt` | Windows 专用预览库 |

顶层 CMake 的 `add_subdirectory` 顺序明确体现构建层次：`tnzcore` → `tnzbase` → `tnzext` → `toonzlib` → `toonzfarm/tfarm` → `stdfx` → `sound` → `colorfx` → `image` → `toonzqt` → `tnztools` → `toonz` 等。

### 1.3 `common/` 与 `tnzcore` / `tnzbase` 的构建映射关系

`toonz/sources/common/` 是 OpenToonz 从早期 Toonz 5 代码布局继承下来的源码集合目录，**自身无 `CMakeLists.txt`**。实际目标由以下方式组织：

1. `toonz/sources/tnzcore/CMakeLists.txt` 在 `HEADERS` 与 `SOURCES` 中逐项列出 `../common/tcore/...`、`../common/tcolor/...`、`../common/tgeometry/...`、`../common/traster/...`、`../common/timage/...`、`../common/tvectorimage/...`、`../common/tvrender/...`、`../common/trop/...`、`../common/tcache/...`、`../common/tsystem/...`、`../common/tstream/...`、`../common/tiio/...`、`../common/timage_io/...`、`../common/trasterimage/...`、`../common/ttoonzimage/...`、`../common/tmeshimage/...`、`../common/tmetaimage/...`、`../common/tgl/...`、`../common/tsound/...`、`../common/tipc/...`、`../common/psdlib/...`、`../common/tapptools/tenv.cpp` 等源文件，最终 `add_library(tnzcore SHARED ...)`。
2. `toonz/sources/tnzbase/CMakeLists.txt` 列出 `../common/tparam/...`、`../common/tfx/...`、`../common/expressions/...`、`../common/tunit/...`、`../common/txsheet/tcolumnset.cpp`、`../common/tapptools/tcli.cpp` / `tcolorutils.cpp` / `tparamundo.cpp`、`../common/ttest/ttest.cpp` 以及本目录根部的 `trasterfx.cpp`、`tfxattributes.cpp`、`tfxutil.cpp`、`texternfx.cpp`、`permissionsmanager.cpp`、`stringtable.cpp`，最终 `add_library(tnzbase SHARED ...)`。
3. `common/twain/` 的平台 C 源码和 `tnzbase/tscanner/` 扫描仪源码作为 `OBJCSOURCES` 加入 `tnzbase`。
4. 每个目标通过 `add_definitions` 一次性定义多个子模块的导出宏，使同一共享库内的多个逻辑模块头文件均能正确生成 `DVAPI` 导出符号：
   - `tnzcore`：`TNZCORE_EXPORTS`、`TCOLOR_EXPORTS`、`TGEOMETRY_EXPORTS`、`TRASTER_EXPORTS`、`TIMAGE_EXPORTS`、`TSYSTEM_EXPORTS`、`TVECTORIMAGE_EXPORTS`、`TGL_EXPORTS`、`TSOUND_EXPORTS`、`TIMAGE_IO_EXPORTS`、`TRASTERIMAGE_EXPORTS`、`TMETAIMAGE_EXPORTS`、`TVRENDER_EXPORTS`、`TFLASH_EXPORTS`、`TROP_EXPORTS`、`TSTREAM_EXPORTS`、`TSTRINGID_EXPORTS`、`TVARIANT_EXPORTS` 等。
   - `tnzbase`：`TNZBASE_EXPORTS`、`TPARAM_EXPORTS`、`TXSHEET_EXPORTS`、`TFX_EXPORTS`、`TAPPTOOLS_EXPORTS`、`TTEST_EXPORTS`。
   - `tnzext`：`TNZEXT_EXPORTS`。

因此，`common/` 是**源码组织维度**，`tnzcore` / `tnzbase` 是**构建与链接维度**；二者不是一一对应关系。例如 `common/tapptools/` 的 `tenv.cpp` 编入 `tnzcore`，而 `tcli.cpp`、`tcolorutils.cpp`、`tparamundo.cpp` 编入 `tnzbase`；`common/tparam/` 整体编入 `tnzbase`，而 `common/trop/`、`common/tvrender/` 整体编入 `tnzcore`。公共头文件统一位于 `toonz/sources/include/`，`common/` 中只保留少量实现相关内部头文件。

---

## 2. 目录与核心模块地图

### 2.1 `tnzcore` 相关目录

| 目录/文件 | 核心类/符号 | 核心职责 |
|---|---|---|
| `toonz/sources/tnzcore/CMakeLists.txt` | 目标 `tnzcore` | 汇总 `common/` 下核心模块源文件，生成 `tnzcore` 动态库，并定义多个模块导出宏 |
| `toonz/sources/common/tcore/` | `TSmartObject`、`TSmartPointerT`、`TThread`、`TException`、`TUndo`、`TData`、`TRandom`、`TStopwatch`、`TProperty`、`TFunctorInvoker` | 引用计数智能指针、线程与消息、异常、撤销、时间/随机、属性系统等基础运行时 |
| `toonz/sources/common/tcolor/` | `TPixelRGBM32`、`TPixelRGBM64`、`TPixelCM32`、`TPixelGR8`、`TPixelGR16`、`TPixelF`、`TPixelD`、`TColorValue`、`TSpectrum`、`TPixel32` | 像素类型定义、颜色转换、像素通道操作、颜色值/光谱 |
| `toonz/sources/common/tgeometry/` | `TPointD`、`TVector2D`、`TAffine`、`TRectD`、`TQuadratic`、`TThickQuadratic`、`TCubic`、`TCurve` | 二维/三维几何、仿射变换、二次/三次曲线与厚曲线数学基础 |
| `toonz/sources/common/traster/` | `TRaster`、`TRasterT<T>`、`TRasterPT<T>`、`TRasterP` | 光栅缓冲、像素行/子光栅共享、拷贝/镜像/旋转等内存操作 |
| `toonz/sources/common/trasterimage/` | `TRasterImage`、`TRasterCodec`、`TRasterCodecLz4`、`TRasterCodecLZO` | 全彩光栅图像对象、光栅压缩编码器与解码器 |
| `toonz/sources/common/timage/` | `TImage`、`TLevel` | 图像抽象基类与帧序列关卡容器 |
| `toonz/sources/common/tvectorimage/` | `TVectorImage`、`TStroke`、`TThickPoint`、`TRegion`、`TEdge`、`VIStroke`、`TGroupId`、`TRegionId` | 矢量图像、笔画、区域拓扑、分组、矢量 It 变换、区域结算与轮廓近似 |
| `toonz/sources/common/tvrender/` | `TPalette`、`TColorStyle`、`TSolidColorStyle`、`TSimpleStrokeStyle`、`TOutlineStyle`、`TVectorRenderData`、`TStrokeProp`、`TRegionProp`、`TTessellator`、`TOfflineGL`、`TInbetween`、`TFont` | 调色板、颜色样式体系、矢量渲染属性/缓存、三角化与离线 GL 渲染 |
| `toonz/sources/common/trop/` | 命名空间 `TRop`、`TRopException`、`TRop::quickPut`、`TRop::over`、`TRop::resample`、`TRop::convert`、`TRop::blur`、`TRop::convolve`、`TRop::borders` | 光栅像素算子：叠加、重采样、模糊、卷积、色彩转换、抗锯齿、边框/网格提取等 |
| `toonz/sources/common/tgl/` | `tgl` 绘制函数、`TGLDisplayListsManager`、`TStencilControl` | OpenGL 绘制封装、共享显示列表空间管理、模板缓冲遮罩控制 |
| `toonz/sources/common/tcache/` | `TImageCache`、`TCachedImage` | 全局图像缓存单例、内存/压缩/磁盘缓存项、LRU 历史与重映射 |
| `toonz/sources/common/tsystem/` | `TBigMemoryManager`、`TSystem`、`TFilePath`、`TFileStatus`、`TPluginManager`、`TLogger` | 大块光栅内存池、文件/目录/内存查询、插件加载、日志 |
| `toonz/sources/common/tstream/` | `TIStream`、`TOStream`、`TPersist`、`TPersistDeclarationT<T>`、`TPersistSet` | XML 风格对象序列化、对象工厂注册、压缩流读写 |
| `toonz/sources/common/tiio/` | `TImageReader` / `TImageWriter` 注册实现支撑、BMP/JPEG 读写、`TMovSettings` | 图像编解码与格式注册基础实现 |
| `toonz/sources/common/timage_io/` | `TImageReader`、`TImageWriter`、`TLevelReader`、`TLevelWriter` | 图像/关卡读写器注册与统一加载保存入口 |
| `toonz/sources/common/ttoonzimage/` | `TToonzImage` | 12+12+8 位颜色映射光栅图像 |
| `toonz/sources/common/tmeshimage/` | `TTextureMesh`、`TMeshImage`、`RigidPoint`、`TTextureVertex` | 纹理三角网格图像、顶点刚性权重与序列化 |
| `toonz/sources/common/tmetaimage/` | `TMetaImage`、`TMetaObject`、`TMetaObjectType`、`TMetaObjectHandler` | MB 辅助数据图像，供 GUI 辅助对象/非绘制数据使用 |
| `toonz/sources/common/tsound/` | `TSoundTrack`、`TSoundTrackT<T>`、`TSoundTrackFormat`、`TSoundInputDevice`、`TSoundOutputDevice` | 音频轨、采样格式、录音与播放设备抽象 |
| `toonz/sources/common/tipc/` | `tipc::Message`、`tipc::Stream`、`tipc::Server`、`tipc::MessageParser` | 进程间通信协议、共享内存与后台进程管理 |
| `toonz/sources/common/psdlib/` | PSD 解析相关结构 | Photoshop PSD 文件解析支持 |
| `toonz/sources/common/tapptools/tenv.cpp` | `TEnv` | 环境目录、路径与配置变量封装（编入 `tnzcore`） |

### 2.2 `tnzbase` 相关目录

| 目录/文件 | 核心类/符号 | 核心职责 |
|---|---|---|
| `toonz/sources/tnzbase/CMakeLists.txt` | 目标 `tnzbase` | 汇总参数、表达式、FX、渲染与扫描仪模块源文件 |
| `toonz/sources/tnzbase/trasterfx.cpp` | `TRasterFx`、`TRenderSettings`、`TRasterFxP`、`TRasterFxPort` | 可渲染特效基类：`compute` / `doCompute`、`dryCompute`、`applyAffine`、`getBBox`、`getAlias` |
| `toonz/sources/tnzbase/tfxattributes.cpp` | `TFxAttributes` | FX 属性（版本、节点位置、可见性等）存储 |
| `toonz/sources/tnzbase/tfxutil.cpp` | FX 辅助函数 | 常用内置 FX 快速构造辅助（如 `colorCardFx`、`overFx`） |
| `toonz/sources/tnzbase/texternfx.cpp` | `TExternFx`、`TExternalProgramFx` | 外部程序特效包装 |
| `toonz/sources/tnzbase/permissionsmanager.cpp` | `PermissionsManager` | 权限与功能限制管理 |
| `toonz/sources/common/tparam/` | `TParam`、`TParamContainer`、`TParamVarT<T>`、`TParamSet`、`TDoubleParam`、`TDoubleKeyframe`、`TPointParam`、`TPixelParam`、`TRangeParam`、`TSpectrumParam`、`TToneCurveParam`、`TNotAnimatableParam<T>`、`TDoubleParamFileData` | 参数抽象、复合参数、关键帧存储与插值、文件/表达式参数值 |
| `toonz/sources/common/tfx/` | `TFx`、`TFxImp`、`TFxPort`、`TFxPortT<T>`、`TFxFactory`、`TRenderer`、`TRendererImp`、`TRenderPort`、`TFxCacheManager`、`TPredictiveCacheManager`、`TPassiveCacheManager`、`TCacheResource`、`TCacheResourcePool`、`TRenderResourceManager`、`TMacroFx`、`TImageCombinationFx`、`TBaseRasterFx`、`TBaseZeraryFx` | 特效对象模型、端口/参数容器、FX 工厂、渲染调度、缓存管理、内置基础 FX |
| `toonz/sources/common/expressions/` | `TExpression`、`TSyntax::Grammar`、`TSyntax::Parser`、`TSyntax::Tokenizer`、`TSyntax::Calculator` | 表达式文法、词法/语法分析与计算器 |
| `toonz/sources/common/tunit/` | `TUnit`、`TMeasure`、`TUnitConverter`、`TSimpleUnitConverter`、`TMeasureManager`、`TMeasuredValue` | 单位换算、度量体系与默认度量单位注册 |
| `toonz/sources/common/txsheet/tcolumnset.cpp` | `TColumnSet` | 列集合辅助逻辑 |
| `toonz/sources/common/tapptools/`（`tcli.cpp`、`tcolorutils.cpp`、`tparamundo.cpp`） | `TCli`、`TColorUtils`、`TParamUndoManager` | 命令行/颜色工具、参数撤销观察者 |
| `toonz/sources/common/ttest/ttest.cpp` | `TTest` | 测试辅助 |
| `toonz/sources/tnzbase/tscanner/` | `TScanner`、`TScannerUtil`、`TScannerEpson`、`TScannerTwain`、`TUSBScannerIO` | 扫描仪设备抽象与平台实现 |
| `toonz/sources/common/twain/` | TWAIN 协议 C/C++ 封装 | Windows/macOS 扫描仪 TWAIN 支持，作为 `tnzbase` 的 `OBJCSOURCES` 编入 |

### 2.3 `tnzext` 相关目录

| 目录/文件 | 核心类/符号 | 核心职责 |
|---|---|---|
| `toonz/sources/tnzext/CMakeLists.txt` | 目标 `tnzext` | 编译变形、网格、塑料变形及 `tlin` 包装源文件 |
| `toonz/sources/tnzext/DeformationSelector.h`、`DeformationSelector.cpp` | `ToonzExt::DeformationSelector`、宏 `REGISTER` | 笔画变形器单例选择器，按 `ContextStatus` 与优先级选择 `StrokeDeformationImpl` |
| `toonz/sources/include/ext/StrokeDeformation.h`、`tnzext/StrokeDeformation.cpp` | `StrokeDeformation` | 变形器对外的门面，管理状态机、激活/更新/停用、绘制与极值查询 |
| `toonz/sources/include/ext/StrokeDeformationImpl.h`、`tnzext/StrokeDeformationImpl.cpp` | `StrokeDeformationImpl` | 变形算法抽象基类，提供 `check_`、`findExtremes_`、`findActionLength`、`activate_impl`、`update_impl`、`deactivate_impl` |
| `toonz/sources/include/ext/StrokeParametricDeformer.h`、`tnzext/StrokeParametricDeformer.cpp` | `ToonzExt::StrokeParametricDeformer` | 继承 `TStrokeDeformation` 的参数化笔画变形器，通过 `Potential` 计算位移与梯度 |
| `toonz/sources/include/ext/Potential.h`、`tnzext/Potential.cpp` | `ToonzExt::Potential` 及 `LinearPotential`、`SquarePotential`、`NotSymmetricBezierPotential`、`NotSymmetricExpPotential` | 变形势函数抽象与具体实现 |
| `toonz/sources/include/ext/CornerDeformation.h`、`SmoothDeformation.h`、`StraightCornerDeformation.h` 及对应 `tnzext/*.cpp` | `CornerDeformation`、`SmoothDeformation`、`StraightCornerDeformation` | 拐角、平滑、直角拐角三类笔画变形实现，通过 `REGISTER` 注册 |
| `toonz/sources/include/ext/ContextStatus.h`、`tnzext/ContextStatus.cpp` | `ToonzExt::ContextStatus` | 变形上下文：笔画、参数 w、作用长度、像素大小、按键事件、灵敏度 |
| `toonz/sources/include/ext/Designer.h`、`OverallDesigner.h` 及对应 `tnzext/*.cpp` | `ToonzExt::Designer`、`OverallDesigner` | 变形绘制访问者模式 |
| `toonz/sources/include/ext/Selector.h`、`tnzext/Selector.cpp` | `ToonzExt::Selector` | 位置/长度选择辅助 |
| `toonz/sources/include/ext/ExtUtil.h`、`Types.h`、`tnzext/ExtUtil.cpp`、`Types.cpp` | `OddInt`、`EvenInt`、`Interval`、`Intervals`、`Corner` 等 | 变形工具公共类型与工具函数 |
| `toonz/sources/include/ext/meshbuilder.h`、`tnzext/meshbuilder.cpp`、`meshutils.cpp` | `MeshBuilderOptions`、`buildMesh` | 从光栅透明边界构建 `TMeshImage`，使用三角化与网格细分 |
| `toonz/sources/include/ext/meshtexturizer.h`、`tnzext/meshtexturizer.cpp` | `MeshTexturizer`、`MeshTexturizer::TextureData` | OpenGL 纹理分块绑定、重绑、解绑与纹理瓦片几何管理 |
| `toonz/sources/include/ext/ttexturesstorage.h`、`tnzext/ttexturesstorage.cpp` | `TTexturesStorage`、`DrawableTextureData` | 按纹理 ID 缓存 GL 纹理与网格绘制数据，观察显示列表空间销毁 |
| `toonz/sources/include/ext/plasticdeformer.h`、`tnzext/plasticdeformer.cpp` | `PlasticDeformer` | 交互式三角网格变形器，基于 As-Rigid-As-Possible 与拉格朗日约束求解 |
| `toonz/sources/include/ext/plasticdeformerstorage.h`、`tnzext/plasticdeformerstorage.cpp` | `PlasticDeformerStorage`、`PlasticDeformerData`、`PlasticDeformerDataGroup` | 按网格/骨骼变形缓存、失效与批量变形 |
| `toonz/sources/include/ext/plastichandle.h`、`tnzext/plastichandle.cpp` | `PlasticHandle`、`buildDistances`、`buildSO` | 网格变形控制点与距离/堆叠顺序插值 |
| `toonz/sources/include/ext/plasticskeleton.h`、`tnzext/plasticskeleton.cpp` | `PlasticSkeleton`、`PlasticSkeletonVertex` | 基于 `tcg::Mesh` 的骨骼拓扑 |
| `toonz/sources/include/ext/plasticskeletondeformation.h`、`tnzext/plasticskeletondeformation.cpp` | `PlasticSkeletonDeformation`、`PlasticSkeletonVertexDeformation`、`PlasticSkeletonDeformationKeyframe` | 骨骼顶点变形关键帧与骨骼 ID 参数 |
| `toonz/sources/include/ext/plasticvisualsettings.h` | `PlasticVisualSettings` | 塑料变形可视化选项 |
| `toonz/sources/include/tlin/`、`tnzext/tlin/` | `tlin::matrix`、`tlin::spmat`、`tlin::vector`、`tlin::SuperMatrix`、`tlin::SuperFactors`、`tlin::factorize`、`tlin::solve` | 稀疏/稠密线性代数、CBLAS 与 SuperLU 封装 |

### 2.4 `include/` 公共头文件分组

| 目录/文件 | 代表头文件 | 归属与作用 |
|---|---|---|
| `toonz/sources/include/` 根目录 | `tsmartpointer.h`、`traster.h`、`trastercm.h`、`tpixel.h`、`tpixelcm.h`、`tgeometry.h`、`tcurves.h`、`timage.h`、`trasterimage.h`、`ttoonzimage.h`、`tvectorimage.h`、`tstroke.h`、`tregion.h`、`tmeshimage.h`、`tpalette.h`、`tcolorstyles.h`、`tsimplecolorstyles.h`、`timagecache.h`、`tbigmemorymanager.h`、`tcodec.h`、`tstream.h`、`tpersist.h`、`tthread.h`、`tundo.h`、`trop.h`、`tropcm.h`、`trop_borders.h`、`ttile.h`、`tgl.h`、`tgldisplaylistsmanager.h`、`tstencilcontrol.h`、`tofflinegl.h`、`qtofflinegl.h`、`tipc.h`、`tsound.h`、`tsoundsample.h`、`tmetaimage.h`、`tunit.h`、`tparam.h`、`tdoublekeyframe.h`、`tdoubleparam.h`、`tparamset.h`、`tparamcontainer.h`、`tparamchange.h`、`tnotanimatableparam.h`、`tspectrumparam.h`、`ttonecurveparam.h`、`tfx.h`、`trasterfx.h`、`tzeraryfx.h`、`trenderer.h`、`trenderresourcemanager.h`、`tfxcachemanager.h`、`tpredictivecachemanager.h`、`tpassivecachemanager.h`、`tmacrofx.h`、`texternfx.h`、`timage_io.h`、`tlevel_io.h`、`tfilepath.h`、`tsystem.h` 等 | `tnzcore` / `tnzbase` 对外公共 API 头文件，通过 `DVAPI` 根据模块导出宏导入/导出符号 |
| `toonz/sources/include/ext/` | `ContextStatus.h`、`StrokeDeformation.h`、`StrokeDeformationImpl.h`、`DeformationSelector.h`（位于 `tnzext/` 根目录）、`Potential.h`、`LinearPotential.h`、`SquarePotential.h`、`NotSymmetricBezierPotential.h`、`NotSymmetricExpPotential.h`、`CornerDeformation.h`、`SmoothDeformation.h`、`StraightCornerDeformation.h`、`StrokeParametricDeformer.h`、`meshbuilder.h`、`meshtexturizer.h`、`meshutils.h`、`plasticdeformer.h`、`plasticdeformerstorage.h`、`plastichandle.h`、`plasticskeleton.h`、`plasticskeletondeformation.h`、`plasticvisualsettings.h`、`ttexturesstorage.h` | `tnzext` 扩展 API 头文件 |
| `toonz/sources/include/tlin/` | `tlin.h`、`tlin_matrix.h`、`tlin_sparsemat.h`、`tlin_vector.h`、`tlin_basicops.h`、`tlin_cblas_wrap.h`、`tlin_superlu_wrap.h`、`cblas.h` | `tnzext` 使用的线性代数公共头文件 |
| `toonz/sources/include/tcg/` | `mesh.h`、`vertex.h`、`edge.h`、`face.h`、`list.h`、`point_ops.h`、`triangulate.h` 等 | 模板化几何容器与三角网格算法，Header-only 基础，被 `TTextureMesh`、`PlasticSkeleton`、网格构建/变形使用 |

---

## 3. 核心架构图

### 3.1 库分层与模块依赖图

```mermaid
flowchart LR
    subgraph EXT["外部依赖"]
        QT["Qt5 Core Gui Network OpenGL Multimedia 等"]
        BOOST["Boost 1.55+"]
        GL["OpenGL GLU GLUT GLEW"]
        CODEC["LZ4 LZO zlib libjpeg-turbo libpng libtiff"]
        MATH["SuperLU OpenBLAS BLAS"]
        OTHER["libusb freetype libmypaint OpenCV"]
    end

    subgraph BASE["基础内核层"]
        TNZCORE["tnzcore 动态库"]
        TNZBASE["tnzbase 动态库"]
        TNZEXT["tnzext 动态库"]
    end

    subgraph UPPER["上层业务与界面库"]
        TOONZLIB["toonzlib"]
        COLORFX["colorfx"]
        IMAGE["image"]
        SOUND["sound"]
        STDFX["tnzstdfx"]
        TOONZQT["toonzqt"]
        TNZTOOLS["tnztools"]
        TFARM["tfarm"]
    end

    APP["OpenToonz 可执行程序"]
    PREVIEW["toonzpreview"]

    QT --> TNZCORE
    QT --> TNZBASE
    QT --> TNZEXT
    GL --> TNZCORE
    GL --> TNZEXT
    CODEC --> TNZCORE
    MATH --> TNZEXT
    BOOST --> TNZEXT
    OTHER --> TNZCORE

    TNZCORE --> TNZBASE
    TNZCORE --> TNZEXT
    TNZBASE --> TNZEXT

    TNZCORE --> TOONZLIB
    TNZBASE --> TOONZLIB
    TNZEXT --> TOONZLIB
    TNZCORE --> COLORFX
    TNZBASE --> COLORFX
    TNZCORE --> IMAGE
    TNZBASE --> IMAGE
    TOONZLIB --> IMAGE
    TNZCORE --> SOUND
    TNZBASE --> SOUND
    TOONZLIB --> SOUND
    TNZCORE --> STDFX
    TNZBASE --> STDFX
    TOONZLIB --> STDFX
    TNZCORE --> TOONZQT
    TNZBASE --> TOONZQT
    TNZEXT --> TOONZQT
    TOONZLIB --> TOONZQT
    SOUND --> TOONZQT
    TNZCORE --> TNZTOOLS
    TNZBASE --> TNZTOOLS
    TNZEXT --> TNZTOOLS
    TOONZLIB --> TNZTOOLS
    TOONZQT --> TNZTOOLS
    TNZCORE --> TFARM
    TNZBASE --> TFARM
    TOONZLIB --> TFARM
    TNZCORE --> IMAGE
    TNZBASE --> IMAGE
    TOONZLIB --> APP
    COLORFX --> APP
    TNZEXT --> APP
    IMAGE --> APP
    SOUND --> APP
    TOONZQT --> APP
    TNZTOOLS --> APP
    STDFX --> APP
    TFARM --> APP
    IMAGE --> PREVIEW
    TOONZQT --> PREVIEW
    TNZCORE --> PREVIEW
```

### 3.2 `common/` 与构建目标的映射图

```mermaid
flowchart TD
    ROOT["toonz/sources/CMakeLists.txt"]
    subgraph COMMON["toonz/sources/common 无独立 CMake"]
        CORE["tcore tcolor tgeometry traster timage tvectorimage tvrender trop tgl"]
        IO["tstream tiio timage_io trasterimage ttoonzimage tsound tipc tsystem tcache tmeshimage tmetaimage psdlib"]
        PARAM["tparam tfx expressions tunit txsheet ttest tapptools"]
        TWAIN["twain 平台 C 源码"]
    end
    subgraph TARGETS["构建目标 CMakeLists"]
        TNZCORE["tnzcore"]
        TNZBASE["tnzbase"]
        TNZEXT["tnzext"]
    end
    INC["toonz/sources/include 公共头文件"]
    EXT["toonz/sources/include/ext 与 include/tlin"]
    SRC["toonz/sources/tnzext 本地源码"]

    ROOT --> TNZCORE
    ROOT --> TNZBASE
    ROOT --> TNZEXT
    CORE --> TNZCORE
    IO --> TNZCORE
    PARAM --> TNZBASE
    TWAIN --> TNZBASE
    SRC --> TNZEXT
    EXT --> TNZEXT
    INC --> TNZCORE
    INC --> TNZBASE
    INC --> TNZEXT
```

### 3.3 对象模型与图像数据体系类图

```mermaid
classDiagram
class TSmartObject
class TSmartHolderT
class TSmartPointerConstT
class TSmartPointerT
class TDerivedSmartPointerT
class TImage
class TRasterImage
class TToonzImage
class TVectorImage
class TMeshImage
class TRaster
class TRasterT
class TPixelRGBM32
class TPixelCM32
class TPixelGR8
class TPalette
class TColorStyle
class TStroke
class TRegion
class TTextureMesh

TSmartHolderT --|> TSmartPointerConstT
TSmartPointerConstT --|> TSmartPointerT
TSmartPointerT --|> TDerivedSmartPointerT
TSmartPointerT ..> TSmartObject : refcount
TSmartObject <|-- TImage
TSmartObject <|-- TRaster
TSmartObject <|-- TStroke
TSmartObject <|-- TPalette
TSmartObject <|-- TColorStyle
TSmartObject <|-- TTextureMesh
TImage <|-- TRasterImage
TImage <|-- TToonzImage
TImage <|-- TVectorImage
TImage <|-- TMeshImage
TRaster <|-- TRasterT
TRasterT --> TPixelRGBM32 : TPixel32
TRasterT --> TPixelCM32 : TRasterCM32
TRasterT --> TPixelGR8 : 灰度
TRasterImage o-- TRaster
TToonzImage o-- TRaster
TImage o-- TPalette : 可选调色板
TPalette o-- TColorStyle
TVectorImage o-- TStroke
TVectorImage o-- TRegion
TRegion o-- TStroke : 边界边
TMeshImage o-- TTextureMesh
```

补充说明：`TPixelRGBM32`、`TPixelCM32`、`TPixelGR8` 是 `TRasterT<T>` 的像素模板实例化典型类型；`TTextureMesh` 同时继承 `tcg::TriMesh<TTextureVertex, tcg::Edge, tcg::FaceN<3>>`、`TSmartObject` 与 `TPersist`；`TImage` 的 `m_palette` 为原始指针，引用计数由 `TImage::setPalette` 显式维护。

### 3.4 渲染、特效参数与网格变形基座图

```mermaid
classDiagram
class TFx
class TRasterFx
class TZeraryFx
class TRenderer
class TRendererImp
class TRenderPort
class TParam
class TDoubleParam
class TParamSet
class TPointParam
class TPixelParam
class TSpectrumParam
class TDoubleKeyframe
class TUnit
class TMeasure
class TRenderResourceManager
class TFxCacheManager
class TPredictiveCacheManager
class TPassiveCacheManager
class TThreadExecutor
class TThreadRunnable
class StrokeDeformation
class StrokeDeformationImpl
class DeformationSelector
class Potential
class LinearPotential
class SquarePotential
class PlasticDeformer
class PlasticDeformerStorage
class TTextureMesh
class MeshTexturizer

TFx <|-- TRasterFx
TRasterFx <|-- TZeraryFx
TParam <|-- TDoubleParam
TParam <|-- TParamSet
TParam <|-- TSpectrumParam
TParamSet <|-- TPointParam
TParamSet <|-- TPixelParam
TDoubleParam o-- TDoubleKeyframe
TDoubleParam --> TMeasure : 度量
TMeasure o-- TUnit : 主单位与当前单位
TFx o-- TParam : 参数容器
TRenderer --> TRendererImp
TRendererImp --> TRenderPort
TRendererImp --> TThreadExecutor
TThreadExecutor o-- TThreadRunnable
TRendererImp --> TRenderResourceManager
TRenderResourceManager <|-- TFxCacheManager
TFxCacheManager <|-- TPredictiveCacheManager
TFxCacheManager <|-- TPassiveCacheManager
StrokeDeformation o-- StrokeDeformationImpl
DeformationSelector o-- StrokeDeformationImpl
StrokeDeformationImpl --> Potential
Potential <|-- LinearPotential
Potential <|-- SquarePotential
PlasticDeformer --> TTextureMesh
PlasticDeformerStorage o-- PlasticDeformer
MeshTexturizer --> TTextureMesh
note for TThreadExecutor "TThread 命名空间中的 Executor"
note for TThreadRunnable "TThread 命名空间中的 Runnable"
```

---

## 4. 核心机制与关键数据流

### 4.1 智能指针与分层内存缓存机制

#### 4.1.1 `TSmartObject` / `TSmartHolderT` / `TSmartPointerT` / `TDerivedSmartPointerT`

实现位于 `toonz/sources/include/tsmartpointer.h` 与 `toonz/sources/common/tcore/tsmartpointer.cpp`。

- **`TSmartObject`**：所有可引用计数对象的基类。内部持有 `TAtomicVar m_refCount`（`toonz/sources/include/tatomicvar.h`，底层为 `std::atomic<long>`）。
  - 构造时 `m_refCount` 默认初始化为 0；析构时 `assert(m_refCount == 0)`。
  - `addRef()` 执行 `++m_refCount`；`release()` 执行 `if (--m_refCount <= 0) delete this;`。
  - 在非 `NDEBUG` 构建中启用 `INSTANCE_COUNT_ENABLED`，通过 `DECLARE_CLASS_CODE` / `DEFINE_CLASS_CODE` 为类分配 `ClassCode`，并调用 `TSmartObject::getInstanceCount(code)` 做实例计数调试。
  - 禁止拷贝构造与赋值（私有且未实现），避免引用计数被隐式复制。
- **`TSmartHolderT<T>`**：智能指针的持有核心。
  - 成员为 `T* m_pointer`，默认初始化为 `nullptr`。
  - 从原始指针构造时调用 `m_pointer->addRef()`；拷贝构造先复制指针再 `addRef()`；移动构造直接转移并把源指针置空。
  - 赋值运算通过 `set()`：先对目标指针 `addRef()`，再对旧指针 `release()`，最后替换；支持自赋值检测；移动赋值先 `release()` 当前指针再转移。
  - 析构时对非空指针调用 `release()`。
  - 提供 `operator bool`、`operator!`、`getPointer()`、`reset()` 以及与原始指针和其他 `TSmartHolderT<U>` 之间的比较运算符。
- **`TSmartPointerConstT<T>`**：继承 `TSmartHolderT<T>`，提供只读 `operator->()` / `operator*()` 与 `getPointer() const`。
- **`TSmartPointerT<T>`**：继承 `TSmartPointerConstT<T>`，提供可写 `operator->()` / `operator*()` 与 `getPointer()`。常用别名：
  - `TImageP`、`TRasterP`、`TPaletteP`、`TFxP`、`TRasterFxP`、`TParamP`、`TTextureMeshP`、`TLevelP`、`TSmartObjectP` 等。
- **`TDerivedSmartPointerT<DERIVED, BASE>`**：用于“从基类智能指针安全向下转型”，构造时对 `TSmartPointerT<BASE>` 中的指针执行 `dynamic_cast<DERIVED*>`；若转换失败则为空智能指针。派生智能指针类型如 `TRasterImageP`、`TToonzImageP`、`TVectorImageP`、`TMeshImageP`、`TRasterFxP`、`TParamSetP`、`TDoubleParamP` 均基于此实现。

关键语义：
- `TSmartPointerT<T> p = raw;` 会立即增加 `raw` 的引用计数；离开作用域自动 `release()`。
- `TDerivedSmartPointerT` 不会凭空接管原始指针；它只是对已有基类智能指针做类型转换并增加一次引用计数。
- 对于容器中“裸指针 + 显式引用计数”的混合场景（如 `TImage::m_palette`、`TFxPortT<T>::m_fx`），必须手动 `addRef()` / `release()`，不能假设存在智能指针托管。

#### 4.1.2 `TImageCache` 分层缓存策略、LZ4 与 `get` / `add` / `remap`

实现位于 `toonz/sources/include/timagecache.h` 与 `toonz/sources/common/tcache/timagecache.cpp`。`TImageCache` 是全局单例（`TImageCache::instance()`），内部通过 `std::unique_ptr<Imp> m_imp` 隐藏实现。

**缓存项类型层次**：
- `CacheItem : TSmartObject`：公共元数据，包含 `ImageBuilder*`、`ImageInfo*`、`TPalette*`、`m_id`、`m_historyCount`、`m_modified`、`m_cantCompress` 等；通过 `TSmartPointerT<CacheItem>` 管理。
- `UncompressedOnMemoryCacheItem`：内存中未压缩图像，直接持有 `TImageP m_image` 并提取 `RasterImageInfo` / `ToonzImageInfo`。
- `CompressedOnMemoryCacheItem`：内存中压缩图像，持有压缩后的单行 `TRasterGR8P m_compressedRas`、图像构建器与元信息。
- `CompressedOnDiskCacheItem`：磁盘压缩缓存，持有文件路径 `TFilePath`，构造时把压缩数据写入文件，析构时删除文件；`getImage()` 重新读入并解压。
- `UncompressedOnDiskCacheItem`：磁盘未压缩缓存，作为压缩缓冲分配失败时的回退，按行写出原始光栅数据；`getImage()` 直接读取并重建图像。

**实现字段（`TImageCache::Imp`）**：
- `std::map<std::string, CacheItemP> m_uncompressedItems`
- `std::map<std::string, CacheItemP> m_compressedItems`
- `std::map<TUINT32, std::string> m_itemHistory`：以递增 `HistoryCount` 为键的 LRU 历史表（`HistoryCount` 为全局计数变量）。
- `std::map<void *, std::string> m_itemsByImagePointer`：按图像/光栅指针索引缓存 ID，用于去重。
- `std::map<std::string, std::string> m_duplicatedItems`：同一图像指针被多个 ID 引用时的别名表（key 为重复 ID，value 为主 ID）。
- `QThreadStorage<bool *> m_isEnabled`：线程局部启用开关（`TNZCORE_LIGHT` 下为普通 bool）。
- `TThread::Mutex m_mutex`；`TFilePath m_rootDir` 为磁盘交换目录；`m_reservedMemory` 计算为物理内存 10%（下限 64MB），当前代码中用于 `outputMap` 诊断输出。

**`add(id, img, overwrite)`**：
1. 若当前线程禁用缓存，直接返回。
2. 对相同 `id` 已存在项：`overwrite=true` 时移除旧未压缩项及其历史/指针索引，并擦除旧压缩项；`overwrite=false` 时直接返回。
3. 若同一图像指针已以另一个 ID 缓存，则仅在 `m_duplicatedItems[id]` 记录映射并返回，不重复保存图像。
4. 新建 `UncompressedOnMemoryCacheItem(img)`；对于 `TRasterImage` / `TToonzImage`，`m_cantCompress` 置为 false；其他类型（`TVectorImage`、`TMeshImage`、`TMetaImage` 等）`m_cantCompress = true`（不参与压缩缓存）。
5. 写入 `m_uncompressedItems`、`m_itemsByImagePointer`、`m_itemHistory`，然后调用 `doCompress()`：在内存吃紧时按历史从旧到新把未压缩项转为压缩内存项；仍不足则把压缩内存项转为磁盘压缩项；压缩缓冲分配失败时转为磁盘未压缩项。

**`get(id, toBeModified)`**：
1. 若 `id` 在 `m_duplicatedItems` 中，则递归按主 ID 获取。
2. 若命中未压缩项：取出 `TImageP`；若该项不是最近一次历史，则从 `m_itemHistory` 旧位置删除并追加到最新位置；若 `toBeModified=true`，置 `m_modified=true` 并删除可能存在的内存压缩副本后返回。
3. 若命中压缩项：调用 `getImage()` 解压并重建 `TImageP`，然后创建新的 `UncompressedOnMemoryCacheItem` 并写入未压缩表、指针索引与历史表。对于内存压缩项，如果压缩体积的 10 倍仍大于未压缩体积，则删除内存压缩副本以避免重复占用；若 `toBeModified=true` 且仍存在压缩项，则设置未压缩项 `m_modified=true` 并删除压缩项。随后在 `doCompress()` 期间临时设置 `uncompressed->m_cantCompress = toBeModified`，避免刚取出的可修改图像被立刻压缩。

**`remove` / `remap` / 清理**：
- `remove(id)`：处理重复 ID 映射、主 ID 与重复 ID 的转移；从 `m_itemHistory` 和 `m_itemsByImagePointer` 删除对应项；删除未压缩项和压缩项。
- `remap(dstId, srcId)`：把 `srcId` 关联的未压缩项、压缩项及重复项映射移动到 `dstId`，同时更新历史表与指针索引。
- `remapIcons(dstId, srcId)`：把前缀为 `srcId + ":"` 的所有 ID 批量重映射到 `dstId + ":"` 前缀。
- `clearSceneImages()`：保留形如 `$:` 前缀的场景外图标缓存，清空其他项。
- `clear(deleteFolder)`：清空所有缓存表，按需删除交换目录。
- `setRootDir(cacheDir)`：仅在 `m_rootDir` 为空时生效，最终目录为 `cacheDir + 进程ID`，非 `TNZCORE_LIGHT` 下立即 `mkDir`。应用入口 `toonz/sources/toonz/main.cpp` 会调用 `TImageCache::instance()->setRootDir(cacheDir)`；命令行/测试程序需要自行设置。

**LZ4 压缩**：
- `TheCodec` 是 `TRasterCodecLz4` 的单例派生，名称 `"Lz4_Codec"`，`useCache=false`。
- `toonz/sources/common/trasterimage/tcodec.cpp` 中 `TRasterCodecLz4::compress` 生成布局为 `Header { int m_lx; int m_ly; RasType m_rasType; } + LZ4 帧数据` 的单行 `TRasterGR8P`。`RasType` 枚举包含 `Raster32RGBM`、`Raster64RGBM`、`Raster32CM`、`RasterGR8`、`RasterGR16`、`RasterUnknown`。
- `compress` 会检查 `TBigMemoryManager` 可用内存，若不足则返回空；`doCompress` 中 `assert(inRas->getLx() == inRas->getWrap())`，即要求输入光栅紧凑。
- `decompress` 读取 `Header` 后按 `RasType` 创建 `TRaster32P` / `TRaster64P` / `TRasterCM32P` / `TRasterGR8P` / `TRasterGR16P`，再解压。
- 磁盘压缩项文件格式为 `TUINT32 size + compressed data`；磁盘未压缩项按行写出 `lx * m_pixelsize` 字节。

**缓存项状态流转**（示意）：

```mermaid
flowchart TD
    A["TImageP 输入"] --> B["add id 图像"]
    B --> C["UncompressedOnMemoryCacheItem"]
    C -->|"内存不足 或 doCompress"| D["CompressedOnMemoryCacheItem LZ4"]
    D -->|"继续内存不足"| E["CompressedOnDiskCacheItem"]
    C -->|"压缩缓冲分配失败"| F["UncompressedOnDiskCacheItem"]
    E -->|"get 读取并解压"| G["重建 TImage 回到内存"]
    F -->|"get 读取原始行"| G
    G -->|"toBeModified false"| C
    C -->|"get toBeModified true"| H["标记 m_modified 并移除压缩副本"]
```

**`TImageCache` 与 `TRaster` / `TBigMemoryManager` 的协作时序**：

```mermaid
sequenceDiagram
participant R as TRaster
participant B as TBigMemoryManager
participant C as TImageCache
participant F as Disk
participant I as TImageP
R->>B: putRaster this
alt manager active
  B->>B: getBuffer 查找空闲块
  B->>B: 必要时 remap 与 shiftBlock
else manager inactive
  B->>B: calloc 申请像素缓冲
end
opt 缓冲分配失败
  B->>C: compressAndMalloc size
  C->>C: 从 m_itemHistory 最旧项开始压缩
  C->>F: 写入 CompressedOnDiskCacheItem 或 UncompressedOnDiskCacheItem
  C-->>B: 返回可用缓冲
end
C->>I: add id 图像
I-->>C: 保存 UncompressedOnMemoryCacheItem
C->>C: get id true 时标记修改并解除压缩副本
```

说明：`TImageCache::compressAndMalloc` 在 `TBigMemoryManager::getBuffer(size)` 无法得到缓冲时，先扫描 `m_itemHistory` 中最旧的未压缩项，将其转为 `UncompressedOnDiskCacheItem`；再扫描内存压缩项，将其转为 `CompressedOnDiskCacheItem`，直到 `getBuffer` 成功或遍历完毕。缓存锁为 `TImageCache::Imp::m_mutex`。

#### 4.1.3 `TBigMemoryManager` 大块光栅内存池与碎片控制

实现位于 `toonz/sources/include/tbigmemorymanager.h` 与 `toonz/sources/common/tsystem/tbigmemorymanager.cpp`。

- 单例 `TBigMemoryManager::instance()`；内部维护：
  - `TThread::Mutex m_mutex`
  - `UCHAR* m_theMemory`：整块连续大内存
  - `std::map<UCHAR *, Chunkinfo> m_chunks`：按缓冲区地址索引的块表，`Chunkinfo` 保存 `m_size` 与 `std::vector<TRaster *> m_rasters`
  - `TUINT32 m_availableMemory, m_allocatedMemory`
  - 运行失败回调 `m_runOutCallback`（`setRunOutOfContiguousMemoryHandler`）
- **启用条件**：`toonz/sources/toonz/tapp.cpp` 中，当 `Preferences::isRasterOptimizedMemory()` 为真时，调用 `TBigMemoryManager::instance()->init((int)(TSystem::getFreeMemorySize(true) * 0.8))`；`init(sizeinKb)` 若 `sizeinKb >= 2 * 1024 * 1024` 则钳制到 `1.8 * 1024 * 1024` KB，并调用 `allocate()` 申请一块连续内存（`calloc`，失败时按每次减少 128MB 重试），在块表末尾写入哨兵 `Chunkinfo(0, 0)`。
- **分配路径**：
  - `TRaster` / `TRasterT<T>` 构造时调用 `putRaster(this)`。
  - 若 `m_theMemory == 0`（未启用）：根光栅直接 `calloc`；失败时调用 `TImageCache::instance()->compressAndMalloc(size)`，再失败则记录日志并返回失败。
  - 若启用：根光栅先调用 `getBuffer(size)` 在块间隙中查找；若找不到但 `m_availableMemory >= size`，调用 `remap(size)` 做碎片整理；仍找不到则调用 `TImageCache::instance()->compressAndMalloc(size)`；最终失败时回退 `calloc`。
  - 子光栅构造时不会重复分配：`putRaster` 把子光栅登记到父光栅所在块的 `m_rasters` 向量中，随后子光栅 `extract()` 直接共享父缓冲区。
- **碎片整理**：
  - `remap(size)` 遍历 `m_chunks`，对相邻空闲间隙满足 `size` 的块直接返回地址；对存在间隙的块，先对所有关联光栅调用 `beginRemapping()`（锁定 `TRaster::m_mutex`），若根光栅 `m_lockCount == 0`，调用 `shiftBlock(it, gap)` 用 `memmove` 把块向前移动 `gap`，并逐个调用 `TRaster::remap(newAddress)` 调整子光栅缓冲区指针（子光栅按相对于根光栅的偏移量重算）；若 `m_lockCount > 0` 则跳过该块；最后 `endRemapping()` 解锁。
  - `TRaster::remap(UCHAR *newLocation)` 对子光栅保持 `m_buffer - m_parent->m_buffer` 偏移不变，对根光栅直接替换 `m_buffer`。
- **释放路径**：`TRaster::~TRaster()` 调用 `releaseRaster(this)`；若该块仅剩当前光栅且 `m_bufferOwner` 为真，则把 `m_size` 归还 `m_availableMemory` 并从 `m_chunks` 删除；若块有多个共享光栅（父子关系），仅从 `m_rasters` 移除当前子光栅；释放前有 `assert(m_lockCount == 0)`。
- **`TRaster::lock()` / `unlock()`**：仅当 `TBigMemoryManager::isActive()` 为真时生效；子光栅递归调用父光栅的 `lock/unlock`，根光栅对 `m_lockCount` 加一/减一，并持有 `m_mutex`。未启用大内存管理器时 `lock/unlock` 是快速空操作。注意 `TBigMemoryManager::lock(UCHAR*)` 与 `unlock(UCHAR*)` 在头文件中有声明，但在 `toonz/sources/common/tsystem/tbigmemorymanager.cpp` 中的实现体已被注释，实际锁计数由 `TRaster::m_lockCount` 维护。
- 该机制的核心目的：在 32 位地址空间受限或长时批量光栅任务中，通过“整块预留 + 紧凑重排 + 锁保护”控制虚拟内存碎片；只有在 `TRaster::lock()` 保护下的块才不会被 `remap` 移动。

---

### 4.2 光栅与矢量底层数据结构

#### 4.2.1 `TRaster` 与 `TRasterT<T>` 的内存布局

声明位于 `toonz/sources/include/traster.h`，实现位于 `toonz/sources/common/traster/traster.cpp`。

`TRaster` 继承 `TSmartObject`，核心成员：

| 成员 | 含义 |
|---|---|
| `int m_pixelSize` | 单像素字节数（`sizeof(T)`） |
| `int m_lx, m_ly` | 逻辑宽、高（像素） |
| `int m_wrap` | 每行实际跨度（像素），可大于 `m_lx` |
| `int m_lockCount` | 根光栅锁定计数，用于阻止 `TBigMemoryManager::remap` 移动块 |
| `TRaster* m_parent` | 子光栅指向根父光栅；根光栅为 0 |
| `UCHAR* m_buffer` | 像素缓冲区起始地址 |
| `bool m_bufferOwner` | 是否拥有缓冲区释放责任；子光栅为 false |
| `bool m_isLinear` | 是否为线性色彩空间 |
| `TThread::Mutex m_mutex` | 锁定/重映射互斥量（子光栅会向根传播） |
| `static TAtomicVar m_totalMemory` | 总内存计数（历史遗留，相关方法已有注释） |

关键点：

- **行跨度**：`getRowSize()` 返回 `m_pixelSize * m_lx`（逻辑行有效字节数）；`m_wrap` 是实际行跨度（像素），所以实际行字节步长为 `m_wrap * m_pixelSize`。`TRasterT<T>::pixels(y)` 返回 `reinterpret_cast<T *>(m_buffer) + getWrap() * y`，即每行可能带有未使用的 padding 像素。`getRawData(x, y)` 按 `(y * m_wrap + x) * m_pixelSize` 计算偏移并断言 `0 <= x < m_lx && 0 <= y < m_ly`。
- **构造**：
  - 根光栅构造 `TRaster(int lx, int ly, int pixelSize)`：`m_wrap = lx`、`m_bufferOwner = true`、`m_parent = 0`，调用 `TBigMemoryManager::putRaster(this)` 分配缓冲。
  - 子光栅构造 `TRaster(int lx, int ly, int pixelSize, int wrap, UCHAR* buffer, TRaster* parent, bool bufferOwner)`：`bufferOwner` 必须为 false；沿 `parent->m_parent` 找到根父光栅，`parent->addRef()`，并通过 `putRaster(this)` 登记到父块。
- **零拷贝 `extract`**：
  - `TRasterT<T>::extract(TRect &rect)` 先用 `getBounds().overlaps(rect)` 检查交集，再把 `rect` 收敛到边界内，然后创建新的 `TRasterT<T>(rect.getLx(), rect.getLy(), m_wrap, pixels(rect.y0) + rect.x0, this)`。
  - 新子光栅**不复制像素**，共享父光栅缓冲区；其 `m_wrap` 保持不变，`m_buffer` 指向子区域左上角，因此 `extract` 后的子光栅仍按原父光栅的 `m_wrap` 访问行。
  - `TRaster::extract(int x0, int y0, int x1, int y1)` 是对 `extract(TRect&)` 的便捷封装。
- **克隆与分离**：
  - `TRasterT<T>::clone()` 分配紧凑的新 `TRasterT<T>(m_lx, m_ly)` 并 `copy()` 内容。
  - `TRasterP` / `TRasterPT<T>::detach()`：当引用计数大于 1 时克隆为独立光栅，常用于写时复制前；`toonz/sources/include/traster.h` 末尾提供 `detach(TRasterP&)` 自由函数。
- **拷贝与镜像**：
  - `TRaster::copy(src, offset)` 取交集区域后 `extract` 出源/目标子光栅；若两者都是紧凑光栅使用一次 `memcpy`，否则按行 `memcpy`，分别使用 `dst->getWrap()`、`src->getWrap()` 步进。
  - `xMirror()`、`yMirror()`、`rotate180()`、`rotate90()`、`clear()`、`clearOutside(rect)` 等方法均在操作前 `lock()`，结束后 `unlock()`。
- **锁定语义**：`lock()` 中若大内存管理器未启用则直接返回；否则获取 `m_mutex`，子光栅递归锁定父光栅，根光栅递增 `m_lockCount`。`unlock()` 对称递减并断言计数大于 0。使用 `getRawData()` / `pixels()` 访问像素前应加锁，避免 `remap` 移动缓冲区导致悬空指针。

`TRasterPT<T>` 是 `TSmartPointerT<TRasterT<T>>` 的轻量派生，提供从 `TRasterP` 的运行时转换构造：
- `TRasterPT<T>::TRasterPT(const TRasterP &src)` 对 `src.getPointer()` 做 `dynamic_cast<TRasterT<T>*>`，成功则 `addRef()`；失败则为空指针。因此可以用 `TRaster32P r32 = ras;`、`TRasterCM32P rcm = ras;` 这类写法进行类型分发。
- 常用别名：`TRaster32P`、`TRaster64P`、`TRasterFP`、`TRasterGR8P`、`TRasterGR16P`、`TRasterGRDP`、`TRasterYUV422P`、`TRasterCM32P`。

#### 4.2.2 像素格式：`TPixel32` 与 `TPixelCM32`

`TPixelRGBM32`（`toonz/sources/include/tpixel.h`）：
- 4 字节/像素，四通道各 8 位；`typedef TPixelRGBM32 TPixel32; typedef TPixelRGBM32 TPixel;`。
- 通道声明受 `TNZ_MACHINE_CHANNEL_ORDER_BGRM` / `TNZ_MACHINE_CHANNEL_ORDER_MBGR` / `TNZ_MACHINE_CHANNEL_ORDER_RGBM` / `TNZ_MACHINE_CHANNEL_ORDER_MRGB` 控制（定义位于 `toonz/sources/include/tmachine.h`），在内存布局上可能是 `b,g,r,m` 等不同顺序；源码通过 `TPixel32` 的成员访问与 `TUINT32` 整体拷贝/比较。
- `maxChannelValue = 0xff`；默认构造 `r=0,g=0,b=0,m=maxChannelValue`（不透明黑）；提供 `Red`、`Green`、`Blue`、`Yellow`、`Cyan`、`Magenta`、`Gray`、`White`、`Black`、`Transparent` 常量。
- `TPixelRGBM64` 为 16 位/通道（8 字节/像素），`TPixelF` 为 4 个 `float`（浮点渲染用），`TPixelGR8` / `TPixelGR16` 为 8/16 位灰度，`TPixelD` 为 double 通道颜色。

`TPixelCM32`（`toonz/sources/include/tpixelcm.h`）：
- 存放单个 `TUINT32 m_value`，为 Toonz 颜色映射光栅（`TRasterCM32`）的 4 字节像素。
- 位域编码：**ink 12 位（高 12 位，左移 20）、paint 12 位（中 12 位，左移 8）、tone 8 位（低 8 位）**。
  - 构造：`m_value = ink << 20 | paint << 8 | tone`，参数断言 `0 <= ink < 4096`、`0 <= paint < 4096`、`0 <= tone < 256`。
  - 读取：`getInk() { return m_value >> 20; }`、`getPaint() { return (m_value >> 8) & 0xFFF; }`、`getTone() { return m_value & 0xFF; }`。
  - 写入：分别以掩码 `0x000FFFFF`、`0xFFF000FF`、`0xFFFFFF00` 清除对应位后写入；最大值为 `getMaxInk()=4095`、`getMaxPaint()=4095`、`getMaxTone()=255`。
  - 默认构造 `m_value(255)`，即 `ink=0`、`paint=0`、`tone=255`；`isPureInk()` 判断 `tone == 0`，`isPurePaint()` 判断 `tone == getMaxTone()`。
- 语义上：`ink` 与 `paint` 通常是 `TPalette` 中的样式索引（最多 4096 个样式），`tone` 表示墨/绘的覆盖率或抗锯齿混合程度；`TPixelCM32` 本身不存 RGB/Alpha，颜色需通过调色板解析。`TRasterCM32` 定义为 `TRasterT<TPixelCM32>`，对应 `TRasterCM32P`。

#### 4.2.3 `TVectorImage`、`TStroke` 与 `TRegion`

- **`TVectorImage`**（`toonz/sources/include/tvectorimage.h`、`toonz/sources/common/tvectorimage/tvectorimage.cpp`、`toonz/sources/common/tvectorimage/tvectorimageP.h`）：
  - `TImage` 的 `VECTOR` 类型实现，内部 `Imp` 包含 `std::vector<VIStroke*> m_strokes`、`std::vector<TRegion*> m_regions`、`TThread::Mutex* m_mutex`、`m_areValidRegions`、`m_insideGroup`、`m_maxGroupId`、`m_autocloseTolerance`、`m_minimizeEdges`、`m_intersectionData` 等。
  - `VIStroke`：包装 `TStroke* m_s`、`bool m_isPoint`、`bool m_isNewForFill`、`std::list<TEdge*> m_edgeList`、`TGroupId m_groupId`。
  - 支持分组（`group` / `ungroup` / `enterGroup` / `exitGroup` / `pickGroup`）、增删改笔画、区域填充（`fill` / `autoFill` / `selectFill`）、区域查询（`findRegions` / `getRegion`）、与调色板样式联动等。
  - 区域不是永久手工维护的冗余数据：笔画变化后通过 `notifyChangedStrokes` 等流程标记区域失效并触发 `Imp::computeRegions()` 重新计算（实现位于 `toonz/sources/common/tvectorimage/tcomputeregions.cpp`），`validateRegions` 控制有效性标志。
- **`TStroke`**（`toonz/sources/include/tstroke.h`、`toonz/sources/common/tvectorimage/tstroke.cpp`）：
  - `TSmartObject` 派生；`Imp` 保存 `QuadStrokeChunkArray m_centerLineArray`，其元素类型为 `TThickQuadratic*`，以及 `m_parameterValueAtControlPoint`、`m_partialLengthArray`、`m_bBox`、`m_selfLoop`、`m_styleId`、`m_prop`、`m_outlineOptions`、`m_averageThickness`、`m_maxThickness` 等。
  - 控制点模型：一个含 N 段的二次曲线链有 `2 * N + 1` 个控制点（见 `Imp::getControlPointCount() { return 2 * getChunkCount() + 1; }`）。控制点类型为 `TThickPoint : TPointD`，额外带有 `double thick` 厚度值。
  - 分段类型为 `TThickQuadratic : TQuadratic`，保存 `P0/P1/P2` 三个二次贝塞尔控制点及对应的 `m_thickP0/m_thickP1/m_thickP2` 厚度；提供 `getThickPoint(t)`、`split(t, first, second)`、`getBBox()`。
  - `TStroke` 构造可由 `std::vector<TThickPoint>` 或 `std::vector<TPointD>` 生成分段链；`TStroke::create(const std::vector<TThickQuadratic*>&)` 从曲线重建笔画；`TStroke::interpolate(const std::vector<TThickPoint>&, ...)` 先构造 `TCubicStroke` 再通过 `computeQuadStroke` 转成二次分段链。
  - 查询接口：`getChunk(index)` 返回 `const TThickQuadratic*`；`getThickPoint(w)` / `getPoint(w)` 按归一化参数 `w` 查点；`getLength()`、`getBBox()`、`getSpeed()`、`getChunkAndT()`、`getControlPoint()` 及样式 `getStyle()` / `setStyle()` 等。
  - `TStrokeProp` / `TRegionProp` 作为渲染缓存属性对象挂接在笔画/区域上，由样式版本号与变更通知维护。
- **`TRegion`**（`toonz/sources/include/tregion.h`、`toonz/sources/common/tvectorimage/tregion.cpp`）：
  - 拓扑结构由 `TRegion::Imp` 维护：`std::vector<TEdge*> m_edge` 与 `std::vector<TRegion*> m_includedRegionArray`（子区域/孔洞），以及 `TRegionProp* m_prop`、可延迟计算的 `m_bBox`。
  - `TEdge` 是边界边：持有 `TStroke* m_s`、参数区间 `double m_w0, m_w1`、`int m_index`、`TRegion* m_r`、`int m_styleId`、`bool m_toBeDeleted`。它引用某条笔画的 `[w0, w1]` 段作为区域边界，而不是复制几何。
  - 区域操作：`contains(point)`、`contains(region)`、`contains(stroke)`、`getSubregionCount()`、`addSubregion()`、`getEdgeCount()`、`addEdge()`、`fill(point, styleId)`、`selectFill()`、`getStyle()` / `setStyle()`、`computeScanlineIntersections()`；`TRegionId`（`m_strokeId`、`m_midW`、`m_direction`）用于标识由哪条笔画、哪个中点参数、哪个方向定义区域；`TFilledRegionInf` 将区域 ID 与样式 ID 关联。
  - `TRegion` 本身通过 `m_imp` 指针管理，非 `TSmartObject`；`TVectorImage` 负责区域内对象的生命周期与区域计算。

#### 4.2.4 `TMeshImage`、`TTextureMesh` 与 `tcg`

- **`TTextureMesh`**（`toonz/sources/include/tmeshimage.h`、`toonz/sources/common/tmeshimage/tmeshimage.cpp`）：
  - 继承 `tcg::TriMesh<TTextureVertex, tcg::Edge, tcg::FaceN<3>>`、`TSmartObject`、`TPersist`。
  - 顶点类型 `TTextureVertex = tcg::Vertex<RigidPoint>`；`RigidPoint : TPointD` 额外保存 `double rigidity`（默认 1.0），用于塑料网格变形中的刚性权重插值。
  - `tcg::Mesh` 以 `tcg::list` 管理顶点、边、面：顶点可通过 `vertex(i).P()` 获取 `RigidPoint`；面通过边索引引用顶点；`FaceN<3>` 为三角面。
  - 接口：`getBBox()`、`faceContaining(TPointD)`、`faceContains(face, TPointD)`；序列化 `saveData(TOStream&)` / `loadData(TIStream&)` 分别写入 `V`（顶点数与坐标）、`E`（边与顶点索引）、`F`（面及其边），如存在非 1.0 刚性值则额外写入 `rigidities` 子节点；若底层 `tcg::list` 的节点数与压缩后数量不一致，保存前会构造压缩副本递归保存。
  - `typedef TSmartPointerT<TTextureMesh> TTextureMeshP`。
- **`TMeshImage`**：
  - `TImage` 的 `MESH` 类型实现；内部 `std::shared_ptr<Imp> m_imp`，`Imp` 包含 `std::vector<TTextureMeshP> m_meshes` 与 DPI 值 `m_dpiX/m_dpiY`。
  - 接口：`meshes()` 返回网格容器引用；`getBBox()` 合并所有网格包围盒；`cloneImage()` 通过 `Imp` 拷贝并逐网格深拷贝；`getDpi` / `setDpi`。
  - 与 `TTextureMesh` 的关系：一个 `TMeshImage` 可以包含多个纹理网格；网格拓扑、刚性权重与序列化由 `TTextureMesh` 承担，`TMeshImage` 主要承担图像级容器、DPI 与 `TImage` 多态接口。
- **`tcg` 模板库**（`toonz/sources/include/tcg/`）：
  - 提供 `tcg::Vertex`、`tcg::Edge`、`tcg::FaceN`、`tcg::Mesh`、`tcg::TriMesh`、`tcg::list`、`tcg::point_ops`、`tcg::refineMesh`、`tcg::gluTriangulate` 等；`TTextureMesh`、`PlasticSkeleton` 以及 `tnzext/meshbuilder.cpp` 都直接复用该模板库。

#### 4.2.5 `TPalette` 与 `TColorStyle`

- **`TPalette`**（`toonz/sources/include/tpalette.h`、`toonz/sources/common/tvrender/tpalette.cpp`）：
  - 继承 `TPersist` 与 `TSmartObject`；`typedef TSmartPointerT<TPalette> TPaletteP`。
  - 核心数据：`std::vector<std::pair<Page*, TColorStyleP>> m_styles`（`Page*` 标记样式所属页，`TColorStyleP` 持有样式）、`std::vector<Page*> m_pages`、`StyleAnimationTable m_styleAnimationTable`（`map<int, map<int, TColorStyleP>>`，按样式 ID 与帧号存储关键帧样式）、`m_currentFrame`、`m_currentStyleId`、`m_dirtyFlag`、`m_isLocked`、`QMutex m_mutex`（构造时为递归锁）等。
  - 约定：样式索引 0 为透明色，索引 1 为默认墨色；`Page` 是调色板页视图，维护页名、页内样式 ID 列表；`addStyle` 返回新样式 ID；`getStyle(styleId)` 返回 `TColorStyle*`。
  - 动画：`setFrame(frame)` 在锁内遍历 `m_styleAnimationTable`，对每个被动画化的样式在相邻关键帧样式之间调用 `TColorStyle::assignBlend(a, b, t)` 或 `copy`，实现调色板颜色随时间插值。
  - 序列化：`loadData` / `saveData` 通过流读写样式、页与动画关键帧；`TPalette` 同时是 `TPersist` 对象。
- **`TColorStyle`**（`toonz/sources/include/tcolorstyles.h`、`toonz/sources/common/tvrender/tcolorstyles.cpp`）：
  - 继承 `TSmartObject`（非 `TPersist`，通过自定义 `TInputStreamInterface` / `TOutputStreamInterface` 与 `getTagId()` 参与持久化），`typedef TSmartPointerT<TColorStyle> TColorStyleP`。
  - 描述调色板中一个样式：名称、全局名、标志位、启用状态、参数类型枚举 `ParamType { BOOL, INT, ENUM, DOUBLE, FILEPATH }`、图标缓存 `m_icon`、参数读取/写入虚函数、`clone()`、`copy()`、`assignBlend(a,b,t)` 等。
  - 绘制职责通过虚接口分离：`isRegionStyle()`、`isStrokeStyle()`、`makeRegionProp()`、`makeStrokeProp()`、`drawRegion()`、`drawStroke()`、`getRasterStyleFx()` 等；具体派生类位于 `toonz/sources/include/tsimplecolorstyles.h`：
    - `TSimpleStrokeStyle`、`TOutlineStyle`、`TSolidColorStyle`、`TCenterLineStrokeStyle`、`TRasterImagePatternStrokeStyle`、`TVectorImagePatternStrokeStyle` 等。
  - 样式注册：`TColorStyle::Declaration` 构造时调用 `ColorStyleList::instance()->declare(style)`，登记 `getTagId()` 到样式原型表；`TColorStyle::create(tagId)` / `create(brushIdName)` 从表克隆新样式；`TColorStyle::load` / `save` 序列化样式参数。`TColorStyle::getIcon()` 延迟生成样式图标。

---

### 4.3 多线程渲染调度机制

实现核心位于 `toonz/sources/include/trenderer.h`、`toonz/sources/include/trasterfx.h`、`toonz/sources/common/tfx/trenderer.cpp`、`toonz/sources/common/tfx/trendererP.h`、`toonz/sources/common/tfx/tfx.cpp`、`toonz/sources/tnzbase/trasterfx.cpp`。

**核心角色**：
- **`TRenderer`**：渲染器门面。内部持有 `TRendererImp* m_imp` 并引用计数；拷贝/赋值共享同一 `TRendererImp`。支持 `addPort(TRenderPort*)`、`removePort`、`startRendering(...)`、`abortRendering(renderId)`、`stopRendering(waitForCompleteStop)`、`setThreadsCount(n)`、`enablePrecomputing`、状态查询 `getRenderStatus` / `isAborted`；以及 `declareRenderStart/End`、`declareFrameStart/End`、`install/uninstall` 供低层渲染调用配合线程本地存储。
- **`TRendererImp`**：实际渲染实例，继承 `TSmartObject`：
  - `QReadWriteLock m_portsLock` 保护 `std::vector<TRenderPort*> m_ports`；
  - `QMutex m_renderInstancesMutex` 保护 `std::map<unsigned long, RenderInstanceInfos> m_activeInstances`，`RenderInstanceInfos` 含 `int m_canceled`、`int m_activeTasks`、`int m_status`；
  - `TThread::Executor m_executor`（线程任务执行器）；
  - `RasterPool m_rasterPool`（渲染瓦片光栅复用池，内部类 `RasterItem` / `RasterPool`）；
  - `std::vector<TRenderResourceManager*> m_managers`（缓存管理器等资源管理器，由 `TRenderResourceManagerGenerator` 创建）；
  - `TAtomicVar m_undoneTasks`、`std::vector<bool*> m_waitingLoops`、`TRasterFxP rootFx`。
- **`TRenderPort`**：渲染事件的空间监听器，提供 `onRenderRasterStarted`、`onRenderRasterCompleted`、`onRenderFailure`、`onRenderFinished` 回调；`RenderData` 携带 `std::vector<double> m_frames`、`TRenderSettings m_info`、`TRasterP m_rasA/m_rasB`、`m_renderId`、`m_taskId`。
- **`TRendererStartInvoker`**（`toonz/sources/common/tfx/trendererP.h`）：单例 `QObject`，用于把 `startRendering` 通过 `Qt::QueuedConnection` 投递到主线程事件循环，避免在鼠标事件等严格顺序上下文里直接启动渲染而重入。
- **`RenderTask`**（`toonz/sources/common/tfx/trenderer.cpp` 内部类，继承 `TThread::Runnable`）：携带 `m_renderId`、`m_taskId`、`m_frames`、`m_fx`（`TFxPair`）、`m_framePos`、`m_frameSize`、`m_info`、`m_tileA`、`m_tileB`；实现 `run()`、`preRun()`、`buildTile()`、`releaseTiles()`、`onFrameStarted/Completed/Failed()`、`onFinished()`。
- **`TFxPair`**：包含 `m_frameA`、`m_frameB` 两个 `TRasterFxP`；`m_frameB` 用于场交错渲染或立体渲染的第二帧源。
- **`TRenderSettings`**：渲染设置，含 `m_affine`、`m_data`（`TRasterFxRenderDataP` 向量）、`m_mark`、`m_gamma`、`m_timeStretchFrom/To`、`m_bpp`、`m_linearColorSpace`、`m_maxTileSize`、`m_quality`（多种重采样滤波器）、`m_fieldPrevalence`（`NoField` / `EvenField` / `OddField`）、`m_stereoscopic`、`m_isSwatch`、`m_userCachable`、`m_cameraBox`、`m_isCanceled`、`m_offScreenSurface`、`m_colorSpaceGamma` 等。

**启动与聚类流程**：
1. `TRenderer::startRendering(double f, info, actualRoot)` 构造单元素 `RenderData` 向量调用 `startRendering(const std::vector<RenderData>*)`；后者分配 `renderId = m_renderIdCounter++`，通过 `TRendererStartInvoker::instance()->emitStartRender(m_imp, srd)` 投递到主线程队列；向量所有权转交渲染器，`doStartRender` 调用 `TRendererImp::startRendering(...)` 后释放向量。
2. `TRendererImp::startRendering`：
   - 汇总所有 `TRenderPort` 的 `getRenderArea()` 得到总渲染区域 `renderArea`，计算 `frameSize`，用 `m_rasterPool.setRasterSpecs(frameSize, info.m_bpp)` 设置瓦片规格；
   - 在 `m_activeInstances[renderId]` 建立实例信息，初始 `m_activeTasks = 1`；
   - 遍历 `renderDatas`：对每个 `RenderData` 设置 `rs.m_cameraBox = camBox`、`rs.m_isCanceled = &renderInfos->m_canceled`，调用 `fx->getAlias(frame, info)` 得到该帧渲染子树别名；若别名包含 `plasticDeformerFx` 或 `iwa_FlowPaintBrushFx` 且当前为 GUI 主线程，则创建 `QOffscreenSurface` 放入 `rs.m_offScreenSurface` 供非 GUI 线程离屏渲染使用；若别名包含 `iwa_SmootherFx` 则强制预计算。
   - 以别名为键建立聚类表 `std::map<std::string, RenderTask*> clusters`：同一别名（即渲染结果等价）的多个帧合并到同一个 `RenderTask`，通过 `addFrame(frame)` 记录帧列表；新别名则创建 `RenderTask(renderId, tasksIdCounter++, frame, rs, fxRoot, pos, frameSize, this)`。
   - 预计算开启时：先进入 `FIRSTRUN` 状态，对每个任务调用 `preRun()`（对 `m_frameA`、`m_frameB` 调用 `dryCompute`），期间会临时卸载线程局部渲染器并处理 Qt 事件；再进入 `TESTRUN` 状态重复一次；`StatusDeclaration` 会在进入/退出状态时通知所有 `TRenderResourceManager`。
   - 进入 `COMPUTING` 状态：把任务数写入 `m_undoneTasks` 与 `renderInfos->m_activeTasks`，然后对每个 `RenderTask` 调用 `m_executor.addTask(task)` 提交到线程执行器。

**工作线程执行**：
- `RenderTask::run()`：
  - 检查 `m_rendererImp->hasToDie(m_renderId)`，若已取消则产生 `TException("Render task aborted")` 并进入失败处理；
  - 通过 `QThreadStorage` 设置 `rendererStorage`（当前 `TRendererImp*`）与 `renderIdsStorage`（当前 `renderId`）；
  - `declareFrameStart(t)` 通知资源管理器；按 `calculateSortedFxs(m_fx.m_frameA)` 顺序调用所有 FX 的 `callStartRenderFrameHandler(&m_info, t)`；
  - `onFrameStarted()` 向 `TRenderPort` 广播 `onRenderRasterStarted`；
  - 根据是否场渲染/立体渲染执行：普通模式只创建 `m_tileA` 并调用 `m_fx.m_frameA->compute(m_tileA, t, m_info)`；立体模式分别用 `m_frameA`、`m_frameB` 渲染 `m_tileA`、`m_tileB`；场模式根据 `EvenField` / `OddField` 用 `m_frameA` 渲染 `t`、`m_frameB` 渲染 `t + 0.5`；
  - 渲染完成后 `onFrameCompleted()`：若为场渲染，调用 `interlace(rasA, rasB, f)` 合并两场；随后向所有端口广播 `onRenderRasterCompleted`；
  - 捕获 `TException` 或未知异常后调用 `onFrameFailed(e)` 广播 `onRenderFailure`；
  - 结束时 `declareFrameEnd(t)`、清理线程局部存储、调用 FX `callEndRenderFrameHandler`。
- `RenderTask::onFinished`（由 `Runnable::finished` / `exception` 信号触发，通常在主线程排队执行）：
  - `--rendererImp->m_undoneTasks`；调用 `releaseTiles()` 把瓦片归还 `RasterPool`（注释说明在主线程释放可与端口信号回调解耦，避免渲染线程仍持有光栅）；
  - 在 `m_renderInstancesMutex` 下递减 `m_activeTasks`；若该实例任务全部结束，则从 `m_activeInstances` 擦除记录，读取 `isCanceled`，调用 `notifyRenderFinished(isCanceled)`（结束 FX `callEndRenderHandler` 并通知端口 `onRenderFinished`），并在主线程临时安装渲染器执行 `declareRenderEnd(m_renderId)`，最后清空 `m_rasterPool`；
  - 若 `m_undoneTasks == 0`，调用 `quitWaitingLoops()` 唤醒 `stopRendering(true)` 的等待循环。

**取消与同步**：
- `abortRendering(renderId)`：在 `m_activeInstances` 中设置该实例 `m_canceled = true`。
- `stopRendering(waitForCompleteStop)`：把所有活动实例 `m_canceled` 置真；若 `waitForCompleteStop` 为真且 `m_undoneTasks > 0`，进入 `QCoreApplication::processEvents(QEventLoop::AllEvents | QEventLoop::WaitForMoreEvents)` 循环，直到 `quitWaitingLoops()` 把对应 `bool` 标志置真。
- 取消是协作式的：`RenderTask::run` 开头及任务执行期间轮询 `hasToDie(renderId)`；具体 FX 可读取 `TRenderSettings::m_isCanceled` 指针提前退出。

**`TThread::Executor` / `TThread::Runnable`**（`toonz/sources/include/tthread.h`、`toonz/sources/common/tcore/tthread.cpp`）：
- 全局 `ExecutorImp` 单例由 `TThread::init()` 创建（必须在主线程且 Qt 事件循环持续运行）；全局任务队列为 `QMultiMap<int, RunnableP> m_tasks`，按调度优先级和插入顺序排列；全局工作线程集合为 `std::set<Worker*> m_workers`，`Worker` 是 `QThread` 派生类。
- `Runnable` 同时继承 `QObject` 和 `TSmartObject`：`run()` 为纯虚任务体；可重写 `taskLoad()`（默认 0，建议 100 表示占满一核）、`schedulingPriority()`（默认 5，越大越先执行）、`runningPriority()`（默认 `QThread::NormalPriority`）；信号 `started`、`finished`、`exception`、`canceled`、`terminated`；槽 `onStarted`、`onFinished`、`onException`、`onCanceled`、`onTerminated`。
- `Executor` 提供 `addTask(RunnableP)`、`removeTask`、`cancelAll`、`setMaxActiveTasks`、`setMaxActiveLoad`、`setDedicatedThreads(dedicated, persistent)`；构造/析构通过 `ExecutorId` 引用计数维护每个 Executor 的任务计数与专属线程状态。
- 调度约束：
  - 任务 load 总和不能超过 `m_maxLoad = TSystem::getProcessorCount() * 100`（硬约束，阻塞式等待资源）；
  - 每个 Executor 还可设置 `m_maxActiveTasks` / `m_maxActiveLoad`，不满足时任务进入该 Executor 的私有累积队列，不阻塞其他 Executor；
  - `setDedicatedThreads(true, persistent)` 使线程被某个 Executor 独占，适合使用 `QThreadStorage` 或高频短任务；
  - `removeTask` / `cancelAll` 仅发出 `canceled` 信号并从队列移除，**不会强制终止正在 `run()` 的任务**，运行中的任务需要自行检查取消标志或保持可安全终止状态。
- 线程安全注意事项（源码注释与头文件明确警告）：`Runnable` 的内置信号在互斥环境下发出，禁止使用阻塞连接（`Qt::BlockingQueuedConnection`）或从工作线程直接阻塞调用 Executor API，否则可能死锁。

**渲染调度时序**：

```mermaid
sequenceDiagram
participant UI as 主线程控制器
participant T as TRenderer
participant S as TRendererStartInvoker
participant Imp as TRendererImp
participant E as TThread Executor
participant W as Worker
participant Task as RenderTask
participant Fx as TRasterFx
participant Port as TRenderPort
UI->>T: startRendering renderDatas
T->>T: 生成 renderId
T->>S: emitStartRender 队列连接
S->>Imp: startRendering renderId
Imp->>Imp: 按 getAlias 聚类 RenderTask
opt 预计算开启
  Imp->>Task: preRun dryCompute
end
Imp->>E: addTask RenderTask
E->>W: 分配或唤醒工作线程
W->>Task: run
Task->>Task: 检查 hasToDie 安装线程局部渲染器
Task->>Task: buildTile 从 RasterPool 取光栅
Task->>Fx: compute tile frame settings
Fx-->>Task: 填充 tile
Task->>Port: notifyRasterStarted notifyRasterCompleted
Task->>E: finished 信号
E->>Task: onFinished 主线程排队
Task->>Imp: 释放 tile 递减 m_activeTasks
opt 最后一个任务结束
  Imp->>Port: notifyRenderFinished
end
```

**资源管理与缓存协作**：
- `TRenderResourceManager` 提供 `onRenderInstanceStart/End`、`onRenderFrameStart/End`、`onRenderStatusStart/End` 等生命周期钩子，`TRendererImp` 在启动、状态切换、每帧、结束阶段调用。
- `TFxCacheManager`（`toonz/sources/include/tfxcachemanager.h`、`toonz/sources/common/tfx/tfxcachemanager.cpp`）及 `TCacheResource` / `TCacheResourcePool` 提供瓦片缓存资源管理；`TPredictiveCacheManager` 用于按 `dryCompute` 预计算声明进行预测缓存；`TPassiveCacheManager` 由 `TXsheet` 驱动进行被动缓存存储模式管理（内存/磁盘）。`TRasterFx::compute` / `dryCompute` 与这些管理器配合，避免重复计算。

---

### 4.4 参数曲线与关键帧插值系统

#### 4.4.1 `TParam` 抽象与观察者机制

声明位于 `toonz/sources/include/tparam.h`、`toonz/sources/include/tparamchange.h`、`toonz/sources/include/tparamcontainer.h`、`toonz/sources/include/tparamset.h`。

- **`TParam`**：同时继承 `TSmartObject` 与 `TPersist`，包含 `m_name`、`m_description`、`m_label`；定义的纯虚/虚接口包括：
  - `clone()`、`copy(TParam*)`；
  - `addObserver(TParamObserver*)`、`removeObserver(TParamObserver*)`；
  - `enableNotification(bool)`、`isNotificationEnabled()`；
  - `getValueAlias(double frame, int precision)`；
  - `isAnimatable()`、`isKeyframe(double)`、`deleteKeyframe(double)`、`clearKeyframes()`、`assignKeyframe(double, const TSmartPointerT<TParam>&, double, bool)`、`getKeyframes(std::set<double>&)`、`hasKeyframes()`、`getNextKeyframe`、`getPrevKeyframe`、`keyframeIndexToFrame`。
  - 智能指针类型 `TParamP = TSmartPointerT<TParam>`；`DEFINE_PARAM_SMARTPOINTER(PARAM, TYPE)` 宏生成派生智能指针类（如 `TDoubleParamP`、`TPointParamP`、`TPixelParamP`、`TRangeParamP`、`TSpectrumParamP`、`TToneCurveParamP`）。
- **`TParamChange`**：携带 `TParam* m_param`、`double m_firstAffectedFrame`、`double m_lastAffectedFrame`、`bool m_keyframeChanged`、`bool m_dragging`、`bool m_undoing`；静态范围 `m_minFrame` / `m_maxFrame` 为 double 极值。
- **`TParamObserver`**：`virtual void onChange(const TParamChange&) = 0;`。
- **`TNotAnimatableParam<T>`**（`toonz/sources/include/tnotanimatableparam.h`）：非动画标量参数模板基类，内部保存 `m_defaultValue`、`m_value`，`setValue` 时生成 `TNotAnimatableParamChange<T>`，先通知 `TNotAnimatableParamObserver<T>*`，再通知通用 `TParamObserver*`；自带 `TIntParam`、`TBoolParam`、`TFilePathParam`、`TStringParam`、`TEnumParam`、`TNADoubleParam`、`TFontParam` 等特化。
- **`TParamContainer`**：
  - 保存 `std::vector<TParamVar*> m_vars` 与 `std::map<std::string, TParamVar*> m_nameTable`；
  - `TParamVar` 表示一个具名参数变量，带 `hidden`、`obsolete` 标志；`TParamVarT<T>` 支持两种绑定：指向成员智能指针的 `T* m_var`（直接写回成员）或 `TParamP m_pluginVar`（插件参数）；`setParamObserver` 会把容器级观察者注册到当前参数；
  - `add`、`getParam`、`getParamName`、`getParamVar`、`getParamCount`；`link(const TParamContainer*)` 共享参数、`unlink()` 克隆参数、`copy()` 复制参数值。
  - 实际 FX 中常用 `toonz/sources/include/tfxparam.h` 的模板函数 `bindParam(fx, name, var, hidden, obsolete)`：创建 `TParamVarT<T>` 加入 `fx->getParams()`，并调用 `var->addObserver(fx)`；插件场景使用 `bindPluginParam`。

#### 4.4.2 `TParamSet` 与复合参数

- **`TParamSet`**（`toonz/sources/common/tparam/tparamset.cpp`）：
  - 继承 `TParam`，`TParamSetImp` 内部保存 `std::vector<std::pair<TParam*, std::string>> m_params`（子参数指针与名称）、`std::set<TParamObserver*> m_paramObservers`、`m_draggingEnabled`、`m_notificationEnabled`。
  - `addParam(param, name)`：对子参数 `addRef()`、`addObserver(m_imp)`，加入列表并在子参数名为空时用参数名填充；`insertParam` 支持指定顺序；`removeParam`、`removeAllParam` 解除观察并 `release()`。
  - 复合参数操作会分发到子参数：`isKeyframe`、`getKeyframes`、`deleteKeyframe`、`clearKeyframes`、`assignKeyframe`、`getKeyframeCount`、`getNextKeyframe`、`getPrevKeyframe`、`keyframeIndexToFrame`；`getAnimatableParams` 递归收集 `TDoubleParam`；`enableNotification` 把开关传播给所有子参数；`getValueAlias` 输出 `(x,y,...)` 形式；`loadData` / `saveData` 按子参数名开子节点并流式读写。
  - 重要实现现状：`TParamSetImp::onChange(const TParamChange&)` 是空实现，`beginParameterChange()` / `endParameterChange()` 中的通知逻辑已注释，因此子参数变更**不会自动转发**到 `TParamSet` 的观察者；自定义复合参数如需通知，应自行重写或转发观察者逻辑。
- 派生类：
  - `TPointParam : TParamSet`，内部 `TPointParamImp` 保存两个 `TDoubleParamP m_x/m_y`，子参数名 `"x"`、`"y"`；`getValue(frame)` 返回 `TPointD`，`setValue` 分别设置两轴；`loadData`/`saveData` 分别以 `x`/`y` 子节点保存。
  - `TPixelParam : TParamSet`，内部 `TPixelParamImp` 保存 `m_r/m_g/m_b/m_m` 四个 `TDoubleParamP`，子参数名 `"Red"`、`"Green"`、`"Blue"`、`"Alpha"`，默认度量设为 `"colorChannel"`；`getValue` / `getValueD` / `getValue64` / `getPremultipliedValue` 提供不同精度与线性化结果，`enableMatte` 控制 alpha 是否启用。
  - `TRangeParam : TParamSet`，内部两个 `TDoubleParamP` 表示范围上下界。
  - `TSpectrumParam`（`toonz/sources/common/tparam/tspectrumparam.cpp`）是独立的 `TParam` 派生类，内部 `TSpectrumParamImp` 保存光谱颜色键 `std::vector<ColorKeyParam>`（由 `TDoubleParamP` 位置与 `TPixelParamP` 颜色组成），支持 `getValue` / `getValue64` / `getValueF`、增删键、观察者转发、`TSpectrum` 插值以及 `loadData`/`saveData`。
  - `TToneCurveParam`（`toonz/sources/common/tparam/ttonecurveparam.cpp`）组合多个 `TParamSet`（RGBA/RGB/R/G/B/A 及线性标志）实现色调曲线参数，通过将观察者注册到内部子参数集来传播变更。

#### 4.4.3 `TDoubleParam` 与 `TDoubleKeyframe`

- **`TDoubleParam`**（`toonz/sources/include/tdoubleparam.h`、`toonz/sources/common/tparam/tdoubleparam.cpp`）：
  - `class DVAPI TDoubleParam final : public TParam`，内部 `std::unique_ptr<Imp> m_imp`。
  - `Imp` 字段：`const TSyntax::Grammar* m_grammar`、`std::string m_measureName`、`TMeasure* m_measure`、`double m_defaultValue/m_minValue/m_maxValue`、`DoubleKeyframeVector m_keyframes`（`std::vector<TActualDoubleKeyframe>`，按帧排序）、`bool m_cycleEnabled`、`std::vector<std::string> m_uiChoices`、`bool m_uiCheckbox`、`bool m_hasUISliderRange`、`double m_uiSliderMin/m_uiSliderMax`、`std::set<TParamObserver*> m_observers`。
  - 内部运行时关键帧 `TActualDoubleKeyframe` 继承 `TDoubleKeyframe`，额外持有 `mutable TExpression m_expression`（表达式关键帧）、`mutable TDoubleParamFileData m_fileData`（文件关键帧）以及缓存 `mutable const TUnit* m_unit`。
  - 关键 API：
    - 值访问：`getValue(double frame, bool leftmost=false)`、`setValue(double frame, double value)`、`getDefaultValue`、`setDefaultValue`；
    - 范围/UI：`setValueRange(min,max,step)`、`getValueRange`、`setUISliderRange`、`getUISliderRange`、`setUIChoices`、`getUIChoices`、`isUICheckbox`；
    - 关键帧：`getKeyframeCount`、`getKeyframe(index)`、`getKeyframeAt(frame)`、`setKeyframe(index, k)`、`setKeyframe(k)`、`setKeyframes(map)`、`deleteKeyframe(frame)`、`clearKeyframes()`、`assignKeyframe(...)`、`getClosestKeyframe`、`getNextKeyframe`、`getPrevKeyframe`、`keyframeIndexToFrame`；
    - 曲线：`getSpeedIn(kIndex)`、`getSpeedOut(kIndex)`、`enableCycle(bool)`、`isCycleEnabled()`；
    - 表达式：`setGrammar(const TSyntax::Grammar*)`、`getGrammar()`、`accept(TSyntax::CalculatorNodeVisitor&)`；
    - 单位：`setMeasureName(name)`（通过 `TMeasureManager::instance()->get(name)` 解析 `m_measure`）、`getMeasureName()`、`getMeasure()`；
    - 观察者：`addObserver`、`removeObserver`、`observers()`；在关键帧/默认值/循环/加载等变更后调用 `m_imp->notify(TParamChange(this, 0, 0, true, false, false))`；
    - 持久化：`saveData` / `loadData` / `getStreamTag()`；`PERSIST_IDENTIFIER(TDoubleParam, "doubleParam")`，`getStreamTag()` 返回 `"doubleParam"`。
- **`TDoubleKeyframe`**（`toonz/sources/include/tdoublekeyframe.h`、`toonz/sources/common/tparam/tdoublekeyframe.cpp`）：
  - 字段：`Type m_type`、`Type m_prevType`、`double m_frame`、`double m_value`、`bool m_isKeyframe`、`int m_step`、`TPointD m_speedIn`、`TPointD m_speedOut`、`bool m_linkedHandles`、`std::string m_expressionText`、`FileParams m_fileParams`（`TFilePath m_path` + `int m_fieldIndex`）、`std::string m_unitName`、`double m_similarShapeOffset`。
  - `enum Type`：
    - `None = 0`、`Constant`、`Linear`、`SpeedInOut`、`EaseInOut`、`EaseInOutPercentage`、`Exponential`、`Expression`、`File`、`SimilarShape`。
    - `isKeyframeBased(type)` 返回 `type < Expression && type != SimilarShape`，覆盖 `Constant`、`Linear`、`SpeedInOut`、`EaseInOut`、`EaseInOutPercentage`、`Exponential` 等基于左右关键帧的插值类型。
  - 序列化：`saveData` 中类型码映射为 `n`（None）、`C`（Constant）、`L`（Linear）、`Exp`（Exponential）、`S`（SpeedInOut）、`E`（EaseInOut）、`Ep`（EaseInOutPercentage）、`Ex`（Expression）、`F`（File）、`SimShape`（SimilarShape）；根据类型写入帧、值、速度/手柄、表达式文本、单位名或文件路径/字段索引；`loadData` 对应读取并兼容旧格式附加字段。

#### 4.4.4 关键帧插值算法细节

`TDoubleParam::getValue(double frame, bool leftmost)` 的核心流程：

1. 无关键帧：返回 `m_defaultValue`。
2. 仅一个关键帧：返回该关键帧的 `m_value`。
3. 有多个关键帧：
   - 取首尾帧 `f0 = keyframes.front().m_frame`、`f1 = keyframes.back().m_frame`。
   - 若 `frame < f0` 则钳制到 `f0`；若 `frame > f1` 且未启用循环则钳制到 `f1`。
   - 若启用 `m_cycleEnabled`：`dist = f1 - f0`、`dvalue = last.value - first.value`；当 `frame >= f1`（且非 `leftmost` 的边界情况）时循环减去 `dist` 并累加 `valueOffset += dvalue`，实现周期延拓与值漂移。
   - 用 `std::lower_bound` 找到包含 `frame` 的相邻关键帧 `a`、`b`；若 `frame` 恰好落在关键帧且存在后继，则 `a` 取该关键帧、`b` 取后继；否则 `a = b - 1`。
   - `leftmost` 且非常接近 `a->m_frame` 时，若 `a` 不是首关键帧则把区间向前移一段，用于处理关键帧左侧取值。
   - 若 `a` 为基于关键帧的插值类型，而其前/后相邻段不是（例如相邻段为 `Expression` 或 `File`），会临时构造 `TActualDoubleKeyframe` 并递归计算端点值，保证边界连续。
   - 若 `a->m_step > 1`：把帧按步长量化 `frame = a->m_frame + tfloor(tfloor(frame - a->m_frame), step)`，并相应截断 `b` 的帧位置。
   - 根据 `a->m_type` 调用对应插值函数：
     - **`Constant`**：`getConstantValue`，当 `f == k1.m_frame` 返回 `k1.m_value`，否则返回 `k0.m_value`。
     - **`Linear`**：线性插值 `k0.m_value + (f - k0.m_frame) * (k1.m_value - k0.m_value) / (k1.m_frame - k0.m_frame)`。
     - **`SpeedInOut`**：`getSpeedInOutValue(k0, k1, getSpeedOut(kIndex), getSpeedIn(kIndex+1), frame)`；将两个切线速度经 `truncateSpeeds()` 限制在区间内，在帧-值平面上构造三次 Bezier 曲线，再用 `getCubicBezierY()` 求给定 `x=frame` 的 `y`。`getSpeedIn/getSpeedOut` 在 `m_linkedHandles` 为真时会根据相邻段数值斜率重算 y 分量；`splitSpeedInOutSegment` 可在中间帧插入并拆分速度手柄（实现于 `toonz/sources/common/tparam/tdoubleparam.cpp`）。
     - **`EaseInOut` / `EaseInOutPercentage`**：`getEaseInOutValue(k0, k1, frame, percentage)`；根据 `k0.m_speedOut.x` 与 `-k1.m_speedIn.x` 得到缓入/缓出长度 `e0/e1`，在两端用二次曲线、中间用线性段拼接；`percentage` 为真时将 `e0/e1` 按区间长度 `x3 * 0.01` 缩放，表示百分比缓动。
     - **`Exponential`**：`getExponentialValue`；若任一关键帧值 `<= 0` 则退化为线性插值；否则以 `aValue * exp(t * log(bValue / aValue))` 做几何/指数插值，当 `bValue < aValue` 时把 `t` 翻转为 `1 - t` 并交换上下限。
     - **`Expression`**：`getExpressionValue(k0, k1, frame, m_measure)`；构造/获取 `TExpression` 的 `TSyntax::Calculator`，计算归一化 `t = rframe / (k1.frame - k0.frame)`，调用 `calculator->compute(t, frame + 1, rframe + 1)`，并设置单位；结果随后通过 `a->convertFrom(m_measure, value)` 换算到主单位。
     - **`File`**：`a->m_fileData.getValue(frame, m_defaultValue)` 从外部文件帧数据取值，再经 `a->convertFrom(...)` 做单位换算。
     - **`SimilarShape`**：`getSimilarShapeValue(k0, k1, frame, m_measure)`；在 `frame + m_similarShapeOffset` 处对表达式求值，分别取 `k0.frame + offset`、`k1.frame + offset` 的值 `rv0`、`rv1`，将当前 `rv` 归一化映射到 `[k0.value, k1.value]`：`v0 + (v1 - v0) * (rv - rv0) / (rv1 - rv0)`；若 `rv1 == rv0` 则返回默认值。
   - 加上 `valueOffset`；对于 `Expression` / `File` 类型，通过 `TActualDoubleKeyframe::convertFrom(m_measure, value)` 进行单位换算后返回。

**`TDoubleParam::setValue` / `setKeyframe` 行为**：
- `setValue(frame, value)` 在 `m_keyframes` 中定位或插入关键帧；如果命中的旧关键帧是 `Expression` 或 `File`，会根据旧类型与上下文调整新类型/前驱类型，保持分段类型语义；修改后通知观察者。
- `setKeyframe(k)` 若无则插入，有则更新；`setKeyframes(map)` 批量更新；`deleteKeyframe` 删除后根据旧 `m_prevType` 恢复段类型；`assignKeyframe` 从另一 `TParam` 读取对应帧值并写入（可选 `changedOnly` 仅值不同才写）。

**`TUnit` / `TMeasure` 单位换算**（`toonz/sources/include/tunit.h`、`toonz/sources/common/tunit/tunit.cpp`）：
- `TUnitConverter` 抽象基类：`convertTo(v)` 把内部/标准单位值转换为该单位显示值，`convertFrom(v)` 为逆变换。
  - `TSimpleUnitConverter(factor, offset)`：`convertTo(v) = v * factor + offset`，`convertFrom(v) = (v - offset) / factor`。
  - 特殊转换器：`VerticalFldUnitConverter` 按 `UnitParameters::getFieldGuideAspectRatio()`（默认 1.38）与系数换算纵向 field；`TangentConverter` 用于角度/斜率互转（`atan`/`tan`）；`TPixelUnitXConverter` / `TPixelUnitYConverter` 使用注册的 `CurrentDpiGetter` 把物理长度换算为当前 DPI 的像素数。
- `TUnit`：保存默认扩展名、扩展名列表与 `TUnitConverter*`；`addExtension`、`isExtension`、`convertTo` / `convertFrom`。
- `TMeasure`：保存名称、主单位 `m_mainUnit`、当前单位 `m_currentUnit`、标准单位 `m_standardUnit`、扩展名到 `TUnit*` 的映射 `m_extensions`、默认值 `m_defaultValue`；`add(TUnit*)` 注册单位；`getUnit(ext)` 按扩展名查单位；`setCurrentUnit` 设置用户偏好单位，`setStandardUnit` 设置表达式标准单位。
- `TMeasureManager` 单例：`add(TMeasure*)`、`get(name)`；`addCameraMeasures(CameraSizeProvider*)` 额外注册依赖相机尺寸的 `zdepth` 系列度量。`tunit.cpp` 构造 `TMeasureManager` 时注册的主要度量名包括：`length`、`length.x`、`length.y`、`length.lx`、`length.ly`、`camera.lx`、`camera.ly`、`level.lx`、`level.ly`、`canvas.lx`、`canvas.ly`、`fxLength`、`angle`、`scale`、`percentage`、`percentage2`、`shear`、`colorChannel`、`dummy`；`addCameraMeasures` 还会注册 `zdepth`、`zdepth.cam`、`zdepth.handle`、`zdepth.cam.handle`。
- `TMeasuredValue`：把 `const TMeasure*` 与内部值组合，提供 `MainUnit` / `CurrentUnit` 两种读写、`setValue(std::wstring)` 解析字符串、`toWideString(decimals)` 格式化输出；`UnitParameters::setFieldGuideAspectRatio` 与 `setCurrentDpiGetter` 提供全局上下文。

#### 4.4.5 参数变更通知链路

```mermaid
sequenceDiagram
participant F as TFx
participant P as TDoubleParam
participant O as TParamObserver
participant FO as TFxObserver
participant U as TParamUndoManager
F->>P: bindParam 注册 fx 为观察者
F->>P: setValue frame value
P->>P: 更新或插入 TDoubleKeyframe
P->>O: onChange TParamChange
O->>F: TFx onChange
F->>FO: TFxParamChange
F->>U: 若已注册则收到参数变更
```

- `TParamContainer` 支持 `setParamObserver(TParamObserver*)`，在 `add` 新 `TParamVar` 时把观察者通过 `TParamVar::setParamObserver` 注册到参数；实际 FX 构造中常用 `bindParam` 显式 `var->addObserver(fx)`。
- `TFx::onChange(const TParamChange&)` 将参数变更包装为 `TFxParamChange`（记录 `m_fx`、`m_firstAffectedFrame`、`m_lastAffectedFrame`、`m_dragging`），再广播给所有 `TFxObserver`；`TFx` 自身还支持 `TFxPortAdded`、`TFxPortRemoved`、`TFxParamAdded`、`TFxParamRemoved`、`TFxParamsUnlinked` 等通知类型。
- `TParamUndoManager`（`toonz/sources/include/tparamundo.h`）是 `TParamObserver` 派生单例，可用于参数撤销记录。
- `TDoubleParam` 的 `loadData` 末尾也会发出 `TParamChange`，确保加载后的界面/缓存同步刷新。
- 注意 `TNotAnimatableParam<T>` 与 `TSpectrumParam` 有各自明确的 `addObserver` / `notify` 实现；`TToneCurveParam` 将观察者转发给内部多个参数集；而 `TParamSet` 本身如 4.4.2 所述当前不自动转发子参数变更通知。

**关键帧求值流程**：

```mermaid
flowchart TD
    A["TDoubleParam getValue frame"] --> B{"存在关键帧"}
    B -->|"否"| C["返回 m_defaultValue"]
    B -->|"是"| D{"仅一个关键帧"}
    D -->|"是"| E["返回该关键帧值"]
    D -->|"否"| F["按 f0 f1 裁剪 frame 并处理 cycle"]
    F --> G["lower_bound 定位相邻关键帧 a b"]
    G --> H{"a 的插值类型"}
    H -->|"Constant 或 Linear"| I["常量或线性插值"]
    H -->|"SpeedInOut"| J["三次 Bezier 切线插值"]
    H -->|"EaseInOut 或 EaseInOutPercentage"| K["缓入缓出分段插值"]
    H -->|"Exponential"| L["几何指数插值"]
    H -->|"Expression"| M["TExpression 计算器求值"]
    H -->|"File"| N["TDoubleParamFileData 取值"]
    H -->|"SimilarShape"| O["偏移表达式响应归一化映射"]
    I --> P["加上 valueOffset 并处理 step"]
    J --> P
    K --> P
    L --> P
    O --> P
    M --> Q["TUnit convertFrom 单位换算"]
    N --> Q
    P --> R["返回 double 值"]
    Q --> R
```

---

## 5. 关键类与源码文件索引

| 模块 | 核心类/符号 | 头文件/源码路径 | 简要说明 |
|---|---|---|---|
| 基础对象 | `TSmartObject`、`TSmartHolderT`、`TSmartPointerT`、`TDerivedSmartPointerT` | `toonz/sources/include/tsmartpointer.h`、`toonz/sources/common/tcore/tsmartpointer.cpp` | 引用计数基类与各类智能指针实现 |
| 原子量 | `TAtomicVar` | `toonz/sources/include/tatomicvar.h` | 基于 `std::atomic<long>` 的原子计数 |
| 线程 | `TThread::Runnable`、`TThread::Executor`、`TThread::Mutex` 等 | `toonz/sources/include/tthread.h`、`toonz/sources/common/tcore/tthread.cpp` | 任务调度线程池、信号状态、取消与负载/优先级控制 |
| 异常/撤销 | `TException`、`TUndo`、`TUndoManager` | `toonz/sources/include/texception.h`、`toonz/sources/include/tundo.h`、`toonz/sources/common/tcore/texception.cpp`、`toonz/sources/common/tcore/tundo.cpp` | 异常体系与撤销重做管理 |
| 颜色与像素 | `TPixelRGBM32` / `TPixel32`、`TPixelRGBM64` / `TPixel64`、`TPixelF`、`TPixelD`、`TPixelGR8`、`TPixelGR16` | `toonz/sources/include/tpixel.h`、`toonz/sources/include/tpixelgr.h`、`toonz/sources/common/tcolor/tpixel.cpp` | 像素类型、通道布局、预定义颜色与通道转换 |
| 颜色映射像素 | `TPixelCM32`、`TRasterCM32`、`TRasterCM32P` | `toonz/sources/include/tpixelcm.h`、`toonz/sources/include/trastercm.h` | 12+12+8 位 ink/paint/tone 颜色映射像素与光栅别名 |
| 几何 | `TPointD`、`TAffine`、`TRectD`、`TQuadratic`、`TThickQuadratic`、`TCubic` | `toonz/sources/include/tgeometry.h`、`toonz/sources/include/tcurves.h`、`toonz/sources/common/tgeometry/tgeometry.cpp`、`toonz/sources/common/tgeometry/tcurves.cpp` | 点/矩形/仿射与曲线数学 |
| 光栅 | `TRaster`、`TRasterT<T>`、`TRasterPT<T>`、`TRasterP` | `toonz/sources/include/traster.h`、`toonz/sources/common/traster/traster.cpp` | 光栅缓冲、行跨度、共享子光栅、拷贝/镜像/旋转 |
| 大内存 | `TBigMemoryManager`、`Chunkinfo` | `toonz/sources/include/tbigmemorymanager.h`、`toonz/sources/common/tsystem/tbigmemorymanager.cpp` | 连续大块光栅内存、碎片整理与锁保护 |
| 图像缓存 | `TImageCache`、`TCachedImage` | `toonz/sources/include/timagecache.h`、`toonz/sources/common/tcache/timagecache.cpp` | 图像分层缓存、LZ4 压缩、内存/磁盘交换、重映射 |
| 压缩编解码 | `TRasterCodecLz4`、`TRasterCodecLZO`、`TRasterCodec` | `toonz/sources/include/tcodec.h`、`toonz/sources/common/trasterimage/tcodec.cpp` | 光栅压缩头与 LZ4/LZO 编解码 |
| 图像抽象 | `TImage`、`TImageP` | `toonz/sources/include/timage.h`、`toonz/sources/common/timage/timage.cpp` | 图像类型枚举与多态接口 |
| 全彩光栅图像 | `TRasterImage`、`TRasterImageP` | `toonz/sources/include/trasterimage.h`、`toonz/sources/common/trasterimage/trasterimage.cpp` | 光栅图像、DPI、savebox、offset、图标 |
| 颜色映射图像 | `TToonzImage`、`TToonzImageP` | `toonz/sources/include/ttoonzimage.h`、`toonz/sources/common/ttoonzimage/ttonzimage.cpp` | CM32 光栅图像与调色板关联 |
| 关卡 | `TLevel`、`TLevelP` | `toonz/sources/include/tlevel.h`、`toonz/sources/common/timage/tlevel.cpp` | 帧到 `TImageP` 的映射与调色板 |
| 矢量图像 | `TVectorImage`、`TVectorImageP` | `toonz/sources/include/tvectorimage.h`、`toonz/sources/common/tvectorimage/tvectorimage.cpp`、`toonz/sources/common/tvectorimage/tvectorimageP.h` | 笔画/区域容器、分组、填充、区域重算 |
| 笔画 | `TStroke`、`TThickPoint`、`TThickQuadratic`、`TStrokeProp` | `toonz/sources/include/tstroke.h`、`toonz/sources/common/tvectorimage/tstroke.cpp` | 二次贝塞尔分段厚曲线、控制点、长度/包围盒/样式 |
| 区域 | `TRegion`、`TEdge`、`TRegionId`、`TRegionProp` | `toonz/sources/include/tregion.h`、`toonz/sources/common/tvectorimage/tregion.cpp` | 边引用笔画区间、子区域/孔洞、区域填充与拓扑查询 |
| 区域结算 | `TVectorImage::Imp::computeRegions` | `toonz/sources/common/tvectorimage/tcomputeregions.cpp` | 由笔画交叉与闭合关系计算区域 |
| 网格图像 | `TMeshImage`、`TTextureMesh`、`TTextureVertex`、`RigidPoint` | `toonz/sources/include/tmeshimage.h`、`toonz/sources/common/tmeshimage/tmeshimage.cpp` | 三角纹理网格、刚性权重、网格图像容器与序列化 |
| 元图像 | `TMetaImage`、`TMetaObject`、`TMetaObjectType` | `toonz/sources/include/tmetaimage.h`、`toonz/sources/common/tmetaimage/tmetaimage.cpp` | 非绘制辅助对象图像 |
| 调色板 | `TPalette`、`TPalette::Page`、`TPaletteP` | `toonz/sources/include/tpalette.h`、`toonz/sources/common/tvrender/tpalette.cpp` | 样式集合、页管理、样式动画与线程锁 |
| 颜色样式 | `TColorStyle`、`TSolidColorStyle`、`TOutlineStyle`、`TSimpleStrokeStyle` | `toonz/sources/include/tcolorstyles.h`、`toonz/sources/include/tsimplecolorstyles.h`、`toonz/sources/common/tvrender/tcolorstyles.cpp`、`toonz/sources/common/tvrender/tsimplecolorstyles.cpp` | 样式注册、参数、绘制接口、区域/笔画样式 |
| 矢量渲染辅助 | `TVectorRenderData`、`TTessellator`、`TInbetween`、`TOfflineGL` | `toonz/sources/include/tvectorrenderdata.h`、`toonz/sources/include/ttessellator.h`、`toonz/sources/common/tvrender/ttessellator.cpp`、`toonz/sources/common/tvrender/tofflinegl.cpp`、`toonz/sources/include/tofflinegl.h` | 矢量渲染状态、三角化、离线 GL 渲染 |
| 光栅算子 | `TRop` 命名空间、`TRopException` | `toonz/sources/include/trop.h`、`toonz/sources/common/trop/trop.cpp`、`toonz/sources/common/trop/tropcm.cpp`、`toonz/sources/include/tropcm.h`、`toonz/sources/include/trop_borders.h`、`toonz/sources/common/trop/trop_borders.cpp` | 多像素类型光栅算子、CM32 专用算子与边框/网格读取 |
| OpenGL 封装 | `TGLDisplayListsManager`、`TStencilControl` | `toonz/sources/include/tgl.h`、`toonz/sources/include/tgldisplaylistsmanager.h`、`toonz/sources/include/tstencilcontrol.h`、`toonz/sources/common/tgl/tgl.cpp`、`toonz/sources/common/tgl/tgldisplaylistsmanager.cpp`、`toonz/sources/common/tgl/tstencilcontrol.cpp` | 绘制、显示列表空间、模板遮罩 |
| 序列化 | `TIStream`、`TOStream`、`TPersist`、`TPersistSet` | `toonz/sources/include/tstream.h`、`toonz/sources/include/tpersist.h`、`toonz/sources/include/tpersistset.h`、`toonz/sources/common/tstream/tstream.cpp`、`toonz/sources/common/tstream/tpersistset.cpp` | XML 风格流、LZ4 压缩流、工厂与持久化接口 |
| 系统与路径 | `TSystem`、`TFilePath`、`TFileStatus`、`TFrameId` | `toonz/sources/include/tsystem.h`、`toonz/sources/include/tfilepath.h`、`toonz/sources/common/tsystem/tsystem.cpp`、`toonz/sources/common/tsystem/tsystempd.cpp`、`toonz/sources/common/tsystem/tfilepath.cpp` | 文件系统、内存查询、路径与帧号封装 |
| 图像/关卡 I/O | `TImageReader`、`TImageWriter`、`TLevelReader`、`TLevelWriter` | `toonz/sources/include/timage_io.h`、`toonz/sources/include/tlevel_io.h`、`toonz/sources/common/timage_io/timage_io.cpp`、`toonz/sources/common/timage_io/tlevel_io.cpp` | 按格式注册的读写器与统一加载保存入口 |
| 声音基础 | `TSoundTrack`、`TSoundTrackT<T>`、`TSoundTrackFormat` | `toonz/sources/include/tsound.h`、`toonz/sources/include/tsound_t.h`、`toonz/sources/common/tsound/tsound.cpp` | 音频采样格式与播放/录音设备 |
| 进程间通信 | `tipc::Message`、`tipc::Stream`、`tipc::Server` | `toonz/sources/include/tipc.h`、`toonz/sources/include/tipcmsg.h`、`toonz/sources/include/tipcsrv.h`、`toonz/sources/common/tipc/tipc.cpp`、`toonz/sources/common/tipc/tipcmsg.cpp`、`toonz/sources/common/tipc/tipcsrv.cpp` | 本机后台进程通信、共享内存 |
| 参数基类 | `TParam`、`TParamChange`、`TParamObserver` | `toonz/sources/include/tparam.h`、`toonz/sources/include/tparamchange.h`、`toonz/sources/common/tparam/tparam.cpp` | 参数抽象与变更通知结构 |
| 参数容器 | `TParamContainer`、`TParamVar`、`TParamVarT<T>`、`bindParam` | `toonz/sources/include/tparamcontainer.h`、`toonz/sources/common/tparam/tparamcontainer.cpp`、`toonz/sources/include/tfxparam.h` | 具名参数变量、链接/复制/绑定与观察者注册 |
| 复合参数 | `TParamSet`、`TPointParam`、`TPixelParam`、`TRangeParam` | `toonz/sources/include/tparamset.h`、`toonz/sources/common/tparam/tparamset.cpp`、`toonz/sources/common/tparam/tpointparam.cpp`、`toonz/sources/common/tparam/tpixelparam.cpp`、`toonz/sources/common/tparam/trangeparam.cpp` | 多子参数组合与点/像素/范围参数 |
| 数值参数 | `TDoubleParam`、`TDoubleKeyframe` | `toonz/sources/include/tdoubleparam.h`、`toonz/sources/include/tdoublekeyframe.h`、`toonz/sources/common/tparam/tdoubleparam.cpp`、`toonz/sources/common/tparam/tdoublekeyframe.cpp` | 关键帧存储、插值求值、循环、表达式/文件/相似形状 |
| 其他参数 | `TNotAnimatableParam<T>`、`TSpectrumParam`、`TToneCurveParam` | `toonz/sources/include/tnotanimatableparam.h`、`toonz/sources/include/tspectrumparam.h`、`toonz/sources/include/ttonecurveparam.h`、`toonz/sources/common/tparam/tnotanimatableparam.cpp`、`toonz/sources/common/tparam/tspectrumparam.cpp`、`toonz/sources/common/tparam/ttonecurveparam.cpp` | 非动画标量、光谱颜色、色调曲线 |
| 参数文件 | `TDoubleParamFileData`、`TDoubleParamRelayProperty` | `toonz/sources/common/tparam/tdoubleparamfile.h`、`toonz/sources/common/tparam/tdoubleparamfile.cpp`、`toonz/sources/common/tparam/tdoubleparamrelayproperty.cpp`、`toonz/sources/include/tdoubleparamrelayproperty.h` | 外部文件数值采样与参数转发属性 |
| 表达式 | `TExpression`、`TSyntax::Grammar`、`TSyntax::Parser`、`TSyntax::Tokenizer` | `toonz/sources/include/texpression.h`、`toonz/sources/include/tgrammar.h`、`toonz/sources/include/tparser.h`、`toonz/sources/include/ttokenizer.h`、`toonz/sources/common/expressions/texpression.cpp`、`tgrammar.cpp`、`tparser.cpp`、`ttokenizer.cpp` | 表达式文法、解析与计算器 |
| 单位 | `TUnit`、`TMeasure`、`TMeasureManager`、`TMeasuredValue` | `toonz/sources/include/tunit.h`、`toonz/sources/common/tunit/tunit.cpp` | 单位换算、主/当前/标准单位与度量注册 |
| 特效基类 | `TFx`、`TFxPort`、`TFxPortT<T>`、`TFxFactory`、`TFxAttributes` | `toonz/sources/include/tfx.h`、`toonz/sources/include/tfxattributes.h`、`toonz/sources/common/tfx/tfx.cpp`、`toonz/sources/tnzbase/tfxattributes.cpp` | 特效节点、端口、参数容器、工厂注册、观察者 |
| 可渲染特效 | `TRasterFx`、`TRasterFxP`、`TRasterFxPort`、`TRenderSettings` | `toonz/sources/include/trasterfx.h`、`toonz/sources/tnzbase/trasterfx.cpp` | `compute`/`doCompute`、`dryCompute`、`getBBox`、仿射处理 |
| 内置 FX 类型 | `TBaseRasterFx`、`TBaseZeraryFx`、`TZeraryFx`、`TZeraryColumnFx`、`TMacroFx`、`TExternFx` | `toonz/sources/include/tbasefx.h`、`toonz/sources/include/tzeraryfx.h`、`toonz/sources/include/tmacrofx.h`、`toonz/sources/include/texternfx.h`、`toonz/sources/common/tfx/zeraryFx.cpp`、`toonz/sources/common/tfx/tmacrofx.cpp`、`toonz/sources/tnzbase/texternfx.cpp` | 二元/一元/零元/宏/外部程序 FX 基类与内置实现 |
| 渲染器 | `TRenderer`、`TRendererImp`、`TRenderPort`、`TFxPair` | `toonz/sources/include/trenderer.h`、`toonz/sources/common/tfx/trenderer.cpp`、`toonz/sources/common/tfx/trendererP.h` | 渲染门面、异步启动、聚类、取消、端口回调 |
| 渲染资源管理 | `TRenderResourceManager`、`TRenderResourceManagerGenerator` | `toonz/sources/include/trenderresourcemanager.h`、`toonz/sources/common/tfx/trenderresourcemanager.cpp` | 渲染生命周期钩子与资源管理器生成 |
| FX 缓存管理 | `TFxCacheManager`、`TCacheResource`、`TCacheResourcePool`、`TPredictiveCacheManager`、`TPassiveCacheManager` | `toonz/sources/include/tfxcachemanager.h`、`toonz/sources/include/tcacheresource.h`、`toonz/sources/include/tcacheresourcepool.h`、`toonz/sources/include/tpredictivecachemanager.h`、`toonz/sources/include/tpassivecachemanager.h`、`toonz/sources/common/tfx/tfxcachemanager.cpp`、`tcacheresource.cpp`、`tcacheresourcepool.cpp`、`tpredictivecachemanager.cpp`、`tpassivecachemanager.cpp` | 瓦片缓存资源、预测预计算与被动存储策略 |
| 瓦片 | `TTile` | `toonz/sources/include/ttile.h`、`toonz/sources/common/trop/trop.cpp` | 以 `TImageCache` 的 ID 保存光栅、支持子矩形提取 |
| 笔画变形 | `ToonzExt::StrokeDeformation`、`StrokeDeformationImpl`、`DeformationSelector`、`StrokeParametricDeformer`、`Potential` | `toonz/sources/include/ext/StrokeDeformation.h`、`StrokeDeformationImpl.h`、`Potential.h`、`StrokeParametricDeformer.h`、`toonz/sources/tnzext/DeformationSelector.h`、`StrokeDeformation.cpp`、`StrokeDeformationImpl.cpp`、`DeformationSelector.cpp`、`StrokeParametricDeformer.cpp`、`Potential.cpp` | 笔画交互变形框架、选择器、势函数与参数化变形 |
| 变形实现 | `SmoothDeformation`、`CornerDeformation`、`StraightCornerDeformation`、`LinearPotential`、`SquarePotential`、`NotSymmetricBezierPotential`、`NotSymmetricExpPotential`、`Designer`、`OverallDesigner`、`Selector` | `toonz/sources/include/ext/SmoothDeformation.h`、`CornerDeformation.h`、`StraightCornerDeformation.h`、`LinearPotential.h`、`SquarePotential.h`、`NotSymmetricBezierPotential.h`、`NotSymmetricExpPotential.h`、`Designer.h`、`OverallDesigner.h`、`Selector.h`、`toonz/sources/tnzext/SmoothDeformation.cpp`、`CornerDeformation.cpp`、`StraightCornerDeformation.cpp`、`Selector.cpp` | 具体变形器、势函数、绘制访问者与选择器 |
| 网格构建与纹理 | `buildMesh`、`MeshBuilderOptions`、`MeshTexturizer`、`TTexturesStorage` | `toonz/sources/include/ext/meshbuilder.h`、`meshtexturizer.h`、`ttexturesstorage.h`、`toonz/sources/tnzext/meshbuilder.cpp`、`meshtexturizer.cpp`、`meshutils.cpp`、`ttexturesstorage.cpp` | 从光栅生成网格、纹理分块绑定与纹理缓存 |
| 塑料变形 | `PlasticDeformer`、`PlasticDeformerStorage`、`PlasticHandle`、`PlasticSkeleton`、`PlasticSkeletonDeformation`、`PlasticVisualSettings` | `toonz/sources/include/ext/plasticdeformer.h`、`plasticdeformerstorage.h`、`plastichandle.h`、`plasticskeleton.h`、`plasticskeletondeformation.h`、`plasticvisualsettings.h`、`toonz/sources/tnzext/plasticdeformer.cpp`、`plasticdeformerstorage.cpp`、`plastichandle.cpp`、`plasticskeleton.cpp`、`plasticskeletondeformation.cpp` | ARAP 网格变形、骨骼变形缓存、控制点与动画关键帧 |
| 线性代数 | `tlin::matrix`、`tlin::spmat`、`tlin::vector`、`tlin::factorize`、`tlin::solve` | `toonz/sources/include/tlin/tlin.h`、`tlin_matrix.h`、`tlin_sparsemat.h`、`tlin_vector.h`、`tlin_basicops.h`、`tlin_superlu_wrap.h`、`tlin_cblas_wrap.h`、`toonz/sources/tnzext/tlin/tlin_cblas_wrap.cpp`、`tlin_superlu_wrap.cpp` | 稠密/稀疏矩阵、CBLAS 与 SuperLU 求解封装 |

---

## 6. 二次开发指南与扩展点

### 6.1 如何新增像素/光栅操作

以在 `TRop` 中新增一个支持多像素类型的操作为例，推荐流程如下：

1. **声明公共接口**：在 `toonz/sources/include/trop.h` 中新增 `DVAPI` 函数；如果仅针对 CM32 或边框/网格，可分别放入 `toonz/sources/include/tropcm.h` 或 `toonz/sources/include/trop_borders.h`。保持命名空间 `TRop` 与现有风格一致。
2. **实现源文件**：在 `toonz/sources/common/trop/` 新建 `.cpp`（例如 `toonz/sources/common/trop/tmyop.cpp`），并加入 `toonz/sources/tnzcore/CMakeLists.txt` 的 `SOURCES` 列表。不要忘记 `toonz/sources/common/trop/` 没有独立 CMake。
3. **像素类型分发模式**：
   - 使用 `TRaster32P r32 = ras;`、`TRaster64P r64 = ras;`、`TRasterFP rf = ras;`、`TRasterGR8P gr8 = ras;`、`TRasterGR16P gr16 = ras;`、`TRasterCM32P cm = ras;` 进行运行时类型探测（`TRasterPT<T>` 构造内部通过 `dynamic_cast` 完成）。
   - 将核心循环写成模板函数，例如 `template <class T> void doMyOp(TRasterPT<T> dst, TRasterPT<T> src, ...)`，在函数内使用 `T*` 像素类型进行运算。
   - 参考 `toonz/sources/common/trop/toperators.cpp` 的 `FOR_EACH_PIXEL_*` 宏模式与 `toonz/sources/common/trop/tconvert.cpp` 的 `do_convert` 重载模式；不支持的像素类型抛出 `TRopException("... unsupported pixel type")`。
4. **访问像素**：优先使用 `pixels(y)` 获取行首指针，按 `getWrap()` 推进；或对每行用 `getRawData()` 加行步长 `getWrap() * getPixelSize()`。处理开始/结束对涉及的光栅调用 `lock()` / `unlock()`（尤其在 `TBigMemoryManager` 启用时），不要假设 `getLx() == getWrap()`。若输入/输出可能是子光栅（`extract` 共享缓冲区），避免原地写共享数据，先 `clone()` 或 `detach()`。
5. **CM32 专用算子**：在 `tropcm.cpp` 风格中增加 `TRasterCM32P` 重载，结合 `TPalette` 解析 ink/paint/tone；不要直接把 `TPixelCM32` 当 `TPixel32` 做 RGBA 运算。
6. **边框/网格**：若操作需要沿图像边界遍历，可复用 `toonz/sources/include/trop_borders.h` 的 `TRop::borders::BordersReader`、`ImageMeshesReaderT<Pixel>` 与 `RasterEdgeIterator` 模板，而不是自己按像素扫描。

### 6.2 如何扩展自定义参数类型

1. **基类选择**：
   - 标量非动画参数：继承 `TNotAnimatableParam<T>`（`toonz/sources/include/tnotanimatableparam.h`），重写 `clone()`、`copy()`、`getValueAlias()` 并按需补充 `loadData` / `saveData`；`setValue` 会通知 typed observer 与通用 `TParamObserver`。
   - 自定义动画参数：继承 `TParam`（`toonz/sources/include/tparam.h`）。注意 **`TDoubleParam` 在源码中声明为 `final`，不能直接继承**；`TPointParam`、`TPixelParam`、`TRangeParam`、`TSpectrumParam`、`TToneCurveParam` 也都是 `final`。需要数值动画时，应在自定义 `TParam` 内部**组合**一个或多个 `TDoubleParamP` / `TPixelParamP`，在 `getValue` 中委托求值；多轴复合参数可继承 `TParamSet`。
   - 若派生自 `TParamSet`，通过 `addParam(child, "name")` 注册子参数；由于 `TParamSetImp::onChange` 当前为空实现，若需要向外通知，请在自定义类中重写 `addObserver` / `removeObserver` / 子变更转发逻辑，或直接向子参数注册观察者。
2. **实现必要虚函数**：
   - `clone()` 返回新的克隆对象；`copy(TParam* src)` 做深拷贝并 `dynamic_cast` 校验源类型（失败抛 `TException`）。
   - `getValueAlias(frame, precision)` 返回值字符串；`isAnimatable()` 返回 true/false；关键帧相关接口至少实现 `isKeyframe`、`deleteKeyframe`、`clearKeyframes`、`assignKeyframe`、`getKeyframes`、`hasKeyframes`、`getNextKeyframe`、`getPrevKeyframe`、`keyframeIndexToFrame`（非动画参数可返回空/0/-1）。
   - `addObserver` / `removeObserver` 保存在 `std::set<TParamObserver*>` 并在值变化时调用 `onChange`。
   - 需要 UI 时，可配合 `TFx::getParamUIs(TParamUIConcept*&, int&)` 与 `TParamUIConcept`（`toonz/sources/include/tparamuiconcept.h`，概念如 `RADIUS`、`WIDTH`、`ANGLE`、`POINT`、`VECTOR`、`SIZE`、`RECT`、`QUAD` 等）描述编辑器类型。
3. **持久化与工厂注册**：
   - `TPersist` 子类需实现 `loadData(TIStream&)` 与 `saveData(TOStream&)`（`toonz/sources/include/tpersist.h`）。
   - 在类声明内加入宏 `PERSIST_DECLARATION(YourParam)`；在实现 `.cpp` 中加入 `PERSIST_IDENTIFIER(YourParam, "yourParam")`。宏会实例化 `TPersistDeclarationT<YourParam>`，并在静态初始化期向 `TPersistFactory` 注册 ID。
   - `TIStream::operator>>(TPersist*&)` 按当前 XML 标签名调用 `TPersistFactory::create(tagName)`，再调用 `loadData`；`TOStream::operator<<(TPersist*)` 写入 `<tag id='id'>` 并调用 `saveData`。读写时必须严格匹配 `openChild` / `closeChild` 或 `matchTag` / `matchEndTag`，解析失败应抛出 `TException`。参考 `TDoubleParam::loadData` / `saveData`（`toonz/sources/common/tparam/tdoubleparam.cpp`）与 `TDoubleKeyframe::saveData` / `loadData`（`toonz/sources/common/tparam/tdoublekeyframe.cpp`）。
   - 若希望流标签与默认 ID 不同，可像 `TDoubleParam` 一样重写 `getStreamTag()`。
4. **绑定到 FX**：
   - 在自定义 FX 构造函数中使用 `bindParam(this, "paramName", m_param, hidden, obsolete)`（`toonz/sources/include/tfxparam.h`）。该模板创建 `TParamVarT<T>` 加入 `fx->getParams()` 容器，并调用 `var->addObserver(fx)`，使参数变更经 `TFx::onChange` 进入 `TFxParamChange` / `TFxObserver` 链路。
   - 插件宿主场景（成员变量不直接暴露）使用 `bindPluginParam(this, "paramName", m_pluginParam)`，其内部使用 `TParamVarT<T>(name, nullptr, var, ...)` 的 `m_pluginVar` 分支。
   - 若需要参数 UI 提示或范围，可在构造中调用 `TDoubleParam::setValueRange`、`setUISliderRange`、`setUIChoices`；参数克隆与 FX 克隆（`TFx::clone` 使用 `TFx::create(getFxType())` 并 `getParams()->copy`）依赖 `clone()` / `copy()` 正确实现。

### 6.3 如何正确使用 `TImageCache` 与 `TThread::Executor`

**`TImageCache` 使用规范**：
- 使用 `TImageCache::instance()->getUniqueId()` 分配唯一 ID；图像与 ID 的绑定通过 `add(id, TImageP, overwrite)`；取回使用 `get(id, toBeModified)`；不再需要时用 `remove(id)`，避免 ID 泄漏导致缓存常驻。`TTile` 在 `toonz/sources/common/trop/trop.cpp` 中就是标准示例：构造时 `getUniqueId()` + `add()`，析构时 `remove()`。
- 需要修改取出的图像时传 `toBeModified=true`，它会让缓存标记 `m_modified` 并丢弃对应压缩副本；只读访问尽量传 `toBeModified=false`，以保留压缩缓存的可能性。注意 `TTile::getRaster()` 内部以 `get(id, true)` 读取。
- 缓存压缩只对 `TRasterImage` 与 `TToonzImage` 生效；`TVectorImage`、`TMeshImage`、`TMetaImage` 等 `m_cantCompress = true`，且 `UncompressedOnMemoryCacheItem::getSize()` 对它们返回 0，因此不要依赖 `getMemUsage()` 统计矢量/网格图像体积。`getMemUsage()` 实现直接累加 `CacheItem::getSize()` 的字节数（尽管头文件注释写 KB，排障时按字节理解）；`getDiskUsage()` 当前实现固定返回 0。
- 多线程环境下缓存内部用 `m_mutex` 保护映射表；但 `setEnabled()` 是**线程局部**的（`QThreadStorage`）。若某线程调用 `setEnabled(false)`，该线程的 `add()` 会被静默忽略（例如 `toonzqt/icongenerator.cpp` 在图标生成线程临时关闭缓存），不要在该线程中期待缓存命中。工作线程通常保持默认启用即可。
- 启用 `TBigMemoryManager` 后，通过 `TTile` 或 `TRasterImage` 取得的 `TRasterP` 访问 `getRawData()` / `pixels()` 前要 `lock()`，访问结束后 `unlock()`；不要在 `unlock()` 之后继续使用裸指针。`TImageCache` 的 `compressAndMalloc` 与 `TBigMemoryManager::remap` 会移动缓冲区，这是所有裸指针失效风险的根源。
- 使用磁盘交换前必须调用 `TImageCache::instance()->setRootDir(cacheDir)`；`TImageCache::clearSceneImages()` 依赖 `$:` 前缀区分场景外缓存；`remap(dstId, srcId)` 可转移缓存关联，适合关卡帧替换或缓存重命名。

**`TThread::Executor` 使用规范**：
- 在程序启动且 `QCoreApplication` / `QApplication` 已构造后，由主线程调用一次 `TThread::init()`（`toonz/sources/toonz/main.cpp` 中调用）；退出时在事件循环仍可运行时调用 `TThread::shutdown()` / `TThread::Executor::shutdown()`。
- 每个组件持有一个 `Executor` 对象（通常作为成员），按需设置 `setMaxActiveTasks(n)`（限制并发任务数）或 `setMaxActiveLoad(load)`（限制总负载，100 约等于一核）。渲染器 `TRendererImp` 通过 `m_executor.setMaxActiveTasks(nThreads)` 配置线程数，是完整参考实现。
- 自定义任务继承 `TThread::Runnable`，实现 `run()`；根据需要重写 `taskLoad()`（例如设为 100 表示占满一核）、`schedulingPriority()`、`runningPriority()`。`addTask(task)` 接收 `RunnableP` 智能指针，任务引用计数由 Executor 队列/Worker 持有。
- 信号与槽：`started`、`finished`、`exception`、`canceled`、`terminated`；由于内置信号在互斥状态下发出，**不要使用 `Qt::BlockingQueuedConnection`**，也不要在工作线程中直接阻塞调用 `Executor` 的槽/API。需要跨线程更新 UI 时，使用队列连接（默认 `AutoConnection` 且接收者位于主线程即可）。
- 取消：`removeTask()` 仅对排队任务生效，对正在执行的任务仅发出 `canceled` 信号；`cancelAll()` 同样只是发出 `canceled` 并清空排队任务。任务体内部必须自行轮询取消标志并尽快返回（例如 `RenderTask::run` 每帧检查 `hasReached`/`hasToDie`，FX 检查 `TRenderSettings::m_isCanceled`）。
- 资源释放：`RenderTask::onFinished` 展示了推荐模式——耗时/分配资源（光栅瓦片）在主线程的 `onFinished` 中统一释放，避免工作线程与接收线程/端口回调竞争。不要在 `run()` 中直接操作 Qt GUI 元素；若必须使用 OpenGL 离屏上下文，应由主线程预先创建 `QOffscreenSurface` 并传给任务（如 `TRenderSettings::m_offScreenSurface` 的处理）。

### 6.4 如何扩展 `tnzext` 变形算法与利用 `TTextureMesh`

**扩展笔画变形算法**：
1. 选择扩展层级：
   - 若实现新的“上下文判定/选择”策略，继承 `ToonzExt::StrokeDeformationImpl`（`toonz/sources/include/ext/StrokeDeformationImpl.h`），实现纯虚函数 `check_(const ContextStatus*)`、`findExtremes_(const ContextStatus*, Interval&)`、`findActionLength()`，并按需重写 `activate_impl`、`update_impl`、`deactivate_impl`、`draw`。基类已提供 `StrokeParametricDeformer`、`getTransformedStroke()`、`getExtremes()`、`setPotential()` 等支撑。
   - 若实现新的位移/梯度数学模型，继承 `ToonzExt::Potential`（`toonz/sources/include/ext/Potential.h`），实现受保护的 `value_(double w)`、`setParameters_(const TStroke*, double w, double actionLength)` 以及 `clone()`；可参考 `SquarePotential`、`LinearPotential`、`NotSymmetricBezierPotential`、`NotSymmetricExpPotential`。也可继承 `TStrokeDeformation`（`toonz/sources/include/tstrokedeformations.h`）实现新的底层笔画变形器（如 `StrokeParametricDeformer`）。
2. 注册与选择：
   - 使用 `toonz/sources/tnzext/DeformationSelector.h` 的 `REGISTER(YourDeformation, priority)` 宏（在 `.cpp` 文件作用域展开静态对象完成注册）；`DeformationSelector::getDeformation(const ContextStatus*)` 会优先匹配 `getShortcutKey() == status->key_event_` 的变形器，否则选择 `check(status)` 为真且优先级最高的候选，若都无则返回默认的首个注册项（`SmoothDeformation` 优先级 1，`CornerDeformation` 优先级 2，`StraightCornerDeformation` 优先级 3）。
   - `ContextStatus` 携带 `stroke2change_`、`w_`、`lengthOfAction_`、`deformerSensitivity_`、`pixelSize_`、`cornerSize_`、`key_event_`、`deformer_`、`isManual_`；在 `check_` 中应检查这些上下文并保持状态机语义。
3. 构建接入：把新增 `.cpp` 加入 `toonz/sources/tnzext/CMakeLists.txt` 的 `SOURCES`。注意 `toonz/sources/tnzext/` 中存在若干未纳入当前 `SOURCES` 的遗留文件（如 `CompositeStatus.cpp`、`DraggerStatus.cpp`、`InterfaceStatus.cpp`、`Readme.cpp`、`SelfLoopDeformation.cpp`、`StrokeDeformationAdapter.cpp`、`StrokeStatus.cpp`），复用前应确认其是否真正参与构建，必要时补充到 `CMakeLists.txt` 与 `HEADERS`。
4. 绘制与交互：`StrokeDeformation::draw(Designer*)` 通过访问者模式将绘制委托给 `Designer` 的具体重载（`draw(SmoothDeformation*)`、`draw(CornerDeformation*)`、`draw(StraightCornerDeformation*)`、`draw(StrokeDeformation*)`、`draw(Selector*)`）；`OverallDesigner` 是默认实现。若新增变形器类型需要专属绘制，可扩展 `Designer` / `OverallDesigner`。

**使用 `TTextureMesh` 与塑料网格变形**：
1. **网格获取**：`TMeshImage` 持有 `std::vector<TTextureMeshP> meshes()`；可由 `buildMesh(const TRasterP&, const MeshBuilderOptions&)`（`toonz/sources/include/ext/meshbuilder.h`、`toonz/sources/tnzext/meshbuilder.cpp`）从光栅透明边界生成。`MeshBuilderOptions` 可控制边距 `m_margin`、目标边长 `m_targetEdgeLength`、目标最大顶点数 `m_targetMaxVerticesCount` 以及透明色 `m_transparentColor`；构建流程包含二值化、边框提取、轮廓族构建、三角化（`tcg::gluTriangulate`）与网格细分（`tcg::refineMesh`）。生成结果坐标为原光栅坐标系（左下角原点、像素单位），DPI 需要手动设置。
2. **网格编辑与刚性**：`TTextureMesh` 继承 `tcg::TriMesh<TTextureVertex, tcg::Edge, tcg::FaceN<3>>`，顶点带 `RigidPoint::rigidity`。若通过 `tcg::Mesh` API 修改拓扑后需要持久化，`TTextureMesh::saveData` 会检测 `tcg::list` 节点数与 `size()` 是否一致，必要时保存压缩副本；加载由 `loadData` 重建 `V/E/F` 与可选 `rigidities`。
3. **直接变形**：
   - 初始化：`PlasticDeformer::initialize(const TTextureMeshP& mesh)` 记录网格并预计算 Stage 1/2/3 所需的结构（稀疏矩阵结构、面局部系统等）。
   - 编译：`compile(const std::vector<PlasticHandle>& handles, int* faceHints)`；内部构造拉格朗日约束系统，使用 `tlin::spmat`、`tlin::traduceS`、`tlin::factorize`（SuperLU）分解；当约束退化或编译失败时返回 `false`（`compiled()` 查询），例如多于 3 个控制点落在同一网格面的情形在文档中被说明为可能失败。
   - 变形：`deform(const TPointD* dstHandlePos, double* dstVerticesCoords)`；若未编译或无手柄则直接拷贝原顶点。算法分三步：Step 1 在控制点约束下求解最小二乘变形（含 Lagrange 乘子）；Step 2 对每个三角面拟合局部三角形并叠加刚性/重心缩放；Step 3 以图拉普拉斯矩阵 `m_H` 与约束系统 `m_invK` 重建顶点坐标。该流程对应 Igarashi-Moscovich-Hughes 的 As-Rigid-As-Possible 形状变形思想（见 `toonz/sources/tnzext/plasticdeformer.cpp` 文件头注释）。
   - 释放：不需要继续 `deform()` 但仍需保留编译数据时，可调用 `releaseInitializedData()` 释放初始化阶段不再需要的数据；注意之后若需重新 `compile()` 必须先再次 `initialize()`。
4. **高层封装**：直接使用 `PlasticDeformer` 适合单次/自定义流程；交互式与渲染场景优先使用 `PlasticDeformerStorage::instance()->process(...)`（按 `(frame, meshImage, deformation, skeletonId, affine)` 缓存 `PlasticDeformerDataGroup`，支持 `DataType` 位标志 `HANDLES`、`SO`、`MESH`、`ALL`）或 `processOnce(...)`（不缓存，返回所有权归调用者的数据组）。当网格、骨骼或变形数据变更时，必须调用对应的 `invalidateMeshImage`、`invalidateSkeleton`、`invalidateDeformation` 或 `releaseMeshData` / `releaseSkeletonData` / `releaseDeformationData`；`TTextureMesh` 与 `PlasticSkeletonDeformation` 的声明周期需长于缓存使用期，否则 `PlasticDeformerStorage` 不跟踪生命周期会导致泄漏/失效。
5. **骨骼与关键帧**：`PlasticSkeleton` 以 `tcg::Mesh<PlasticSkeletonVertex, tcg::Edge, tcg::FaceN<3>>` 存骨骼拓扑，`PlasticSkeletonVertex` 带名称、父节点、角度范围与 `m_interpolate`，并可通过 `operator PlasticHandle()` 转为变形手柄；`PlasticSkeletonDeformation` 以 `boost::bimap` 关联骨骼 ID 与 `PlasticSkeletonP`，每个骨骼顶点的 `PlasticSkeletonVertexDeformation` 使用 `TDoubleParamP` 数组保存位置/角度等关键帧，并提供 `getKeyframeAt` / `setKeyframe` / `deleteKeyframe`、`storeDeformedSkeleton`、`updatePosition`、`updateAngle`。`skeletonIdsParam()` 返回按帧选择骨骼的 `TDoubleParamP`。
6. **纹理渲染**：若自定义网格渲染，需要通过 `MeshTexturizer` 把 `TRaster32P` 绑定为 OpenGL 纹理：`bindTexture(ras, geometry, premultiplyMode)` 返回纹理 ID，内部按最大纹理尺寸切块并加 copied/transparent 边距，生成 `TextureData`（含 `m_tileDatas` 的 `GLuint m_textureId` 与瓦片世界几何）；`rebindTexture` 可在纹理尺寸/几何不变时复用已编译网格数据；`unbindTexture` 析构纹理。`TTexturesStorage` 更进一步按纹理 ID 使用 `QCache` 缓存 `DrawableTextureDataP`，并实现 `TGLDisplayListsManager::Observer` 在显示列表空间销毁时清理纹理；渲染线程中访问 `MeshTexturizer` 需注意其文档声明实例线程安全，但 OpenGL 上下文和显示列表空间由 `TGLDisplayListsManager` 协调，且应优先使用 `TTexturesStorage::loadTexture` / `getTextureData` 统一管理。

### 6.5 常见工程坑点与排查清单

| 坑点 | 正确做法 / 说明 |
|---|---|
| **`TSmartPointerT` 构造与循环引用** | 从原始指针构造智能指针会增加引用计数，切勿对同一裸指针重复包装或手动 `delete`；`TSmartObject` 析构断言引用计数为 0。`TSmartPointerT` 是强引用，若对象 A 持有 B 的智能指针且 B 反向持有 A 的智能指针会循环泄漏；`TFxPortT<T>::m_fx` 的 `addRef()`/`release()` 与 FX 输出连接集合是典型需要成对维护的强引用点，`TPalette` 在 `TImage` 中也以原始指针 + 手动计数方式持有。 |
| **`TRaster::getRawData()` 与 `getWrap()` 步长误用** | 行步长是 `getWrap() * getPixelSize()`，不是 `getLx() * getPixelSize()`；`getRawData(x, y)` 与 `pixels(y)` 已按 `m_wrap` 计算。遍历子光栅（`extract` 产物）时仍使用其 `getWrap()`（继承自父光栅），不要假设紧凑；只有确认 `getLx() == getWrap()` 时才可整块 `memcpy`。 |
| **子光栅共享与写时复制** | `extract()` 零拷贝共享父缓冲区，修改前若引用计数大于 1 或父光栅仍被使用，应先 `clone()` / `detach()`；`TRasterT<T>::extract` 返回的 `TRasterP` 可能为空（矩形不相交时），使用前判空。 |
| **未配对 `lock()` / `unlock()`** | `TBigMemoryManager` 启用时 `remap` 会移动未锁定块；访问 `getRawData()` / `pixels()` 前 `lock()`、之后 `unlock()`，并确保所有异常路径也能解锁；`TRaster::~TRaster()` 的 `releaseRaster` 会 `assert(m_lockCount == 0)`。`lock()` 仅在 big memory manager 激活时生效，但不能因此省略调用，否则同一代码在启用优化内存的配置下会悬空。 |
| **`TBigMemoryManager` 未初始化/初始化失败** | 仅当 `Preferences::isRasterOptimizedMemory()` 为真且 `TBigMemoryManager::init()` 成功时才走大块内存池；未启用时 `TRaster` 回退 `calloc`，`TBigMemoryManager::lock/unlock` 方法本身在 .cpp 中已被注释（仅为历史声明），不要调用它们，应使用 `TRaster::lock()/unlock()`。`init` 会把请求大小上限钳制到约 1.8GB，且要求连续虚拟地址空间。 |
| **CM32 位域操作** | `TPixelCM32` 的 ink/paint 各 12 位、tone 8 位，通过 `getInk()` / `getPaint()` / `getTone()` 与 `setInk()` / `setPaint()` / `setTone()` 读写，避免直接移位破坏其他位域或超出 4095/255 范围；`TPixelCM32()` 默认值是 `m_value = 255` 而非 0；ink/paint 是调色板样式索引而非颜色值，渲染/转换必须结合 `TPalette`。 |
| **LZ4 缓存压缩要求输入紧凑** | `TRasterCodecLz4::doCompress` 断言 `getLx() == getWrap()`；直接对 `extract()` 得到的非紧凑子光栅调用压缩会触发断言。需要缓存压缩的图像应保证主光栅紧凑，或先 `clone()` 为整幅光栅。 |
| **`TImageCache` ID 与线程局部开关** | 忘记 `remove(id)` 会让图像常驻缓存；`setEnabled(false)` 只对当前线程生效，且会导致该线程 `add()` 静默失败；`get(id, true)` 会移除压缩副本并标记修改，只读查询尽量用 `false`；`getMemUsage()` 的实现按字节而非注释中的 KB 累加，且无法统计矢量/网格图像实际内存。 |
| **渲染线程与主线程 UI 同步** | `TRenderer::startRendering` 通过 `TRendererStartInvoker` 排队到主线程启动，返回 `renderId` 不代表渲染完成；`TRenderPort` 回调与 `RenderTask` 的 `finished` 信号需按 Qt 队列连接语义理解，UI 更新只能在主线程；不要在渲染线程直接操作 Qt Widgets 或阻塞等待主线程。`TRenderSettings::m_isCanceled` 指向渲染实例内部状态，渲染期间必须保持有效。`TRenderer` 对象可销毁或拷贝而内部 `TRendererImp` 仍继续渲染（引用计数保持）。 |
| **`TThread::Executor` 取消语义与死锁** | `removeTask` / `cancelAll` 不会强制中断正在 `run()` 的任务，只发 `canceled` 信号；任务必须轮询取消条件。禁止阻塞连接（`BlockingQueuedConnection`）或从工作线程直接同步调用 Executor API（源码头文件警告会死锁）；`TThread::init()` 必须在带事件循环的主线程调用，`shutdown()` 在退出阶段调用。 |
| **`TParam` 观察者与 `TParamSet` 转发** | `TParamSetImp::onChange` 为空实现且 `beginParameterChange`/`endParameterChange` 的通知逻辑已注释；不要把 `TParamSet`（及组合其上的 `TPointParam`/`TPixelParam`）当作自动转发子参数变更的容器。需要观察复合参数变化时，直接观察子参数或自行实现转发；销毁观察者前务必 `removeObserver`。 |
| **`TPersist` / `TFx` 工厂宏注册** | `PERSIST_DECLARATION(T)` 必须配合实现文件中的 `PERSIST_IDENTIFIER(T, "tag")`；FX 使用 `FX_DECLARATION(T)` 配合 `FX_IDENTIFIER(T, "fxId")`（或 `FX_IDENTIFIER_IS_HIDDEN`）；`stdfx` 插件使用 `FX_PLUGIN_DECLARATION` / `FX_PLUGIN_IDENTIFIER`（会加 `STD_` 前缀）。宏依赖静态初始化注册到 `TPersistFactory` / `TFxFactory`，若目标库未被链接/加载，`TFx::create` 会找不到类型；重复 ID 在工厂 map 中会静默覆盖。`TFx::clone` 依赖 `getFxType()` 与工厂创建新对象，克隆前必须确保注册生效。 |
| **`TDoubleParam` / `TParam` 继承限制** | `TDoubleParam`、`TPointParam`、`TPixelParam`、`TRangeParam`、`TSpectrumParam`、`TToneCurveParam`、`TRasterImage`、`TToonzImage`、`TVectorImage`、`TMeshImage`、`TPalette` 等在源码中带 `final`；扩展时应组合而非继承。`TDoubleParam::loadData` 和旧版 `type/default/k/expr/file` 格式兼容逻辑复杂，自定义参数若复用旧数据必须完整处理未知标签与结束标签。 |
| **调色板与线程锁** | `TPalette` 内部含 `QMutex m_mutex`（构造为递归锁），多线程访问/修改样式时应通过 `mutex()` 加 `QMutexLocker`；`TPalette::setFrame` 会在锁内修改样式对象，渲染线程持有原始 `TColorStyle*` 时应注意调色板动画更新可能带来的并发读写；样式索引 0/1 具有透明/墨色保留语义。 |
| **`tnzext` 未编译遗留源文件** | `toonz/sources/tnzext/CMakeLists.txt` 的 `SOURCES` 未包含 `CompositeStatus.cpp`、`DraggerStatus.cpp`、`InterfaceStatus.cpp`、`Readme.cpp`、`SelfLoopDeformation.cpp`、`StrokeDeformationAdapter.cpp`、`StrokeStatus.cpp` 等文件；如果计划复用其中的类或宏注册，必须先确认并更新 `CMakeLists.txt`，否则会出现符号未链接或变形器未注册。 |
