# 05 - UI 框架与主应用工作区 (toonzqt / toonz)

## 1. 子系统定位与职责边界

### 1.1 三个模块的职责边界

- **`toonzqt`（通用 Qt UI 动态库）**
  - 负责所有可脱离主程序复用的 Qt 控件、对话框、视图组件、停靠布局基础、命令/快捷键框架以及选择模型。
  - 核心内容包括：
    - 停靠基础：`DockLayout`、`DockWidget`、`TDockWidget`、`TMainWindow`、`DockTabStrip`、`DockPlaceholder`、`DockSeparator`、`DockingCheck`。
    - 命令与快捷键：`CommandManager`、`CommandHandlerInterface`、`CommandHandlerHelper`、`MenuItemHandler`、`DVAction`、`DVMenuAction`、`AuxActionsCreator`。
    - 选择模型：`TSelection`、`TSelectionHandle`。
    - 可复用视图：`FunctionViewer`、`SchematicViewer`、`StageSchematicScene`、`FxSchematicScene`、`PaletteViewer`、`PaletteViewerGUI`、`StyleEditor`、`StudioPaletteViewer`、`FlipConsole`、`FxSettings`、`ParamField` 等。
    - 通用控件与工具：`DVGui` 命名空间中的 `Dialog`、`MsgBox`、`ColorField`、`DoubleField`、`IntField`、`FileField`、`LineEdit`、`TabBar`、`Separator` 等；以及 `IconGenerator`、`ImageUtils`、`TMessageViewer`、`ScriptConsole`、`LutCalibrator`、`ScreenBoard`。
  - 不包含 `TApp`、`MainWindow`、`Room`、`TPanel` 等主程序外壳类；也不包含具体工具实现（`TTool` 子类）。
  - 通过 `toonzlib` 提供的 handles（`TSceneHandle`、`TXsheetHandle`、`TXshLevelHandle` 等）和 Qt 信号/槽机制与核心状态解耦；面板和视图通过订阅 Handle 信号工作。

- **`toonz`（`OpenToonz` 主应用程序）**
  - 负责应用入口、环境初始化、主事件循环、`MainWindow`/`Room` 房间体系、`TPanel` 面板壳与 `TPanelFactory` 工厂、工作区视图、菜单/命令实现、场景 I/O 命令、Stop Motion 高层集成。
  - 核心包括：
    - 应用启动：`toonz/sources/toonz/main.cpp`。
    - 全局应用对象：`TApp`，继承 `QObject` 和 `TTool::Application`。
    - 主窗口与房间：`MainWindow`、`Room`、`TopBar`、`RoomTabWidget`、`StackedMenuBar`。
    - 面板壳：`TPanel`、`TPanelFactory`、`TPanelTitleBar`。
    - 工作区视图：`SceneViewer`、`XsheetViewer`、`Filmstrip`、`ComboViewerPanel`、`SceneViewerPanel`、`FileBrowser`、`SceneBrowser`、`FlipBook` 等。
    - 业务命令：`IoCmd`、`ColumnCmd`、`LevelCmd`、`FilmstripCmd`、`XsheetCmd`、`SelectionCmd` 等。
  - 定位为可执行目标 `OpenToonz`，不是一个共享库；其内部直接依赖 `toonzqt`、`tnztools`、`toonzlib`、`tnzcore`、`tnzbase`、`tnzext`、`image`、`sound`、`colorfx`、`tnzstdfx`、`tfarm` 等。

- **`stopmotion`（定格动画采集与控制源目录）**
  - 负责相机选择、实时取景（Live View）、相机参数控制、拍帧导入、定格动画 Level/Xsheet 写入、时间间隔拍摄、串口运动控制、灯光/屏幕遮罩叠加。
  - 它不是独立库，也不是独立可执行文件；源码在 `toonz/sources/stopmotion/` 下，没有自己的 `CMakeLists.txt`，而是在 64 位构建时由 `toonz/sources/toonz/CMakeLists.txt` 直接编入 `OpenToonz`。
  - 关键类：`StopMotion`、`StopMotionController`、`Webcam`、`Canon`、`StopMotionSerial`、`StopMotionLight`、`JpgConverter`。
  - 与 `toonz` 主程序的集成点：
    - `StopMotionController` 作为 `"StopMotionController"` 面板类型，由 `toonz/sources/toonz/tpanels.cpp` 中的 `StopMotionPanelFactory` 创建并挂到 `TPanel` 上。
    - `SceneViewer` 在构造时获取 `StopMotion::instance()`，并在 `showEvent` 中连接 `newLiveViewImageReady`/`liveViewStopped`。
    - `XsheetGUI::RowArea::drawStopMotionCameraIndicator` 在 Xsheet 中绘制当前拍摄行标记。
    - `StopMotion::importImage()` 将拍得的图像写入当前场景的 Level 与 Xsheet，并调用 `TApp` 的 Handle 通知界面刷新。

### 1.2 CMake 构建关系与依赖

| 构建单元 | CMake 文件 | 关键配置与依赖事实 |
|---|---|---|
| 顶层源码配置 | `toonz/sources/CMakeLists.txt` | 强制 C++17；`find_package(Qt5 REQUIRED Core Gui Network OpenGL Svg Xml Script Widgets PrintSupport LinguistTools Multimedia MultimediaWidgets SerialPort UiTools)`；未发现 Qt6 分支。`PLATFORM EQUAL 64` 时查找 `OpenCV`；`WITH_CANON` 默认 `OFF`；`WITH_TRANSLATION` 默认 `ON`；`WITH_WINTAB` 默认 `OFF`。子目录顺序为 `tnzcore`、`tnzbase`、`tnzext`、`toonzlib`、`toonzfarm/tfarm`、`stdfx`、`sound`、`colorfx`、`image`、`toonzqt`、`tnztools`、`toonz` 等。 |
| `toonzqt` 共享库 | `toonz/sources/toonzqt/CMakeLists.txt` | `add_library(toonzqt SHARED ...)`；`qt5_add_resources` 处理 `toonzqt.qrc`，`qt5_wrap_cpp` 处理所有 `MOC_HEADERS`。链接 `Qt5::Core Qt5::Gui Qt5::Widgets Qt5::Network Qt5::OpenGL Qt5::Svg`，并通过 `_find_toonz_library(EXTRA_LIBS "tnzcore;tnzbase;tnzext;toonzlib;sound")` 链接核心库，另加 `${GL_LIB}`。**不链接 `tnztools`、`image`**；为了使用 `CursorManager`，把 `../tnztools/cursormanager.cpp` 直接编译进 `toonzqt`，避免 `toonzqt ↔ tnztools` 循环依赖。Apple 上额外 `add_dependencies(toonzqt tnzcore tnzbase tnzext toonzlib sound)`。定义 `TOONZQT_EXPORTS`，支持翻译目标 `toonzqt.qm`。 |
| `OpenToonz` 可执行文件 | `toonz/sources/toonz/CMakeLists.txt` | `add_executable(OpenToonz ...)`，Windows 使用 `WIN32`，macOS 使用 `MACOSX_BUNDLE`。`PLATFORM EQUAL 64` 时把 `../stopmotion/stopmotion.cpp`、`stopmotioncontroller.cpp`、`webcam.cpp`、`jpgconverter.cpp`、`canon.cpp`、`stopmotionserial.cpp`、`stopmotionlight.cpp` 加入 `SOURCES`，并把对应头文件加入 `MOC_HEADERS`；非 64 位分支不编译这些文件。包含目录加入 `toonzfarm/include`、`toonzqt`、`stopmotion`、`tnztools`。`WITH_CANON` 定义 `-DWITH_CANON`。64 位链接 `Qt5::SerialPort`、`TURBOJPEG_LIB`、`OpenCV_LIBS`；`WITH_CANON` 时额外链接 `${CANON_LIB}`。主链接列表包含 `tnzcore tnzbase toonzlib colorfx tnzext image sound toonzqt tnztools tnzstdfx tfarm`，以及 Qt5 的 `Core Gui Network OpenGL Svg Xml Script Widgets PrintSupport Multimedia UiTools` 等。 |
| `stopmotion` 源目录 | 无 `toonz/sources/stopmotion/CMakeLists.txt` | 没有独立目标；由 `toonz/sources/toonz/CMakeLists.txt` 在 `PLATFORM EQUAL 64` 时纳入 `OpenToonz`。代码大量使用 `#if defined(x64)` 与 `#ifdef WITH_CANON` 条件编译。`WITH_CANON` 关闭时没有 EDSDK 支持，Canon DSLR 路径不可用；Webcam 路径仍可用。`Qt5::SerialPort` 用于 `StopMotionSerial`。 |
| `toonzqt` 复用证据 | `toonz/sources/tcomposer/CMakeLists.txt`、`toonz/sources/toonzpreview/CMakeLists.txt`、`toonz/sources/tnztools/CMakeLists.txt` | `tcomposer` 链接 `toonzqt` 并使用 `toonzqt/pluginloader.h`、`DVGui::info`；`toonzpreview`（Windows 预览缩略图 DLL）链接 `toonzqt` 并使用 `toonzqt/icongenerator.h`；`tnztools` 链接 `toonzqt`。这证明 `toonzqt` 必须独立于 `toonz` 可执行文件，并保持位于 `toonzlib` 之上、`tnztools` 之下的共享 UI 层定位。 |

依赖方向可概括为：

```text
OpenToonz (toonz)
├── toonzqt (SHARED)
│   ├── tnzcore / tnzbase / tnzext / toonzlib / sound
│   └── Qt5 Core / Gui / Widgets / Network / OpenGL / Svg
├── tnztools (SHARED) ──► toonzqt / toonzlib / tnzbase / tnzcore / tnzext
├── toonzlib / image / sound / colorfx / tnzstdfx / tfarm
├── Qt5 Core / Gui / Widgets / Network / OpenGL / Svg / Xml / Script /
│   PrintSupport / Multimedia / UiTools
├── 64-bit: Qt5::SerialPort / TurboJPEG / OpenCV / 可选 Canon EDSDK
└── stopmotion sources (x64 时直接编入，不是独立库)
```

### 1.3 `TApp` 如何粘合 `toonzlib` Handles 与 `TTool::Application`

`toonz/sources/toonz/tapp.h` 中的类声明为：

```cpp
class TApp final : public QObject,
                   public TTool::Application
```

`TTool::Application` 在 `toonz/sources/include/tools/tool.h` 中定义为：

```cpp
typedef TApplication Application;
```

而 `TApplication` 的接口定义在 `toonz/sources/include/toonz/tapplication.h`，提供：

- `getCurrentScene()`
- `getCurrentXsheet()`
- `getCurrentFrame()`
- `getCurrentColumn()`
- `getCurrentLevel()`
- `getCurrentTool()`
- `getCurrentObject()`
- `getCurrentSelection()`
- `getCurrentOnionSkin()`
- `getCurrentFx()`
- `getPaletteController()`
- `getCurrentPalette()`
- `getCurrentLevelStyle()`
- `getCurrentLevelStyleIndex()`
- `setCurrentLevelStyleIndex(int, bool)`

启动时 `toonz/sources/toonz/main.cpp` 明确执行：

```cpp
TTool::setApplication(TApp::instance());
TApp::instance()->init();
```

因此：

1. `TTool` 子类在绘图、读取当前帧/级别/列/对象时，不直接依赖 `MainWindow` 或具体面板，而是通过 `TTool::getApplication()` 调回 `TApp`，再经 `TApplication` 的虚函数拿到对应 Handle。
2. `TApp` 在其构造函数中创建并持有全部核心 Handle：
   - `m_currentScene`：`TSceneHandle`
   - `m_currentXsheet`：`TXsheetHandle`
   - `m_currentFrame`：`TFrameHandle`
   - `m_currentColumn`：`TColumnHandle`
   - `m_currentLevel`：`TXshLevelHandle`
   - `m_currentTool`：`ToolHandle`
   - `m_currentObject`：`TObjectHandle`
   - `m_currentSelection`：`TSelectionHandle::getCurrent()`
   - `m_currentOnionSkinMask`：`TOnionSkinMaskHandle`
   - `m_currentFx`：`TFxHandle`
   - `m_paletteController`：`PaletteController`（其内部拥有 level/cleanup/current 三个 `TPaletteHandle`）
3. `TApp` 构造函数把 Handle 之间的状态派生关系串起来，例如：
   - `TSceneHandle::sceneSwitched` → `TApp::onSceneSwitched()` → 更新 `TXsheetHandle::setXsheet()`，重置当前帧/OnionSkin，更新帧范围与当前工具。
   - `TXsheetHandle::xsheetSwitched` → `TApp::onXsheetSwitched()` → 同步 `TObjectHandle`、`TXshLevelHandle`、`TFxHandle`。
   - `TColumnHandle::columnIndexSwitched` → `TApp::onColumnIndexSwitched()` → 更新当前 Level 与当前 Object。
   - `TFrameHandle::frameSwitched` → `TApp::onFrameSwitched()` 和 `TApp::onImageChanged()`。
   - `TXshLevelHandle::xshLevelSwitched` → `TApp::onXshLevelSwitched()` → 更新当前调色板。
   - `TPaletteHandle` 的信号被连接到 `TApp::onPaletteChanged()`、`onLevelColorStyleSwitched()`、`onLevelColorStyleChanged()`。
4. `TApp` 也承担少量应用级 UI 状态：
   - `activeViewerChanged`/`activeLocatorChanged` 信号；
   - `tabletLeft` 信号配合 `eventFilter` 处理数位板离开；
   - 自动保存定时器与 `autosave()`/`onToolEditingFinished()`；
   - `getCurrentRoom()` 通过 `MainWindow::getCurrentRoom()` 返回当前 `TMainWindow`。

这种设计使 `toonzqt` 中的可复用视图只需要面向 Handle 和 `TApplication` 接口，而不依赖具体的 `TApp` 单例实现。

---

## 2. 目录与核心模块地图

