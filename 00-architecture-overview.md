# 00 - OpenToonz 全局架构总览与构建依赖拓扑

> **基线版本**：官方仓库 `opentoonz/opentoonz` `master` / `nightly`（Commit `376c65e`）  
> **代码规模**：`toonz/sources/` 下共 **2,282 个** C/C++/Objective-C++ 源文件，合计 **905,516 行**代码  
> **文档范围**：串联 `01`～`06` 六大核心子系统、`07`～`09`/`12`～`14` 核心算法专题、`10`～`11` 专属文件格式规范与 `tools/pyopentoonz` 工具库，提供全局分层架构、精确 CMake 依赖 DAG、跨子系统端到端数据流与二次开发决策矩阵。

---

## 1. 系统定位与代码规模分布

OpenToonz 是一套基于 **C++ / Qt 5 / OpenGL** 构建的工业级 2D 动画制作与合成软件（源自 Studio Ghibli 定制版的 Toonz）。其架构以**严格单向的分层动态库 DAG** 为骨架，将底层图形与内存基座、动画领域模型、FX 特效与媒体编解码插件、交互工具、可复用 Qt 控件库以及独立渲染进程清晰解耦。

### 1.1 各源码目录规模统计（实测自 `toonz/sources/`）

| 架构层级 | 源码目录 | CMake 目标 | 源文件数 | 代码行数 (LOC) | 占比 | 对应详细文档 |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| **L1 基础内核与图形基座** | `common/` | 编入 `tnzcore` / `tnzbase` | 224 | 121,610 | 13.4% | [01-foundation-core.md](01-foundation-core.md) |
| **L1 基础内核与图形基座** | `include/` | 公共头文件（无独立目标） | 616 | 109,624 | 12.1% | [01-foundation-core.md](01-foundation-core.md) |
| **L1 基础内核与图形基座** | `tnzbase/` | `tnzbase` (SHARED) | 19 | 5,600 | 0.6% | [01-foundation-core.md](01-foundation-core.md) |
| **L1 基础内核与图形基座** | `tnzext/` | `tnzext` (SHARED) | 37 | 10,610 | 1.2% | [01-foundation-core.md](01-foundation-core.md) |
| **L2 场景与动画领域引擎** | `toonzlib/` | `toonzlib` (SHARED) | 193 | 89,694 | 9.9% | [02-scene-and-animation-engine.md](02-scene-and-animation-engine.md) |
| **L3 特效与媒体 I/O 层** | `stdfx/` | `tnzstdfx` (SHARED) | 321 | 85,056 | 9.4% | [03-fx-and-media-io.md](03-fx-and-media-io.md) |
| **L3 特效与媒体 I/O 层** | `image/` | `image` (SHARED) | 100 | 44,434 | 4.9% | [03-fx-and-media-io.md](03-fx-and-media-io.md) |
| **L3 特效与媒体 I/O 层** | `colorfx/` | `colorfx` (SHARED) | 13 | 12,389 | 1.4% | [03-fx-and-media-io.md](03-fx-and-media-io.md) |
| **L3 特效与媒体 I/O 层** | `sound/` | `sound` (SHARED) | 13 | 1,523 | 0.2% | [03-fx-and-media-io.md](03-fx-and-media-io.md) |
| **L4 控件库与交互工具层** | `tnztools/` | `tnztools` (SHARED) | 123 | 83,798 | 9.3% | [04-interactive-tools.md](04-interactive-tools.md) |
| **L4 控件库与交互工具层** | `toonzqt/` | `toonzqt` (SHARED) | 119 | 81,582 | 9.0% | [05-ui-and-application-shell.md](05-ui-and-application-shell.md) |
| **L4 平台事件过滤（macOS）** | `mousedragfilter/` | `mousedragfilter` (macOS) | 2 | 67 | <0.1% | [04-interactive-tools.md](04-interactive-tools.md) |
| **L5 主应用程序壳** | `toonz/` | `OpenToonz` (EXE) | 406 | 220,774 | 24.4% | [05-ui-and-application-shell.md](05-ui-and-application-shell.md) |
| **L5 定格动画子模块** | `stopmotion/` | 直接编入 `OpenToonz` (x64) | 14 | 9,631 | 1.1% | [05-ui-and-application-shell.md](05-ui-and-application-shell.md) |
| **L6 渲染农场与独立工具链** | `toonzfarm/` | `tfarm` / `tfarmcontroller` / `tfarmserver` | 68 | 23,414 | 2.6% | [06-render-farm-and-cli-tools.md](06-render-farm-and-cli-tools.md) |
| **L6 渲染农场与独立工具链** | `tcomposer/` | `tcomposer` (EXE) | 3 | 1,271 | 0.1% | [06-render-farm-and-cli-tools.md](06-render-farm-and-cli-tools.md) |
| **L6 渲染农场与独立工具链** | `tcleanupper/` | `tcleanup` (EXE) | 1 | 858 | 0.1% | [06-render-farm-and-cli-tools.md](06-render-farm-and-cli-tools.md) |
| **L6 渲染农场与独立工具链** | `tconverter/` | `tconverter` (EXE) | 1 | 594 | 0.1% | [06-render-farm-and-cli-tools.md](06-render-farm-and-cli-tools.md) |
| **L6 32 位遗留编解码桥接** | `t32bitsrv/` | `t32bitsrv` (32-bit Win/macOS) | 7 | 1,892 | 0.2% | [06-render-farm-and-cli-tools.md](06-render-farm-and-cli-tools.md) |
| **L6 系统缩略图扩展** | `toonzpreview/` | `toonzpreview.dll` (Win COM) | 2 | 1,095 | 0.1% | [06-render-farm-and-cli-tools.md](06-render-farm-and-cli-tools.md) |
| **总计** | **21 个目录** | **11 个核心库 + 9 个可执行/扩展目标** | **2,282** | **905,516** | **100%** | — |

