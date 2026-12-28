# 04 - 交互工具体系与手绘引擎 (tnztools)

## 1. 子系统定位与职责边界

### 1.1 在 OpenToonz 分层架构中的位置

OpenToonz 的 C++ 代码按“基础核心库 → 扩展算法库 → 场景数据模型库 → Qt 通用控件库 → 交互工具库 → 主程序”逐层构建，`tnztools` 位于这条依赖链的倒数第二层，是唯一集中承载“用户在画布上的交互行为”的可复用动态库。各库的构建类型与直接依赖（均来自各自 `CMakeLists.txt`）为：

- `toonz/sources/tnzcore/CMakeLists.txt`：`add_library(tnzcore SHARED ...)`，提供 `TStroke`、`TImage`/`TVectorImage`/`TToonzImage`/`TRasterImage`、`TProperty`、`TUndo`/`TUndoManager`、`TEnv` 等基础设施。
- `toonz/sources/tnzbase/CMakeLists.txt`：`add_library(tnzbase SHARED ...)`，提供动画参数曲线、`TDoubleParam`、`TParamObserver` 等参数系统。
- `toonz/sources/tnzext/CMakeLists.txt`：`add_library(tnzext SHARED ...)`，链接 `tnzcore`、`tnzbase`，承载 Plastic 网格变形（`PlasticDeformer`、`PlasticDeformerStorage`、`PlasticSkeleton`、`PlasticSkeletonDeformation`）、网格生成（`MeshBuilder`/`buildMesh`）、矢量笔画变形（`StrokeDeformation`、`OverallDesigner`）等扩展算法。
- `toonz/sources/toonzlib/CMakeLists.txt`：`add_library(toonzlib SHARED ...)`，链接 `tnzcore`、`tnzbase`、`tnzext`，承载场景模型（`ToonzScene`、`TXsheet`、`TXshSimpleLevel`、`TStageObject`、`TXshLevelHandle` 等全部 Handle 类型），并实现 `StrokeGenerator`、`RasterStrokeGenerator`、`PlasticDeformerStorage` 的渲染侧调用（`stagevisitor.cpp`、`plasticdeformerfx.cpp`）。
- `toonz/sources/toonzqt/CMakeLists.txt`：`add_library(toonzqt SHARED ...)`，链接 `tnzcore;tnzbase;tnzext;toonzlib;sound`，提供 `CommandManager`、`DvScrollWidget`、`DvMsg`、`StyleSelection`、`ImageUtils`、`PlasticVertexSelection` 等通用 Qt 控件与命令系统。
- `toonz/sources/tnztools/CMakeLists.txt`：`add_library(tnztools SHARED ${HEADERS} ${SOURCES} ${RESOURCES})`，是交互工具实现库，全部工具类、`ToolHandle`、`ToolOptions`、输入管理器、修饰器、撤销辅助、光标资源与工具图标 qrc 都编译进该库。
- `toonz/sources/toonz/CMakeLists.txt`：`OpenToonz` 可执行程序链接 `tnzcore tnzbase toonzlib colorfx tnzext image sound toonzqt tnztools tnzstdfx tfarm`；`colorfx`、`image`、`sound` 等库并不被 `tnztools` 直接链接。

`tnztools` 自身的构建细节见 `toonz/sources/tnztools/CMakeLists.txt`：

1. `set(MOC_HEADERS ...)` 列出含 `Q_OBJECT` 的头文件（如 `controlpointselection.h`、`edittoolgadgets.h`、`filltool.h`、`fullcolorbrushtool.h`、`plastictool.h`、`skeletonsubtools.h`、`tooloptionscontrols.h`、`toonzrasterbrushtool.h`、`viewtools.h`、`selectiontool.h`、`edittool.h`、`geometrictool.h`，以及 `../include/tools/` 下的 `imagegrouping.h`、`screenpicker.h`、`toolhandle.h`、`tooloptions.h`），通过 `qt5_wrap_cpp(SOURCES ${MOC_HEADERS})` 生成 moc 源文件。
2. `set(RESOURCES tnztools.qrc)` 通过 `qt5_add_resources(SOURCES ${RESOURCES})` 把工具图标资源编入库中（`tnztools.qrc` 中列出 `Resources/brush.png`、`Resources/pinch_*.png`、`Resources/selection_*.png` 等几十个图标）。
3. `add_definitions(-DTNZTOOLS_EXPORTS)` 使 `include/tools/tool.h`、`toolhandle.h`、`tooloptions.h`、`toolutils.h`、`inputmanager.h`、`inputstate.h` 等头文件中的 `DVAPI`/`DVVAR` 展开为导出宏。
4. `include_directories(../include/tools)` 把 `toonz/sources/include/tools` 加入包含路径；另有 `SYSTEM ${SDKROOT}/superlu/SupperLU_4.1/SRC` 供 `tnzext`/Plastic 相关数值代码使用的头文件搜索。
5. `_find_toonz_library(EXTRA_LIBS "tnzcore;tnzbase;tnzext;toonzlib;toonzqt")` 与 `target_link_libraries(tnztools Qt5::Core Qt5::Gui Qt5::Widgets Qt5::Network Qt5::OpenGL ${GLUT_LIB} ${EXTRA_LIBS} ${GL_LIB} ${MYPAINT_LIB_LDFLAGS})` 给出完整链接面：Qt 五个模块、GL/GLUT、mypaint 以及五个 Toonz 库。
6. Apple 平台额外设置 `-Wl,-install_name,@executable_path/libtnztools.dylib` 并 `add_dependencies(tnztools tnzcore tnzbase tnzext toonzlib toonzqt)`；`WITH_TRANSLATION` 打开时调用 `add_translation(tnztools ...)`。

### 1.2 `mousedragfilter` 的真实定位：macOS 原生事件补丁，而非采样平滑库

对 `toonz/sources/mousedragfilter/` 的完整检索表明，它只有 3 个文件：`CMakeLists.txt`、`mousedragfilter.h`、`mousedragfilter.mm`。它**不是**笔画采样/平滑算法库，也不被画刷工具直接调用；其真实职责是 **macOS 上对 Qt 5.6 鼠标拖拽事件缺陷的兼容补丁**：

- `toonz/sources/mousedragfilter/CMakeLists.txt` 只在 `if(BUILD_ENV_APPLE)` 下执行 `include_directories(.)`、`find_library(FOUNDATION_LIBRARY NAMES Foundation)`、`find_library(CG_LIBRARY NAMES CoreGraphics)`、`add_library(mousedragfilter mousedragfilter.mm mousedragfilter.h)`、`target_link_libraries(mousedragfilter ${CG_LIBRARY} ${FOUNDATION_LIBRARY})`；该子目录本身只在 `toonz/sources/CMakeLists.txt` 的 `if(BUILD_ENV_APPLE)` 分支 `add_subdirectory(mousedragfilter)` 中被加入构建。
- `toonz/sources/toonz/CMakeLists.txt` 在 Apple 分支把 `../../sources/mousedragfilter` 加入包含路径，并在 `target_link_libraries(OpenToonz ...)` 中额外链接 `mousedragfilter`。
- `toonz/sources/mousedragfilter/mousedragfilter.h` 只暴露 5 个全局 C++ 函数：`IsLeftMouseDragged(void *)`、`IsLeftMouseDown(void *)`、`IsLeftMouseUp(void *)`、`MonitorNSMouseEvent(void *)`、`SendLeftMousePressEvent()`。
- `toonz/sources/mousedragfilter/mousedragfilter.mm` 是 Objective-C++ 实现：前四个函数把 `void*` 视作 `NSEvent*` 并判断 `[event type]` 是否等于 `NSLeftMouseDown`、`NSLeftMouseUp`、`NSLeftMouseDragged`（`MonitorNSMouseEvent` 仅打印调试字符）；`SendLeftMousePressEvent()` 通过 `CGEventCreate(NULL)` 取当前鼠标位置，再 `CGEventCreateMouseEvent(NULL, kCGEventLeftMouseDown, location, kCGMouseButtonLeft)` 并用 `CGEventPost(kCGHIDEventTap, mouseDown)` 向系统注入一次左键按下事件。
- 使用者是 `toonz/sources/toonz/main.cpp` 中 `#ifdef MACOSX` 分支的 `OSXMouseDragFilter final : public QAbstractNativeEventFilter`：它维护 `leftButtonPressed` 状态，在 `eventType == "mac_generic_NSEvent"` 且收到 `NSLeftMouseDragged` 但此前从未收到 `NSLeftMouseDown` 时调用 `SendLeftMousePressEvent()` 并吞掉该原生事件，代码注释明确写明“To avoid missing left button problem on Qt5.6.0 ... See more details in ../mousedragfilter/mousedragfilter.mm”。随后通过 `a.installNativeEventFilter(new OSXMouseDragFilter)` 安装到 `QApplication`。

因此本文后续讨论的“拖拽采样与平滑”实际落在 `tnztools` 内部的输入管理器与修饰器体系（`TInputManager`、`TInputModifier`、`TModifierSmooth`、`TModifierSegmentation`、`TModifierSimplify`、`TModifierTangents` 等）以及 `toonzlib` 的 `StrokeGenerator` / `RasterStrokeGenerator`，而不是 `mousedragfilter`。本版本中也不存在名为 `SmoothStroke` 的类；矢量/光栅画笔的平滑分别由 `TModifierSmooth`（矢量画笔实例化 3 个）与 `TModifierSegmentation`/`TModifierSimplify` 承担。

### 1.3 职责边界与反向解耦

`tnztools` 内部只持有“工具运行期状态 + 通用几何/笔刷算法 + 属性描述 + 选项栏构造逻辑 + 输入过滤管线”，所有对场景、当前帧、当前列、当前对象、调色板、撤销栈、视图渲染的访问都被抽象为接口：

- **场景访问**：`TTool` 没有包含 `toonz/tapp.h`，整个 `tnztools` 目录与 `include/tools` 目录对 `tapp.h`/`TApp::` 的引用仅剩 `toolhandle.cpp:8` 与 `toolutils.cpp:1891` 的两处注释；所有句柄访问都经由 `TTool::m_application`（类型为 `TTool::Application`，即 `typedef TApplication Application;`，定义在 `toonz/sources/include/toonz/tapplication.h`）的虚函数完成。
- **视图渲染**：工具不继承任何 Qt 控件，不直接操作 OpenGL 上下文；`TTool::m_viewer` 是 `TToolViewer *`（`toonz/sources/include/tools/tool.h` 中的抽象基类），`SceneViewer` 是它的唯一完整实现。逐个说明：`toonz/sources/include/tools/tool.h:266` 有 `class Viewer;` 的前向声明，但该类从未定义也未被使用；实际接口是全局 `TToolViewer`。
- **撤销**：工具通过 `TUndoManager::manager()->add(...)` 提交 `TUndo` 子类，撤销对象自身只依赖 `TApplication` 句柄与 `TXshSimpleLevel`/`TImage`，不依赖 UI。
- **命令与快捷键**：`TTool::bind()` 自动向 `CommandManager::instance()` 注册以工具名为 ID 的 `CommandHandlerInterface`（`CommandHandlerHelper<ToolSelector>`），触发时只调用 `TTool::Application::getCurrentTool()->setTool(name)`；菜单/工具栏/图标定义留在 `toonz` 主程序（`toonz/sources/toonz/mainwindow.cpp` 的 `MainWindow::createToolAction`、`toonz/sources/toonz/toolbar.cpp` 的 `buttonLayout[]`、`toonz/sources/toonz/menubar.cpp` 的 `addMenuItem(...)`）。

这种依赖倒置带来两个直接收益：一是 `tnztools` 可以在不链接 `toonz` 可执行程序的前提下独立构建、单元测试（只要实现一个 `TApplication` 桩对象并通过 `TTool::setApplication(...)` 注入，再配合 `TToolViewer` 的离屏实现即可驱动 `leftButtonDown/Drag/Up/draw`）；二是插件或定制发行版可以在 `main.cpp` 的装配阶段替换 `TApplication`/`TToolViewer` 实现而无需修改任何工具代码。

## 2. 目录与核心模块地图

`toonz/sources/include/tools/` 存放可被外部（`toonz` 主程序、`toonzqt`、第三方模块）直接包含的抽象与公共头文件；`toonz/sources/tnztools/` 存放实现文件、工具自身头文件、修饰器/辅助线实现与 Qt 资源；`toonz/sources/mousedragfilter/` 是平台兼容补丁目录。

