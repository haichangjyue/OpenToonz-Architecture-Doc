# 06 - 渲染农场与独立工具链

## 1. 子系统定位与职责边界

### 1.1 为什么把渲染、清稿、转换、农场与 32 位编解码拆成独立进程

OpenToonz 的主程序 `OpenToonz`（`toonz/sources/toonz/CMakeLists.txt` 中的 `add_executable(OpenToonz ...)`）是一个体积庞大、强依赖 Qt Widgets/OpenGL 交互事件循环与屏幕显示的 GUI 程序。仓库把与"像素生产"直接相关的关键能力全部剥离出主进程，落到 `toonz/sources/` 下的若干独立可执行目标与一个动态库 `tfarm` 上。源码中可以逐条验证的拆分原因如下：

1. **崩溃与内存隔离**。渲染一个 `.tnz` 场景（`tcomposer`）或批量清稿（`tcleanup`）会分配巨量光栅内存；`tcomposer/tcomposer.cpp:220-230` 专门注册了 `TBigMemoryManager::instance()->setRunOutOfContiguousMemoryHandler(&tcomposerRunOutOfContMemHandler)`，一旦连续内存耗尽直接 `exit(2)`。这种"宁可进程死掉也不要污染 GUI"的策略只有在独立进程里才成立。
2. **无头/批处理与 GUI 解耦**。`tcomposer`、`tcleanup`、`tconverter` 各自重建一套最小启动环境（`TEnv::setRootVarName`/`setSystemVarPrefix`/`setApplicationFileName`/`initUserStuffDir`、`TImageCache::setRootDir`、`TProjectManager::addProjectsRoot`、`initImageIo()`、`Tiio::defineStd()`、`initStdFx()`、`initColorFx()`），而不需要实例化 `ToonzScene` 编辑器、`TApp`、工具栏等 GUI 对象。
3. **可被外部调度器按块调用**。`TFarmTask::getCommandLinePrgName()` / `getCommandLineArguments()`（`toonz/sources/toonzfarm/tfarm/tfarmtask.cpp:480`、`484`）把"一次渲染"翻译成标准命令行，并把 `-range from to`、`-step`、`-shrink`、`-multimedia`、`-nthreads`、`-maxtilesize` 等参数显式编码为字符串。这使分块渲染（chunking）成为"多次进程调用"这一天然可分布的形态，不需要在 GUI 内实现多机调度。
4. **32 位遗留编解码器只能存在于 32 位进程**。QuickTime（`TLevelReaderMov` / `TLevelWriterMov`）、3GP 以及（macOS 上的）字体渲染在 64 位构建中无法直接链接，于是用一个独立的 32 位守护进程 `t32bitsrv` 承载，64 位侧只保留代理类（`image/mov/tiio_mov_proxy.cpp`、`image/3gp/tiio_3gp_proxy.cpp`）。
5. **服务化常驻**。`tfarmcontroller`（调度中心）与 `tfarmserver`（计算节点）都实现 `TService`（`toonz/sources/toonzfarm/include/service.h`），在 Windows 上可通过 `-install` / `-remove` 注册为系统服务，在 Linux 上以 `-console` 前台或系统服务方式运行；它们彼此只用 TCP 文本协议通信。
6. **构建依赖裁剪**。`tconverter` 只链接 `Qt5::Core` + `toonzlib` + `image`；`tcleanup` 只链接 `Qt5::Core` + `Qt5::Widgets` + `tfarm` + `image`；`t32bitsrv` 只链接 `Qt5::Core` + `Qt5::Network` + `tnzcore` + `image`。工具链不需要 `toonzqt`/`tnztools`/`tnzstdfx`/`colorfx` 时就不引入，减少部署体积与插件加载时间。

### 1.2 各产物的职责边界（源码实证）

| 产物 | 职责边界 | 关键证据 |
|---|---|---|
| `tcomposer` | 唯一的 `.tnz` 无头合成渲染器；支持 `MovieRenderer` 与 `MultimediaRenderer` 两条渲染路径，并回传进度给农场控制器 | `toonz/sources/tcomposer/CMakeLists.txt`、`tcomposer.cpp:263`（`MyMovieRenderListener`）、`:355`（`MyMultimediaRenderListener`）、`:520`（`generateMovie`） |
| `tcleanup`（源码 `tcleanupper.cpp`） | 批量清稿（扫描图 TLV/TZI/OVL → 清稿线稿），可读 `.cln` 或 `.tnz`，就地写回 level 并保存场景 | `toonz/sources/tcleanupper/CMakeLists.txt:1-4` 中目标名为 `tcleanup`，源文件 `tcleanupper.cpp` |
| `tconverter` | 纯格式转换与重采样：`TLevelReader` → `TLevelWriter`，支持 CM/FullRaster/Vector 三种输入，可 `-s` 继承场景渲染设置与格式属性 | `toonz/sources/tconverter/tconverter.cpp:370`（`convert`）、`:138`（`convertFromCM`）、`:197`（`convertFromVI`）、`:263`（`convertFromFullRaster`）、`:304`（`convertFromFullRasterToCm`） |
| `libtfarm`（SHARED） | 农场公共库：任务数据模型、控制器/服务器代理、TCP 文本协议、服务基类、日志 | `toonz/sources/toonzfarm/tfarm/CMakeLists.txt:25`（`add_library(tfarm SHARED ...)`）、`:26-28`（`-DTFARM_EXPORTS`） |
| `tfarmcontroller` | 调度中心：任务队列、优先级/依赖/平台匹配、分块父子任务聚合、失败重试、串行化持久化、节点 attach/detach | `toonz/sources/toonzfarm/tfarmcontroller/tfarmcontroller.cpp:586`（`FarmController`）、`:1039`（`ControllerService`） |
| `tfarmserver` | 计算节点守护进程：接收 `addTask` 后以 `QProcess` 拉起 `tcomposer`/`tcleanup`，并在命令行注入 `-farm`/`-id`，作业结束回传 `taskCompleted`/`taskSubmissionError` | `toonz/sources/toonzfarm/tfarmserver/tfarmserver.cpp:282`（`FarmServer`）、`:349`（`Task`）、`:593`（`addTask`） |
| `t32bitsrv` | 32 位编解码桥接守护进程：承载 MOV/3GP 实际读写与 macOS 字体渲染，通过 `tipc`（`QLocalServer`/`QLocalSocket` + `QSharedMemory`）为 64 位进程提供 RPC | `toonz/sources/t32bitsrv/main.cpp:52`、`toonz/sources/common/tipc/*`、`include/tipc.h` |
| `toonzpreview`（DLL） | **不是预览/缩略图生成工具链的一部分渲染器**，而是 Windows Shell 缩略图 COM 提供者（实现 `IThumbnailProvider`/`IInitializeWithFile`/`IInitializeWithStream`/`IPersistFile`，`CLSID_ToonzThumbnailProvider`），为资源管理器生成 `.tnz/.pli/.tlv/.tga` 缩略图 | `toonz/sources/toonzpreview/toonzpreview.h:41-46`、`toonzpreview.cpp:772`（`GetThumbnail`）、`:348`（`DllGetClassObject`）、`:474`（`DllRegisterServer`） |
| `tfarmclient/`（源码目录） | **历史遗留、当前不参与构建**：整目录无 `CMakeLists.txt`，全仓库检索 `tfarmclient` 零命中。是早期独立农场客户端 GUI 的文本响应式 UI 程序 | `ls toonz/sources/toonzfarm/tfarmclient`（`application.cpp` 等 8222 行）、`toonz/sources/toonzfarm/CMakeLists.txt` 仅含 `tfarmcontroller`/`tfarmserver` |
| 主程序 `OpenToonz` 内集成入口 | 农场客户端 UI 实际位于主程序：`BatchesController`、`TasksViewer`、`BatchServersViewer`、`TFarmStuff`；并且主程序内置一个**本地模式农场**（无控制器时直接 `QProcess` 拉起 `tcomposer`） | `toonz/sources/toonz/batches.cpp:1032`（`MyLocalController`）、`:140`（`TaskRunner`）、`tasksviewer.cpp`、`batchserversviewer.cpp`、`tfarmstuff.cpp` |

### 1.3 依赖关系与 CMake 平台条件（实证）

顶层 `toonz/sources/CMakeLists.txt` 的构建顺序（第 741-771 行）：

```cmake
add_subdirectory(tnzcore)        # 741
...
add_subdirectory(toonzfarm/tfarm)# 745  -> libtfarm
add_subdirectory(stdfx)          # 747  -> tnzstdfx
add_subdirectory(sound)          # 748
add_subdirectory(colorfx)        # 749
add_subdirectory(image)          # 750
add_subdirectory(toonzqt)        # 751
add_subdirectory(tnztools)       # 752
add_subdirectory(toonz)          # 755  -> OpenToonz
add_subdirectory(tcleanupper)    # 756  -> tcleanup
add_subdirectory(tcomposer)      # 757  -> tcomposer
add_subdirectory(tconverter)     # 758  -> tconverter
add_subdirectory(toonzfarm)      # 759  -> tfarmcontroller + tfarmserver

if(BUILD_TARGET_WIN)
    add_subdirectory(toonzpreview)   # 762-763 仅 Windows
endif()

if((PLATFORM EQUAL 32) AND ((BUILD_TARGET_WIN AND BUILD_ENV_MSVC) OR BUILD_TARGET_APPLE))
    add_subdirectory(t32bitsrv)      # 769-771 仅 32 位 MSVC/Win 或 32 位 Apple
endif()
```

所有核心库均为 **SHARED**：`tnzcore`（`tnzcore/CMakeLists.txt:269`）、`tnzbase`（`:167`）、`tnzext`（`:80`）、`toonzlib`（`:342`）、`image`（`:114`）、`sound`（`:18`）、`colorfx`（`:21`）、`tnzstdfx`（`stdfx/CMakeLists.txt:314`）、`toonzqt`（`:227`）、`tnztools`（`:170`）、`tfarm`（`toonzfarm/tfarm/CMakeLists.txt:25`）。

各工具目标的链接表（逐字摘自各自 `CMakeLists.txt`）：

| 目标 | `target_link_libraries` 内容 | 平台特例 |
|---|---|---|
| `tcomposer` | `Qt5::Core Qt5::Gui Qt5::Widgets toonzlib tfarm tnzstdfx sound image colorfx toonzqt` | 无 |
| `tcleanup` | `Qt5::Core Qt5::Widgets tfarm image` | 无 |
| `tconverter` | `Qt5::Core toonzlib image` | 无 |
| `tfarmcontroller` | `Qt5::Core tfarm` | 无 |
| `tfarmserver` | `Qt5::Core tfarm` | 无 |
| `t32bitsrv` | `Qt5::Core Qt5::Network tnzcore image` | `BUILD_TARGET_WIN` 时纳入 `${SDKROOT}/quicktime/QT73SDK/CIncludes`；`BUILD_ENV_APPLE AND PLATFORM EQUAL 32` 时 POST_BUILD 拷贝 `tnzcore/image/tnzbase` 到可执行目录并 `-add_rpath @executable_path/.` |
| `toonzpreview` | `image toonzqt shlwapi tnzcore Qt5::Core ${OpenCV_LIBS}` | 目标属性 `PREFIX ""`、`SUFFIX ".dll"`、`OUTPUT_NAME "toonzpreview"` |
| `tfarm` | `Qt5::Core Qt5::Gui Qt5::OpenGL Qt5::Network ${GLUT_LIB} ${GL_LIB} ${EXTRA_LIBS}` | `BUILD_ENV_MSVC`：`EXTRA_LIBS = tnzcore tnzbase toonzlib ws2_32.lib`；`BUILD_ENV_APPLE`：`"$<TARGET_FILE:tnzcore>" "$<TARGET_FILE:tnzbase>" "$<TARGET_FILE:toonzlib>"` 且 `add_dependencies(tfarm tnzcore tnzbase toonzlib tnzext)`、设置 `-install_name @executable_path/libtfarm.dylib`；`BUILD_ENV_UNIXLIKE`：`_find_toonz_library(EXTRA_LIBS "tnzcore;tnzbase;toonzlib;tnzext")`，若 `BUILD_TARGET_WIN` 追加 `-lws2_32` |

部署/拷贝逻辑只在 `toonz/sources/toonz/CMakeLists.txt` 中集中处理：`BUILD_ENV_APPLE` 下 POST_BUILD 把 `tcomposer/tcleanup/tconverter/tfarmcontroller/tfarmserver` 复制到 `$<TARGET_FILE_DIR:OpenToonz>`；`BUILD_ENV_UNIXLIKE` 的 `install(PROGRAMS ...)` 把同样 5 个可执行文件安装到 `bin`，并把 `tnzcore/tnzbase/toonzlib/colorfx/tnzext/image/sound/toonzqt/tnztools/tnzstdfx/tfarm` 作为 `FILES` 安装到 `bin`（`toonz/CMakeLists.txt:626-720`）。

平台宏在顶层 `toonz/sources/CMakeLists.txt` 中定义：`BUILD_TARGET_WIN/APPLE/UNIX`、`BUILD_ENV_MSVC/APPLE/UNIXLIKE`、`PLATFORM`（32/64，第 120-137 行）。因此：

- **Windows 64 位**：全部工具均可构建（`t32bitsrv` 因 `PLATFORM=64` 被跳过）；`toonzpreview.dll` 仅在 Windows 构建；`tcomposer` 里的 `AviCodecRestrictions::canWriteMovie` 校验为 `#ifdef _WIN32` 专有。
- **macOS**：`tfarm` 额外依赖 `tnzext` 并以 `@executable_path` 安装名工作；`tcomposer` 的进程重映射分支中 `getExeName()` 会返回 `"./<App>.app/Contents/MacOS/tcomposer"` 形式；`t32bitsrv` 仅在 32 位 Apple 构建，并需要额外 rpath。
- **Linux/Unix**：`t32bitsrv` 被完全跳过（其源文件本身也用 `#if (!(defined(x64) || defined(__LP64__) || defined(LINUX) || defined(FREEBSD) || defined(HAIKU)))` 关掉实现，`t32bitsrv/main.cpp:3`）；`tfarmcontroller`/`tfarmserver` 通过 `-console` 前台运行。

### 1.4 关于 `toonzpreview` 的现状澄清

仓库中**确实存在** `toonz/sources/toonzpreview/`，但它的定位与"预览渲染工具"完全不同：