---

## 2. 六层全局架构与精确 CMake 依赖拓扑

OpenToonz 的主构建入口位于 `toonz/sources/CMakeLists.txt`，各模块按照依赖从底向上的顺序通过 `add_subdirectory(...)` 组织，并借助 `_find_toonz_library(...)` 维持无环依赖（DAG）。

![OpenToonz 分层架构与精确 CMake 依赖拓扑](visuals/01_layered_architecture.svg)
*Sources: `toonz/sources/CMakeLists.txt`, `toonz/sources/*/CMakeLists.txt`, `toonz/sources/toonzfarm/*/CMakeLists.txt` (commit `376c65e`).*

```mermaid
flowchart TB
    subgraph L6["L6 · 独立渲染进程、渲染农场与系统扩展"]
        tcomposer["tcomposer (无头场景渲染器)"]
        tcleanup["tcleanup (批处理清稿器)"]
        tconverter["tconverter (格式转换器)"]
        farmctl["tfarmcontroller / tfarmserver"]
        t32["t32bitsrv (32位IPC桥)"]
        preview["toonzpreview (Win COM缩略图)"]
    end

    subgraph L5["L5 · 主应用程序壳"]
        OpenToonz["OpenToonz 主程序 (toonz + stopmotion)"]
    end

    subgraph L4["L4 · 交互工具与通用 Qt 控件层"]
        tnztools["tnztools (TTool 交互工具体系)"]
        toonzqt["toonzqt (通用 Qt 视图 + FX 插件宿主)"]
        mdf["mousedragfilter (macOS 事件过滤)"]
    end

    subgraph L3["L3 · 特效计算、媒体编解码与农场协议层"]
        stdfx["tnzstdfx (内置 Raster/Shader FX)"]
        colorfx["colorfx (TColorStyle 笔刷着色)"]
        image["image (TLV/PLI/PNG/FFmpeg I/O)"]
        sound["sound (WAV/FFmpeg 音频 I/O)"]
        tfarm["tfarm (TCP RPC 与任务模型)"]
    end

    subgraph L2["L2 · 动画场景与领域引擎层"]
        toonzlib["toonzlib (ToonzScene / TXsheet / Stage / FxDag / Handles)"]
    end

    subgraph L1["L1 · 基础内核、渲染基座与网格变形层"]
        tnzext["tnzext (SuperLU 塑料网格变形)"]
        tnzbase["tnzbase (TRenderer / TFx / TDoubleParam)"]
        tnzcore["tnzcore (TSmartObject / TRaster / TVectorImage / TImageCache / TUndo)"]
    end

    tnzbase --> tnzcore
    tnzext --> tnzbase
    tnzext --> tnzcore
    toonzlib --> tnzext
    toonzlib --> tnzbase
    toonzlib --> tnzcore

    colorfx --> tnzbase
    colorfx --> tnzcore
    stdfx --> toonzlib
    stdfx --> tnzbase
    sound --> toonzlib
    image --> toonzlib
    tfarm --> toonzlib
    tfarm --> tnzext

    toonzqt --> toonzlib
    toonzqt --> tnzext
    toonzqt --> sound
    tnztools --> toonzqt
    tnztools --> toonzlib
    tnztools --> tnzext

    OpenToonz --> tnztools
    OpenToonz --> toonzqt
    OpenToonz --> toonzlib
    OpenToonz --> stdfx
    OpenToonz --> colorfx
    OpenToonz --> image
    OpenToonz --> sound
    OpenToonz --> tfarm
    OpenToonz -. "仅 macOS" .-> mdf

    tcomposer --> toonzqt
    tcomposer --> toonzlib
    tcomposer --> stdfx
    tcomposer --> colorfx
    tcomposer --> image
    tcomposer --> sound
    tcomposer --> tfarm
    tcleanup --> image
    tcleanup --> tfarm
    tconverter --> image
    tconverter --> toonzlib
    farmctl --> tfarm
    t32 --> image
    t32 --> tnzcore
    preview --> toonzqt
    preview --> image
```