| 工具大类 / 模块 | 核心类 / 组件 | 源码路径（`toonz/sources/...`） | 核心职责与适用关卡类型 |
| --- | --- | --- | --- |
| 工具基类与注册表 | `TTool`、`TMouseEvent`、`TToolViewer`、`ToolSelector`、`DummyTool`、`ToolTable` | `include/tools/tool.h`、`tnztools/tool.cpp` | 所有工具的统一抽象：`ToolType`（`GenericTool`/`ColumnTool`/`LevelReadTool`/`LevelWriteTool`）、`ToolTargetType`（`VectorImage`/`ToonzImage`/`RasterImage`/`MeshImage`/`MetaImage`/`Splines`/`EmptyTarget` 等位掩码）、`ToolHints`；静态 `getTool()` 查表、`bind()` 注册、`touchImage()` 自动建 level/frame、`updateEnabled()` 可用性判定 |
| 工具句柄 | `ToolHandle` | `include/tools/toolhandle.h`、`tnztools/toolhandle.cpp` | 当前工具状态机：`setTool(name)` 查表切换、`storeTool()`/`restoreTool()` 临时工具、`setPseudoTool()` 伪工具、`setToolBusy()` 与 `toolEditingFinished()` 信号、`onImageChanged(TImage::Type)` 把图像类型映射为 `ToolTargetType` |
| 应用桥接接口 | `TTool::Application`（即 `TApplication`）、`TApp` | `include/toonz/tapplication.h`、`toonz/tapp.h`、`toonz/tapp.cpp` | 句柄接口：`getCurrentScene()`/`getCurrentXsheet()`/`getCurrentFrame()`/`getCurrentColumn()`/`getCurrentLevel()`/`getCurrentTool()`/`getCurrentObject()`/`getCurrentPalette()`/`getCurrentSelection()`/`getCurrentOnionSkin()`/`getCurrentFx()`/`getPaletteController()` 以及调色板风格方法 |
| 视图桥接接口 | `TToolViewer`、`SceneViewer` | `include/tools/tool.h`、`toonz/sceneviewer.h`、`toonz/sceneviewer.cpp`、`toonz/sceneviewerevents.cpp` | `getPixelSize()`、`getViewMatrix()`、`winToWorld()`/`worldToPos()`、`pick()`、`pan()`/`zoom()`/`rotate()`、`GLInvalidateRect()`/`GLInvalidateAll()`/`invalidateToolStatus()`、`visualSettings()` |
| 属性系统 | `TPropertyGroup`、`TProperty`、`TDoubleProperty`、`TIntProperty`、`TDoublePairProperty`、`TIntPairProperty`、`TBoolProperty`、`TStringProperty`、`TEnumProperty`、`TStyleIndexProperty`、`TPointerProperty` | `include/tproperty.h` | 工具参数的声明、序列化（`saveData`/`loadData`）、访问者（`TProperty::Visitor`）与监听者（`TProperty::Listener`）；`TPropertyGroup::bind()` 以非拥有方式绑定成员属性 |
| 工具选项栏 | `ToolOptions`、`ToolOptionsBox`、`ToolOptionControlBuilder`、`GenericToolOptionsBox`、`BrushToolOptionsBox`、`FillToolOptionsBox`、`EraserToolOptionsBox`、`PlasticToolOptionsBox`、`SelectionToolOptionsBox`、`ArrowToolOptionsBox`、`ToolOptionControl` 及子类 | `include/tools/tooloptions.h`、`tnztools/tooloptions.cpp`、`tnztools/tooloptionscontrols.h`、`tnztools/tooloptionscontrols.cpp`、`tnztools/plastictool.cpp` | 根据 `TTool::getProperties(0)` 由 `ToolOptionControlBuilder` 自动生成控件，或按工具名构造专用面板；`ToolOptionControlBuilder::visit()` 把 `TDoubleProperty`/`TBoolProperty`/`TEnumProperty`/`TStyleIndexProperty` 等映射为 `ToolOptionSlider`/`ToolOptionCheckbox`/`ToolOptionCombo`/`StyleIndexFieldAndChip` 等控件 |
| 输入与轨迹管线 | `TInputManager`、`TInputHandler`、`TInputModifier`、`TInputState`、`TKey`、`TKeyHistoryT`、`TTrack`、`TTrackPoint`、`TTrackList`、`TToolTimer` | `include/tools/inputmanager.h`、`inputstate.h`、`track.h`、`keyhistory.h`、`tooltimer.h`、`tnztools/inputmanager.cpp`、`inputstate.cpp`、`track.cpp`、`tooltimer.cpp` | 多设备/多触点轨迹管理、压感与倾角数据流、时间戳（`TToolTimer::ticks()`，`frequency=1000000000`、`step=1e-9`）、修饰器链顺序执行、`inputSetBusy`/`inputPaintTracks` 回调 |
| 输入修饰器 | `TModifierSmooth`、`TModifierSegmentation`、`TModifierSimplify`、`TModifierTangents`、`TModifierLine`、`TModifierAssistants`、`TModifierClone`、`TModifierJitter`、`TModifierTest` | `include/tools/modifiers/*.h`、`tnztools/modifiers/*.cpp` | 采样平滑、按像素步长重采样、点集简化、切线估算、Shift 直线约束、辅助线吸附、复制器、抖动；在矢量/光栅/全彩画笔的 `updateModifiers()` 中装配 |
| 辅助线与复制器 | `TAssistant`、`TAssistantBase`、`TAssistantPoint`、`TGuideline`、`TReplicator` | `include/tools/assistant.h`、`replicator.h`、`tnztools/assistant.cpp`、`replicator.cpp`、`tnztools/assistants/*.cpp` | 透视/消失点/椭圆/直线辅助线与镜像/网格/星形/仿射/抖动复制器；`SceneViewer::onMove` 影响 `m_toolPos`，`drawOverlay` 调 `TAssistant::scanAssistants()` 与 `TReplicator::scanReplicators()` |
| 矢量画笔 | `ToonzVectorBrushTool`、`VectorBrushData`、`VectorBrushPresetManager`、`TrailCycle::State`、`StrokeGenerator` | `tnztools/toonzvectorbrushtool.h/.cpp`、`trailcyclestate.h`、`trailstamp.h`、`include/toonz/strokegenerator.h` | Vector | Vector + EmptyTarget；`LevelWriteTool`；压感粗细、抗锯齿精度、折角断笔、自动闭合/分组/填充、帧范围补间、引导中间帧（`doGuidedAutoInbetween`/`doFrameRangeStrokes`） |
| Toonz 光栅画笔 | `ToonzRasterBrushTool`、`BluredBrush`、`MyPaintToonzBrush`、`RasterStrokeGenerator`、`RasterBluredBrushUndo`、`BrushData`、`BrushPresetManager` | `tnztools/toonzrasterbrushtool.h/.cpp`、`bluredbrush.h/.cpp`、`mypainttoonzbrush.h/.cpp`、`include/toonz/rasterstrokegenerator.h` | ToonzRaster + EmptyTarget；`LevelWriteTool`；铅笔/模糊/MyPaint 三种落笔路径，`TTileSetCM32` + `TTileSaverCM32` 脏块撤销 |
| 全彩画笔 | `FullColorBrushTool`、`MyPaintToonzBrush`、`TTileSetFullColor`/`TTileSaverFullColor` 撤销 | `tnztools/fullcolorbrushtool.h/.cpp`、`mypainttoonzbrush.h/.cpp` | FullColor（RasterImage）+ EmptyTarget；`LevelWriteTool`；MyPaint 引擎笔刷、压力不透明度与硬边参数 |
| 几何图元 | `GeometricTool`、`Primitive`、`PrimitiveParam` | `tnztools/geometrictool.h/.cpp` | Vector 与 ToonzRaster 双实例（`GeometricVectorTool`、`GeometricRasterTool`）；直线/矩形/椭圆/多边形/多边形边数/旋转/硬度 |
| 橡皮擦 | 矢量 `EraserTool`、光栅 `EraserTool`、全彩 `FullColorEraserTool` | `tnztools/vectorerasertool.cpp`、`rastererasertool.cpp`、`fullcolorerasertool.cpp` | Vector / ToonzRaster / FullColor 三种目标类型分别绑定 `T_Eraser` 文件名不同、类名相同（各自 TU 内可见） |
| 油漆桶 | `FillTool`、`FullColorFillTool`、`AreaFillTool`、`NormalLineFillTool` | `tnztools/filltool.h/.cpp`、`fullcolorfilltool.h/.cpp`、`autofill.h/.cpp`、`autofillpli.cpp`、`autofilltlv.cpp` | `FillVectorTool`（VectorImage）、`FillRasterTool`（ToonzImage）、`FullColorRasterFillTool`（RasterImage）；区域/线段/自由手绘/多段线/自由点填充、缝隙闭合（`m_gapCloseDistance`、`m_maxGapDistance`）、Onion 参考、多帧/自动填充 |
| 矢量笔划编辑与变形 | `PinchTool`、`BenderTool`、`IronTool`、`MagnetTool`、`PumpTool`、`CutterTool`、`ControlPointEditorTool`、`ControlPointEditorStroke`、`HookTool` | `include/tools/pinchtool.h`、`tnztools/pinchtool.cpp`、`bendertool.cpp`、`irontool.cpp`、`magnettool.cpp`、`pumptool.cpp`、`cuttertool.cpp`、`controlpointeditortool.h/.cpp`、`controlpointselection.h/.cpp`、`hooktool.cpp` | 主要为 Vector/Splines：局部变形（`PinchTool` 调用 `tnzext` 的 `ToonzExt::StrokeDeformation` 与 `OverallDesigner`）、控制点/速度手柄编辑、交点切割、钩子挂点；`HookTool` 为 `LevelReadTool` + `CommonLevels` |
| 选区与变换 | `SelectionTool`、`VectorSelectionTool`、`RasterSelectionTool`、`FreeDeformer`、`DragSelectionTool::FourPoints/DeformTool/Scale/Rotation/FreeDeform/MoveSelection`、`EditTool`、`edittoolgadgets.h`、`RulerTool` | `tnztools/selectiontool.h/.cpp`、`vectorselectiontool.h/.cpp`、`rasterselectiontool.h/.cpp`、`edittool.h/.cpp`、`edittoolgadgets.h/.cpp`、`rulertool.h/.cpp`、`shifttracetool.h/.cpp` | `T_Selection` 绑定 `Vectors`（`VectorSelectionTool`）与 `ToonzImage`/`RasterImage`（`RasterSelectionTool` 两实例）；矩形/自由手绘/多段线选区、缩放/旋转/自由变形；`T_Edit` 为 ColumnTool，驱动 `TStageObject` 平移/旋转/缩放/切变/Z 与关键帧 |
| 骨骼与绑定 | `SkeletonTool`、`SkeletonSubtools::DragTool/DragCenterTool/DragChannelTool/DragPositionTool/DragRotationTool/ParentChangeTool/IKTool/ChangeDrawingTool`、`HookTool`、`TrackerTool` | `tnztools/skeletontool.h/.cpp`、`skeletonsubtools.h/.cpp`、`hooktool.cpp`、`trackertool.cpp` | `SkeletonTool` 为 ColumnTool + `CommonLevels`；基于 `toonz/skeleton.h` 的 `Skeleton`、`IKEngine` 完成骨骼拖动、IK、父级切换、换绘图；`TrackerTool` 做目标跟踪 |
| Plastic 塑料变形 | `PlasticTool`、`PlasticToolOptionsBox`、`PlasticVisualSettings`、`PlasticSkeleton`、`PlasticSkeletonDeformation`、`SkVD`、`PlasticDeformer`、`PlasticDeformerStorage`、`TMeshImage`/`TTextureMesh` | `tnztools/plastictool.h`、`plastictool.cpp`、`plastictool_meshedit.cpp`、`plastictool_build.cpp`、`plastictool_rigidity.cpp`、`plastictool_animate.cpp`、`include/ext/plasticskeleton.h`、`ext/plasticskeletondeformation.h`、`ext/plasticdeformer.h`、`ext/plasticdeformerstorage.h`、`tnzext/plasticdeformer.cpp`、`plasticdeformerstorage.cpp`、`plasticskeleton.cpp`、`plasticskeletondeformation.cpp` | Mesh 关卡（`MeshImage`/`MeshColumns`）为主，同时通过 `bind(TTool::AllImages | TTool::EmptyTarget)` 与 `bind(TTool::MeshLevels)` 的“绑定技巧”让普通 level 也能显示工具栏以便 `Create Mesh`；四模式状态机 `MESH_IDX`/`RIGIDITY_IDX`/`BUILD_IDX`/`ANIMATE_IDX` |
| 网格生成 | `MeshBuilderOptions`、`buildMesh()`、`TMeshImage` | `include/ext/meshbuilder.h`、`tnzext/meshbuilder.cpp`、`meshutils.cpp`、`meshtexturizer.cpp`、`toonz/meshifypopup.cpp` | 由 `toonz/sources/toonz/meshifypopup.cpp` 的 Meshify 流程把 `TRasterP` 转为 `TMeshImageP`；`PlasticToolOptionsBox` 的 “Create Mesh” 按钮触发命令 `A_ToolOption_Meshify` |
| 辅助编辑 | `EditAssistantsTool` | `tnztools/editassistantstool.cpp` | `MetaImage | EmptyTarget` 关卡（并别名绑定 `"T_Brush"`）；创建/编辑辅助线与复制器；`getToolHints()` 关闭助手/复制器叠加绘制 |
| 文本 | `TypeTool`、`TypeToolText`、`TypeToolTextEntry` | `tnztools/typetool.cpp`、`typetooltext.h/.cpp` | `VectorImage | ToonzImage | EmptyTarget`；矢量文本轮廓与光栅文本绘制、字体/字号/竖排/历史 |
| 拾色与信息 | `StylePickerTool`、`RGBPickerTool`、`RulerTool`、`TrackerTool`、`ShiftTraceTool`、`ScreenPicker` | `tnztools/stylepickertool.h/.cpp`、`rgbpickertool.h/.cpp`、`rulertool.h/.cpp`、`shifttracetool.h/.cpp`、`screenpicker.cpp`、`include/tools/stylepicker.h`、`RGBpicker.h` | `StylePickerTool`/`RGBPickerTool` 为 `LevelReadTool`；`RulerTool`/`ShiftTraceTool` 为 `GenericTool` 且绑定 `AllTargets` |
| 视图导航 | `ZoomTool`、`RotateTool`、`HandTool` | `tnztools/viewtools.h`、`viewtools.cpp` | `GenericTool` + `AllTargets`；同时注册常规工具（`T_Zoom`/`T_Rotate`/`T_Hand`）与快捷键临时工具（`T_ZoomView`/`T_RotateView`/`T_HandView`，由 `ToolHandle::storeTool/restoreTool` 管理） |
| 撤销辅助 | `ToolUtils::TToolUndo`、`TRasterUndo`、`TFullColorRasterUndo`、`UndoPencil`、`UndoModifyStroke`、`UndoModifyStrokeAndPaint`、`UndoModifyListStroke`、`UndoRasterPencil`、`UndoFullColorPencil`、`UndoPath`、`UndoControlPointEditor` | `include/tools/toolutils.h`、`tnztools/toolutils.cpp` | 统一的“关卡/帧/调色板/单元格区间”撤销基类；`insertLevelAndFrameIfNeeded()`/`removeLevelAndFrameIfNeeded()`/`notifyImageChanged()` 自动处理自动创建 frame、level 重编号、`ICON` 与 `TAutocloser` 缓存失效 |
| 光标与资源 | `ToolCursor` 枚举、`CursorManager` | `include/tools/cursors.h`、`include/tools/cursormanager.h`、`tnztools/cursormanager.cpp`、`tnztools/tnztools.qrc` | 光标 ID 与装饰位（`Ex_Negate`/`Ex_FreeHand`/`Ex_Rectangle` 等）；`ToolCursor::PenCursor`、`SplineEditorCursor`、`ForbiddenCursor` 等；qrc 资源随 `tnztools` 库编译 |
| 平台事件补丁 | `IsLeftMouseDown`/`IsLeftMouseUp`/`IsLeftMouseDragged`/`SendLeftMousePressEvent`/`MonitorNSMouseEvent` | `mousedragfilter/mousedragfilter.h`、`mousedragfilter/mousedragfilter.mm`、`mousedragfilter/CMakeLists.txt` | 仅 Apple 构建；`toonz/main.cpp` 中 `OSXMouseDragFilter` 使用，修复 Qt 5.6 缺失左键 Down 的拖拽事件 |

## 3. 核心架构图

### 3.1 `TTool` 体系核心类图