| 模块/面板 | 关键类 | 源码路径 | 核心职责 |
|---|---|---|---|
| 应用入口与初始化 | `main`、`initToonzEnv` | `toonz/sources/toonz/main.cpp` | 解析命令行、创建 `QApplication`、初始化 `TEnv`/`TSystem`/文件格式/插件加载/翻译/风格/主题、调用 `TApp::init()`、构造 `MainWindow`、进入 Qt 事件循环。 |
| 全局应用状态总线 | `TApp` | `toonz/sources/toonz/tapp.h`、`toonz/sources/toonz/tapp.cpp` | 单例；实现 `TTool::Application`；持有并串联核心 handles；管理自动保存、活动 Viewer、当前 Room 查询、数位板事件过滤。 |
| 主窗口与房间 | `MainWindow`、`Room`、`RecentFiles` | `toonz/sources/toonz/mainwindow.h`、`toonz/sources/toonz/mainwindow.cpp` | `MainWindow` 继承 `QMainWindow`，管理 `TopBar`、房间 `QStackedWidget`、动作定义和布局设置；`Room` 继承 `TMainWindow`，负责单房间 `DockLayout` 状态保存/恢复与延迟布局恢复。 |
| 顶部房间栏/菜单栏 | `TopBar`、`RoomTabWidget`、`StackedMenuBar` | `toonz/sources/toonz/menubar.h`、`toonz/sources/toonz/menubar.cpp` | 房间标签页切换/增删/重命名；为每个房间加载或创建对应菜单栏；解析 `*_menubar.xml`。 |
| 停靠布局基础 | `DockLayout`、`DockWidget`、`Region`、`DockPlaceholder`、`DockSeparator`、`DockDecoAllocator`、`DockingCheck`、`DockTabStrip` | `toonz/sources/toonzqt/docklayout.h`、`toonz/sources/toonzqt/docklayout.cpp`、`toonz/sources/toonzqt/dockwidget.cpp`、`toonz/sources/toonzqt/docktabstrip.h`、`toonz/sources/toonzqt/docktabstrip.cpp` | 提供非原生 `QDockWidget` 的自定义停靠系统：区域树分割、浮动/停靠拖拽、标签组合并、占位符与分隔条、几何布局序列化/恢复、停靠锁定。 |
| 停靠窗口/主窗口封装 | `TMainWindow`、`TDockWidget` | `toonz/sources/toonzqt/tdockwindows.h`、`toonz/sources/toonzqt/tdockwindows.cpp` | `TMainWindow` 把 `DockLayout` 包装成 `QMainWindow` 风格容器；`TDockWidget` 在 `DockWidget` 上增加标题栏与内容 widget 管理、浮动边界、方向设置。 |
| 面板壳与工厂 | `TPanel`、`TPanelFactory`、`TPanelTitleBar`、`TPanelTitleBarButton` | `toonz/sources/toonz/pane.h`、`toonz/sources/toonz/pane.cpp` | `TPanel` 是 `TDockWidget` 子类，提供标题栏、面板类型、最大化/浮动/房间绑定支持；`TPanelFactory` 通过 `Q_GLOBAL_STATIC(QMap<QString, TPanelFactory*>)` 注册并按 `panelType` 创建面板。 |
| 面板实例化与浮动入口 | `OpenFloatingPanel`、`FunctionViewerPanel`、`SchematicScenePanel`、`PaletteViewerPanel`、`StyleEditorPanel`、`ComboViewerPanelContainer`、`SceneViewerPanelContainer`、`FlipbookPanel` 等 | `toonz/sources/toonz/tpanels.h`、`toonz/sources/toonz/tpanels.cpp`、`toonz/sources/toonz/floatingpanelcommand.h`、`toonz/sources/toonz/floatingpanelcommand.cpp` | 注册具体 `panelType`（如 `"Xsheet"`、`"Timeline"`、`"Schematic"`、`"LevelPalette"`、`"StyleEditor"`、`"FunctionEditor"`、`"SceneViewer"`、`"ComboViewer"`、`"Browser"`、`"FilmStrip"`、`"FlipBook"`、`"StopMotionController"` 等）；`OpenFloatingPanel` 实现“打开或切换浮动面板”命令。 |
| 命令与快捷键框架 | `CommandManager`、`CommandHandlerInterface`、`CommandHandlerHelper`、`MenuItemHandler`、`OpenPopupCommandHandler`、`DVAction`、`DVMenuAction`、`AuxActionsCreator`、`AuxActionsCreatorManager` | `toonz/sources/include/toonzqt/menubarcommand.h`、`toonz/sources/toonzqt/menubarcommand.cpp` | 命令 ID 到 `QAction`/处理器/快捷键的映射；`MenuItemHandler` 静态构造时注册处理器；`CommandManager::define()` 绑定动作；`execute()` 派发；`DVAction` 捕获快捷键触发并发送 `QEvent::Shortcut` 标记；`loadShortcuts()`/`shortcuts.ini` 持久化。 |
| 应用动作 ID 与默认快捷键 | `MainWindow::defineActions`、`createMenuWindowsAction`、`createStopMotionAction`、`createAction`、命令 ID 宏 | `toonz/sources/toonz/mainwindow.cpp`、`toonz/sources/toonz/menubarcommandids.h` | 定义所有主程序命令（文件、编辑、扫描清理、Level、Xsheet、Cells、View、Windows、Play、Render、Help、Stop Motion 等）及默认快捷键；将 `QAction` 注册到 `CommandManager`。 |
| 快捷键配置面板 | `ShortcutPopup`、`ShortcutTree`、`ShortcutViewer` | `toonz/sources/toonz/shortcutpopup.h`、`toonz/sources/toonz/shortcutpopup.cpp` | 以树形展示 `CommandManager::getActions(CommandType, ...)` 的 QAction 列表，允许录制/删除/导入/导出快捷键预设并写回 `shortcuts.ini`。 |
| `toonzqt` 函数曲线视图 | `FunctionViewer`、`FunctionTreeView`、`FunctionPanel`、`FunctionSheet`、`FunctionSegmentViewer`、`FunctionToolbar`、`FunctionSelection`、`FunctionKeyframeNavigator` | `toonz/sources/include/toonzqt/functionviewer.h`、`toonz/sources/toonzqt/functionviewer.cpp`、`toonz/sources/include/toonzqt/functiontreeviewer.h`、`toonz/sources/include/toonzqt/functionpanel.h`、`toonz/sources/include/toonzqt/functionsheet.h`、`toonz/sources/include/toonzqt/functionsegmentviewer.h` | 面向 `TDoubleParam`/Fx/StageObject 的函数曲线编辑：树视图、曲线图、数值表、段编辑器、关键帧导航；通过 `setXsheetHandle`/`setFrameHandle`/`setObjectHandle`/`setFxHandle` 接入 Handle，并在 `showEvent` 动态连接、`hideEvent` 断开。 |
| `toonzqt` Schematic 视图 | `SchematicViewer`、`SchematicSceneViewer`、`StageSchematicScene`、`FxSchematicScene`、`SchematicScene`、`StageSchematicNode`、`FxSchematicNode`、`SchematicNode`、`StageObjectSelection`、`FxSelection` | `toonz/sources/include/toonzqt/schematicviewer.h`、`toonz/sources/include/toonzqt/stageschematicscene.h`、`toonz/sources/include/toonzqt/fxschematicscene.h`、`toonz/sources/include/toonzqt/stageschematicnode.h`、`toonz/sources/include/toonzqt/fxschematicnode.h`、`toonz/sources/include/toonzqt/schematicnode.h`、`toonz/sources/toonzqt/stageobjectselection.h`、`toonz/sources/include/toonzqt/fxselection.h` | 舞台对象连接图与 Fx 节点图的双场景视图；`StageSchematicScene` 管理 StageObject/Spline 节点及布局，`FxSchematicScene` 管理 Fx 节点、分组、宏节点、连接/断开；`SchematicViewer::setApplication(TApplication*)` 把 Handle 分发给两个场景。 |
| `toonzqt` 调色板/风格视图 | `PaletteViewer`、`PaletteViewerGUI`、`StudioPaletteViewer`、`StyleEditor`、`StyleSelection`、`SwatchViewer` | `toonz/sources/include/toonzqt/paletteviewer.h`、`toonz/sources/include/toonzqt/paletteviewergui.h`、`toonz/sources/include/toonzqt/studiopaletteviewer.h`、`toonz/sources/include/toonzqt/styleeditor.h`、`toonz/sources/include/toonzqt/styleselection.h`、`toonz/sources/include/toonzqt/swatchviewer.h` | 调色板颜色页/样式编辑；`PaletteViewer` 绑定 `TPaletteHandle`/`TFrameHandle`/`TXsheetHandle`/`TXshLevelHandle`；`StyleEditor` 绑定 `PaletteController` 与当前调色板 Handle，编辑真实样式并通过 `notifyColorStyleChanged()` 广播更新。 |
| `toonzqt` 播放与 FlipBook 组件 | `FlipConsole`、`FlipConsoleOwner`；`FlipBook`、`FlipBookPool` | `toonz/sources/include/toonzqt/flipconsole.h`、`toonz/sources/include/toonzqt/flipconsoleowner.h`；`toonz/sources/toonz/flipbook.h`、`toonz/sources/toonz/flipbook.cpp` | `FlipConsole` 提供播放/前后帧/标记/缩放等控制条并嵌入 Viewer；`FlipBook` 是独立预览播放窗口/面板（源码实际位于 `toonz` 而非 `toonzqt`），使用 `FlipConsole` 播放 Level，`FlipBookPool` 复用浮动 FlipBook 实例。 |
| `toonzqt` DVGui 控件库 | `DVGui::Dialog`、`DVGui::MsgBox`、`DVGui::MsgBoxInPopup`、`DVGui::createMsgBox`、`DVGui::ColorField`、`DVGui::DoubleField`、`DVGui::IntField`、`DVGui::FileField`、`DVGui::LineEdit`、`DVGui::TabBar`、`DVGui::Separator` | `toonz/sources/include/toonzqt/dvdialog.h`、`toonz/sources/include/toonzqt/colorfield.h`、`toonz/sources/include/toonzqt/doublefield.h`、`toonz/sources/include/toonzqt/intfield.h`、`toonz/sources/include/toonzqt/filefield.h`、`toonz/sources/include/toonzqt/lineedit.h`、`toonz/sources/include/toonzqt/tabbar.h` | 统一风格的对话框、消息框、数值/颜色/文件输入控件与图表控件；`DVGui` 是命名空间而非类。 |
| `toonzqt` 附加功能 | `FxSettings`、`ParamField`、`FxHistogramRender`、`InsertFxPopup`、`AddFxContextMenu`、`TMessageViewer`、`TMessageRepository`、`ScriptConsole`、`LutCalibrator`、`ScreenBoard`、`SeeThroughWindowMode`、`IconGenerator`、`ImageUtils` | `toonz/sources/include/toonzqt/fxsettings.h`、`toonz/sources/include/toonzqt/paramfield.h`、`toonz/sources/include/toonzqt/fxhistogramrender.h`、`toonz/sources/include/toonzqt/insertfxpopup.h`、`toonz/sources/include/toonzqt/addfxcontextmenu.h`、`toonz/sources/include/toonzqt/tmessageviewer.h`、`toonz/sources/include/toonzqt/scriptconsole.h`、`toonz/sources/include/toonzqt/lutcalibrator.h`、`toonz/sources/include/toonzqt/screenboard.h`、`toonz/sources/include/toonzqt/icongenerator.h`、`toonz/sources/include/toonzqt/imageutils.h` | Fx 参数面板、直方图、插入 Fx 上下文菜单、消息中心、脚本控制台、色彩校准/屏幕板、缩略图异步生成、全屏工具窗口等公共 UI 能力。 |
| `toonz` 场景/Viewer 面板 | `SceneViewer`、`BaseViewerPanel`、`SceneViewerPanel`、`ComboViewerPanel`、`ViewerKeyframeNavigator`、`Previewer` | `toonz/sources/toonz/sceneviewer.h`、`toonz/sources/toonz/sceneviewer.cpp`、`toonz/sources/toonz/sceneviewerevents.cpp`、`toonz/sources/toonz/viewerpane.h`、`toonz/sources/toonz/viewerpane.cpp`、`toonz/sources/toonz/comboviewerpane.h`、`toonz/sources/toonz/comboviewerpane.cpp`、`toonz/sources/toonz/previewer.h` | `SceneViewer` 基于 OpenGL 绘制场景/Level，处理鼠标/数位板事件并转发给当前 `TTool`；`BaseViewerPanel` 组合 `SceneViewer`、`FlipConsole`、关键帧导航器和标题栏；`ComboViewerPanel` 额外组合 `Toolbar`、`ToolOptions` 与标尺。 |
| `toonz` Xsheet 面板 | `XsheetViewer`、`XsheetGUI::CellArea`、`XsheetGUI::ColumnArea`、`XsheetGUI::RowArea`、`XsheetGUI::NoteArea`、`XsheetToolbar`、`FrameHeadGadget`、`XshCellViewer`、`XshColumnViewer`、`XshRowViewer`、`XsheetCmd` | `toonz/sources/toonz/xsheetviewer.h`、`toonz/sources/toonz/xsheetviewer.cpp`、`toonz/sources/toonz/xshcellviewer.h`、`toonz/sources/toonz/xshcellviewer.cpp`、`toonz/sources/toonz/xshcolumnviewer.h`、`toonz/sources/toonz/xshcolumnviewer.cpp`、`toonz/sources/toonz/xshrowviewer.h`、`toonz/sources/toonz/xshrowviewer.cpp`、`toonz/sources/toonz/xshnoteviewer.h`、`toonz/sources/toonz/xsheetcmd.cpp` | 摄影表/时间线两种方向的表格视图；列区、行区、单元格区分别绘制列头、行标记、单元格；支持 Cell 编辑、拖拽、选择、备注、导航标签、缩略图刷新；`XsheetViewer::showEvent` 才连接 Handle/选择/IconGenerator 信号。 |
| `toonz` Level Strip 面板 | `Filmstrip`、`FilmstripFrames`、`FilmstripSelection` | `toonz/sources/toonz/filmstrip.h`、`toonz/sources/toonz/filmstrip.cpp`、`toonz/sources/toonz/filmstripselection.h` | 以帧缩略图序列显示当前 Level，与 `FilmstripFrames`（实际绘制与选择）分层；支持缩略图导航、帧序号/字母帧、响应式缩略图、Inbetween 对话框；`showEvent`/`hideEvent` 动态连接/断开 Level、Frame、IconGenerator、OnionSkin、ActiveViewer 信号。 |
| `toonz` 文件/场景浏览 | `FileBrowser`、`SceneBrowser`、`CastBrowser`、`DvDirTreeView`、`DvItemViewer`、`DvItemListModel`、`FileBrowserPopup` | `toonz/sources/toonz/filebrowser.h`、`toonz/sources/toonz/filebrowser.cpp`、`toonz/sources/toonz/filebrowsermodel.cpp`、`toonz/sources/toonz/scenebrowser.h`、`toonz/sources/toonz/scenebrowser.cpp`、`toonz/sources/toonz/castviewer.h`、`toonz/sources/toonz/castviewer.cpp`、`toonz/sources/toonz/dvdirtreeview.h`、`toonz/sources/toonz/dvitemview.h`、`toonz/sources/toonz/filebrowserpopup.h` | 文件树/缩略图浏览、项目文件夹与场景浏览、Scene Cast 树/缩略图、文件选择/保存对话框；被面板工厂 `"Browser"`、`"PreproductionBoard"`、`"SceneCast"` 使用。 |
| `toonz` 其他常用面板 | `HistoryPane`、`TasksViewer`、`BatchServersViewer`、`Toolbar`、`ToolOptions`、`CommandBar`、`LocatorPopup`、`ToolPropertiesPanel`、`BrushPresetPanel`、`ScriptConsolePanel`、`MessagePanel`、`CleanupSettingsPane`、`AlignmentPane`、`VectorGuidedDrawingPane`、`ColorModelViewer` | `toonz/sources/toonz/historypane.h`、`toonz/sources/toonz/tasksviewer.h`、`toonz/sources/toonz/batchserversviewer.h`、`toonz/sources/toonz/toolbar.h`、`toonz/sources/include/tools/tooloptions.h`、`toonz/sources/toonz/commandbar.h`、`toonz/sources/toonz/locatorpopup.h`、`toonz/sources/toonz/toolpropertiespanel.h`、`toonz/sources/toonz/brushpresetpanel.h`、`toonz/sources/toonz/scriptconsolepanel.h`、`toonz/sources/toonz/messagepanel.h`、`toonz/sources/toonz/cleanupsettingspane.h`、`toonz/sources/toonz/alignmentpane.h`、`toonz/sources/toonz/vectorguideddrawingpane.h`、`toonz/sources/toonz/colormodelviewer.h` | 历史记录、后台任务、农场服务器、工具条/工具选项、命令栏、定位器、工具属性、笔刷预设、脚本控制台、消息面板、Cleanup 设置、对齐分布、引导绘图、Color Model 等工作区面板。 |
| `stopmotion` 应用单例与数据流 | `StopMotion` | `toonz/sources/stopmotion/stopmotion.h`、`toonz/sources/stopmotion/stopmotion.cpp` | 定格动画核心单例：持有相机对象、实时取景图像与状态、帧号/Level 名/路径、定时器、拍帧导入、Level/Xsheet 写入、元数据 XML 保存/加载、Live View 启停、命令处理器。 |
| `stopmotion` 控制面板 | `StopMotionController` | `toonz/sources/stopmotion/stopmotioncontroller.h`、`toonz/sources/stopmotion/stopmotioncontroller.cpp` | 作为 `QWidget` 放入 `TPanel` 的 UI 控制器：相机选择/分辨率/曝光/ISO/光圈/白平衡、拍帧按钮、实时取景开关、洋葱皮透明度、子采样、延时拍摄、遮罩屏幕、串口控制、状态显示；连接 `StopMotion`、`Canon`、`Webcam`、`StopMotionLight` 的信号。 |
| `stopmotion` 相机与辅助接口 | `Webcam`、`Canon`、`StopMotionSerial`、`StopMotionLight`、`JpgConverter` | `toonz/sources/stopmotion/webcam.h`、`toonz/sources/stopmotion/webcam.cpp`、`toonz/sources/stopmotion/canon.h`、`toonz/sources/stopmotion/canon.cpp`、`toonz/sources/stopmotion/stopmotionserial.h`、`toonz/sources/stopmotion/stopmotionserial.cpp`、`toonz/sources/stopmotion/stopmotionlight.h`、`toonz/sources/stopmotion/stopmotionlight.cpp`、`toonz/sources/stopmotion/jpgconverter.h`、`toonz/sources/stopmotion/jpgconverter.cpp` | `Webcam` 使用 `QCameraInfo` 枚举、`cv::VideoCapture` 抓帧（可选 MJPEG/DirectShow）；`Canon` 在 `WITH_CANON` 下使用 Canon EDSDK 执行 Live View、参数设置、快门和下载；`StopMotionSerial` 通过 `QSerialPort` 向外发送当前 Xsheet 帧号；`StopMotionLight` 管理拍摄用全屏遮罩/灯光颜色；`JpgConverter` 使用 TurboJPEG 在 `QThread` 中解码/保存/加载 JPEG。 |

### 2.1 源码核实与命名纠偏

- **`MenubarManager` 不存在**：源码中没有一个名为 `MenubarManager` 的类。菜单栏管理实际由 `toonz/sources/toonz/menubar.h/.cpp` 中的 `TopBar`、`RoomTabWidget`、`StackedMenuBar` 承担，`MainWindow::defineActions()` 负责定义动作，`CommandManager` 负责命令映射。
- **`ViewerPane` 不是实际类名**：文件 `toonz/sources/toonz/viewerpane.h` 存在，但其中定义的是 `BaseViewerPanel`、`SceneViewerPanel`、`ViewerKeyframeNavigator` 等；`toonz/sources/toonz/comboviewerpane.h` 定义 `ComboViewerPanel`。
- **`FlipBook` 实际位于 `toonz`**：路径是 `toonz/sources/toonz/flipbook.h` 和 `toonz/sources/toonz/flipbook.cpp`，不是 `toonzqt`。它使用 `toonzqt` 提供的 `FlipConsole`/`FlipConsoleOwner`，并通过 `FlipbookPanel`（`tpanels.cpp`）包装成可停靠面板。
- **`DVDGui` 为笔误**：实际命名空间是 `DVGui`，声明于 `toonz/sources/include/toonzqt/dvdialog.h`，没有 `DVDGui`。
- **`stopmotion` 没有独立 `CMakeLists.txt`**：不能把 `stopmotion` 当作独立 CMake 子目录；其编译条件、链接依赖由 `toonz/sources/toonz/CMakeLists.txt` 的 64 位分支控制。