### 2.1 打破循环依赖的 4 个经典架构设计

在 90 万行规模的 C++ 工程中，OpenToonz 通过以下 4 种显式解耦模式保持了构建图的严格无环性：

1. **反向桥接接口（`TTool::Application` / `TToolViewer`）**：`tnztools` 不依赖 `toonz` 主程序；而是定义抽象接口 `TTool::Application`（`TApplication`）和顶层视口抽象类 `TToolViewer`（通过 `GLInvalidateRect()` / `GLInvalidateAll()` 驱动重绘），在运行时由 `toonz` 层的全局单例 `TApp` 与画布控件 `SceneViewer` 实现并注入。
2. **Handle 观察者总线（`toonzlib` -> `toonzqt` / `toonz`）**：领域模型层 `toonzlib` 定义了一组轻量级 `QObject` 句柄（`TSceneHandle`、`TXsheetHandle`、`TXshLevelHandle`、`TPaletteHandle`、`TObjectHandle`、`TFrameHandle`、`TFxHandle`），由 `TApp` 统一持有。模型与工具层只需调用 `notify*Changed()`，所有 UI 面板通过 Qt 信号槽懒连接（`showEvent`/`hideEvent`）完成同步，彻底消除模型层对 UI 类的反向引用。
3. **静态工厂与启动期集中注册**：`tnzcore` / `tnzbase` 仅持有抽象基类（`TFx`、`TColorStyle`、`TImageReader`、`TLevelReader`、`TSoundTrackReader`），具体实现分布在 `tnzstdfx`、`colorfx`、`image`、`sound` 中，在 `main.cpp` 启动阶段调用 `initImageIo()`、`initSoundIo()`、`initStdFx()`、`initColorFx()` 注入全局注册表。
4. **纯 C ABI 隔离外部插件**：外部 `.plugin` 特效模块（见仓库根目录 `plugins/`）完全不链接 `tnzcore` 或 `toonzlib`，仅通过 `toonz/sources/toonzqt/toonz_plugin.h`、`toonz_hostif.h`、`toonz_params.h` 定义的纯 C 函数表与 `toonzqt/pluginhost.cpp` 宿主交互。

---

## 3. 源码级核心发现与常见认知纠偏

通过 6 大子系统的源码实证，以下关键事实与社区二手资料中的常见误解有明显出入，二次开发前务必知晓：