```mermaid
classDiagram
    direction TB

    class TApplication {
        <<interface>>
        +getCurrentScene() TSceneHandle
        +getCurrentXsheet() TXsheetHandle
        +getCurrentFrame() TFrameHandle
        +getCurrentColumn() TColumnHandle
        +getCurrentLevel() TXshLevelHandle
        +getCurrentTool() ToolHandle
        +getCurrentObject() TObjectHandle
        +getCurrentSelection() TSelectionHandle
        +getCurrentOnionSkin() TOnionSkinMaskHandle
        +getCurrentPalette() TPaletteHandle
        +getCurrentFx() TFxHandle
        +getPaletteController() PaletteController
        +getCurrentLevelStyle() TColorStyle
        +getCurrentLevelStyleIndex() int
        +setCurrentLevelStyleIndex(index, forceUpdate)
    }

    class TApp {
        <<singleton>>
    }

    class TToolViewer {
        <<interface>>
        +getPixelSize() double
        +getViewMatrix() TAffine
        +worldToPos(worldPos) TPointD
        +winToWorld(winPos) TPointD
        +pick(point) int
        +pan(delta)
        +zoom(center, scaleFactor)
        +rotate(center, angle)
        +invalidateAll()
        +GLInvalidateAll()
        +GLInvalidateRect(rect)
        +invalidateToolStatus()
        +visualSettings() VisualSettings
    }

    class SceneViewer {
    }

    class ToolHandle {
        -TTool m_tool
        -QString m_toolName
        -int m_toolTargetType
        -QString m_storedToolName
        -bool m_toolIsBusy
        +getTool() TTool
        +setTool(name)
        +storeTool()
        +restoreTool()
        +setPseudoTool(name)
        +unsetPseudoTool()
        +setToolBusy(value)
        +onImageChanged(imageType)
        +updateMatrix()
        +notifyToolChanged()
    }

    class ToolType {
        <<enumeration>>
        GenericTool
        ColumnTool
        LevelReadTool
        LevelWriteTool
        LevelTool
    }

    class ToolTargetType {
        <<enumeration>>
        NoTarget
        VectorImage
        ToonzImage
        RasterImage
        MeshImage
        Splines
        LevelColumns
        MeshColumns
        EmptyTarget
        MetaImage
        AllTargets
    }

    class ToolHints {
        <<enumeration>>
        HintAssistants
        HintAssistantsGuidelines
        HintAssistantsEnabled
        HintReplicators
        HintReplicatorsPoints
        HintReplicatorsEnabled
    }

    class TTool {
        <<abstract>>
        #string m_name
        #TToolViewer m_viewer
        #TAffine m_matrix
        #int m_targetType
        #bool m_enabled
        #bool m_canUndo
        #bool m_active
        #bool m_picking
        #TApplication m_application
        +getTool(name, targetType) TTool
        +getApplication() TApplication
        +setApplication(app)
        +getToolType() ToolType
        +getTargetType() ToolTargetType
        +getToolHints() uint
        +bind(targetType)
        +bind(targetType, alias1, alias2, alias3)
        +leftButtonDown(pos, e)
        +leftButtonDrag(pos, e)
        +leftButtonUp(pos, e)
        +leftButtonDoubleClick(pos, e)
        +rightButtonDown(pos, e)
        +mouseMove(pos, e)
        +keyDown(event) bool
        +draw()
        +getProperties(idx) TPropertyGroup
        +onPropertyChanged(name) bool
        +onPropertyChanged(name, addToUndo) bool
        +createOptionsBox() ToolOptionsBox
        +onActivate()
        +onDeactivate()
        +onEnter()
        +onLeave()
        +onSetViewer()
        +onImageChanged()
        +updateMatrix()
        +getCursorId() int
        +updateEnabled() QString
        +updateEnabled(rowIndex, columnIndex) QString
        +getImage(toBeModified, subsampling) TImage
        +touchImage() TImage
        +notifyImageChanged()
        +invalidate(rect)
    }

    TApp ..|> TApplication : implements
    SceneViewer ..|> TToolViewer : implements
    TApp --> ToolHandle : owns
    ToolHandle --> TTool : m_tool
    TTool ..> TApplication : Application typedef
    TTool --> TToolViewer : m_viewer
    TTool ..> ToolType : classifies
    TTool ..> ToolTargetType : targets
    TTool ..> ToolHints : hints

    class TPropertyGroup {
        +add(p)
        +bind(p)
        +getProperty(name) TProperty
        +accept(visitor)
        +loadData(is)
        +saveData(os)
    }

    class TProperty {
        <<abstract>>
        +getName() string
        +getQStringName() QString
        +getId() string
        +setVisible(state)
        +getVisible() bool
        +accept(visitor)
        +addListener(listener)
        +removeListener(listener)
        +notifyListeners()
    }

    class TPropertyVisitor {
        <<interface>>
        +visit(TDoubleProperty p)
        +visit(TIntProperty p)
        +visit(TBoolProperty p)
        +visit(TStringProperty p)
        +visit(TEnumProperty p)
        +visit(TDoublePairProperty p)
        +visit(TIntPairProperty p)
        +visit(TStyleIndexProperty p)
        +visit(TPointerProperty p)
    }

    class TPropertyListener {
        <<interface>>
        +onPropertyChanged()
    }

    class TDoubleProperty {
        <<typedef>>
    }
    class TIntProperty {
        <<typedef>>
    }
    class TDoublePairProperty
    class TIntPairProperty
    class TBoolProperty
    class TStringProperty
    class TEnumProperty
    class TStyleIndexProperty
    class TPointerProperty

    TPropertyGroup o-- TProperty : contains
    TProperty <|-- TDoubleProperty
    TProperty <|-- TIntProperty
    TProperty <|-- TDoublePairProperty
    TProperty <|-- TIntPairProperty
    TProperty <|-- TBoolProperty
    TProperty <|-- TStringProperty
    TProperty <|-- TEnumProperty
    TProperty <|-- TStyleIndexProperty
    TProperty <|-- TPointerProperty
    TProperty --> TPropertyListener : listeners
    TPropertyGroup ..> TPropertyVisitor : accept
    TTool --> TPropertyGroup : getProperties
    TTool --> TProperty : member props

    class ToolOptions {
        -map m_panels
        +onToolSwitched()
        +onToolOptionsBoxChanged()
        +onToolChanged()
        +onStageObjectChange()
    }
    class ToolOptionsBox {
        #QMap m_controls
        #QMap m_labels
        +updateStatus()
        +addControl(control)
        +control(name) ToolOptionControl
        +addLabel(name)
        +addSeparator()
    }
    class ToolOptionControl {
        <<abstract>>
        #string m_propertyName
        #TTool m_tool
        +onPropertyChanged()
        +notifyTool(addToUndo)
        +updateStatus()
    }
    class ToolOptionControlBuilder {
        +visit(TDoubleProperty p)
        +visit(TDoublePairProperty p)
        +visit(TIntPairProperty p)
        +visit(TIntProperty p)
        +visit(TBoolProperty p)
        +visit(TStringProperty p)
        +visit(TEnumProperty p)
        +visit(TStyleIndexProperty p)
        +visit(TPointerProperty p)
    }
    class GenericToolOptionsBox {
    }

    TTool --> ToolOptionsBox : createOptionsBox
    ToolOptions o-- ToolOptionsBox : cached panels
    ToolOptionsBox o-- ToolOptionControl : m_controls
    ToolOptionsBox <|-- GenericToolOptionsBox
    GenericToolOptionsBox ..> ToolOptionControlBuilder : uses
    ToolOptionControlBuilder ..|> TPropertyVisitor : implements
    ToolOptionControl ..|> TPropertyListener : implements
    ToolOptionControl --> TTool : onPropertyChanged
    ToolOptionControl --> TProperty : reads and writes
    ToolOptions --> TApplication : queries current tool

    class TInputHandler {
        <<interface>>
        +inputLeftButtonDown(point, track)
        +inputLeftButtonDrag(point, track)
        +inputLeftButtonUp(point, track)
        +inputMouseMove(position, state)
        +inputSetBusy(busy)
        +inputPaintTracks(tracks)
        +inputPaintTrackPoint(point, track, firstTrack, preview)
        +inputInvalidateRect(bounds)
        +inputGetTool() TTool
    }
    class TInputManager {
        +TInputState state
        +bool drawPreview
        +trackEvent(deviceId, touchId, position, pressure, tilt, hasPressure, hasTilt, final, ticks)
        +keyEvent(press, key, ticks, event)
        +buttonEvent(press, deviceId, button, ticks)
        +hoverEvent(hovers)
        +processTracks()
        +finishTracks()
        +reset()
        +addModifier(modifier)
        +removeModifier(modifier)
        +clearModifiers()
        +setHandler(handler)
        +draw()
    }
    class TInputModifier {
        <<abstract>>
        +modifyTrack(track, outTracks)
        +modifyTracks(tracks, outTracks)
        +modifyHover(hover, outHovers)
        +modifyHovers(hovers, outHovers)
        +calcDrawBounds(tracks, hovers) TRectD
        +draw(tracks, hovers)
    }
    class TTrack {
        +deviceId
        +touchId
        +pointsAdded
        +pointsRemoved
        +push_back(point, clearRemoved)
        +finish()
    }
    class TTrackPoint {
        +position
        +pressure
        +tilt
        +time
        +length
        +final
    }
    class TInputState {
        +ticks()
        +keyEvent(press, key, ticks)
        +buttonEvent(press, deviceId, button, ticks)
        +isKeyPressed(key)
        +howLongKeyPressed(key)
        +buttonState(deviceId)
    }

    TInputManager o-- TInputState
    TInputManager o-- TInputModifier : modifier chain
    TInputManager o-- TTrack : TTrackList
    TTrack o-- TTrackPoint
    TInputManager --> TInputHandler : m_handler
    TInputModifier <|-- TModifierSmooth
    TInputModifier <|-- TModifierSegmentation
    TInputModifier <|-- TModifierSimplify
    TInputModifier <|-- TModifierTangents
    TInputModifier <|-- TModifierLine
    TInputModifier <|-- TModifierAssistants
    TInputModifier <|-- TModifierClone
    TInputModifier <|-- TModifierJitter
    TInputModifier <|-- TModifierTest

    class ToonzVectorBrushTool {
    }
    class ToonzRasterBrushTool {
    }
    class FullColorBrushTool {
    }
    class StrokeGenerator {
        +add(point, pixelSize2) bool
        +pop()
        +setLoop(loop)
        +filterPoints()
        +makeStroke(error, onlyLastPoints, useLoop) TStroke
        +drawAllFragments()
        +drawLastFragments()
    }
    class RasterStrokeGenerator {
        +add(p)
        +generateStroke(isPencil, isStraight)
        +generateLastPieceOfStroke(isPencil, closeStroke, isStraight) TRect
    }
    class BluredBrush {
        +addPoint(p, opacity, keepDistance)
        +addArc(pa, pb, pc, opacityA, opacityC)
        +updateDrawing(...)
        +eraseDrawing(...)
    }
    class MyPaintToonzBrush {
    }

    TTool <|-- ToonzVectorBrushTool
    TTool <|-- ToonzRasterBrushTool
    TTool <|-- FullColorBrushTool
    TInputHandler <|.. ToonzVectorBrushTool
    TInputHandler <|.. ToonzRasterBrushTool
    TInputHandler <|.. FullColorBrushTool
    ToonzVectorBrushTool *-- TInputManager : m_inputmanager
    ToonzRasterBrushTool *-- TInputManager : m_inputmanager
    FullColorBrushTool *-- TInputManager : m_inputmanager
    ToonzVectorBrushTool ..> StrokeGenerator : m_tracks
    ToonzRasterBrushTool ..> RasterStrokeGenerator : pencil path
    ToonzRasterBrushTool ..> BluredBrush : blured path
    ToonzRasterBrushTool ..> MyPaintToonzBrush : mypaint path
    FullColorBrushTool ..> MyPaintToonzBrush : paints

    class FillTool {
    }
    class FullColorFillTool {
    }
    class GeometricTool {
    }
    class EditTool {
    }
    class SelectionTool {
    }
    class VectorSelectionTool {
    }
    class RasterSelectionTool {
    }
    class ControlPointEditorTool {
    }
    class PinchTool {
    }
    class BenderTool {
    }
    class IronTool {
    }
    class MagnetTool {
    }
    class CutterTool {
    }
    class PumpTool {
    }
    class VectorTapeTool {
    }
    class RasterTapeTool {
    }
    class SkeletonTool {
    }
    class PlasticTool {
    }
    class EditAssistantsTool {
    }
    class TypeTool {
    }
    class RulerTool {
    }
    class StylePickerTool {
    }
    class RGBPickerTool {
    }
    class TrackerTool {
    }

    TTool <|-- FillTool
    TTool <|-- FullColorFillTool
    TTool <|-- GeometricTool
    TTool <|-- EditTool
    TTool <|-- SelectionTool
    SelectionTool <|-- VectorSelectionTool
    SelectionTool <|-- RasterSelectionTool
    TTool <|-- ControlPointEditorTool
    TTool <|-- PinchTool
    TTool <|-- BenderTool
    TTool <|-- IronTool
    TTool <|-- MagnetTool
    TTool <|-- CutterTool
    TTool <|-- PumpTool
    TTool <|-- VectorTapeTool
    TTool <|-- RasterTapeTool
    TTool <|-- SkeletonTool
    TTool <|-- PlasticTool
    TTool <|-- EditAssistantsTool
    TTool <|-- TypeTool
    TTool <|-- RulerTool
    TTool <|-- StylePickerTool
    TTool <|-- RGBPickerTool
    TTool <|-- TrackerTool

    class PlasticSkeleton {
    }
    class PlasticSkeletonDeformation {
        +skeleton(skelId) PlasticSkeleton
        +skeletonIdsParam() TDoubleParam
        +vertexDeformation(skelId, v) SkVD
        +storeDeformedSkeleton(skelId, frame, out)
        +updateAngle(...)
        +updatePosition(...)
        +setKeyframe(...)
        +getKeyframeAt(frame, out)
    }
    class PlasticDeformerStorage {
        +instance() PlasticDeformerStorage
        +process(frame, meshImage, deformation, skeletonId, aff, dataType) PlasticDeformerDataGroup
        +processOnce(frame, meshImage, deformation, skeletonId, aff, dataType) PlasticDeformerDataGroup
        +invalidateSkeleton(deformation, skeletonId, recompiledDataType)
        +invalidateMeshImage(meshImage, recompiledDataType)
        +releaseMeshData(meshImage)
        +releaseSkeletonData(deformation, skeletonId)
    }
    class PlasticDeformer {
        +initialize(mesh)
        +compile(handles, faceHints) bool
        +deform(dstHandlePos, dstVerticesCoords)
        +releaseInitializedData()
    }
    class TStageObject {
        +getPlasticSkeletonDeformation() PlasticSkeletonDeformation
        +setPlasticSkeletonDeformation(sd)
    }
    class TUndoManager {
        <<singleton>>
        +manager() TUndoManager
        +beginBlock()
        +endBlock()
        +add(undo)
        +undo() bool
        +redo() bool
    }
    class TUndo {
        <<abstract>>
        +getSize() int
        +undo()
        +redo()
        +onAdd()
        +getHistoryString() QString
        +getHistoryType() int
    }
    class TToolUndo {
        #TXshSimpleLevelP m_level
        #TFrameId m_frameId
        #int m_row
        #int m_col
        #bool m_isEditingLevel
        #bool m_createdFrame
        #bool m_createdLevel
        #bool m_renumberedLevel
        +insertLevelAndFrameIfNeeded()
        +removeLevelAndFrameIfNeeded()
        +notifyImageChanged()
    }
    class TRasterUndo {
    }
    class TFullColorRasterUndo {
    }
    class UndoPencil {
    }
    class UndoModifyStroke {
    }
    class UndoPath {
    }
    class UndoControlPointEditor {
    }
    class UndoRasterPencil {
    }
    class UndoFullColorPencil {
    }

    PlasticTool --> PlasticSkeletonDeformation : m_sd
    PlasticTool ..> PlasticDeformerStorage : invalidate and release
    PlasticTool ..> TStageObject : read and write deformation
    TStageObject --> PlasticSkeletonDeformation : m_skeletonDeformation
    PlasticSkeletonDeformation o-- PlasticSkeleton : owns skeletons
    PlasticDeformerStorage o-- PlasticDeformer : caches per mesh
    PlasticDeformer ..> PlasticSkeletonDeformation : handles from vertices
    TTool --> TUndoManager : add undo
    TUndoManager o-- TUndo
    TUndo <|-- TToolUndo
    TToolUndo <|-- TRasterUndo
    TToolUndo <|-- TFullColorRasterUndo
    TToolUndo <|-- UndoPencil
    TToolUndo <|-- UndoModifyStroke
    TToolUndo <|-- UndoPath
    TToolUndo <|-- UndoControlPointEditor
    TRasterUndo <|-- UndoRasterPencil
    TFullColorRasterUndo <|-- UndoFullColorPencil
    TTool ..> TUndo : creates
```

> 说明：图中 `TPropertyVisitor` 对应 `TProperty::Visitor`，`TPropertyListener` 对应 `TProperty::Listener`（Mermaid `classDiagram` 的类名不接受 `::` 嵌套限定符，故用等价顶层名表示）；`TDoubleProperty`/`TIntProperty` 实际分别是 `TRangeProperty<double>`/`TRangeProperty<int>` 的 `typedef`。`TTool::Viewer` 在 `tool.h` 中仅有前向声明、未定义，实际类型为顶层 `TToolViewer`。

### 3.2 工具加载、分发与上下文解耦架构图