---

## 3. 核心架构图

### 3.1 整体分层与核心组件架构图

```mermaid
flowchart TB
  subgraph SHELL["toonz 主程序壳 (OpenToonz)"]
    MAIN["main.cpp"]
    MW["MainWindow (QMainWindow)"]
    ROOM["Room (TMainWindow)"]
    TOP["TopBar / RoomTabWidget / StackedMenuBar"]
    CMDDEF["MainWindow::defineActions()"]
    IOC["IoCmd::newScene() / loadScene()"]
  end

  subgraph FRAME["停靠布局与面板框架"]
    TPANEL["TPanel 及具体面板 (tpanels.cpp)"]
    TPF["TPanelFactory 静态工厂表"]
    DOCK["DockLayout / DockWidget / TDockWidget / TMainWindow"]
    OPENFP["OpenFloatingPanel"]
  end

  subgraph BUS["TApp 应用状态总线 (toonz/tapp.cpp)"]
    APP["TApp 单例 (QObject + TTool::Application)"]
    SH["TSceneHandle"]
    XH["TXsheetHandle"]
    LH["TXshLevelHandle"]
    FH["TFrameHandle"]
    CH["TColumnHandle"]
    OH["TObjectHandle"]
    PH["TPaletteHandle / PaletteController"]
    FXH["TFxHandle"]
    SEL["TSelectionHandle"]
    TH["ToolHandle"]
  end

  subgraph QT["toonzqt 共享 UI 动态库"]
    CM["CommandManager"]
    CMDH["CommandHandlerInterface / MenuItemHandler / DVAction"]
    FN["FunctionViewer"]
    SC["SchematicViewer + StageSchematicScene / FxSchematicScene"]
    PV["PaletteViewer / StudioPaletteViewer / StyleEditor"]
    FC["FlipConsole"]
    KIT["DVGui 控件 / TSelection / IconGenerator / ImageUtils"]
  end

  subgraph WORK["toonz 工作区视图"]
    SV["SceneViewer / SceneViewerPanel / ComboViewerPanel"]
    XV["XsheetViewer / XsheetGUI::CellArea / ColumnArea / RowArea"]
    FILM["Filmstrip / FilmstripFrames"]
    FILE["FileBrowser / SceneBrowser / CastBrowser"]
    FLIP["FlipBook / FlipBookPool"]
  end

  subgraph CORE["核心数据与工具层"]
    LIB["toonzlib: ToonzScene / TXsheet / TXshLevel / TStageObject / TPalette / TFx"]
    TOOLS["tnztools: TTool 子类实现"]
    UNDO["TUndoManager / TUndo"]
  end

  subgraph SM["stopmotion 模块 (x64 直接编入 OpenToonz)"]
    SMC["StopMotionController (QWidget 面板)"]
    SMON["StopMotion 单例"]
    CAM["Webcam / Canon / StopMotionSerial / StopMotionLight / JpgConverter"]
  end

  MAIN --> MW
  MAIN --> APP
  MAIN --> IOC
  MW --> TOP
  MW --> ROOM
  MW --> CMDDEF
  TOP --> CM
  CMDDEF --> CM
  ROOM --> DOCK
  ROOM --> TPANEL
  ROOM -->|"load() 调 createPanel"| TPF
  TPANEL --> DOCK
  TPF -->|"createPanel()"| TPANEL
  OPENFP --> TPF
  TPANEL -->|"setWidget()"| SV
  TPANEL -->|"setWidget()"| XV
  TPANEL -->|"setWidget()"| FN
  TPANEL -->|"setWidget()"| SC
  TPANEL -->|"setWidget()"| PV
  TPANEL -->|"setWidget()"| FLIP
  IOC --> APP
  IOC --> LIB
  APP --> SH
  APP --> XH
  APP --> LH
  APP --> FH
  APP --> CH
  APP --> OH
  APP --> PH
  APP --> FXH
  APP --> SEL
  APP --> TH
  APP -.->|"getCurrentRoom()"| ROOM
  TOOLS -->|"TTool::Application 接口"| APP
  TOOLS --> UNDO
  TOOLS --> LIB
  SV -->|"鼠标/键盘事件"| TOOLS
  SV -.->|"订阅 Handle 信号"| APP
  XV -.->|"订阅 Handle 信号"| APP
  FILM -.->|"订阅 Handle 信号"| APP
  FN -.->|"订阅 Handle 信号"| APP
  SC -.->|"订阅 Handle 信号"| APP
  PV -.->|"订阅 Handle 信号"| APP
  FLIP --> FC
  CM --> CMDH
  CMDH --> CM
  SMC --> SMON
  CAM --> SMON
  SMON -->|"newLiveViewImageReady / liveViewStopped"| SV
  SMON -->|"写入 Level 并 notifyXsheetChanged"| XH
  SV -->|"captureImage()"| SMON
  SMC -.->|"StopMotionPanelFactory"| TPF
  SH --> LIB
  XH --> LIB
  LH --> LIB
  OH --> LIB
  PH --> LIB
  FXH --> LIB
```

### 3.2 停靠面板与命令/状态总线类关系图

```mermaid
classDiagram
  direction LR

  class TApplication {
    <<interface>>
    +getCurrentScene()
    +getCurrentXsheet()
    +getCurrentLevel()
    +getCurrentFrame()
    +getCurrentColumn()
    +getCurrentObject()
    +getCurrentSelection()
    +getCurrentTool()
    +getCurrentOnionSkin()
    +getCurrentFx()
    +getPaletteController()
    +getCurrentPalette()
  }

  class TApp {
    -m_currentScene
    -m_currentXsheet
    -m_currentFrame
    -m_currentColumn
    -m_currentLevel
    -m_currentTool
    -m_currentObject
    -m_currentSelection
    -m_currentOnionSkinMask
    -m_currentFx
    -m_paletteController
    +instance()
    +init()
    +eventFilter()
    +getCurrentRoom()
  }

  class QObject
  class TSceneHandle
  class TXsheetHandle
  class TXshLevelHandle
  class TFrameHandle
  class TColumnHandle
  class TObjectHandle
  class TSelectionHandle
  class TOnionSkinMaskHandle
  class TFxHandle
  class ToolHandle
  class PaletteController
  class TPaletteHandle

  class TMainWindow
  class TDockWidget
  class DockWidget
  class DockLayout
  class TPanel
  class TPanelFactory
  class QWidget
  class QFrame
  class MainWindow
  class Room
  class QMainWindow
  class QStackedWidget

  class CommandManager {
    -m_idTable
    -m_qactionTable
    -m_shortcutTable
    -m_executeTriggeredByShortcut
    +instance()
    +define()
    +setHandler()
    +getAction()
    +execute()
    +loadShortcuts()
    +setShortcut()
  }
  class CommandHandlerInterface {
    <<interface>>
    +execute()
  }
  class CommandHandlerHelper
  class MenuItemHandler {
    <<abstract>>
    +execute()
  }
  class OpenFloatingPanel
  class OpenPopupCommandHandler
  class DVAction
  class QAction
  class StackedMenuBar

  QObject <|-- TApp
  TApplication <|.. TApp
  TApp "1" *-- "1" TSceneHandle
  TApp "1" *-- "1" TXsheetHandle
  TApp "1" *-- "1" TXshLevelHandle
  TApp "1" *-- "1" TFrameHandle
  TApp "1" *-- "1" TColumnHandle
  TApp "1" *-- "1" TObjectHandle
  TApp "1" *-- "1" TSelectionHandle
  TApp "1" *-- "1" TOnionSkinMaskHandle
  TApp "1" *-- "1" TFxHandle
  TApp "1" *-- "1" ToolHandle
  TApp "1" *-- "1" PaletteController
  PaletteController "1" *-- "3" TPaletteHandle

  QWidget <|-- TMainWindow
  QFrame <|-- DockWidget
  DockWidget <|-- TDockWidget
  TDockWidget <|-- TPanel
  QMainWindow <|-- MainWindow
  TMainWindow <|-- Room
  MainWindow "1" *-- "0..*" Room
  MainWindow --> QStackedWidget
  TMainWindow "1" *-- "1" DockLayout
  DockLayout o-- "0..*" TPanel
  Room ..> TPanelFactory : load() 调 createPanel()
  TPanelFactory ..> TPanel : createPanel()/initialize()
  TPanel --> TPanelFactory

  QAction <|-- DVAction
  CommandManager "1" o-- "0..*" CommandHandlerInterface
  CommandHandlerInterface <|.. CommandHandlerHelper
  CommandHandlerHelper --> MenuItemHandler : 调用 execute()
  MenuItemHandler <|-- OpenFloatingPanel
  MenuItemHandler <|-- OpenPopupCommandHandler
  CommandManager "1" --> "0..*" QAction : m_qactionTable
  DVAction --> CommandManager : onTriggered() 调 execute(this)
  MainWindow --> CommandManager : defineActions() 调 define()
  MainWindow --> MenuItemHandler : setCommandHandler()/静态实例
  StackedMenuBar --> CommandManager : getAction(cmdId)

  note for TApplication "TTool::Application 是 TApplication 的 typedef, 见 include/tools/tool.h"
  note for TPanelFactory "构造时注册到 Q_GLOBAL_STATIC 的 QMap; 静态 createPanel 支持 Custom_ 与通用 TPanel 回退"
  note for CommandManager "MenuItemHandler 构造时 setHandler 先创建 Node; define 后填充 type 与 QAction"
  note for MenuItemHandler "子类静态实例化即可在 main 前注册命令处理器"
```

---

## 4. 核心启动与交互数据流

### 4.1 应用启动主链路（含 `sequenceDiagram`）

实际启动顺序有一个关键细节：`TApp::init()` 在 `MainWindow` 构造**之前**执行，先通过 `IoCmd::newScene()` 建立默认场景和当前 Xsheet，再构造主窗口并加载 Room 布局。`Room::load()` 会根据 `Preferences::isLazyLoadRoomsEnabled()` 决定是否延迟构造非当前房间；`Room::initialize()` 在标签切换时以 `forceBuildGui=true` 完成延迟加载。

```mermaid
sequenceDiagram
autonumber
participant MAIN as main.cpp
participant QA as QApplication
participant ENV as initToonzEnv
participant APP as TApp 单例
participant IOC as IoCmd
participant CM as CommandManager
participant MW as MainWindow
participant ROOM as Room
participant FACT as TPanelFactory
participant DL as DockLayout

MAIN->>MAIN: CrashHandler::install()
MAIN->>MAIN: TCli::Usage::parse(argc, argv)
MAIN->>QA: 构造 QApplication a
MAIN->>ENV: initToonzEnv(argumentPathValues)
ENV->>ENV: TEnv::setRootVarName / setSystemVarPrefix / initUserStuffDir()
ENV->>ENV: ThirdParty::initialize() / Tiio::defineStd() / initImageIo() / initSoundIo() / initStdFx() / initColorFx()
ENV->>ENV: TProjectManager::addProjectsRoot() / createSandboxIfNeeded() / TImageCache::setRootDir()
MAIN->>MAIN: 读取 Preferences / TThread::init() / 安装 QTranslator / setStyle("windows") / loadShaderInterfaces() / ThemeManager::initialize()
MAIN->>APP: TTool::setApplication(TApp::instance())
MAIN->>APP: TApp::instance() 调用 init()
APP->>IOC: IoCmd::newScene()
IOC-->>APP: TSceneHandle::setScene(scene) 触发 sceneSwitched
APP->>APP: onSceneSwitched() 调用 TXsheetHandle::setXsheet() 触发 xsheetSwitched
IOC-->>APP: notifySceneChanged() / setDirtyFlag(false)
MAIN->>MAIN: PluginLoader::load_entries("") 循环处理事件
MAIN->>MW: 构造 MainWindow w(argumentLayoutFileName)
MW->>APP: setMainWindow(this)
MW->>MW: defineActions()
MW->>CM: define(id, type, defaultShortcut, QAction, icon)
MW->>CM: loadShortcuts() 读取 shortcuts.ini
MW->>MW: readSettings(argumentLayoutFileName)
MW->>MW: readRoomList(layouts.txt) / 读取 currentRoom.txt
MW->>ROOM: new Room(this) 并调用 Room::load(roomPath, params)
ROOM->>FACT: TPanelFactory::createPanel(this, paneObjectName)
FACT-->>ROOM: 返回 TPanel*
ROOM->>DL: restoreState(DockLayout::State(geometries, hierarchy))
MW->>MW: StackedMenuBar::loadAndAddMenubar(room_menubar.xml)
MAIN->>MW: changeWindowTitle() / setStyleSheet() / show() / startupFloatingPanels()
MAIN->>CM: execute(defaultStartupTool 或 T_Hand)
MAIN->>APP: installEventFilter(TApp::instance())
MAIN->>QA: a.exec()
```

#### 4.1.1 环境与路径初始化要点

`toonz/sources/toonz/main.cpp` 的 `initToonzEnv(QHash<QString, QString> &argPathValues)`：

- 设置 `TEnv::setRootVarName(rootVarName)`（`"TOONZROOT"`）、`TEnv::setSystemVarPrefix(systemVarPrefix)`（`"TOONZ"`）。
- 将命令行路径限定符通过 `TEnv::setArgPathValue()` 注入。
- 调用 `TEnv::initUserStuffDir()`，检查 `TEnv::getStuffDir()` 是否存在。
- 调用 `ThirdParty::initialize()`，再调用 `Tiio::defineStd()`、`initImageIo()`、`initSoundIo()`、`initStdFx()`、`initColorFx()` 注册文件格式与效果。
- 使用 `ToonzFolder::getLibraryFolder()` 设置 Pattern Stroke、`TVectorBrushStyle`、`CustomStyleManager`、`TPalette`、`TImageStyle` 的资源根目录。
- 用 `TProjectManager::addProjectsRoot()` 添加项目根，`createSandboxIfNeeded()` 创建默认沙盒项目。
- 设置 `TImageCache::instance()->setRootDir(cacheDir)`。

主函数随后依次完成：

- `QApplication::setAttribute(Qt::AA_EnableHighDpiScaling)`（Qt 5.14+ 设置 `HighDpiScaleFactorRoundingPolicy::PassThrough`）；构造 `QApplication a(argc, argv)`。
- `TSystem::hasMainLoop(true)`、`TMessageRepository::instance()`、`QGLFormat`（alpha/stencil）、`glutInit()`、`TBigMemoryManager` 回调。
- `Preferences::instance()` 读取事件压缩/30-bit 显示配置；`TThread::init()`；SVN 仓库初始化（若启用）。
- 安装翻译器：依次加载 `toonz`、`toonzqt`、`tnzcore`、`toonzlib`、`colorfx`、`tnztools`、`image`、`qt_` 的 `.qm` 文件，并调用 `TTool::updateToolsPropertiesTranslation()`、`Tiio::updateFileWritersPropertiesTranslation()`。
- 设置 `QApplication::setStyle("windows")`、`IconGenerator::setFilmstripIconSize()`、`loadShaderInterfaces()`。
- `ThemeManager::getInstance().initialize()`。
- `TTool::setApplication(TApp::instance())`、`TApp::instance()->init()`。
- `PluginLoader::load_entries("")` 循环直到插件扫描完成。
- 构造 `MainWindow w(argumentLayoutFileName)`；如果传入的场景文件是 `.toonzscript` 则走脚本执行分支；否则继续设置样式表、解析主题自定义属性、恢复窗口几何、初始化 `ExpressionReferenceManager`、显示窗口并从 `mainwindow.ini` 恢复窗口状态。
- 主窗口构造完成后才加载 `currentStyle = Preferences::instance()->getCurrentStyleSheet()` 并 `a.setStyleSheet(currentStyle)`、`themeManager.parseCustomPropertiesFromStylesheet(currentStyle)`。
- 调用 `w.show()`、`w.startupFloatingPanels()`，按 `Preferences::getDefaultStartupTool()` 执行初始工具（否则 `T_Hand`），可选加载命令行传入的场景，安装 `TApp` 事件过滤器，最后 `a.exec()`。
- 退出时执行 `TUndoManager::manager()->reset()` 与 `PreviewFxManager::instance()->reset()`。

#### 4.1.2 Room 布局加载要点

- `MainWindow::readSettings()` 通过 `readRoomList(roomPaths, argumentLayoutFileName)` 读取布局列表文件（默认文件名 `layouts.txt`，位于 `ToonzFolder::getRoomsFile(...)` 对应目录）；读取 `currentRoomFileName`（`"currentRoom.txt"`）确定当前房间名。
- 调用 `CustomPanelManager::instance()->loadCustomPanelEntries()` 预先注册自定义面板命令。
- 对每个房间路径执行：
  - `Room *room = new Room(this);`
  - `room->load(roomPath, params);`
  - `m_stackedWidget->addWidget(room);`
  - `roomTabWidget->addTab(room->getName());`
  - `stackedMenuBar->loadAndAddMenubar(ToonzFolder::getRoomsFile(roomName + "_menubar.xml"));`