| 常见误解 | 源码实证真相（Commit `376c65e`） | 证据来源 |
| :--- | :--- | :--- |
| 以为 `tnzcore/` 目录里有核心源码 | `tnzcore/` 目录下**只有 `CMakeLists.txt`**，实际源码全在 `toonz/sources/common/` 中，由 `tnzcore` 与 `tnzbase` 按需挑选编入。 | `01-foundation-core.md` |
| 以为 `Stage` 渲染有独立的 `Stage::VectorPainter` | 源码中**不存在 `Stage::VectorPainter`**；矢量图与光栅图统一由 `Stage::RasterPainter` / `OpenGlPainter` 的 `onVectorImage()` 等虚方法分派绘制。 | `02-scene-and-animation-engine.md` |
| 以为外部 FX 插件宿主在 `stdfx` 或 `toonzlib` | 外部 C ABI 插件宿主实际位于 **`toonzqt/pluginhost.{h,cpp}`**，以便直接复用 Qt 动态库加载与参数 UI 绑定。 | `03-fx-and-media-io.md` |
| 以为 OpenToonz 链接了 `libavcodec` / `libavformat` | FFmpeg 编解码（`image/ffmpeg/`、`sound/ffmpeg/`）**并非静态/动态链接 `libav*`**，而是通过 `QProcess` 调用外部 `ffmpeg` / `ffprobe` 可执行文件。 | `03-fx-and-media-io.md` |
| 以为 `mousedragfilter` 是跨平台手绘防抖平滑库 | `mousedragfilter` **仅在 macOS 构建**（Objective-C++，67 行），用于修补 Qt/macOS 拖拽事件异常；真正的笔画采样与平滑管线在 `tnztools` 内部的 `TInputManager` / `TInputModifier` / `TModifierSmooth`。 | `04-interactive-tools.md` |
| 以为 `toonzfarm/tfarmclient` 是农场客户端 UI | `tfarmclient` 是**未接入 CMake 的遗留代码**；现行农场 UI 直接集成在主程序 `toonz` 的 `BatchesController` / `TasksViewer` / `BatchServersViewer` 中，且内置本地无控制器回退模式。 | `06-render-farm-and-cli-tools.md` |
| 以为 `toonzpreview` 是场景预览渲染器 | `toonzpreview` 仅在 Windows 下构建，是一个 **Windows Explorer COM 缩略图扩展 DLL**（`IThumbnailProvider`）。 | `06-render-farm-and-cli-tools.md` |
| 以为 `stopmotion` 是独立动态库 | `stopmotion/` 无独立 `CMakeLists.txt`，在 64 位构建中**直接编入 `OpenToonz` 主程序**（依赖 OpenCV + TurboJPEG + `Qt5::SerialPort` + 可选 Canon EDSDK）。 | `05-ui-and-application-shell.md` |

---

## 4. 三条核心端到端数据流

![OpenToonz 端到端数据流：交互绘制、实时预览与离线渲染管线](visuals/02_end_to_end_pipeline.svg)
*Sources: `toonz/sources/toonz/main.cpp`, `tnztools/tool.cpp`, `toonzlib/stage.cpp`, `toonzlib/movierenderer.cpp`, `tcomposer/tcomposer.cpp`.*

### 4.1 链路 A：主程序启动与静态注册流

```mermaid
sequenceDiagram
    participant OS as main() (toonz/main.cpp)
    participant Core as tnzcore / tnzbase
    participant IO as image / sound / stdfx / colorfx
    participant App as TApp (toonz/tapp.cpp)
    participant UI as MainWindow & Rooms

    OS->>Core: 初始化 TEnv / TSystem / TImageCache / TBigMemoryManager
    OS->>IO: initImageIo() / initSoundIo() / initStdFx() / initColorFx()
    OS->>UI: PluginLoader 扫描加载外部 .plugin (toonzqt/pluginhost.cpp)
    OS->>App: TApp::instance()->init() 创建所有 Handle 单例并绑定 TTool::Application
    OS->>UI: 构建 MainWindow -> 解析 Room 布局 -> TPanelFactory 实例化各 TPanel
    UI->>App: 初始化默认空白 ToonzScene 并广播 notifySceneSwitched()
```

### 4.2 链路 B：画布交互绘制 -> 撤销栈 -> 舞台实时预览流