- 产物是 `toonzpreview.dll`（`add_library(toonzpreview SHARED ...)` + `PREFIX ""` + `SUFFIX ".dll"`），仅在 `BUILD_TARGET_WIN` 下 `add_subdirectory`。
- 它是 Windows 资源管理器的 Shell 缩略图扩展，导出 `DllGetClassObject` / `DllRegisterServer` / `DllUnregisterServer`，类 `CToonzThumbnailProvider` 实现 `IInitializeWithStream`、`IInitializeWithFile`、`IPersistFile`、`IThumbnailProvider`，并在注册表写入 `CLSID\{A20E2270-0FE1-421D-A34E-98C26C13F9DB}`。
- `GetThumbnail` 内部按文件后缀分派：`.tnz` 场景图标、`.pli` 矢量 level 图标、`.tlv/.tga` 光栅 level 图标（`toonzpreview.cpp:820-851`），并调用 `Tiio::defineStd()` / `initImageIo()` 复用 `image` 库。
- 因此它既不是命令行工具，也不参与农场调度，更不是区域渲染/预览渲染的工程。真正的缩略图渲染能力在主程序内（`toonz/` 下的 thumbnail 相关实现），`toonzpreview` 只是把 `image` + `toonzqt` + `tnzcore` 静态能力包进一个 COM DLL 供 Shell 调用。

### 1.5 依赖关系总览

```mermaid
flowchart LR
  subgraph CORE["核心动态库"]
    tnzcore["tnzcore"]
    tnzbase["tnzbase"]
    tnzext["tnzext"]
    toonzlib["toonzlib"]
    image["image"]
    sound["sound"]
    colorfx["colorfx"]
    stdfx["tnzstdfx"]
    toonzqt["toonzqt"]
    tnztools["tnztools"]
    tfarm["libtfarm (SHARED)"]
  end

  subgraph EXE["独立可执行与工具"]
    tcomposer["tcomposer"]
    tcleanup["tcleanup"]
    tconverter["tconverter"]
    tfarmcontroller["tfarmcontroller"]
    tfarmserver["tfarmserver"]
    t32bitsrv["t32bitsrv"]
    toonzpreview["toonzpreview.dll"]
    opentoonz["OpenToonz GUI"]
  end

  tfarm --> tnzcore
  tfarm --> tnzbase
  tfarm --> toonzlib
  tfarm --> tnzext

  tfarmcontroller --> tfarm
  tfarmserver --> tfarm

  tcomposer --> toonzlib
  tcomposer --> tfarm
  tcomposer --> stdfx
  tcomposer --> sound
  tcomposer --> image
  tcomposer --> colorfx
  tcomposer --> toonzqt

  tcleanup --> tfarm
  tcleanup --> image

  tconverter --> toonzlib
  tconverter --> image

  t32bitsrv --> tnzcore
  t32bitsrv --> image

  toonzpreview --> image
  toonzpreview --> toonzqt
  toonzpreview --> tnzcore

  opentoonz --> tfarm
  opentoonz --> tnzstdfx
  opentoonz --> toonzqt
  opentoonz --> tnztools
```

---

## 2. 目录与核心模块地图

| 模块路径（相对 `toonz/sources/`） | 产物类型 | 核心职责 | 关键源文件 | 主要依赖库 |
|---|---|---|---|---|
| `toonzfarm/tfarm` | 动态库 `libtfarm`（Windows 为 `tfarm.dll`，macOS `libtfarm.dylib`，以 `-DTFARM_EXPORTS` 导出） | 任务模型与持久化（`TFarmTask`/`TFarmTaskGroup`）、控制器客户端代理（`Controller`）、服务器客户端代理（`FarmServerProxy`）、服务器桩（`TFarmServerStub`）、TCP 文本协议（`TTcpIpClient`/`TTcpIpServer`）、服务基类（`TService`）、日志（`TUserLog`/`TUserLogAppend`） | `tfarmtask.cpp`、`tfarmcontroller_c.cpp`、`tfarmserver_c.cpp`、`tfarmserverstub.cpp`、`tfarmproxy.cpp`、`tfarmexecutor.cpp`、`ttcpipclient.cpp`、`ttcpipserver.cpp`、`service.cpp`、`tlog.cpp`；头文件在 `toonzfarm/include/tfarmexecutor.h`、`tfarmproxy.h`、`service.h`、`tlog.h`、`include/tfarmcontroller.h`、`include/tfarmserver.h`、`include/tfarmtask.h`、`include/ttcpip.h` | `Qt5::Core/Gui/OpenGL/Network`、`GLUT`、`GL`、`tnzcore`、`tnzbase`、`toonzlib`、`tnzext`（Apple/Unixlike）、`ws2_32`（Win） |
| `toonzfarm/tfarmcontroller` | 可执行文件 `tfarmcontroller` | 农场调度中心：任务队列、优先级排序、依赖判定、平台匹配、分块父子任务聚合、失败重试上限、`tasks.txt`/`id.txt` 持久化、节点在线探测与 attach/detach | `tfarmcontroller.cpp`（2434 行：`CtrlFarmTask`、`FarmServerProxy`、`TaskId`、`FarmController`、`ControllerService`）；`tfarmcontroller_shutdown.cpp` 为**未参与构建**的老式关闭辅助 | `Qt5::Core`、`tfarm` |
| `toonzfarm/tfarmserver` | 可执行文件 `tfarmserver` | 计算节点守护进程：接收 `addTask`，用 `QProcess` 拉起 `tcomposer`/`tcleanup`（并注入 `-farm`/`-id`），作业完成/失败回调控制器，查询硬件信息，Windows 下挂载磁盘映射 | `tfarmserver.cpp`（1151 行：`FarmServer`、`Task`、`Task::run`、`FarmServerService`）；`tfarmserver_shutdown.cpp` 同属未参与构建 | `Qt5::Core`、`tfarm` |
| `toonzfarm/tfarmclient` | **历史遗留源码，无构建目标** | 早期独立的农场客户端 GUI（提交页、CASM 配置、服务器状态页、缩略图查看器等） | `application.cpp`、`appmainshell.cpp`、`submitpage.cpp`、`casmsubmitpage.cpp`、`serverstatuspage.cpp`、`tasks.cpp` 等，共约 8222 行 | 无（未进入 CMake） |
| `toonzfarm/tnzcore_stuff` | **未参与构建** | 早期自带的 `tfilepath/tsystem/tthread/tsmartpointer` 副本，现由 `tnzcore` 取代 | `tfilepath.cpp`、`tsystem.cpp`、`tthread.cpp`、`tsmartpointer.cpp` | 无 |
| `toonz/batches.cpp`、`toonz/tasksviewer.cpp`、`toonz/batchserversviewer.cpp`、`toonz/tfarmstuff.cpp` | 主程序内部模块（编入 `OpenToonz`） | 农场客户端真实入口：任务树、任务表、`BatchesController`（本地/远程双模式）、本地 `MyLocalController`、`TFarmStuff::getTFarmController()` 等 | `batches.cpp`（`TaskRunner`、`MyLocalController`、`MyLocalControllerController`）、`tasksviewer.cpp`（`TaskSheet::updateChunks`）、`batchserversviewer.cpp`、`tfarmstuff.cpp` | 同 `OpenToonz` + `tfarm` |
| `tcomposer` | 可执行文件 `tcomposer` | `.tnz` 无头合成渲染：CLI 解析、环境初始化、场景加载、`MovieRenderer`/`MultimediaRenderer` 渲染、进度回传 | `tcomposer.cpp`（1042 行）；`stub.cpp`、`tests.cpp` **未参与构建**（不在 `CMakeLists.txt` 的源列表内） | `Qt5::Core/Gui/Widgets`、`toonzlib`、`tfarm`、`tnzstdfx`、`sound`、`image`、`colorfx`、`toonzqt` |
| `tcleanupper` | 可执行文件 `tcleanup`（目标名与目录名不同） | 批处理清稿：`.cln`/`.tnz` 输入、扫描 level 遍历、清稿处理、`nopaint` 备份、场景回写 | `tcleanupper.cpp`（858 行：`loadSettings`、`searchLevelsToCleanup`、`cleanupLevel`、`addCleanupDefaultPalette`） | `Qt5::Core/Widgets`、`tfarm`、`image` |
| `tconverter` | 可执行文件 `tconverter` | 格式转换与重采样：`TLevelReader`→`TLevelWriter`、CM/FullRaster/Vector 三路转换、调色板落盘 `.tpl` | `tconverter.cpp`（594 行：`doesExist`、`getFrameIds`、`convert`、`convertFromCM`、`convertFromVI`、`convertFromFullRaster`、`convertFromFullRasterToCm`） | `Qt5::Core`、`toonzlib`、`image` |
| `t32bitsrv` | 可执行文件 `t32bitsrv`（仅 32 位 MSVC/Win 或 32 位 Apple） | 32 位编解码桥接守护进程：注册 `mov_io`/`_3gp_io`/`font_io` 消息解析器，监听 `srvName` 与 `srvName_main` 两个本地套接字 | `main.cpp`（`ServerThread`）、`t32movmsg.cpp`（626 行）、`t323gpmsg.cpp`（356 行）、`t32fontmsg.cpp`（283 行，仅 `MACOSX`） | `Qt5::Core`、`Qt5::Network`、`tnzcore`、`image` |
| `common/tipc` + `include/tipc*.h` + `include/t32bitsrv_wrap.h` | 编入 `tnzcore`（`tnzcore/CMakeLists.txt:239-242`） | IPC 基础设施：消息帧、流封装、服务端分派、共享内存交换、子进程按需拉起 | `tipc.cpp`（788 行）、`tipcmsg.cpp`（174 行）、`tipcsrv.cpp`（153 行）、`t32bitsrv_wrap.cpp`（77 行）、`include/tipc.h`、`tipcmsg.h`、`tipcsrv.h`、`tipcsrvP.h` | Qt 网络/共享内存（由 `tnzcore` 统一链接） |
| `toonzpreview` | 动态库 `toonzpreview.dll`（仅 Windows；`SUFFIX ".dll"`） | Windows Shell 缩略图 COM 提供者 | `toonzpreview.cpp`（975 行）、`toonzpreview.h`、`toonzpreview.def` | `image`、`toonzqt`、`shlwapi`、`tnzcore`、`Qt5::Core`、`OpenCV` |
| `common/tmsgcore.cpp` + `include/tmsgcore.h` | 编入 `tnzcore`/`tnzbase` 体系 | `-tmsg` 反向消息通道：渲染进程把 `DVGui::info/warning/error` 通过 TCP 10545 推回提交方 GUI | `common/tmsgcore.cpp`（`TMsgCore::openConnection`、`send`、`connectTo`） | `Qt5::Network` |

---

## 3. 核心架构图

### 3.1 分布式渲染农场架构

```mermaid
flowchart TD
  subgraph CLIENT["FarmClient 提交端"]
    UI["TasksViewer / TaskSheet (进度与分块 UI)"]
    BC["BatchesController (任务树 / m_farmIdsTable)"]
    LC["MyLocalController (本地模式 TFarmExecutor)"]
    STUFF["TFarmStuff::getTFarmController()"]
    UI --> BC
    BC --> STUFF
    BC --> LC
  end

  subgraph CTRL["TFarmController 调度中心进程"]
    CSVC["ControllerService (TService)"]
    FC["FarmController (TFarmExecutor + TFarmController)"]
    Q["任务表 m_tasks : map&lt;TaskId, CtrlFarmTask*&gt;"]
    SVR["节点表 m_servers : map&lt;QString, FarmServerProxy*&gt;"]
    SCHED["调度逻辑: getTaskToStart / getNextTaskToStart / tryToStartTask / startTask"]
    PERSIST["持久化: data/tasks.txt + config/id.txt"]
    CSVC --> FC
    FC --> Q
    FC --> SVR
    FC --> SCHED
    FC --> PERSIST
  end

  subgraph NODE1["TFarmServer 计算节点 A"]
    FS1["FarmServer (TFarmExecutor + TFarmServer)"]
    EX1["TThread::Executor maxActiveTasks=1"]
    P1["QProcess 拉起 tcomposer / tcleanup"]
    FS1 --> EX1 --> P1
  end

  subgraph NODE2["TFarmServer 计算节点 B"]
    FS2["FarmServer"]
    P2["QProcess 拉起 tcomposer / tcleanup"]
    FS2 --> P2
  end

  subgraph EXEC["被拉起的渲染子进程"]
    TC["tcomposer"]
    CL["tcleanup"]
  end

  SHARE["共享存储: TFarmGlobalRoot/config/controller.txt, servers.txt, id.txt, data/tasks.txt, logs/&lt;taskId&gt;.log; UNC 或挂载路径的 .tnz / 输出"]

  UI -->|"addTask@TFarmTask_2"| FC
  FC -->|"addTask / terminateTask / getTasks / queryHwInfo"| FS1
  FC -->|"addTask / terminateTask / getTasks / queryHwInfo"| FS2
  FS1 -->|"taskProgress / taskCompleted / taskSubmissionError"| FC
  FS2 -->|"taskProgress / taskCompleted / taskSubmissionError"| FC
  FS1 -->|"attachServer / detachServer"| FC
  P1 --> TC
  P1 --> CL
  P2 --> TC
  P2 --> CL
  TC -->|"taskProgress FrameDone / FrameFailed"| FC
  CL --> SHARE
  SHARE -.-> FC
  SHARE -.-> FS1
  PERSIST --- SHARE
```

架构要点：