- 若布局文件缺失导致没有任何房间，则依次调用 `createCleanupRoom()`、`createPltEditRoom()`、`createInknPaintRoom()`、`createXsheetRoom()`、`createBatchesRoom()`、`createBrowserRoom()` 生成默认房间，并通过 `TPanelFactory::createPanel(room, panelType)` 和 `DockLayout::dockItem()` 安装默认面板。
- `makePrivate(rooms)` 将模板房间复制为用户私有 `.ini`，并从 `menubar_template.xml` 或对应 `roomX_menubar.xml` 生成私有菜单文件。
- `Room::load()` 以 `QSettings::IniFormat` 读取 `[room]` 下的 `pane_0`、`pane_1`…。每个面板项读取 `name`（即 `panelType`/objectName），然后：
  - `pane = TPanelFactory::createPanel(this, paneObjectName)`
  - 若控件实现 `SaveLoadQSettings`，调用 `persistent->load(*m_settings)`
  - 设置 `objectName`、房间绑定属性、`viewtype`；
  - `addDockWidget(pane)` 并收集 `geometry`；
  - 最终以 `DockLayout::State(geometries, hierarchy)` 调用 `layout->restoreState(state)`。
- `Room::showEvent()` 用 `QTimer::singleShot(0, ...)` 延迟重新应用 `m_pendingLayoutState`，避免 `TMainWindow::resizeEvent()` 触发的 `redistribute()` 覆盖已保存的面板尺寸；若保存时房间尺寸与当前尺寸差异超过 1 像素，才重新 `redistribute()`。
- `Room::save()` 将布局与每个面板状态写回 `.ini`，包括 `pane_N` 的 `name`/`geometry`/`roomBound`/`boundRoomName`/`ignorePanelShortcutToggle`/`viewtype`/`FlipBook/index`，以及 `hierarchy` 和房间 `name`。
- `StackedMenuBar::loadAndAddMenubar()` 在 Windows/Cygwin 上解析房间菜单 XML（`loadMenuBar` + `readMenuRecursive` + `<command>` 文本经 `CommandManager::getAction()` 解析）；在其他平台则使用 `createFullMenuBar()` 生成完整菜单。XML 读取失败时回退 `createFullMenuBar()`。

### 4.2 典型多面板联动流（含 `sequenceDiagram`）

核心性能优化模式是：**面板在 `showEvent` 中才连接 Handle 信号，在 `hideEvent` 中断开**，从而让隐藏面板不参与全应用的信号广播与重绘。`SceneViewer`、`XsheetViewer`、`FunctionViewer`、`PaletteViewer`、`StyleEditor`、`Filmstrip`、`FilmstripFrames`、`SchematicScenePanel` 均采用这一模式。

```mermaid
sequenceDiagram
autonumber
participant SV as SceneViewer
participant TOOL as TTool 子类
participant UNDO as TUndoManager
participant LVL as TXshLevelHandle
participant XSH as TXsheetHandle
participant OBJ as TObjectHandle
participant APP as TApp 单例
participant XSV as XsheetViewer
participant SCH as SchematicScenePanel
participant FV as FunctionViewer
participant PV as PaletteViewer
participant SE as StyleEditor
participant PH as TPaletteHandle

SV->>LVL: showEvent() connect xshLevelChanged / xshLevelSwitched / xshCanvasSizeChanged
SV->>XSH: showEvent() connect xsheetChanged / xsheetSwitched
SV->>OBJ: showEvent() connect objectChanged(bool)
SV->>SV: hideEvent() 对各 Handle 调用 disconnect(this)
XSV->>XSH: showEvent() connect xsheetChanged / xsheetSwitched / xshLevelSwitched
FV->>XSH: FunctionViewer::showEvent() connect xsheetChanged / xsheetSwitched
FV->>OBJ: showEvent() connect objectSwitched / objectChanged(bool)
SCH->>XSH: SchematicScenePanel::showEvent() connect xsheetChanged / xsheetSwitched
SCH->>OBJ: showEvent() connect objectSwitched
PV->>PH: PaletteViewer::showEvent() connect paletteChanged / paletteSwitched / colorStyleSwitched / colorStyleChanged
SE->>PH: StyleEditor::showEvent() connect colorStyleSwitched / colorStyleChanged(bool)
SV->>TOOL: onPress() 调用 tool->leftButtonDown(pos, event)
SV->>TOOL: onRelease() 调用 tool->leftButtonUp(pos, event)
TOOL->>UNDO: TUndoManager::manager()->add(undo)
TOOL->>TOOL: TTool::notifyImageChanged(frameId, sl)
TOOL->>APP: getCurrentScene()->setDirtyFlag(true)
TOOL->>LVL: notifyLevelChange() 发射 xshLevelChanged()
LVL-->>SV: xshLevelChanged() 触发 update()
LVL-->>APP: xshLevelChanged() 触发 onXshLevelChanged() / onImageChanged()
TOOL->>TOOL: IconGenerator::invalidate(sl, fid)
XSV->>XSH: XsheetGUI::CellArea 修改后 notifyXsheetChanged()
XSH-->>APP: xsheetChanged() 触发 onXsheetChanged()
XSH-->>XSV: xsheetChanged() 触发 onXsheetChanged() / updateAllAree()
XSH-->>FV: xsheetChanged() 触发 refreshModel()
XSH-->>SV: xsheetChanged() 触发 onXsheetChanged() / GLInvalidateAll()
XSH-->>SCH: xsheetChanged() 触发 updateSchematic()
SCH->>OBJ: 节点操作调用 setObjectId() / notifyObjectIdChanged(bool)
OBJ-->>FV: objectChanged(bool) 触发 onStageObjectChanged(bool)
OBJ-->>SV: objectChanged(bool) 触发 update()
SE->>PH: onColorChanged() 后调用 notifyColorStyleChanged(isDragging)
PH-->>PV: 广播 colorStyleChanged(bool) 触发调色板刷新
PH-->>SE: 广播 colorStyleChanged(bool) 触发 onStyleChanged(bool)
PH-->>SV: colorStyleChanged(bool) 触发 update()
PH-->>APP: colorStyleChangedOnMouseRelease() 触发 onLevelColorStyleChanged()
```

#### 4.2.1 关键 Handle 信号与刷新动作对照

| 信号源 | 信号 | 典型接收者与槽/动作 | 刷新效果 |
|---|---|---|---|
| `TSceneHandle` | `sceneSwitched()` | `SceneViewer::resetSceneViewer`；`XsheetViewer::onSceneSwitched`；`FunctionViewer` 模型/`displayAnimatedChannels`；`SchematicScenePanel`/`SchematicViewer::onSceneSwitched`；`PaletteViewerPanel::onSceneSwitched` | 切换场景后重建视图模型、清空旧选择/视图状态。 |
| `TSceneHandle` | `sceneChanged()` | `SceneViewer::onSceneChanged`；`TApp::onSceneChanged` | 刷新场景渲染并更新工具矩阵/当前帧范围。 |
| `TXsheetHandle` | `xsheetSwitched()` | `XsheetViewer::updateAllAree`、`FunctionViewer::rebuildModel`、`SceneViewer` lambda `update()`、`SchematicScenePanel` → `SchematicViewer::updateSchematic` | Xsheet 对象被切换时重新绑定模型并重建显示。 |
| `TXsheetHandle` | `xsheetChanged()` | `XsheetViewer::onXsheetChanged`、`FunctionViewer::refreshModel`、`SceneViewer::onXsheetChanged`、`SchematicScenePanel` → `SchematicViewer::updateSchematic`、`Filmstrip::updateChooseLevelComboItems` | 单元格/列/舞台对象/Fx 拓扑修改后同步所有表格、曲线、Schematic 与体检视图。 |
| `TXshLevelHandle` | `xshLevelChanged()` | `SceneViewer` lambda `update()`；`Filmstrip::onLevelChanged`；`TApp::onXshLevelChanged`；`SchematicScenePanel` → `SchematicViewer::updateScenes` | Level 内容/像素变化后刷新 Viewer、Level Strip、缩略图清单与 Schematic 当前对象。 |
| `TXshLevelHandle` | `xshLevelSwitched(TXshLevel*)` | `SceneViewer::onLevelSwitched`；`Filmstrip::onLevelSwitched`；`FilmstripFrames::onLevelSwitched`；`PaletteViewer` 的层级切换处理；`TApp::onXshLevelSwitched` | 当前 Level 切换时更新 DPI 缩放、调色板绑定与 Level Strip 显示。 |
| `TFrameHandle` | `frameSwitched()` | `SceneViewer::onFrameSwitched`；`XsheetViewer::onCurrentFrameSwitched`；`FunctionViewer::propagateExternalSetFrame`；`PaletteViewer::onFrameSwitched`；`Filmstrip::onFrameSwitched`；`FilmstripFrames::onFrameSwitched`；`TApp::onFrameSwitched` | 当前帧变化时刷新画面、表格当前行、曲线游标、动画调色板及缩略图定位。 |
| `TColumnHandle` | `columnIndexSwitched()` | `XsheetViewer::onCurrentColumnSwitched`；`TApp::onColumnIndexSwitched` | 当前列切换时更新列高亮、当前 Level/Object。 |
| `TObjectHandle` | `objectSwitched()` | `SceneViewer::onObjectSwitched`；`FunctionViewer::onStageObjectSwitched`；`SchematicScenePanel` → `SchematicViewer::updateScenes`；`TApp::onObjectSwitched` | 当前 StageObject 切换时更新工具矩阵、函数曲线树与 Schematic 当前节点。 |
| `TObjectHandle` | `objectChanged(bool)` | `SceneViewer` lambda `update()`；`XsheetViewer::updateAllAree(bool)`；`FunctionViewer::onStageObjectChanged(bool)` | 拖动对象时只做轻量重绘；`isDragging=true` 时 `FunctionViewer` 不重建树/数值表。 |
| `TPaletteHandle` | `paletteSwitched()`、`paletteChanged()`、`colorStyleSwitched()`、`colorStyleChanged(bool)`、`colorStyleChangedOnMouseRelease()` | `PaletteViewer::onPaletteSwitched`/`onColorStyleSwitched`；`StyleEditor::onStyleSwitched`/`onStyleChanged(bool)`；`SceneViewer` lambda `update()`；`TApp::onPaletteChanged`/`onLevelColorStyleSwitched`/`onLevelColorStyleChanged` | 调色板切换、样式切换、拖动取色或释放取色时广播到颜色控件、Viewer 与 Level 缩略图；`TApp::onLevelColorStyleChanged` 通过 `simpleLevel->onPaletteChanged()` 与 `IconGenerator` 同步图标。 |
| `TFxHandle` | `fxSwitched()`、`fxChanged()` | `FunctionViewer::onFxSwitched`；`FxSchematicScene::onCurrentFxSwitched`（由 `setApplication()` 连接）；`TApp::onFxSwitched` | 当前 Fx 切换时刷新 Fx Schematic、曲线树和 Fx 参数面板。 |
| `TSelectionHandle` | `selectionSwitched(TSelection*, TSelection*)`、`selectionChanged(TSelection*)` | `XsheetViewer::onSelectionSwitched`/`onSelectionChanged`；`SchematicScene::onSelectionSwitched`；`FunctionViewer` 的选择同步 | 选择对象切换时更新表格选择区域、Schematic 高亮和命令可用性。 |
| `TOnionSkinMaskHandle` | `onionSkinMaskChanged()` | `SceneViewer::onOnionSkinMaskChanged`；`FilmstripFrames` lambda `update()` | Onion Skin 蒙版变化后刷新 Viewer 与 Level Strip。 |
| `ToolHandle` | `toolChanged()`、`toolCursorTypeChanged()`、`toolEditingFinished()` | `SceneViewer::onToolChanged`；`TApp::onToolEditingFinished` | 工具选项变化时刷新光标与工具 gizmo；工具结束编辑后触发自动保存检查。 |
| `IconGenerator` | `iconGenerated()` | `XsheetViewer::updateColumnArea`；`FilmstripFrames` lambda `update()`；`DvItemViewer` 等 | 后台缩略图就绪后仅刷新对应列头/胶片条/文件列表区域。 |
| `StopMotion` | `newLiveViewImageReady()`、`liveViewStopped()` | `SceneViewer::onNewStopMotionImageReady`、`SceneViewer::onStopMotionLiveViewStopped` | 实时取景图像到达后复制到 `m_stopMotionImage`/`m_stopMotionLineUpImage` 并触发重绘；停止时清空叠加图。 |

#### 4.2.2 防重入与撤销一致性在现有代码中的体现

- `TFrameHandle::frameSwitched` 等 setter/signal 发射点通常先做“值未变直接 return”的相等性判断（例如 `TColumnHandle::setColumnIndex`、`TObjectHandle::setObjectId`、`TSceneHandle::setDirtyFlag`、`TSceneHandle::setScene`）。
- `TApp` 在 `updateXshLevel()` 中用 `m_updatingXshLevel` 防止 `onXshLevelSwitched()` 先清空调色板再重新设置造成的闪烁与错误信号。
- `TApp::onLevelColorStyleSwitched()` 使用 `m_currentLevel->notifyLevelViewChange()` 和 `m_currentScene->notifySceneChanged(false)` 执行 UI 同步而不污染 dirty flag；`onLevelColorStyleChanged()` 则在调色板真正变化时调用 `onPaletteChanged()` 标脏。
- `TTool::notifyImageChanged()`/`notifyImageChanged(fid, sl)` 负责标脏场景、touch frame、失效缩略图缓存、发出 `notifyLevelChange()`；`ToolUtils::TToolUndo::undo()/redo()` 通过 `notifyImageChanged()` 或 `notifyXsheetChanged()` 让视图重新读取状态。
- `TUndoManager::somethingChanged()` 在 `main.cpp` 中连接到 `TApp::instance()->getCurrentScene()` 的 `setDirtyFlag()` 槽；因此撤销/重做栈变化时场景 dirty 标记会同步更新。

### 4.3 `CommandManager` 菜单/快捷键命令注册与派发机制

> 源码中没有 `MenubarManager`；实际菜单构建由 `StackedMenuBar`/`TopBar` 完成，命令由 `CommandManager` 统一管理。

**核心对象与数据结构**（`toonz/sources/include/toonzqt/menubarcommand.h`）：

- `CommandId` = `const char *`，表示命令 ID（如 `"MI_NewScene"`），不是菜单显示文本。
- `CommandType` 枚举区分命令类别：`MenuFileCommandType`、`MenuEditCommandType`、`MenuWindowsCommandType`、`StopMotionCommandType`、`RoomCommandType`、`ToolCommandType`、`ZoomCommandType`、`MiscCommandType`、`HiddenCommandType` 等。
- `CommandManager` 内部维护：
  - `std::map<std::string, Node *> m_idTable`：命令 ID → Node；
  - `std::map<QAction *, Node *> m_qactionTable`：QAction → Node；
  - `std::map<std::string, Node *> m_shortcutTable`：快捷键字符串 → Node；
  - `Node` 包含 `m_id`、`m_type`、`m_qaction`、`m_handler`、`m_enabled`、`m_onText`/`m_offText`、`m_iconSVGName`。
- `CommandHandlerInterface` 只有一个纯虚接口 `void execute()`。
- `CommandHandlerHelper<T>` 将 `T* target` 与 `void (T::*method)()` 包装为 `CommandHandlerInterface`；`setCommandHandler(id, target, &T::method)` 是便捷模板函数。
- `MenuItemHandler` 继承 `QObject`，构造时调用：
  ```cpp
  CommandManager::instance()->setHandler(
      cmdId, new CommandHandlerHelper<MenuItemHandler>(
                 this, &MenuItemHandler::execute));
  ```
  因此大量命令处理器采用**全局/静态 `MenuItemHandler` 子类对象**注册，例如 `stopmotion.cpp` 中的 `StopMotionCaptureCommand`、`StopMotionToggleLiveViewCommand`，以及 `shortcutpopup.cpp` 中的 `OpenPopupCommandHandler<ShortcutPopup> openShortcutPopup(MI_ShortcutPopup)`。
- `OpenFloatingPanel`、`OpenPopupCommandHandler<T>` 等都是 `MenuItemHandler` 的子类，用于通用打开浮动面板或切换弹窗。

**注册链路：**

1. **定义动作**：`MainWindow::defineActions()` 内部调用 `createMenuWindowsAction()`/`createStopMotionAction()` 等，最终调用 `createAction()`：
   ```cpp
   QAction *action = new DVAction(tr(name), this);
   addAction(action);
   CommandManager::instance()->define(id, type, defaultShortcut.toStdString(),
                                      action, iconSVGName);
   ```
   `CommandManager::define()` 校验 `type` 非 `UndefinedCommandType`、`action` 非空、未重复注册 QAction，取得/创建 `Node`，若 `node->m_type != UndefinedCommandType` 断言“Duplicate command id”，然后设置 `m_qaction`、`m_iconSVGName`，设置：
   - `QAction::setShortcutContext(Qt::ApplicationShortcut)`；
   - 非空默认快捷键通过 `QKeySequence` 设置到 QAction，并建立 `m_shortcutTable[defaultShortcutString] = node`；
   - 根据 `m_enabled` 与是否存在 handler/actionGroup（以及 `MiscCommandType`/`ToolModifierCommandType`/`CellMarkCommandType` 特殊放行）决定启用状态。