```mermaid
sequenceDiagram
    participant User as 数位板/鼠标输入
    participant SV as SceneViewer (toonz)
    participant Tool as TTool / BrushTool (tnztools)
    participant Model as TXshSimpleLevel / TImageCache (toonzlib/tnzcore)
    participant Undo as TUndoManager (tnzcore)
    participant Bus as TApp Handles (toonz)
    participant Stage as Stage::visit & OpenGlPainter (toonzlib)

    User->>SV: mousePress / tabletEvent / mouseMove
    SV->>Tool: leftButtonDown / Drag / Up (经 TInputManager 平滑)
    Tool->>Model: 写入 TStroke / TRasterCM32 修改当前帧图像
    Tool->>Undo: TUndoManager::manager()->add(TToolUndo)
    Tool->>Bus: notifyImageChanged() / notifyLevelChanged()
    Tool->>SV: TTool::invalidate(bbox) -> TToolViewer::GLInvalidateRect(bbox)
    SV->>Stage: paintGL() -> Stage::visit(visitor, scene, xsheet, frame)
    Stage->>Model: StageBuilder 遍历层级/SubXsheet/洋葱皮 -> 从 ImageManager 取帧
    Stage-->>SV: OpenGlPainter 合成输出到画布（同时 Xsheet/Palette 等面板响应信号刷新）
```

### 4.3 链路 C：离线与分布式批量渲染流（FX DAG + 农场）

```mermaid
sequenceDiagram
    participant UI as BatchesController (toonz)
    participant Ctrl as TFarmController (tfarmcontroller)
    participant Srv as TFarmServer (tfarmserver)
    participant Comp as tcomposer 独立进程
    participant Ren as MovieRenderer / TRenderer (toonzlib/tnzbase)
    participant FX as TRasterFx DAG & TPassiveCacheManager (stdfx)
    participant Out as TLevelWriter / FFmpeg (image)

    UI->>Ctrl: TCP RPC 提交 TFarmTaskGroup（按 chunkSize 拆分子任务）
    Ctrl->>Srv: 调度空闲节点派发子任务命令行
    Srv->>Comp: QProcess 拉起 tcomposer -o ... -range ... -farm ... -id ...
    Comp->>Ren: 加载 .tnz -> 构建 FxDag -> 启动多线程 TRenderer
    loop 逐帧 / 分块 (Tile)
        Ren->>FX: doGetBBox() -> doDryCompute() -> 查 TPassiveCacheManager -> doCompute()
        FX-->>Ren: 返回合成后 TRaster32/64 帧缓冲
        Ren->>Out: TLevelWriter::save()（序列帧直接落盘或管道给 ffmpeg）
        Comp-->>Ctrl: 经 TFarmProxy 回传帧进度
    end
```

---

## 5. 二次开发与架构扩展决策矩阵

| 你的开发目标 | 首选扩展层 | 核心入口类 / 文件 | 必读子系统文档 |
| :--- | :--- | :--- | :--- |
| **新增一个绘图/编辑交互工具** | `tnztools` | 继承 `TTool` 并静态实例化自注册；通过 `TPropertyGroup` 声明选项 | [04-interactive-tools.md](04-interactive-tools.md) |
| **开发内置滤镜 / 合成特效节点** | `stdfx` | 继承 `TStandardRasterFx` / `TStandardZeraryFx`，实现 `doGetBBox` & `doCompute`，宏注册 `FX_PLUGIN_IDENTIFIER` | [03-fx-and-media-io.md](03-fx-and-media-io.md) |
| **开发独立分发的外部 C/C++ 特效插件** | `plugins/` + `toonzqt` | 遵循 `toonz_plugin.h` 纯 C ABI 规范，编译为 `.plugin` 动态库 | [03-fx-and-media-io.md](03-fx-and-media-io.md) |
| **新增图像 / 视频 / 音频格式支持** | `image` / `sound` | 继承 `Tiio::Reader/Writer` 或 `TLevelReader/Writer`，在 `initImageIo()` 中按扩展名注册 | [03-fx-and-media-io.md](03-fx-and-media-io.md) |
| **新增一个可停靠工作区面板** | `toonz` | 继承 `TPanel` 并通过 `TPanelFactory` 静态注册；在 `showEvent/hideEvent` 懒绑定 `TApp` Handle | [05-ui-and-application-shell.md](05-ui-and-application-shell.md) |
| **新增菜单项与可自定义快捷键命令** | `toonzqt` / `toonz` | 继承 `MenuItemHandler` 注册命令 ID，由 `CommandManager` 统一派发 | [05-ui-and-application-shell.md](05-ui-and-application-shell.md) |
| **修改场景/Xsheet 数据并支持撤销** | `toonzlib` / `tnzcore` | 继承 `TUndo` 封装前后状态，在 `undo()/redo()` 中触发对应 `TApp` Handle 通知 | [02-scene-and-animation-engine.md](02-scene-and-animation-engine.md) |
| **搭建无头 Linux 批量渲染 / 接入外部农场** | `tcomposer` / `tfarm` | 使用 `QT_QPA_PLATFORM=offscreen` 或 `xvfb-run` 调用 `tcomposer`，按 `TFarmTask` 参数契约分块调度 | [06-render-farm-and-cli-tools.md](06-render-farm-and-cli-tools.md) |
| **优化高分辨率帧内存与并发渲染** | `tnzcore` / `tnzbase` | 善用 `TRaster::extract` 零拷贝视图、`TImageCache` 压缩交换、`TBigMemoryManager` 与 `TThread::Executor` | [01-foundation-core.md](01-foundation-core.md) |