1. **唯一调度权威在 `TFarmController` 进程内**：`FarmController::NextTaskId` 是全局递增计数（构造函数从 `config/id.txt` 恢复，`tfarmcontroller.cpp:700-712`），任务 id 形如 `1`，其分块子任务 id 由控制器生成为 `1.0`、`1.1`……（`addTask` 中 `QString subTaskId = id + "." + QString::number(i)`，`tfarmcontroller.cpp:1470`）。
2. **控制器是"服务器的客户端"**：`FarmController` 同时继承 `TFarmExecutor` 与 `TFarmController`（`tfarmcontroller.cpp:586`），对外暴露控制器接口；对内持有 `FarmServerProxy`（封装 `TFarmServerFactory` 创建的 `TFarmServer` 代理）向节点下发任务。
3. **节点是"控制器的客户端"**：`FarmServer` 同样双继承（`tfarmserver.cpp:282`），启动时 `getController()->attachServer(...)` 上报自己（`tfarmserver.cpp:896-899`），停止时 `detachServer(...)`（`tfarmserver.cpp:1072-1075`）。
4. **单向轮询式健康检查，而非心跳线程**：控制器没有周期心跳，而是在需要调度时调用 `FarmServerProxy::testConnection(500)`（`tfarmcontroller.cpp:497`，内部 `TTcpIpClient::connect` 成功即视为在线），并在 `initServer` 里通过 `queryHwInfo` 初始化节点（`tfarmcontroller.cpp:1381`）。`getServerState` 返回 `Down/Busy/Ready/Offline`（`tfarmcontroller.cpp:1335`）。
5. **节点并发度为 1**：`FarmController::initServer` 与 `ServerInitializer` 中均是 `m_maxTaskCount = 1`（注释保留了 `hwInfo.m_cpuCount` 的历史写法，`tfarmcontroller.cpp:1371-1373`、`:1381-1397`）；`FarmServer` 构造时 `m_executor->setMaxActiveTasks(1)`（`tfarmserver.cpp:519`）。
6. **配置来源于全局根目录而非 `tfarm.ini`**（仓库中不存在 `tfarm.ini`）：
   - `getGlobalRoot()`：Windows 读注册表 `<App>/<App>/<Version>\FARMROOT`；macOS 读 `./<App>.app/Contents/Resources/configfarmroot.txt`；Linux 读 `/etc/<App>/opentoonz.conf`（`tfarmcontroller.cpp:57-98`、`tfarmserver.cpp:56` 附近）。
   - `getLocalRoot()`：Win 为 `FARMROOT` + `toonzfarm`；Unix 同源配置文件（`tfarmcontroller.cpp:102-147`）。
   - 在 GUI 侧，全局根由 `TEnv::StringVar GRootEnvVar("TFarmGlobalRoot", "")` 提供（`toonz/tfarmstuff.cpp:98`），`TFarmStuff::getGlobalRoot()` 直接返回它（`:104-107`）。
   - 配置文件：`<GlobalRoot>/config/controller.txt`（三列 `hostName ipAddr port`，注释起始字符 `#` 忽略，`tfarmcontroller_c.cpp:487-513`）、`<GlobalRoot>/config/servers.txt`（`name ipAddress port`，`tfarmserver.cpp:741-770`）、`<GlobalRoot>/config/id.txt`、`<GlobalRoot>/data/tasks.txt`、`<GlobalRoot>/logs/<taskId>.log`（`runcasm` 任务日志，`tfarmserver.cpp:598-612`）。
7. **共享存储语义**：控制器与节点都假定输入/输出文件路径在两侧可见；`TFarmTask` 在生成命令行时统一调用 `TSystem::toUNC(...)` 把路径转成 UNC 形式（`tfarmtask.cpp:485-489`、`:499-505`、`:542-546`），Windows 上节点还会按 `<LocalRoot>/config/diskmap.cfg` 挂载磁盘（`tfarmserver.cpp:1101-1107`、`FarmServerService::loadDiskMountingPoints`/`mountDisks`/`unmountDisks`）。

### 3.2 农场核心类关系

```mermaid
classDiagram
  class TFarmTask {
    <<abstract-ish>>
    +m_id
    +m_parentId
    +m_isComposerTask
    +m_name
    +m_taskFilePath
    +m_outputPath
    +m_callerMachineName
    +m_priority
    +m_user
    +m_hostName
    +m_status
    +m_server
    +m_successfullSteps
    +m_failedSteps
    +m_stepCount
    +m_from
    +m_to
    +m_step
    +m_shrink
    +m_chunkSize
    +m_multimedia
    +m_threadsIndex
    +m_maxTileSizeIndex
    +m_overwrite
    +m_onlyVisible
    +m_platform
    +m_dependencies
    +getCommandLinePrgName()
    +getCommandLineArguments()
    +getCommandLineArgumentsList()
    +getCommandLine()
    +parseCommandLine()
    +loadData()
    +saveData()
    +getTaskCount()
    +getTask()
  }

  class TFarmTaskGroup {
    +addTask()
    +removeTask()
    +getTaskCount()
    +getTask()
    +changeChunkSize()
    +loadData()
    +saveData()
  }

  class TFarmTaskDependencies {
    +add()
    +remove()
    +getTaskCount()
    +getTaskId()
  }

  class TFarmController {
    <<interface>>
    +addTask()
    +removeTask()
    +suspendTask()
    +activateTask()
    +restartTask()
    +getTasks()
    +queryTaskInfo()
    +queryTaskShortInfo()
    +attachServer()
    +detachServer()
    +taskSubmissionError()
    +taskProgress()
    +taskCompleted()
    +getServers()
    +queryServerState2()
    +queryServerInfo()
    +activateServer()
    +deactivateServer()
  }

  class TFarmServer {
    <<interface>>
    +addTask()
    +terminateTask()
    +getTasks()
    +queryHwInfo()
    +attachController()
    +detachController()
  }

  class TFarmExecutor {
    <<interface>>
    +onReceive()
    +execute()
  }

  class TTcpIpServer {
    +run()
    +shutdown()
    +onReceive()
    +sendReply()
  }

  class TTcpIpClient {
    +connect()
    +disconnect()
    +send()
  }

  class TFarmProxy {
    +sendToStub()
    +extractArgs()
  }

  class FarmController {
    -m_tasks
    -m_servers
    -m_mutex
    +execute()
    +startTask()
    +getTaskToStart()
    +getNextTaskToStart()
    +tryToStartTask()
    +getServerState()
    +initServer()
    +activateReadyServers()
    +load()
    +save()
  }

  class FarmServer {
    -m_executor
    -m_controllerData
    -m_tasks
    +execute()
    +addTask()
    +terminateTask()
    +getTasks()
    +queryHwInfo()
  }

  class CtrlFarmTask {
    +m_serverId
    +m_subTasks
    +m_toBeDeleted
    +m_failureCount
    +m_failedOnServers
  }

  class ControllerProxy {
    +sendToStub()
  }

  class FarmServerProxyInner {
    +addTask()
    +terminateTask()
    +removeTask()
    +testConnection()
    +queryHwInfo()
  }

  class TService {
    <<abstract>>
    +onStart()
    +onStop()
    +run()
    +install()
    +remove()
  }

  class TThreadExecutor["TThread::Executor"] {
    +addTask()
    +setMaxActiveTasks()
  }

  TFarmTask <|-- TFarmTaskGroup
  TFarmTask <|-- CtrlFarmTask
  TFarmTask *-- TFarmTaskDependencies
  TTcpIpServer <|-- TFarmExecutor
  TFarmExecutor <|-- FarmController
  TFarmExecutor <|-- FarmServer
  TFarmController <|.. FarmController
  TFarmServer <|.. FarmServer
  TFarmProxy <|-- ControllerProxy
  TFarmProxy <|-- FarmServerProxyInner
  TService <|-- ControllerService
  TService <|-- FarmServerService
  FarmController *-- CtrlFarmTask
  FarmController *-- FarmServerProxyInner
  FarmServer *-- TThreadExecutor
```

> 上图中 `ControllerProxy` 对应 `tfarmcontroller_c.cpp` 匿名命名空间中的 `Controller`（实现 `TFarmController` + `TFarmProxy`）；`FarmServerProxyInner` 对应 `tfarmserver_c.cpp` 中的 `FarmServerProxy`（实现 `TFarmServer` + `TFarmProxy`）以及控制器侧同名但独立的 `FarmServerProxy`（`tfarmcontroller.cpp:369`）；`ControllerService`/`FarmServerService` 分别位于 `tfarmcontroller.cpp:2230`、`tfarmserver.cpp:194`；`FarmServer` 内部组合的 `m_executor` 为 `TThread::Executor` 执行器（`tfarmserver.cpp:322, 524`）。

### 3.3 独立 CLI 工具链与 `t32bitsrv` 跨进程 IPC 架构

```mermaid
flowchart TD
  subgraph TOOLS["无头命令行工具 (64 位)"]
    TC["tcomposer (QApplication)"]
    CL["tcleanup (QApplication)"]
    CV["tconverter (QGuiApplication on Linux)"]
  end

  subgraph FACADE["工具内自建的环境层"]
    ENV["TEnv: setRootVarName TOONZROOT / setSystemVarPrefix TOONZ / initUserStuffDir"]
    PROJ["TProjectManager::loadSceneProject + addProjectsRoot"]
    IO["Tiio::defineStd + initImageIo + initSoundIo + initStdFx + initColorFx"]
    CACHE["TImageCache::setRootDir / TPassiveCacheManager::instance()->setEnabled(false)"]
    LOG["TUserLogAppend -> &lt;stuffdir&gt;/toonzfarm/tcomposer.log | tcleanup.log"]
    MSG["TMsgCore::connectTo(host)  TCP 10545"]
  end

  subgraph LIB["核心能力库"]
    LIB1["toonzlib: ToonzScene, MovieRenderer, MultimediaRenderer, TCleanupper, CleanupParameters"]
    LIB2["image: TLevelReader/TLevelWriter, TImageReader/TImageWriter, tiio"]
    LIB3["tfarm: TFarmController / TFarmTask"]
    LIB4["tnzbase/tnzcore: TFilePath, TSystem, TFunctor, TThread"]
  end

  subgraph IPC["64 位侧编解码代理"]
    PROXY["TLevelReaderMov / TLevelWriterMov (image/mov/tiio_mov_proxy.cpp)"]
    PROXY3["TLevelReader3gp / TLevelWriter3gp (image/3gp/tiio_3gp_proxy.cpp)"]
    TIPC["tipc::startSlaveConnection + tipc::Stream + tipc::Message"]
    SHM["QSharedMemory 大块光栅/音频传输"]
  end

  subgraph SRV["32 位守护进程 t32bitsrv (仅 32 位构建)"]
    QLS["tipc::Server (QLocalServer)"]
    MOVP["mov_io 解析器组 (t32movmsg.cpp)"]
    P3GP["_3gp_io 解析器组 (t323gpmsg.cpp)"]
    FNT["font_io 解析器组 (t32fontmsg.cpp, 仅 MACOSX)"]
    QLSL["主线程服务 srvName_main"]
  end

  OKT["QuickTime / 32 位 TLevelReaderMov / TLevelWriterMov / 系统字体"]

  TC --> ENV
  CL --> ENV
  CV --> ENV
  TC --> PROJ
  TC --> IO
  TC --> CACHE
  TC --> LOG
  TC --> MSG
  TC --> LIB1
  CL --> LIB1
  CV --> LIB2
  LIB2 --> PROXY
  LIB2 --> PROXY3
  PROXY --> TIPC
  PROXY3 --> TIPC
  TIPC --> QLSL
  TIPC --> QLS
  PROXY --> SHM
  QLS --> MOVP
  QLS --> P3GP
  QLS --> FNT
  QLSL --> MOVP
  MOVP --> OKT
  P3GP --> OKT
  FNT --> OKT
```

架构要点：

1. **三支工具共享同一套"重建环境"套路但彼此不互相依赖**：`tcomposer` 需要 `toonzqt`（`DVGui::info`、`PluginLoader::load_entries`）；`tcleanup` 需要 `Qt5::Widgets`（`QApplication`）；`tconverter` 在 Linux/FreeBSD 上只建 `QGuiApplication`（`tconverter.cpp:460-466`，注释明确写着 `QCoreApplication needs no display`）。
2. **`t32bitsrv` 的历史角色**：64 位 OpenToonz 无法链接 32 位 QuickTime SDK（头文件来自 `${SDKROOT}/quicktime/QT73SDK/CIncludes`），因此在 32 位构建里把 `TLevelReaderMov`/`TLevelWriterMov`（以及在 macOS 上 32 位才能用的字体渲染 `TFontManager`）包成消息服务；64 位侧只保留满足 `TLevelReader`/`TLevelWriter`/`Tiio::MovWriterProperties` 接口的**代理类**，每一次调用都变成一次 `tipc` RPC。
3. **现代 64 位平台的限制**（源码实证）：
   - `t32bitsrv` 仅在 `PLATFORM EQUAL 32 AND ((BUILD_TARGET_WIN AND BUILD_ENV_MSVC) OR BUILD_TARGET_APPLE)` 时构建（`toonz/sources/CMakeLists.txt:769-771`）。
   - `t32bitsrv/main.cpp:3`、`t32movmsg.cpp:3`、`t323gpmsg.cpp:3` 都用 `#if (!(defined(x64) || defined(__LP64__) || defined(LINUX) || defined(FREEBSD) || defined(HAIKU)))` 包住实现；在 64 位或 Linux 上 `main.cpp` 只剩 `int main(...) { return 0; }`（`:88-90`）。
   - `t32fontmsg.cpp:3-4` 进一步要求 `MACOSX` 且 `!__LP64__`。
   - 64 位 Unix 上 `initImageIo()` 走的是条件分支：QuickTime 可用才注册 `TLevelWriterMov`/`TLevelReaderMov`/`TLevelWriter3gp`/`TLevelReader3gp`，否则退到 FFmpeg（`image/tiio.cpp:242-268`）；而 `IsQuickTimeInstalled()` 在非 macOS 的代理实现里会先检查 `Preferences::instance()->isUseQuickTimeBackend()`，再尝试通过 `tipc` 拉起 `t32bitsrv`（`image/mov/tiio_mov_proxy.cpp:36-65`）。
4. **桥接使用的不是 D-Bus/命名管道自研协议，而是"Qt 本地套接字 + 共享内存"**：两个监听端点由服务名派生——`srvName()` = `tipc::applicationSpecificServerName("t32bitsrv")` 即 `"t32bitsrv" + 主进程 PID`（`tipc.cpp:266-268`、`include/t32bitsrv_wrap.h:40-43`），而主线程服务名为 `srvName + "_main"`（`t32bitsrv/main.cpp:62`）。MOV 设置弹窗使用 `"_main"` 端点（`common/tiio/movsettings.cpp:409-413`），像素/音频搬运使用工作线程端点。

---

## 4. 核心执行链路与通信协议

### 4.1 `TFarmController` <-> `TFarmServer` 通信与调度

#### 4.1.1 传输层与帧格式