2. **处理器注册时序**：`MenuItemHandler` 子类的全局对象在静态初始化阶段调用 `setHandler()`，此阶段 `getNode(cmdId)` 会先创建 `Node`，并调用 `AuxActionsCreatorManager::instance()->createAuxActions(qApp)` 生成辅助动作；之后 `MainWindow::defineActions()` 再 `define()` 同一个 ID 的 `Node` 时补充 `type` 和 `QAction` 并刷新 enabled 状态。因此处理器可以先于动作定义存在，但命令 ID 只能定义一次。
3. **用户快捷键加载**：`MainWindow` 构造函数在 `defineActions()` 后调用 `CommandManager::instance()->loadShortcuts()`。该方法读取 `ToonzFolder::getMyModuleDir() + "shortcuts.ini"` 的 `[shortcuts]` 组，按命令 ID 设置 `QAction::setShortcut(QKeySequence(...))`，并更新 `m_shortcutTable`；如果快捷键与已有命令冲突，会清空旧命令的快捷键。
4. **菜单装配**：`StackedMenuBar::createFullMenuBar()`、`create*MenuBar()` 使用 `addMenuItem(QMenu *, const char *cmdId)`，通过 `CommandManager::instance()->getAction(cmdId)` 取出共享 QAction 并 `menu->addAction(action)`；`loadMenuBar()` / `readMenuRecursive()` 则解析 `*_menubar.xml` 中的 `<command>` 元素，把文本内容作为 `CommandId` 查找 QAction。找不到 action 时 XML 加载器会报错或跳过。
5. **快捷键编辑器**：`ShortcutPopup`/`ShortcutTree`/`ShortcutViewer` 通过 `CommandManager::getActions(CommandType, std::vector<QAction*>&)` 按类别列出命令；`ShortcutViewer::onEditingFinished()` 将新快捷键交给 `CommandManager::setShortcut(QAction*, std::string, bool keepDefault)`，该方法更新 `m_shortcutTable`、检查并清除冲突命令的快捷键、写入 `shortcuts.ini`；`removeShortcut()` 以空字符串调用 `setShortcut()` 清除。

```mermaid
sequenceDiagram
autonumber
participant H as 静态 MenuItemHandler
participant CM as CommandManager
participant MW as MainWindow
participant BAR as StackedMenuBar
participant ACT as DVAction
participant POP as ShortcutPopup

H->>CM: 构造触发 setHandler(cmdId, CommandHandlerHelper)
CM->>CM: getNode(cmdId) 创建 Node
MW->>MW: defineActions() 创建 QAction
MW->>CM: define(id, type, defaultShortcut, action, icon)
CM->>ACT: setShortcutContext(Qt::ApplicationShortcut)
CM->>ACT: setShortcut(QKeySequence(defaultShortcut))
MW->>CM: loadShortcuts() 读取 shortcuts.ini 并覆盖用户快捷键
BAR->>CM: getAction(cmdId)
BAR->>BAR: menu->addAction(action)
ACT->>CM: QEvent::Shortcut 时 setPendingShortcutAction(this)
ACT->>CM: onTriggered() 调用 execute(this)
CM->>CM: 查 m_qactionTable 并执行 m_handler->execute()
POP->>CM: setShortcut(action, key, keepDefault)
CM->>CM: 更新 m_shortcutTable 并写回 shortcuts.ini
```

**派发链路细节：**

- `DVAction` 构造时连接 `triggered()` 到 `onTriggered()`。
- `DVAction::event(QEvent *event)` 在收到 `QEvent::Shortcut` 且 `shortcutEvent->key() == shortcut()` 时调用 `CommandManager::setPendingShortcutAction(this)`，为快捷键触发打标记。
- `DVAction::onTriggered()` 调用 `CommandManager::instance()->execute(this)`。
- `CommandManager::execute(QAction *qaction)` 在 `m_qactionTable` 查找节点；若存在 `m_handler`，先把 `m_executeTriggeredByShortcut` 设为 `(qaction == m_pendingShortcutAction)`，再执行 `m_handler->execute()`，最后复位标志。该标志被 `OpenFloatingPanel::execute()` 用于实现“快捷键切换浮动面板显示/隐藏”（`Preferences` 的 `togglePanelWithShortcut`）。
- `execute(CommandId id)` 通过 ID 查找节点并直接调用 handler；如果动作是 checkable，会先 `setChecked(true)`；这主要供工具命令等使用。
- `execute(QAction *action, QAction *menuAction)` 用于 `DVMenuAction` 子菜单：若 `action` 本身在 `m_qactionTable` 中则直接执行，否则执行父菜单动作。
- `CommandManager::enable(id, enabled)` 同步 Node 的 `m_enabled` 与 QAction 的 enabled 状态；`setChecked(id, checked)` 同时更新 QAction 状态并执行 handler。
- `setToggleTexts(id, onText, offText)` 为切换类命令提供随状态变化的文本；`CommandManager::createAction(id, parent, state)` 基于已定义动作创建独立的 QAction 副本（复制快捷键与 toggle 文本），常用于右键菜单/临时上下文菜单。

**Stop Motion 命令示例：**

- `toonz/sources/toonz/mainwindow.cpp` 的 `createStopMotionAction()` 使用 `StopMotionCommandType` 调用 `createAction()`；`#if defined(x64)` 下定义 `MI_StopMotionCapture`、`MI_StopMotionToggleLiveView` 等命令，`MI_OpenStopMotionPanel` 通过 `createMenuWindowsAction()` 定义。
- `toonz/sources/stopmotion/stopmotion.cpp` 末尾以静态对象注册对应处理器：`StopMotionCaptureCommand`（`MI_StopMotionCapture`）、`StopMotionRaiseOpacityCommand`、`StopMotionLowerOpacityCommand`、`StopMotionToggleLiveViewCommand`、`StopMotionLowerSubsamplingCommand`、`StopMotionRaiseSubsamplingCommand`、`StopMotionJumpToCameraCommand`、`StopMotionExportImageSequence`、`StopMotionRemoveFrame`、`StopMotionNextFrame`、`StopMotionToggleUseLiveViewImagesCommand`；`#ifdef WITH_CANON` 下还有 `StopMotionPickFocusCheck` 与 `StopMotionToggleZoomCommand`。

### 4.4 `stopmotion` 定格动画子模块与相机采集/实时预览集成

#### 4.4.1 相机管理与 Live View

`StopMotion` 是 `QObject` 单例（`StopMotion::instance()`），在 `toonz/sources/stopmotion/stopmotion.cpp` 构造函数中创建：

- `m_webcam = new Webcam()`
- `m_canon = Canon::instance()`
- `m_serial = new StopMotionSerial()`
- `m_light = new StopMotionLight()`
- 定时器：`m_timer`（Live View 轮询，通常 `40ms`）、`m_reviewTimer`（拍后回放暂停）、`m_intervalTimer`/`m_countdownTimer`（延时拍摄）、`m_webcamOverlayTimer`（灯光遮罩拍摄）。
- 连接 `TXsheetHandle::xsheetSwitched()` → `update()`、`TSceneHandle::sceneSwitched()` → `onSceneSwitched()`、`TFrameHandle::isPlayingStatusChanged()` → `onPlaybackChanged()`、`m_timer::timeout` → `onTimeout()`、`Canon::newCanonImageReady()` → `importImage()`。

相机选择由 `StopMotionController::onCameraListComboActivated(int)` 调用 `m_stopMotion->changeCameras(comboIndex)` 触发：

- **Webcam 路径**（`Webcam`，`toonz/sources/stopmotion/webcam.h/.cpp`）：
  - `Webcam::getWebcams()` 使用 `QCameraInfo::availableCameras()` 枚举设备；
  - 选中后 `StopMotion::changeCameras()` 创建 `new QCamera(cameras.at(index))`，调用 `m_webcam->setWebcam(...)`、`getWebcam()->load()`、`refreshWebcamResolutions()`，并调用 `m_webcam->setWebcamResolution(...)` 应用分辨率；
  - 实际抓帧由 `Webcam::getWebcamImage(TRaster32P&)` 通过成员 `cv::VideoCapture m_cvWebcam` 完成：Windows 下可选 DirectShow 后端 `cv::CAP_DSHOW`，可通过 `setUseMjpg()` 设置 `CAP_PROP_FOURCC` 为 MJPEG，`read()` 后用 `cv::cvtColor(..., cv::COLOR_BGR2BGRA)` 和 `cv::flip(...)` 转为 Toonz 需要的 BGRA 垂直方向，再复制到 `TRaster32P`；
  - 曝光、增益、亮度、对比度、饱和度、焦点、自动对焦通过 OpenCV 属性或 `QCamera` 接口设置。
- **Canon DSLR 路径**（`Canon`，`toonz/sources/stopmotion/canon.h/.cpp`，仅 `WITH_CANON` 编译）：
  - 使用 Canon EDSDK：`initializeCanonSDK()`、`openCameraSession()`、`startCanonLiveView()`、`endCanonLiveView()`、`takePicture()`、`downloadImage()`、`downloadEVFData()`、`closeAll()`、`closeCanonSDK()`；
  - `startCanonLiveView()` 通过 `kEdsPropID_Evf_OutputDevice` 把 PC 设为 Live View 输出设备并置 `StopMotion::m_liveViewStatus = 1`；
  - `downloadEVFData()` 调用 `EdsDownloadEvfImage()` 下载 EVF JPEG 数据到 `EdsStreamRef`，创建 `JpgConverter` 工作线程，连接 `imageReady(bool)` 与 `finished()` 到 `Canon::onImageReady` / `onFinished`，通过 `converter->getImage()` 取得 `TRaster32P` 回填 `StopMotion::m_liveViewImage`；
  - `JpgConverter`（`toonz/sources/stopmotion/jpgconverter.cpp`）继承 `QThread`，使用 TurboJPEG 的 `tjInitDecompress`/`tjDecompressHeader3`/`tjDecompress2` 解码（`downloadImage()` 也直接使用 TurboJPEG 解码下载的 JPEG）；
  - `EndCanonLiveView()` 清除 `kEdsEvfOutputDevice_PC` 并复位 `m_liveViewStatus`；相机属性（光圈、快门、ISO、曝光补偿、白平衡、色温、画质、照片风格、焦点/变焦）由 `StopMotionController` 连接 `Canon` 的信号/槽进行设置与刷新。
- **串口运动控制**：`StopMotionSerial` 使用 `QSerialPort` 打开端口（9600 波特率、8 数据位、无校验、1 停止位、无流控），`sendSerialData()` 将当前 `StopMotion::getXSheetFrameNumber()` 作为文本写入串口；当前实现仅发送帧号，代码中保留了用 StageObject 参数扩展运动控制的注释。
- **灯光/遮罩**：`StopMotionLight` 保存屏幕颜色与叠加开关，`showOverlays()`/`hideOverlays()` 创建/隐藏全屏遮罩 QDialog；`StopMotion::captureWebcamImage()` 在启用遮罩时延迟 500ms 再调用 `captureWebcamOnTimeout()` 完成抓帧。

#### 4.4.2 实时取景叠加到 `SceneViewer`

1. `StopMotion::toggleLiveView()` 根据当前相机类型启动：
   - Canon：调用 `m_canon->startCanonLiveView()`，随后启动 `m_timer->start(40)`；
   - Webcam：设置 `m_liveViewStatus = LiveViewStarting`，启动 `m_timer->start(40)`；
   - 开启时发送 `liveViewChanged(true)` 并调用 `TApp::instance()->getCurrentXsheet()->notifyXsheetChanged()`。
2. 定时器 `StopMotion::onTimeout()`：
   - 若满足窗口条件（`getAlwaysLiveView()` 或当前帧 >= `m_xSheetFrameNumber - 2`）且未播放：
     - Canon：`m_canon->downloadEVFData()`；
     - Webcam：`m_webcam->getWebcamImage(m_liveViewImage)`；
     - 成功后调用 `setLiveViewImage()`；失败则 `m_hasLiveViewImage = false`；
   - `setLiveViewImage()` 在首次获得图像时根据当前相机尺寸/分辨率计算 `m_liveViewDpi` 与 `m_fullImageDpi`，发出 `newDimensions()`，随后发出 `newLiveViewImageReady()`。
3. `SceneViewer`：
   - 构造函数在 `x64` 下 `m_stopMotion = StopMotion::instance()`；
   - `SceneViewer::showEvent()` 连接 `StopMotion::newLiveViewImageReady` → `SceneViewer::onNewStopMotionImageReady`、`StopMotion::liveViewStopped` → `SceneViewer::onStopMotionLiveViewStopped`；`hideEvent()` 断开；
   - `onNewStopMotionImageReady()` 将 `m_stopMotion->m_liveViewImage` 克隆为 `m_stopMotionImage`、将 `m_lineUpImage` 克隆为 `m_stopMotionLineUpImage`，设置 DPI，更新 `m_hasStopMotionImage`/`m_hasStopMotionLineUpImage`，调用 `onSceneChanged()`；
   - `SceneViewer::drawScene()` 在 `frame == m_stopMotion->getXSheetFrameNumber() - 1` 时，把 `m_stopMotionImage` 与 `m_stopMotionLineUpImage` 填入 `Stage::VisitArgs`（`args.m_liveViewImage`、`args.m_liveViewPlayer`、`args.m_lineupImage`、`args.m_lineupPlayer`），再由 `Stage::visit(painter, args)` 与当前帧场景内容合成绘制；`smPlayer.m_opacity` 取自 `m_stopMotion->getOpacity()`（或在 Canon 变焦/拾取对焦时使用 255）；
   - `m_alwaysUseLiveViewImages` 为真且当前帧不是相机帧时，`loadLiveViewImage(frame, image)` 会从 `m_liveViewImageMap` 或 `_LiveView` 目录加载历史取景图，作为 `args.m_liveViewImage` 叠加到其他帧；
   - `SceneViewer::onStopMotionLiveViewStopped()` 清空两个标志并 `onSceneChanged()`。
4. `XsheetGUI::RowArea::drawStopMotionCameraIndicator(QPainter&)`（`toonz/sources/toonz/xshrowviewer.cpp`）在 `StopMotion::getPlaceOnXSheet() && m_liveViewStatus > 0` 时，用深绿色填充 `getXSheetFrameNumber() - 1` 对应的行头，直观标记下一次拍摄将落入的 Xsheet 行。
5. 鼠标/键盘集成：
   - `SceneViewer::onPress()`（`sceneviewerevents.cpp`）在 `WITH_CANON` 且 `m_canon->m_pickLiveViewZoom` 时调用 `m_canon->makeZoomPoint(pos)` 并提前返回；
   - `SceneViewer::keyPressEvent()` 在 `WITH_CANON` 下用方向键/2/4/6/8 调整 `m_canon->m_liveViewZoomPickPoint`，Esc/Enter 退出拾取；在 `x64` 且 `m_liveViewStatus == 2`（`LiveViewOpen`）时，按 Enter/Return 直接调用 `StopMotion::captureImage()`；
   - `StopMotionController::keyPressEvent()` 也实现了与 `SceneViewer` 一致的 Canon 拾取对焦按键处理。

#### 4.4.3 拍帧并写入 Level 与 Xsheet

```mermaid
sequenceDiagram
autonumber
participant CTRL as StopMotionController
participant SM as StopMotion 单例
participant CAM as Webcam / Canon
participant SV as SceneViewer
participant ROW as XsheetGUI::RowArea
participant XSH as TXsheetHandle
participant SCE as TSceneHandle

CTRL->>SM: onCameraListComboActivated() 调 changeCameras(index)
SM->>CAM: m_webcam->setWebcam(QCamera) 或 m_canon->openCameraSession()
SM->>SM: toggleLiveView()
loop m_timer timeout (40ms)
  SM->>CAM: downloadEVFData() 或 getWebcamImage(m_liveViewImage)
  SM->>SM: setLiveViewImage()
  SM-->>SV: newLiveViewImageReady()
  SV->>SV: onNewStopMotionImageReady() 克隆图像并 onSceneChanged()
  SV->>SV: drawScene() 经 Stage::visit 叠加 liveViewImage / lineupImage
end
ROW->>SM: drawStopMotionCameraIndicator() 读取 getXSheetFrameNumber()
SV->>SM: keyPressEvent Enter 调 captureImage()
CTRL->>SM: onCaptureButtonClicked() 调 captureImage()
alt 使用 Webcam
  SM->>SM: captureWebcamImage() 将 m_liveViewImage 作为 m_newImage
  SM->>SM: importImage()
else 使用 Canon DSLR
  SM->>CAM: Canon::takePicture()
  CAM-->>SM: Canon::downloadImage() 解码 JPEG 后 emit newCanonImageReady()
  SM->>SM: importImage()
end
SM->>SM: importImage() 创建/加载 TXshSimpleLevel(OVL_XSHLEVEL)
SM->>SM: sl->setFrame(fid, TRasterImageP) / setIsStopMotion(true) / save()
SM->>SM: 按 getPlaceOnXSheet() 设置 xsh->insertCells()/setCell()
SM->>SM: postImportProcess() -> saveXmlFile() / frameNumberChanged()
SM->>SCE: notifySceneChanged() / notifyCastChange()
SM->>XSH: notifyXsheetChanged()
XSH-->>SV: xsheetChanged() 触发刷新
CTRL-->>CTRL: frameNumberChanged / xSheetFrameNumberChanged 更新 UI
```

具体流程：

1. **触发拍帧**：
   - `StopMotionController::onCaptureButtonClicked(bool on)`：定时拍摄复选框启用时调用 `m_stopMotion->startInterval()`/`stopInterval()`，否则调用 `m_stopMotion->captureImage()`；
   - `SceneViewer::keyPressEvent()` 在 Live View 打开时按 Enter/Return 直接调用 `m_stopMotion->captureImage()`；
   - 菜单命令 `MI_StopMotionCapture` 的静态处理器 `StopMotionCaptureCommand::execute()` 也调用 `captureImage()`（要求 `m_liveViewStatus > 0`）。