---

## 6. 全系列文档导航

### 核心子系统架构（01–06）
- **[01 - 基础内核与图形基座](01-foundation-core.md)**：`tnzcore` / `tnzbase` / `tnzext` / `common` / `include`
- **[02 - 场景与动画核心引擎](02-scene-and-animation-engine.md)**：`toonzlib`（场景、Xsheet、Level、Stage、Palette、Undo、Handles）
- **[03 - 特效节点图与媒体 I/O 管线](03-fx-and-media-io.md)**：`stdfx` / `colorfx` / `image` / `sound` / `plugins`
- **[04 - 交互工具体系与手绘引擎](04-interactive-tools.md)**：`tnztools` / `mousedragfilter`
- **[05 - UI 框架与主应用工作区](05-ui-and-application-shell.md)**：`toonzqt` / `toonz` / `stopmotion`
- **[06 - 渲染农场与独立工具链](06-render-farm-and-cli-tools.md)**：`toonzfarm` / `tcomposer` / `tcleanupper` / `tconverter` / `t32bitsrv` / `toonzpreview`

### 核心算法深潜专题（07–09, 12–14）
- **[07 - 扫描清稿与中线矢量化引擎](07-algo-cleanup-and-centerline-vectorization.md)**：`TCleanupper` / `tcenterlinepolygonizer` / `tcenterlineskeletonizer`
- **[08 - `.tlv` 色板联动与 `TPixelCM32` 抗锯齿上色引擎](08-algo-tlv-palette-and-antialiased-fill.md)**：`TPixelCM32` / `tropcm` / `AreaFiller` / `Autoclose`
- **[09 - Plastic 骨骼与三角网格实时变形数学原理](09-algo-plastic-mesh-deformation.md)**：`tcg::gluTriangulate` / `PlasticDeformer` / `SuperLU` / `MeshTexturizer`
- **[12 - 矢量平面图、自动区域识别与三角化渲染引擎](12-algo-vector-regions-and-planar-graph.md)**：`tcomputeregions` / `TRegion` / `TL2LAutocloser` / `TglTessellator`
- **[13 - 矢量自动补间引擎 (`TInbetween`)](13-algo-vector-inbetweening.md)**：`TInbetween` / 全局仿射枢轴 / 角点匹配 / 缓动公式
- **[14 - 手绘输入平滑管线与 MyPaint 笔刷引擎](14-algo-input-smoothing-and-mypaint-brush.md)**：`TInputManager` / `TTrack` / `TModifierSmooth` / `MyPaintToonzBrush`

### 专属文件格式规范与 Python 解析库（10–11, Tool）
- **[10 - `.tnz` 场景 XML 与 `.tpl` 调色板格式规范](10-format-tnz-and-tpl-spec.md)**：`TIStream` / `TOStream` / `.tnz` v71.1 / `.tpl`
- **[11 - `.tlv` 与 `.pli` 二进制格式规范](11-format-tlv-and-pli-binary-spec.md)**：`TLV10B1a`..`TLV15B1a` / LZO1X-1 / `.tzp` TIFF Tag / `.pli` (`PLIM`)
- **[`pyopentoonz` 零依赖 Python 3 解析库与 CLI](tools/pyopentoonz/README.md)**：纯 Python 3 标准库实现，覆盖 `.tnz` / `.tpl` / `.pli` / `.tlv` / `.tzp`