- 载体：`TTcpIpServer`（`toonz/sources/toonzfarm/tfarm/ttcpipserver.cpp`）继承 `QThread`，在 `run()` 里 `establish(port, m_s)`（`bind` + `listen(sock, 3)`，监听所有网卡），`accept` 后为每个连接创建 `DataReader` 线程；Windows 与 Unix 的收发分别走 `recv/send` 与 `read/write`。
- 帧格式（客户端 `ttcpipclient.cpp:166-197`，服务端 `ttcpipserver.cpp:383-410`）：
  - 请求帧 = `"#$#THS01.00"` + 十进制 payload 字节数 + `"#$#THE"` + UTF-8 payload；
  - 服务端回包 `TTcpIpServer::sendReply()` 使用完全相同的帧头；
  - 每帧发送完成后立即 `shutdown(sock, 1)`（半关闭写端），读端通过"头部长度字段 + 循环读满"来定界；`readData` 的缓冲区为 1024/1025 字节，循环累加直到 `data.size() >= dataSize`。
- 语义为**请求-应答（一问一答，一连接一请求）**：`TFarmProxy::sendToStub()`（`toonz/sources/toonzfarm/tfarm/tfarmproxy.cpp:10-28`）每次都新建 `TTcpIpClient`，`connect` → `send(sock, data, reply)` → `disconnect`；失败抛 `CantConnectToStub`（异常类型见 `toonzfarm/include/tfarmproxy.h:120-126`）。
- payload 是**逗号分隔的文本命令**：`argv[0]` 为命令名，其余为字符串参数。`TFarmExecutor::onReceive` 用 `extractArgs()`（`tfarmexecutor.cpp:20-29`，`QString::split(',')`）拆分后调用派生类 `execute(argv)`，再把返回的 `QString` 原样回包（`tfarmexecutor.cpp:33-43`）。
- 特殊命令 `shutdown`：`DataReader::run`/`TTcpIpServer::run` 在读到 payload 恰为 `"shutdown"` 时置 `shutdownRequested = 1`（`ttcpipserver.cpp:272-274`、`:330-332`），不使用解析器；控制器与服务器的 `onStop()` 都以这一方式请求自身退出（`tfarmcontroller.cpp:2399-2406`、`tfarmserver.cpp:1078-1086`）。
- 回包同样是逗号分隔；无返回值的命令回空串。

#### 4.1.2 命令集（控制器侧：`FarmController::execute`）

`toonz/sources/toonzfarm/tfarmcontroller/tfarmcontroller.cpp:809-1055` 按 `argv[0]` 分派，客户端对应实现在 `tfarmcontroller_c.cpp`：

| 命令字符串（`argv[0]`） | 参数顺序（`argv[1..]`） | 返回 | 说明 |
|---|---|---|---|
| `addTask@string@string` | `name, cmdline, user, host, suspended, priority, platform` | 新任务 id | 旧式单任务提交 |
| `addTask@TFarmTask` | `name, cmdline, user, host, suspended, priority,` 之后每 5 项一组 `name, cmdline, user, host, priority` | 新任务 id | 旧式组任务提交 |
| `addTask@TFarmTask_2` | `name, cmdline, user, host, suspended, stepCount, priority, platform, depCount, <depId...>,` 之后每 6 项一组 `name, cmdline, user, host, stepCount, priority` | 新任务 id | **当前 `TFarmController_c::addTask` 实际发送的格式**（`tfarmcontroller_c.cpp:74-126`） |
| `removeTask` | `id` | 空 | 删除任务（运行中递归处理子任务） |
| `suspendTask` / `activateTask` / `restartTask` | `id` | 空 | 挂起/激活/重启（`activateTask` 在当前实现为空实现，`tfarmcontroller.cpp:1579`） |
| `getTasks@vector` | 无 | 逗号分隔 id 列表 | 顶层任务 |
| `getTasks@string@vector` | `parentId` | 逗号分隔 id 列表 | 子任务列表 |
| `getTasks@string@vector$TaskShortInfo` | `parentId` | `id,name,status` 三元组重复 | 任务树展示 |
| `queryTaskInfo` / `queryTaskInfo_2` | `id` | `toString(task, 1|2)` | 任务详情（含依赖数/依赖 id） |
| `queryTaskShortInfo` | `id` | `parentId,name,status` | — |
| `attachServer` | `name, addr, port` | 空 | 节点上线自报；未知节点则 `new FarmServerProxy` 并 `initServer` |
| `detachServer` | `name, addr, port` | 空 | 标记 `m_attached = false` |
| `taskSubmissionError` | `taskId, errCode` | 空 | 节点侧提交/执行失败回传 |
| `taskProgress` | `taskId, step, stepCount, frameNumber, state` | 空 | `state` 为 `FrameState`（`FrameDone=0` / `FrameFailed=1`） |
| `taskCompleted` | `taskId, exitCode` | 空 | 任务结束回传 |
| `getServers` | 无 | `id,name` 对 | 节点列表 |
| `queryServerState2` | `id` | `ServerState` 数字 | `Ready=0, Busy=1, NotResponding=2, Down=3, Offline=4, ServerUnknown=5`（`include/tfarmcontroller.h:31`） |
| `queryServerInfo` | `id` | `name,ip,port,state,platform,cpu,totPhys,totVirt,availPhys,availVirt,currentTaskId` | 服务器信息页 |
| `activateServer` / `deactivateServer` | `id[, completeRunningTasks]` | 空 | 启停节点 |

#### 4.1.3 命令集（服务器侧：`FarmServer::execute`）

`toonz/sources/toonzfarm/tfarmserver/tfarmserver.cpp:533-590`：

| 命令（`argv[0]`） | 参数 | 返回 |
|---|---|---|
| `addTask` | `taskid, cmdline` | `0`（`FarmServerProxy::addTask` 把空回包视为 `-1`） |
| `terminateTask` | `taskid` | `0`（Windows 下按 Job 名 `OpenJobObject` + `TerminateJobObject`，Unix 为空实现） |
| `getTasks` | 无 | `count,id1,id2,...` |
| `queryHwInfo` | 无 | `cpuCount, totPhysKB, availPhysKB, totVirtKB, availVirtKB, platform`（内存除以 1024） |
| `attachController` / `detachController` | `name, addr, port` | 空 |

另有一个兼容层：`TFarmServerStub`（`toonz/sources/toonzfarm/tfarm/tfarmserverstub.cpp`）把 `TFarmServer` 包装成 `TFarmExecutor` 供"把服务器内嵌进别的进程"用，其 `execute` 支持同样的 `addTask`/`terminateTask`/`getTasks`/`queryHwInfo`/`attachController`/`detachController`（`tfarmserverstub.cpp:180-241`）。

#### 4.1.4 分块（chunking）、调度、失败重试与容错

- **分块发生在客户端对象模型里**：`TFarmTaskGroup` 构造时若 `chunksize > 0`，按 `subCount = tceil((to - from + 1) / (double)chunksize)` 切分，子任务 id 为 `<id>.<两位序号>`，名字为 `<name> <ra>-<rb>`，`stepCount = rb - ra + 1`，`m_parentId = id`（`tfarmtask.cpp:681-723`）。运行期改分块由 `TasksViewer` 的 "Frames per Chunk" 触发 `TFarmTaskGroup::changeChunkSize()`（`tfarmtask.cpp:647-677`，UI 在 `tasksviewer.cpp:380-395`、`:484-495`）。
- **父任务不直接下发**：`FarmController::startTask` 发现 `m_subTasks` 非空时，会挑第一个状态为 `Waiting` 的子任务提交，并同步把父任务置为 `Running`（`tfarmcontroller.cpp:1087-1150`）。
- **调度顺序**：`getTaskToStart(server)` 在 `m_tasks` 中扫描，条件是：平台匹配（`m_platform == NoPlatform || m_platform == server->m_platform`）、状态为 `Waiting` 或 `Aborted` 且 `m_failureCount < 3`、父任务非空（即只调度叶子任务）、**全部依赖任务均已 `Completed`**，然后取 `m_priority` 最大者（`tfarmcontroller.cpp:1152-1197`，`prio` 默认 50，`batches.cpp:186`）。
- **节点选择与连接探测**：`tryToStartTask()` 先判依赖，再遍历 `m_servers`，要求 `m_attached && !m_offline && getTasks().size() < m_maxTaskCount`，并排除 `m_failedOnServers` 已记录的节点；优先选择当前空闲节点（`getTasks().size()==0`），失败则把"部分忙"节点放进候选后再试；每步都用 `server->testConnection(500)` 做 500ms 连接探活（`tfarmcontroller.cpp:1243-1332`）。`testConnection` 通过 `ConnectionTest : TThread::Runnable` 并发探测（`tfarmcontroller.cpp:456-522`）。
- **失败重试**：`taskCompleted` 收到非 0 退出码时把任务置 `Aborted`、把当前节点记入 `m_failedOnServers`、`++m_failureCount`（`tfarmcontroller.cpp:1865-1885`）；之后 `getTaskToStart` 允许 `Aborted && m_failureCount < 3` 的任务再次被选中，且 `startTask` 前会走 `doRestartTask()`；若该节点已在 `m_failedOnServers`，则改用 `getNextTaskToStart()` 换节点（`tfarmcontroller.cpp:1938-1979`）。即**同一分块最多重试 3 次，且会尽量避开失败节点**。
- **许可证特殊码**：`#define RENDER_LICENSE_NOT_FOUND 888`（`include/tfarmtask.h:34`）。`taskCompleted` 收到 888 时把任务退回 `Waiting`（`tfarmcontroller.cpp:1871-1873`），且后续不立即占用该节点（`tfarmcontroller.cpp:1957`）。
- **外部脚本任务 `runcasm`**：`FarmServer::addTask` 检测命令行含 `runcasm` 时追加 `-logfile <GlobalRoot>/logs/<id>.log`、`-ac <LocalRoot>/bin/casmpmeter[.exe]`、`-ac_args "$count $total $frame $filename <id>"`（`tfarmserver.cpp:593-631`）；控制器在 `taskCompleted` 中对含 `runcasm` 的任务改用"`m_failedSteps==0 && m_successfullSteps>0`"判定成功（`tfarmcontroller.cpp:1850-1857`）。
- **任务持久化**：`CtrlFarmTask::saveData/loadData` 写 `tfarmdata`/`tfarmtasks` 结构（`tfarmcontroller.cpp:2106-2166`），但当前 `onStop()` 中 `m_controller->save(fp)` 被注释（`:2352-2353`），仅保存 `NextTaskId`；启动时若 `data/tasks.txt` 存在则 `load()`（`:2306-2307`）。

#### 4.1.5 调度时序

```mermaid
sequenceDiagram
  autonumber
  participant UI as BatchesController 提交端
  participant CC as TFarmController 调度中心
  participant FS as TFarmServer 计算节点
  participant TC as tcomposer 渲染子进程

  UI->>CC: addTask@TFarmTask_2 携带 name cmdline user host stepCount priority platform depCount 子任务列表
  CC->>CC: doAddTask 生成 id 拆分子任务 id.i
  CC-->>UI: 返回任务 id

  CC->>FS: queryHwInfo 探测 CPU 与内存与平台
  FS-->>CC: cpu totPhys availPhys totVirt availVirt platform
  CC->>CC: initServer 设置 m_attached 与 maxTaskCount=1

  CC->>FS: testConnection 500ms 建连探活
  CC->>FS: addTask 携带 taskId 与完整命令行
  FS-->>CC: 0
  FS->>FS: 追加 -farm port@controllerHost 与 -id taskId
  FS->>TC: QProcess 启动 tcomposer
  TC->>CC: taskProgress taskId step stepCount frame state
  CC->>CC: 累加 m_successfullSteps 或 m_failedSteps 同时累加父任务
  TC-->>FS: 进程退出 返回 exitCode
  alt exitCode 为 0
    FS->>CC: taskCompleted taskId 900
    CC->>CC: 状态置 Completed 并聚合父任务
  else exitCode 非 0 且等于 888
    FS->>CC: taskCompleted taskId 888
    CC->>CC: 状态退回 Waiting
  else 其他非 0
    FS->>CC: taskCompleted taskId exitCode
    CC->>CC: 状态置 Aborted 记录 failedOnServers 并自增 failureCount
  end
  CC->>FS: removeTask 逻辑侧清理后再挑下一个 Waiting 任务
```

> 说明：`Task::run()` 中若 `QProcess::error() != QProcess::UnknownError` 或 `exitCode != 0`，实际调用的是 `m_controller->taskSubmissionError(m_id, exitCode)`；只有成功路径才调用 `taskCompleted(m_id, exitCode)`（`tfarmserver.cpp:485-511`，注意源码里 `bool ret = (errorCode != QProcess::UnknownError) || exitCode;` 的语义为真即视为失败）。两条路径在控制器端的处理结构一致（都会清理节点任务并尝试续投下一个任务）。

### 4.2 `tcomposer` 无头渲染 `.tnz` 的完整执行流

#### 4.2.1 命令行参数（`toonz/sources/tcomposer/tcomposer.cpp:599-646`，逐字）

| 声明 | 开关 | 类型 | 说明文本（原文） |
|---|---|---|---|
| `TCli::FilePathArgument srcName("srcName", "Source file")` | 位置参数 1 | `TFilePath` | `Source file` |
| `FilePathQualifier dstName("-o dstName", "Target file")` | `-o` | `TFilePath` | `Target file` |
| `RangeQualifier range` | `-range from to` 或 `-frame fr`（`RangeQualifier` 构造于 `common/tapptools/tcli.cpp:736-739`） | `int,int` | `frame range` |
| `IntQualifier stepOpt("-step n", "Step")` | `-step` | `int` | `Step` |
| `IntQualifier shrinkOpt("-shrink n", "Render scale: positive n reduces; negative n enlarges")` | `-shrink` | `int` | 同上 |
| `IntQualifier multimedia("-multimedia n", "Multimedia rendering mode")` | `-multimedia` | `int` | `Multimedia rendering mode` |
| `StringQualifier farmData("-farm data", "TFarm Controller")` | `-farm`，格式 `port@host` | `string` | `TFarm Controller` |
| `StringQualifier idq("-id n", "id")` | `-id` | `string` | `id` |
| `StringQualifier nthreads("-nthreads n", "Number of rendering threads")` | `-nthreads`，取值 `single`/`half`/`all` 或整数 | `string` | 同上 |
| `StringQualifier tileSize("-maxtilesize n", "Enable tile rendering of max n MB per tile")` | `-maxtilesize`，取值 `none`/`large`/`medium`/`small` 或整数 | `string` | 同上 |
| `StringQualifier tmsg("-tmsg val", "only internal use")` | `-tmsg` | `string` | `only internal use` |
| 动态生成：`-TOONZROOT folderpath` 与 `TEnv::getSystemPathMap()` 中每个键对应的 `-TOONZ<KEY> folderpath`（`LIBRARY`/`STUDIOPALETTE`/`FXPRESETS`/`PROFILES`/`CONFIG`/`PROJECTS`，见 `common/tapptools/tenv.cpp:42-45`） | `-TOONZxxx` | `TFilePath` | `"<KEY> path."` 或更长的自动提示文本 |