2. **`StopMotion::captureImage()`**：
   - 可选播放快门声音 `m_camSnapSound`；
   - 检查 `m_hasLiveViewImage` 与 `m_liveViewStatus == LiveViewOpen`，否则弹出 `DVGui::warning(tr("Cannot capture image unless live view is active."))`；
   - Canon 还需 `m_canon->m_sessionOpen` 且未由用户暂停；
   - 分支调用 `captureWebcamImage()` 或 `captureDslrImage()`。
3. **Webcam 拍帧**：
   - `captureWebcamImage()` 若启用灯光遮罩，先 `m_light->showOverlays()`，启动 `m_webcamOverlayTimer`（500ms）后由 `captureWebcamOnTimeout()` 继续；
   - 否则立即将 `m_lineUpImage = m_liveViewImage; m_hasLineUpImage = true;`，发出 `newLiveViewImageReady()`，随后调用 `importImage()`；
   - `importImage()` 中 `if (m_usingWebcam) m_newImage = m_liveViewImage;`，所以捕获帧就是当前 OpenCV 抓到的实时图像。
4. **Canon DSLR 拍帧**：
   - `captureDslrImage()` 保存当前取景图为 `m_lineUpImage`，发出 `newLiveViewImageReady()`，创建父目录，计算 `tempFile`，调用 `m_canon->takePicture()`；
   - `Canon::takePicture()` 通过 `EdsSendCommand(m_camera, kEdsCameraCommand_PressShutterButton, ...)` 触发快门；
   - 相机事件到达后 `Canon::downloadImage(EdsBaseRef)` 使用 `EdsDownload` 下载图像到内存，经 TurboJPEG 解码为 `StopMotion::m_newImage`（若启用缩放则同时把原始 JPEG 写入 `StopMotion::m_tempFile`），成功后发出 `newCanonImageReady()`；
   - `StopMotion` 构造时已连接 `Canon::newCanonImageReady()` → `StopMotion::importImage()`，因此下载完成后自动进入导入流程。
5. **`StopMotion::importImage()` 写入 Level 与 Xsheet**：
   - 校验 `m_levelName` 非空；
   - 解析当前场景 `TApp::instance()->getCurrentScene()->getScene()`，取得当前相机、当前列句柄 `TApp::instance()->getCurrentColumn()`、当前帧句柄与 Xsheet；
   - 构造路径：
     - Level 文件：`m_filePath + (levelName + ".." + m_fileType)`；
     - 全分辨率 JPEG 目录：`levelName + "_FullRes"`；
     - Live View 历史图目录：`levelName + "_LiveView"`；
     - 临时文件：`parentDir + "temp.jpg"`；
   - 查找当前场景是否已有同名 Level：
     - 若存在但不是 `OVL_XSHLEVEL`，或文件路径不匹配、或分辨率与 `m_newImage` 不一致，`DVGui::error()` 返回；
     - 若目标帧文件已存在，`DVGui::MsgBox` 询问是否覆盖（`OVERWRITE`）；否则 `ADDFRAME`；
     - 若不存在同名 Level 但磁盘已有 Level 文件，先 `scene->loadLevel(actualLevelFp)`；
     - 否则调用 `scene->createNewLevel(OVL_XSHLEVEL, levelName, TDimension(), 0, levelFp)` 新建 `TXshSimpleLevel`；
   - 为新 Level 设置 `LevelProperties`：`DP_CustomDpi`、`setDpi()`、`setImageDpi()`、`setImageRes(...)`；
   - 若 `m_usingWebcam == false`，把 `temp.jpg` 复制到 `_FullRes` 目录（当 `Canon::m_useScaledImages` 为真），将 `m_lineUpImage` 以 JPEG 保存到 `_LiveView` 目录并写入 `m_liveViewImageMap` 缓存；
   - 创建 `TRaster32P raster = m_newImage; TRasterImageP ri(raster); ri->setDpi(levelDpi.x, levelDpi.y);`；
   - 关键数据状态：
     ```cpp
     sl->setFrame(fid, ri);
     sl->getProperties()->setDirtyFlag(true);
     sl->getProperties()->setIsStopMotion(true);
     sl->setIsReadOnly(true);
     sl->save();
     m_sl = sl;
     ```
   - 如配置了拍后回看时间 `m_reviewTimeDSec > 0 && !m_isTimeLapse`，暂停 Live View 并启动 `m_reviewTimer`，超时后 `onReviewTimeout()` 恢复 Live View 并把当前帧设置到 `m_xSheetFrameNumber - 1`；
   - **放置到 Xsheet**：
     - 若 `!getPlaceOnXSheet()`，只执行 `postImportProcess()` 并返回；
     - `row = m_xSheetFrameNumber - 1`，`col = TApp::instance()->getCurrentColumn()->getColumnIndex()`；
     - 若 `NEWLEVEL`：若当前 col 非空则 `col += 1; xsh->insertColumn(col);`，`xsh->insertCells(row, col); xsh->setCell(row, col, TXshCell(sl, fid));`，更新当前列，必要时把当前帧设置到 `row + 1`，`m_xSheetFrameNumber = row + 2` 并发射 `xSheetFrameNumberChanged(m_xSheetFrameNumber)`；
     - 若 `ADDFRAME`/`OVERWRITE`：用 `findCell()` 在 Xsheet 中查找相同 `(sl, fid)` 的单元格；若该单元格已存在则不再重复设置；否则优先放到已有同一 Level 的列底部 `findCol`，或插入新列 `setCell(row, col, ...)`；
   - **`StopMotion::postImportProcess()`**：
     - `saveXmlFile()` 将 LevelName、CurrentFrame、相机信息（Webcam/Canon 参数）写入 `levelName + ".xml"`；
     - 更新 `m_frameNumber`（支持普通模式 +1 或“帧号字母后缀”模式），发射 `frameNumberChanged`；
     - 调用 `refreshFrameInfo()`；
     - 如果是延时拍摄且 `m_intervalStarted`，调用 `restartInterval()`；
     - 通知核心状态变化：
       ```cpp
       TApp::instance()->getCurrentScene()->notifySceneChanged();
       TApp::instance()->getCurrentScene()->notifyCastChange();
       TApp::instance()->getCurrentXsheet()->notifyXsheetChanged();
       ```
       这三条通知触发 `TApp`、Xsheet、Schematic、FunctionViewer、Filmstrip 等所有可见面板的联动刷新。
6. **Live View 与相机的其他交互**：
   - `StopMotion::setXSheetFrameNumber(int frameNumber)` 会设置 `TApp::instance()->getCurrentFrame()->setFrame(frameNumber - 1)`、调用 `loadLineUpImage()`、发射 `xSheetFrameNumberChanged`、调用 `m_serial->sendSerialData()` 并 `TApp::instance()->getCurrentXsheet()->notifyXsheetChanged()`；
   - `StopMotion::loadLineUpImage()` 根据当前 Xsheet 行加载上一帧的 Live View 图像作为洋葱皮/对位参考图，`SceneViewer::drawScene()` 将其与实时取景叠加；
   - 若 `m_usingWebcam`，Live View 图像直接从 `sl->getFrame(frameId, false)->raster()` 读取；若为 Canon，则使用 `m_liveViewImageMap` 或 `_LiveView` 目录中保存的 JPEG 缓存。

---

## 5. 关键类与源码文件索引

### 5.1 应用入口、主壳与房间

- `main` — `toonz/sources/toonz/main.cpp`
- `TApp` — `toonz/sources/toonz/tapp.h`、`toonz/sources/toonz/tapp.cpp`
- `MainWindow`、`Room`、`RecentFiles` — `toonz/sources/toonz/mainwindow.h`、`toonz/sources/toonz/mainwindow.cpp`
- `TopBar`、`RoomTabWidget`、`StackedMenuBar`、`UrlOpener` — `toonz/sources/toonz/menubar.h`、`toonz/sources/toonz/menubar.cpp`
- `IoCmd` — `toonz/sources/toonz/iocommand.h`、`toonz/sources/toonz/iocommand.cpp`
- `TApplication` — `toonz/sources/include/toonz/tapplication.h`
- `TTool`、`TTool::Application` — `toonz/sources/include/tools/tool.h`、`toonz/sources/tnztools/tool.cpp`
- `TApp` 接口实现相关核心 Handle：
  - `TSceneHandle` — `toonz/sources/include/toonz/tscenehandle.h`、`toonz/sources/toonzlib/tscenehandle.cpp`
  - `TXsheetHandle` — `toonz/sources/include/toonz/txsheethandle.h`、`toonz/sources/toonzlib/txsheethandle.cpp`
  - `TXshLevelHandle` — `toonz/sources/include/toonz/txshlevelhandle.h`、`toonz/sources/toonzlib/txshlevelhandle.cpp`
  - `TFrameHandle` — `toonz/sources/include/toonz/tframehandle.h`、`toonz/sources/toonzlib/tframehandle.cpp`
  - `TColumnHandle` — `toonz/sources/include/toonz/tcolumnhandle.h`、`toonz/sources/toonzlib/tcolumnhandle.cpp`
  - `TObjectHandle` — `toonz/sources/include/toonz/tobjecthandle.h`、`toonz/sources/toonzlib/tobjecthandle.cpp`
  - `TOnionSkinMaskHandle` — `toonz/sources/include/toonz/tonionskinmaskhandle.h`、`toonz/sources/toonzlib/tonionskinmaskhandle.cpp`
  - `TPaletteHandle` — `toonz/sources/include/toonz/tpalettehandle.h`、`toonz/sources/toonzlib/tpalettehandle.cpp`
  - `TFxHandle` — `toonz/sources/include/toonz/tfxhandle.h`、`toonz/sources/toonzlib/tfxhandle.cpp`
  - `PaletteController` — `toonz/sources/include/toonz/palettecontroller.h`、`toonz/sources/toonzlib/palettecontroller.cpp`
  - `ToolHandle` — `toonz/sources/include/tools/toolhandle.h`、`toonz/sources/tnztools/toolhandle.cpp`

### 5.2 停靠系统与面板框架

- `DockLayout`、`DockWidget`、`Region`、`DockPlaceholder`、`DockSeparator`、`DockDecoAllocator`、`DockingCheck` — `toonz/sources/toonzqt/docklayout.h`、`toonz/sources/toonzqt/docklayout.cpp`、`toonz/sources/toonzqt/dockwidget.cpp`
- `DockTabStrip`、`DockTabMergePreview`、`TabBarContainter` — `toonz/sources/toonzqt/docktabstrip.h`、`toonz/sources/toonzqt/docktabstrip.cpp`
- `TMainWindow`、`TDockWidget` — `toonz/sources/toonzqt/tdockwindows.h`、`toonz/sources/toonzqt/tdockwindows.cpp`
- `TPanel`、`TPanelFactory`、`TPanelTitleBar`、`TPanelTitleBarButton`、`TPanelTitleBarButtonSet` — `toonz/sources/toonz/pane.h`、`toonz/sources/toonz/pane.cpp`
- `FunctionViewerPanel`、`SchematicScenePanel`、`PaletteViewerPanel`、`StyleEditorPanel`、`ComboViewerPanelContainer`、`SceneViewerPanelContainer`、`FlipbookPanel`、`FlipbookBasePanel`、`FxSettingsPanel`、`StopMotionPanelFactory` — `toonz/sources/toonz/tpanels.h`、`toonz/sources/toonz/tpanels.cpp`
- `OpenFloatingPanel` — `toonz/sources/toonz/floatingpanelcommand.h`、`toonz/sources/toonz/floatingpanelcommand.cpp`
- `CustomPanelManager` — `toonz/sources/toonz/custompanelmanager.h`、`toonz/sources/toonz/custompanelmanager.cpp`

### 5.3 命令、菜单与快捷键

- `CommandManager`、`CommandManager::Node`、`CommandHandlerInterface`、`CommandHandlerHelper`、`setCommandHandler`、`MenuItemHandler`、`OpenPopupCommandHandler`、`DVAction`、`DVMenuAction`、`AuxActionsCreator`、`AuxActionsCreatorManager` — `toonz/sources/include/toonzqt/menubarcommand.h`、`toonz/sources/toonzqt/menubarcommand.cpp`
- 命令 ID 宏 — `toonz/sources/toonz/menubarcommandids.h`
- `MainWindow::defineActions`、`createAction`、`createMenuWindowsAction`、`createStopMotionAction` — `toonz/sources/toonz/mainwindow.cpp`
- `ShortcutPopup`、`ShortcutTree`、`ShortcutItem`、`ShortcutViewer` — `toonz/sources/toonz/shortcutpopup.h`、`toonz/sources/toonz/shortcutpopup.cpp`
- 工具选项/预设快捷键动态命令 — `toonz/sources/toonz/tooloptionsshortcutinvoker.h`、`toonz/sources/toonz/tooloptionsshortcutinvoker.cpp`、`toonz/sources/toonz/toolpresetcommandmanager.h`、`toonz/sources/toonz/toolpresetcommandmanager.cpp`
- `MenubarPopup` — `toonz/sources/toonz/menubarpopup.h`、`toonz/sources/toonz/menubarpopup.cpp`

### 5.4 `toonzqt` 可复用视图与控件

- 函数曲线：
  - `FunctionViewer` — `toonz/sources/include/toonzqt/functionviewer.h`、`toonz/sources/toonzqt/functionviewer.cpp`
  - `FunctionTreeView`、`FunctionTreeModel` — `toonz/sources/include/toonzqt/functiontreeviewer.h`、`toonz/sources/toonzqt/functiontreeviewer.cpp`
  - `FunctionPanel` — `toonz/sources/include/toonzqt/functionpanel.h`、`toonz/sources/toonzqt/functionpanel.cpp`
  - `FunctionSheet` — `toonz/sources/include/toonzqt/functionsheet.h`、`toonz/sources/toonzqt/functionsheet.cpp`
  - `FunctionSegmentViewer` — `toonz/sources/include/toonzqt/functionsegmentviewer.h`、`toonz/sources/toonzqt/functionsegmentviewer.cpp`
  - `FunctionToolbar` — `toonz/sources/include/toonzqt/functiontoolbar.h`、`toonz/sources/toonzqt/functiontoolbar.cpp`
  - `FunctionSelection` — `toonz/sources/include/toonzqt/functionselection.h`、`toonz/sources/toonzqt/functionselection.cpp`
  - `FunctionKeyframeNavigator` — `toonz/sources/include/toonzqt/functionkeyframenavigator.h`、`toonz/sources/toonzqt/functionkeyframenavigator.cpp`
- Schematic：
  - `SchematicViewer`、`SchematicSceneViewer`、`SchematicScene` — `toonz/sources/include/toonzqt/schematicviewer.h`、`toonz/sources/toonzqt/schematicviewer.cpp`
  - `StageSchematicScene` — `toonz/sources/include/toonzqt/stageschematicscene.h`、`toonz/sources/toonzqt/stageschematicscene.cpp`
  - `FxSchematicScene` — `toonz/sources/include/toonzqt/fxschematicscene.h`、`toonz/sources/toonzqt/fxschematicscene.cpp`
  - `SchematicNode`、`SchematicPort`、`SchematicLink` — `toonz/sources/include/toonzqt/schematicnode.h`、`toonz/sources/toonzqt/schematicnode.cpp`
  - `StageSchematicNode` — `toonz/sources/include/toonzqt/stageschematicnode.h`、`toonz/sources/toonzqt/stageschematicnode.cpp`
  - `FxSchematicNode` — `toonz/sources/include/toonzqt/fxschematicnode.h`、`toonz/sources/toonzqt/fxschematicnode.cpp`
  - `StageObjectSelection` — `toonz/sources/toonzqt/stageobjectselection.h`、`toonz/sources/toonzqt/stageobjectselection.cpp`
  - `FxSelection` — `toonz/sources/include/toonzqt/fxselection.h`、`toonz/sources/toonzqt/fxselection.cpp`
- 调色板与风格：
  - `PaletteViewer` — `toonz/sources/include/toonzqt/paletteviewer.h`、`toonz/sources/toonzqt/paletteviewer.cpp`
  - `PaletteViewerGUI`、`PageViewer` 相关页面 — `toonz/sources/include/toonzqt/paletteviewergui.h`、`toonz/sources/toonzqt/paletteviewergui.cpp`
  - `StudioPaletteViewer` — `toonz/sources/include/toonzqt/studiopaletteviewer.h`、`toonz/sources/toonzqt/studiopaletteviewer.cpp`
  - `StyleEditor` — `toonz/sources/include/toonzqt/styleeditor.h`、`toonz/sources/toonzqt/styleeditor.cpp`
  - `StyleSelection` — `toonz/sources/include/toonzqt/styleselection.h`、`toonz/sources/toonzqt/styleselection.cpp`
  - `SwatchViewer` — `toonz/sources/include/toonzqt/swatchviewer.h`、`toonz/sources/toonzqt/swatchviewer.cpp`
  - `StyleNameEditor`、`StyleIndexLineEdit` — `toonz/sources/include/toonzqt/stylenameeditor.h`、`toonz/sources/include/toonzqt/styleindexlineedit.h`