```mermaid
flowchart LR
    subgraph APP["toonz 主可执行程序"]
        MW["MainWindow::createToolAction(...)"]
        MB["menubar.cpp addMenuItem(...)"]
        TB["toolbar.cpp buttonLayout[]"]
        CMD["CommandManager (toonzqt)"]
        SV["SceneViewer : TToolViewer"]
        TA["TApp : TTool::Application"]
        TO["ToolOptions 面板"]
        OSH["ToolOptionsShortcutInvoker"]
    end

    subgraph TOOLLIB["tnztools 动态库 libtnztools"]
        TH["ToolHandle"]
        SEL["TTool::getTool(name, targetType)"]
        TT["ToolTable multimap"]
        CUR["当前 TTool 实例"]
        PROP["TPropertyGroup 属性组"]
        OPT["ToolOptionsBox / ToolOptionControlBuilder"]
        IM["TInputManager + TInputModifier 链"]
        UNDOEXT["ToolUtils::TToolUndo 系列"]
        CURVES["光标 / 图标 qrc"]
    end

    subgraph CORE["tnzcore / tnzbase / tnzext / toonzlib"]
        IMG["TImage 家族：TVectorImage / TToonzImage / TRasterImage / TMeshImage"]
        MODEL["TXsheet / TXshSimpleLevel / TStageObject / TXshCell"]
        UNDO["TUndoManager / TUndo"]
        EXT["PlasticSkeletonDeformation / PlasticDeformerStorage / PlasticDeformer"]
        SG["StrokeGenerator / RasterStrokeGenerator"]
    end

    subgraph MAC["mousedragfilter (仅 Apple)"]
        MDF["OSXMouseDragFilter : QAbstractNativeEventFilter"]
    end

    MW -->|"CommandManager::define(id, ToolCommandType, shortcut, action, icon)"| CMD
    MB -->|"工具菜单项"| CMD
    TB -->|"工具按钮布局"| CMD
    CMD -->|"触发 T_xxx handler"| TH
    TH -->|"setTool(name)"| SEL
    SEL -->|"equal_range(name, targetType)"| TT
    TT -->|"选出最匹配 targetType 的实例"| CUR
    CUR <-->|"setViewer / preLeftButtonDown / leftButtonXxx / mouseMove / draw"| SV
    CUR <-->|"getApplication()->getCurrentXxx()"| TA
    CUR -->|"getProperties(0)"| PROP
    PROP -->|"ToolOptionControlBuilder::accept"| OPT
    OPT --> TO
    TO -->|"onPropertyChanged(propName, addToUndo)"| CUR
    CUR -->|"trackEvent / processTracks"| IM
    CUR -->|"touchImage / getImage / notifyImageChanged / invalidate"| IMG
    CUR -->|"getXsheet / getCell / setCell 等句柄封装"| MODEL
    IMG --> MODEL
    CUR -->|"add(undo)"| UNDO
    UNDOEXT -->|"TUndoManager::manager()->add"| UNDO
    UNDO -->|"undo / redo 回写图像"| IMG
    CUR -->|"invalidateSkeleton / invalidateMeshImage"| EXT
    CUR -->|"makeStroke / generateStroke"| SG
    SG --> IMG
    IM -->|"inputPaintTracks / inputPaintTrackPoint"| CUR
    OSH --> OPT
    MDF -.->|"仅 macOS：注入 NSLeftMouseDown"| CMD
    SV -.->|"GLInvalidateRect -> update() -> paintGL -> drawOverlay -> tool->draw()"| CUR
```

## 4. 核心交互链路与数据流

### 4.1 手绘输入到视图刷新的完整主链路

#### 4.1.1 事件来源与 `TMouseEvent` 构造

`toonz/sources/toonz/sceneviewerevents.cpp` 把 Qt 事件统一转换为 `TMouseEvent`（定义在 `toonz/sources/include/tools/tool.h:76`）：

- `initToonzEvent(TMouseEvent&, QMouseEvent*, int widgetHeight, double pressure, qreal devPixRatio)`：`m_pos` 取 `localPos()*devPixRatio` 并换算为左下原点窗口坐标，`m_mousePos` 保存 `localPos()`，`m_pressure` 固定为 1.0（纯鼠标），`setModifiers()` 写入 Shift/Alt/Ctrl 位，`m_buttons`/`m_button` 记录按键，`m_isTablet=false`。
- `initToonzEvent(TMouseEvent&, QTabletEvent*, ...)`：`m_pos` 取 `posF()*devPixRatio` 并翻转 Y；`m_pressure` 来自 `QTabletEvent::pressure()`（0~1）；`m_isTablet=true`；`m_isHighFrequent` 由高频采样分支传入；同时调用 `TApp::instance()->getCurrentTool()->setToolBusy(true)` 延迟自动保存。
- 数位板状态机 `SceneViewer::m_tabletState` 有 `None`、`Touched`、`StartStroke`、`OnStroke`、`Released` 五态；`tabletEvent()` 根据事件类型与操作系统差异（macOS 与 Windows 的 Qt 事件顺序不同）决定走 `onPress`/`onMove`/`onRelease`，并用 `m_tabletEvent` 屏蔽随后多余的 `mousePressEvent`/`mouseMoveEvent`。

`TMouseEvent` 的成员 `m_pos` 是工具坐标系计算基础，`m_pressure` 决定笔划粗细/不透明度，`m_modifiersMask` 提供 `SHIFT_KEY`/`ALT_KEY`/`CTRL_KEY` 位掩码。

#### 4.1.2 `SceneViewer` 分发到 `TTool`

`SceneViewer::onPress()`（`sceneviewerevents.cpp:754`）的关键步骤：

1. 若已有按键按下则先合成一个 `onRelease(preEvent)`；
2. `TTool *tool = TApp::instance()->getCurrentTool()->getTool();`，若 `!tool || !tool->isEnabled()` 直接返回；
3. `tool->setViewer(this)` 注入视图；
4. 左键按下时先调用 `tool->preLeftButtonDown()`；若返回 `true`（例如画刷在 `preLeftButtonDown` 中执行了 `touchImage()` 并可能创建新帧/新关卡），重新取 `tool` 与检查 `isEnabled()`；
5. 计算工具局部坐标：`TPointD pos = tool->getMatrix().inv() * winToWorld(m_pos);`；若 `(tool->getToolType() & TTool::LevelTool) && !objHandle->isSpline()`，再除以 `m_dpiScale.x/y`（把画面像素映射到关卡像素）；
6. `TApp::instance()->getCurrentTool()->setToolBusy(true); tool->setCanUndo(false);` 后调用 `tool->leftButtonDown(pos, event)`。

`SceneViewer::onMove()`（`sceneviewerevents.cpp:521`）：

- 左键拖动时调用 `tool->leftButtonDrag(pos, event)`；若此前工具被临时切换（`m_toolSwitched`）则先补发一次 `leftButtonDown`；
- 无按键（`m_pressure == 0.0`）时调用 `tool->mouseMove(pos, event)`，用于悬停高亮/光标预览；
- 代码内部区分 `m_tabletEvent && (m_tabletState == OnStroke || StartStroke)` 与 `m_mouseButton == Qt::LeftButton` 两套分支。

`SceneViewer::onRelease()`（`sceneviewerevents.cpp:914`）：匹配当前按键后重新计算 `pos`，调用 `tool->leftButtonUp(pos, event)`，随后 `setToolBusy(false)`、`tool->setCanUndo(true)`，并清理 `m_tabletState`/`m_mouseState`/`m_pressure`。

#### 4.1.3 以 `ToonzVectorBrushTool` 为例的完整时序

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户 / 数位板
    participant QT as Qt 事件循环
    participant SV as SceneViewer
    participant AP as TApp / ToolHandle
    participant T as ToonzVectorBrushTool
    participant IM as TInputManager
    participant MOD as TInputModifier 链
    participant GEN as StrokeGenerator
    participant IMG as TVectorImage
    participant UM as TUndoManager

    U->>QT: 鼠标或数位板按下
    QT->>SV: mousePressEvent / tabletEvent
    SV->>SV: initToonzEvent 生成 TMouseEvent
    SV->>AP: getCurrentTool()->getTool()
    AP-->>SV: TTool 指针
    SV->>T: setViewer(this)
    SV->>T: preLeftButtonDown()
    T->>IM: updateModifiers() 装配修饰器链
    T->>T: touchImage() 必要时自动建 level / frame
    SV->>T: leftButtonDown(pos, event)
    T->>T: handleMouseEvent(ME_DOWN, pos, event)
    T->>IM: keyEvent 同步修饰键 + trackEvent + processTracks
    IM->>MOD: modifyTracks(input, output)
    MOD-->>IM: 输出 TTrackList
    IM->>T: inputSetBusy(true) 首次进入绘制
    IM->>T: inputPaintTracks(tracks)
    T->>GEN: add(TThickPoint(position, thickness), 0)
    T->>T: getLastModifiedRegion 计算脏矩形
    T->>SV: invalidate(rect) -> GLInvalidateRect
    SV->>QT: update()

    loop 拖动期间每次 move
        U->>QT: 鼠标或数位板移动
        QT->>SV: mouseMoveEvent / tabletEvent
        SV->>T: leftButtonDrag(pos, event)
        T->>T: handleMouseEvent(ME_DRAG, pos, event)
        T->>IM: trackEvent + processTracks
        IM->>MOD: modifyTracks
        IM->>T: inputPaintTracks(tracks)
        T->>GEN: add(TThickPoint(...))
        T->>SV: invalidate(rect)
    end

    QT-->>SV: 处理 update 请求，进入 paintGL()
    SV->>SV: drawOverlay() 加载 view * tool 矩阵
    SV->>T: draw()
    T->>IM: m_inputmanager.draw()
    T->>GEN: m_tracks[i].drawAllFragments()
    SV->>QT: 交换前台缓冲

    U->>QT: 松开
    QT->>SV: mouseReleaseEvent / tabletEvent
    SV->>T: leftButtonUp(pos, event)
    T->>T: handleMouseEvent(ME_UP, pos, event)
    T->>IM: trackEvent(final=true) + processTracks
    IM->>T: inputSetBusy(false)
    T->>GEN: filterPoints() 与 makeStroke(error)
    T->>IMG: addStroke / addStrokeBelow / findRegions
    T->>UM: beginBlock + add(UndoPencil) + endBlock
    T->>T: notifyImageChanged()
    T->>SV: invalidate() 全屏失效
    SV->>QT: update()
```

源码级细节如下：

1. **修饰器装配**：`ToonzVectorBrushTool::updateModifiers()`（`toonzvectorbrushtool.cpp:1377`）先根据 `getPixelSize()` 与相机 DPI 计算 `m_pixelSize`、`m_cameraDpi`，设置 `m_smooth` 到 `smoothRadius`，然后 `m_inputmanager.clearModifiers()`，依次 `addModifier`：
   - `m_modifierTangents`（`TModifierTangents`，切线估计）；
   - 若 `smoothRadius > 0`：`m_modifierSmoothSegmentation`（`TModifierSegmentation`，步长 `2*pixelSize`）+ 3 个 `m_modifierSmooth[i]`（`TModifierSmooth`，`radius = smoothRadius`）；
   - `m_modifierAssistants`（`TModifierAssistants`，辅助线吸附，`magnetism = m_assistants.getValue() ? 1 : 0`）；
   - `#ifndef NDEBUG` 的 `m_modifierTest`；
   - `m_modifierReplicate`（`TReplicator::scanReplicators(this, nullptr, &m_modifierReplicate, false, true, false, false, nullptr)` 收集的复制器修饰器）；
   - `m_modifierSegmentation`（`step = pixelSize`）与 `m_modifierSimplify`（`step = 2*pixelSize`）。
   当左侧 Shift 首次按下（`handleMouseEvent` 中 `ME_DOWN` 且 `shift && !m_autoClose`）时，会临时替换为 `TModifierLine` + `TModifierAssistants` + 复制器 + `TModifierSegmentation` + `TModifierSimplify`，并把 `drawPreview` 置真，从而支持“按住 Shift 拉直线”。

2. **样本入队**：`handleMouseEvent()`（`toonzvectorbrushtool.cpp:1426`）用 `TToolTimer::ticks()` 取纳秒时间戳，把 `alt/shift/control` 状态同步到 `m_inputmanager.keyEvent(...)`；然后做吸附判定 `snap(pos, snapEnabled, m_active)`；最后调用：
   ```cpp
   m_inputmanager.trackEvent(deviceId, 0, snappedPos, pressure,
                             TPointD(), hasPressure, false, final, t);
   m_inputmanager.processTracks();
   ```
   其中 `deviceId = e.isTablet() ? 1 : 0`、`pressure = hasPressure ? e.m_pressure : 1.0`、`tilt = TPointD()`。`TInputManager::trackEvent()` 在 `inputmanager.cpp:485` 内通过 `getTrack()`/`createTrack()` 按 `(deviceId, touchId)` 二分查找/插入 `TTrack`，再 `addTrackPoint()` 追加 `TTrackPoint`；`processTracks()` 调 `paintTracks()`，逐个修饰器 `modifier->modifyTracks(m_tracks[i], m_tracks[i+1])`，若输出轨迹有变化则首次触发 `m_handler->inputSetBusy(true)`，随后调用 `m_handler->inputPaintTracks(subTracks)`。

3. **预览与增量刷新的数值路径**：`ToonzVectorBrushTool::inputPaintTracks()`（`toonzvectorbrushtool.cpp:1327`）从 `TTrack` 的 `pointsAdded`/`pointsRemoved` 增量同步到 `StrokeGenerator`：
   ```cpp
   const TTrackPoint &p = track.current();
   double t = computeThickness(p.pressure, m_thickness, m_pressure.getValue(), m_isPath);
   gen.add(TThickPoint(p.position, t * Stage::inch / m_cameraDpi), 0);
   ```
   并通过 `gen.getLastModifiedRegion()` 合并 `m_brushPos` 周围矩形，最终 `invalidate(invalidateRect.enlarge(10))`。`TTool::invalidate()`（`tool.cpp:621`）在 `m_viewer` 非空时：空矩形走 `m_viewer->GLInvalidateAll()`，非空则取当前 level 的 DPI 缩放 `getCurrentDpiScale(sl, getCurrentFid())`，计算 `getCurrentColumnMatrix() * TScale(dpi.x, dpi.y) * rect` 后调用 `m_viewer->GLInvalidateRect(...)`。`SceneViewer::GLInvalidateRect()`（`sceneviewer.cpp:2599`）把矩形累加到 `m_clipRect` 并调用 `update()`，Qt 合并后进入 `SceneViewer::paintGL()`（`sceneviewer.cpp:2079`），依次 `drawBuildVars()`（其中 `tool->setViewer(this)`）、`drawCameraStand()`、`drawOverlay()`；`drawOverlay()` 在 `sceneviewer.cpp:1902-1961` 中完成 `glPushMatrix(); tglMultMatrix(getViewMatrix() * tool->getMatrix())`、`TAssistant::scanAssistants(...)`、`TReplicator::scanReplicators(...)`、`tool->draw()`，因此笔划预览是在工具矩阵下用 `gl` 实时绘制的。

4. **收笔、落图与撤销**：松开鼠标时 `handleMouseEvent(ME_UP)` 以 `final=true` 调用 `trackEvent` + `processTracks()`；当输入轨迹全部 `fixedFinished()` 时 `TInputManager::paintTracks()` 调 `m_handler->inputSetBusy(false)`。`ToonzVectorBrushTool::inputSetBusy(false)`（`toonzvectorbrushtool.cpp:1093`）中：
   - `m_tracks` 中每个 `StrokeGenerator` 先 `filterPoints()`，再 `makeStroke(30.0/(1 + 0.5 * m_accuracy.getValue()) * m_pixelSize)` 生成 `TStroke *`；设置 `setStyle(m_styleId)` 与 `outlineOptions().m_capStyle/m_joinStyle/m_miterUpper`；必要时 `insertControlPoints(0.5)`、`setSelfLoop(true)`、`closeOpenStroke(stroke)`；
   - `addStrokeToImage()` → `addStroke()`（`toonzvectorbrushtool.cpp:536`）先 `findMaxCurvPoints(stroke, 1, 0.8, corners)` 检测尖角，按 `drawOrder`（`OverAll`/`UnderAll`/`PaletteOrder`）执行 `vi->addStroke(...)` 或 `vi->addStrokeBelow(...)`；随后 `TUndoManager::manager()->add(new UndoPencil(str, fillInformation, sl, id, frameCreated, levelCreated, autoGroup, autoFill))`（在 `beginBlock()`/`endBlock()` 内成组提交），最后 `vi->findRegions()` 与 `notifyImageChanged()`；
   - `TTool::notifyImageChanged()`（`tool.cpp:690`）设置场景脏标记，编辑关卡模式下 `sl->touchFrame(fid)`、`TAutocloser::invalidateSegmentCache(...)`、`IconGenerator::instance()->invalidate(sl, fid)` 与 `invalidateSceneIcon()`，然后 `m_application->getCurrentLevel()->notifyLevelChange()`；场景模式下则按当前 cell 取 `sl` 做同样失效，并处理 spline 的 `commitSplineChanges()`。