解析失败 `exit(1)`；`-nthreads`/`-maxtilesize` 非法值同样 `exit(1)`（`tcomposer.cpp:935-941`、`:959-966`）。若只给 `-TOONZROOT`，`TEnv::setArgPathValue` 会把其余派生路径自动设为它的子目录（`tenv.cpp:790-812`）。

#### 4.2.2 初始化顺序（`tcomposer.cpp:646-800`）

1. `QApplication app(argc, argv)`（`:656`）——**必须创建 QApplication**，因此 Linux 无头环境需要 `QT_QPA_PLATFORM=offscreen` 或 Xvfb。
2. `TBigMemoryManager` 安装 OOM 回调（`:673-675`）；`TThread::init()`（`:680`）。
3. `TEnv::setRootVarName("TOONZROOT")`、`TEnv::setSystemVarPrefix("TOONZ")`、`TEnv::setApplicationFileName(argv[0])`、`TEnv::initUserStuffDir()`（`:695-700`），随后 `QCoreApplication::setOrganizationName("OpenToonz")`、`setApplicationName(TEnv::getApplicationName())`（`:701-705`）。
4. 回填 `-TOONZxxx` 路径参数到 `TEnv::setArgPathValue`（`:707-714`）；`TSystem::hasMainLoop(true)`（`:716`）。
5. **最早时机解析 `-tmsg`**：扫描 `argv`，命中即 `TMsgCore::instance()->connectTo(argv[i+1])`，否则 `connectTo("")`（`:721-731`）。
6. 校验 `TEnv::getStuffDir()` 存在，否则 `fatalError`（`:731-738`）——`fatalError` 在 Windows 上 `exit(1)`，非 Windows 走 `abort()`（`:125-135`）。
7. 日志：`<stuffdir>/toonzfarm/tcomposer.log`，`TUserLogAppend`（`:739-742`）。
8. 环境：`Preferences::instance()` 载入度量单位、`TMeasureManager::addCameraMeasures(getCurrentCameraSize)`（`:744-748`）；`ToonzFolder::getProjectsFolders()` 逐个 `TProjectManager::addProjectsRoot`（`:750-753`）；`library` 目录设置给 `TRasterImagePatternStrokeStyle`/`TVectorImagePatternStrokeStyle`/`TVectorBrushStyle`/`TPalette`/`TImageStyle`（`:755-760`）；`TImageCache::setRootDir(<cache root 或 stuff/cache>)`（`:762-763`）。
9. 农场参数解析：`TaskId = idq.getValue()`；`-farm` 拆分 `'@'` 得 `FarmControllerPort`/`FarmControllerName`；成功则 `TFarmControllerFactory().create(name, port, &FarmController)`（`:766-784`）。
10. `while (!PluginLoader::load_entries("")) app.processEvents();`（`:786`）——加载插件（`toonzqt/pluginloader.h`），这正是必须存在 `QApplication` 事件循环的原因之一。
11. 进入 `try` 块：`Tiio::defineStd(); initImageIo(); Tiio::defineStd(); initSoundIo(); initStdFx(); initColorFx();` 以及 `loadShaderInterfaces(libraryFolder + "shaders")`（`:791-802`）。
12. 项目与场景：`srcFilePath = TSystem::toLocalPath(srcFilePath)`；`TProjectManager::instance()->loadSceneProject(srcFilePath)`，为空则 `return -2`（`:815-832`）；用 `project->getFilePathProperties()` 配置 `TFilePath::setFilePathProperties(...)`（`:837-840`）；`TSystem::doesExistFileOrLevel` 否则 `return -2`；`new ToonzScene()`、`TImageStyle::setCurrentScene(scene)`、`scene->load(srcFilePath)`（`:844-861`）。加载时用 `TStopWatch Sw2` 计时；捕获 `TException` 时 `return -2`，捕获 `...` 时记录 "There were problems loading the scene" 但继续（`:855-880`）。

#### 4.2.3 输出路径、范围与线程/分块参数

- 输出路径：`-o` 优先；否则取 `scene->getProperties()->getOutputProperties()->getPath()`，为空则 `TFilePath("+outputs") + "$scenename.tif"`，只有目录没名字时补上场景名（`tcomposer.cpp:873-882`）；随后 `scene->decodeFilePath` 与 `TSystem::toLocalPath`。
- 帧范围/步长/缩放（`:899-942`）：场景 `outProp->getRange(scene_from, scene_to, scene_step)` 为 `(0,-1)` 时解释为整段（`scene_from=1`, `scene_to=scene->getFrameCount()`），否则 `+1` 转成 1 基；`-range` 覆盖 `r0/r1`，`-step` 覆盖 `step`，`-shrink` 覆盖 `shrink`，`-multimedia` 直接写回 `outputProperties->setMultimediaRendering(...)`。
- 线程数（`:951-971`）：`threadCounts[3] = {1, procCount/2, procCount}`，`-nthreads` 的 `single/half/all` 或数值；未指定则用 `outProp->getThreadIndex()`；最后 `tcrop(1, procCount, threadCount)`。
- 分块大小（`:973-993`）：`maxTileSizes[4] = {INT_MAX, TOutputProperties::LargeVal, MediumVal, SmallVal}`，`-maxtilesize` 的 `none/large/medium/small` 或数值；未指定则用 `outProp->getMaxTileSizeIndex()`。
- `TPassiveCacheManager::instance()->setEnabled(false)`（`:999`）——无头渲染不启用被动缓存落盘。

#### 4.2.4 渲染执行：`MovieRenderer` vs `MultimediaRenderer`

`generateMovie()`（`tcomposer.cpp:520-587`）：

- 入参 `r0,r1` 转为 0 基并夹到 `[0, scene->getFrameCount()-1]`；`currentCameraSize` 记录相机宽度供度量单位回调使用；`TSystem::touchParentDir(fp)` 预建输出目录（`:524-545`）。
- Windows 下若输出扩展名为 `avi`，用 `AviCodecRestrictions::canWriteMovie(...)` 预检分辨率与编码器兼容性，不通过则 `exit(1)`（`:548-563`）。
- 时间拉伸：`timeStretchFactor = stretchFrom / stretchTo`，`numFrames = (r1-r0+1)/timeStretchFactor`（`:570-579`）。
- **多媒体路径**（`multimediaRender != 0`，`:586-618`）：
  - 构造 `MultimediaRenderer multimediaRenderer(scene, fp, multimediaRender, threadCount)`；
  - 从 `outputSettings.getRenderSettings()` 取 `rs`，设置 `rs.m_maxTileSize = maxTileSize`、`rs.m_shrinkX/Y = shrink`，`setRenderSettings(rs)`、`setDpi(cameraXDpi, cameraYDpi)`、`enablePrecomputing(true)`；
  - 逐帧 `addFrame(r)`；监听器 `MyMultimediaRenderListener` 的 `frameCount` 为 `getFrameCount() * getColumnsCount()`（源码注释明确这是上界估计）；
  - `multimediaRenderer.start()` 后**不进入 `exec()`**，而是立刻把 `(frameCount, frameCount)` 作为 `framePair` 返回。
- **常规电影路径**（`:638-686`）：
  - 构造 `MovieRenderer movieRenderer(scene, fp, threadCount, false)`（第 4 参为 stereo 占位）；
  - `setRenderSettings`/`setDpi`/`enablePrecomputing(true)`；
  - 监听器 `MyMovieRenderListener(fp, tceil(numFrames/step), renderCompleted, rs.m_stereoscopic)`；
  - 逐帧 `buildSceneFx(scene, scene->getXsheet(), r, which, shrink, false)` 生成 `TFxPair`；若 `rs.m_fieldPrevalence != NoField` 则用 `r + 0.5*timeStretchFactor` 生成 `fx.m_frameB`；若立体相机则通过 `scene->shiftCameraX(±rs.m_stereoscopicShift)` 生成 B 眼（`:654-679`）；
  - `movieRenderer.start()` 后调用 `QCoreApplication::instance()->exec()`，主线程停在事件循环里直到 `MyMovieRenderListener::onSequenceCompleted()` 调用 `quit()`（`:681-684`、`:335-338`）。

**进度回传的三条通道**（`MyMovieRenderListener::onFrameCompleted/onFrameFailed`，`:288-345`；`MyMultimediaRenderListener`，`:380-427`）：

1. 本地：`std::cout` 输出 `"<file> computed"` / `"<file> failed[: <msg>]"`（多媒体格式为 `"<file>, column <c>, frame <f> computed"`）；同时写 `TUserLogAppend`；
2. 提交方 GUI：`DVGui::info(...)` 经 `TMsgCore` 走 TCP 10545 推送（未连接则静默失败）；
3. 农场：若 `FarmController` 非空，调用 `FarmController->taskProgress(TaskId, completed+failed, m_frameCount, frame+1, FrameDone|FrameFailed)`；连接失败时打印 `"Unable to connect to <port>@<name>"` 到 stdout 与日志，但**不中断渲染**。

**退出码**：
- `return 0`：正常完成且 `framePair.first == framePair.second`；
- `return -1`：电影路径下完成帧数不等于期望帧数（`:1027-1028`）；多媒体路径下 `framePair` 恒等，故即使有帧失败也返回 0（`:613-616`）；
- `return -2`：找不到项目、场景文件不存在、场景加载抛 `TException`（`:828-830`、`:839`、`:858`）；
- `exit(1)`：命令行解析失败、`-nthreads`/`-maxtilesize` 非法、AVI 编码限制不满足、Windows 上 `fatalError`；
- `exit(2)`：`tcomposerRunOutOfContMemHandler`（`:227-232`）。

#### 4.2.5 序列图

```mermaid
sequenceDiagram
  autonumber
  participant CLI as 调度器或用户
  participant TC as tcomposer
  participant ENV as TEnv 与 TProjectManager
  participant SC as ToonzScene
  participant MR as MovieRenderer
  participant LS as MyMovieRenderListener
  participant FC as TFarmController

  CLI->>TC: tcomposer scene.tnz -o out.tif -range 1 48 -step 1 -nthreads all -farm 8000@host -id 12 -tmsg 10.0.0.5
  TC->>TC: TCli::Usage::parse 与 QApplication 创建
  TC->>ENV: setRootVarName TOONZROOT 与 initUserStuffDir
  TC->>TC: TMsgCore::connectTo 10.0.0.5 端口 10545
  TC->>TC: Tiio::defineStd 与 initImageIo 与 initSoundIo 与 initStdFx 与 initColorFx
  TC->>ENV: loadSceneProject 与 setFilePathProperties
  TC->>SC: new ToonzScene 与 scene.load
  TC->>TC: 解析 range step shrink multimedia nthreads maxtilesize
  TC->>MR: setRenderSettings setDpi enablePrecomputing
  TC->>MR: addFrame 逐帧 buildSceneFx
  TC->>LS: addListener
  TC->>MR: start 后进入 QCoreApplication::exec
  loop 每帧
    MR->>LS: onFrameCompleted frame
    LS->>FC: taskProgress taskId step stepCount frame FrameDone
    LS->>CLI: stdout 输出 file computed
  end
  MR->>LS: onSequenceCompleted
  LS->>TC: QCoreApplication::quit
  TC-->>CLI: 退出码 0 或 1 或 2 或 返回 -1 或 -2
```

### 4.3 `tcleanup` 批处理清稿管线与 `tconverter` 格式转换管线

#### 4.3.1 `tcleanup`（源码 `toonz/sources/tcleanupper/tcleanupper.cpp`）

命令行参数（`:548-563`，逐字）：

| 声明 | 开关 | 类型 | 原文说明 |
|---|---|---|---|
| `FilePathArgument srcName("tnzFile", "Scene file")` | 位置参数 | `TFilePath` | `Scene file` |
| `SimpleQualifier selectedOnlyOption("-onlyvisible", "Selected column only")` | `-onlyvisible` | 布尔开关 | `Selected column only` |
| `SimpleQualifier overwriteAllOption("-overwriteAll", "Overwrite all already cleanupped frames")` | `-overwriteAll` | 布尔开关 | 同上 |
| `SimpleQualifier overwriteNoPaintOption("-overwriteNoPaint", "Overwrite only no-paint levels of already cleanupped frames")` | `-overwriteNoPaint` | 布尔开关 | 同上 |
| `StringQualifier farmData("-farm data", "TFarm Controller")` | `-farm`（`port@host`） | `string` | `TFarm Controller` |
| `StringQualifier idq("-id n", "id")` | `-id` | `string` | `id` |
| `StringQualifier tmsg("-tmsg n", "Internal use only")` | `-tmsg` | `string` | `Internal use only` |

（文件头注释 `// usage: tcleanup filename.tnz [-selected][-overwrite]` 是过时的，`:489`。）

初始化流程（`:493-606`）：`QApplication`（`:494`，故同样需要 QPA 平台插件）→ `TEnv` 三件套 + `initUserStuffDir()`（`:497-501`）→ `QCoreApplication` 组织/应用名（`:503-506`）→ `TSystem::hasMainLoop(false)`（`:508`）→ `-tmsg` 扫描并 `TMsgCore::connectTo`（`:509-520`）→ 校验 `TEnv::getStuffDir()`（`fatalError`，`:522-528`）→ 日志 `<stuffdir>/toonzfarm/tcleanup.log`（`:530-532`）→ `ToonzFolder::getProjectsFolders()` + `addProjectsRoot`（`:534-537`）→ library 目录、`TImageCache::setRootDir`（`:539-546`）→ 解析 CLI → `-farm` 拆 `port@host` 并 `TFarmControllerFactory` 创建控制器（`:565-584`）→ `initImageIo()` 与 `Tiio::defineStd()`（`:586-588`，顺序与 `tconverter` 相反）→ `TProjectManager::loadSceneProject(srcName)`（`:591`）→ `TFilePath::setFilePathProperties`（`:602-606`）。