- 播放控制与公共控件：
  - `FlipConsole`、`FlipConsoleOwner` — `toonz/sources/include/toonzqt/flipconsole.h`、`toonz/sources/include/toonzqt/flipconsoleowner.h`、`toonz/sources/toonzqt/flipconsole.cpp`
  - `DVGui::Dialog`、`DVGui::MsgBox`、`DVGui::MsgBoxInPopup`、`DVGui::createMsgBox`、`DVGui::Separator` — `toonz/sources/include/toonzqt/dvdialog.h`、`toonz/sources/toonzqt/dvdialog.cpp`
  - `DVGui::ColorField`、`DVGui::DoubleField`、`DVGui::IntField`、`DVGui::FileField`、`DVGui::LineEdit`、`DVGui::TabBar` — `toonz/sources/include/toonzqt/colorfield.h`、`doublefield.h`、`intfield.h`、`filefield.h`、`lineedit.h`、`tabbar.h`
  - `DVGui::DoubleField` 等控件的实现：`toonz/sources/toonzqt/doublefield.cpp`、`intfield.cpp`、`colorfield.cpp`、`filefield.cpp`、`lineedit.cpp`、`tabbar.cpp`
  - `FxSettings` — `toonz/sources/include/toonzqt/fxsettings.h`、`toonz/sources/toonzqt/fxsettings.cpp`
  - `ParamField` 及参数控件 — `toonz/sources/include/toonzqt/paramfield.h`、`toonz/sources/toonzqt/paramfield.cpp`
  - `FxHistogramRender` — `toonz/sources/include/toonzqt/fxhistogramrender.h`、`toonz/sources/toonzqt/fxhistogramrender.cpp`
  - `InsertFxPopup` — `toonz/sources/include/toonzqt/insertfxpopup.h`、`toonz/sources/toonzqt/insertfxpopup.cpp`
  - `AddFxContextMenu` — `toonz/sources/include/toonzqt/addfxcontextmenu.h`、`toonz/sources/toonzqt/addfxcontextmenu.cpp`
  - `TSelection`、`TSelectionHandle` — `toonz/sources/include/toonzqt/selection.h`、`toonz/sources/include/toonzqt/tselectionhandle.h`、`toonz/sources/toonzqt/tselectionhandle.cpp`
  - `TMessageViewer`、`TMessageRepository` — `toonz/sources/include/toonzqt/tmessageviewer.h`、`toonz/sources/toonzqt/tmessageviewer.cpp`
  - `ScriptConsole` — `toonz/sources/include/toonzqt/scriptconsole.h`、`toonz/sources/toonzqt/scriptconsole.cpp`
  - `IconGenerator` — `toonz/sources/include/toonzqt/icongenerator.h`、`toonz/sources/toonzqt/icongenerator.cpp`
  - `ImageUtils` — `toonz/sources/include/toonzqt/imageutils.h`、`toonz/sources/toonzqt/imageutils.cpp`
  - `LutCalibrator` — `toonz/sources/include/toonzqt/lutcalibrator.h`、`toonz/sources/toonzqt/lutcalibrator.cpp`
  - `ScreenBoard` — `toonz/sources/include/toonzqt/screenboard.h`、`toonz/sources/toonzqt/screenboard.cpp`
  - `SeeThroughWindowMode` — `toonz/sources/include/toonzqt/seethroughwindow.h`、`toonz/sources/toonzqt/seethroughwindow.cpp`
  - `ThemeManager` — 声明于 `toonz/sources/include/toonzqt/gutil.h`，实现位于 `toonz/sources/toonzqt/gutil.cpp`

### 5.5 `toonz` 核心工作区视图与面板

- `SceneViewer` — `toonz/sources/toonz/sceneviewer.h`、`toonz/sources/toonz/sceneviewer.cpp`、`toonz/sources/toonz/sceneviewerevents.cpp`、`toonz/sources/toonz/sceneviewerevents.h`
- `BaseViewerPanel`、`SceneViewerPanel` — `toonz/sources/toonz/viewerpane.h`、`toonz/sources/toonz/viewerpane.cpp`
- `ComboViewerPanel` — `toonz/sources/toonz/comboviewerpane.h`、`toonz/sources/toonz/comboviewerpane.cpp`
- `Previewer` — `toonz/sources/toonz/previewer.h`、`toonz/sources/toonz/previewer.cpp`
- `XsheetViewer` — `toonz/sources/toonz/xsheetviewer.h`、`toonz/sources/toonz/xsheetviewer.cpp`
- `XsheetGUI::CellArea` — `toonz/sources/toonz/xshcellviewer.h`、`toonz/sources/toonz/xshcellviewer.cpp`
- `XsheetGUI::ColumnArea` — `toonz/sources/toonz/xshcolumnviewer.h`、`toonz/sources/toonz/xshcolumnviewer.cpp`
- `XsheetGUI::RowArea` — `toonz/sources/toonz/xshrowviewer.h`、`toonz/sources/toonz/xshrowviewer.cpp`
- `XsheetGUI::NoteWidget`/`NoteArea` — `toonz/sources/toonz/xshnoteviewer.h`、`toonz/sources/toonz/xshnoteviewer.cpp`
- `XsheetToolbar` — `toonz/sources/toonz/xshtoolbar.h`、`toonz/sources/toonz/xshtoolbar.cpp`
- `FrameHeadGadget` — `toonz/sources/toonz/frameheadgadget.h`、`toonz/sources/toonz/frameheadgadget.cpp`
- `XshCellMover`、`XsheetDragTool` — `toonz/sources/toonz/xshcellmover.h`、`toonz/sources/toonz/xsheetdragtool.h`
- `Filmstrip`、`FilmstripFrames` — `toonz/sources/toonz/filmstrip.h`、`toonz/sources/toonz/filmstrip.cpp`
- `FilmstripSelection` — `toonz/sources/toonz/filmstripselection.h`
- `FileBrowser`、`FileBrowserPopup`、`DvDirModel` — `toonz/sources/toonz/filebrowser.h`、`toonz/sources/toonz/filebrowser.cpp`、`toonz/sources/toonz/filebrowsermodel.cpp`、`toonz/sources/toonz/filebrowserpopup.h`、`toonz/sources/toonz/filebrowserpopup.cpp`
- `SceneBrowser` — `toonz/sources/toonz/scenebrowser.h`、`toonz/sources/toonz/scenebrowser.cpp`
- `CastBrowser`、`CastTreeViewer` — `toonz/sources/toonz/castviewer.h`、`toonz/sources/toonz/castviewer.cpp`
- `DvItemViewer`、`DvItemListModel` — `toonz/sources/toonz/dvitemview.h`、`toonz/sources/toonz/dvitemview.cpp`
- `DvDirTreeView` — `toonz/sources/toonz/dvdirtreeview.h`、`toonz/sources/toonz/dvdirtreeview.cpp`
- `FlipBook`、`FlipBookPool` — `toonz/sources/toonz/flipbook.h`、`toonz/sources/toonz/flipbook.cpp`
- 其他关键工作区面板类：
  - `HistoryPane`、`History` — `toonz/sources/toonz/historypane.h`、`toonz/sources/toonz/history.h`、`toonz/sources/toonz/history.cpp`
  - `TasksViewer` — `toonz/sources/toonz/tasksviewer.h`、`toonz/sources/toonz/tasksviewer.cpp`
  - `BatchServersViewer` — `toonz/sources/toonz/batchserversviewer.h`、`toonz/sources/toonz/batchserversviewer.cpp`
  - `Toolbar` — `toonz/sources/toonz/toolbar.h`、`toonz/sources/toonz/toolbar.cpp`
  - `ToolOptions` — `toonz/sources/include/tools/tooloptions.h`、`toonz/sources/tnztools/tooloptions.cpp`
  - `CommandBar` — `toonz/sources/toonz/commandbar.h`、`toonz/sources/toonz/commandbar.cpp`
  - `ToolPropertiesPanel` — `toonz/sources/toonz/toolpropertiespanel.h`、`toonz/sources/toonz/toolpropertiespanel.cpp`
  - `BrushPresetPanel` — `toonz/sources/toonz/brushpresetpanel.h`、`toonz/sources/toonz/brushpresetpanel.cpp`
  - `ScriptConsolePanel` — `toonz/sources/toonz/scriptconsolepanel.h`、`toonz/sources/toonz/scriptconsolepanel.cpp`
  - `MessagePanel` — `toonz/sources/toonz/messagepanel.h`、`toonz/sources/toonz/messagepanel.cpp`
  - `CleanupSettingsPane` — `toonz/sources/toonz/cleanupsettingspane.h`、`toonz/sources/toonz/cleanupsettingspane.cpp`
  - `AlignmentPane` — `toonz/sources/toonz/alignmentpane.h`、`toonz/sources/toonz/alignmentpane.cpp`
  - `VectorGuidedDrawingPane` — `toonz/sources/toonz/vectorguideddrawingpane.h`、`toonz/sources/toonz/vectorguideddrawingpane.cpp`
  - `ColorModelViewer` — `toonz/sources/toonz/colormodelviewer.h`、`toonz/sources/toonz/colormodelviewer.cpp`

### 5.6 `stopmotion` 定格动画

- `StopMotion` — `toonz/sources/stopmotion/stopmotion.h`、`toonz/sources/stopmotion/stopmotion.cpp`
- `StopMotionController` — `toonz/sources/stopmotion/stopmotioncontroller.h`、`toonz/sources/stopmotion/stopmotioncontroller.cpp`
- `Webcam` — `toonz/sources/stopmotion/webcam.h`、`toonz/sources/stopmotion/webcam.cpp`
- `Canon` — `toonz/sources/stopmotion/canon.h`、`toonz/sources/stopmotion/canon.cpp`
- `StopMotionSerial` — `toonz/sources/stopmotion/stopmotionserial.h`、`toonz/sources/stopmotion/stopmotionserial.cpp`
- `StopMotionLight` — `toonz/sources/stopmotion/stopmotionlight.h`、`toonz/sources/stopmotion/stopmotionlight.cpp`
- `JpgConverter` — `toonz/sources/stopmotion/jpgconverter.h`、`toonz/sources/stopmotion/jpgconverter.cpp`
- Stop Motion 与主程序集成相关：
  - `StopMotionPanelFactory` — `toonz/sources/toonz/tpanels.cpp`
  - `main.cpp` 相关菜单动作 `MI_OpenStopMotionPanel`、`MI_StopMotion*` — `toonz/sources/toonz/mainwindow.cpp`、`toonz/sources/toonz/menubarcommandids.h`
  - `SceneViewer` 实时取景/拍帧按键/Canon 拾取 — `toonz/sources/toonz/sceneviewer.cpp`、`toonz/sources/toonz/sceneviewer.h`、`toonz/sources/toonz/sceneviewerevents.cpp`
  - Xsheet 相机行指示 — `toonz/sources/toonz/xshrowviewer.cpp`、`toonz/sources/toonz/xshrowviewer.h`

### 5.7 撤销/重做与工具实现接口

- `TUndo`、`TUndoManager`、`TUndoScopedBlock` — `toonz/sources/include/tundo.h`、`toonz/sources/common/tcore/tundo.cpp`
- `TTool::notifyImageChanged()`、`notifyImageChanged(const TFrameId&, TXshSimpleLevel*)` — `toonz/sources/tnztools/tool.cpp`
- `ToolUtils::TToolUndo`、`ToolUtils::TRasterUndo` — `toonz/sources/tnztools/toolutils.cpp`
- 具体绘图工具示例：`FullColorBrushTool` — `toonz/sources/tnztools/fullcolorbrushtool.cpp`、`toonz/sources/tnztools/fullcolorbrushtool.h`

---

## 6. 二次开发指南与扩展点

### 6.1 如何新增一个可停靠的 `TPanel` 面板

新增面板需要同时完成后四件事：

1. **继承 `TPanel`**，内容放进子 widget，设置 panelType 对应的 `objectName` 与窗口标题。
2. **编写 `TPanelFactory` 子类并静态实例化**，让 `TPanelFactory` 构造函数把自己注册进全局 `QMap`。
3. **通过 `MainWindow::defineActions()` 创建菜单命令**，并用 `OpenFloatingPanel` 连接到 `TPanelFactory`（或直接把面板放进默认 Room 布局）。
4. **遵循 `showEvent`/`hideEvent` 订阅规范**：可见时连接 Handle 信号，隐藏时断开。

#### 6.1.1 面板类骨架

以新增 `MyPanel` 为例（假设头文件为 `toonz/sources/toonz/mypanel.h`，实现为 `toonz/sources/toonz/mypanel.cpp`）：

```cpp
// toonz/sources/toonz/mypanel.h
#pragma once
#include "pane.h"

class MyPanel final : public TPanel {
  Q_OBJECT

public:
  explicit MyPanel(QWidget *parent = nullptr);

protected:
  void showEvent(QShowEvent *e) override;
  void hideEvent(QHideEvent *e) override;

private slots:
  void onXsheetChanged();
};
```

```cpp
// toonz/sources/toonz/mypanel.cpp
#include "mypanel.h"
#include "tapp.h"
#include "toonz/txsheethandle.h"

MyPanel::MyPanel(QWidget *parent) : TPanel(parent) {
  // 实际内容 widget；可以是任意 QWidget，或 toonzqt 的 FunctionViewer/PaletteViewer 等
  setWidget(new QLabel(tr("My Panel"), this));
  setMinimumSize(240, 160);
  resize(360, 240);
}

void MyPanel::showEvent(QShowEvent *e) {
  TPanel::showEvent(e);

  TApp *app = TApp::instance();
  connect(app->getCurrentXsheet(), &TXsheetHandle::xsheetChanged,
          this, &MyPanel::onXsheetChanged, Qt::UniqueConnection);

  // 如有多个 Handle，建议先 disconnect 再 connect，或使用 UniqueConnection
}

void MyPanel::hideEvent(QHideEvent *e) {
  TApp *app = TApp::instance();
  app->getCurrentXsheet()->disconnect(this);
  TPanel::hideEvent(e);
}

void MyPanel::onXsheetChanged() {
  if (!isVisible()) return;
  // 只读取当前状态并刷新本面板，不要无条件再调用 Handle 的 notify*()
}
```

注意：

- `TPanel` 本身没有重写 `showEvent`/`hideEvent`；调用 `TPanel::showEvent(e)` 实际解析到 `QWidget` 的基类实现。如果只关心本面板逻辑，也可像 `SchematicScenePanel` 那样省略基类调用，但保持 Qt 基类行为通常更稳妥。
- 如果面板内部持有 `TApp` 之外的生命周期较短的对象，应使用 `QPointer` 或确保其 parent 为面板自身，避免悬空指针。
- 如果面板需要保存自身设置，可以让内容 widget 实现 `SaveLoadQSettings`（声明于 `toonz/sources/include/saveloadqsettings.h`）；`Room::save()`/`Room::load()` 与 `TPanel::~TPanel()` 会自动调用其 `save()`/`load()`。

#### 6.1.2 工厂类与静态注册

在 `toonz/sources/toonz/tpanels.cpp` 中（或新增一个被加入 `toonz/CMakeLists.txt` 的源文件）注册：

```cpp
class MyPanelFactory final : public TPanelFactory {
public:
  MyPanelFactory() : TPanelFactory("MyPanel") {}

  TPanel *createPanel(QWidget *parent) override {
    MyPanel *panel = new MyPanel(parent);
    panel->setObjectName(getPanelType());
    panel->setWindowTitle(QObject::tr("My Panel"));
    panel->setIsMaximizable(false);
    // 若需要房间绑定功能（Bind to Room）：
    panel->addRoomBindButton();
    return panel;
  }

  void initialize(TPanel *panel) override {
    // 若使用重写的 createPanel() 构造自定义 TPanel 子类，这里不需要实现；
    // 保持与现有 SchematicScenePanelFactory 等一致的约定。
    Q_UNUSED(panel);
  }
} myPanelFactory;
```

注册机制由 `toonz/sources/toonz/pane.cpp` 提供：

```cpp
Q_GLOBAL_STATIC(QMap<QString, TPanelFactory *>, factoryTable)

TPanelFactory::TPanelFactory(const QString &panelType)
    : m_panelType(panelType) {
  assert(tableInstance().count(panelType) == 0);
  tableInstance()[m_panelType] = this;
}

TPanel *TPanelFactory::createPanel(QWidget *parent, const QString &panelType) {
  auto it = tableInstance().find(panelType);
  if (it != tableInstance().end()) {
    TPanel *panel = it.value()->createPanel(parent);
    panel->setPanelType(panelType.toStdString());
    return panel;
  }
  if (panelType.startsWith(QStringLiteral("Custom_"))) {
    QString customType = panelType.mid(7);
    return CustomPanelManager::instance()->createCustomPanel(customType, parent);
  }
  // 通用回退
  TPanel *panel = new TPanel(parent);
  panel->setPanelType(panelType.toStdString());
  panel->addRoomBindButton();
  return panel;
}
```

当工厂重写 `createPanel(QWidget *parent)` 时，不会自动执行基类 `TPanelFactory::createPanel(QWidget*)` 中的 `addRoomBindButton()`，因此需要像上面的骨架一样手动调用。若只重写 `initialize(TPanel *panel)`（基类会创建普通 `TPanel` 并自动添加房间绑定按钮），则简单面板可以直接在 `initialize()` 中 `setWidget(...)`。

#### 6.1.3 菜单入口与打开命令

在 `toonz/sources/toonz/menubarcommandids.h` 添加：