5. **`TToolUndo` 与自动建帧的配合**：`ToolUtils::TToolUndo` 构造时（`toolutils.cpp:503`）从 `TTool::getApplication()` 读取 `isEditingLevel()`、`m_col`、`m_row`，复制 `TTool::m_cellsData`、`m_oldFids`/`m_newFids`；若 `createdFrame` 为真，则为新建帧的图像分配缓存键 `"TToolUndo" + m_idCount++` 并放入 `TImageCache`。`TToolUndo::undo()`/`redo()` 调用 `removeLevelAndFrameIfNeeded()`/`insertLevelAndFrameIfNeeded()`，自动回滚或重建 `TXshCell` 区间（`CellOps::ExistingToNew`/`BlankToExisting`/`BlankToNew`）与重编号 level；`onAdd()` 清空 `TTool::m_isLevelCreated`、`m_isFrameCreated`、`m_isLevelRenumbererd`。这解释了为什么工具每次落笔前只需 `touchImage()`，撤销即可精确恢复到原 sheet 结构。

6. **光栅分支差异（`ToonzRasterBrushTool`）**：`leftButtonDown/Drag/Up` 同样走 `handleMouseEvent()` → `TInputManager::trackEvent/processTracks`，但 `TInputHandler` 回调改为 `inputPaintTrackPoint(point, track, firstTrack, preview)`（`toonzrasterbrushtool.cpp:1316`）。`inputSetBusy(true)`（`toonzrasterbrushtool.cpp:1206`）会选取当前 style、创建 `TTileSetCM32` 与 `TTileSaverCM32`、调用 `setWorkAndBackupImages()` 准备 `m_workRas`（`TRaster32P`）与 `m_backupRas`（`TRasterCM32P`）；按当前 style 分三路：`m_painting.myPaint` 走 `MyPaintToonzBrush`、`m_painting.pencil` 走 `RasterStrokeGenerator`、`m_painting.blured` 走 `BluredBrush`。`commitPainting()`（`toonzrasterbrushtool.cpp:1632`）在事务结束时卸载 `tileSaver`、用 `TTileSetCM32` 构造 `MyPaintBrushUndo`/`RasterBluredBrushUndo`（均派生自 `ToolUtils::TRasterUndo`）提交 `TUndoManager`，并调用 `ToolUtils::updateSaveBox(...)` 与 `notifyImageChanged(frameId, sl)`。

### 4.2 Plastic 工具与 `tnzext` 的协作流

#### 4.2.1 模式状态机与属性组

`PlasticTool`（`toonz/sources/tnztools/plastictool.h:59`）多重继承 `QObject`、`TTool`、`TParamObserver`、`TSelection::View`，核心模式枚举为：

```cpp
enum Modes {
  MESH_IDX = 0,     // Edit Mesh: 编辑三角网格（交换边/塌缩边/分裂边/切割边/移动顶点）
  RIGIDITY_IDX,     // Paint Rigid: 在网格顶点上绘制刚度/弹性
  BUILD_IDX,        // Build Skeleton: 构建/修改 Plastic 骨骼
  ANIMATE_IDX,      // Animate: 在帧上变形骨骼并写关键帧
  MODES_COUNT
};
```

`PlasticTool::getToolType()` 按模式返回不同类别：`MESH_IDX`/`RIGIDITY_IDX` 返回 `TTool::LevelWriteTool`（需要读写 `TMeshImage`），`BUILD_IDX`/`ANIMATE_IDX` 返回 `TTool::ColumnTool`（操作挂在列舞台对象上的骨架变形）。构造函数的“绑定技巧”是：

```cpp
bind(TTool::AllImages | TTool::EmptyTarget);  // 先绑定所有图像类型，让工具栏在普通 level 也出现
bind(TTool::MeshLevels);                      // 再绑定 Mesh 类型，覆盖非 Mesh 目标
```

属性以 `TPropertyGroup *m_propGroup = new TPropertyGroup[MODES_COUNT + 1]` 分组：`m_propGroup[MODES_COUNT]` 放全局属性 `m_mode`（`TEnumProperty`）与 `m_vertexName`（`TStringProperty`）；`m_propGroup[RIGIDITY_IDX]` 放 `m_thickness`、`m_rigidValue`；`m_propGroup[BUILD_IDX]` 放 `m_interpolate`、`m_snapToMesh`；`m_propGroup[ANIMATE_IDX]` 放 `m_globalKey`、`m_keepDistance`、`m_minAngle`、`m_maxAngle`。顶点动画参数通过中继属性 `m_distanceRelay`/`m_angleRelay`/`m_soRelay`/`m_skelIdRelay`（`TDoubleParamRelayProperty`）绑定到 `m_relayGroup`，由 `PlasticToolOptionsBox` 中的 `ToolOptionParamRelayField` 显示与打关键帧。`getProperties(int idx)` 直接返回 `&m_propGroup[idx]`；`createOptionsBox()` 构造 `PlasticToolOptionsBox`（`plastictool.cpp:388`）并连接 `m_mode.addListener(optionsBox)`。

#### 4.2.2 时序图

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant SV as SceneViewer
    participant PT as PlasticTool
    participant SO as TStageObject
    participant SD as PlasticSkeletonDeformation
    participant SK as PlasticSkeleton
    participant ST as PlasticDeformerStorage
    participant DF as PlasticDeformer
    participant VIS as Stage::Visitors

    U->>SV: 按下 / 拖动 / 抬起
    SV->>PT: setViewer(this) 后 leftButtonDown / Drag / Up
    PT->>PT: switch(m_mode.getIndex())

    alt MESH_IDX 编辑网格
        PT->>PT: leftButtonDown_mesh / Drag / Up
        PT->>PT: swapEdge / collapseEdge / splitEdge / cutEdges + Undo
        PT->>ST: releaseMeshData(meshImage) / invalidateMeshImage(meshImage, MESH)
    else RIGIDITY_IDX 绘制刚度
        PT->>PT: RigidityPainter::startPainting / paint(pos)
        PT->>PT: 修改 TTextureMesh 顶点 P().rigidity 为 1e4 或 1.0
        PT->>ST: invalidateMeshImage(meshImage, PlasticDeformerStorage::MESH)
        PT->>PT: commit() 添加 PaintRigidityUndo
    else BUILD_IDX 构建骨骼
        PT->>SO: setPlasticSkeletonDeformation(new PlasticSkeletonDeformation)
        PT->>SD: touchSkeleton() -> attach(skelId, new PlasticSkeleton)
        PT->>SK: addVertex / insertVertex / removeVertex / moveVertex
        PT->>ST: invalidateSkeleton(m_sd, skelId, PlasticDeformerStorage::ALL)
        PT->>PT: AddVertexUndo / InsertVertexUndo / MoveVertexUndo_Build
    else ANIMATE_IDX 动画变形
        PT->>SD: vertexDeformation(skelId, v) 取 SkVD
        PT->>SD: updateAngle / updatePosition 写入 ANGLE / DISTANCE 参数
        PT->>SK: storeDeformedSkeleton -> m_deformedSkeleton.invalidate()
        PT->>ST: invalidateSkeleton(m_sd, skelId, NONE)
        PT->>PT: setKeyframe + AnimateValuesUndo
    end

    PT->>SV: invalidate() 并同步 m_pvs 到 viewer->visualSettings()
    Note over SV,VIS: SceneViewer::paintGL -> Stage::Visitors 绘制网格
    VIS->>ST: process(sdFrame, mi, deformation, skeletonId, worldMeshToMeshAffine)
    ST->>DF: 阶段 1 initialize(mesh)
    ST->>DF: 阶段 2 compile(handles, faceHints)
    ST->>DF: 阶段 3 deform(dstHandlePos, dstVerticesCoords)
    DF-->>ST: 形变后的顶点坐标与 SO
    ST-->>VIS: PlasticDeformerDataGroup
    VIS->>SV: 按 m_sortedFaces 绘制三角面与网格线