清稿参数与输入分派（`:608-672`）：
- 输入若后缀为 `cln`，走"清稿设置文件"路径：`loadSceneProject(fp)` → `scene->setProject(...)` → `TFilePath tifImagePath = fp.withType("tif")`（不存在则尝试 `<name>..tif`）→ `scene->loadLevel(tifImagePath)` → `scene->getXsheet()->exposeLevel(0, 0, xl, dummy)`；
- 否则按 `.tnz` 场景：`scene->loadNoResources(fp)`，失败 `return -3`。

核心数据流：
1. `searchLevelsToCleanup(scene, selectedOnly)`（`:242-305`）遍历 Xsheet 及其子 Xsheet，收集类型为 `TZP_XSHLEVEL`（带 `scannedPath`）、`TZI_XSHLEVEL`、`OVL_XSHLEVEL` 的 `TXshSimpleLevel` 与帧集合；`-onlyvisible` 时跳过不可见列且 `setDirtyFlag(false)`。
2. 对每个 level：`settingsFile = (scannedPath 为空 ? path : scannedPath)` 经 `decodeFilePath` 与 `withNoFrame().withType("cln")` 得到 `.cln`，存在则 `loadSettings(settingsFile, params)`，否则 `restoreGlobalSettings(params)`（`:687-699`）。
   - `loadSettings()`（`:76-101`）会处理 `version` 标签并 `TIStream::setVersion`，然后 `cp->loadData(*is, true)` 反序列化 `CleanupParameters`（类声明在 `include/toonz/cleanupparaneters.h`，注意文件名拼写）；`restoreGlobalSettings()` 用全局快照 `GlobalParameters` 复位（`:105-110`）。
   - `params` 来自 `scene->getProperties()->getCleanupParameters()`（`:390-391`、`:416`、`:680`），并 `TCleanupper::instance()->setParameters(params)`（`:701`）。
3. 目标路径与覆写策略（`:710-756`）：`targetPath = params->getPath(scene)` 目录下的同名 level（线处理模式统一 `.tlv`）；如果目标已存在、`Preferences::isSaveUnpaintedInCleanupEnable()` 为真且给了 `-overwriteNoPaint`，则把原图搬到 `<dir>/nopaint/<name>_np.<ext>` 并把 `targetPath` 指向 `nopaint/...`，设置 `isReCleanup = true`，`overwrite = true`（`nopaint` 目录创建失败直接 `return 0`，`:749`）。
4. 线处理模式设置调色板与路径：`xl->makeTlv(targetPath)` 或 `setPath`、`setPalette(TCleanupper::instance()->createToonzPaletteFromCleanupPalette())`（`:759-767`）；非线处理模式则 `setScannedPath(xl->getPath())` + `setPath(...)`（`:768-771`）。
5. `cleanupLevel(xl, fidsInXsheet, scene, overwrite, m_userLog)`（`:386-483`）：
   - `prepareToCleanup(...)` 强制 `subsampling = 1` 并失效帧（`:196-213`）；
   - 遍历帧：若 `status & TXshSimpleLevel::Cleanupped` 且 `overwrite == false` 则 `skipped`（`:409-415`）；
   - `xl->getFrameToCleanup(fid, toBeLineProcessed)` 取原图（`:419`）；
   - 非线处理：`cl->process(original, false, ri, false, true, true, nullptr, ri->getRaster())` + `updater.update(fid, ri)`（`:427-443`）；
   - 线处理：首帧取 DPI（全零则用 level 属性 DPI）并 `cl->setSourceDpi(dpi)`；`cpi = cl->process(original, firstImage, resampledImage)`；`timage = cl->finalize(cpi, true)`；首帧追加默认清稿调色板（`addCleanupDefaultPalette`，读取 `studiopalette/Global Palettes/Default Palettes/Cleanup_Palette.tpl`，`:309-373`）；`setFrame` + `LevelUpdater::update` + `setFrameStatus(fid, status | Cleanupped)` + `invalidateFrame(fid)`；`delete cpi`（`:444-481`）。
6. 清稿后备份（`:779-825`）：开启 `isSaveUnpaintedInCleanupEnable()` 且非重清稿时，将 `actualTargetPath` 拷到 `nopaint/<name>_np.<ext>`，并把同名 `.tpl` 一并拷贝到 `nopaint`。
7. 收尾（`:829-856`）：`restoreGlobalSettings(params)`；`cln` 输入不保存场景直接 `return 0`；`.tnz` 输入则 `scene->save(fp)`（保存失败只记日志、不改变退出码），`TImageCache::clear(true)`，`DVGui::info("Cleanup Done.")`，`return 0`。

返回值：`0` 正常；`-2` 项目加载失败（注意 `:593-597` 分支在判空后仍解引用 `project->getName()`，属既有缺陷）；`-3` 场景或 `.cln` 加载失败；`exit(1)` 仅参数解析失败与 Windows `fatalError`。

**与农场的联动**：`tcleanup` 只解析 `-farm` 并创建 `TFarmController` 对象（`:565-584`），**并未像 `tcomposer` 那样上报 `taskProgress`**；文件名中的 `m_id`/`TaskId` 赋值后未再使用。农场侧的 `tfarmserver` 通过 `getCommandLine()` 下发 `-overwriteAll`/`-overwriteNoPaint`/`-onlyvisible`（`tfarmtask.cpp:96-103`），而 `TFarmTask::m_isComposerTask == false` 时命令行不含 `-range/-step/-shrink/-multimedia`。控制器对这类任务只以"进程退出码"判定成功（`runcasm` 除外）。

#### 4.3.2 `tconverter`（源码 `toonz/sources/tconverter/tconverter.cpp`）

命令行参数（`:477-488`，逐字）：

| 声明 | 开关 | 类型 | 原文说明 |
|---|---|---|---|
| `TCli::FilePathArgument srcName("srcName", "Source file")` | 位置参数 1 | `TFilePath` | `Source file` |
| `TCli::FilePathArgument dstName("dstName", "Target file")` | 位置参数 2 | `TFilePath` | `Target file` |
| `TCli::QualifierT<TFilePath> tnzName("-s sceneName", "Scene file")` | `-s` | `TFilePath` | `Scene file` |
| `TCli::RangeQualifier range` | `-range from to` / `-frame fr` | `int,int` | `frame range` |
| `TCli::IntQualifier width("-w width", "Image width")` | `-w` | `int` | `Image width` |

注册顺序为 `srcName + dstName + width + tnzName + range`（`:484`）。

启动（`:459-496`）：Linux/FreeBSD 用 `QGuiApplication`，其他非 Win/非 macOS 用 `QCoreApplication`（`:460-466`）；`TEnv` 三件套 + `initUserStuffDir()`；`Tiio::defineStd()`、`TSystem::hasMainLoop(false)`、`initImageIo()`。**不使用** `TProjectManager`、`TLogger`、`TMsgCore`、`DVGui`。

主流程（`:500-593`）：
1. 源文件不存在 → 打印 `"<name> level doesn't exist."` 并 `exit(1)`；目标扩展名为空时尝试用 `getName()` 兜底，仍为空 `exit(1)`；目标缺父目录时改为源同目录。
2. 若给 `-s scene.tnz`：要求后缀为 `tnz`，`ToonzScene::loadTnzFile(tnzFilePath)`，取 `getOutputProperties()->getRenderSettings().m_quality` 作为 `resQuality`，取 `getFileFormatProperties(ext)` 作为 `TPropertyGroup *prop`（`:532-560`）。这就是"调色板/格式属性"来源：`prop` 会直接传给 `TLevelWriterP lw(dest, prop)`（`:439`）。
3. `ext` 为 `3gp` 或 `pli` 时拒绝并 `exit(1)`（`:569-575`），因此 `convert()` 内的 `convertFromVI` 分支（`ext == "pli"`）实际不可达。
4. `convert(source, dest, range, width, prop, resQuality)`（`:370-453`）：
   - `TLevelReaderP lr(source)`；`TLevelP level = lr->loadInfo()`；`getFrameIds(range, level)` 生成帧表；
   - `doesExist(dest)` 若目标存在则**在 stdin 上交互确认** `do you want to replace it? [Y/N]`，答 `n/N` 则 `exit(1)`（`:57-80`）——批处理调用需保证目标不存在；
   - `-w` 指定时 `aff = TScale(width / imgLx)`；
   - `resQuality` 映射到 `TRop::ResampleFilterType`（共 17 种，`Standard→Triangle`、`Improved→Hann2`、`High→Hamming3`、`Mitchell/Cubic5/Cubic75/Cubic1/Hann2/Hann3/Hamming2/Hamming3/Lanczos2/Lanczos3/Gauss/ClosestPixel/Bilinear`，`:398-436`）；
   - 按源类型分派：非 `tlv/pli` 源 → 目标为 `tlv` 时 `convertFromFullRasterToCm`（生成 `TRasterCM32P` + 新建 `TPalette`，并把调色板写到 `lw->getFilePath().withNoFrame().withType("tpl")`，`:304-357`），否则 `convertFromFullRaster`（`TRop::resample`/`TRop::convert` 到 `TRaster32P`，`:263-292`）；`tlv` 源 → `convertFromCM`（`TRasterImageP(ras)` + `setDpi`，`:138-184`）；`pli` 源 → `convertFromVI`（`TVectorImage` 按 `width` 缩放、`TOfflineGL` 光栅化，`:197-251`）。
5. 返回：成功 `return 0`；捕获 `TException`/`std::exception`/`...` 均打印后 `return -1`（`:577-589`）；注意**单帧转换异常被内层 `catch(...)` 吞掉只打印 `"Frame N: conversion failed!"`，不改变最终退出码**。

#### 4.3.3 清稿/转换时序

```mermaid
sequenceDiagram
  autonumber
  participant CALLER as 农场节点或批处理脚本
  participant CL as tcleanup
  participant CORE as TCItools 核心库
  participant SC as ToonzScene
  participant CV as tconverter
  participant RW as TLevelReader 与 TLevelWriter

  CALLER->>CL: tcleanup scene.tnz -onlyvisible -overwriteNoPaint -farm 8000@host -id 15
  CL->>CL: QApplication 与环境初始化与 initImageIo
  CL->>SC: loadNoResources 与 searchLevelsToCleanup
  loop 每个待清稿 level
    CL->>CORE: loadSettings 读取 cln 得到 CleanupParameters
    CL->>CORE: TCleanupper::setParameters 与 setSourceDpi
    loop 每帧
      CL->>CORE: getFrameToCleanup 与 process 与 finalize
      CL->>CL: LevelUpdater update 与 setFrameStatus Cleanupped
    end
    CL->>CL: 备份到 nopaint 目录可选
  end
  CL->>SC: scene.save scene.tnz
  CL-->>CALLER: 退出码 0 或 -2 或 -3

  CALLER->>CV: tconverter in.tlv out.png -range 1 10 -w 1920 -s scene.tnz
  CV->>CV: QGuiApplication 与 TEnv 与 Tiio::defineStd 与 initImageIo
  CV->>RW: TLevelReaderP(loadInfo) 与 getFrameIds
  CV->>CORE: 按 resQuality 映射 TRop::ResampleFilterType
  CV->>RW: TLevelWriterP(dest, prop) 与 getFrameWriter
  loop 每帧
    CV->>CORE: convertFromCM 或 convertFromFullRaster 或 convertFromFullRasterToCm
    CV->>RW: setDpi 与 save
  end
  CV-->>CALLER: 退出码 0 或 -1
```

---

## 5. 关键类与源码文件索引