```cpp
#define MI_OpenMyPanel "MI_OpenMyPanel"
```

在 `toonz/sources/toonz/mainwindow.cpp` 的 `MainWindow::defineActions()` 中添加菜单动作（放在 Windows 菜单定义区域）：

```cpp
createMenuWindowsAction(MI_OpenMyPanel,
                        QT_TR_NOOP("&My Panel"), "",
                        "");
```

在 `toonz/sources/toonz/tpanels.cpp` 中创建浮动面板命令：

```cpp
OpenFloatingPanel openMyPanelCommand(
    MI_OpenMyPanel, "MyPanel", QObject::tr("My Panel"));
```

此外，如果项目在 Windows/Cygwin 使用房间专属的 `*_menubar.xml` 菜单文件，还需要在相应 XML 的 Windows 菜单下加入：

```xml
<command>MI_OpenMyPanel</command>
```

在非 Windows 平台 `StackedMenuBar::loadAndAddMenubar()` 使用 `createFullMenuBar()`，所以还需要确保 `createFullMenuBar()` 中相应 `windowsMenu` 通过 `addMenuItem(windowsMenu, MI_OpenMyPanel);` 加入（见 `toonz/sources/toonz/menubar.cpp`）。

#### 6.1.4 加入默认 Room 布局

如果希望面板默认出现在某个 Room 中，可在 `MainWindow::createPltEditRoom()` 等默认房间构造逻辑中按现有模式安装（示例参考 `createPltEditRoom()` / `createXsheetRoom()`）：

```cpp
TPanel *myPane = TPanelFactory::createPanel(room, "MyPanel");
if (myPane) {
  room->addDockWidget(myPane);
  DockLayout *layout = room->dockLayout();
  layout->dockItem(myPane, viewer, Region::right);
}
```

或者让用户通过 `OpenMyPanelCommand` 打开后手动停靠，再由 `Room::save()` 写入 `roomX.ini`。如果直接编辑房间 `.ini` 文件，需要注意：

- `pane_0`、`pane_1`… 的顺序决定 `geometries` 向量与面板的对应顺序（`Room::load()` 按数字索引顺序读取，不依赖 `childGroups()` 的字典序）；
- `name` 必须是工厂注册的 `panelType`（也是 panel 的 `objectName`）；
- `hierarchy` 必须与 `DockLayout::saveState()` 产生的区域结构字符串一致；
- 更安全的做法是通过 UI 停靠后保存，或在 `create*Room()` 中通过 `DockLayout::dockItem()` 生成默认布局。

若面板定义在新的 `.h/.cpp` 文件中，需要把它们加入 `toonz/sources/toonz/CMakeLists.txt`：带 `Q_OBJECT` 的头文件加入 `MOC_HEADERS`，`.cpp` 加入 `SOURCES`；若只是扩展 `tpanels.cpp` 则无需修改 CMake。

### 6.2 如何注册一个带快捷键的 `CommandManager` 命令

#### 6.2.1 定义命令 ID

在 `toonz/sources/toonz/menubarcommandids.h` 中添加宏：

```cpp
#define MI_MyCommand "MI_MyCommand"
```

如果命令属于通用 `toonzqt` 命令集，也可放在 `toonz/sources/include/toonzqt/viewcommandids.h` 或 `selectioncommandids.h` 中；Stop Motion 命令按现有约定放在 `menubarcommandids.h`。

#### 6.2.2 在主窗口定义 QAction 与默认快捷键

在 `toonz/sources/toonz/mainwindow.cpp` 的 `MainWindow::defineActions()` 中：

```cpp
QAction *act = createMenuWindowsAction(
    MI_MyCommand,
    QT_TR_NOOP("&My Command"),
    "Ctrl+Alt+M",          // 默认快捷键；空字符串表示默认无快捷键
    "");                   // 图标名；空表示无图标
```

如果需要自定义开关/工具类行为，可以使用：

- `createStopMotionAction(MI_... , ..., "Ctrl+...")` → 类型为 `StopMotionCommandType`
- `createMenuFileAction` / `createMenuEditAction` / `createMenuXsheetAction` / `createMenuViewAction` 等
- `createToggle` / `createMiscAction` / `createRoom...` 等方式

这些辅助函数最终都调用 `createAction()` → `CommandManager::instance()->define(id, type, defaultShortcut.toStdString(), action, iconSVGName)`。

注意 `createAction()` 已经完成：

- `new DVAction(tr(name), this)`；
- `addAction(action)` 加入 `MainWindow`，保证主窗口快捷键可分发；
- macOS 上设置 `QAction::setMenuRole`（Preferences/Quit/About 特殊角色，其余 `NoRole`）；
- `CommandManager::define()` 设置 `Qt::ApplicationShortcut` 与默认 `QKeySequence`。

同一个 `CommandId` 只能 `define()` 一次；重复定义会触发 `assert(!"Duplicate command id")`。

#### 6.2.3 编写并静态实例化 `MenuItemHandler` 子类

推荐沿用源码中的静态对象模式：

```cpp
// 可放在新文件 mycommand.cpp 中，并加入 toonz/CMakeLists.txt 的 SOURCES
#include "toonzqt/menubarcommand.h"
#include "toonz/menubarcommandids.h"
#include "tapp.h"
#include "toonz/txsheethandle.h"

class MyCommand final : public MenuItemHandler {
public:
  MyCommand() : MenuItemHandler(MI_MyCommand) {}

  void execute() override {
    TApp *app = TApp::instance();
    // 执行实际业务；若修改 Xsheet/Level，应使用 TUndoManager 注册撤销
    app->getCurrentXsheet()->notifyXsheetChanged();
  }
} myCommand;
```

`MenuItemHandler` 构造函数执行时会把 `this` 包装为 `CommandHandlerHelper<MenuItemHandler>` 并设置到 `CommandManager` 对应 `Node`。`MainWindow::defineActions()` 随后为该 ID 绑定 `QAction` 时，`define()` 会发现同一 `Node` 已有 `m_handler`，自动把 QAction 的 `enabled` 状态按 `m_enabled && (!!m_handler || actionGroup)` 更新。

如果处理器逻辑属于某个已有对象（例如 `MainWindow` 自身的槽），也可以不定义静态子类，直接在 `MainWindow` 构造函数中使用模板函数：

```cpp
setCommandHandler(MI_MyCommand, this, &MainWindow::onMyCommand);
```

其中 `setCommandHandler` 定义于 `toonz/sources/include/toonzqt/menubarcommand.h`，内部创建 `CommandHandlerHelper<T>`。

对于弹窗命令，可使用：

```cpp
OpenPopupCommandHandler<MyDialog> openMyDialogCmd(MI_OpenMyDialog);
```

对于浮动面板命令，可直接使用 `OpenFloatingPanel`：

```cpp
OpenFloatingPanel openMyPanelCommand(
    MI_OpenMyPanel, "MyPanel", QObject::tr("My Panel"));
```

#### 6.2.4 快捷键集成与用户覆盖

- 默认快捷键在 `defineActions()` 中通过 `define()` 设置到 QAction 并登记到 `m_shortcutTable`。
- `MainWindow` 构造顺序为：`defineActions()` → `CommandManager::loadShortcuts()`；`loadShortcuts()` 读取 `ToonzFolder::getMyModuleDir() + "shortcuts.ini"` 的 `[shortcuts]` 组，按 ID 覆盖 `QAction::setShortcut()`，并处理快捷键冲突（移除旧映射）。
- 用户在 `ShortcutPopup` 中修改快捷键时，`ShortcutViewer::onEditingFinished()` 调用 `CommandManager::setShortcut(QAction*, std::string, bool)`；该方法会写回 `shortcuts.ini`。若 `keepDefault=true`，还会清除旧命令的持久化快捷键项。
- 若命令是切换型浮动面板命令，`OpenFloatingPanel::execute()` 会在 `Preferences::getBoolValue(togglePanelWithShortcut)` 与 `CommandManager::executeTriggeredByShortcut()` 同时为真时，优先关闭同类型可见浮动面板或恢复隐藏面板；`executeTriggeredByShortcut()` 依赖 `DVAction::event` 在 `QEvent::Shortcut` 时调用 `setPendingShortcutAction(this)`。
- 如果命令应出现在菜单 XML 中，在对应的 `*_menubar.xml` 添加 `<command>MI_MyCommand</command>`；如果不是 Windows 或使用 `createFullMenuBar()`，还要在 `StackedMenuBar::createFullMenuBar()` 对应菜单中 `addMenuItem(menu, MI_MyCommand)`。

### 6.3 如何正确订阅 `TApp` 的 Handle 信号并避免循环刷新与悬空连接

#### 6.3.1 按可见性动态连接/断开

所有高频 UI 刷新面板都应遵循现有模式：

```cpp
void MyPanel::showEvent(QShowEvent *e) {
  TPanel::showEvent(e);

  TApp *app = TApp::instance();
  // 先清理旧连接，避免 showEvent 被重复触发时重复 connect
  app->getCurrentXsheet()->disconnect(this);
  app->getCurrentFrame()->disconnect(this);
  app->getCurrentLevel()->disconnect(this);

  connect(app->getCurrentXsheet(), &TXsheetHandle::xsheetChanged,
          this, &MyPanel::onXsheetChanged, Qt::UniqueConnection);
  connect(app->getCurrentFrame(), &TFrameHandle::frameSwitched,
          this, &MyPanel::onFrameSwitched, Qt::UniqueConnection);
  connect(app->getCurrentLevel(), &TXshLevelHandle::xshLevelChanged,
          this, &MyPanel::onLevelChanged, Qt::UniqueConnection);
}

void MyPanel::hideEvent(QHideEvent *e) {
  TApp *app = TApp::instance();
  app->getCurrentXsheet()->disconnect(this);
  app->getCurrentFrame()->disconnect(this);
  app->getCurrentLevel()->disconnect(this);
  TPanel::hideEvent(e);
}
```

要点：

- 使用 `this` 作为 receiver 的 `connect` 会在 receiver 析构时自动断开；但隐藏（不是销毁）的面板仍会收到信号并触发无效刷新，所以必须在 `hideEvent` 中显式 `disconnect`。
- `handle->disconnect(this)` 会断开该 Handle 发往 `this` 的所有信号，适合“一次性断开本面板所有订阅”；如果同一 Handle 同时连到多个接收者，不会误伤其他面板。
- `Qt::UniqueConnection` 可防止重复连接导致的“一次信号多次刷新”；但显式先 `disconnect` 更清晰，且与源码中 `FunctionViewer::setXsheetHandle`、`PaletteViewer::setPaletteHandle` 的做法一致。
- 如果接收者不是 QObject 或生命周期复杂，使用 `QPointer<...>`，并避免在 `connect` 中捕获裸 `this` 的生命周期短于 sender 的对象。

#### 6.3.2 避免循环刷新与重入

1. **只在状态确实变化时调用 `notify*()`**
   - Handle 的 setter 本身大多有相等性检查：例如 `TObjectHandle::setObjectId()`、`TFrameHandle` 的 setter、`TSceneHandle::setDirtyFlag()`、`TColumnHandle::setColumnIndex()`。在槽函数中不要无条件重复 set 同一个值或调用 `notifyXsheetChanged()`。
   - 例如在 `onObjectChanged` 中只更新视图，不要再次 `notifyObjectIdChanged()`，否则会形成 `objectChanged → notifyObjectIdChanged → objectChanged` 循环。

2. **区分“拖拽中”与“拖拽结束”**
   - `TObjectHandle::objectChanged(bool isDragging)`、`TPaletteHandle::colorStyleChanged(bool)` 在拖拽期间会高频触发。
   - 参考 `FunctionViewer::onStageObjectChanged(bool isDragging)`：`isDragging == true` 时只 `m_functionGraph->update()`，不重建树/数值表；`isDragging == false` 时才 `m_treeView->updateAll()`、`m_numericalColumns->updateAll()`。
   - `TApp::onLevelColorStyleChanged()` 只由 `colorStyleChangedOnMouseRelease()` 触发，而 `onLevelColorStyleSwitched()` 处理切换样式，不是每次拖动都处理。

3. **使用保护区/Guard 与 `QSignalBlocker`**
   - `TApp::m_updatingXshLevel` 是典型保护标志：更新 `TXshLevelHandle` 时阻止 `onXshLevelSwitched()` 清空调色板；`TApp::m_saveInProgress` 阻止保存期间撤销。
   - 程序化同步控件时，例如 `StopMotionController::onAlwaysUseLiveViewImagesToggled(bool on)` 使用 `m_alwaysUseLiveViewImagesButton->blockSignals(true); setChecked(on); blockSignals(false);`。现代 Qt 可用 `QSignalBlocker blocker(widget);`。
   - 如果某个槽必须回写状态，先比较目标值与当前值：
     ```cpp
     if (m_handle->getStyleIndex() == newIndex) return;
     ```

4. **不要从只读响应槽中无条件再广播同一种信号**
   - 典型反例：在 `xsheetChanged` 槽中无条件 `notifyXsheetChanged()`；正确做法是只更新自己的显示状态，或者只在确实修改了数据后调用对应 notify，并确保新的值与旧值不同。
   - `TSelectionHandle::setSelection()` 内部会禁用旧选择命令、应用新选择并 `emit selectionSwitched`；不要在 `selectionSwitched` 槽中再次 `setSelection`，除非确实要改变选择。

#### 6.3.3 用 `TUndoManager` 保证撤销/重做一致性

任何会改变场景、Level 像素、Xsheet 单元格、舞台对象、调色板样式的操作，都应通过 `TUndo` 记录，而不是只改内存数据。推荐骨架：

```cpp
class MyChangeUndo final : public TUndo {
  TPaletteP m_oldPalette;
  TPaletteP m_newPalette;
  int m_styleIndex;

public:
  MyChangeUndo(TPaletteP oldPalette, TPaletteP newPalette, int styleIndex)
      : m_oldPalette(oldPalette),
        m_newPalette(newPalette),
        m_styleIndex(styleIndex) {}

  int getSize() const override {
    return sizeof(*this) + /* 估算附加数据大小 */ 0;
  }

  void undo() const override {
    TApp::instance()
        ->getPaletteController()
        ->getCurrentLevelPalette()
        ->setPalette(m_oldPalette.getPointer(), m_styleIndex);
    TApp::instance()
        ->getPaletteController()
        ->getCurrentLevelPalette()
        ->notifyPaletteChanged();
  }

  void redo() const override {
    TApp::instance()
        ->getPaletteController()
        ->getCurrentLevelPalette()
        ->setPalette(m_newPalette.getPointer(), m_styleIndex);
    TApp::instance()
        ->getPaletteController()
        ->getCurrentLevelPalette()
        ->notifyPaletteChanged();
  }

  QString getHistoryString() override {
    return QObject::tr("My Change");
  }
};
```

执行修改的代码：

```cpp
void applyMyChange() {
  // 可选：将多个 TUndo 合并为一次撤销步骤
  TUndoScopedBlock block;

  // 1. 保存旧状态并修改数据
  // 2. 注册撤销对象
  TUndoManager::manager()->add(new MyChangeUndo(oldPalette, newPalette, styleIndex));

  // 3. 通知所有视图刷新
  TApp::instance()->getCurrentXsheet()->notifyXsheetChanged();
}
```

撤销/重做一致性检查清单：

- **修改前保存旧值，修改后保存新值**；撤销对象必须同时包含 `undo()` 与 `redo()` 所需的最小数据。
- **`undo()`/`redo()` 中同步刷新 UI**：图像操作参考 `TTool::notifyImageChanged()` 或 `ToolUtils::TToolUndo::notifyImageChanged()`；Xsheet/对象结构操作调用 `TXsheetHandle::notifyXsheetChanged()`；场景级属性调用 `TSceneHandle::notifySceneChanged()`；调色板操作调用 `TPaletteHandle::notifyPaletteChanged()`/`notifyColorStyleChanged(false, false)`，或通过 `PaletteController` 更新当前调色板。
- **`TUndoManager::somethingChanged()` 已在 `main.cpp` 中连接到 `TApp::instance()->getCurrentScene()` 的 `setDirtyFlag()`**，因此只要正确使用 `TUndoManager::add()`/undo/redo，场景 dirty 标记和标题栏星号会同步；若只是 UI 同步而非数据变化，可参考 `TApp::onLevelColorStyleSwitched()` 使用 `notifySceneChanged(false)`。
- **复合操作使用 `TUndoScopedBlock`**（构造调用 `beginBlock()`、析构调用 `endBlock()`），或将多个 `TUndo` 加入同一个块；Store 的 `TUndoBlock` 在 undo 时逆序执行、redo 时顺序执行（见 `toonz/sources/common/tcore/tundo.cpp`）。
- **不要在 `undo()`/`redo()` 中重新创建新的 Undo 对象**，否则会污染撤销栈；如果确实需要连续撤销，使用 `TUndoManager::skip()` 机制并确保不会无限递归。
- **调色板广播**：`TPaletteHandle::notifyColorStyleChanged()` 会发出 `broadcastColorStyleChanged(bool)` 并可能发出 `broadcastColorStyleChangedOnMouseRelease()`，由 `PaletteController` 在多个 `TPaletteHandle` 之间转发；不要在普通 UI 代码中直接 `emit` 这些信号，应通过公开的 `notify*()` 方法调用，以保证 dirty flag、图标失效与各视图刷新顺序一致。