```

#### 4.2.3 与 `tnzext` 的数据结构协作拆解

1. **骨架与变形数据**：`PlasticTool` 的 `m_sd` 是 `PlasticSkeletonDeformationP`（引用计数智能指针），真正的拥有者是当前列舞台对象 `TStageObject::m_skeletonDeformation`。`TStageObject::setPlasticSkeletonDeformation()`（`toonzlib/tstageobject.cpp:1151`）在替换时对旧变形调用 `PlasticDeformerStorage::instance()->releaseDeformationData(...)`、移除观察者，对新变形设置语法并 `addObserver(this)`。`PlasticTool::storeDeformation()`（`plastictool.cpp:833`）在切换列时同步 `m_sd`，并通过 `m_sd->skeletonIdsParam()` 驱动 `m_skelIdRelay`；`storeSkeletonId()` 用 `m_sd->skeletonIdsParam()->getValue(::sdFrame())` 取当前骨架 ID。

2. **四种模式与 `tnzext` 的交互**：
   - `MESH_IDX`：`plastictool_meshedit.cpp` 中通过 `TTextureMesh` 的顶点/边/面拓扑（`borderEdge`、`borderVertex`、`swapEdge`、`collapseEdge`、`splitEdge`、`cutEdges` 等）修改 `TMeshImage` 几何；操作前/后调用 `PlasticDeformerStorage::instance()->invalidateMeshImage(mi.getPointer(), PlasticDeformerStorage::MESH)`，并在撤销中 `releaseMeshData(mi)`，确保缓存 deformer 与网格拓扑一致。
   - `RIGIDITY_IDX`：匿名命名空间中的 `RigidityPainter final : public tcg::polymorphic`（`plastictool_rigidity.cpp:106`）在圆半径内遍历所有 mesh 的顶点，把 `RigidPoint::rigidity` 设为 `1e4`（Rigid）或 `1.0`（Flex，`startPainting` 中按 `m_rigidValue.getIndex()` 选择），每次 `paint()` 后 `invalidateMeshImage(..., MESH)`；`commit()` 生成 `PaintRigidityUndo`（保存每个顶点旧刚度值，`undo`/`redo` 直接改顶点并再次失效缓存），`PlasticTool::createRigidityPainter()` 负责创建它。
   - `BUILD_IDX`：`plastictool_build.cpp` 在命中顶点时选中/切换选择，命中边时创建 `InsertVertexUndo`（`projection(*skel, m_seHigh, m_pos)` 求边投影点），空白处创建 `AddVertexUndo`；拖动调用 `moveVertex_build()` 直接改 `PlasticSkeleton` 顶点位置并以 `invalidateSkeleton(m_sd, ::skeletonId(), ALL)` 要求重新编译全部 deformer；抬起时提交 `MoveVertexUndo_Build` 并调用 `stageObject()->invalidate()`。`m_snapToMesh` 打开时通过 `closestMeshVertexPos()` 吸附到网格顶点。
   - `ANIMATE_IDX`：`plastictool_animate.cpp` 中 `leftButtonDrag_animate` 调 `m_sd->updateAngle(*skeleton(), deformedSkeleton(), frame, m_svSel, pos)`（`m_keepDistance` 为真，仅改角度）或 `m_sd->updatePosition(*skeleton(), deformedSkeleton(), frame, m_svSel, pos)`（同时改角度与距离），前者写 `SkVD::ANGLE`，后者写 `ANGLE` 与 `DISTANCE`。拖动前 `::setKeyframe(vd->m_params[...], frame)` 先建关键帧以固定插值方式；`m_deformedSkeleton` 是 `tcg::invalidable<PlasticSkeleton>`，通过 `deformedSkeleton()` 惰性计算：`m_sd->storeDeformedSkeleton(::skeletonId(), ::sdFrame(), out)`。抬起时若 `m_globalKey` 为真则 `::setKeyframe(m_sd, ::frame())`，否则 `stageObject()->updateKeyframes()`；并创建 `AnimateValuesUndo` 保存 `m_pressedSkDF` 与抬起时 `getKeyframeAt(frame, ...)` 的差异，提交 `TUndoManager`。

3. **`PlasticDeformerStorage` 的三阶段缓存模型**：`include/ext/plasticdeformerstorage.h` 明确把变形分为 `Initialization`（`PlasticDeformer::initialize(TTextureMeshP)` 获取网格）、`Compilation`（`PlasticDeformer::compile(handles, faceHints)` 从骨架顶点生成 `PlasticHandle` 源域数据）、`Deformation`（`PlasticDeformer::deform(dstHandlePos, dstVerticesCoords)` 由输入手柄位置求输出顶点坐标）。`PlasticDeformerStorage::process(frame, meshImage, deformation, skeletonId, deformationToMeshAffine, dataType)` 以 `(meshImage, deformation, skeletonId)` 为键缓存 `PlasticDeformerDataGroup`（包含每个 mesh 的 `PlasticDeformerData`：`m_deformer`、`m_so`、`m_output`、`m_faceHints`，以及组级的 `m_handles`、`m_dstHandles`、`m_compiled`、`m_upToDate`、`m_outputFrame`、`m_skeletonAffine`、`m_sortedFaces`、`m_soMin`/`m_soMax`）。数据类型用位掩码 `DataType { NONE=0, HANDLES=1, SO=4, MESH=8, ALL }` 区分；`invalidateSkeleton(..., ALL)` 触发阶段 2 重编译，`invalidateSkeleton(..., NONE)` 只重算阶段 3 输出，`invalidateMeshImage(..., MESH)` 处理网格侧改动。离线渲染在 `toonz/sources/toonzlib/plasticdeformerfx.cpp` 使用 `processOnce(...)` 绕过缓存；交互渲染在 `toonz/sources/toonzlib/stagevisitor.cpp:1516` 与 `:1657` 调 `process(...)`。

4. **`MeshBuilder` 与其它 `tnzext` 模块**：`toonz/sources/include/ext/meshbuilder.h` 的 `buildMesh(const TRasterP &, const MeshBuilderOptions &)`（`tnzext/meshbuilder.cpp`）从透明像素轮廓生成 `TMeshImageP`，由 `toonz/sources/toonz/meshifypopup.cpp:908` 调用（UI 入口是 `PlasticToolOptionsBox` 的 “Create Mesh” 按钮触发 `A_ToolOption_Meshify` 命令）。`meshtexturizer.cpp` 为 Mesh 建立纹理坐标与存储；`ttexturesstorage` 提供 `TTexture` 资源；`StrokeDeformation`/`OverallDesigner`/`StrokeParametricDeformer` 则服务于 `PinchTool` 等矢量变形工具（`tnztools/pinchtool.cpp` 包含 `ext/StrokeDeformation.h` 与 `ext/OverallDesigner.h`，成员 `m_deformation` 与 `OverallDesigner designer(...)`）。

### 4.3 `TTool::Application` 桥接模式深度剖析

`toonz/sources/include/tools/tool.h` 第 266–268 行：

```cpp
class TTool {
public:
  class Viewer;                          // 仅前向声明，本仓库未定义/未使用
  typedef TApplication Application;      // 真实桥接接口来自 include/toonz/tapplication.h
```

`TApplication` 定义在 `toonz/sources/include/toonz/tapplication.h`，是纯虚接口，全部方法成对返回值句柄：

| 桥接方法 | 返回类型 | 工具侧典型用法 |
| --- | --- | --- |
| `getCurrentScene()` | `TSceneHandle *` | `TTool::touchImage()` 取 `getScene()->getProperties()->formatTemplateFIdForInput()`；`createNewLevel()` 建新关卡；`TToolUndo` 取 `getLevelSet()` |
| `getCurrentXsheet()` | `TXsheetHandle *` | `getXsheet()->getCell(row, col)` / `setCell` / `getColumn` / `getStageObject`；`notifyXsheetChanged()` |
| `getCurrentFrame()` | `TFrameHandle *` | `isEditingLevel()`、`getFrame()`、`getFrameIndex()`、`getFid()`、`isPlaying()`；`TTool::updateEnabled()` 播放时禁用所有工具 |
| `getCurrentColumn()` | `TColumnHandle *` | `getColumnIndex()`；`setColumnIndex()`（`PlasticTool` 的 undo 重激活、`doFrameRangeStrokes` 恢复列） |
| `getCurrentLevel()` | `TXshLevelHandle *` | `getLevel()->getSimpleLevel()`；`notifyLevelChange()` 触发 level 切换/刷新事件 |
| `getCurrentTool()` | `ToolHandle *` | `setTool(name)`、`notifyToolChanged()`、`setToolBusy(bool)`、`getRequestedToolName()`（错误消息/工具变体切换） |
| `getCurrentObject()` | `TObjectHandle *` | `getObjectId()`、`isSpline()`、`getSplineImage()`、`commitSplineChanges()`、`notifyObjectIdChanged(false)` |
| `getCurrentPalette()` | `TPaletteHandle *` | 属性预设、调色板样式读取与 `notifyColorStyleChanged()` |
| `getCurrentSelection()` | `TSelectionHandle *` | 当前 `TSelection`（如 `TStyleSelection`），用于预设应用时清空样式选区 |
| `getCurrentOnionSkin()` | `TOnionSkinMaskHandle *` | 引导绘制模式（`TToolViewer::getGuidedFrameIdx`）读取 `OnionSkinMask` |
| `getCurrentFx()` | `TFxHandle *` | 与 FX 相关的工具/选项查询 |
| `getPaletteController()` | `PaletteController *` | `getCurrentLevelPalette()`（`createOptionsBox()`、`optionsBox` 面板初始化几乎都通过它拿当前调色板句柄） |
| `getCurrentLevelStyle()` / `getCurrentLevelStyleIndex()` / `setCurrentLevelStyleIndex()` | `TColorStyle *` / `int` / `void` | 画笔落笔时确定 `m_styleId` 与平均色；`TVectorBrushStyle`/`TTextureStyle` 预设恢复时设置样式 |

实现类 `TApp` 位于 `toonz/sources/toonz/tapp.h:66`：

```cpp
class TApp final : public QObject, public TTool::Application {
  Q_OBJECT
  ...
  TSceneHandle *m_currentScene;
  TXsheetHandle *m_currentXsheet;
  TFrameHandle *m_currentFrame;
  TColumnHandle *m_currentColumn;
  TXshLevelHandle *m_currentLevel;
  ToolHandle *m_currentTool;
  TObjectHandle *m_currentObject;
  TSelectionHandle *m_currentSelection;
  TOnionSkinMaskHandle *m_currentOnionSkinMask;
  TFxHandle *m_currentFx;
  PaletteController *m_paletteController;
  ...
};
```

`TApp::TApp()`（`tapp.cpp:98`）创建全部句柄对象并连接 `xsheetChanged`、`sceneSwitched`、`frameSwitched`、`toolEditingFinished` 等信号；`TApp::instance()` 使用函数内静态变量实现 Meyers 单例。装配发生在 `toonz/sources/toonz/main.cpp:674`：

```cpp
TTool::setApplication(TApp::instance());
TApp::instance()->init();
```

在此之前所有静态工具实例已由动态初始化构造完毕，因此工具构造函数（及其中的 `bind()`）**不得**调用 `TTool::getApplication()`——`tool.cpp:678` 中的 `TTool::getApplication()` 在 `m_application == 0` 时会 `assert(!"you MUST call the TTool::setApplication function in the main of the program!")`。工具在 `onActivate()`、`preLeftButtonDown()`、`onPropertyChanged()`、`getProperties()`、`updateEnabled()`、`notifyImageChanged()` 等运行期回调中通过 `TTool::getApplication()` 或受保护成员 `m_application` 访问场景。

工具侧的便捷封装都构建在该接口上：`TTool::getXsheet()` 调 `m_application->getCurrentXsheet()->getXsheet()`；`TTool::getFrame()` 调 `m_application->getCurrentFrame()->getFrame()`；`TTool::getColumnIndex()` 调 `m_application->getCurrentColumn()->getColumnIndex()`；`TTool::getObjectId()` 调 `m_application->getCurrentObject()->getObjectId()`；`TTool::getCurrentFid()` 在编辑关卡模式取 `getFid()`，场景模式按 `(row, col)` 取 `xsh->getCell(row, col)` 的 `frameId`；`TTool::getImageCell()` 与静态 `TTool::getImage(bool, int)` 组合出“当前可编辑图像”（`cell.isEmpty()` 时若当前对象是 spline 则返回 `currentObject->getSplineImage()`）。`TTool::createOptionsBox()` 默认实现直接使用 `m_application->getPaletteController()->getCurrentLevelPalette()` 与 `m_application->getCurrentTool()` 构造 `GenericToolOptionsBox`。

`TToolViewer` 侧同理：`SceneViewer` 继承 `TToolViewer` 与 `Previewer::Listener`，在 `drawBuildVars()`、`onPress()`、`onMove()`、`onRelease()`、`onEnter()`、`onFrameSwitched()`、`invalidateToolStatus()` 等位置调用 `tool->setViewer(this)`，`setViewer()` 内触发虚函数 `onSetViewer()`（`PlasticTool::onSetViewer()` 即在此把 `m_pvs` 拷贝进 `viewer->visualSettings().m_plasticVisualSettings`）。`SceneViewer` 通过 `GLInvalidateRect`/`GLInvalidateAll` 与 `update()` 实现工具视角的局部重绘；通过 `getViewMatrix()`、`winToWorld()`、`worldToPos()`、`getDpiScale()`、`getGeometry()`、`getCameraRect()` 为工具提供坐标换算。这样，`tnztools` 只依赖 `TApplication` 和 `TToolViewer` 两个抽象，不依赖 `TApp` 或 `SceneViewer` 的具体实现，可在无 GUI 环境用自定义实现驱动工具回调，也支持插件/独立测试注入自定义 `Application`/`Viewer`。

## 5. 关键类与源码文件索引

### 5.1 核心抽象与句柄

| 类 / 组件 | 头文件 | 实现文件 | 职责摘要 |
| --- | --- | --- | --- |
| `TTool`、`TMouseEvent`、`TToolViewer` | `toonz/sources/include/tools/tool.h` | `toonz/sources/tnztools/tool.cpp` | 工具基类、鼠标事件结构、视图抽象；`TTool::getTool()`/`bind()`/`touchImage()`/`updateEnabled()`/`notifyImageChanged()`/`invalidate()`；`TToolViewer::getGuidedFrameIdx()`/`doPickGuideStroke()` 实现在 `tool.cpp` |
| `TApplication` | `toonz/sources/include/toonz/tapplication.h` | `toonz/sources/toonz/tapp.cpp`（实现类 `TApp`，声明见 `toonz/sources/toonz/tapp.h`） | 全部场景/帧/列/关卡/对象/工具/调色板句柄接口 |
| `ToolHandle` | `toonz/sources/include/tools/toolhandle.h` | `toonz/sources/tnztools/toolhandle.cpp` | 当前工具切换与 `onImageChanged(TImage::Type)` 目标类型映射、临时工具 `storeTool`/`restoreTool`、忙状态 |
| `ToolSelector`、`DummyTool` | 仅 `tool.cpp` 内部 | `toonz/sources/tnztools/tool.cpp` | `bind()` 注册时 `CommandManager` 处理器（调用 `getCurrentTool()->setTool(name)`）与回退占位工具 `T_Dummy` |
| `TTool::Application`/`TTool::Viewer` 关联类型 | `toonz/sources/include/tools/tool.h` | 同上 | `Application = TApplication`；`Viewer` 仅前向声明，实际使用 `TToolViewer` |

### 5.2 输入管线与修饰器

| 类 / 组件 | 头文件 | 实现文件 | 职责摘要 |
| --- | --- | --- | --- |
| `TInputManager` | `toonz/sources/include/tools/inputmanager.h` | `toonz/sources/tnztools/inputmanager.cpp` | 轨迹生命周期、修饰器链执行、`paintTracks()`/`processTracks()`/`finishTracks()`/`draw()`、`TInputState` 与 `TTrackList` 管理 |
| `TInputModifier`、`TInputHandler` | `toonz/sources/include/tools/inputmanager.h` | `toonz/sources/tnztools/inputmanager.cpp` | 修饰器基类与绘制处理者接口 |
| `TInputState`、`TKey`、`TKeyHistoryT`、`TKeyStateT` | `toonz/sources/include/tools/inputstate.h`、`toonz/sources/include/tools/keyhistory.h` | `toonz/sources/tnztools/inputstate.cpp` | 按键/鼠标按钮的不可变历史状态，支持按设备查询与按下时长 |
| `TTrack`、`TTrackPoint`、`TTrackHandler` 等 | `toonz/sources/include/tools/track.h` | `toonz/sources/tnztools/track.cpp` | 轨迹点插值、增量标记 `pointsAdded`/`pointsRemoved`、`TTrackHandler` 回调 |
| `TToolTimer` | `toonz/sources/include/tools/tooltimer.h` | `toonz/sources/tnztools/tooltimer.cpp` | 纳秒时钟（`frequency=1000000000`、`step=1e-9`） |
| `TModifierSmooth` | `toonz/sources/include/tools/modifiers/modifiersmooth.h` | `toonz/sources/tnztools/modifiers/modifiersmooth.cpp` | 半径平滑（矢量/光栅画笔最多各 3 个实例） |
| `TModifierSegmentation`、`TModifierSimplify`、`TModifierTangents` | `toonz/sources/include/tools/modifiers/modifiersegmentation.h`、`modifiersimplify.h`、`modifiertangents.h` | `toonz/sources/tnztools/modifiers/modifiersegmentation.cpp` 等 | 像素步长重采样、点集简化、切线估算 |
| `TModifierLine`、`TModifierAssistants` | `toonz/sources/include/tools/modifiers/modifierline.h`、`modifierassistants.h` | `toonz/sources/tnztools/modifiers/modifierline.cpp`、`modifierassistants.cpp` | Shift 直线约束、辅助线磁性吸附 |
| `TModifierClone`、`TModifierJitter`、`TModifierTest` | `toonz/sources/include/tools/modifiers/modifierclone.h`、`modifierjitter.h`、`modifiertest.h` | `toonz/sources/tnztools/modifiers/modifierclone.cpp` 等 | 复制器修饰器、抖动、调试用 |
| `TAssistant`、`TReplicator` | `toonz/sources/include/tools/assistant.h`、`replicator.h` | `toonz/sources/tnztools/assistant.cpp`、`replicator.cpp`、`tnztools/assistants/*.cpp` | 辅助线/复制器的扫描、属性与修饰器生成 |

### 5.3 属性与工具选项栏

| 类 / 组件 | 头文件 | 实现文件 | 职责摘要 |
| --- | --- | --- | --- |
| `TProperty`、`TPropertyGroup`、各 `T*Property` | `toonz/sources/include/tproperty.h` | `toonz/sources/common/tproperty.cpp`（核心库） | 属性访问者/监听者、值存取、`TPropertyGroup::bind/add/getProperty/accept` |
| `ToolOptions`、`ToolOptionsBox`、`GenericToolOptionsBox` 及专用 Box | `toonz/sources/include/tools/tooloptions.h` | `toonz/sources/tnztools/tooloptions.cpp` | 按工具名构造面板并缓存于 `m_panels`；`ToolOptions::onToolSwitched()` 中硬编码 `T_Edit`/`T_Selection`/`T_Geometric`/`T_Type`/`T_PaintBrush`/`T_Fill`/`T_Eraser`/`T_Tape`/`T_RGBPicker`/`T_Ruler`/`T_StylePicker`/`T_ShiftTrace`/`T_Zoom`/`T_Rotate`/`T_Hand`/`T_Finger` 专用面板，其余回退 `tool->createOptionsBox()` |
| `ToolOptionControlBuilder` | `toonz/sources/include/tools/tooloptions.h` | `toonz/sources/tnztools/tooloptions.cpp` | `TProperty::Visitor` 实现：`visit(TDoubleProperty*)`→`ToolOptionSlider`、`visit(TDoublePairProperty*)`→`ToolOptionPairSlider`、`visit(TIntPairProperty*)`→`ToolOptionIntPairSlider`、`visit(TIntProperty*)`→`ToolOptionIntSlider`、`visit(TBoolProperty*)`→`ToolOptionCheckbox`、`visit(TStringProperty*)`→`ToolOptionTextField`、`visit(TEnumProperty*)`→`ToolOptionCombo`（或 `POPUPBUTTON`/`FONTCOMBOBOX`）、`visit(TStyleIndexProperty*)`→`StyleIndexFieldAndChip`、`visit(TPointerProperty*)` 未实现（`assert(!"not implemented")`） |
| `ToolOptionControl` 及 `ToolOptionCheckbox`/`ToolOptionSlider`/`ToolOptionPairSlider`/`ToolOptionIntSlider`/`ToolOptionIntPairSlider`/`ToolOptionCombo`/`ToolOptionFontCombo`/`ToolOptionPopupButton`/`ToolOptionTextField`/`StyleIndexFieldAndChip`/`ToolOptionParamRelayField`/`MeasuredValueField`/`PegbarChannelField`/`Selection*Field` 等 | `toonz/sources/tnztools/tooloptionscontrols.h` | `toonz/sources/tnztools/tooloptionscontrols.cpp` | 属性→Qt 控件适配；构造时 `m_property->addListener(this)`，析构 `removeListener`；`notifyTool(false)` 调 `m_tool->onPropertyChanged(m_propertyName, addToUndo)` |
| `PlasticToolOptionsBox` | `toonz/sources/tnztools/plastictool.h` | `toonz/sources/tnztools/plastictool.cpp:388` | 继承 `GenericToolOptionsBox`（使用 `MODES_COUNT` 属性组）；为四种模式各建一个 `GenericToolOptionsBox` 子工具栏，加分笔刷的骨架 ID 下拉框与 `Create Mesh` 按钮、`ToolOptionParamRelayField` 顶点中继控件 |
| `ToolOptionsShortcutInvoker` | 仅实现 | `toonz/sources/toonz/tooloptionsshortcutinvoker.cpp` | 处理工具选项的快捷键（含 `T_Plastic` 的 5 组属性计数特例） |

### 5.4 绘制、编辑与选区工具

| 类 / 组件 | 头文件 | 实现文件 | 职责摘要 |
| --- | --- | --- | --- |
| `ToonzVectorBrushTool`、`VectorBrushData`、`VectorBrushPresetManager` | `toonz/sources/tnztools/toonzvectorbrushtool.h` | `toonz/sources/tnztools/toonzvectorbrushtool.cpp` | 矢量画笔（`T_Brush` + `Vectors \| EmptyTarget`） |
| `ToonzRasterBrushTool`、`BrushData`、`BrushPresetManager`、`RasterBluredBrushUndo` | `toonz/sources/tnztools/toonzrasterbrushtool.h` | `toonz/sources/tnztools/toonzrasterbrushtool.cpp` | Toonz 光栅画笔（`T_Brush` + `ToonzImage`） |
| `FullColorBrushTool` | `toonz/sources/tnztools/fullcolorbrushtool.h` | `toonz/sources/tnztools/fullcolorbrushtool.cpp` | 全彩画笔（`T_Brush` + `RasterImage \| EmptyTarget`） |
| `BluredBrush` | `toonz/sources/tnztools/bluredbrush.h` | `toonz/sources/tnztools/bluredbrush.cpp` | 基于 `QRadialGradient` 的模糊笔刷合成，支持 `TRasterCM32P` 与 `TRasterP` 的 `updateDrawing`/`eraseDrawing` |
| `MyPaintToonzBrush` | `toonz/sources/tnztools/mypainttoonzbrush.h` | `toonz/sources/tnztools/mypainttoonzbrush.cpp` | mypaint 笔刷引擎与 `TRaster32P`/`RasterController` 的桥接 |
| `GeometricTool`、`Primitive` | `toonz/sources/tnztools/geometrictool.h` | `toonz/sources/tnztools/geometrictool.cpp` | 图元绘制与 `UndoRasterPencil`/`UndoFullColorPencil` |
| `FillTool`、`AreaFillTool`、`NormalLineFillTool` | `toonz/sources/tnztools/filltool.h` | `toonz/sources/tnztools/filltool.cpp`、`autofill.cpp`、`autofillpli.cpp`、`autofilltlv.cpp` | 矢量/ToonzRaster 填充算法与自动填充 |
| `FullColorFillTool` | `toonz/sources/tnztools/fullcolorfilltool.h` | `toonz/sources/tnztools/fullcolorfilltool.cpp` | 全彩填充（`RasterImage`） |
| `SelectionTool`、`DragSelectionTool::DragTool`/`DeformTool`/`FourPoints`/`Rotation`/`Scale`/`MoveSelection`、`FreeDeformer` | `toonz/sources/tnztools/selectiontool.h` | `toonz/sources/tnztools/selectiontool.cpp` | 选区基类与拖拽子工具工厂（`createNewMoveSelectionTool` 等） |
| `VectorSelectionTool`、`VectorDeformTool`、`VectorRotationTool`、`VectorFreeDeformTool`、`VectorMoveSelectionTool`、`VectorScaleTool`、`VectorChangeThicknessTool` | `toonz/sources/tnztools/vectorselectiontool.h` | `toonz/sources/tnztools/vectorselectiontool.cpp` | 矢量选区与变形 |
| `RasterSelectionTool`、`RasterDeformTool`、`RasterRotationTool`、`RasterFreeDeformTool`、`RasterMoveSelectionTool`、`RasterScaleTool` | `toonz/sources/tnztools/rasterselectiontool.h` | `toonz/sources/tnztools/rasterselectiontool.cpp` | 光栅选区（ToonzRaster 与 FullColor 两实例） |
| `EditTool`、`edittoolgadgets` | `toonz/sources/tnztools/edittool.h`、`edittoolgadgets.h` | `toonz/sources/tnztools/edittool.cpp`、`edittoolgadgets.cpp` | Animate 工具与 `TStageObject` 通道/手柄 |
| `PinchTool` | `toonz/sources/include/tools/pinchtool.h` | `toonz/sources/tnztools/pinchtool.cpp` | Pinch 变形，调用 `tnzext` 的 `ToonzExt::StrokeDeformation` 与 `OverallDesigner` |
| `BenderTool`、`IronTool`、`MagnetTool`、`PumpTool`、`CutterTool`、`HookTool`、`FingerTool`、`PaintBrushTool`、`TrackerTool`、`TypeTool`、`StylePickerTool`、`RGBPickerTool`、`RulerTool`、`ShiftTraceTool`、`EditAssistantsTool` | 各自 `.cpp`（部分有 `.h`） | `toonz/sources/tnztools/` 同名 `.cpp` | 见第 2 节表格 |
| `SkeletonTool`、`SkeletonSubtools::DragTool` 家族 | `toonz/sources/tnztools/skeletontool.h`、`skeletonsubtools.h` | `toonz/sources/tnztools/skeletontool.cpp`、`skeletonsubtools.cpp` | 骨骼构建、IK、父级切换、轨道/跟踪联动 |
| `ZoomTool`、`HandTool`、`RotateTool` | `toonz/sources/tnztools/viewtools.h` | `toonz/sources/tnztools/viewtools.cpp` | 视图导航常规与临时工具（`T_Zoom`/`T_ZoomView` 等） |

### 5.5 Plastic 与 `tnzext` 协作

| 类 / 组件 | 头文件 | 实现文件 | 职责摘要 |
| --- | --- | --- | --- |
| `PlasticTool` | `toonz/sources/tnztools/plastictool.h` | `toonz/sources/tnztools/plastictool.cpp`（主逻辑与 `PlasticToolOptionsBox`） | 模式分发、属性组、`PlasticToolLocals` 辅助函数（`frame()`/`row()`/`column()`/`xshCell()`/`stageObject()`/`skeletonId()`/`sdFrame()`/`setKeyframe` 重载） |
| `PlasticTool` 四模式实现 | 同上 | `plastictool_meshedit.cpp`、`plastictool_build.cpp`、`plastictool_rigidity.cpp`、`plastictool_animate.cpp` | 网格编辑、骨骼构建、刚度绘制、动画关键帧与 `AnimateValuesUndo`/`PaintRigidityUndo`/`AddVertexUndo`/`InsertVertexUndo`/`MoveVertexUndo_Build` 等 |
| `PlasticSkeleton`、`PlasticSkeletonDeformation`、`SkVD`、`SkDKey` | `toonz/sources/include/ext/plasticskeleton.h`、`plasticskeletondeformation.h` | `toonz/sources/tnzext/plasticskeleton.cpp`、`plasticskeletondeformation.cpp` | 骨架拓扑、顶点变形参数 `ANGLE`/`DISTANCE`/`SO`、`skeletonIdsParam()`、多骨架与关键帧、`storeDeformedSkeleton()` |
| `PlasticDeformer` | `toonz/sources/include/ext/plasticdeformer.h` | `toonz/sources/tnzext/plasticdeformer.cpp` | 单个 mesh 的三阶段变形：`initialize`、`compile`、`deform`、`releaseInitializedData` |
| `PlasticDeformerStorage`、`PlasticDeformerDataGroup`、`PlasticDeformerData` | `toonz/sources/include/ext/plasticdeformerstorage.h` | `toonz/sources/tnzext/plasticdeformerstorage.cpp` | 全局缓存与失效（`process`、`processOnce`、`invalidateSkeleton`、`invalidateMeshImage`、`releaseMeshData`、`releaseSkeletonData`、`clear`） |
| `buildMesh`、`MeshBuilderOptions` | `toonz/sources/include/ext/meshbuilder.h` | `toonz/sources/tnzext/meshbuilder.cpp`、`meshutils.cpp`、`meshtexturizer.cpp`、`toonz/sources/toonz/meshifypopup.cpp` | 光栅→`TMeshImage` 构建；Meshify 弹窗负责参数交互 |
| `StrokeDeformation`、`OverallDesigner`、`StrokeParametricDeformer` 等 | `toonz/sources/include/ext/StrokeDeformation.h`、`OverallDesigner.h`、`StrokeParametricDeformer.h` | `toonz/sources/tnzext/StrokeDeformation.cpp`、`OverallDesigner.cpp`、`StrokeParametricDeformer.cpp` 等 | 矢量笔画局部变形引擎，供 `PinchTool` 等使用 |
| `TStageObject` Plastic 成员 | `toonz/sources/include/toonz/tstageobject.h` | `toonz/sources/toonzlib/tstageobject.cpp:1144-1169` | `getPlasticSkeletonDeformation()`/`setPlasticSkeletonDeformation()` 的拥有与通知 |
| `PlasticDeformerStorage` 渲染调用 | — | `toonz/sources/toonzlib/stagevisitor.cpp:1516`、`:1657`，`toonz/sources/toonzlib/plasticdeformerfx.cpp:309` | 交互绘制调用 `process(...)`，离线 FX 调用 `processOnce(...)` |

### 5.6 撤销、资源与平台适配

| 类 / 组件 | 头文件 | 实现文件 | 职责摘要 |
| --- | --- | --- | --- |
| `ToolUtils::TToolUndo`、`TRasterUndo`、`TFullColorRasterUndo`、`UndoPencil`、`UndoModifyStroke`、`UndoModifyStrokeAndPaint`、`UndoModifyListStroke`、`UndoRasterPencil`、`UndoFullColorPencil`、`UndoPath`、`UndoControlPointEditor` | `toonz/sources/include/tools/toolutils.h` | `toonz/sources/tnztools/toolutils.cpp` | 工具撤销族（`TUndo` 子类），封装 level/frame 创建回滚、`TImageCache` 键、`TTileSetCM32`/`TTileSetFullColor` 恢复、`notifyImageChanged()` 与 `updateSaveBox()` |
| `TUndo`、`TUndoManager` | `toonz/sources/include/tundo.h` | `toonz/sources/common/tcore/tundo.cpp` | 撤销基类与全局栈；`manager()->add(undo)`、`beginBlock()`/`endBlock()`、`TUndoScopedBlock` |
| `ToolCursor` 枚举、`CursorManager` | `toonz/sources/include/tools/cursors.h`、`cursormanager.h` | `toonz/sources/tnztools/cursormanager.cpp` | 光标 ID 与装饰位；`getCursorId()` 返回值需为 `ToolCursor` 常量 |
| `ScreenPicker`、`StylePicker`、`RGBPicker`、`LevelSelection`、`StrokeSelection`、`RasterSelection`、`ControlPointSelection`、`HookSelection`、`ImageGrouping`、`Track` 等 | `toonz/sources/include/tools/` 与 `toonz/sources/tnztools/` | 对应 `.cpp` | 工具共用的选择/拾取/图像分组辅助 |
| `tnztools.qrc` | `toonz/sources/tnztools/tnztools.qrc` | 由 `qt5_add_resources` 编译 | 工具光标/图标资源 |
| `mousedragfilter` | `toonz/sources/mousedragfilter/mousedragfilter.h` | `toonz/sources/mousedragfilter/mousedragfilter.mm` | Apple 平台 NSEvent 判断与 `CGEventPost` 左键补发 |

## 6. 二次开发指南与扩展点

### 6.1 从零开发并注册一个自定义 `TTool`

以新增一个只作用于 Vector 关卡（且可在空格自动建帧）的 `MyBrushTool` 为例，最小接入步骤如下：

1. **增加命令 ID**：在 `toonz/sources/include/tools/toolcommandids.h` 增加：
   ```cpp
   #define T_MyBrush "T_MyBrush"
   ```
2. **声明工具类**：在 `toonz/sources/tnztools/MyBrushTool.h` 编写：
   ```cpp
   #pragma once
   #include "tools/tool.h"
   #include "tools/toolutils.h"
   #include "tproperty.h"

   class MyBrushTool final : public TTool {
     Q_DECLARE_TR_FUNCTIONS(MyBrushTool)
   public:
     MyBrushTool();
     ToolType getToolType() const override { return TTool::LevelWriteTool; }
     unsigned int getToolHints() const override;
     ToolOptionsBox *createOptionsBox() override;
     void updateTranslation() override;
     void onActivate() override;
     void onDeactivate() override;
     void onImageChanged() override;
     bool preLeftButtonDown() override;
     void leftButtonDown(const TPointD &pos, const TMouseEvent &e) override;
     void leftButtonDrag(const TPointD &pos, const TMouseEvent &e) override;
     void leftButtonUp(const TPointD &pos, const TMouseEvent &e) override;
     void draw() override;
     TPropertyGroup *getProperties(int idx) override;
     bool onPropertyChanged(std::string propertyName) override;
     int getCursorId() const override { return ToolCursor::PenCursor; }

   private:
     TPropertyGroup m_prop;
     TDoubleProperty m_size;
     TBoolProperty m_pressure;
     TEnumProperty m_mode;
   };
   ```
   `getToolType()` 必须是 `TTool` 的纯虚函数实现；其余虚函数按需覆写。注意 `TTool` 析构函数为虚函数，`m_viewer`/`m_matrix`/`m_enabled`/`m_active`/`m_picking` 等成员受保护，可直接访问。
3. **实现构造与静态注册**：在 `toonz/sources/tnztools/MyBrushTool.cpp` 中：
   ```cpp
   #include "MyBrushTool.h"
   #include "tools/cursors.h"
   #include "tools/toolhandle.h"
   #include "tools/tooloptions.h"
   #include "tenv.h"
   #include "tvectorimage.h"

   TEnv::DoubleVar MyBrushSize("MyBrushSize", 5.0);
   TEnv::IntVar    MyBrushPressure("MyBrushPressure", 1);

   MyBrushTool::MyBrushTool()
       : TTool(T_MyBrush)
       , m_size("Size", 1.0, 100.0, 5.0)
       , m_pressure("Pressure", true)
       , m_mode("Mode") {
     bind(TTool::VectorImage | TTool::EmptyTarget);   // 目标类型 + 空格可用
     m_mode.addValue(L"Draw");
     m_mode.addValue(L"Erase");
     m_mode.setId("MyBrushMode");
     m_prop.bind(m_size);
     m_prop.bind(m_pressure);
     m_prop.bind(m_mode);
   }

   // 全局静态实例：在动态初始化阶段构造 → 调用 TTool 构造与 bind() 自动注册
   MyBrushTool myBrushTool;
   ```
   `TTool::bind(const std::string &name, int targetType)`（`tool.cpp:242`）内部完成：`m_targetType = targetType`；首次出现的名字向 `toolTable()` 的所有内置目标位（`EmptyTarget`、`ToonzImage`、`VectorImage`、`RasterImage`、`MeshImage`、`MetaImage`）插入 `DummyTool` 占位；随后为本工具覆盖的目标位插入 `this`；同时通过 `CommandManager::instance()->setHandler(name, new CommandHandlerHelper<ToolSelector>(...))` 把 `T_MyBrush` 变成可被菜单/工具栏/快捷键触发的命令。若同名工具有多种目标实现（如 `T_Brush` 对应 `ToonzVectorBrushTool`/`ToonzRasterBrushTool`/`FullColorBrushTool`），各自用不同 `targetType` 调用 `bind` 即可；`TTool::getTool(name, targetType)` 在 `equal_range(name, targetType)` 候选里优先选与 `Preferences::instance()->getDefLevelType()` 默认目标兼容者，否则选 `targetType` 掩码最大者。
4. **接入构建**：在 `toonz/sources/tnztools/CMakeLists.txt` 中把 `MyBrushTool.h` 加入 `HEADERS`（若含 `Q_OBJECT` 则加入 `MOC_HEADERS` 以触发 `qt5_wrap_cpp`），把 `MyBrushTool.cpp` 加入 `SOURCES`。若类需要被其它库直接引用，可给类加 `DVAPI`；仅通过 `TTool::getTool()` 使用则无需导出类本身。
5. **接入菜单、工具栏、快捷键**：
   - `toonz/sources/toonz/mainwindow.cpp` 的 `MainWindow::defineActions()` 中增加：
     ```cpp
     createToolAction(T_MyBrush, "mybrush", QT_TR_NOOP("My Brush Tool"), "K");
     ```
     `MainWindow::createToolAction(id, iconName, name, defaultShortcut)`（`mainwindow.cpp:2198`）会 `createQIcon(iconName)`、创建可选中 `DVAction`、加入 `m_toolsActionGroup`，并 `CommandManager::instance()->define(id, ToolCommandType, defaultShortcut.toStdString(), action, iconName)`。由于 `TTool::bind()` 已为同一 `id` 注册了 `ToolSelector` 处理器，快捷键 `K` 触发时会走 `TTool::Application::getCurrentTool()->setTool("T_MyBrush")`。
   - `toonz/sources/toonz/menubar.cpp` 中通过 `addMenuItem(toolsMenu, T_MyBrush)`（或 `moreToolsMenu`）加入工具菜单；
   - `toonz/sources/toonz/toolbar.cpp` 的 `buttonLayout[]` 增加 `{T_MyBrush, false, 0}`（`collapsible` 控制是否折叠到 “更多工具”）；图标放到主题资源或 `toonz/sources/tnztools/tnztools.qrc` 并更新资源路径。
6. **处理工具切换生命周期**：`ToolHandle::setTool(name)`（`toolhandle.cpp:37`）会查询 `TTool::getTool`，对旧工具 `onDeactivate()`，新工具 `onActivate()` 后 `emit toolSwitched()`；`onActivate()/onDeactivate()` 是清理持久状态的正确位置。`onImageChanged()` 在帧/关卡/图像类型改变时由 `ToolHandle::onImageChanged()` 触发，适合重置笔划缓存；`mouseMove()`、`onEnter()/onLeave()` 由 `SceneViewer` 在悬停/进出视图时调用。

每次落笔前应像内置画笔一样调用 `touchImage()`（自动建帧/建 level 并记录 `TTool::m_isFrameCreated`/`m_isLevelCreated`/`m_cellsData`），绘制 `m_matrix` 下的预览，修改完成后调用 `notifyImageChanged()` 与 `invalidate()`；所有鼠标事件接收到的 `pos` 已是工具局部坐标（`SceneViewer` 已乘 `tool->getMatrix().inv()` 并按 `LevelTool` 除过 `m_dpiScale`）。

### 6.2 声明工具属性并在 ToolOptionBar 自动呈现

1. **绑定属性组**：`TTool::getProperties(int idx)` 返回 `TPropertyGroup *`；`GenericToolOptionsBox` 通过 `ToolOptionControlBuilder builder(this, tool, pltHandle, toolHandle); tool->getProperties(0)->accept(builder);`（`tooloptions.cpp:351-364`）把 0 号组的每个属性 `visit` 成对应控件。因此最简单的方式是把主属性都 `bind` 进 `m_prop[0]`（或唯一的 `m_prop`），覆盖 `getProperties(int idx) { return &m_prop; }` 即可自动显示。
   - `TDoubleProperty`（`TRangeProperty<double>`）构造：`TDoubleProperty("Size", min, max, value, isMaxRangeLimited)`；可 `setNonLinearSlider()`、`setSpinner()`。
   - `TIntProperty` 同理；`TDoublePairProperty`/`TIntPairProperty` 用于“最小/最大”双值，配 `ToolOptionPairSlider`/`ToolOptionIntPairSlider`。
   - `TBoolProperty("Pressure", true)`、`TStringProperty("Name", L"")`、`TEnumProperty("Mode")` + `addValue(...)`/`addValueWithUIName(...)` + `setIndex/getIndex`。
   - `m_prop.bind(m_size)` 仅为非拥有绑定；若属性是 `new` 出来的则用 `m_prop.add(p)` 转移所有权。
2. **响应属性变更与持久化**：控件修改值后调用 `ToolOptionControl::notifyTool(addToUndo)` → `m_tool->onPropertyChanged(propertyName, addToUndo)`；`TTool` 的默认实现转发到 `onPropertyChanged(std::string)`。在 `onPropertyChanged` 中同步内部缓存与 `TEnv` 全局配置变量（工具源文件顶部常见的 `TEnv::DoubleVar V_BrushAccuracy("InknpaintBrushAccuracy", 100);` 模式），并对跨属性联动（如开启 AutoFill 时自动开启 AutoClose/AutoGroup）调用 `m_propertyUpdating` 防止递归、需要刷新 UI 时调用 `getApplication()->getCurrentTool()->notifyToolChanged()` 触发 `ToolOptionsBox::updateStatus()`：
   ```cpp
   bool MyBrushTool::onPropertyChanged(std::string propertyName) {
     if (propertyName == m_size.getName()) {
       MyBrushSize = m_size.getValue();
     } else if (propertyName == m_pressure.getName()) {
       MyBrushPressure = m_pressure.getValue() ? 1 : 0;
     }
     TTool::getApplication()->getCurrentTool()->notifyToolChanged();
     return true;
   }
   ```
   `TEnv` 变量在首次读取时从 `TEnv` 配置恢复默认值，工具构造函数应使用已保存的值初始化属性（例如 `m_size.setValue(MyBrushSize)`），并在 `onPropertyChanged` 回写，实现跨会话持久化。`TPropertyGroup::loadData(TIStream&)`/`saveData(TOStream&)` 另提供基于 TIStream 的序列化能力（用于文档/预设级保存）。
3. **多属性组与自定义选项框**：`TOOL_OPTIONS` 体系里 0 号属性组会自动显示，其余组需自定义 `ToolOptionsBox`。参考两条现有路径：
   - 多组自动生成：`ToonzVectorBrushTool` 的 `m_prop[0]`（厚度、精度、平滑、绘制顺序、压力、预设等）与 `m_prop[1]`（cap/join/miter 描边样式）；`PlasticTool` 的 `m_propGroup[MODES_COUNT]` 作为全局组，`m_propGroup[RIGIDITY_IDX]`/`[BUILD_IDX]`/`[ANIMATE_IDX]` 由 `PlasticToolOptionsBox` 分别构造 `GenericToolOptionsBox(0, tool, pltHandle, m, toolHandle, false)` 并叠加自定义控件。
   - 专用面板：`ToolOptions::onToolSwitched()` 会对已知工具名构造 `BrushToolOptionsBox`、`FillToolOptionsBox`、`EraserToolOptionsBox`、`SelectionToolOptionsBox`、`ArrowToolOptionsBox`、`RulerToolOptionsBox` 等；新工具可通过覆写 `TTool::createOptionsBox()` 返回自定义 `ToolOptionsBox` 子类（`BrushToolOptionsBox` 就是通过 `ToonzVectorBrushTool::createOptionsBox()` 返回的）。若属性在运行期频繁变化且面板需要刷新，在 `onPropertyChanged` 中 `m_property` 的 `notifyListeners()` 或 `ToolHandle::notifyToolOptionsBoxChanged()` 会驱动 `ToolOptions::onToolOptionsBoxChanged()` 重建面板。
4. **翻译**：`TProperty::setQStringName`/`TPropertyGroup::updateTranslation()` 用于把属性名本地化；工具覆写 `updateTranslation()`（如 `m_size.setQStringName(tr("Size"))`）并在 QApplication 建立后由 `TTool::updateToolsPropertiesTranslation()` 统一调用（`tool.cpp:613`）。

### 6.3 接入 `TUndo` 撤销重做体系与快捷键/光标体系

1. **编写 `ToolUtils::TToolUndo` 子类**（矢量类操作推荐）：
   ```cpp
   class MyBrushUndo final : public ToolUtils::TToolUndo {
     TStroke *m_stroke;
     std::vector<TFilledRegionInf> *m_fillInfo;
   public:
     MyBrushUndo(TStroke *stroke, std::vector<TFilledRegionInf> *fillInfo,
                 TXshSimpleLevel *level, const TFrameId &fid,
                 bool createdFrame, bool createdLevel)
         : TToolUndo(level, fid, createdFrame, createdLevel)
         , m_stroke(stroke), m_fillInfo(fillInfo) {}
     int getSize() const override { return sizeof(*this) + 512; }
     QString getToolName() override { return QString("My Brush Tool"); }
     int getHistoryType() override { return HistoryType::BrushTool; }
     void undo() const override {
       TVectorImageP vi = m_level->getFrame(m_frameId, true);
       if (!vi) return;
       int idx = indexOfStrokeContaining(vi.getPointer(), m_stroke); // 自实现
       if (idx >= 0) vi->deleteStroke(idx);
       removeLevelAndFrameIfNeeded();   // 若本笔创建了 frame/level，则回滚 sheet 与 level
       m_level->setDirtyFlag(true);
       notifyImageChanged();            // 失效图标/自动闭合缓存并通知当前工具
     }
     void redo() const override {
       TVectorImageP vi = m_level->getFrame(m_frameId, true);
       if (!vi) return;
       insertLevelAndFrameIfNeeded();   // 恢复 frame/level/cellsData
       m_level->getFrame(m_frameId, true)->addStroke(new TStroke(*m_stroke), false);
       m_level->setDirtyFlag(true);
       notifyImageChanged();
     }
   };
   ```
   要点：
   - `TToolUndo` 构造函数签名见 `include/tools/toolutils.h:180`：`(TXshSimpleLevel *level, const TFrameId &frameId, bool createdFrame=false, bool createdLevel=false, const TPaletteP &oldPalette=0, bool renumberedLevel=TTool::m_isLevelRenumbererd)`；构造时会抓取当前 `row/col/isEditingLevel/m_cellsData/m_oldFids/m_newFids`，因此**必须在调用 `touchImage()` 之后、且在当前帧/列上下文未改变前**创建并提交撤销对象。
   - `TToolUndo::onAdd()` 会清空 `TTool::m_isLevelCreated`、`m_isFrameCreated`、`m_isLevelRenumbererd`；若忘记把工具创建的帧交给 `touchImage()` 记录，撤销将无法正确恢复 sheet。
   - 光栅类操作继承 `ToolUtils::TRasterUndo`（`TTileSetCM32*` + `createdFrame/createdLevel/oldPalette/updateSaveBox`）或 `TFullColorRasterUndo`（`TTileSetFullColor*`），并配合 `TTileSaverCM32`/`TTileSaverFullColor` 在绘制阶段累积脏 tile；撤销基类会在 `undo()` 中调用 `ToolUtils::updateSaveBox(m_level, m_frameId)`。
   - 成组撤销：使用 `TUndoManager::manager()->beginBlock()`/`endBlock()` 或 RAII `TUndoScopedBlock`；所有修改完成后 `TUndoManager::manager()->add(undo)`，并在需要时调用 `notifyImageChanged()`（或带 `fid, sl` 的重载，通知指定帧）。
   - `getHistoryType()` 返回值来自 `toonz/sources/include/historytypes.h`（如 `HistoryType::BrushTool`、`HistoryType::GeometricTool`、`HistoryType::ControlPointEditorTool`），用于 History 面板图标与分类。

2. **光标体系**：工具覆写 `int getCursorId() const`，返回 `toonz/sources/include/tools/cursors.h` 的 `ToolCursor` 枚举值（如 `PenCursor`、`EraserCursor`、`FillCursor`、`PinchCursor`、`SplineEditorCursor`、`ForbiddenCursor`）；可叠加 `Ex_Negate`、`Ex_FreeHand`、`Ex_PolyLine`、`Ex_Rectangle`、`Ex_Area` 等装饰位，由 `CursorManager`（`tnztools/cursormanager.cpp`）按当前 `ToolCursor` ID 与上下文组装光标。工具被选中或属性变化后 `SceneViewer::onToolChanged()` 会调用 `setToolCursor(this, tool->getCursorId())`；自定义光标变化（不在 ToolOptionBar 内的状态切换）可调用 `getApplication()->getCurrentTool()->notifyToolCursorTypeChanged()` 触发刷新。`ToolOptionsBox` 中快捷键修改属性时也会发出 `ToolHandle::toolCursorTypeChanged()` 同步光标。

3. **快捷键与 `CommandManager` 绑定**：
   - 工具级快捷键由 `MainWindow::createToolAction()` 中的 `CommandManager::instance()->define(id, ToolCommandType, defaultShortcut.toStdString(), action, iconName)` 声明，默认快捷键字符串形如 `"K"`、`"Shift+I"`、`"Ctrl+Shift+L"`；用户可在 Preferences 中重绑定，`CommandManager` 统一解析。
   - `TTool::bind()` 已自动为工具名注册处理器；自定义工具无需再调用 `setHandler`，但若希望除工具命令外再挂自定义 QAction，可在 `mainwindow.cpp` 用 `createAction(MI_MyCommand, QT_TR_NOOP("My Command"), "K", ToolCommandType, "icon")` 或 `CommandManager::instance()->define(...)`。
   - 视图导航临时工具（`T_ZoomView`/`T_RotateView`/`T_HandView`）通过 `ToolHandle::storeTool()`/`restoreTool()`（`toolhandle.cpp:73-93`）在按键期间临时切换并在持久时间超过 `Preferences::instance()->getTempToolSwitchTimer()` 时恢复原工具；`ToolHandle::setPseudoTool()`/`unsetPseudoTool()` 用于不列入工具栏的伪工具（如 `ShiftTraceTool`、`CameraTestTool`）。若自定义工具属于“按住某键临时激活”的类型，可复用同样模式：在 `MainWindow` 定义工具之外的 `ToolCommandType` 命令并调用 `ToolHandle::setPseudoTool(...)`。
   - `TTool::isEventAcceptable(QEvent*)` 可在 `SceneViewer::event()` 阶段截获按键（`SelectionTool` 与 `ControlPointEditorTool` 用其处理方向键/编辑键）；`keyDown(QKeyEvent*)` 在工具激活时接收按键。

4. **其它扩展点与注意事项**：
   - `TTool::getToolHints()` 默认返回 `HintAssistants | HintAssistantsGuidelines | HintReplicators`，`SceneViewer::drawOverlay()` 会据此调用 `TAssistant::scanAssistants()` / `TReplicator::scanReplicators()` 绘制叠加层；不需要辅助线叠绘的工具应像画笔工具那样屏蔽 `HintAssistantsAll`/按属性动态设置 `HintReplicators*`（见 `toonzvectorbrushtool.cpp:829`、`toonzrasterbrushtool.cpp:819`、`fullcolorbrushtool.cpp:184`）。
   - `getToolType()` 与 `bind()` 的 `targetType` 共同决定 `TTool::updateEnabled()` 的可用性检查：包括禁止播放中、列锁定/隐藏、音频/注释列、LevelStrip 下 ColumnTool 禁用、Mesh 变形父列（父列类型为 `MESH_XSHLEVEL` 且句柄非 `'H'`）对非 `T_Selection` 工具禁用、只读帧/不可写关卡禁用等；需要更细粒度可用性时覆写 `updateEnabled(int rowIndex, int columnIndex)` 或 `disableString()`/`QString updateEnabled()` 返回自定义原因。
   - 若工具需要 `TProperty::Listener` 或自定义 `ToolOptionsBox`，注意 Qt 信号槽与属性监听器的生命周期：`ToolOptionControl` 构造时 `addListener`，析构中 `removeListener`（如 `ToolOptionCheckbox::~ToolOptionCheckbox()`），自定义控件也应保持对称。
   - 线程与锁：`TInputManager`/`ToolOptions` 都在 GUI 线程运行；修改 `TVectorImage` 时内置矢量画笔使用 `QMutexLocker lock(vi->getMutex())`（见 `addStroke()`、`inputSetBusy()`），自定义工具在改写 `TVectorImage` 时也应遵循同样的加锁约定。
   - 测试/独立运行：由于 `tnztools` 不依赖 `toonz` 可执行程序，可以用一个继承 `TApplication` 的最小桩对象（返回自建的 `TFrameHandle`、`TXsheetHandle`、`TXshLevelHandle`、`ToolHandle` 等）调用 `TTool::setApplication(&stub)`，再实现一个 `TToolViewer` 桩（重写 `getPixelSize()`、`worldToPos()`、`GLInvalidateRect()` 等纯虚函数），即可在不启动 `MainWindow`/`SceneViewer` 的情况下驱动任意 `TTool` 的 `leftButtonDown/Drag/Up` 与 `draw()` 路径，验证新建工具与撤销逻辑。