| 子模块 | 核心类/函数 | 源码路径 | 职责 |
|---|---|---|---|
| tfarm（任务模型） | `TFarmTask`、`TFarmTask::Dependencies`、`TFarmTaskGroup`、`getCommandLinePrgName/getCommandLineArguments/parseCommandLine/loadData/saveData` | `toonz/sources/toonzfarm/tfarm/tfarmtask.cpp`、`toonz/sources/include/tfarmtask.h` | 任务元数据、命令行生成与反向解析、分块、持久化标签 `ttask`/`ttaskgroup` |
| tfarm（控制器代理） | `Controller`（匿名命名空间）、`TFarmControllerFactory::create`、`loadControllerData` | `toonz/sources/toonzfarm/tfarm/tfarmcontroller_c.cpp`、`toonz/sources/include/tfarmcontroller.h` | 把 `TFarmController` 接口翻译为 CSV 文本命令并发出 |
| tfarm（服务器代理） | `FarmServerProxy`（匿名命名空间）、`TFarmServerFactory::create` | `toonz/sources/toonzfarm/tfarm/tfarmserver_c.cpp`、`toonz/sources/include/tfarmserver.h` | 把 `TFarmServer` 接口翻译为 CSV 文本命令 |
| tfarm（服务器桩） | `TFarmServerStub`、`TFarmServerStub::Imp::execute` | `toonz/sources/toonzfarm/tfarm/tfarmserverstub.cpp` | 将 `TFarmServer` 包装为可监听端口的 `TFarmExecutor` |
| tfarm（协议） | `TFarmProxy::sendToStub`、`TFarmProxy::extractArgs`、`CantConnectToStub` | `toonz/sources/toonzfarm/tfarm/tfarmproxy.cpp`、`toonz/sources/toonzfarm/include/tfarmproxy.h` | 单次连接、发送、接收回包；逗号分参 |
| tfarm（协议） | `TFarmExecutor::onReceive`、`extractArgs` | `toonz/sources/toonzfarm/tfarm/tfarmexecutor.cpp`、`toonz/sources/toonzfarm/include/tfarmexecutor.h` | 服务端命令拆分与回包 |
| tfarm（传输） | `TTcpIpClient::connect/disconnect/send/readData` | `toonz/sources/toonzfarm/tfarm/ttcpipclient.cpp`、`toonz/sources/include/ttcpip.h` | 客户端套接字与 `#$#THS01.00` 帧 |
| tfarm（传输） | `TTcpIpServer`、`TTcpIpServerImp::readData`、`DataReader`、`DataReceiver`、`establish` | `toonz/sources/toonzfarm/tfarm/ttcpipserver.cpp` | 监听线程、每连接一线程、`shutdown` 识别、`sendReply` |
| tfarm（服务） | `TService`、`TService::instance/run/install/remove/setStatus` | `toonz/sources/toonzfarm/tfarm/service.cpp`、`toonz/sources/toonzfarm/include/service.h` | 跨平台服务/控制台运行抽象 |
| tfarm（日志） | `TUserLog`、`TUserLogAppend`、`TUserLog::info/warning/error` | `toonz/sources/toonzfarm/tfarm/tlog.cpp`、`toonz/sources/toonzfarm/include/tlog.h` | 文件或 stdout 日志 |
| tfarm（未构建遗留） | `TServerProxy`、`TBaseServer` | `toonz/sources/toonzfarm/tfarm/tserverproxy.cpp`、`toonz/sources/toonzfarm/tfarm/tbaseserver.cpp`、`toonz/sources/toonzfarm/include/tserverproxy.h`、`tbaseserver.h` | 早期 Winsock/`iostream.h` 实现，未列入 `tfarm/CMakeLists.txt` |
| tfarmcontroller | `CtrlFarmTask`、`FarmServerProxy`、`TaskId`、`FarmController`、`TaskStarter`、`ServerInitializer`、`ConnectionTest`、`ControllerService`、`main` | `toonz/sources/toonzfarm/tfarmcontroller/tfarmcontroller.cpp` | 调度中心全部逻辑 |
| tfarmserver | `FarmServer`、`Task`、`FarmServerService`、`getExeName`、`loadDiskMountingPoints/mountDisks/unmountDisks`、`main` | `toonz/sources/toonzfarm/tfarmserver/tfarmserver.cpp` | 节点守护进程与子进程拉起 |
| tcomposer | `MyMovieRenderListener`、`MyMultimediaRenderListener`、`generateMovie`、`tcomposerRunOutOfContMemHandler`、`UnsetPremultiplyOptionsInPngLevels`、`main` | `toonz/sources/tcomposer/tcomposer.cpp` | 无头渲染与进度上报 |
| tcomposer（未构建） | `tests.cpp`、`stub.cpp` | `toonz/sources/tcomposer/tests.cpp`、`toonz/sources/tcomposer/stub.cpp` | 不在 CMake 源列表内 |
| tcleanupper | `fatalError`、`loadSettings`、`restoreGlobalSettings`、`prepareToCleanup`、`searchLevelsToCleanup`、`addCleanupDefaultPalette`、`cleanupLevel`、`main` | `toonz/sources/tcleanupper/tcleanupper.cpp` | 批处理清稿 |
| tcleanupper（依赖类） | `TCleanupper`、`CleanupPreprocessedImage`、`CleanupParameters` | `toonz/sources/include/toonz/tcleanupper.h`、`toonz/sources/include/toonz/cleanupparaneters.h` | 清稿核心与参数序列化 |
| tconverter | `getFrameIds`、`doesExist`、`convertFromCM`、`convertFromVI`、`convertFromFullRaster`、`convertFromFullRasterToCm`、`convert`、`main` | `toonz/sources/tconverter/tconverter.cpp` | 格式转换 |
| t32bitsrv | `ServerThread`、`main` | `toonz/sources/t32bitsrv/main.cpp` | 32 位守护进程入口 |
| t32bitsrv（MOV） | `mov_io::IsQTInstalledParser`、`DefaultMovPropsParser`、`OpenMovSettingsPopupParser`、`InitLWMovParser`、`LWSetFrameRateParser`、`LWImageWriteParser`、`LWSaveSoundTrackParser`、`CloseLWMovParser`、`InitLRMovParser`、`LRLoadInfoParser`、`LREnableRandomAccessReadParser`、`LRSetYMirrorParser`、`LRSetLoadTimecodeParser`、`LRTimecodeParser`、`LRImageReadParser`、`LRImageReadSHMParser`、`CloseLRMovParser` | `toonz/sources/t32bitsrv/t32movmsg.h`、`toonz/sources/t32bitsrv/t32movmsg.cpp` | MOV 编解码 RPC 服务端 |
| t32bitsrv（3GP） | `_3gp_io::InitLW3gpParser`、`LWSetFrameRateParser`、`LWImageWriteParser`、`LWSaveSoundTrackParser`、`CloseLW3gpParser`、`InitLR3gpParser`、`LRLoadInfoParser`、`LREnableRandomAccessReadParser`、`LRImageReadParser`、`CloseLR3gpParser` | `toonz/sources/t32bitsrv/t323gpmsg.h`、`toonz/sources/t32bitsrv/t323gpmsg.cpp` | 3GP 编解码 RPC 服务端 |
| t32bitsrv（字体） | `font_io::LoadFontNamesParser`、`GetAllFamiliesParser`、`GetAllTypefacesParser`、`SetFamilyParser`、`SetTypefaceParser`、`SetSizeParser`、`GetCurrentFamilyParser`、`GetCurrentTypefaceParser`、`GetDistanceParser`、`DrawCharVIParser`、`DrawCharGRParser`、`DrawCharCMParser` | `toonz/sources/t32bitsrv/t32fontmsg.h`、`toonz/sources/t32bitsrv/t32fontmsg.cpp` | macOS 32 位字体 RPC（客户端侧源码中未见调用点） |
| tipc | `tipc::Message`、`tipc::Stream`、`tipc::MessageParser`、`tipc::DefaultMessageParser`、`tipc::Server`、`tipc::SocketController`、`tipc::ShMemReader/ShMemWriter` | `toonz/sources/include/tipc.h`、`tipcmsg.h`、`tipcsrv.h`、`tipcsrvP.h` | 消息/流/服务端分派/共享内存接口 |
| tipc | `startSlaveConnection`、`startSlaveServer`、`startBackgroundProcess`、`terminateCurrentBackgroundProcess`、`applicationSpecificServerName`、`readMessage`、`readMessageNB`、`writeShMemBuffer`、`readShMemBuffer`、`create`、`uniqueId`、`shm_maxSegmentSize/shm_set` | `toonz/sources/common/tipc/tipc.cpp` | 按需拉起子进程、连接、大块数据交换 |
| tipc | `DefaultMessageParser<SHMEM_REQUEST>`、`<SHMEM_RELEASE>`、`<TMPFILE_REQUEST>`、`<TMPFILE_RELEASE>`、`<QUIT_ON_ERROR>` | `toonz/sources/common/tipc/tipcmsg.cpp` | 默认命令：`$shmem_request`、`$shmem_release`、`$tmpfile_request`、`$tmpfile_release`、`$quit_on_error` |
| tipc | `tipc::Server` 构造/分派、`SocketController::onReadyRead` | `toonz/sources/common/tipc/tipcsrv.cpp` | 连接管理、`m_lock` 防重入、回包 |
| tipc（缓冲适配） | `t32bitsrv::BufferExchanger`、`t32bitsrv::RasterExchanger<PIXEL>`、`t32bitsrv::srvName/srvCmdlinePrg/srvCmdlineArgs` | `toonz/sources/common/tipc/t32bitsrv_wrap.cpp`、`toonz/sources/include/t32bitsrv_wrap.h` | 普通缓冲与 `TRaster` 像素在共享内存与本地内存间搬运 |
| 64 位编解码代理 | `Tiio::MovWriterProperties`、`TLevelWriterMov`、`TLevelReaderMov`、`IsQuickTimeInstalled` | `toonz/sources/image/mov/tiio_mov_proxy.cpp`、`toonz/sources/image/mov/tiio_mov_proxy.h` | 把 MOV 操作转为 `tipc` RPC |
| 64 位编解码代理 | `TLevelWriter3gp`、`TLevelReader3gp` | `toonz/sources/image/3gp/tiio_3gp_proxy.cpp`、`toonz/sources/image/3gp/tiio_3gp_proxy.h` | 3GP 代理 |
| 64 位编解码代理 | `openMovSettingsPopup` | `toonz/sources/common/tiio/movsettings.cpp` | 通过 `_main` 端点弹出 32 位 MOV 设置对话框 |
| 主程序农场集成 | `TFarmStuff::getTFarmController/getControllerData/getGlobalRoot/setGlobalRoot`、`GRootEnvVar("TFarmGlobalRoot")` | `toonz/sources/toonz/tfarmstuff.cpp`、`toonz/sources/toonz/tfarmstuff.h` | 主程序读取 `config/controller.txt` 建立控制器代理 |
| 主程序农场集成 | `BatchesController`、`TaskRunner`、`NotifyMessage`、`MyLocalController`、`MyLocalControllerController` | `toonz/sources/toonz/batches.cpp`、`toonz/sources/toonz/batches.h` | 本地/远程双模式任务树与提交、`m_farmIdsTable` 映射 |
| 主程序农场集成 | `TaskSheet::update/updateChunks`、`TasksViewer`、`TaskTreeModel` | `toonz/sources/toonz/tasksviewer.cpp` | 任务面板、分块设置与进度显示 |
| 主程序农场集成 | `BatchServersViewer` | `toonz/sources/toonz/batchserversviewer.cpp` | 服务器状态/启停面板 |
| 消息回传 | `TMsgCore::openConnection/send/connectTo`、`DVGui::info/warning/error` | `toonz/sources/common/tmsgcore.cpp`、`toonz/sources/include/tmsgcore.h` | `-tmsg` 通道，TCP 端口 `10545` |
| 缩略图扩展 | `CToonzThumbnailProvider`、`DllGetClassObject`、`DllRegisterServer` | `toonz/sources/toonzpreview/toonzpreview.cpp`、`toonz/sources/toonzpreview/toonzpreview.h` | Windows Shell 缩略图 COM DLL |

---

## 6. 二次开发与部署指南

### 6.1 如何自定义渲染农场任务类型

农场任务类型的全部"可扩展点"集中在三处：任务命令行拼接（`TFarmTask`）、调度中心命令入口（`FarmController::execute`）与节点进程拉起（`tfarmserver.cpp` 的 `Task::run` / `FarmServer::addTask`）。建议按以下步骤落地：

1. **定义任务数据**。两种路线：
   - 复用 `TFarmTask`，只新增命令行开关。改动点是 `TFarmTask::getCommandLineArgumentsList()`（`tfarmtask.cpp:540-592`，UI 本地执行用）与 `getCommandLineArguments()`（`:484-539`，农场传输用）两处必须**同步**新增开关，并在 `parseCommandLine()`（`:406-479`）里补解析分支——注意该函数末尾是 `else assert(false);`，任何未识别开关都会在 Debug 构建触发断言；同时把新字段加入 `saveData`/`loadData`（`:272-403`）与 `operator==`（`:240-270`）。
   - 需要独立字段/控制器端额外状态时，继承 `TFarmTask`。控制器端已有成功范例 `CtrlFarmTask`（`tfarmcontroller.cpp:202`），它新增了 `m_serverId`、`m_subTasks`、`m_toBeDeleted`、`m_failureCount`、`m_failedOnServers`，并配套实现 `loadData/saveData` 与独立的 `TPersistDeclaration`（`tfarmcontroller.cpp:238-247`，标签名 `tfarmtask`）。新子类必须注册自己的 `TPersistDeclaration`，否则 `tasks.txt` 反序列化无法重建对象。
2. **扩展控制器命令**。在 `FarmController::execute()`（`tfarmcontroller.cpp:809`）的 `if/else if` 链中新增 `argv[0]` 分支（建议沿用带签名的命名约定，如 `addTask@TFarmTask_2`），并在 `tfarmcontroller_c.cpp` 的 `Controller` 里补对应发包函数（`TFarmController` 是纯虚接口 `include/tfarmcontroller.h:76-132`，新增抽象方法需同步修改 `Controller`、`FarmController`、`MyLocalController`（`toonz/batches.cpp:1032`）三处实现，以及 `TMessage`-based 本地桩）。
3. **新任务类型的分块与聚合**。若新任务也需要分块，直接复用 `TFarmTaskGroup::changeChunkSize()` 模式：子任务 id 用 `<id>.<序号>`、`m_parentId = id`、`m_stepCount` 设为本块帧数；控制器侧的父子聚合完全依赖 `m_parentId`（`taskCompleted`、`taskSubmissionError` 中扫描 `parentTask->m_subTasks` 推父状态，`tfarmcontroller.cpp:1857-1930`、`:1750-1800`）。若希望控制器端编号与客户端不同（控制器用 0 基 `id + "." + i`，客户端 `TFarmTaskGroup` 用 1 基两位零填充），以控制器 `getTasks(parentId, ...)` 返回值为准，`BatchesController::start()` 正是这样建立 `m_farmIdsTable` 映射的（`batches.cpp:115-122`）。
4. **节点侧进程拉起与命令行注入**。三种注入点：
   - 通用：让任务类型走 `Task::run()` 的默认路径，即命令行首 token 由 `m_cmdline.split(" ")` 解析后交给 `QProcess`（`tfarmserver.cpp:391-505`）；注意 `getExeName(bool isComposer)`（`:375-389`）会按平台把首 token 重映射为 `tcomposer[.exe]` 或 `tcleanup[.exe]` 或 macOS bundle 内绝对路径，因此新可执行文件名若不在 `tcomposer`/`tcleanup` 关键字内，需要扩展这个映射。
   - 追加参数：在 `FarmServer::addTask()`（`:593-631`）按命令特征追加参数，仿照 `tcomposer` 分支追加 `-farm <port>@<controllerHost> -id <id>`、`runcasm` 分支追加 `-logfile/-ac/-ac_args`、`zrender` 分支追加 `-taskid <id>`。
   - 进度回传：若新可执行程序要上报帧进度，让它使用 `-farm <port>@<host>` 与 `-id <id>`，并按 `taskProgress,<id>,<step>,<stepCount>,<frame>,<state>` 的 CSV 格式发往控制器端口（`tfarmcontroller_c.cpp:342-357`、`tfarmcontroller.cpp:995-1004`）。成功/失败由 `FarmServer` 的进程退出码决定，`exitCode == 0` 才发 `taskCompleted`（`tfarmserver.cpp:485-505`）；`RENDER_LICENSE_NOT_FOUND`（888）有专门语义（退回 `Waiting`，`tfarmcontroller.cpp:1871-1873`），新任务类型若复用该码要确认语义一致。
5. **平台与脚本任务**。若新任务是外部脚本（如 `.bat`/shell），可仿照 `isAScript` 钩子（当前 `tfarmcontroller.cpp:194-196` 恒返回 `false`，并在 `taskCompleted` 中以它为条件把 `m_successfullSteps` 补齐）与 `runcasm` 的特殊判定（`:1850-1857`）。
6. **调试手段**：控制器/节点日志通过 `TUserLog` 输出，`-console` 模式下直达 stdout（`tfarmcontroller.cpp:2237-2240`、`:2312-2320`；`tfarmserver.cpp:907-919`）。由于协议是纯文本，可以用 `nc`/`socat` 直接构造一帧测试：`printf '#$#THS01.00%s#$#THE%s' "${#payload}" "$payload" | nc host port`，payload 形如 `getServers` 或 `queryServerInfo,<ip>`。注意服务端会以同样的帧头回包且发完即半关闭连接。

### 6.2 在 CI / 无头 Linux 服务器中调用 `tcomposer` 批量渲染

#### 6.2.1 前置条件与环境

```bash
# 1) 构建安装布局（install 后）：<prefix>/bin/{OpenToonz,tcomposer,tcleanup,tconverter,tfarmcontroller,tfarmserver}
#    以及 stuff 目录：<prefix>/share/opentoonz/stuff
export TOONZROOT=/opt/opentoonz/share/opentoonz/stuff
# 或者逐个覆盖系统路径（qualifier 名称即 TOONZ + 键名）：
#   -TOONZPROJECTS  -TOONZLIBRARY  -TOONZSTUDIOPALETTE
#   -TOONZFXPRESETS -TOONZPROFILES -TOONZCONFIG
# 2) tcomposer 实例化的是 QApplication，必须提供 QPA 平台插件
export QT_QPA_PLATFORM=offscreen
#    若 offscreen 插件缺失或行为异常，改用虚拟帧缓冲：
#    xvfb-run -a -s "-screen 0 1920x1080x24" tcomposer ...
# 3) 清理上一次渲染缓存（tcomposer 不启用被动缓存，但会写 stuff/cache）
```

要点与源码依据：

- `TEnv::getStuffDir()` 校验失败会走 `fatalError`：Windows 是 `exit(1)`，**非 Windows 是 `abort()`（信号 SIGABRT，退出码 134）**（`tcomposer.cpp:125-135`、`:731-738`）。CI 中务必先确保 `TOONZROOT` 指向存在且可读的 `stuff` 目录。
- `tcomposer` 使用 `QApplication`（`tcomposer.cpp:656`），并且会执行 `PluginLoader::load_entries("")` 与 `app.processEvents()`（`:786`），因此无 `DISPLAY` 且未设 `QT_QPA_PLATFORM=offscreen` 时会因无法连接 X 服务器而失败。
- 日志固定写到 `<stuffdir>/toonzfarm/tcomposer.log`（`TUserLogAppend`，`:739-742`），CI 可据此归档每次渲染的 `Threads count`、`Raster Allocation Peak/Mean`、`Compositing completed in N seconds` 等行。
- 项目解析依赖 `ToonzFolder::getProjectsFolders()` 与 `TProjectManager::loadSceneProject(srcFilePath)`（`:750-753`、`:819`），因此场景里引用的项目必须能在当前机器按同样相对/绝对规则解析；跨机器时由 `TFarmTask` 的 `TSystem::toUNC` 与 `TSystem::toLocalPath` 负责路径形态转换（`tfarmtask.cpp:485-489`，`tcomposer.cpp:807-811`、`:896-900`）。

#### 6.2.2 可直接参考的命令

```bash
# 单段渲染：输出 .tif 序列，指定范围/步长/缩放/线程/分块
QT_QPA_PLATFORM=offscreen TOONZROOT=$TOONZROOT \
  tcomposer /data/shows/ep01/scenes/ep01_sh010.tnz \
    -o /data/renders/ep01/sh010/ep01_sh010.tif \
    -range 1 240 -step 1 -shrink 1 \
    -nthreads all -maxtilesize medium

# 只渲染偶数帧（步长 2），半线程
tcomposer scene.tnz -o out.tif -range 1 240 -step 2 -nthreads half

# 输出多媒体（多列合成，例如 3D/立体），退出码恒为 0（见 4.2.4 说明）
tcomposer scene.tnz -o out.tif -multimedia 1 -nthreads all

# 明确覆盖系统路径与目标目录
tcomposer scene.tnz -TOONZROOT /opt/opentoonz/share/opentoonz/stuff \
  -TOONZPROJECTS /data/shows/ep01/projects -o out.tif

# 本地起一套单机农场（控制器 + 节点，均前台控制台模式）
tfarmcontroller -console &
tfarmserver -console &

# 交叉校验单帧结果
tconverter out.0001.tif /tmp/check.png -frame 1 -w 960 -s scene.tnz
```

#### 6.2.3 多进程分块与参数调优

- **分块策略**：外部调度器最稳妥的做法是"按 `-range a b` 切段、每段独立进程"。每段的 `MovieRenderer` 会独立初始化 `TImageCache`、独立申请线程，段内进度由 `-nthreads` 与 `-maxtilesize` 控制。若走农场，等价行为由 `TFarmTaskGroup` 的 `m_chunkSize` 实现（`tfarmtask.cpp:681-723`）。
- **线程数**：`-nthreads` 支持 `single`=1、`half`=cpu/2、`all`=cpu（`threadCounts[3]`，`tcomposer.cpp:953-954`），也可给正整数；最终被 `tcrop(1, procCount, threadCount)` 夹紧（`:969`）。在容器里 `TSystem::getProcessorCount()` 可能反映宿主机核数，CI 建议显式给数字而不是 `all`。
- **分块/图块大小**：`-maxtilesize` 映射到 `TRenderSettings::m_maxTileSize`（`none`=INT_MAX、`large`/`medium`/`small`），影响图像缓存与单块光栅峰值；内存受限时用 `small` 可降低 `Raster Allocation Peak`（日志可见）。
- **内存与失败语义**：连续内存耗尽会 `exit(2)`；场景/项目问题 `exit(-2)`（即 254）；帧数不匹配 `exit(-1)`（即 255）；参数非法 `exit(1)`。CI 若按段重试，建议把 1/2/254 视为不可重试错误，把 255 视为"部分帧失败"并可对该段降级为逐帧重跑。
- **进度捕获**：stdout 逐帧输出 `<file> computed` 或 `<file> failed[: msg]`（`tcomposer.cpp:288-303`、`:319-345`）；多媒体模式为 `<file>, column <c>, frame <f> computed`（`:376-390`）。日志行同时进入 `tcomposer.log`。若要给 GUI 端推送，追加 `-tmsg <提交机IP>`（`tcomposer.cpp:721-731`）。
- **不要设置 `-farm` 除非确实有控制器**：`-farm` 解析要求含 `@`，否则 `UseRenderFarm` 保持 false（`:768-779`）；连通失败时 `taskProgress` 会打印 `Unable to connect to ...` 但不中断渲染。

### 6.3 扩展命令行参数与对接外部渲染调度器

#### 6.3.1 在 `tcomposer` 中扩展 `TCli` 参数

`TCli` 的 qualifier 类型见 `toonz/sources/include/tcli.h`（`QualifierT<T>` 在 `:142`、`ArgumentT<T>` 在 `:186`、`SimpleQualifier` 与 `RangeQualifier` 在 `:349-359`），实现在 `toonz/sources/common/tapptools/tcli.cpp`。扩展步骤：

1. 在 `main()` 的参数声明区（`tcomposer.cpp:600-614`）新增变量，例如：
   ```cpp
   IntQualifier samplesOpt("-samples n", "Antialiasing samples");
   StringQualifier exrOpt("-exrcompression val", "EXR compression");
   ```
   类型别名 `typedef ArgumentT<TFilePath> FilePathArgument; typedef QualifierT<TFilePath> FilePathQualifier;` 已在 `tcomposer.cpp:89-90` 定义，可直接复用。
2. 把新变量加入 `usageLine` 的拼接（`:615-616`）：`usageLine = srcName + dstName + range + stepOpt + ... + samplesOpt + exrOpt;`。注意 `usage.add(...)` 只调用一次（`:645`），所有 qualifier 必须在同一表达式或多次累加后加入。
3. 若新参数属于"系统路径"语义，可以直接依赖现有的动态生成循环（`:618-642`）：只要键在 `TEnv::getSystemPathMap()` 中（`tenv.cpp:42-45`），就会自动出现 `-TOONZ<KEY> folderpath` 参数并回填 `TEnv::setArgPathValue`。
4. 在参数消费区（range/step/shrink 解析附近，`:899-1000`）读取 `samplesOpt.isSelected()` 与 `samplesOpt.getValue()`，并对非法值按现有风格 `cout << "Qualifier 'samples': bad input" << endl; exit(1);`。
5. 若新参数影响渲染，需落到 `TRenderSettings` 或 `TOutputProperties` 上（当前写法是把 `rs.m_maxTileSize`、`rs.m_shrinkX/Y` 直接写进 `TRenderSettings`，`:594-598`、`:654-658`）。
6. **若需与农场协同，还必须改 `TFarmTask`**：在 `getCommandLineArguments()`/`getCommandLineArgumentsList()`/`parseCommandLine()` 三处补同一开关，并在 `toonz/tasksviewer.cpp` 的 `TaskSheet` 里加对应控件与 `onEditingFinished` 槽（可参考 `m_chunkSize` 的 `:484-495` 与 `updateChunks` 的 `:380-395`）。否则农场下发的命令行不会被新解析器识别，`parseCommandLine` 末尾的 `assert(false)` 会在 Debug 构建中断。

#### 6.3.2 对接外部调度器（Deadline / Tractor / Royal Render / Slurm / K8s Job）

外部调度器**不需要也不应该**使用农场内部协议，最稳定的是复用 `TFarmTask` 已经定义好的命令行约定，即把 `.tnz` 当作输入 artifact，把 `-range` 当作分块边界：

| 调度器能力 | OpenToonz 对应做法 |
|---|---|
| 帧范围分块 | `tcomposer scene.tnz -o out.tif -range <start> <end> -step 1` |
| 每块并行度 | `-nthreads <1 或 half 或 all 或整数>`；Slurm 中建议 `--cpus-per-task=N` 且 `-nthreads N` |
| 每块内存上限 | `-maxtilesize small\|medium\|large\|none` 配合容器 `--memory`；OOM 时进程会 `exit(2)` |
| 失败重试 | 依据退出码：`1`/`2`/`254` 通常不可重试；`255` 表示帧数不匹配，可退化为逐帧调用 |
| 进度解析 | 抓 stdout 的 `.<ext> computed` / `failed` 行，或轮询 `<stuffdir>/toonzfarm/tcomposer.log` |
| 输出校验 | 渲染结束检查目标序列完整性；也可用 `tconverter` 做格式归一化或抽帧转 PNG 复核 |
| 任务元数据传递 | 无需传递；若需把任务 id 与控制器关联，才使用 `-farm <port>@<host> -id <id>`。外部调度器场景下**不要**传 `-farm` |
| 依赖/优先级 | 由外部调度器 DAG 表达；OpenToonz 内部的 `TFarmTask::Dependencies` 仅在与 `tfarmcontroller` 配合时生效 |

典型 Slurm 数组作业（示意）：

```bash
#!/bin/bash
#SBATCH --array=0-11
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --job-name=ot_render
export TOONZROOT=/opt/opentoonz/share/opentoonz/stuff
export QT_QPA_PLATFORM=offscreen
SCENE=/proj/shows/ep01/scenes/ep01_sh010.tnz
OUT=/proj/renders/ep01/sh010/ep01_sh010.tif
START=$(( SLURM_ARRAY_TASK_ID * 20 + 1 ))
END=$(( START + 19 ))
tcomposer "$SCENE" -o "$OUT" -range "$START" "$END" \
  -nthreads "${SLURM_CPUS_PER_TASK:-8}" -maxtilesize medium
rc=$?
[ $rc -eq 0 ] || exit $rc
```

说明与注意事项：

1. **任务命令不能自定义扩展名以外的内容**：`tcomposer` 的输出格式完全由 `-o` 的扩展名决定，格式属性默认来自场景的 `outputProperties->getFileFormatProperties(ext)`；外部调度器若需要特例化格式属性，应先准备带正确调好的输出格式属性的场景，或先经 `tcomposer` 的 `-TOONZ...` 路径限定项切换配置目录（`CONFIG`/`PROFILES` 键），再运行。
2. **不要依赖 `-o` 覆盖交互**：`tcomposer` 不询问覆盖（直接覆盖输出）；而 `tconverter` 在目标已存在时会读 stdin 询问（`tconverter.cpp:69-77`），CI 中务必先删除目标或确保目标全新。
3. **退出码映射**：POSIX 下 `return -1` 变 255、`return -2` 变 254；`abort()` 变 134。外部调度器应以 `rc == 0` 作为唯一成功判定（多媒体模式下也成立但注意其恒返回 0 的语义）。
4. **若仍想用 OpenToonz 自带农场**，可直接把 `tfarmcontroller -console` 与多个 `tfarmserver -console` 作为 sidecar/Job 运行：节点只需能读到 `TFarmGlobalRoot`（Unix 通过 `/etc/<App>/opentoonz.conf`，Windows 通过注册表 `FARMROOT`）以及 `config/controller.txt`、`config/servers.txt`，并保证 `tcomposer`/`tcleanup` 与 `<LocalRoot>` 下的配置可用。K8s 中往往需要把 `t32bitsrv` 的共享内存与本地套接字能力纳入考量：`*_proxy` 只在 64 位 Unix 启用，Linux 上不构建 `t32bitsrv`，因此 3GP/QuickTime 后端在 Linux 容器内通常退化为 FFmpeg（`image/tiio.cpp:255-268`），部署前应在目标镜像内验证 `initImageIo()` 实际注册了哪些 reader/writer。
5. **可观测性建议**：每个分块任务结束归档 `<stuffdir>/toonzfarm/tcomposer.log`（`TUserLogAppend`）与进程 stdout；若使用 `-tmsg`，还需开放 10545 端口并确保有 GUI 端 `TMsgCore` 监听（`common/tmsgcore.cpp:40-63` 的 `openConnection()`）。
6. **扩展调度器适配层的最小改动**：如果外部系统希望直接驱动 `tcomposer` 但复用农场的任务模型与分块 UI，可让适配器只调用 `TFarmTask` 的字符串接口：用 `TFarmTask::parseCommandLine()` 反向构造对象、用 `getCommandLinePrgName()`/`getCommandLineArgumentsList()` 生成 `QProcess` 启动参数（这正是主程序本地模式 `TaskRunner::doRun` 的做法，`toonz/batches.cpp:238-247`），从而在同一套命令行契约上叠加任意调度器。
