# 02 - 场景与动画核心引擎 (toonzlib)

## 1. 子系统定位与职责边界

### 1.1 在 OpenToonz 整体架构中的位置

`toonzlib` 是 OpenToonz 的**场景领域模型与动画核心库**。它位于底层基础设施与上层应用之间，承担“承上启下”的职责：

- **向下依赖**：`tnzcore`（引用计数、持久化/XML 流、文件路径、撤销栈、图像缓存、调色板与颜色样式、基础几何与光栅）、`tnzbase`（`TDoubleParam` 参数系统、`TFx`/`TRasterFx` 渲染特效框架、`TRenderSettings`、`TFxSet` 等）、`tnzext`（Plastic 骨架变形、网格/纹理存储等扩展算法），以及 Qt5 Core/Gui/OpenGL/Script/Multimedia 和 OpenGL/GLUT/GLEW。
- **向上提供**：`toonz` 主程序（OpenToonz GUI）、`tcomposer`（命令行影片渲染）、`tconverter`（命令行格式转换）等可执行程序共享的场景模型、摄影表模型、舞台对象系统、舞台合成/预览遍历器、列 FX 绑定、场景资源管理、状态 Handle 体系与脚本绑定。

核心领域对象均定义在 `toonz/sources/include/toonz/`，主要实现位于 `toonz/sources/toonzlib/`；`toonzlib` 作为 CMake 的 `SHARED` 库目标构建，定义 `TOONZLIB_EXPORTS` 导出宏，并通过 `qt5_wrap_cpp` 为包含 `Q_OBJECT` 的 Headers 生成 MOC。

### 1.2 构建依赖与库关系

`toonz/sources/toonzlib/CMakeLists.txt` 中实际声明的关系如下：

```mermaid
flowchart BT
  TNZCORE["tnzcore (核心基础库)"]
  TNZBASE["tnzbase (FX 与参数框架)"]
  TNZEXT["tnzext (Plastic 与扩展算法)"]
  QT["Qt5 Core Gui OpenGL Script Multimedia"]
  GL["OpenGL GLUT GLEW"]
  MYPAINT["mypaint 可选库"]
  TOONZLIB["toonzlib (场景与动画核心库)"]
  STDFX["tnzstdfx (标准特效库)"]
  COLORFX["colorfx (颜色函数库)"]
  SOUND["sound (音频 IO 库)"]
  IMAGE["image (图像读写库)"]
  TOONZQT["toonzqt (Qt UI 组件库)"]
  TOONZ["OpenToonz (主程序)"]
  TCOMPOSER["tcomposer (命令行渲染器)"]
  TCONVERTER["tconverter (命令行转换器)"]

  TOONZLIB --> TNZCORE
  TOONZLIB --> TNZBASE
  TOONZLIB --> TNZEXT
  TOONZLIB --> QT
  TOONZLIB --> GL
  TOONZLIB --> MYPAINT

  STDFX --> TOONZLIB
  SOUND --> TOONZLIB
  COLORFX --> TNZCORE
  COLORFX --> TNZBASE

  TOONZ --> TOONZLIB
  TOONZ --> STDFX
  TOONZ --> COLORFX
  TOONZ --> SOUND
  TOONZ --> IMAGE
  TOONZ --> TOONZQT

  TCOMPOSER --> TOONZLIB
  TCOMPOSER --> STDFX
  TCOMPOSER --> COLORFX
  TCOMPOSER --> SOUND
  TCOMPOSER --> IMAGE
  TCOMPOSER --> TOONZQT

  TCONVERTER --> TOONZLIB
  TCONVERTER --> IMAGE
```

需要特别澄清依赖方向：

| 库 | 与 `toonzlib` 的关系 | 主要提供的符号/能力 | 说明 |
|---|---|---|---|
| `tnzcore` | 直接链接 | `TSmartObject`/`TSmartPointerT`、`TPersist`、`TIStream`/`TOStream`、`TFilePath`、`TImageCache`、`TPalette`、`TColorStyle`、`TUndo`/`TUndoManager`、`TAffine`/`TRaster`、`TSoundTrack` | `toonzlib` 的序列化、引用计数、Undo 管理、图像缓存全部建立在其上 |
| `tnzbase` | 直接链接 | `TDoubleParam`/`TDoubleKeyframe`/`TParamObserver`、`TFx`/`TRasterFx`/`TRenderSettings`、`TFxPort`、`TZeraryFx` | `TStageObject` 的动画通道与 `FxDag`/`TColumnFx` 的特效框架依赖它 |
| `tnzext` | 直接链接 | `PlasticSkeleton`、`PlasticSkeletonDeformation`、`PlasticDeformerStorage`、`TTexturesStorage`、`PlasticVisualSettings` | 形变渲染与纹理存储位于 `toonz/sources/include/ext/` 与 `tnzext` |
| `colorfx` | **不在** `toonzlib` 的 `target_link_libraries` 中 | 颜色函数库 | 由 `toonz`/`tcomposer` 等上层链接 |
| `tnzstdfx` | **不在** `toonzlib` 的 `target_link_libraries` 中 | 标准 FX 实现库 | 由 `toonz`/`tcomposer` 链接；`toonzlib` 只依赖 `TFx` 接口与插件/声明机制 |
| `sound` | **不在** `toonzlib` 的 `target_link_libraries` 中；`sound` 的 CMake 反而依赖 `toonzlib` | 音频流读写（wav/aiff/ffmpeg/raw） | `toonzlib` 只使用 `tnzcore` 的 `TSoundTrack`、`TSoundOutputDevice` 接口；音频 IO 由上层链接 `sound` |
| `image` | 由上层链接 | 图像文件读写 | `toonzlib` 通过 `TLevelReader`/`TLevelWriter`/`ImageLoader` 间接使用 |
| `toonzqt` | 由上层链接 | Qt 自定义控件 | `toonzlib` 不依赖具体 UI 控件，只提供 Handle 与 `PaletteController` 等状态对象 |

`CMakeLists.txt` 中的实际链接语句（Unix-like 分支）为：

```cmake
_find_toonz_library(EXTRA_LIBS "tnzcore;tnzbase;tnzext")
target_link_libraries(toonzlib
    Qt5::Core Qt5::Gui Qt5::OpenGL Qt5::Script Qt5::Multimedia
    ${GLUT_LIB} ${GL_LIB} ${GLEW_LIB}
    ${EXTRA_LIBS} ${MYPAINT_LIB_LDFLAGS})
```

因此，二次开发中如果在 `toonzlib` 内新增代码并直接调用 `tnzstdfx`/`colorfx`/`sound` 的类，需要修改 `toonz/sources/toonzlib/CMakeLists.txt` 的链接配置，否则会出现未解析符号；更常见且推荐的做法是只依赖接口，把具体 FX/音频实现保留在上层。

### 1.3 职责边界

| 层/库 | 负责内容 | 不负责内容 |
|---|---|---|
| `tnzcore` | 几何、光栅、`TFilePath`、XML 持久化框架 `TIStream`/`TOStream`/`TPersist`、`TImageCache`、`TPalette`/`TColorStyle`、`TUndo`/`TUndoManager`、`TSoundTrack` | 场景语义、摄影表/关卡/舞台对象语义 |
| `tnzbase` | 参数动画曲线 `TDoubleParam`、FX 图节点 `TFx`/`TRasterFx`/`TRenderSettings`、`TFxPort` | 场景对象、资源管理、列/列 FX 绑定 |
| `tnzext` | Plastic 骨架变形求解、网格变形、纹理缓存、扩展渲染算法 | 场景/摄影表模型 |
| `toonzlib` | `ToonzScene`/`TProject`/`TProjectManager`/`TSceneProperties`、`TLevelSet`、`TXsheet`/`TXshColumn`/`TXshCell`/`TXshLevel` 及全部列/关卡子类、`TStageObjectTree`/`TStageObject`/`TStageObjectId`/`TStageObjectSpline`/`TCamera`/`HookSet`、`FxDag`/`TColumnFx`、`Stage::Visitor`/`StageBuilder`/`Stage::Player`/`Stage::RasterPainter`/`Stage::OpenGlPainter`/`Stage::Picker`、`SceneResources`、全部 Handle（`TSceneHandle`/`TXsheetHandle`/`TXshLevelHandle`/`TObjectHandle`/`TFrameHandle`/`TPaletteHandle`/`TFxHandle`/`TOnionSkinMaskHandle`/`TColumnHandle`）、`ImageManager`/`ImageLoader`、清理/向量化参数与脚本绑定 | Qt Widgets 界面、主窗口、对话框、`TApp` 单例、具体命令菜单、图标生成线程调度、具体图像格式读写实现、标准 FX 插件实现 |
| `toonz` 主程序/UI | `TApp`、`SceneViewer`、`XsheetViewer`、图标生成、菜单与对话框、把 Handle 信号连接到具体 Widget 的刷新 | 场景模型与动画求解本体 |

---

## 2. 目录与核心模块地图

> 说明：本仓库中并不存在 `TXshFolderColumn`、`TXshPegbarColumn` 这两个类，也不存在 `TXshMeshLevel`。实际实现中：
> - “列”的层次与父子关系由 `TStageObjectId::ColumnId`/`PegbarId` 与 `TStageObject` 的父子树表达，没有独立的 Pegbar Column 类型；
> - 网格关卡通过 `TXshSimpleLevel` 的 `MESH_XSHLEVEL` 类型表达，列类型为 `TXshMeshColumn`，而不是独立关卡类；
> - `Stage::VectorPainter` 同样不存在：矢量绘制路径在 `Stage::RasterPainter::onVectorImage` 与 `Stage::OpenGlPainter::onVectorImage` 中完成；
> - `StageBuilder` 与 `PlayerSet` 定义在 `toonz/sources/toonzlib/stage.cpp` 内部，不出现在公共头文件中。

### 2.1 场景与工程管理

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| 场景根 | `ToonzScene` | `toonz/sources/include/toonz/toonzscene.h`、`toonz/sources/toonzlib/toonzscene.cpp` | 持有 `ChildStack`、`TSceneProperties`、`TLevelSet`、`std::shared_ptr<TProject>`、`TContentHistory`；负责 `.tnz` 加载/保存、资源加载、关卡创建/加载、编码路径转换、帧渲染 |
| 子摄影表栈 | `ChildStack`、`AncestorNode` | `toonz/sources/include/toonz/childstack.h`、`toonz/sources/toonzlib/childstack.cpp` | 维护当前 `TXsheet` 与递归进入子摄影表时的栈；提供 `openChild`/`closeChild`/`createChild`/`getAncestor`/`getAncestorAffine` |
| 关卡集合 | `TLevelSet` | `toonz/sources/include/toonz/levelset.h`、`toonz/sources/toonzlib/levelset.cpp` | 场景 Cast 容器；按名字索引关卡、维护关卡目录树、序列化 `<levels>`/`<folder>`、子集保存 `setSaveSet` |
| 工程 | `TProject` | `toonz/sources/include/toonz/tproject.h`、`toonz/sources/toonzlib/tproject.cpp` | 工程目录映射（`+inputs`/`+drawings`/`+scenes`/`+extras`/`+outputs`/`+palettes`/`+scripts`）、`$project` 解码、工程 XML 保存/加载、`scenes.xml` 生成 |
| 工程管理 | `TProjectManager` | `toonz/sources/include/toonz/tproject.h`、`toonz/sources/toonzlib/tproject.cpp` | 单例；工程根列表、当前工程缓存、`loadSceneProject` 向上查找 `scenes.xml`、`initializeScene`、`createStandardProject`/Sandbox、监听器 `Listener` |
| 场景属性 | `TSceneProperties` | `toonz/sources/include/toonz/sceneproperties.h`、`toonz/sources/toonzlib/sceneproperties.cpp` | 背景色、参考线、相机集合（I/O 中转）、输出/预览属性、清理/扫描/向量化/采集参数、Cell Mark 与颜色滤镜、笔记颜色 |
| 输出属性 | `TOutputProperties` | `toonz/sources/include/toutputproperties.h`、`toonz/sources/toonzlib/outputproperties.cpp` | 输出路径、帧范围/帧率、`TRenderSettings`、格式属性表、多媒体渲染模式、分块/线程配置、`BoardSettings` |
| 场景资源 | `SceneResources`、`SceneResource`、`SceneLevel`、`ScenePalette`、`SceneSound`、`ResourceImporter`、`ResourceCollector`、`ResourceImportStrategy`、`ResourceProcessor` | `toonz/sources/include/toonz/sceneresources.h`、`toonz/sources/toonzlib/sceneresources.cpp` | 追踪关卡/调色板/声音资源的旧路径与目标路径；保存、路径更新与回滚；保存前脏资源列表；重命名/导入/收集网络路径资源 |
| 路径属性 | `FilePathProperties` | `toonz/sources/include/toonz/filepathproperties.h`、`toonz/sources/toonzlib/filepathproperties.cpp` | 控制 `TFilePath` 序列号后缀格式（是否 standard、后缀字母数、是否允许无分隔符等） |
| 程序目录 | `ToonzFolder` 命名空间、`FolderListenerManager` | `toonz/sources/include/toonz/toonzfolders.h`、`toonz/sources/toonzlib/toonzfolders.cpp` | 模块/房间/配置/缓存/项目目录定位及目录变更监听 |

### 2.2 摄影表与单元格

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| 摄影表 | `TXsheet` | `toonz/sources/include/toonz/txsheet.h`、`toonz/sources/toonzlib/txsheet.cpp` | 列集合、帧数、单元格访问与编辑、列增删移动、子摄影表循环引用检查、舞台对象树、FxDag、声音混合、列折叠、笔记、导航标签、XML 读写 |
| 列基类/工厂 | `TXshColumn` | `toonz/sources/include/toonz/txshcolumn.h`、`toonz/sources/toonzlib/txshcolumn.cpp` | 列状态位（可见/锁/遮罩/透明度/颜色滤镜）、`ColumnType`、`createEmpty` 工厂、`toColumnType`、克隆、`getFx`/`getCellColumn` 等类型向下转换 |
| 单元格列基类 | `TXshCellColumn` | `toonz/sources/include/toonz/txshcolumn.h`、`toonz/sources/toonzlib/txshcolumn.cpp` | 持有 `std::vector<TXshCell> m_cells` 与 `m_first`；`getCell`/`setCell`/`setCells`/`insertEmptyCells`/`removeCells`/`clearCells`/`getRange`/`getMaxFrame`/`getLevelRange`；Cell Mark 序列化 |
| 单元格 | `TXshCell` | `toonz/sources/include/toonz/txshcell.h`、`toonz/sources/toonzlib/txshcell.cpp` | `TXshLevelP m_level` + `TFrameId m_frameId`；`getImage`、`getSimpleLevel`、`getChildLevel`、`getPalette` 等 |
| 普通关卡列 | `TXshLevelColumn` | `toonz/sources/include/toonz/txshlevelcolumn.h`、`toonz/sources/toonzlib/txshlevelcolumn.cpp` | 持有 `TLevelColumnFx* m_fx`；`canSetCell`、`loadData`/`saveData`、`setNumbers`；FX 节点为 `TLevelColumnFx` |
| 声音列 | `TXshSoundColumn` | `toonz/sources/include/toonz/txshsoundcolumn.h`、`toonz/sources/toonzlib/txshsoundcolumn.cpp` | 继承 `QObject` 与 `TXshCellColumn`；`ColumnLevel` 列表、音量、播放/暂停/scrub、`mixingTogether`、帧率更新 |
| 声音文本列 | `TXshSoundTextColumn` | `toonz/sources/include/toonz/txshsoundtextcolumn.h`、`toonz/sources/toonzlib/txshsoundtextcolumn.cpp` | 管理声音文本单元格，创建 `TXshSoundTextLevel` |
| 调色板列 | `TXshPaletteColumn` | `toonz/sources/include/toonz/txshpalettecolumn.h`、`toonz/sources/toonzlib/txshpalettecolumn.cpp` | 持有 `TPaletteColumnFx* m_fx`，承载外部调色板关卡；不直接接入 Xsheet 根 FX |
| Zerary FX 列 | `TXshZeraryFxColumn` | `toonz/sources/include/toonz/txshzeraryfxcolumn.h`、`toonz/sources/toonzlib/txshzeraryfxcolumn.cpp` | 持有 `TZeraryColumnFx* m_zeraryColumnFx` 与 `TXshZeraryFxLevel*`；`setCell`/`setCells` 生成/约束 zerary 关卡 |
| 网格列 | `TXshMeshColumn` | `toonz/sources/include/toonz/txshmeshcolumn.h`、`toonz/sources/toonzlib/txshmeshcolumn.cpp` | `eMeshType` 列；`canSetCell` 只接受 `MESH_XSHLEVEL` 的简单关卡；支持 `<cells>` 序列化 |
| 列折叠 | `ColumnFan` | `toonz/sources/include/toonz/columnfan.h`、`toonz/sources/toonzlib/columnfan.cpp` | 每个方向一份；列视觉索引与折叠状态，`activate`/`deactivate`/`isActive`，序列化 `columnFan` |
| 笔记/导航 | `TXshNoteSet`、`NavigationTags` | `toonz/sources/include/toonz/txshnoteset.h`、`toonz/sources/toonzlib/txshnoteset.cpp`、`toonz/sources/include/toonz/navigationtags.h`、`toonz/sources/toonzlib/navigationtags.cpp` | 场景笔记与帧导航标签，随 `TXsheet` 序列化 |

`TXshColumn::ColumnType` 在本仓库只有 6 种：

```cpp
enum ColumnType {
  eLevelType = 0,
  eSoundType,
  eSoundTextType,
  eZeraryFxType,
  ePaletteType,
  eMeshType
};
```

`TXshColumn::createEmpty(int colType)` 的工厂映射为：`eLevelType -> TXshLevelColumn`、`eSoundType -> TXshSoundColumn`、`eSoundTextType -> TXshSoundTextColumn`、`eZeraryFxType -> TXshZeraryFxColumn`、`ePaletteType -> TXshPaletteColumn`、`eMeshType -> TXshMeshColumn`。

### 2.3 关卡/素材体系

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| 关卡基类 | `TXshLevel` | `toonz/sources/include/toonz/txshlevel.h`、`toonz/sources/toonzlib/txshlevel.cpp` | 继承 `QObject`、`TSmartObject`、`TPersist`；名字/短名、类型位掩码、`HookSet*`、所属场景、向子类转换的虚函数、`setDirtyFlag` 接口 |
| 简单关卡 | `TXshSimpleLevel` | `toonz/sources/include/toonz/txshsimplelevel.h`、`toonz/sources/toonzlib/txshsimplelevel.cpp` | 位图/矢量/TLV 等实际图像关卡；`flat_set<TFrameId> m_frames`、`LevelProperties`、`TPaletteP`、`TContentHistory`；帧访问、帧号重映射、缓存 ID 生成、`load`/`save`、`setDirtyFlag`/`touchFrame`、PSD/hook 辅助 |
| 子摄影表关卡 | `TXshChildLevel` | `toonz/sources/include/toonz/txshchildlevel.h`、`toonz/sources/toonzlib/txshchildlevel.cpp` | 将 `TXsheet` 包装为关卡；`getXsheet()`、`setXsheet()`；帧数为子摄影表帧数；支持 `CHILD_XSHLEVEL` |
| 声音关卡 | `TXshSoundLevel` | `toonz/sources/include/toonz/txshsoundlevel.h`、`toonz/sources/toonzlib/txshsoundlevel.cpp` | 持有 `TSoundTrackP`、路径、帧率、持续时长、波形极值；`loadSoundTrack`/`save`/`computeValues` |
| 调色板关卡 | `TXshPaletteLevel` | `toonz/sources/include/toonz/txshpalettelevel.h`、`toonz/sources/toonzlib/txshpalettelevel.cpp` | 独立于图像关卡的外部调色板；`m_palette` 手工 `addRef/release`；`load`/`save`（`.tpl` 等） |
| 声音文本关卡 | `TXshSoundTextLevel` | `toonz/sources/include/toonz/txshsoundtextlevel.h`、`toonz/sources/toonzlib/txshsoundtextlevel.cpp` | `QList<QString> m_framesText`，存储声音文本帧内容 |
| Zerary FX 关卡 | `TXshZeraryFxLevel` | `toonz/sources/include/toonz/txshzeraryfxlevel.h`、`toonz/sources/toonzlib/txshzeraryfxlevel.cpp` | 绑定 `TXshZeraryFxColumn`，提供 zerary FX 单元格载体 |
| 类型位掩码 | `TXshLevelType` | `toonz/sources/include/toonz/txshleveltypes.h` | `TZI_XSHLEVEL`、`PLI_XSHLEVEL`、`TZP_XSHLEVEL`、`OVL_XSHLEVEL`、`CHILD_XSHLEVEL`、`META_XSHLEVEL`、`ZERARYFX_XSHLEVEL`、`PLT_XSHLEVEL`、`SND_XSHLEVEL`、`SND_TXT_XSHLEVEL`、`MESH_XSHLEVEL` |
| Hook | `Hook`、`HookSet`、`TrackerObject`、`TrackerObjectsSet` | `toonz/sources/include/toonz/hook.h`、`toonz/sources/toonzlib/hook.cpp` | 关卡关键帧挂钩 A/B 点、TrackerRegion、跟踪对象集合；每个 `TXshLevel` 拥有一个 `HookSet` |
| 关卡属性 | `LevelProperties`、`LevelOptions` | `toonz/sources/include/toonz/levelproperties.h`、`toonz/sources/toonzlib/levelproperties.cpp` | DPI 策略、子采样、预乘/白透、抗锯齿、色彩空间 gamma、脏标记、分辨率/BPP、创建者/禁用标记、可编辑选项 |

### 2.4 舞台对象与运动学

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| 舞台对象树 | `TStageObjectTree` | `toonz/sources/include/toonz/tstageobjecttree.h`、`toonz/sources/toonzlib/tstageobjecttree.cpp` | 以 `TStageObjectId` 为键管理全部 pegbar/column/camera/table；列插入删除时重编号；管理 `TStageObjectSpline`、当前相机、`HandleManager`、表达式 Grammar |
| 舞台对象 | `TStageObject` | `toonz/sources/include/toonz/tstageobject.h`、`toonz/sources/toonzlib/tstageobject.cpp` | 继承 `TSmartObject`、`TParamObserver`；11 个动画通道 `TDoubleParamP`、父子层级、中心/偏移、handle、路径状态、IK 锁定范围、Plastic 骨架变形、延时计算的 placement/关键帧缓存 |
| 对象标识 | `TStageObjectId` | `toonz/sources/include/toonz/tstageobjectid.h`、实现位于 `toonz/sources/toonzlib/tstageobject.cpp` | 值类型；工厂 `CameraId`/`TableId`/`PegbarId`/`ColumnId`/`SplineId`；`toString` 与 `toStageObjectId` |
| 运动路径 | `TStageObjectSpline` | `toonz/sources/include/toonz/tstageobjectspline.h`、`toonz/sources/toonzlib/tstageobjectspline.cpp` | 持有 `TStroke*`、DAG 节点位置、ID/名称、`posPath` 参数引用，参数变化时更新路径关键帧 |
| 相机 | `TCamera` | `toonz/sources/include/toonz/tcamera.h`、`toonz/sources/toonzlib/tcamera.cpp` | 相机尺寸/分辨率/DPI/纵横比、stage 与 camera 坐标转换、`interestRect`、`xPrevalence` |
| 关键帧 | `TStageObject::Keyframe` | `toonz/sources/include/toonz/tstageobjectkeyframe.h` | 每个通道的 `TDoubleKeyframe` + `SkDKey` 骨架关键帧 + ease |
| 参数快照 | `TStageObjectParams` | `toonz/sources/include/toonz/tstageobject.h` | 用于复制/粘贴/Undo 的对象参数结构 |
| 骨架与 IK | `Skeleton`、`IKEngine`、`IKSkeleton`、`IKNode`、`IKJacobian` | `toonz/sources/include/toonz/skeleton.h`、`toonz/sources/toonzlib/skeleton.cpp`、`toonz/sources/include/toonz/ikengine.h`、`toonz/sources/toonzlib/ikengine.cpp`、`toonz/sources/include/toonz/ikskeleton.h`、`toonz/sources/toonzlib/ikskeleton.cpp`、`toonz/sources/include/toonz/iknode.h`、`toonz/sources/include/toonz/ikjacobian.h` | 骨骼链构建、IK 求解、骨骼工具数据模型 |
| IK 锁定 | `TPinnedRangeSet` | `toonz/sources/include/toonz/tpinnedrangeset.h`、`toonz/sources/toonzlib/tpinnedrangeset.cpp` | 每个 `TStageObject` 持有的 IK 固定帧区间 |
| 句柄位置 | `HandleManager`、`XshHandleManager` | `toonz/sources/include/toonz/tstageobjecttree.h`、`toonz/sources/toonzlib/xshhandlemanager.h`、`toonz/sources/toonzlib/xshhandlemanager.cpp` | `TStageObject` 通过 `HandleManager` 解析 B/H1... 命名 handle 在指定帧的世界位置 |
| Plastic 变形 | `PlasticSkeletonDeformation`、`PlasticSkeleton` | `toonz/sources/include/ext/plasticskeletondeformation.h`、`toonz/sources/include/ext/plasticskeleton.h`（`tnzext`） | 由 `TStageObject::getPlasticSkeletonDeformation()` 持有并序列化为 `plasticSD` |

### 2.5 舞台渲染与合成管线

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| 访问者接口 | `Stage::Visitor` | `toonz/sources/include/toonz/stagevisitor.h` | 抽象访问接口：`onImage`、`onRasterImage`、`beginMask`/`endMask`/`enableMask`/`disableMask` |
| 访问参数 | `Stage::VisitArgs` | `toonz/sources/include/toonz/stagevisitor.h` | 场景/摄影表/行/列、OnionSkinMask、xsheet 层级、当前 FrameId、相机 3D、回放状态、可见性检查、引导绘制参数、stop-motion live view 图像 |
| 渲染单元 | `Stage::Player` | `toonz/sources/include/toonz/stageplayer.h`、`toonz/sources/toonzlib/stageplayer.cpp` | 单个待绘制图像：placement、dpiAff、z、stacking order、onion skin 距离/透明度、当前列标记、ancestor column index、遮罩列表、`m_sl`/`m_fid`/`m_xsh`/`m_column`/`m_frame`、`image()`/`texture()` |
| 构建器 | `StageBuilder`、`PlayerSet`（`typedef std::vector<Player> PlayerSet`） | **仅实现于** `toonz/sources/toonzlib/stage.cpp` | 遍历 `TXsheet` 列与子摄影表，应用相机透视、Onion Skin、Shift & Trace、遮罩、子摄影表变换栈，生成排序后的 `PlayerSet` |
| 入口函数 | `Stage::visit` 重载 | `toonz/sources/include/toonz/stage.h`、`toonz/sources/toonzlib/stage.cpp` | `visit(visitor, VisitArgs)`、`visit(visitor, scene, xsh, row)`、`visit(visitor, TXshSimpleLevel*, fid, osm, isPlaying, ...)`、`visit(visitor, TXshLevel*, ...)` |
| 2D 预览/光栅绘制 | `Stage::RasterPainter` | `toonz/sources/include/toonz/stagevisitor.h`、`toonz/sources/toonzlib/stagevisitor.cpp` | 相机台视图的 2D 绘制：矢量 `tglDraw`、光栅 `Node` 队列与 `flushRasterImages`、Toonz 光栅调色板映射、透明/间隙/黑底检查、Onion Skin、蒙版、引导线；同时支持 `QPainter` 输出 `drawRasterImages` |
| Pick 拾取 | `Stage::Picker` | `toonz/sources/include/toonz/stagevisitor.h`、`toonz/sources/toonzlib/stagevisitor.cpp` | 按视图坐标拾取命中的列/行，考虑遮挡与最小距离 |
| 3D 绘制 | `Stage::OpenGlPainter` | `toonz/sources/include/toonz/stagevisitor.h`、`toonz/sources/toonzlib/stagevisitor.cpp` | 3D 相机台视图与离线影片渲染：`glTranslated` z 深度、3D 阴影 `draw3DShadow`、`TVectorRenderData` 的 Viewer/Production 设置、蒙版模板缓冲 |
| 图像绘制设置 | `ImagePainter::VisualSettings`、`ImagePainter::paintImage` | `toonz/sources/include/toonz/imagepainter.h`、`toonz/sources/toonzlib/imagepainter.cpp` | 颜色通道、灰阶、背景、BBox、Plastic 视觉设置、比较模式、引导线等绘制选项；单图查看器绘制 |
| 低层 GL 光栅 | `GLRasterPainter` 命名空间 | `toonz/sources/include/toonz/glrasterpainter.h`、`toonz/sources/toonzlib/glrasterpainter.cpp` | `drawRaster` 系列 OpenGL 绘制工具 |
| 纹理缓存 | `texture_utils` | `toonz/sources/include/toonz/textureutils.h`、`toonz/sources/toonzlib/textureutils.cpp` | 关卡/子摄影表纹理数据的获取与失效 |
| 图像缓存管理 | `ImageManager`、`ImageBuilder`、`ImageLoader`、`ImageRasterizer`、`ImageFiller` | `toonz/sources/include/toonz/imagemanager.h`、`toonz/sources/toonzlib/imagemanager.cpp`、`toonz/sources/toonzlib/imagebuilders.h`、`toonz/sources/toonzlib/imagebuilders.cpp` | 以字符串 ID 绑定按需构建器；线程安全的图像/信息缓存；`ImageLoader` 从关卡文件加载图像，`ImageRasterizer` 光栅化 PLI，`ImageFiller` 填充全彩 |
| 检查/预览选项 | `Stage::ToonzCheck`、`CameraTestCheck`、`CleanupPreviewCheck`、`SetScanCropboxCheck`、`AutocloseSettings` | `toonz/sources/include/toonz/stage2.h`、`toonz/sources/toonzlib/stage2.cpp`、`toonz/sources/include/toonz/autoclose.h`、`toonz/sources/toonzlib/autoclose.cpp` | 透明检查、黑底、ink/paint/ink1 检查、Gap/Autoclose 检查、CameraTest 等可视化开关 |
| 离线渲染 | `MovieRenderer`、`MultimediaRenderer` | `toonz/sources/include/toonz/movierenderer.h`、`toonz/sources/toonzlib/movierenderer.cpp`、`toonz/sources/include/toonz/multimediarenderer.h`、`toonz/sources/toonzlib/multimediarenderer.cpp` | 通过 `TRenderer` 渲染帧序列；`MultimediaRenderer` 按叠层分别渲染后合成多媒体画面 |
| 离线场景渲染 | `ToonzScene::renderFrame`、`TOfflineGL`、`Stage::RasterPainter` | `toonz/sources/toonzlib/toonzscene.cpp`、`toonz/sources/toonzlib/stagevisitor.cpp` | 在离屏 GL 上下文渲染相机台画面；`renderFrame` 重载允许指定 placedRect 与世界到放置区变换 |

### 2.6 特效图与渲染配置

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| FX 有向无环图 | `FxDag` | `toonz/sources/include/toonz/fxdag.h`、`toonz/sources/toonzlib/fxdag.cpp` | 持有内部 FX 集、终端 FX 集、`TXsheetFx`、多个 `TOutputFx`、类型/ID 映射表；FX 添加/移除、环路检查、ID 分配、序列化 `<fxnodes>` |
| FX 集合 | `TFxSet` | `toonz/sources/include/toonz/tcolumnfxset.h`、`toonz/sources/toonzlib/tcolumnfxset.cpp` | `internal`/`terminal` 的 FX 集合，`saveData`/`loadData` 及链接修复 |
| 列 FX 基类 | `TColumnFx` | `toonz/sources/include/toonz/tcolumnfx.h`、`toonz/sources/toonzlib/tcolumnfx.cpp` | 继承 `TRasterFx`；列索引/列 ID/列名/关联 `TXshColumn` 抽象接口 |
| 关卡列 FX | `TLevelColumnFx` | `toonz/sources/include/toonz/tcolumnfx.h`、`toonz/sources/toonzlib/tcolumnfx.cpp` | 渲染 `TXshLevelColumn` 的单元格图像；处理预乘、alpha、矢量/位图/TLV、子摄影表渲染、调色板动画、`applyTzpFxs` |
| 调色板列 FX | `TPaletteColumnFx` | `toonz/sources/include/toonz/tcolumnfx.h`、`toonz/sources/toonzlib/tcolumnfx.cpp` | 外部调色板列的 FX 节点；可输出调色板/参考图（`doCompute`） |
| Zerary 列 FX | `TZeraryColumnFx` | `toonz/sources/include/toonz/tcolumnfx.h`、`toonz/sources/toonzlib/tcolumnfx.cpp` | 包裹 `TZeraryFx`；将 zerary FX 列接到 DAG |
| Xsheet 根 FX | `TXsheetFx` | `toonz/sources/include/toonz/tcolumnfx.h`、`toonz/sources/toonzlib/tcolumnfx.cpp` | DAG 根节点，指向 `FxDag`；`doCompute` 委托终端 FX 合成 |
| 输出 FX | `TOutputFx` | `toonz/sources/include/toonz/tcolumnfx.h`、`toonz/sources/toonzlib/tcolumnfx.cpp` | DAG 输出端口，`m_input` 连接 `TXsheetFx` 或终端 FX |
| 场景特效构建 | `buildSceneFx`、`getColumnPlacement` | `toonz/sources/include/toonz/scenefx.h`、`toonz/sources/toonzlib/scenefx.cpp` | 从场景/摄影表/根 FX 构建用于渲染的 FX 树，加入相机/列变换、裁剪与预览参数 |
| Plastic 变形 FX | `PlasticDeformerFx` | `toonz/sources/include/toonz/plasticdeformerfx.h`、`toonz/sources/toonzlib/plasticdeformerfx.cpp` | 注入到 `TLevelColumnFx` 上方的隐藏 FX，将纹理图像按骨架网格变形 |
| 表达式/引用监视 | `ExpressionReferenceMonitor`、`TXsheetExpr` | `toonz/sources/include/toonz/expressionreferencemonitor.h`、`toonz/sources/include/toonz/txsheetexpr.h`、`toonz/sources/toonzlib/txsheetexpr.cpp` | 监视参数表达式对其他列/参数的引用；`TXsheet::setObserver` 接收列变化通知 |

### 2.7 状态 Handle 体系与命令支撑

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| 场景 Handle | `TSceneHandle` | `toonz/sources/include/toonz/tscenehandle.h`、`toonz/sources/toonzlib/tscenehandle.cpp` | 持有 `ToonzScene*` 与 dirty 标志；信号 `sceneChanged`/`sceneSwitched`/`castChanged`/`nameSceneChanged`/`preferenceChanged` 等；析构/切换旧场景时延迟删除 |
| 摄影表 Handle | `TXsheetHandle` | `toonz/sources/include/toonz/txsheethandle.h`、`toonz/sources/toonzlib/txsheethandle.cpp` | 持有当前 `TXsheet*`；切换时失效纹理并 emit `xsheetSwitched`；`notifyXsheetChanged`/`notifyXsheetSoundChanged`/`changeXsheetCamera` |
| 关卡 Handle | `TXshLevelHandle` | `toonz/sources/include/toonz/txshlevelhandle.h`、`toonz/sources/toonzlib/txshlevelhandle.cpp` | 持有 `TXshLevel*`，对关卡做 `addRef/release`；`notifyLevelChange`/`notifyLevelViewChange`/`notifyLevelTitleChange`/`notifyCanvasSizeChange` |
| 列 Handle | `TColumnHandle` | `toonz/sources/include/toonz/tcolumnhandle.h`、`toonz/sources/toonzlib/tcolumnhandle.cpp` | 当前列指针 + 列索引；信号 `columnIndexSwitched` |
| 舞台对象 Handle | `TObjectHandle` | `toonz/sources/include/toonz/tobjecthandle.h`、`toonz/sources/toonzlib/tobjecthandle.cpp` | 当前 `TStageObjectId`、是否 spline、spline 的 `TVectorImage` 预览与 `TStageObjectSpline*`；信号 `objectSwitched`/`objectChanged`/`splineChanged` |
| 帧 Handle | `TFrameHandle` | `toonz/sources/include/toonz/tframehandle.h`、`toonz/sources/toonzlib/tframehandle.cpp` | 场景帧/关卡帧、播放定时器、scrub 音频、帧范围、帧数；信号 `frameSwitched`/`frameTypeChanged`/`isPlayingStatusChanged`/`scrubStarted`/`scrubStopped` |
| 调色板 Handle | `TPaletteHandle` | `toonz/sources/include/toonz/tpalettehandle.h`、`toonz/sources/toonzlib/tpalettehandle.cpp` | 当前 `TPalette*` 与 style index；通过内部广播信号同步多个 palette handle；`notifyColorStyleChanged`/`notifyPaletteChanged` 等 |
| FX Handle | `TFxHandle` | `toonz/sources/include/toonz/tfxhandle.h`、`toonz/sources/toonzlib/tfxhandle.cpp` | 当前 `TFx*`（addRef/release）、上次动作字符串；信号 `fxSwitched`/`fxChanged`/`fxPresetSaved`/`fxPresetRemoved`/`fxSettingsShouldBeSwitched` |
| Onion Skin Handle | `TOnionSkinMaskHandle` | `toonz/sources/include/toonz/tonionskinmaskhandle.h`、`toonz/sources/toonzlib/tonionskinmaskhandle.cpp` | 保存 `OnionSkinMask`；`notifyOnionSkinMaskChanged`、`clear`、`setOnionSkinMask` |
| 调色板控制器 | `PaletteController` | `toonz/sources/include/toonz/palettecontroller.h`、`toonz/sources/toonzlib/palettecontroller.cpp` | 拥有当前关卡调色板、清理调色板、当前调色板三个 `TPaletteHandle`，管理自动应用颜色与采样色 |
| 旧观察者机制 | `TNotifier`、`TChangeObserverT<T>` 等 | `toonz/sources/include/toonz/observer.h`、`toonz/sources/toonzlib/observer.cpp` | 除 Qt Handle 外的第二套通知机制；`TXsheet`/`TLevel` 等变更广播；`TNotifier::instance()->getDirtyFlag()` |
| 列变化观察者 | `TXsheetColumnChangeObserver`、`TXsheetColumnChange` | `toonz/sources/include/toonz/txsheetcolumnchange.h` | `TXsheet::insertColumn/removeColumn/moveColumn` 时通知；`ExpressionReferenceManager` 在 `toonz` 中注册 |
| 命令/Undo | `tstageobjectcmd.cpp`、`fxcommand.cpp`、`palettecmd.cpp`、`studiopalettecmd.cpp`、`doubleparamcmd.cpp` | `toonz/sources/toonzlib/...`（接口头文件分别为 `tstageobjectcmd.h`、`fxcommand.h`、`palettecmd.h`、`studiopalettecmd.h`、`doubleparamcmd.h`） | 舞台对象、FX、调色板、关键帧参数的可撤销命令集合 |
| 应用接口 | `TApplication` | `toonz/sources/include/toonz/tapplication.h` | 抽象接口，声明 `getCurrentScene()`、`getCurrentXsheet()`、`getCurrentLevel()`、`getCurrentFrame()`、`getCurrentObject()`、`getCurrentColumn()`、`getCurrentPalette()`、`getCurrentFx()`、`getCurrentOnionSkin()` 等；具体 `TApp` 由 `toonz` 实现 |

### 2.8 实用工具、清理与脚本

| 模块 | 核心类 | 头文件/源码路径 | 核心职责 |
|---|---|---|---|
| 清理参数 | `CleanupParameters`、`CleanupTypes` | `toonz/sources/include/toonz/cleanupparameters.h`、`toonz/sources/toonzlib/cleanupparameters.cpp` | 清理颜色、阈值、去噪、自动居中/旋转、处理范围、全局参数 `GlobalParameters` |
| 清理器 | `TCleanupper`、`CleanupPreprocessedImage` | `toonz/sources/include/toonz/tcleanupper.h`、`toonz/sources/toonzlib/tcleanupper.cpp` | 预处理、清理、`autocenterOnly`、`doAutocenter`、输出 TLV/TPL、与 `CameraTest` 集成平面 |
| 自动闭合/缝隙 | `TAutoclose`/`TAutocloser` | `toonz/sources/include/toonz/autoclose.h`、`toonz/sources/toonzlib/autoclose.cpp` | Canva 自动闭合与间隙填充段缓存，供 `RasterPainter` 的 `eAutoclose`/`eGap` 检查使用 |
| 清理调色板/色彩样式 | `CleanupStyle`、`TColorCleanupStyle`、`TBlackCleanupStyle`、`CleanupPalette` | `toonz/sources/include/toonz/cleanupcolorstyles.h`、`toonz/sources/toonzlib/cleanupcolorstyles.cpp`、`toonz/sources/toonzlib/cleanuppalette.h`、`toonz/sources/toonzlib/cleanuppalette.cpp` | 清理线/色样式与清理调色板数据 |
| 自动定位 | `do_autoalign`、`get_image_rotation_and_center`、`compute_strip_pixel` | `toonz/sources/toonzlib/autopos.h`、`toonz/sources/toonzlib/autopos.cpp` | 根据 pegbar/定位孔计算旋转中心、偏斜与对齐；`Autocenter` 没有独立类，实际入口为 `TCleanupper::doAutocenter` 与 `autocenterOnly` |
| 自动调整 | `autoadjust.cpp`、`autoclose.cpp` | `toonz/sources/toonzlib/autoadjust.cpp`、`toonz/sources/toonzlib/autoclose.cpp` | 亮度/直方图/线形自动调整 |
| 脚本引擎 | `ScriptEngine`、`ScriptCommand` | `toonz/sources/include/toonz/scriptengine.h`、`toonz/sources/toonzlib/scriptengine.cpp` | 基于 Qt Script 的脚本执行，支持主线程求值、中断、输出信号 |
| 脚本绑定 | `TScriptBinding::Scene`、`Level`、`Image`、`ImageBuilder`、`Renderer`、`Files`、`CenterlineVectorizer`、`OutlineVectorizer`、`Rasterizer`、`ToonzRasterConverter`、`Wrapper` | `toonz/sources/include/toonz/scriptbinding.h`、`toonz/sources/include/toonz/scriptbinding_scene.h`、`toonz/sources/include/toonz/scriptbinding_level.h`、`toonz/sources/toonzlib/scriptbinding*.cpp` | 将 `ToonzScene`/`TXshSimpleLevel`/渲染/矢量化/图像读写暴露为 `ToonzScript` 对象模型 |
| 全彩调色板/工作室调色板 | `FullColorPalette`、`StudioPalette`、`StyleManager` | `toonz/sources/include/toonz/fullcolorpalette.h`、`toonz/sources/toonzlib/fullcolorpalette.cpp`、`toonz/sources/include/toonz/studiopalette.h`、`toonz/sources/toonzlib/studiopalette.cpp`、`toonz/sources/include/toonz/stylemanager.h`、`toonz/sources/toonzlib/stylemanager.cpp` | 全彩关卡共享调色板、工作室调色板库、样式管理 |
| 偏好设置 | `Preferences` | `toonz/sources/include/toonz/preferences.h`、`toonz/sources/toonzlib/preferences.cpp` | 全局首选项单例（路径别名优先级、自动移除未用关卡、链接列名、渲染线程/分块等） |
| 拍摄/板设置 | `CaptureParameters`、`BoardSettings`、`BoardItem` | `toonz/sources/include/toonz/captureparameters.h`、`toonz/sources/toonzlib/captureparameters.cpp`、`toonz/sources/include/toonz/boardsettings.h`、`toonz/sources/toonzlib/boardsettings.cpp` | 采集参数、片头/计时板布局与文本/图像项 |
| 图像工具 | `toonzimageutils`、`trasterimageutils`、`tvectorimageutils`、`fill`、`tbinarizer`、`texturemanager`、`ttileset`、`ttilesaver` | `toonz/sources/include/toonz/*.h` 及 `toonz/sources/toonzlib/*.cpp` | TLV 填充、光栅/矢量图像辅助、二值化、纹理与瓦片管理 |
| 矢量化/描线 | `TCenterlineVectorizer`、`TOutlineVectorizer`、`VectorizerParameters` | `toonz/sources/include/toonz/tcenterlinevectorizer.h`、`toonz/sources/toonzlib/tcenterlinevectorizer.cpp`、`toonz/sources/include/toonz/vectorizerparameters.h`、`toonz/sources/toonzlib/vectorizerparameters.cpp` | 位图到矢量 PLI 的自动描线及参数 |
| 场景布局 | `Autopos` 相关函数、`TStageObjectCmd`、`stageobjectutil` | `toonz/sources/toonzlib/autopos.cpp`、`toonz/sources/include/toonz/tstageobjectcmd.h`、`toonz/sources/toonzlib/tstageobjectcmd.cpp`、`toonz/sources/include/toonz/stageobjectutil.h`、`toonz/sources/toonzlib/stageobjectutil.cpp` | 舞台对象命令、点击/拖动编辑、位置/父级/关键帧设置等 |

---

## 3. 核心领域模型架构图

### 3.1 场景、工程与素材的所有权关系

```mermaid
classDiagram
    class ToonzScene
    class ChildStack
    class TSceneProperties
    class TLevelSet
    class TProject
    class TProjectManager
    class TXsheet
    class TXshLevel
    class TXshSimpleLevel
    class TXshChildLevel
    class TXshSoundLevel
    class TXshPaletteLevel
    class TXshZeraryFxLevel
    class TXshSoundTextLevel
    class LevelProperties
    class HookSet
    class TPalette
    class TColorStyle
    class TContentHistory

    ToonzScene *-- ChildStack : owns
    ToonzScene *-- TSceneProperties : owns
    ToonzScene *-- TLevelSet : owns
    ToonzScene *-- TContentHistory : owns
    ToonzScene o-- TProject : shared_ptr
    ToonzScene --> TXsheet : current via ChildStack
    ChildStack *-- TXsheet : stack elements
    TXsheet o-- ToonzScene : back pointer
    TLevelSet o-- TXshLevel : holds addRef
    TLevelSet --> TProject : decodes paths
    TProjectManager --> TProject : creates and caches
    TProject *-- TSceneProperties : project template
    TProject *-- FilePathProperties : owns
    TXshLevel <|-- TXshSimpleLevel
    TXshLevel <|-- TXshChildLevel
    TXshLevel <|-- TXshSoundLevel
    TXshLevel <|-- TXshPaletteLevel
    TXshLevel <|-- TXshZeraryFxLevel
    TXshLevel <|-- TXshSoundTextLevel
    TXshLevel *-- HookSet : owns
    TXshSimpleLevel *-- LevelProperties : owns
    TXshSimpleLevel o-- TPalette : TPaletteP
    TXshPaletteLevel o-- TPalette : addRef and release
    TPalette *-- TColorStyle : holds styles
    TXshChildLevel *-- TXsheet : owns child xsheet
    TXshChildLevel --> ChildStack : entered via TXshCell
```

要点：

- `ToonzScene` 采用原始指针拥有四个大对象：`m_childStack`、`m_properties`、`m_levelSet`、`m_contentHistory`，在 `~ToonzScene()` 中 `delete`；`m_project` 使用 `std::shared_ptr<TProject>`，场景与其它场景可共享同一工程。`ToonzScene::clear()` 销毁并重建 `TSceneProperties`、清空 `ChildStack`、`TLevelSet`，但不会清空 `m_project`。
- `ToonzScene::getXsheet()` 返回 `m_childStack->getXsheet()`（当前子摄影表），`getTopXsheet()` 返回栈顶/最高层摄影表。子摄影表通过 `TXshChildLevel::m_xsheet`（`TXsheet` 的 `addRef`/`release` 管理）挂在 `TXshCell` 中。
- `TLevelSet` 是“外部拥有、容器加引用”的集合：`insertLevel()` 对 `TXshLevel*` 调用 `addRef()`，`clear()`/`removeLevel()` 调用 `release()`；`TXshCell::m_level` 是 `TXshLevelP`，也会保持关卡存活。因此不要假设 `TLevelSet::getLevel()` 返回的是裸所有权指针，不要手动 `delete` 关卡。
- `TXshSimpleLevel` 的 `m_palette` 为 `TPaletteP`（智能指针管理引用）；`TXshPaletteLevel` 的 `m_palette` 为裸 `TPalette*`，但在 `setPalette`/析构逻辑里手工 `addRef/release`。`TPalette` 内部持有 `TColorStyle`（`TColorStyle` 定义在 `toonz/sources/include/tcolorstyles.h`，`TPalette` 在 `toonz/sources/include/tpalette.h`，两者属于 `tnzcore`）。
- `TSceneProperties` 还持有 `CleanupParameters`、`TScannerParameters`、`VectorizerParameters`、`CaptureParameters`、`TOutputProperties`（输出与预览各一份）等；其中清理调色板是 `CleanupParameters` 的一部分。

### 3.2 摄影表列与单元格继承体系

```mermaid
classDiagram
    class TXsheet
    class TColumnSetT
    class TXshColumn
    class TXshCellColumn
    class TXshLevelColumn
    class TXshSoundColumn
    class TXshSoundTextColumn
    class TXshPaletteColumn
    class TXshZeraryFxColumn
    class TXshMeshColumn
    class TXshCell
    class TXshLevel
    class TXshLevelP
    class TFx

    TXsheet *-- TColumnSetT : m_columnSet
    TColumnSetT o-- TXshColumn : columns
    TXshColumn <|-- TXshCellColumn
    TXshCellColumn <|-- TXshLevelColumn
    TXshCellColumn <|-- TXshSoundColumn
    TXshCellColumn <|-- TXshSoundTextColumn
    TXshCellColumn <|-- TXshPaletteColumn
    TXshCellColumn <|-- TXshZeraryFxColumn
    TXshCellColumn <|-- TXshMeshColumn
    TXshLevelColumn --> TXshColumn : getColumnType returns eLevelType
    TXshSoundColumn --> TXshColumn : eSoundType
    TXshSoundTextColumn --> TXshColumn : eSoundTextType
    TXshPaletteColumn --> TXshColumn : ePaletteType
    TXshZeraryFxColumn --> TXshColumn : eZeraryFxType
    TXshMeshColumn --> TXshColumn : eMeshType
    TXshColumn --> TFx : getFx
    TXshCellColumn *-- TXshCell : vector of cells
    TXshCell --> TXshLevelP : m_level
    TXshLevelP --> TXshLevel : holds addRef
    TXshLevelColumn ..> TXshLevel : cells reference levels
    TXsheet o-- TXshCell : getCell and setCell
```

补充说明：

- `TXshColumn` 继承 `TColumnHeader`（定义于 `toonz/sources/include/tcolumnset.h`）和 `TPersist`，自身不是 `TSmartObject` 的派生（`TColumnHeader` 才是）；列对象通常通过 `TXshColumnP`（`TSmartPointerT<TXshColumn>`）传递并保持引用。
- `TXshColumn` 状态位定义在 `protected enum`：`eCamstandVisible = 0x1`、`ePreviewVisible = 0x2`、`eLocked = 0x8`、`eMasked = 0x10`、`eCamstandTransparent43 = 0x20`（旧格式兼容）。`m_opacity` 独立存储，列透明度随 `<camerastand_opacity>` 保存。
- `TXshColumn::canBeParent()`：`eLevelType`、`eZeraryFxType`、`ePaletteType`、`eMeshType` 可作父节点；`eSoundType`、`eSoundTextType` 不可以。
- `TXshCell` 只有两个数据成员：`TXshLevelP m_level` 和 `TFrameId m_frameId`。`isEmpty()` 只检查 `!m_level`；`operator==` 比较关卡裸指针与 `TFrameId`。
- 本仓库真实关卡子类为 `TXshSimpleLevel`、`TXshChildLevel`、`TXshSoundLevel`、`TXshPaletteLevel`、`TXshZeraryFxLevel`、`TXshSoundTextLevel`；`MESH_XSHLEVEL` 由 `TXshSimpleLevel` 承载，`TXshMeshColumn::canSetCell` 检查 `sl && sl->getType() == MESH_XSHLEVEL`。

### 3.3 舞台对象、父子层级与相机

```mermaid
classDiagram
    class TStageObjectTree
    class TStageObject
    class TStageObjectId
    class TStageObjectSpline
    class TCamera
    class TDoubleParam
    class PlasticSkeletonDeformation
    class TPinnedRangeSet
    class TStageObjectParams
    class HandleManager
    class XshHandleManager

    TStageObjectTree o-- TStageObject : map keyed by TStageObjectId
    TStageObjectTree *-- TStageObjectSpline : splines map
    TStageObjectTree --> TStageObjectId : current camera ids
    TStageObjectTree --> HandleManager : setHandleManager
    TStageObjectTree --> TCamera : getCamera via stage object
    XshHandleManager --|> HandleManager
    TStageObject --> TStageObject : parent and children
    TStageObject --> TStageObjectId : id
    TStageObject --> TStageObjectSpline : optional motion path
    TStageObject --> TDoubleParam : eleven channels
    TStageObject --> PlasticSkeletonDeformation : optional
    TStageObject --> TPinnedRangeSet : IK pin ranges
    TStageObject --> TCamera : camera nodes only
    TStageObject ..> TStageObjectParams : snapshot and restore
    TStageObjectId ..> TStageObject : Table Camera Pegbar Column Spline
```

舞台对象关键结构：

- `TStageObjectId` 是一个以 `unsigned int Code` 编码的值类型，工厂为 `CameraId(index)`、`TableId`、`PegbarId(index)`、`ColumnId(index)`、`SplineId(index)`；`isCamera()`/`isTable()`/`isPegbar()`/`isColumn()`/`isSpline()` 用于分类，`toString()` 用于 `<parent id="...">` 等 XML 属性。
- `TStageObjectTree::m_pegbarTable` 是 `std::map<TStageObjectId, TStageObject*>`；对象在 `getStageObject(id, create)` 中 `new` 后调用 `addRef()`，`removeStageObject()` 只是从表中移除并 `release()`（注释明确写着“不删除对象”，需要调用方持有引用时自行保活）。
- `TStageObject` 的 11 个通道由 `Channel` 枚举定义：`T_Angle`、`T_X`、`T_Y`、`T_Z`、`T_SO`、`T_ScaleX`、`T_ScaleY`、`T_Scale`、`T_Path`、`T_ShearX`、`T_ShearY`。它们都是 `TDoubleParamP`，在对象构造时创建，并作为 `TParamObserver` 监听参数变化。
- `TStageObject::Status`：`XY`、`PATH`、`PATH_AIM`、`IK`，以及位标志 `UPPK_MASK`、`STATUS_MASK`。`PATH`/`PATH_AIM` 通过 `TDoubleParam` 的 `T_Path` 参数沿 `TStageObjectSpline` 的 `TStroke` 取点；`IK` 通过 `computeIkRootOffset` 处理。
- 局部 placement 由 `computeLocalPlacement(frame)` 计算，组合顺序为 `TTranslation(pos) * makeRotation(ang) * shear * TScale(sx, sy) * TTranslation(-center)`；平移坐标中的 `Stage::inch`（`53.33333`）是舞台世界坐标与英寸的折算常数。绝对 placement 由 `getPlacement(t)` 递归拼接父对象 `getPlacement(t) * computeLocalPlacement(tt)`。
- `TStageObject::getZ(t)`/`getSO(t)` 也会沿父级累加；`getGlobalNoScaleZ()` 累加 `m_noScaleZ`。`TStageObject::perspective(...)` 使用 `focus = 1000` 计算相机透视缩放：当 `dz = focus + cameraZ - objectZ < nearPlane` 时返回 `false`，表示对象在相机后方；否则 `aff = cameraAff * TScale((focus + cameraZ) / dz) * cameraAff.inv() * objectAff * TScale(1 - objectNoScaleZ / focus)`。
- `TStageObject::invalidate()` 递归使对象与所有子对象的 `LazyData` 失效；`m_lazyData` 类型为 `tcg::invalidable<LazyData>`，内含 `KeyframeMap m_keyframes` 与 `double m_time`。参数变化触发 `onChange(const TParamChange&)`：若 `m_keyframeChanged` 则同时使关键帧缓存与 placement 失效，否则只失效 placement。直接修改几何/句柄等非参数状态时，必须显式调用 `invalidate()` 或 `TStageObjectTree::invalidateAll()`。
- `TStageObjectTree::loadData`/`saveData` 对应的 XML：`<pegbars>` 下包含可选的 `<splines>`（每项 `pegbarspline`），以及若干 `<pegbar id="..." active="yes" activepreview="yes" activeboth="yes" columnLocked="yes" columnFolded="yes">`；`<pegbar>` 内部即 `TStageObject::saveData` 写入的 `<parent>`、`<center>`、`<status>`、`<x>`、`<y>`、`<z>`、`<so>`、`<sx>`、`<sy>`、`<sc>`、`<rot>`、`<pos>`、`<shx>`、`<shy>`、`<cycle>`、`<plasticSD>`、`<nodePos>`、`<camera>`、`<groupIds>`、`<groupNames>` 等。

### 3.4 特效 DAG 与调色板关系

```mermaid
classDiagram
    class TXsheet
    class FxDag
    class TFxSet
    class TFx
    class TRasterFx
    class TColumnFx
    class TLevelColumnFx
    class TPaletteColumnFx
    class TZeraryColumnFx
    class TXsheetFx
    class TOutputFx
    class TXshColumn
    class TXshLevelColumn
    class TXshZeraryFxColumn
    class TPalette

    TXsheet *-- FxDag : owns m_fxDag
    FxDag *-- TFxSet : m_internalFxs
    FxDag *-- TFxSet : m_terminalFxs
    FxDag *-- TXsheetFx : m_xsheetFx
    FxDag o-- TOutputFx : m_outputFxs
    FxDag --> TFx : id and type tables
    TFx <|-- TRasterFx
    TRasterFx <|-- TColumnFx
    TColumnFx <|-- TLevelColumnFx
    TColumnFx <|-- TPaletteColumnFx
    TColumnFx <|-- TZeraryColumnFx
    TRasterFx <|-- TXsheetFx
    TRasterFx <|-- TOutputFx
    TXshColumn --> TFx : getFx
    TLevelColumnFx --> TXshLevelColumn : renders level column
    TPaletteColumnFx --> TPalette : outputs palette
    TZeraryColumnFx --> TXshZeraryFxColumn : wraps zerary fx
```

`FxDag` 的实现细节：

- 构造时创建 `TXsheetFx` 并 `addRef()`，随后 `addOutputFx()` 创建默认 `TOutputFx`，并把第 0 号输出端口的输入连到 `m_xsheetFx`。
- `m_internalFxs`/`m_terminalFxs` 为 `TFxSet*`；`addToXsheet(fx)`/`removeFromXsheet(fx)` 分别向 `m_terminalFxs` 添加/移除。`isRendered(fx)` 递归判断是否达到终端或 `TOutputFx`；`isControl(fx)` 判断该 FX 是否被非主输入端口引用（控制 FX）。
- `assignUniqueId(fx)`：从 `m_typeTable[type]` 自增取得编号，设置 `TFxAttributes` 的 id，清理非字母数字字符后生成 `fxId`（例如 `"ErodeDilate01"`），并维护 `m_idTable[lowercase(fxId)]`。`getFxById()` 先从 `m_idTable` 查找。
- `saveData` 写入 `<internal>`、`<terminal>`、`<xsheet>`、`<output>`、`<grid_dimension>`；`loadData` 读取这些标签，并对 `< 1.16` 版本的 `.tnz` 做 `assignUniqueId` 兼容处理，同时重建 `TZeraryColumnFx` 内部 `zerary` FX 的 ID 表。
- `TLevelColumnFx` 在 `doCompute` 中根据 `m_levelColumn->getCell(row)` 取 `TXshSimpleLevel` 与 `TFrameId`：位图/TLV 使用 `LevelFxBuilder` 构建图像；矢量直接 `getFullsampledFrame`；矢量渲染时使用 `TOfflineGL` 与 `TVectorRenderData`，并根据 `m_swatch`/`m_isCachable` 处理调色板动画；全彩/矢量还会调用 `applyCmappedFx` 等方法。DAG 中 `TLevelColumnFx` 是列到 `TXsheetFx` 的入口，`PlasticDeformerFx` 可插入其上。

### 3.5 生命周期与内存管理解读

| 模式 | 典型代码/字段 | 解读 |
|---|---|---|
| `TSmartObject` 引用计数 | `toonz/sources/include/tsmartpointer.h` | `addRef()` 自增，`release()` 减到 0 时 `delete this`；`TSmartPointerT<T>` 构造时 `addRef`、析构时 `release`。`TXshLevel`、`TXshColumn`（经 `TColumnHeader`）、`TXsheet`、`TStageObject`、`TFx` 等都是引用计数对象 |
| 智能指针别名 | `TXshLevelP`、`TXshColumnP`、`TXsheetP`、`TPaletteP`、`TXshChildLevelP`、`TFxP` 等 | 传递和快照时应优先持有智能指针；`TXshCell::m_level` 正是 `TXshLevelP`，所以保存 `TXshCell` 快照可保证关卡不被释放 |
| 拥有关系明确的对象 | `TXsheet::TXsheetImp` 中的 `std::unique_ptr<TStageObjectTree> m_pegTree`、`std::unique_ptr<FxDag> m_fxDag`、`std::unique_ptr<XshHandleManager> m_handleManager`、`std::unique_ptr<ExpressionReferenceMonitor> m_expRefMonitor`；`TXshSimpleLevel::m_properties`、`m_contentHistory` 为 `std::unique_ptr` | `TXsheet::clearAll()` 直接重建这些 `unique_ptr` 成员，旧对象随之析构；`TXsheet` 本身仍由 `TXsheetP`/`ChildStack` 管理 |
| 手工 `new/delete` 的拥有者 | `ToonzScene` 的四个裸指针成员、`TStageObjectTree` 中的 `m_pegbarTable`、`FxDag` 的 `m_internalFxs`/`m_terminalFxs`、`FXsets`、`TStageObject` 的 `m_camera`/`m_pinnedRangeSet` | 注意析构函数与 `remove` 逻辑：`TStageObjectTree::getStageObject` 对新建对象 `addRef`，`removeStageObject` 只从表删除并 `release`；`FxDag::~FxDag` 对 `m_outputFxs` 逐个 `release`；`TStageObject::~TStageObject` 解除参数观察者并删除 `m_camera`、`m_pinnedRangeSet` |
| 非拥有指针 | `Stage::Player::m_sl`、`m_xsh`；`TLevelColumnFx::m_levelColumn`；`TSceneHandle::m_scene` 等 | 必须保证被指向对象生命周期覆盖使用者；`Stage::Player` 只在一次 `Stage::visit` 调用期间存在，通常不会跨帧保存 |
| 句柄引用语义 | `TXshLevelHandle::setLevel` 对关卡 `addRef/release`；`TFxHandle::setFx` 对 FX `addRef/release`；`TObjectHandle` 持有 spline 的 `TVectorImage`（构造 `addRef`，析构 `release`）；`TSceneHandle::setScene` 会用 `QTimer` 延迟 3 秒删除旧场景 | Handle 与模型生命周期不同步时最容易出现 Use-After-Free；切换场景后不要在旧 Undo 中继续持有旧 `ToonzScene*` 裸指针 |
| 静态/全局单例 | `TProjectManager::instance()`、`TNotifier::instance()`、`ImageManager::instance()`、`TImageCache::instance()`、`TPaletteController` 等 | 单例跨场景存活；测试或多场景批处理时需注意缓存与当前工程状态污染 |

---

## 4. 核心工作流与数据流

### 4.1 场景加载与持久化

#### 4.1.1 序列化入口与调用链

`ToonzScene` 提供四层加载 API（`toonz/sources/include/toonz/toonzscene.h`）：

| API | 实现位置 | 行为 |
|---|---|---|
| `load(path, withProgressDialog=false)` | `toonz/sources/toonzlib/toonzscene.cpp` | 先 `setIsLoading(true)`，依次 `loadNoResources(path)` 与 `loadResources(withProgressDialog)`；异常时恢复 `m_isLoading=false` 并重新抛出 |
| `loadNoResources(path)` | 同上 | `clear()`；`TProjectManager::instance()->loadSceneProject(fp, &m_standAlone)`；若未找到工程直接返回；否则 `loadTnzFile(fp)`、`getXsheet()->updateFrameCount()`、`setProject(sceneProject)` |
| `loadTnzFile(fp)` | 同上 | 用 `TIStream` 读取 `.tnz` 根标签与子标签，填充 `TSceneProperties`/`TLevelSet`/`TXsheet`/`TContentHistory`，设置场景路径并把每个关卡 `setScene(this)`；最后 `m_properties->cloneCamerasTo(getXsheet()->getStageObjectTree())` 与 `fixBiancoProblem` |
| `loadResources(withProgressDialog=false)` | 同上 | 遍历 `m_levelSet->getLevelCount()`，逐个调用 `level->load()`；>=10 个关卡且 `withProgressDialog` 为 true 时显示 `QProgressDialog`；最后再次 `updateFrameCount()` |
| `save(path, subxsh=0, saveSceneIcon=true)` | 同上 | 写入临时文件 `<decoded>.tmp`，成功后 `TSystem::replaceFile` 替换正式 `.tnz`；可按子摄影表保存（设置 `TLevelSet::m_saveSet` 只保存子摄影表使用的关卡；通过内部 `CameraRedirection` 临时把子摄影表相机克隆到场景属性，再恢复）；`saveSceneIcon` 控制 `makeSceneIcon` |

`ToonzScene::save` 的关键行为：

- 若目标路径与旧路径不同，先 `TProjectManager::instance()->loadSceneProject(fp, &m_standAlone)` 更新 standalone 标记。
- `CameraRedirection` 构造时执行 `m_scene->getProperties()->cloneCamerasFrom(xsh->getStageObjectTree())`，析构时恢复为最高层摄影表的相机；这保证保存子摄影表时相机信息落在场景属性中。
- 设置场景路径、检查只读、`saveBackup`（若启用备份且保存到同一路径）、移除旧临时文件、`touchFile`、可选 `makeSceneIcon`。
- 打开 `TOStream os(scenePathTemp, false)`，根标签属性：`version = l_currentVersion`（`71.1`）与 `framecount = xsh->getFrameCount()`；随后写：
  - `<generator>` 应用全名；
  - `<properties>`：`m_properties->saveData(os)`；
  - `<levelSet>`：`m_levelSet->saveData(os)`（保存子摄影表时用 `setSaveSet(saveSet)` 限定范围，保存后清空）；
  - `<xsheet>`：`os << *xsh`；
  - 可选 `<history>`：`TContentHistory::serialize()`，按 `||` 分片写入；
  - 结束时检查 `os.checkStatus()`，失败抛 `TException`。

#### 4.1.2 `.tnz` 标签地图

| 标签/属性 | 产生/读取位置 | 说明 |
|---|---|---|
| `<tnz version="..." framecount="...">` | `ToonzScene::loadTnzFile` / `save` | 根标签；兼容旧 `<tab>` 根标签；`loadFrameCount()` 只读取首标签的 `framecount` |
| `<generator>` | `TEnv::getApplicationFullName()` | 生成程序；旧版本 `2.2` 时 `reading22=true` 用于兼容旧 `<levels>` 逻辑 |
| `<properties>` | `TSceneProperties::loadData` / `saveData` | 场景属性；内部常见子标签：`<hGuides>`、`<vGuides>`、`<cameras><camera>`、`<outputs><output>`、`<cleanupParameters>`、`<scanParameters>`、`<vectorizerParameters>`、`<noteColors>`、`<cellMarks>`、`<colorFilters>` 等 |
| `<levelSet>` | `TLevelSet::loadData` / `saveData` | Cast 容器；`saveData` 写 `<levels>` 与递归 `<folder name="..." type="default">`；关卡对象以 `PERSIST_IDENTIFIER` 的标识作为标签写入/读取，如 `level`、`childLevel`、`soundLevel`、`paletteLevel`、`zeraryFxLevel`、`soundTextLevel` |
| `<levels>`（旧版根下） | `ToonzScene::loadTnzFile` | 仅旧版本（`reading22`）使用；逐个读取 `TPersist` 并 `dynamic_cast<TXshLevel*>` 后插入 |
| `<xsheet>` | `TXsheet::loadData` / `saveData` | 当前摄影表；`TXsheet` 的 `PERSIST_IDENTIFIER(TXsheet, "xsheet")` 也是其持久化标识 |
| `<columns>` | `TXsheet::loadData` / `saveData` | 子标签即列对象的持久化标识：`levelColumn`、`soundColumn`、`soundTextColumn`、`zeraryFxColumn`、`paletteColumn`、`meshColumn`；`TXsheet::saveData` 只保存索引小于 `getFirstFreeColumnIndex()` 的列 |
| `<cameraColumn>` | `TXsheet` | 相机列 Cell Mark；由 `TXshCellColumn::saveCellMarks` 写入 `<cellMarks><cellMark id="...">frame list</cellMark></cellMarks>` |
| `<pegbars>` | `TStageObjectTree::loadData/saveData(is, xsh)` | 舞台对象树；`<splines>` 内是 `pegbarspline`；`<pegbar>` 属性 `id`、`active`、`activepreview`、`activeboth`、`columnLocked`、`columnFolded`；末尾 `<grid_dimension>` |
| `<pegbar>` 内部标签 | `TStageObject::loadData` / `saveData` | `<parent id handle parentHandle>`、`<center>`、`<status>`、`<noScaleZ>`、`<splinep>`、`<x>`/`<y>`/`<z>`/`<so>`/`<sx>`/`<sy>`/`<sc>`/`<rot>`/`<pos>`/`<shx>`/`<shy>`、`<cycle>`、`<plasticSD>`、`<nodePos>`、`<camera>`（相机专用）、`<groupIds>`/`<groupNames>`、`<isOpened>`、`<name>` |
| `<fxnodes>` | `FxDag::loadData` / `saveData` | 内部 `<internal>`、`<terminal>`、`<xsheet>`、`<output>`、`<grid_dimension>`；`<internal>`/`<terminal>` 内为 FX 节点标签；`TXsheet::loadData` 加载后遍历所有 FX 参数并调用 `TStageObjectTree::setGrammar(dp)` 绑定表达式语法 |
| `<columnFan>` | `ColumnFan::loadData` / `saveData` | 列折叠状态；读取后 `TXsheet::TXsheetImp::copyFoldedState()` 同步到其他方向 |
| `<noteSet>` | `TXshNoteSet::loadData` / `saveData` | 摄影表笔记 |
| `<navigationTags>` | `NavigationTags::loadData` / `saveData` | 帧导航标签 |
| `<history>` | `ToonzScene` | `TContentHistory` 序列化文本 |

列对象的 XML 细节还包含：

- `TXshLevelColumn::saveData` 写 `<status>`、可选 `<camerastand_opacity>`、可选 `<filter_color_id>`、`<cells>` 内按 run-length 压缩的 `<cell row rowCount level fid increment>`、`<fx>` 以及 `<cellMarks>`；`loadData` 对应读取，其中 `fx` 若为 `TLevelColumnFx` 则替换默认 `m_fx` 并 `addRef`/`setColumn(this)`。
- `TXshMeshColumn` / `TXshPaletteColumn` / `TXshZeraryFxColumn` 同样有 `<cells>` 序列化；`TXshZeraryFxColumn::loadData` 还会读取并绑定 `TZeraryColumnFx` 中的 `TZeraryFx`。
- `TXshSoundColumn` 通过 `ColumnLevel` 的 `loadData`/`saveData` 保存多个声音片段（`m_levels`）；`PERSIST_IDENTIFIER(TXshSoundColumn, "soundColumn")`。

`TXsheet::loadData` 的执行顺序是：

1. `clearAll()`；临时取得并移除默认相机 `TStageObjectId::CameraId(0)`（之后由 `<pegbars>` 重建）；
2. `while (is.openChild(tagName))` 依次处理 `columns`、`cameraColumn`、`pegbars`、`fxnodes`、`columnFan`、`noteSet`、`navigationTags`；
3. `columns` 内每读取一个 `TPersist*` 即 `dynamic_cast<TXshColumn*>`，通过 `m_imp->m_columnSet.insertColumn(col++, column)` 插入，并 `column->setXsheet(this)`；同时为 `TXshZeraryFxColumn` 更新 `FxDag` 的类型/ID 表并给 zerary FX 参数挂 Grammar；
4. `pegbars` 调用 `m_imp->m_pegTree->loadData(is, this)`；
5. `fxnodes` 调用 `m_imp->m_fxDag->loadData(is)`，随后对 `getFxs(fxs)` 里的参数挂 Grammar；
6. 最后 `updateFrameCount()`，遍历所有非空列取 `getMaxFrame()+1` 的最大值。

#### 4.1.3 工程路径解析：`TProject`、`TProjectManager` 与别名路径

工程目录映射由 `TProject` 的 `m_folders`（`name -> TFilePath`）和 `m_useScenePathFlags`（`name -> bool`）维护。默认文件夹常量定义在 `toonz/sources/toonzlib/tproject.cpp`：

| 常量 | 默认名 | 用途 |
|---|---|---|
| `TProject::Inputs` | `"inputs"` | 扫描输入 |
| `TProject::Drawings` | `"drawings"` | TLV/PLI 等绘制关卡 |
| `TProject::Scenes` | `"scenes"` | 场景文件 |
| `TProject::Extras` | `"extras"` | 导入的位图/其它素材 |
| `TProject::Outputs` | `"outputs"` | 渲染输出 |
| `TProject::Scripts` | `"scripts"` | 脚本 |
| `TProject::Palettes` | `"palettes"` | 色指定调色板 |

`ToonzScene::getDefaultLevelPath(int levelType, levelName)` 根据关卡类型决定默认目录（`getFolderName(levelType)` 在 `toonzscene.cpp` 中：`TZI -> inputs`、`PLI/TZP -> drawings`、其它 `extras`），再结合 `$scenefolder`、`+folder`、`$savepath` 等生成编码路径。

路径别名解析规则：

| 编码片段 | 编码/解码方向 | 解析逻辑 |
|---|---|---|
| `+inputs`、`+drawings`、`+scenes`、`+extras`、`+outputs`、`+palettes`、`+scripts` 或工程自定义目录 | `decodeFilePath`（编码→真实路径） | 若 `head[0] == '+'`，去掉 `+` 后查 `project->getFolder(name)`；若工程没有文件夹则按场景所在目录回退；支持文件夹路径中的 `$scene` 等展开 |
| `$scenefolder` | 编码/解码 | `codeFilePathWithSceneFolder` 在场景非 untitled 且目标位于场景目录下时把路径改写为 `$scenefolder/...`；`decodeFilePath` 与 `decodeSavePath` 均按场景父目录解析 |
| `$scenepath`、`$scenename` | `decodeFilePath` | 当 `m_isUntitled` 且文件夹使用场景路径、或者文件夹名与场景名匹配时，按场景父目录展开；否则相对 `+scenes` 计算相对场景名并替换 |
| `$savepath` | `codeSavePath`/`decodeSavePath` | 当工程文件夹启用 `useScenePath` 且路径位于该文件夹时，将 `+folder/<savepath>/file` 中的真实子目录替换为 `$savepath`；解码时用 `getSavePath()` 还原 |
| `$project` | `TProject::decode` | 用 `getName()` 替换 `$project`，再调用 `makeAbsolute(getProjectFolder(), fp)` |
| 场景文件名 | `ToonzScene::getSavePath` | 若在 `+scenes` 下，返回相对场景目录的路径；untitled 场景返回 `getScenePath().getName()` |

`TProjectManager` 关键流程：

- `loadSceneProject(scenePath, &notFound)`：从 `scenePath.getParentDir()` 向上查找 `scenes.xml`；找到后读取 `<parentProject type="...">` 中的相对/工程路径，并 `TFileStatus` 校验工程文件存在性；找不到时设置 `notFound` 并回退到当前工程/Sandbox（具体分支见 `toonz/sources/toonzlib/tproject.cpp` 1039 行起）。`ToonzScene::loadNoResources` 正是调用它来确定场景所属工程。
- `getCurrentProject()`：从 `currentProjectPath` 加载并缓存 `shared_ptr<TProject>`，同时把工程 `FilePathProperties` 应用到 `TFilePath::setFilePathProperties(...)`；`getCurrentProjectPath()` 在未设置或不存在时回退 `SandboxProjectName`。
- `TProject::save` 写工程 XML 根 `<project>`：`<version>` 写 `70 1`（Toonz 版本签名）、`<folders>` 写 `<folder name="..." path="..." useScenePath="yes"/>`、`<sceneProperties>` 写场景属性、可选 `<filePathProperties>`；同时在每个工程文件夹生成 `scenes.xml`（`<parentProject type="projectFolder">相对工程路径</parentProject>`）用于逆向查找工程。
- `TProject::load` 读取上述标签并恢复目录映射、场景属性；`TProjectManager::Listener` 的 `onProjectSwitched()`/`onProjectChanged()` 由 `notifyProjectChanged()`/切换工程时触发（监听器由上层 UI 注册）。

#### 4.1.4 场景加载/保存时序

```mermaid
sequenceDiagram
    participant App as toonz 或批处理工具
    participant Scene as ToonzScene
    participant PM as TProjectManager
    participant Proj as TProject
    participant IJ as TIStream
    participant Xsh as TXsheet
    participant LS as TLevelSet
    participant Lvl as TXshLevel
    participant OS as TOStream
    participant Res as SceneResources

    App->>Scene: load path
    Scene->>Scene: setIsLoading true
    Scene->>Scene: loadNoResources path
    Scene->>Scene: clear
    Scene->>PM: loadSceneProject path
    PM->>PM: 向上查找 scenes.xml 并解析 parentProject
    PM->>Proj: load projectPath
    PM-->>Scene: shared_ptr TProject
    Scene->>IJ: 打开 path
    IJ->>IJ: matchTag tnz 并读取 version framecount
    IJ->>Scene: properties loadData
    IJ->>LS: levelSet loadData
    LS->>LS: 解析 levels 与 folder
    IJ->>Xsh: xsheet loadData
    Xsh->>Xsh: clearAll
    loop 每个列标签
        IJ->>Xsh: 读取 TPersist 并 cast 为 TXshColumn
        Xsh->>Xsh: insertColumn 并 setXsheet
    end
    Xsh->>Xsh: pegbars loadData
    Xsh->>Xsh: fxnodes loadData
    Xsh->>Xsh: updateFrameCount
    Scene->>Scene: setScenePath 并给所有关卡 setScene
    Scene->>Scene: loadResources
    loop Cast 中每个关卡
        Scene->>Lvl: load
    end
    Scene->>Scene: setIsLoading false
    App->>Scene: save newPath
    App->>Res: SceneResources save newPath
    Res->>Res: 逐资源保存并检查 dirty
    Res-->>App: updatePaths 与 commit
    Scene->>OS: 打开 decodedPath tmp
    OS->>OS: openChild tnz
    OS->>OS: 写 properties levelSet xsheet history
    OS->>Scene: closeChild 并 checkStatus
    Scene->>Scene: replaceFile 替换正式 tnz
```

> 实际 GUI 保存顺序：`IoCmd::saveScene` 先调用 `ToonzScene::save` 写 `.tnz` 描述文件；资源文件（关卡/调色板/声音）由 `SceneResources` 在 `IoCmd::saveNonSceneFiles` 或 `saveAll` 中保存。二次开发若自行调用 `scene.save()`，**不要以为关卡文件会被一起写盘**：对已修改的 `TXshSimpleLevel`/`TXshPaletteLevel`/`TXshSoundLevel` 需要另行 `sl->save()` 或构造 `SceneResources resources(&scene, nullptr); resources.save(dstPath, false); resources.updatePaths(); resources.commit();`。

#### 4.1.5 关卡保存与资源脏标记

`TXshSimpleLevel::save()` 的早退条件（`toonz/sources/toonzlib/txshsimplelevel.cpp` 约 1410 行）：

```cpp
if (getProperties()->getDirtyFlag() == false &&
    getPalette()->getDirtyFlag() == false &&
    TSystem::doesExistFileOrLevel(path))
  return;
```

因此二次开发中修改了帧图像或调色板后，忘记 `setDirtyFlag(true)`/`touchFrame(fid)` 或 `palette->setDirtyFlag(true)`，`save()` 会静默跳过。`TXshSimpleLevel::setDirtyFlag` 只是 `m_properties->setDirtyFlag(on)`；`touchFrame(fid)` 会额外写 `TContentHistory::frameModifiedNow(fid)` 并使 `rasterized`/`filled` 缓存 ID 失效。

`SceneResources` 的资源清单来自 `TLevelSet::listLevels()`（注意：当前 `SceneResources::getResources()` 不根据构造参数 `subXsheet` 过滤，注释虽写了“只保存子摄影表使用的资源”，实际实现遍历整个 `TLevelSet`）。每个资源对象保留 `m_oldPath` 与 `m_oldActualPath`，`save()` 期间借助局部 `ScenePathRestorer` 临时把场景路径设为 `newScenePath`，逐个调用资源保存；`SceneLevel::save` 判断是否需要复制或 `saveSimpleLevel`，`SceneLevel::isDirty` 判断 `sl->getProperties()->getDirtyFlag() || palette->getDirtyFlag()`；`ScenePalette::isDirty` 仅看调色板 dirty；`SceneSound::isDirty` 固定返回 `false`。析构函数若发现 `m_commitDone == false` 会调用 `rollbackPaths()` 回滚尚未提交的路径修改。

### 4.2 舞台合成与预览渲染管线

#### 4.2.1 `StageBuilder` 的遍历与合成

`StageBuilder` 位于 `toonz/sources/toonzlib/stage.cpp`（不是公共头文件），核心成员与流程：

- `m_players` 是 `PlayerSet`（`std::vector<Player>`）；`m_maskPool` 保存 TAB 兼容的遮罩 PlayerSet；`m_placementStack`、`m_cameraPlacement`、`m_subXSheetStack` 保存相机与子摄影表 transform 栈；`m_onionSkinMask`、`m_onionSkinDistance`、`m_onionSkinOpacity` 保存 onion skin 状态；`m_currentColumnIndex`、`m_ancestorColumnIndex`、`m_xsheetLevel`、`m_currentXsheetLevel` 用于编辑模式与子摄影表判断。
- `Stage::visit(Visitor&, const VisitArgs&)`：
  1. 新建 `StageBuilder sb`，从 `xsh->getStageObjectTree()->getCurrentCameraId()` 取相机，读 `camera->getPlacement(row)` 和 `camera->getZ(row)` 设置 `sb.m_cameraPlacement`（`ZPlacement` 结构）；
  2. 设置 `m_camera3d`、`m_currentColumnIndex = args.m_col`、`m_onionSkinMask = *args.m_osm`、`m_currentFrameId`、引导绘制参数，以及 x64 下的 `m_liveViewImage`/`m_lineupImage`；
  3. 重置 `Player` 的静态 onion skin 边界变量（`m_onionSkinFrontSize`、`m_onionSkinBackSize`、`m_firstFrontOnionSkin`、`m_firstBackOnionSkin`、`m_lastBackVisibleSkin`），以及 `m_isShiftAndTraceEnabled`；
  4. 调用 `sb.addFrame(sb.m_players, scene, xsh, row, 0, args.m_onlyVisible, args.m_checkPreviewVisibility)`；
  5. `updateOnionSkinSize(sb.m_players)` 统计 Onion Skin 最大前后距离、首个/最后一个可见 ghost；
  6. `sb.visit(sb.m_players, visitor, args.m_isPlaying)`。
- `StageBuilder::addFrame(PlayerSet&, ToonzScene*, TXsheet*, int row, int level, bool includeUnvisible, bool checkPreviewVisibility, int subSheetColIndex)`：
  - 遍历 `xsh->getColumnCount()`，读取每列 `pegbar = xsh->getStageObject(TStageObjectId::ColumnId(c))` 的 `getSO(row)`，构造 `(columnSO, c)` 数组并用 `StackingOrder` 按 `columnSO` 稳定排序；这决定列的叠放次序；
  - 对每列跳过空列、声音列（`column->getSoundColumn()` 非空）、预览不可见（在 `checkPreviewVisibility` 时）以及 CameraTest 模式下非当前列；
  - 列 `isCamstandVisible()` 或 `includeUnvisible` 为真时，若 `column->isMask()` 为真，则创建临时 PlayerSet 放入 `m_maskPool` 并递归 `addCellWithOnionSkin(*mask, ...)`，排序后通过 `m_masks` 传给后续 Player；否则正常调用 `addCellWithOnionSkin(players, scene, xsh, row, c, level, subSheetColIndex)`；
  - 在 `level == 0` 时记录 `m_ancestorColumnIndex = c`；最后对 `level == 0` 的 players 用 `PlayerLt` 按 `m_bingoOrder` 再按 `m_z` 稳定排序。
- `StageBuilder::addCellWithOnionSkin(...)`：
  - 若 `m_onionSkinMask.isShiftTraceEnabled()`，根据 `getShiftTraceGhostFrameOffset(0/1)` 对当前列生成 First Ghost / Second Ghost，并设 `m_shiftTraceGhostId` 分别为 `FIRST_GHOST`、`SECOND_GHOST`、`TRACED`；`getGhostFlipKey()` 为 F1/F2/F3 时只画对应 ghost；非当前列按 flipKey 取对应前后帧；
  - 否则若 `doStandardOnionSkin`（`level == m_xsheetLevel` 且 mask 开启、非空，并且 `isWholeScene()` 或列是当前列或当前列是 mesh 父级），则 `m_onionSkinMask.getAll(row, rows)` 取得全部要显示的帧，对前半段按降序排列，逐个以 `m_onionSkinDistance = (rows[i] - row) < 0 ? --backPos : ++frontPos` 和 `getOnionSkinOpacity(...)` 调 `addCell`，最后以距离 0 添加当前帧；若启用动画表格且 `alreadyAdded` 判定重复则跳过；
  - 否则直接 `addCell(...)`。
- `StageBuilder::addCell(...)`：
  - `TXshColumnP column = xsh->getColumn(col)`；`TStageObject* pegbar = xsh->getStageObject(TStageObjectId::ColumnId(col))`；取 `columnAff = pegbar->getPlacement(row)`、`columnZ = pegbar->getZ(row)`、`columnNoScaleZ = pegbar->getGlobalNoScaleZ()`；
  - 取 `TXshCell cell = xsh->getCell(row, col)` 与 `xl = cell.m_level.getPointer()`；x64 下若为空且有 stop-motion live view 图像，会回退检查上一行并匹配 `m_liveViewPlayer.m_sl`；
  - `TStageObject::perspective(columnZaff, cameraPlacement.m_aff, cameraPlacement.m_z, columnAff, columnZ, columnNoScaleZ)`；返回 `false` 表示在相机后方，直接返回；
  - `storePlayer = sl || (childLevel && applyPlasticDeform && isMeshDeformed)`：简单关卡总是生成 Player；子摄影表通常不生成 Player，而是递归展开（除非它作为 mesh 形变父级时需要整体 Player）；
  - 生成 Player 时填 `m_sl`、`m_fid`、`m_xsh`、`m_column`、`m_frame`、`m_placement`（有子摄影表栈时用 `parent.m_aff`/`parent.m_zaff` 乘 `columnZaff`，非 3D 相机模式用 `columnZaff`）、`m_dpiAff`（PLI 在 `m_rasterizePli` 时使用相机 DPI 除以 `Stage::inch`，否则 `getDpiAffine(sl, fid)`）、`m_z`、`m_onionSkinDistance/Opacity`、`m_isCurrentColumn`（`subSheetColIndex` 优先于 `col`）、`m_ancestorColumnIndex`、`m_masks`、`m_opacity`、`m_filterColor`；Shift & Trace 下还会改写 placement、opacity、`m_onionSkinDistance`，并在 F1/F2/F3 模式下只输出对应 ghost；
  - 子摄影表递归：`childRow = cell.m_frameId.getNumber() - 1`；从子 `TXshChildLevel` 取 `childXsheet`，取子摄影表当前相机 `childCamera` 的 `getPlacement(childRow)`、`getZ(childRow)`；临时把子摄影表所有列的 opacity 设为父列 opacity；构造 `SubXSheet`：`m_camera = {childCameraAff, childCameraZ}`、`m_z = columnZ`，`childCameraZaff = childCameraAff * TScale((1000 + childCameraZ) / 1000)`，`invChildCameraZaff = childCameraZaff.inv()`，`m_aff = columnAff * invChildCameraZaff`、`m_zaff = columnZaff * invChildCameraZaff`；若已有父 SubXSheet，则 `m_z` 取栈首的 `m_z`，`m_aff`/`m_zaff` 与父乘；压栈、`++m_currentXsheetLevel`、递归 `addFrame(childXsheet, childRow, level+1, false, false, subCol)`、弹栈、恢复子列 opacity。
- `addSimpleLevelFrame(...)`（`Stage::visit(visitor, TXshSimpleLevel*, fid, osm, isPlaying, ...)` 使用）：直接为关卡构建当前帧与 onion skin/shift-and-trace ghost Player，设置 `m_isEditingLevel=true`、`m_isCurrentXsheetLevel=true`、`m_ancestorColumnIndex=-1`、`m_frame = level->guessIndex(fid)` 等；用于 Level Strip/关卡编辑模式。
- `StageBuilder::visit(players, visitor, isPlaying)`：处理 `m_masks` 的进入/退出，通过 `Visitor::beginMask()`/`enableMask()`/`endMask()`/`disableMask()` 通知；随后逐 Player 调 `visitor.onImage(player)`；x64 且有 `m_liveViewImage`/`m_lineupImage` 时在对应位置替换为 `visitor.onRasterImage(...)`，否则最后补画；最后关闭所有残余 mask。

`Stage::visit` 的 3 个重载（`toonz/sources/include/toonz/stage.h`）：

- `visit(Visitor&, const VisitArgs&)`：完整入口，通过 `VisitArgs` 传入场景、摄影表、行、列、OnionSkinMask、xsheetLevel、相机 3D 等；
- `visit(Visitor&, ToonzScene*, TXsheet*, int row)`：内部构造 `VisitArgs`，`m_col=-1`、空 `OnionSkinMask`；
- `visit(Visitor&, TXshSimpleLevel*, fid, osm, isPlaying, ...)` 或 `visit(Visitor&, TXshLevel*, ...)`：关卡编辑/预览模式。

#### 4.2.2 `Player` 取图与缓存

`Stage::Player::image()`（`toonz/sources/toonzlib/stageplayer.cpp`）：

1. 若 `m_sl == nullptr` 返回空 `TImageP`；
2. 取 `m_sl->getImageId(m_fid)`，构造 `ImageLoader::BuildExtData extData(m_sl, m_fid)`；
3. 若 `PLI_XSHLEVEL && TXshSimpleLevel::m_rasterizePli`：非“当前列且当前 xsheet 层”时给 ID 追加 `_rasterized`，并把相机 DPI 写入 `extData.m_cameraDPI`；
4. 若 `TXshSimpleLevel::m_fillFullColorRaster` 且类型为 `OVL_XSHLEVEL`/`TZI_XSHLEVEL`，ID 追加 `_filled`；
5. `ImageManager::instance()->getImage(id, ImageManager::none, &extData)`；`ImageManager` 内部查 `TImageCache`，未命中则调用绑定的 `ImageLoader::build()` 从磁盘读取并缓存。

`Stage::Player::texture()`：

- 简单关卡直接 `texture_utils::getTextureData(m_sl, m_fid, -1)`；
- `m_sl == nullptr` 时视为子摄影表 Player，取 `m_xsh->getCell(m_frame, m_column)` 的 `getChildLevel()`，以 `fid.getNumber()-1` 为子帧，调用 `texture_utils::getTextureData(xsh, frame)` 获取子摄影表纹理。

`TXshSimpleLevel::getFrame` / `setFrame` 与缓存 ID 约定：

- `getImageId(fid, frameStatus)` 格式为 `m_idBase + "_" + prefix + fid.expand()`，`prefix` 按状态取 `L`（Normal）、`S`（Scanned）、`P`（CleanupPreview）；
- `setFrame(fid, img)`：若 `img` 存在则 `img->setPalette(getPalette())`；把 `fid` 插入 `m_frames`；若 `ImageManager` 尚未绑定该 imageId，则绑定 `new ImageLoader(scene->decodeFilePath(path), fid)`；然后 `ImageManager::setImage(imageId, img)`；若 `frameStatus == Normal` 且类型为 `PLI_XSHLEVEL`，还绑定/失效 `rasterized(imageId)` 对应的 `ImageRasterizer`；`OVL_XSHLEVEL`/`TZI_XSHLEVEL` 则绑定/失效 `filled(imageId)` 对应的 `ImageFiller`；
- `getFrame(fid, imFlags, subsampling)`：若 `m_frames` 不含 `fid` 返回空；否则用 `ImageLoader::BuildExtData` 调 `ImageManager::getImage`；若 `imFlags` 含 `toBeModified`，同时调用 `texture_utils::invalidateTexture(this, fid)`。

#### 4.2.3 绘制器消费 Player

| 绘制器 | 入口 | 关键行为 |
|---|---|---|
| `Stage::RasterPainter` | `onImage(const Stage::Player&)` | 若 `m_singleColumnEnabled` 且 `!player.m_isCurrentColumn` 直接返回；通过 `plasticDeformedObj(player, m_vs.m_plasticVisualSettings)` 判断是否 Plastic 变形，非 GUI 线程或 `m_vs.m_forSceneIcon` 时跳过形变；否则取 `player.image()`，按 `TVectorImage`/`TRasterImage`/`TToonzImage`/`TMeshImage` 分别调用 `onVectorImage`/`onRasterImage`/`onToonzImage`/`onMeshImage` |
| `RasterPainter::onVectorImage` | `stagevisitor.cpp` | 先 `flushRasterImages()`；非回放且当前列时 `vi->recomputeRegionsIfNeeded()`；设置 `vPalette->setFrame(player.m_frame)`；按 onion skin 构造 `TGenericColorFunction`，按 `player.m_filterColor` 构造 `TColumnColorFilterFunction`，按 opacity 构造 `TTranspFader`；构造 `TVectorRenderData rd(m_viewAff * player.m_placement, TRect(), vPalette, cf, true)`，设置 `m_drawRegions`、ink/paint/blackBg/gap 检查与引导线高亮参数，调用 `tglDraw(rd, vi)`；结束后恢复调色板帧 |
| `RasterPainter::onRasterImage` / `onToonzImage` | `stagevisitor.cpp` | 将图像放入 `m_nodes`（`Node`：raster、palette、affine、bbox、savebox、alpha、onionMode、frame、isCurrentColumn、doPremultiply、whiteTransp、filterColor）；`flushRasterImages()` 将节点按序 `TRop::quickPut` 合成到 `viewedRaster`，然后 `glDrawPixels` 上屏；TLV 路径会设置调色板帧、clone 并处理 gap/autoclose 检查 |
| `RasterPainter::drawRasterImages` | `stagevisitor.cpp` | 供 QPainter 输出路径使用，将 `m_nodes` 中的图像经 `rasterToQImage` 变换后画到 `QPainter`，忽略 onion skin 节点 |
| `Stage::OpenGlPainter` | `onImage` | `m_camera3d` 时 `glTranslated(0, 0, player.m_z)`；优先尝试 Plastic 变形绘制；否则按图像类型调用 `onVectorImage`/`onRasterImage`/`onToonzImage`/`onMeshImage`；`onVectorImage` 使用 `TVectorRenderData::ViewerSettings()` 或 `ProductionSettings()`，设置 `m_is3dView = m_camera3d`，调用 `tglDraw` 或 `tglDrawMask` |
| `Stage::Picker` | `onImage` | 根据 `m_viewAff` 与 `player.m_placement` 判断是否命中图像，记录列索引与行；供视图拾取/选择使用 |
| `ToonzScene::renderFrame` | `toonzscene.cpp` | 创建 `TOfflineGL`（或 Linux/macOS 下 `QOffscreenSurface` + `QOpenGLFramebufferObject`），构造 `ImagePainter::VisualSettings vs`，`Stage::visit(painter, ...)` 后用 `painter.flushRasterImages()`，`TRop::over` 或 `glReadPixels` 输出到目标 `TRaster32P` |
| `MovieRenderer` / `MultimediaRenderer` | `movierenderer.cpp` / `multimediarenderer.cpp` | 通过 `TRenderer`、`buildSceneFx()` 与线程化 tile 渲染输出离线影片；`openGlPainter` 由 `toonz/sources/toonz/moviegenerator.cpp` 在渲染相机台预览/影片时调用 |

#### 4.2.4 资源加载追踪、脏标记与保存

`SceneResources` 构造时即执行 `getResources()`，遍历 `TLevelSet::listLevels(levels)`：

- `getSimpleLevel()` 非空 → `new SceneLevel(scene, sl)`；
- `getPaletteLevel()` 非空 → `new ScenePalette(scene, pl)`；
- `getSoundLevel()` 非空 → `new SceneSound(scene, sdl)`。

每个 `SceneResource` 在构造时记录场景是否 untitled、`m_oldSavePath`（`scene->getSavePath()`）以及资源的 `m_oldPath`、`m_oldActualPath = scene->decodeFilePath(path)`。对 untitled 场景，保存到新场景路径时 `SceneResource::updatePath(TFilePath&)` 会通过 `changeSavePath` 把路径中的旧保存路径替换为新保存路径；`updatePaths()` 批量应用，`rollbackPaths()` 批量回滚。

`SceneResources::save(const TFilePath newScenePath, bool showWarnings)`：

- 用 `ScenePathRestorer` 保存旧场景路径，随后 `m_scene->setScenePath(newScenePath, false)`，允许 `decodeFilePath`/`getSavePath` 计算新资源路径；
- 逐个调用 `SceneResource::save()`；失败的资源名与 `getDirtyResources()` 合并后，如果 `showWarnings` 为真则用 `DVGui::warning` 提示最多 5 项及剩余数量；
- `SceneResource` 的 `save()` 返回失败只会令 `saveSucceeded=false`，不会抛出到调用者；
- `SceneResources::~SceneResources()` 在 `m_commitDone == false` 时执行 `rollbackPaths()`；成功保存后调用方必须 `resources.commit()`，否则析构会回滚路径；
- `getDirtyResources(QStringList&)` 遍历资源调用 `isDirty()`；`accept(ResourceProcessor*, autoCommit=true)` 用于 `ResourceImporter`（跨工程导入时把外部资源复制进当前工程并重写编码路径）、`ResourceCollector`（收集外部资源并复制到工程）以及 `ResourceImportStrategy` 策略（不导入、覆盖导入、重命名导入）。

```mermaid
sequenceDiagram
    participant Caller as 调用方 (Viewer / ToonzScene::renderFrame)
    participant Stage as Stage::visit
    participant Builder as StageBuilder
    participant Xsh as TXsheet / TStageObjectTree
    participant Visitor as Stage::RasterPainter / OpenGlPainter
    participant Player as Stage::Player
    participant IM as ImageManager / TImageCache

    Caller->>Stage: visit(visitor, VisitArgs)
    Stage->>Builder: 构造 StageBuilder 并读取当前 Camera placement/Z
    Stage->>Builder: addFrame(m_players, scene, xsh, row, level=0)
    Builder->>Xsh: 按 getSO(row) 排序列，遍历非空可见列
    loop 每一可见列 (含 Mask 列与 Onion Skin / Shift&Trace)
        Builder->>Xsh: getPlacement(row), getZ(row), getCell(row, col)
        alt TXshSimpleLevel 或 Plastic 形变子摄影表
            Builder->>Builder: perspective() 投影并构造 Stage::Player 加入 PlayerSet
        else TXshChildLevel (SubXsheet 递归展开)
            Builder->>Builder: 压入 SubXSheet 变换栈，递归 addFrame(childXsh, childRow, level+1)
        end
    end
    Builder->>Builder: 按 m_bingoOrder / m_z 排序，updateOnionSkinSize()
    Stage->>Builder: visit(m_players, visitor, isPlaying)
    loop PlayerSet 中每个 Player
        opt 存在遮罩列
            Builder->>Visitor: beginMask() / enableMask() / endMask() / disableMask()
        end
        Builder->>Visitor: onImage(player)
        Visitor->>Player: image()
        Player->>IM: getImage(imageId, &extData)
        IM-->>Player: TImageP (缓存命中或 ImageLoader 磁盘加载)
        Player-->>Visitor: TImageP (TVectorImage / TRasterImage / TToonzImage / TMeshImage)
        alt 矢量图 TVectorImage
            Visitor->>Visitor: flushRasterImages() -> tglDraw(rd, vi)
        else 光栅图 TRasterImage / TToonzImage
            Visitor->>Visitor: 压入 m_nodes 延迟批量合成
        end
    end
    Caller->>Visitor: flushRasterImages() (TRop::quickPut + glDrawPixels / QPainter)
```

---

### 4.3 撤销/重做与状态通知机制

#### 4.3.1 `TUndo` / `TUndoManager`（位于 `tnzcore`）

接口定义在 `toonz/sources/include/tundo.h`，实现位于 `toonz/sources/common/tcore/tundo.cpp`：

```cpp
class DVAPI TUndo {
public:
  bool m_isLastInBlock = true;
  bool m_isLastInRedoBlock = true;
  virtual ~TUndo() {}
  virtual int getSize() const = 0;
  virtual void undo() const = 0;
  virtual void redo() const = 0;
  virtual void onAdd() {}
  virtual QString getHistoryString() { return QObject::tr("Unidentified Action"); }
  virtual int getHistoryType() { return 0; }
};

class DVAPI TUndoManager final : public QObject {
  Q_OBJECT
public:
  static TUndoManager *manager();
  void beginBlock();
  void endBlock();
  void add(TUndo *undo);
  bool undo();
  bool redo();
  void reset();
  void popUndo(int n = -1, bool forward = false);
  void skip();
  void setUndoMemorySize(int memorySyze);
  int getHistoryCount();
  int getCurrentHistoryIndex();
  TUndo *getUndoItem(int index);
Q_SIGNALS:
  void historyChanged();
  void somethingChanged();
};
```

机制要点：

- `TUndoManager::add(TUndo*)` 接收堆分配对象并取得所有权；内部 `doAdd` 会先丢弃 redo 分支（`discardRedoHistory`），然后按 `count > 100` 或 `memorySize + undo->getSize() > m_undoMemorySize` 从队首弹出旧 Undo 并 `delete`；随后将新 Undo 压入并 `m_current = m_undoList.end()`，同步发出 `historyChanged()`，调用 `undo->onAdd()`，再发出 `somethingChanged()`（注意 `add` 后马上 `onAdd()`，所以有些命令会在构造 Undo 时先修改模型、`onAdd` 只做初始化；也有命令依赖 `onAdd()` 执行实际首轮操作，二次开发需要理解你所用命令的模式）。
- `beginBlock()`/`endBlock()` 用于把多个 `TUndo` 合并为 `TUndoBlock`；`TUndoScopedBlock` RAII 封装可用；`endBlock()` 时若块内非空会设置 `m_isLastInBlock`（第一个元素为 true）与 `m_isLastInRedoBlock`（最后一个元素为 true），然后作为一个整体入栈并 emit `historyChanged()`。这就是为什么 `fxcommand.cpp` 大量使用 `if (m_isLastInBlock) m_xshHandle->notifyXsheetChanged();` 来在分组块中只在最后一次通知 UI。
- `undo()` 从 `m_current` 向前遍历，逐条调用 `undo()` 并 emit `historyChanged()`；若 Undo 内调用 `TUndoManager::manager()->skip()`，当前条目执行完后会继续执行前一条；`redo()` 对称向后执行。`undo()`/`redo()` 期间 `m_inUndoRedo=true`，重复进入直接返回 `false`。
- `getSize()` 必须返回该 Undo 所占用内存的近似字节数，影响历史裁剪与 `setUndoMemorySize` 预算（单位 MB）；保存大图或大量单元格时务必按实际负载估算，否则会过早丢失历史或占用过多内存。
- `getHistoryString()` 用于 History 面板显示，中文/本地化可用 `QObject::tr(...)`；`getHistoryType()` 返回 `HistoryType` 枚举（定义在 `toonz/sources/include/historytypes.h`：`Unidentified`、`BrushTool`、`EraserTool`、`FillTool`、`PaintBrushTool`、`AutocloseTool`、`GeometricTool`、`ControlPointEditorTool`、`EditTool_Move`、`FingerTool`、`Fx`、`Schematic`、`Palette`、`Xsheet`、`FilmStrip`）。

`toonzlib` 内典型 Undo 实现位置：

- `toonz/sources/toonzlib/tstageobjectcmd.cpp`：`NewCameraUndo`、`NewPegbarUndo`、`SetActiveCameraUndo`、`RemoveSplineUndo`、`NewSplineUndo`、`SplineLinkUndo`、`RemoveColumnsUndo`、`UndoGroup`、`UndoUngroup`、`UndoRenameGroup`、`UndoStatusChange`、`SetAttributeUndo`、`ResetOffsetUndo`、`ResetCenterAndOffsetUndo`、`SetHandleUndo`、`SetParentHandleUndo`、`SetParentUndo`、`ResetPositionUndo` 等；它们通常保存 `TXsheetHandle*`、`TObjectHandle*` 或 `TStageObject` 的 `addRef` 引用。
- `toonz/sources/toonzlib/fxcommand.cpp`：`FxCommandUndo` 基类及大量 FX/列/连接操作 Undo，集中使用方法级 `m_xshHandle->notifyXsheetChanged()` 与 `m_isLastInBlock`/`m_isLastInRedoBlock`。
- `toonz/sources/toonzlib/palettecmd.cpp`：`ArrangeStylesUndo`、`CreateStyleUndo`、`AddStylesUndo`、`AddPageUndo`、`DestroyPageUndo`、`SetReferenceImageUndo`、`MovePageUndo`、`RenamePaletteStyleUndo` 等。
- `toonz/sources/toonzlib/doubleparamcmd.cpp`：关键帧曲线操作 Undo（`KeyframesUndo`、`RemoveKeyframeUndo`、`EnableCycleUndo` 等）。
- `toonz/sources/toonzlib/studiopalettecmd.cpp`：工作室调色板操作 Undo。
- `toonz/sources/toonzlib/tpalettehandle.cpp`：`AutopaintToggleUndo`，是小型 Undo 的简洁样例。

#### 4.3.2 Handle 体系与 Qt 信号槽

`toonzlib` 中的 Handle 全部是 `QObject` 派生类（在 `toonz/sources/toonzlib/CMakeLists.txt` 的 `MOC_HEADERS` 中注册），由 `toonz` 主程序的 `TApp` 拥有并暴露，secondary 开发者应通过 `TApp::instance()` 或传入的 Handle 指针使用。

| Handle | 主要信号 | 通知方法 | 关键实现细节 |
|---|---|---|---|
| `TSceneHandle` | `sceneSwitched()`、`sceneChanged()`、`castChanged()`、`castFolderAdded(const TFilePath&)`、`nameSceneChanged()`、`preferenceChanged(const QString&)`、`pixelUnitSelected(bool)`、`importPolicyChanged(int)`、`renamePolicyChanged(int)`、`convertPolicyChanged(int)` | `notifySceneChanged(bool setDirty=true)`、`notifySceneSwitched()`、`notifyCastChange()`、`notifyCastFolderAdded(path)`、`notifyNameSceneChange()`、`setDirtyFlag()` | `notifySceneChanged` 发 `sceneChanged` 后按参数置 dirty；`setDirtyFlag(bool)`/`setDirtyFlag()` 状态变化时发 `nameSceneChanged` 更新标题栏；`setScene` 切换时对旧场景用 `QTimer` 延迟 3 秒 `delete oldscene`，避免延迟信号写入已释放场景 |
| `TXsheetHandle` | `xsheetSwitched()`、`xsheetChanged()`、`xsheetSoundChanged()`、`xsheetCameraChange(int)`、`zoomScaleChanged()` | `notifyXsheetChanged()`、`notifyXsheetSwitched()`、`notifyXsheetSoundChanged()`、`changeXsheetCamera(int)`、`notifyZoomScaleChanged(int)` | `setXsheet` 时对旧新摄影表切换调用 `texture_utils::invalidateTextures(m_xsheet)` 后 emit `xsheetSwitched()`；`notifyXsheetChanged` 只 emit 信号，不修改模型 |
| `TXshLevelHandle` | `xshLevelSwitched(TXshLevel*)`、`xshLevelChanged()`、`xshLevelViewChanged()`、`xshLevelTitleChanged()`、`xshCanvasSizeChanged()` | `notifyLevelChange()`、`notifyLevelViewChange()`、`notifyLevelTitleChange()`、`notifyCanvasSizeChange()` | `setLevel` 对旧/新关卡 `addRef/release`，并判断旧关卡是否仍被其它对象持有后 emit `xshLevelSwitched`；析构时 `release()` 当前关卡 |
| `TColumnHandle` | `columnIndexSwitched()` | `notifyColumnIndexSwitched()` | 持有当前 `TXshColumn*` 与列索引；`setColumn` 不增引用，只换指针 |
| `TObjectHandle` | `objectSwitched()`、`objectChanged(bool isDragging)`、`splineChanged()` | `notifyObjectIdChanged(bool)`、`notifyObjectIdSwitched()` | `m_objectId` 是 `TStageObjectId`；`setIsSpline` 切换 spline 编辑；`m_splineImage` 为 `TVectorImage`（手工 `addRef/release`）；`commitSplineChanges()` 把 spline 图像写回 `TStageObjectSpline::setStroke` |
| `TFrameHandle` | `frameSwitched()`、`scrubStarted()`、`scrubStopped()`、`frameTypeChanged()`、`isPlayingStatusChanged()`、`triggerNextKeyframe(QWidget*)`、`triggerPrevKeyframe(QWidget*)` | `setFrame(int)`、`setFid(const TFrameId&)`、`nextFrame`/`prevFrame`/`firstFrame`/`lastFrame`、`setPlaying(bool)`、`scrubColumn`/`scrubXsheet`/`stopScrubbing` | `setFrame` 与 `setFid` 同时维护 `m_frameType`（`SceneFrame`/`LevelFrame`），变化时 emit `frameTypeChanged` 与 `frameSwitched`；`timerEvent` 播放定时器；scrub 使用 `TXshSoundColumn` 与音频设备 |
| `TPaletteHandle` | `paletteSwitched()`、`paletteChanged()`、`paletteTitleChanged()`、`colorStyleSwitched()`、`colorStyleChanged(bool)`、`colorStyleChangedOnMouseRelease()`、`paletteDirtyFlagChanged()`、`paletteLockChanged()` | `notifyPaletteSwitched()`、`notifyPaletteChanged()`、`notifyPaletteTitleChanged()`、`notifyColorStyleSwitched()`、`notifyColorStyleChanged(bool onDragging=true, bool setDirtyFlag=true)`、`notifyPaletteDirtyFlagChanged()`、`notifyPaletteLockChanged()` | 通过私有广播信号（`broadcastPaletteChanged` 等）同步多个 handle；`notifyColorStyleChanged` 会先按 `setDirtyFlag` 置调色板 dirty，再 emit `colorStyleChanged(onDragging)`，非拖拽时再 emit `colorStyleChangedOnMouseRelease()` |
| `TFxHandle` | `fxSwitched()`、`fxChanged()`、`fxPresetSaved()`、`fxPresetRemoved()`、`fxSettingsShouldBeSwitched()` | `notifyFxChanged()`、`notifyFxPresetSaved()`、`notifyFxPresetRemoved()`、`onFxNodeDoubleClicked()` | `setFx(fx, doSwitchFxSettings=true)` 对 FX 做 `addRef/release`，相同指针直接返回；切换后 emit `fxSwitched()`，按需 emit `fxSettingsShouldBeSwitched()`；析构 `release()` |
| `TOnionSkinMaskHandle` | `onionSkinMaskChanged()`、`onionSkinMaskSwitched()` | `notifyOnionSkinMaskChanged()`、`setOnionSkinMask` | `setOnionSkinMask` 总是 emit `onionSkinMaskSwitched()`；`clear()` 清空但不 emit 信号 |

Qt 连接模式（以 `toonz/sources/toonz/sceneviewer.cpp` 为例，帮助理解“UI 如何异步消费 Handle 信号”）：

- `TSceneHandle::sceneSwitched` → `SceneViewer::onSceneChanged`
- `TSceneHandle::sceneChanged` → `SceneViewer::onSceneChanged`
- `TFrameHandle::frameSwitched` → `SceneViewer::onFrameSwitched`
- `TPaletteHandle::colorStyleChanged` → `update()`（lambda）
- `TXshLevelHandle::xshLevelChanged` → 视图/标题刷新
- `TXshLevelHandle::xshCanvasSizeChanged` → 画布尺寸刷新
- `TXshLevelHandle::xshLevelSwitched` → 切换关卡相关状态
- `TXsheetHandle::xsheetChanged` → `SceneViewer::onXsheetChanged`（清缓存并重绘）
- `TXsheetHandle::xsheetSwitched` → lambda `update()`

`toonzlib` 内的两套通知并存：

1. **Qt Handle 信号**：由 `TApp` 持有的 Handle 发出，是 UI Widget 的主要刷新源；`toonzlib` 自身不会自动在所有模型修改时 emit 这些信号，需要命令代码/上层显式调用 `notifyXsheetChanged()` 等。
2. **旧观察者/通知器**：`TXsheet::setCell`、`removeCells`、`insertColumn`、`removeColumn`、`moveColumn` 会调用 `TNotifier::instance()->notify(TXsheetChange())` 或内部 `TXsheet::notify(TXsheetColumnChange)`（后者只交给 `m_observer`，通常是 `toonz/expressionreferencemanager.cpp` 中的 `ExpressionReferenceManager`）。`TNotifier` 还维护 `m_dirtyFlag`，部分旧代码通过 `TNotifier::instance()->getDirtyFlag()` 判断变更。

#### 4.3.3 撤销与通知协作时序

```mermaid
sequenceDiagram
    participant UI as toonz UI 命令
    participant Cmd as 命令实现
    participant Model as TXsheet 或 TXshSimpleLevel
    participant UndoMgr as TUndoManager
    participant UndoObj as TUndo 子类
    participant Handle as TXsheetHandle 或 TSceneHandle
    participant View as SceneViewer 与缓存

    UI->>Cmd: 执行编辑动作
    Cmd->>Model: setCell 或 setFrame 等修改
    Cmd->>UndoMgr: add 新建 Undo
    UndoMgr->>UndoObj: onAdd
    UndoMgr-->>UI: historyChanged 与 somethingChanged
    Cmd->>Handle: notifyXsheetChanged 或 notifySceneChanged
    Handle-->>View: xsheetChanged 或 sceneChanged
    View->>View: 清理失效缓存并重绘
    UI->>UndoMgr: undo
    UndoMgr->>UndoObj: undo
    UndoObj->>Model: 恢复旧快照
    UndoObj->>Handle: notifyXsheetChanged 或 notifySceneChanged
    Handle-->>View: 刷新 UI
    UndoMgr-->>UI: historyChanged
    UI->>UndoMgr: redo
    UndoMgr->>UndoObj: redo
    UndoObj->>Model: 重新应用新状态
    UndoObj->>Handle: notifyXsheetChanged 或 notifySceneChanged
```

注意职责分离：**模型修改本身不会触发 Handle 信号**，而 `TUndoManager::add` 也不会自动 emit `xsheetChanged`/`levelChanged`；命令或 Undo 的 `undo()`/`redo()` 必须显式调用对应 Handle 的 `notify...()`。如果只在 `add` 时通知、`undo/redo` 时忘记通知，UI 会与模型脱节；反之如果在 Undo 中直接把 `TUndoManager::manager()->add()` 再调一次，会破坏历史栈。

---

## 5. 关键类与源码文件索引

> 以下路径均已在本仓库中核实存在。建议按“优先阅读方法”顺序结合源码阅读。

### 5.1 场景、工程与资源

| 类/模块 | 头文件 | 源码文件 | 优先阅读的函数/成员 |
|---|---|---|---|
| `ToonzScene` | `toonz/sources/include/toonz/toonzscene.h` | `toonz/sources/toonzlib/toonzscene.cpp` | `load`、`loadNoResources`、`loadTnzFile`、`loadResources`、`save`、`decodeFilePath`、`codeFilePath`、`codeSavePath`、`decodeSavePath`、`loadLevel`、`createNewLevel`、`renderFrame`、`getSavePath` |
| `ChildStack`、`AncestorNode` | `toonz/sources/include/toonz/childstack.h` | `toonz/sources/toonzlib/childstack.cpp` | `openChild`、`closeChild`、`createChild`、`getTopXsheet`、`getAncestor`、`getAncestorAffine` |
| `TLevelSet` | `toonz/sources/include/toonz/levelset.h` | `toonz/sources/toonzlib/levelset.cpp` | `insertLevel`、`removeLevel`、`clear`、`getLevel`、`listLevels`、`loadData`、`saveData`、`setSaveSet` |
| `TProject`、`TProjectManager` | `toonz/sources/include/toonz/tproject.h` | `toonz/sources/toonzlib/tproject.cpp` | `TProject::load`/`save`/`decode`/`getFolder`、`TProjectManager::loadSceneProject`、`getCurrentProject`、`initializeScene`、`createStandardProject` |
| `TSceneProperties` | `toonz/sources/include/toonz/sceneproperties.h` | `toonz/sources/toonzlib/sceneproperties.cpp` | `loadData`/`saveData`、`getOutputProperties`、`getPreviewProperties`、`getCleanupParameters`、`getCameras`、`getCellMarks`、`getColorFilters` |
| `TOutputProperties` | `toonz/sources/include/toutputproperties.h` | `toonz/sources/toonzlib/outputproperties.cpp` | `getRenderSettings`/`setRenderSettings`、`getRange`/`setRange`、`getPath`、`getFileFormatProperties` |
| `SceneResources`、`SceneLevel`、`ScenePalette`、`SceneSound`、`ResourceImporter`、`ResourceCollector` | `toonz/sources/include/toonz/sceneresources.h` | `toonz/sources/toonzlib/sceneresources.cpp` | `SceneResources::getResources`、`save`、`updatePaths`、`rollbackPaths`、`commit`、`getDirtyResources`、`accept`；`SceneLevel::save`/`isDirty`；`ResourceImporter::process` |
| `LevelProperties`、`LevelOptions` | `toonz/sources/include/toonz/levelproperties.h` | `toonz/sources/toonzlib/levelproperties.cpp` | `options`、`setDirtyFlag`/`getDirtyFlag`、`setDpiPolicy`/`setDpi`、`setSubsampling`、`setDoPremultiply` |
| `FilePathProperties` | `toonz/sources/include/toonz/filepathproperties.h` | `toonz/sources/toonzlib/filepathproperties.cpp` | `useStandard`、`saveData`/`loadData` |
| `ToonzFolder` | `toonz/sources/include/toonz/toonzfolders.h` | `toonz/sources/toonzlib/toonzfolders.cpp` | `getCacheRootFolder`、`getProfileFolder`、`getProjectsFolders`、`getModuleFile` |

### 5.2 摄影表、列与关卡

| 类/模块 | 头文件 | 源码文件 | 优先阅读的函数/成员 |
|---|---|---|---|
| `TXsheet` | `toonz/sources/include/toonz/txsheet.h` | `toonz/sources/toonzlib/txsheet.cpp` | `getCell`/`setCell`/`setCells`、`insertCells`/`removeCells`/`clearCells`、`insertColumn`/`removeColumn`/`moveColumn`/`touchColumn`、`exposeLevel`、`updateFrameCount`、`loadData`/`saveData`、`getStageObjectTree`、`getFxDag`、`checkCircularReferences` |
| `TXsheet::TXsheetImp`（内部） | 无公共头文件 | `toonz/sources/toonzlib/txsheet.cpp` | `m_columnSet`、`m_pegTree`、`m_fxDag`、`m_handleManager`、`m_expRefMonitor`、`m_columnFans`、`m_mixedSound` |
| `TXshColumn`、`TXshCellColumn` | `toonz/sources/include/toonz/txshcolumn.h` | `toonz/sources/toonzlib/txshcolumn.cpp` | `createEmpty`、`toColumnType`、`ColumnType`、`canBeParent`、`isLocked`/`isMask`/`isCamstandVisible`/`isPreviewVisible`；`TXshCellColumn::getCell`/`setCell`/`setCells`/`insertEmptyCells`/`removeCells`/`clearCells`/`getRange`/`getMaxFrame`/`saveCellMarks` |
| `TXshCell` | `toonz/sources/include/toonz/txshcell.h` | `toonz/sources/toonzlib/txshcell.cpp` | `m_level`、`m_frameId`、`isEmpty`、`getImage`、`getSimpleLevel`/`getChildLevel`/`getPalette` |
| `TXshLevelColumn` | `toonz/sources/include/toonz/txshlevelcolumn.h` | `toonz/sources/toonzlib/txshlevelcolumn.cpp` | `loadData`/`saveData`、`canSetCell`、`getLevelColumnFx`、`setNumbers` |
| `TXshSoundColumn`、`ColumnLevel` | `toonz/sources/include/toonz/txshsoundcolumn.h` | `toonz/sources/toonzlib/txshsoundcolumn.cpp` | `loadData`/`saveData`、`mixingTogether`、`play`/`stop`/`scrub`、`updateFrameRate`、`setVolume` |
| `TXshSoundTextColumn` | `toonz/sources/include/toonz/txshsoundtextcolumn.h` | `toonz/sources/toonzlib/txshsoundtextcolumn.cpp` | `createSoundTextLevel`、`loadData`/`saveData` |
| `TXshPaletteColumn` | `toonz/sources/include/toonz/txshpalettecolumn.h` | `toonz/sources/toonzlib/txshpalettecolumn.cpp` | `getPaletteColumnFx`、`setFx`、`loadData`/`saveData` |
| `TXshZeraryFxColumn` | `toonz/sources/include/toonz/txshzeraryfxcolumn.h` | `toonz/sources/toonzlib/txshzeraryfxcolumn.cpp` | `getZeraryColumnFx`、`setCell`/`setCells`、`loadData`/`saveData` |
| `TXshMeshColumn` | `toonz/sources/include/toonz/txshmeshcolumn.h` | `toonz/sources/toonzlib/txshmeshcolumn.cpp` | `canSetCell`、`loadData`/`saveData` |
| `ColumnFan` | `toonz/sources/include/toonz/columnfan.h` | `toonz/sources/toonzlib/columnfan.cpp` | `activate`/`deactivate`/`isActive`、`rollLeftFoldedState`/`rollRightFoldedState`、`saveData`/`loadData` |
| `TXshNoteSet`、`NavigationTags` | `toonz/sources/include/toonz/txshnoteset.h`、`toonz/sources/include/toonz/navigationtags.h` | `toonz/sources/toonzlib/txshnoteset.cpp`、`toonz/sources/toonzlib/navigationtags.cpp` | `addNote`/`removeNote`、`addTag`/`removeTag`、`loadData`/`saveData` |
| `TXshLevel` | `toonz/sources/include/toonz/txshlevel.h` | `toonz/sources/toonzlib/txshlevel.cpp` | `getType`、`getScene`、`getHookSet`、`getSimpleLevel` 等 downcast、`setName`、`loadData`/`saveData` 纯虚接口 |
| `TXshSimpleLevel` | `toonz/sources/include/toonz/txshsimplelevel.h` | `toonz/sources/toonzlib/txshsimplelevel.cpp` | `getFrame`/`getFrameInfo`/`setFrame`、`getFids`/`index2fid`/`fid2index`/`guessIndex`、`setPath`、`setPalette`、`setDirtyFlag`/`touchFrame`、`invalidateFrame`/`invalidateFrames`、`loadData`/`saveData`、`load`/`save`、`getImageId`、`setFrameStatus` |
| `TXshChildLevel` | `toonz/sources/include/toonz/txshchildlevel.h` | `toonz/sources/toonzlib/txshchildlevel.cpp` | `getXsheet`/`setXsheet`、`getFrameCount`、`loadData`/`saveData` |
| `TXshSoundLevel` | `toonz/sources/include/toonz/txshsoundlevel.h` | `toonz/sources/toonzlib/txshsoundlevel.cpp` | `loadSoundTrack`、`getSoundTrack`、`setFrameRate`、`getFrameCount`、`saveData`/`loadData` |
| `TXshPaletteLevel` | `toonz/sources/include/toonz/txshpalettelevel.h` | `toonz/sources/toonzlib/txshpalettelevel.cpp` | `getPalette`/`setPalette`、`getFrameCount`、`load`/`save`、`loadData`/`saveData` |
| `TXshZeraryFxLevel` | `toonz/sources/include/toonz/txshzeraryfxlevel.h` | `toonz/sources/toonzlib/txshzeraryfxlevel.cpp` | `getColumn`、`loadData`/`saveData` |
| `TXshSoundTextLevel` | `toonz/sources/include/toonz/txshsoundtextlevel.h` | `toonz/sources/toonzlib/txshsoundtextlevel.cpp` | `setFrameText`/`getFrameText`、`loadData`/`saveData` |
| `HookSet`、`Hook` | `toonz/sources/include/toonz/hook.h` | `toonz/sources/toonzlib/hook.cpp` | `touchHook`、`addHook`、`getAPos`/`getBPos`/`setAPos`/`setBPos`、`getTrackerRegion`、`saveData`/`loadData` |

### 5.3 舞台对象、特效与渲染

| 类/模块 | 头文件 | 源码文件 | 优先阅读的函数/成员 |
|---|---|---|---|
| `TStageObjectTree` | `toonz/sources/include/toonz/tstageobjecttree.h` | `toonz/sources/toonzlib/tstageobjecttree.cpp` | `getStageObject`、`insertColumn`/`removeColumn`、`insertStageObject`/`removeStageObject`、`swapColumns`、`getCurrentCamera`、`createSpline`、`setHandleManager`、`loadData`/`saveData` |
| `TStageObject` | `toonz/sources/include/toonz/tstageobject.h` | `toonz/sources/toonzlib/tstageobject.cpp` | `getPlacement`、`computeLocalPlacement`、`getZ`/`getSO`、`perspective`、`setParent`/`getParent`、`setCenterAndOffset`、`getParam`、`setPlasticSkeletonDeformation`、`invalidate`、`updateKeyframes`、`saveData`/`loadData` |
| `TStageObjectId` | `toonz/sources/include/toonz/tstageobjectid.h` | 实现于 `toonz/sources/toonzlib/tstageobject.cpp` | `CameraId`/`TableId`/`PegbarId`/`ColumnId`/`SplineId`、`toString`、`toStageObjectId` |
| `TStageObjectSpline` | `toonz/sources/include/toonz/tstageobjectspline.h` | `toonz/sources/toonzlib/tstageobjectspline.cpp` | `getStroke`/`setStroke`、`addParam`/`removeParam`、`saveData`/`loadData` |
| `TCamera` | `toonz/sources/include/toonz/tcamera.h` | `toonz/sources/toonzlib/tcamera.cpp` | `getSize`/`setSize`、`getRes`/`setRes`、`getDpi`、`getStageToCameraRef`/`getCameraToStageRef`、`saveData`/`loadData` |
| `TStageObject::Keyframe`、`TStageObjectParams` | `toonz/sources/include/toonz/tstageobjectkeyframe.h`、`toonz/sources/include/toonz/tstageobject.h` | `toonz/sources/toonzlib/tstageobject.cpp` | `Keyframe` 通道数组、`TStageObjectParams` 的复制/恢复 |
| `Skeleton`、`IKEngine`、`IKSkeleton`、`IKNode` | `toonz/sources/include/toonz/skeleton.h`、`toonz/sources/include/toonz/ikengine.h`、`toonz/sources/include/toonz/ikskeleton.h`、`toonz/sources/include/toonz/iknode.h` | `toonz/sources/toonzlib/skeleton.cpp`、`toonz/sources/toonzlib/ikengine.cpp`、`toonz/sources/toonzlib/ikskeleton.cpp`、`toonz/sources/toonzlib/iknode.cpp` | `Skeleton::build`、`IKEngine::addJoint`/`drag`/`setRoot`、`IKSkeleton::compute` |
| `FxDag` | `toonz/sources/include/toonz/fxdag.h` | `toonz/sources/toonzlib/fxdag.cpp` | `addToXsheet`/`removeFromXsheet`、`addOutputFx`/`removeOutputFx`、`checkLoop`、`isRendered`/`isControl`、`assignUniqueId`、`saveData`/`loadData` |
| `TColumnFx`、`TLevelColumnFx`、`TPaletteColumnFx`、`TZeraryColumnFx`、`TXsheetFx`、`TOutputFx` | `toonz/sources/include/toonz/tcolumnfx.h` | `toonz/sources/toonzlib/tcolumnfx.cpp` | `TColumnFx` 抽象接口、`TLevelColumnFx::setColumn`/`doCompute`/`doGetBBox`/`saveData`/`loadData`、`TZeraryColumnFx::setZeraryFx`、`FX` DAG 连接 |
| `TFxSet` | `toonz/sources/include/toonz/tcolumnfxset.h` | `toonz/sources/toonzlib/tcolumnfxset.cpp` | `addFx`/`removeFx`/`containsFx`、`saveData`/`loadData`、`updateFxLinks` |
| `buildSceneFx`、`getColumnPlacement` | `toonz/sources/include/toonz/scenefx.h` | `toonz/sources/toonzlib/scenefx.cpp` | `buildSceneFx` 重载、`BSFX_Transforms_Enum`、`getColumnPlacement` |
| `PlasticDeformerFx` | `toonz/sources/include/toonz/plasticdeformerfx.h` | `toonz/sources/toonzlib/plasticdeformerfx.cpp` | `doCompute`、`doGetBBox`、`buildTextureData` |
| `Stage::Visitor`、`Stage::VisitArgs`、`Stage::RasterPainter`、`Stage::Picker`、`Stage::OpenGlPainter` | `toonz/sources/include/toonz/stagevisitor.h` | `toonz/sources/toonzlib/stagevisitor.cpp` | `Visitor::onImage`/`onRasterImage`、`RasterPainter::onImage`/`onVectorImage`/`onRasterImage`/`onToonzImage`/`flushRasterImages`/`drawRasterImages`、`Picker::onImage`、`OpenGlPainter::onImage` |
| `Stage::Player` | `toonz/sources/include/toonz/stageplayer.h` | `toonz/sources/toonzlib/stageplayer.cpp` | `Player::image`、`Player::texture`、所有 `m_*` 成员及静态 onion skin 边界 |
| `Stage::visit`、`StageBuilder`、`PlayerSet` | `toonz/sources/include/toonz/stage.h` | `toonz/sources/toonzlib/stage.cpp` | `StageBuilder::addFrame`、`addCellWithOnionSkin`、`addCell`、`addSimpleLevelFrame`、`visit`、`updateOnionSkinSize`、`Stage::visit` 全部重载 |
| `Stage::ToonzCheck`、`CameraTestCheck` 等 | `toonz/sources/include/toonz/stage2.h` | `toonz/sources/toonzlib/stage2.cpp` | `ToonzCheck::instance`、`getChecks`/`toggleCheck`、`CameraTestCheck`、`CleanupPreviewCheck` |
| `ImagePainter::VisualSettings` | `toonz/sources/include/toonz/imagepainter.h` | `toonz/sources/toonzlib/imagepainter.cpp` | `VisualSettings` 字段、`needRepaint`、`paintImage` |
| `ImageManager`、`ImageBuilder` | `toonz/sources/include/toonz/imagemanager.h` | `toonz/sources/toonzlib/imagemanager.cpp` | `bind`/`unbind`、`getImage`/`getInfo`、`invalidate`、`setImage`、`isBound`/`rebind` |
| `ImageLoader`、`ImageRasterizer`、`ImageFiller` | 无公共头文件，位于 `toonz/sources/toonzlib/imagebuilders.h` | `toonz/sources/toonzlib/imagebuilders.cpp` | `ImageLoader::BuildExtData`、`build`/`getInfo`/`invalidate` |
| `texture_utils` | `toonz/sources/include/toonz/textureutils.h` | `toonz/sources/toonzlib/textureutils.cpp` | `getTextureData`、`invalidateTexture`、`invalidateTextures` |
| `MovieRenderer`、`MultimediaRenderer` | `toonz/sources/include/toonz/movierenderer.h`、`toonz/sources/include/toonz/multimediarenderer.h` | `toonz/sources/toonzlib/movierenderer.cpp`、`toonz/sources/toonzlib/multimediarenderer.cpp` | `MovieRenderer::addFrame`/`start`/`getTRenderer`、`MultimediaRenderer` 的 Listener/渲染入口 |

### 5.4 Handle、命令与辅助

| 类/模块 | 头文件 | 源码文件 | 优先阅读的函数/成员 |
|---|---|---|---|
| `TSceneHandle` | `toonz/sources/include/toonz/tscenehandle.h` | `toonz/sources/toonzlib/tscenehandle.cpp` | `setScene`、`notifySceneChanged`/`notifySceneSwitched`、`setDirtyFlag` |
| `TXsheetHandle` | `toonz/sources/include/toonz/txsheethandle.h` | `toonz/sources/toonzlib/txsheethandle.cpp` | `setXsheet`、`notifyXsheetChanged`、`notifyXsheetSwitched` |
| `TXshLevelHandle` | `toonz/sources/include/toonz/txshlevelhandle.h` | `toonz/sources/toonzlib/txshlevelhandle.cpp` | `setLevel`、`getSimpleLevel`、`notifyLevelChange` |
| `TColumnHandle` | `toonz/sources/include/toonz/tcolumnhandle.h` | `toonz/sources/toonzlib/tcolumnhandle.cpp` | `setColumn`/`setColumnIndex`、`notifyColumnIndexSwitched` |
| `TObjectHandle` | `toonz/sources/include/toonz/tobjecthandle.h` | `toonz/sources/toonzlib/tobjecthandle.cpp` | `setObjectId`、`setIsSpline`、`setSplineObject`、`commitSplineChanges` |
| `TFrameHandle` | `toonz/sources/include/toonz/tframehandle.h` | `toonz/sources/toonzlib/tframehandle.cpp` | `setFrame`/`setFid`、`setPlaying`、`scrubColumn`/`scrubXsheet`、`timerEvent` |
| `TPaletteHandle` | `toonz/sources/include/toonz/tpalettehandle.h` | `toonz/sources/toonzlib/tpalettehandle.cpp` | `setPalette`、`setStyleIndex`、`notifyPaletteChanged`、`notifyColorStyleChanged`、`toggleAutopaint` |
| `TFxHandle` | `toonz/sources/include/toonz/tfxhandle.h` | `toonz/sources/toonzlib/tfxhandle.cpp` | `setFx`、`notifyFxChanged`、`getPreviousActionString` |
| `TOnionSkinMaskHandle` | `toonz/sources/include/toonz/tonionskinmaskhandle.h` | `toonz/sources/toonzlib/tonionskinmaskhandle.cpp` | `setOnionSkinMask`、`notifyOnionSkinMaskChanged` |
| `OnionSkinMask` | `toonz/sources/include/toonz/onionskinmask.h` | `toonz/sources/toonzlib/onionskinmask.cpp` | `getAll`、`setMos`/`setFos`、`getMosOpacity`/`getFosOpacity`、Shift & Trace 存取器 |
| `PaletteController` | `toonz/sources/include/toonz/palettecontroller.h` | `toonz/sources/toonzlib/palettecontroller.cpp` | `getCurrentLevelPalette`、`setCurrentPalette`、`assignCleanupPalette` |
| `TNotifier` | `toonz/sources/include/toonz/observer.h` | `toonz/sources/toonzlib/observer.cpp` | `notify(TXsheetChange)`、`notify(TCastChange)`、`getDirtyFlag` |
| `TUndo`、`TUndoManager` | `toonz/sources/include/tundo.h` | `toonz/sources/common/tcore/tundo.cpp` | `TUndo::undo`/`redo`/`getSize`/`getHistoryString`、`TUndoManager::add`/`undo`/`redo`/`beginBlock`/`endBlock` |
| `TSceneProperties` 中清理/采集参数 | `toonz/sources/include/toonz/cleanupparameters.h`、`toonz/sources/include/toonz/captureparameters.h` | `toonz/sources/toonzlib/cleanupparameters.cpp`、`toonz/sources/toonzlib/captureparameters.cpp` | `CleanupParameters` 字段、`loadData`/`saveData`、`CleanupParameters::GlobalParameters` |
| `TCleanupper` | `toonz/sources/include/toonz/tcleanupper.h` | `toonz/sources/toonzlib/tcleanupper.cpp` | `doAutocenter`、`autocenterOnly`、`getResampleValues` |
| `TAutocloser`、`AutocloseSettings` | `toonz/sources/include/toonz/autoclose.h` | `toonz/sources/toonzlib/autoclose.cpp` | `TAutocloser` 构造、`exec`、`draw`、`clearSegmentCache` |
| `ScriptEngine`、`TScriptBinding::Scene`、`TScriptBinding::Level` | `toonz/sources/include/toonz/scriptengine.h`、`toonz/sources/include/toonz/scriptbinding_scene.h`、`toonz/sources/include/toonz/scriptbinding_level.h` | `toonz/sources/toonzlib/scriptengine.cpp`、`toonz/sources/toonzlib/scriptbinding_scene.cpp`、`toonz/sources/toonzlib/scriptbinding_level.cpp` | `ScriptEngine::evaluate`、`Scene::load`/`save`/`setCell`/`getCell`/`insertColumn`/`getLevels`、`Level::getFrame`/`setFrame`/`getFrames` |

---

## 6. 二次开发指南与扩展点

### 6.1 安全修改 Xsheet 与 Level

#### 6.1.1 修改单元格的正确步骤

需要记住 `TXsheet::setCell` 的内部行为（`toonz/sources/toonzlib/txsheet.cpp`）：

1. 对非空单元，按关卡类型映射 `TXshColumn::ColumnType`，调用 `touchColumn(col, type)`。`touchColumn` 在目标列为空且列类型不同时，会先 `removeColumn(col)` 再 `insertColumn(col, type)`（源码注释明确提示这一行为有历史包袱，但属于既有语义）；
2. 取 `getCellColumn()`，若不存在或 `isLocked()` 返回 `false`；`TXshCellColumn::setCell` 失败时若该列原本为空会回滚列；
3. 若该列原本为空且列有 `getFx()`、输出连接数为 0 且不是 `TPaletteColumn`，调用 `getFxDag()->addToXsheet(fx)` 把列 FX 挂到 DAG 末端；
4. 更新 `m_frameCount`（空单元时调用 `updateFrameCount()`，非空且 `row >= m_frameCount` 时直接设为 `row+1`）；
5. 若开启偏好“列名与关卡名联动”，把列名设置为关卡名；
6. 调用 `TNotifier::instance()->notify(TXsheetChange())`——注意它**不会** emit Qt `TXsheetHandle::xsheetChanged`。

因此安全封装示例：

```cpp
#include "toonz/txsheet.h"
#include "toonz/txshcell.h"
#include "toonz/txshsimplelevel.h"
#include "toonz/txsheethandle.h"
#include "toonz/tscenehandle.h"

bool setCellSafe(TXsheet *xsh, TXsheetHandle *xshHandle,
                 TSceneHandle *sceneHandle, int row, int col,
                 TXshSimpleLevel *sl, const TFrameId &fid) {
  if (!xsh || row < 0 || col < 0) return false;

  TXshCell cell;
  if (sl) {
    TXshLevelP levelP(sl);           // 增加引用计数，防止期间关卡被释放
    cell = TXshCell(levelP, fid);
  }

  if (!xsh->setCell(row, col, cell)) return false; // 可能失败：列被锁或类型不符
  xsh->updateFrameCount();                          // 显式刷新帧数，防止边缘状态遗漏
  if (xshHandle)   xshHandle->notifyXsheetChanged();
  if (sceneHandle) sceneHandle->notifySceneChanged();
  return true;
}
```

插入整段单元格时：

```cpp
bool setCellsSafe(TXsheet *xsh, TXsheetHandle *xshHandle,
                  TSceneHandle *sceneHandle, int row, int col, int count,
                  const TXshCell cells[]) {
  if (!xsh || row < 0 || col < 0 || count <= 0) return false;
  if (!xsh->setCells(row, col, count, cells)) return false;
  xsh->updateFrameCount();
  if (xshHandle)   xshHandle->notifyXsheetChanged();
  if (sceneHandle) sceneHandle->notifySceneChanged();
  return true;
}
```

注意：

- `TXsheet::setCells` 当前返回 `true` 后**不会**调用 `TNotifier`（与 `setCell` 不同），所以仍需手动通知 Handle；
- `insertCells`、`removeCells`、`clearCells` 都要求列存在、非锁且是 `TXshCellColumn`；`removeCells` 内部会按需 `updateFrameCount()` 并 notify `TNotifier`，但 `insertCells`/`clearCells` 不会自动 notify；无论调用哪个，UI 侧都应补 `notifyXsheetChanged()`；
- 新增列使用 `TXsheet::insertColumn(int index, TXshColumn::ColumnType type)` 或 `insertColumn(index, new TXshLevelColumn)`。后者将列交给 `TXsheet` 拥有，若传裸指针要保证没有被其它所有者同时释放；
- `removeColumn` 会从 `FxDag` 移除列 FX 并断开所有输出连接，同时移除 `TStageObjectTree` 中对应列 pegbar，再 `notify(TXsheetColumnChange::Remove)`；上层表达式引用可能因列索引变化需要额外处理（`ExpressionReferenceManager` 依赖 `TXsheetColumnChangeObserver`）；
- 编辑子摄影表时，当前 `TXsheet*` 可能来自 `ChildStack`（`scene->getXsheet()`），不要硬编码 `scene->getTopXsheet()`；保存子摄影表时注意 `setSaveSet` 与路径恢复。

#### 6.1.2 修改关卡帧图像与资源脏标记

> 注：以下示例按对应头文件与源码签名核对，仅作调用流程示意，未经独立编译验证。

```cpp
#include "toonz/txshsimplelevel.h"
#include "toonz/txshlevelhandle.h"
#include "toonz/tscenehandle.h"
#include "toonz/txsheethandle.h"
#include "toonz/levelproperties.h"
#include "toonz/textureutils.h"
#include "toonz/imagemanager.h"

void modifyFrameSafe(TXshSimpleLevel *sl, const TFrameId &fid,
                     TXshLevelHandle *levelHandle, TXsheetHandle *xshHandle,
                     TSceneHandle *sceneHandle) {
  if (!sl) return;

  // 第二个参数 true 对应 ImageManager::toBeModified：
  // getFrame 内部会调用 texture_utils::invalidateTexture(sl, fid)
  TImageP img = sl->getFrame(fid, true);
  if (!img) return;

  // 在此修改 img 内容。若 img 是 TVectorImage，修改前请按需加锁：
  // QMutexLocker lock(vi->getMutex());
  // ... 绘制/修改 ...

  sl->setFrame(fid, img);        // 写回 ImageManager，并维护 rasterized/filled 派生 ID
  sl->touchFrame(fid);           // 置 dirty、记录 TContentHistory、使派生缓存失效
  texture_utils::invalidateTexture(sl, fid); // 使 OpenGL 纹理缓存失效

  if (levelHandle) levelHandle->notifyLevelChange();
  if (xshHandle)   xshHandle->notifyXsheetChanged();
  if (sceneHandle) sceneHandle->notifySceneChanged();
}
```

要点：

- `setFrame` 只更新 `m_frames` 与图像缓存绑定，**不会自动设置 dirty flag**；必须调用 `setDirtyFlag(true)` 或 `touchFrame(fid)`。`touchFrame(fid)`（`txshsimplelevel.cpp:313-331`）会置 `dirty` 标志、写入 `TContentHistory` 并使 `rasterized`/`filled` 派生缓存失效，适合绘制/修改类操作；如果只是加载或程序生成新关卡，`setDirtyFlag(true)` 即可。
- **切勿在 `setFrame` + `touchFrame` 之后调用 `sl->invalidateFrame(fid)`**：`TXshSimpleLevel::invalidateFrame`（`txshsimplelevel.cpp:1868-1871`）直接转发至 `ImageManager::invalidate`（`imagemanager.cpp:426-441`），会将 `builder->m_cached = builder->m_modified = false` 并调用 `TImageCache::instance()->remove(id)`，导致刚写入的内存修改被丢弃。`invalidateFrame` 仅适用于磁盘源文件被外部修改时强制重载。
- 直接修改缓存的 `TImageP` 前必须使用 `toBeModified` 语义；若 `ImageManager` 中当前条目已缓存为未修改状态，`getFrame(fid, false)` 返回的图像不应被修改。
- 若修改的是调色板（`TPalette`/`TColorStyle`），应调用 `TPaletteHandle::notifyColorStyleChanged()` 或 `notifyPaletteChanged()`，并确保调色板 `getDirtyFlag()` 为 true（`TPaletteHandle::notifyColorStyleChanged` 在 `setDirtyFlag=true` 时会置位）；`TXshSimpleLevel::onPaletteChanged()` 会进一步失效 rasterized/filled 图像与纹理缓存（由上层 `TApp` 在调色板变化时调用），自己直接改调色板时需手工处理。
- 对 `TXshPaletteLevel`，修改 `getPalette()` 后同样要置调色板 dirty 并触发 `notifyLevelChange()`/`notifyPaletteChanged()`。
- 对 `TXshSimpleLevel` 的帧元数据变化（`setPath`、`setDpiPolicy`、`setSubsampling`、`setPremultiply` 等）会影响 ImageLoader 与渲染尺寸，修改后应 `setDirtyFlag(true)`，必要时 `invalidateFrames()` 并刷新视图。

#### 6.1.3 `TXshColumn` 锁、状态与通知清单

| 操作 | 是否由模型自动通知 UI | 二次开发应补充 |
|---|---|---|
| `TXsheet::setCell` | 仅 `TNotifier::TXsheetChange` | `xshHandle->notifyXsheetChanged()`、`sceneHandle->notifySceneChanged()` |
| `TXsheet::setCells` | 无 | 同上，并检查返回值为 false 时不要通知 |
| `TXsheet::insertCells`/`clearCells` | 无 | `updateFrameCount()` 视情况调用 + `notifyXsheetChanged()` |
| `TXsheet::removeCells` | `TNotifier::TXsheetChange` | `notifyXsheetChanged()` |
| `TXsheet::insertColumn`/`removeColumn`/`moveColumn` | `TXsheet::notify(TXsheetColumnChange)`（内部 observer） | `xshHandle->notifyXsheetChanged()`；表达式引用管理需 `onColumnChanged` 逻辑 |
| `TXshColumn::lock()`/`setMask()`/`setCamstandVisible()`/`setOpacity()` | 无 | `notifyXsheetChanged()`；若影响渲染同时刷新视图 |
| `TXshSimpleLevel::setFrame`/`touchFrame` | 无 | `notifyLevelChange()`、`notifyXsheetChanged()`、`notifySceneChanged()`；清理 `texture_utils`/`ImageManager` 缓存 |
| `TStageObject` 参数改动 | 参数系统触发 `onChange` 失效缓存，但不发 Qt Handle 信号 | `notifyXsheetChanged()`、`notifySceneChanged()`，必要时 `objectHandle->notifyObjectIdChanged(...)` |
| `TPalette`/`TColorStyle` 改动 | 无 | `paletteHandle->notifyColorStyleChanged()`、`notifyPaletteChanged()`、`notifyLevelChange()`、`notifyXsheetChanged()` |

安装到工程时建议将“修改 + 首次通知”封装成命令函数，并在 Undo 的 `undo()`/`redo()` 中复用同一修改函数，确保模型、缓存、UI 三者一致。

---

### 6.2 编写标准的可撤销操作（`TUndo`）

#### 6.2.1 设计原则

1. **`undo()`/`redo()` 为 `const` 方法**：`TUndo` 接口声明为 `virtual void undo() const = 0; virtual void redo() const = 0;`，因此用于恢复的快照成员一般要么是值类型（`TXshCell`、`TPointD` 等），要么是 `mutable` 成员（如果需要在 undo/redo 中交换状态），或者在 `const` 方法内通过智能指针/句柄间接修改模型。
2. **快照优先用值/智能指针**：`TXshCell` 内含 `TXshLevelP`，可直接保存旧/新单元格；列、关卡、关键帧、FX 用 `TXshColumnP`/`TXshLevelP`/`TFxP`/`TPaletteP`/`TStageObjectP` 等，避免保存裸指针后在 Undo 栈中长期悬空。`TStageObject` 提供 `TStageObject::getParams()`/`assignParams()`/`clone()`，可用于保存/恢复完整舞台对象快照。
3. **模型变更集中到一个 `apply...()` 函数**：避免 `undo()` 与 `redo()` 逻辑漂移；该函数内部负责缓存失效与 Handle 通知。
4. **通知放在 Undo 中，而不是依赖 `TUndoManager`**：`TUndoManager` 只负责栈管理与 `historyChanged`/`somethingChanged`，不会替你发 `xsheetChanged`。
5. **分组操作使用 `TUndoScopedBlock` 或 `beginBlock/endBlock`**：一次用户操作包含多个可撤销修改时，合并为一个历史块，避免 Undo 一次只回退半步。
6. **正确的 `getSize()`**：返回 `sizeof(*this)` 加上动态分配的额外内存（例如完整图像快照、大量 `TXshCell` 数组、`TStageObjectParams` 等）；`TUndoManager` 按 `getSize()` 控制内存上限（默认上限由 `setUndoMemorySize` 设置，且历史条数上限硬编码为 100）。
7. **历史描述与类型**：实现 `getHistoryString()` 与 `getHistoryType()`，`HistoryType::Xsheet`/`Schematic`/`Palette`/`Fx` 等让 History 面板正确分组。
8. **处理 `onAdd()`**：`TUndoManager::add()` 压栈后会立即调用 `onAdd()`；若你的命令在构造 Undo 前已经改完模型，`onAdd()` 可为空；若采用“构造 Undo 后由 `onAdd()` 执行首轮修改”的模式，则 `onAdd()` 应调用与 `redo()` 相同的逻辑。不要两者都执行，否则会改两次。

#### 6.2.2 单元格修改 Undo 示例

```cpp
#include <QObject>
#include "tundo.h"
#include "historytypes.h"
#include "toonz/txsheet.h"
#include "toonz/txshcell.h"
#include "toonz/txsheethandle.h"
#include "toonz/tscenehandle.h"

class SetCellUndo final : public TUndo {
  TXsheetHandle *m_xshHandle;      // TApp 持有，非拥有；场景切换时仍指向当前 handle
  TSceneHandle *m_sceneHandle;     // 可为 nullptr
  TXsheetP m_xsh;                  // 保持摄影表存活，并校验 handle 仍指向同一摄影表
  int m_row, m_col;
  TXshCell m_oldCell, m_newCell;   // 持有 TXshLevelP，避免关卡悬空

  void apply(const TXshCell &cell) const {
    if (!m_xshHandle || m_xshHandle->getXsheet() != m_xsh.getPointer()) return;
    if (!m_xsh->setCell(m_row, m_col, cell)) return;
    m_xsh->updateFrameCount();
    m_xshHandle->notifyXsheetChanged();
    if (m_sceneHandle) m_sceneHandle->notifySceneChanged();
  }

public:
  SetCellUndo(TXsheetHandle *xshHandle, TSceneHandle *sceneHandle,
              int row, int col, const TXshCell &oldCell, const TXshCell &newCell)
      : m_xshHandle(xshHandle)
      , m_sceneHandle(sceneHandle)
      , m_xsh(xshHandle ? xshHandle->getXsheet() : nullptr)
      , m_row(row), m_col(col)
      , m_oldCell(oldCell), m_newCell(newCell) {}

  void undo() const override { apply(m_oldCell); }
  void redo() const override { apply(m_newCell); }

  int getSize() const override {
    // TXshCell 内部仅保存智能指针，无额外大块堆内存
    return sizeof(*this);
  }

  QString getHistoryString() override {
    return QObject::tr("Set Cell  Row %1 Col %2").arg(m_row).arg(m_col);
  }

  int getHistoryType() override { return HistoryType::Xsheet; }
};
```

使用方式（假设本次操作已经通过 `apply` 或 `setCell` 生效）：

```cpp
void replaceCell(TXsheetHandle *xshHandle, TSceneHandle *sceneHandle,
                 int row, int col, const TXshCell &newCell) {
  TXsheet *xsh = xshHandle->getXsheet();
  TXshCell oldCell = xsh->getCell(row, col);
  if (oldCell == newCell) return;
  if (!xsh->setCell(row, col, newCell)) return;
  xsh->updateFrameCount();
  xshHandle->notifyXsheetChanged();
  if (sceneHandle) sceneHandle->notifySceneChanged();
  TUndoManager::manager()->add(
      new SetCellUndo(xshHandle, sceneHandle, row, col, oldCell, newCell));
}
```

这里 `m_xsh` 用 `TXsheetP` 保存，如果用户在 Undo 前切换了场景，`undo()` 会通过 `m_xshHandle->getXsheet() != m_xsh.getPointer()` 检查并跳过，避免作用到错误场景。若要支持跨场景 Undo，需保存并恢复场景切换，OpenToonz 正常实现通常会在换场景时清空/重建相关命令历史或由上层保证作用域。

#### 6.2.3 删除/恢复关卡与列的 Undo 模式

`tstageobjectcmd.cpp` 中的 `RemoveColumnsUndo` 展示了列/舞台对象删除恢复模式：删除前将要恢复的对象用智能指针或 `addRef` 保持存活，`undo()` 中把列插回 `TXsheet`（并恢复舞台对象、FX 连接、单元格内容），`redo()` 再次删除；同时使用 `TUndoManager::manager()->add(...)` 入栈，并在每次 `undo`/`redo` 后 `notifyXsheetChanged()`。类似地，`NewCameraUndo` 在构造时持有 `m_stageObject->addRef()`，析构 `release()`，`undo()` 中 `removeStageObject(m_cameraId)`，`redo()` 中 `insertStageObject(m_stageObject)`，然后通知 `m_objHandle` 与 `m_xshHandle`。

二次开发实现删除类 Undo 时建议：

- 删除之前先保存：列对象 `TXshColumnP`、单元格区域 `std::vector<std::vector<TXshCell>>`、舞台对象 id/父级/handle、FX 连接信息；
- 删除后清理 `FxDag` 连接、`TStageObjectTree`、`TColumnSetT`，并同步 `m_frameCount`；
- `undo()` 反序恢复列、单元格、舞台对象父子关系、FX 连接（`FxDag::addToXsheet` 或端口连接），最后 `notifyXsheetChanged()`；
- 若删除涉及 `TXshChildLevel` 或子摄影表，检查 `TXsheet::checkCircularReferences` 避免恢复后形成环。

---

### 6.3 扩展自定义 Column、Stage Visitor 与读写 `.tnz`

#### 6.3.1 扩展自定义 Column

如果业务需要新的列类型（例如专有元数据列、特殊生成列），当前 `TXshColumn::ColumnType` 只有 `eLevelType`、`eSoundType`、`eSoundTextType`、`eZeraryFxType`、`ePaletteType`、`eMeshType`，新增列类型需要成体系修改以下位置：

1. `toonz/sources/include/toonz/txshcolumn.h`：在 `enum ColumnType` 增加枚举；增加 `getXxxColumn()` 虚函数（默认返回 0）；在 `TXshCellColumn` 或其子类中实现对应接口。
2. `toonz/sources/toonzlib/txshcolumn.cpp`：`TXshColumn::createEmpty(int type)` 增加分支；`TXshColumn::toColumnType(int levelType)` 增加关卡类型到列类型的映射；`TXshColumn::canBeParent()` 如需要可返回 `true`。
3. 新列头文件与实现：继承 `TXshCellColumn`（如果基于单元格）或 `TXshColumn`（如果完全是控制列），实现纯虚函数：

```cpp
// toonz/sources/include/toonz/txshmycolumn.h
#pragma once
#include "toonz/txshcolumn.h"

class DVAPI TXshMyColumn final : public TXshCellColumn {
  PERSIST_DECLARATION(TXshMyColumn)

public:
  TXshMyColumn();
  TXshColumn::ColumnType getColumnType() const override;
  TXshColumn *clone() const override;
  bool canSetCell(const TXshCell &cell) const override;

  void loadData(TIStream &is) override;
  void saveData(TOStream &os) override;
};

#ifdef _WIN32
template class DV_EXPORT_API TSmartPointerT<TXshMyColumn>;
#endif
typedef TSmartPointerT<TXshMyColumn> TXshMyColumnP;
```

```cpp
// toonz/sources/toonzlib/txshmycolumn.cpp
#include "toonz/txshmycolumn.h"
#include "toonz/txshcell.h"
#include "tstream.h"

PERSIST_IDENTIFIER(TXshMyColumn, "myColumn")

TXshMyColumn::TXshMyColumn() {}

TXshColumn::ColumnType TXshMyColumn::getColumnType() const {
  return static_cast<TXshColumn::ColumnType>(/* 新枚举值 */);
}

TXshColumn *TXshMyColumn::clone() const {
  TXshMyColumn *col = new TXshMyColumn;
  col->setStatusWord(getStatusWord());
  col->setOpacity(getOpacity());
  col->setColorTag(getColorTag());
  col->setColorFilterId(getColorFilterId());
  col->m_cells = m_cells;
  col->m_first = m_first;
  return col;
}

bool TXshMyColumn::canSetCell(const TXshCell &cell) const {
  return cell.isEmpty() || /* 只接受特定关卡类型 */ false;
}

void TXshMyColumn::loadData(TIStream &is) {
  std::string tagName;
  while (is.openChild(tagName)) {
    if (tagName == "status") { int s = 0; is >> s; setStatusWord(s); }
    else if (tagName == "cells") { /* 参照 TXshLevelColumn 解析 cell */ }
    else if (loadCellMarks(tagName, is)) { /* cellMarks */ }
    is.closeChild();
  }
}

void TXshMyColumn::saveData(TOStream &os) {
  os.child("status") << getStatusWord();
  if (getRange(/* r0, r1 */)) {
    os.openChild("cells");
    // 按需写 cell 标签
    os.closeChild();
  }
  saveCellMarks(os);
}
```

4. `TXsheet::setCell`/`TXsheet::setCells` 中目前根据关卡类型硬编码 `TXshColumn::ColumnType` 映射，需要加入新类型分支（或抽取统一映射函数）；
5. `TXsheet::loadData` 通过 `TPersist` 工厂自动识别 `PERSIST_IDENTIFIER` 的标签名（如 `myColumn`），无需在 `TXsheet::loadData` 中硬编码标签；`TXsheet::saveData` 只输出索引小于 `getFirstFreeColumnIndex()` 的列；
6. 如果列需要参与渲染，必须提供 `TFx* getFx()`（通常类似 `TXshLevelColumn` 持有 `TXshLevelColumnFx` 的派生 FX）或自定义 `TColumnFx` 子类，并处理 `FxDag::addToXsheet`/`removeFromXsheet`；同时在 `StageBuilder::addFrame`/`addCell` 中决定该列是否进入 `Stage::Player`（当前 `StageBuilder` 对 `TXshColumn` 仅按 `getSoundColumn()`、`isMask()`、可见性、`getColumnType()` 隐式处理，新增渲染列需要改 `stage.cpp`）；
7. 如果要引入新关卡类型，还需扩展 `toonz/sources/include/toonz/txshleveltypes.h` 的 `TXshLevelType` 位掩码、`TXsheet::setCell`/`setCells` 的类型分支、`TXshLevel` downcast 接口、`TXshCell::getXxxLevel()`、`StageBuilder::addCell` 的关卡处理、`ToonzScene::loadLevel`/`createNewLevel` 的类型分派，以及 `SceneResources::getResources` 的资源包装；
8. 迁移兼容：新增持久化标签要考虑旧 `.tnz` 的版本号（`ToonzScene::setVersionNumber`/`TIStream::getVersion`）；反序列化未知标签通常在对应 `loadData` 中抛 `TException`，因此旧版本不会遇到新标签，但新版本打开旧文件必须容忍旧格式（可参考 `TStageObject::loadData` / `TXshSimpleLevel::loadData` 对旧字段的兼容处理）。

最小侵入的替代方案：如果只是为普通图像列附加业务数据，优先考虑扩展现有 `TXshLevelColumn` 的附加标签或利用 `TStageObject`/`TPalette`/场景扩展数据，而不是引入新列类型，以减少 `TXsheet`、`StageBuilder`、`FxDag` 等多处联动修改。

#### 6.3.2 自定义 `Stage::Visitor`

`Stage::Visitor` 是只读遍历场景的标准扩展点，适用于导出图像/包围盒/元数据、生成缩略图、自定义分析等。接口（`toonz/sources/include/toonz/stagevisitor.h`）：

```cpp
class DVAPI Visitor {
public:
  const ImagePainter::VisualSettings &m_vs;
  Visitor(const ImagePainter::VisualSettings &vs) : m_vs(vs) {}
  virtual ~Visitor() {}

  virtual void onImage(const Player &player) = 0;
  virtual void onRasterImage(TRasterImage *ri, const Stage::Player &data) = 0;
  virtual void enableMask() = 0;
  virtual void disableMask() = 0;
  virtual void beginMask() = 0;
  virtual void endMask() = 0;
};
```

自定义 Visitor 示例（统计/导出每帧可见 Player 的图像与变换）：

```cpp
#include "toonz/stagevisitor.h"
#include "toonz/stageplayer.h"
#include "toonz/toonzscene.h"
#include "toonz/txsheet.h"
#include "toonz/onionskinmask.h"

class CollectVisitor final : public Stage::Visitor {
public:
  CollectVisitor(const ImagePainter::VisualSettings &vs) : Stage::Visitor(vs) {}

  void onImage(const Stage::Player &player) override {
    if (!player.m_sl) return; // 子摄影表的子表内容通常已被 StageBuilder 展开

    TImageP img = player.image();
    if (!img) return;

    // 最终图像到世界/视图的变换：
    // TAffine aff = player.m_placement * player.m_dpiAff;
    // 结合 m_vs 中的相机视图变换与 DPI 进行处理
    record(player.m_sl, player.m_fid, player.m_placement * player.m_dpiAff);
  }

  void onRasterImage(TRasterImage *ri, const Stage::Player &player) override {
    // 仅在调用方直接构造位图 Player 时使用；Stage::visit 通常走 onImage
    recordRaster(ri, player);
  }

  void beginMask() override {}
  void endMask() override {}
  void enableMask() override {}
  void disableMask() override {}

private:
  void record(TXshSimpleLevel *sl, const TFrameId &fid, const TAffine &aff) {}
  void recordRaster(TRasterImage *ri, const Stage::Player &p) {}
};
```

调用示例：

```cpp
#include "toonz/imagepainter.h"

void visitSceneForExport(ToonzScene *scene, TXsheet *xsh, int row, int col) {
  ImagePainter::VisualSettings vs;  // 生命周期必须覆盖访问过程，因为 Visitor 只保存 const 引用
  // 按需设置 vs.m_showBBox、vs.m_plasticVisualSettings 等

  OnionSkinMask osm;                // 或者来自 TOnionSkinMaskHandle
  Stage::VisitArgs args;
  args.m_scene       = scene;
  args.m_xsh         = xsh;
  args.m_row         = row;
  args.m_col         = col;
  args.m_osm         = &osm;
  args.m_camera3d    = false;
  args.m_isPlaying   = false;
  args.m_onlyVisible = false;
  args.m_checkPreviewVisibility = false;
  args.m_currentFrameId = xsh->getCell(row, col).getFrameId();

  CollectVisitor visitor(vs);
  Stage::visit(visitor, args);
}
```

注意事项：

- `Stage::Visitor::m_vs` 是 `const ImagePainter::VisualSettings&`，必须在 `Stage::visit` 全程存活；不要传临时对象。
- `onImage` 内调用 `player.image()` 会请求 `ImageManager` 按需解码图像；若只需元数据可考虑直接访问 `player.m_sl->getFrameInfo(...)`，避免全分辨率解码。
- `StageBuilder` 只保证按合成顺序回调；任何渲染/导出必须考虑 `player.m_masks`（遮罩在 `StageBuilder::visit` 中通过 `beginMask`/`endMask`/`enableMask`/`disableMask` 提前回调，新 Visitor 至少要实现空操作）。
- 如果需要完整的相机变换/透视，`StageBuilder` 已经把相机透视合入 `player.m_placement`；`m_dpiAff` 是关卡 DPI 到 `Stage::inch` 标准坐标的缩放，自行导出时务必与 `m_placement` 组合。`Stage::OpenGlPainter` 在 3D 相机模式还额外用 `player.m_z` 做深度平移，2D 导出通常忽略该深度或按需投影。
- 不要在自定义 Visitor 中直接使用 `Stage::RasterPainter`，它需要活动 OpenGL 上下文且与内部 `m_nodes` 状态耦合；若要复用渲染逻辑，根据是否需要离屏 GL 选择 `ToonzScene::renderFrame`、`TOfflineGL` + `Stage::RasterPainter` 或 `MovieRenderer`。
- `Stage::VisitArgs` 在 x64 下支持 `m_liveViewImage`、`m_lineupImage`、`m_liveViewPlayer`、`m_lineupPlayer` 用于 stop-motion 合成，自定义 Visitor 走 `Stage::visit` 时会自动收到 `onRasterImage` 形式的 live view 图像。

#### 6.3.3 脱离 GUI 编程读写与批处理 `.tnz`

> 参考现有批处理程序：`toonz/sources/tcomposer/tcomposer.cpp`、`toonz/sources/tconverter/tconverter.cpp`。`tcomposer` 使用 `QApplication`，`tconverter` 在 Linux/FreeBSD 下使用 `QGuiApplication`（非 Linux/macOS 平台按需 `QCoreApplication`），因为 Qt 对象、图像/GL/音频及部分图像编解码依赖 Qt 应用对象或平台初始化。

最小批处理骨架：

```cpp
#include <QApplication>
#include "toonz/toonzscene.h"
#include "toonz/tproject.h"
#include "toonz/txsheet.h"
#include "toonz/txshsimplelevel.h"
#include "toonz/txshcell.h"
#include "toonz/filepathproperties.h"
#include "toonz/sceneresources.h"
#include "toonz/tscenehandle.h"
#include "toonz/txsheethandle.h"
#include "toonz/txshlevelhandle.h"

int runBatch(const TFilePath &srcPath, const TFilePath &dstPath) {
  TProjectManager *pm = TProjectManager::instance();

  // 1) 找到场景所属工程。ToonzScene::loadNoResources 内部也会查找，
  //    但这里先显式获取用于检查失败并设置 TFilePath 的解析属性。
  bool notFound = false;
  std::shared_ptr<TProject> project = pm->loadSceneProject(srcPath, &notFound);
  if (!project) return 1;

  FilePathProperties *fpProp = project->getFilePathProperties();
  TFilePath::setFilePathProperties(
      fpProp->useStandard(), fpProp->acceptNonAlphabetSuffix(),
      fpProp->letterCountForSuffix(), fpProp->noSeparatorFormatAllowed());

  // 2) 构建场景对象；如果只需要直接 load，load 内部会重新解析工程。
  ToonzScene scene;
  scene.setProject(project);

  try {
    scene.load(srcPath, false); // loadNoResources + loadResources，不显示进度对话框
  } catch (const TException &e) {
    return 2;
  }

  TXsheet *xsh = scene.getXsheet();
  if (!xsh) return 3;

  // 3) 通过 Domain API 修改。若需触发 GUI 同步，可自行构造/使用 Handle；
  //    纯批处理不连接 Handle 时也不影响场景数据本身。
  //    例如读取第一列第一行单元格：
  TXshCell cell = xsh->getCell(0, 0);
  TXshSimpleLevel *sl = cell.getSimpleLevel();

  // 修改单元格示例：
  // if (sl) {
  //   TXshLevelP levelP(sl);
  //   xsh->setCell(1, 0, TXshCell(levelP, TFrameId(1)));
  // }
  xsh->updateFrameCount();

  // 4) 若修改了关卡/调色板内容，先让 SceneResources 保存资源；
  //    否则只保存 .tnz 不会写关卡文件。
  // 注意：SceneResources::save 会临时改写 scene 路径，成功后 commit 防止析构回滚。
  // SceneResources resources(&scene, nullptr);
  // if (!resources.save(dstPath, false)) return 4;
  // resources.updatePaths();
  // resources.commit();

  // 5) 保存 .tnz。saveSceneIcon=false 避免 GUI/图标生成和 OpenGL 依赖。
  try {
    scene.save(dstPath, nullptr, false);
  } catch (...) {
    return 5;
  }
  return 0;
}

int main(int argc, char **argv) {
  QApplication app(argc, argv); // 需要导入/导出依赖 Qt 图像/GL/音频时建议 QApplication
  // 设置 TOONZROOT / OpenToonz 环境变量与资源路径由 TEnv/ToonzFolder 负责，
  // 需保证运行环境能找到 stuff 目录与标准资源。
  return runBatch(TFilePath(argv[1]), TFilePath(argv[2]));
}
```

批处理注意事项：

- **先初始化环境**：`TEnv` 的应用名/根目录、`TPluginManager`、标准 FX 库（如果使用 FX 渲染/`buildSceneFx`，需要链接并加载 `tnzstdfx`/`colorfx`）、字体/图像格式支持等由启动环境初始化；只读写 `.tnz` 并做简单单元格修改时依赖较少，但 `TFilePath` 解析与 `TProjectManager` 仍需要正确的工作目录和资源根目录。
- **`load()` 会加载所有关卡信息与资源**：`loadNoResources()` 仅解析 `.tnz`、不读取关卡图像数据；之后 `loadResources()` 会 `level->load()` 读取每个关卡的头信息/帧表（`ImageLoader` 允许帧图像延迟解码，真正读像素发生在 `getFrame`/渲染时）。如果只需要改结构/复制场景，使用 `loadNoResources()` 可以减少 IO。
- **工程路径属性**：`TFilePath` 的序列号解析规则由工程 `FilePathProperties` 决定；在 `TProjectManager::getCurrentProject()` 或 `TProjectManager::loadSceneProject` 后，按 `tcomposer.cpp` 的做法调用 `TFilePath::setFilePathProperties(...)`，否则连续帧文件可能被误判为单帧或反之。
- **保存到不同工程/目录**：`ToonzScene::decodeFilePath` 依赖当前 `m_project` 与 `m_scenePath`；若把场景另存到另一工程，需要用 `ResourceImporter`/`SceneResources::accept(&importer)` 改写资源路径并设置目标工程，再 `scene.save`，否则关卡路径别名可能仍指向旧工程。`SceneResources::save` 内部会临时设置场景路径再恢复，因此调用后要按需 `updatePaths()` 并 `commit()`。
- **无 GUI 时不要调用 GUI 相关路径**：`ToonzScene::save` 默认 `saveSceneIcon=true` 会走 `makeSceneIcon`（依赖 GL/场景图标），批处理应传 `false`；`SceneResources::save` 的 `showWarnings=true` 会调用 `DVGui::warning`，批处理应传 `false`；`RasterPainter`/`OpenGlPainter` 需要 OpenGL 上下文与正确的线程（见下文）。
- **Handle 与全局缓存**：纯数据处理可以只使用模型 API；如果要在同一进程内嵌入主程序并需要通知 UI，确保 Handle 在主线程并且使用正确的 `TApp::instance()` 当前对象。批处理结束后应释放 `ToonzScene`（或让局部变量析构），并注意 `ImageManager`/`TImageCache` 的全局缓存可能仍持有图像；多场景批处理时可调用 `ImageManager::instance()->clear()` 控制内存，但不要误清仍在使用中的关卡图像。
- **脚本方式**：也可以用 `ScriptEngine`/`TScriptBinding::Scene` 在嵌入式 Qt Script 中完成 `scene.load`/`scene.save`/`setCell`/`insertColumn` 等；脚本绑定实现位于 `toonz/sources/toonzlib/scriptbinding*.cpp`，与 C++ 模型操作等价但需初始化脚本引擎和 `QScriptEngine` 环境。

---

### 6.4 常见陷阱与调试建议

#### 6.4.1 SubXsheet 递归与坐标空间

- `StageBuilder` 对子摄影表使用内部的 `m_subXSheetStack`，不是 `ToonzScene::getChildStack()`。子摄影表列中的每个 cell 以 `fid.getNumber()-1` 作为子表行号；子表相机 `childCameraAff` 与 `childCameraZ` 参与 `SubXSheet::m_aff/m_zaff` 计算，核心是 `childCameraZaff = childCameraAff * TScale((1000 + childCameraZ) / 1000)` 与 `invChildCameraZaff`；递归层级由 `m_currentXsheetLevel` 与 `m_xsheetLevel` 控制。自定义遍历/编辑时不要直接用顶层 xsheet 的坐标假设子表内容的位置。
- `StageBuilder::addCell` 中 `storePlayer = sl || (childLevel && plastic deform && mesh parent)`：正常子摄影表不生成 `Player`，而是递归展开为简单关卡的 Player；只有在 mesh 形变父级场景下才会给子摄影表生成 `m_sl == nullptr` 的 Player，调用 `player.image()` 会返回空，需要走 `player.texture()` 或 `Stage::Player` 的子表逻辑。
- `TXsheet::checkCircularReferences` 用于阻止子摄影表循环引用；二次开发中手工把 `TXshChildLevel` 插入单元格或移动子表列时，务必先调用 `checkCircularReferences(cellCandidate)`/`checkCircularReferences(columnCandidate)`，否则 `StageBuilder::addFrame` 会无限递归。
- 编辑模式/就地编辑时 `SceneViewer` 会通过 `ChildStack::getAncestor`/`getAncestorAffine` 调整视图变换，并在 `VisitArgs` 中传 `m_xsheetLevel`；自定义预览/导出路径应确认需要的是当前 `ChildStack` 摄影表还是顶层摄影表，不要混淆 `scene->getXsheet()` 与 `scene->getTopXsheet()`。

#### 6.4.2 编码路径未解码导致的“资源丢失”

- 场景/关卡/调色板/声音对象内部保存的是**编码路径**（如 `+drawings/a.pli`、`$scenefolder/b.png`、`+extras/seq1.0001.png`）；任何直接访问磁盘的地方必须先 `scene->decodeFilePath(path)`（或 `TProject::decode`），否则 `TSystem::doesExistFileOrLevel` 会得到错误结果，并可能触发错误的导入/重命名/保存分支。
- 反向操作必须使用 `scene->codeFilePath(actualPath)` 或 `codeSavePath`；直接把绝对路径存入 `TXshSimpleLevel::setPath` 会破坏工程可移植性，且 `SceneResources::isExternPath`/`ResourceImporter` 会将其视为外部资源。
- `TXshSimpleLevel::setPath(path, keepFrames)` 的第二个参数很关键：
  - `keepFrames=false` 会 `clearFrames()` 并重新 `load()`，用于真正改变关卡文件位置后刷新；
  - `keepFrames=true` 只改路径、保留当前帧表与缓存，用于保存/另存时的路径更新或仅是编码路径变化。
  使用错误会导致帧表丢失或仍指向旧图层。
- `codeFilePath` 的优先级受 `Preferences::instance()->getPathAliasPriority()` 影响（`SceneFolderAlias`、`ProjectFolderAliases`、`AutoByScene` 等）；生成路径代码时应调用场景的方法，而不是自己拼接 `+drawings/...`，特别是在 untitled 场景与跨工程另存时。

#### 6.4.3 `TStageObject` 帧缓存失效

- `TStageObject` 的 placement/keyframes 有惰性缓存：`m_lazyData` 记录 `m_time`，`getPlacement(t)` 若 `time == t` 直接返回 `m_absPlacement`；参数由 `TDoubleParam` 变化时通过 `TParamObserver::onChange` 失效缓存，但**直接修改内部字段或通过非参数接口修改状态**（如手工改 `m_center`/`m_offset`、组信息、`setNoScaleZ` 等部分 setter 已调用 `invalidate()`，但自研扩展字段不会自动）后，需要显式调用 `invalidate()`（会递归子对象）或 `TStageObjectTree::invalidateAll()`。
- `TStageObject::setKeyframeWithoutUndo`/直接修改关键帧 map 后，应调用 `updateKeyframes()` 或使 `m_lazyData` 失效；否则 Xsheet 关键帧图标和参数求值可能仍读旧缓存。
- `TStageObject` 的 parent/children 关系改变后（`setParent`、`detachFromParent`、`attachChildrenToParent`、列插入/删除导致重编号），要确保相关子树的缓存失效。`TStageObjectTree::insertColumn`/`removeColumn` 会移动键并调整 `TStageObjectId`，旧缓存对象上保存的 `TStageObjectId` 可能失效；不要在列增删后继续用旧的 id 查对象而不重新获取。
- `StageBuilder` 每次 `Stage::visit` 都新建 `StageBuilder`，不会缓存上一帧的 placement；但 `TStageObject` 内部缓存会跨帧保留，修改场景状态后要保证 `invalidateAll()` 或参数事件能使缓存失效，否则渲染会表现为“改动了但画面没变”。

#### 6.4.4 线程安全与 `TImageCache` / `ImageManager` 交互

- `ImageManager` 文档明确说明其图像缓存是线程安全的，并用 `ImageBuilder::m_imageBuildingLock`（`QReadWriteLock`）保证同一 ID 的多线程请求只构建一次；`TImageCache` 是全局底层缓存。但 `Stage::RasterPainter` 的说明明确要求**活动的 OpenGL 上下文**，同时 `RasterPainter::onImage` 在非 GUI 线程或 `m_vs.m_forSceneIcon` 时跳过 Plastic 变形，原因正是 QOffscreenSurface/GL 上下文线程限制。因此：
  - 渲染/绘制应在 GUI 线程或具有正确 OpenGL 上下文的渲染线程中进行，并按 Qt 线程规则管理上下文；
  - 不要在 worker 线程直接调用 `Stage::RasterPainter`/`OpenGlPainter`/`TPalette::setFrame` 等，除非你完整接管 GL 上下文与锁；
  - 后台加载/校验图像可以调用 `ImageManager::getImage`/`getFrame`（只读），但修改图像必须走 `toBeModified` 并注意 `TImage::getMutex()`（尤其 `TVectorImage`）和 `TPalette::mutex()`。
- `Stage::Player::image()` 会按需触发 `ImageLoader::build()`，可能进行磁盘 IO 和图像解码；不要在已持有图像/关卡内部锁的情况下调用它，避免锁顺序反转。`TLevelColumnFx::doCompute` 对非缓存调色板动画会锁定 `vpalette->mutex()`，周围代码应避免在同线程再次锁同一调色板。
- `TXshSimpleLevel::getFrame(fid, true)` 会调用 `texture_utils::invalidateTexture(this, fid)`，该操作涉及 OpenGL 纹理存储；如果当前没有 GL 上下文或在非 GUI 线程，需确认 `TextureUtils` 的失效操作是否安全（通常仅从线程本地/存储表移除；具体见 `toonz/sources/toonzlib/textureutils.cpp`）。最稳妥的做法是在主线程执行图像修改与 `invalidateTexture`，让渲染线程只读。
- `TUndoManager` 是全局 Qt QObject，`TUndoManager::manager()->add` 会立即 emit 信号（`historyChanged`、`somethingChanged`），且 Qt 信号在跨线程时可能排队到 UI；不要在非 GUI 线程修改场景模型并指望立即与 UI 同步，建议所有模型编辑都回到主线程。
- `TSceneHandle::setScene` 在切换场景时会保留旧场景 3 秒再 `delete`，这是为了避免延迟信号写入已释放对象；但这并不意味着你可以长期缓存旧场景的 Handle/对象指针。如果你要延迟访问场景，应使用 `QPointer` 或保存 `shared_ptr`（`TProject` 可共享，但 `ToonzScene` 不由智能指针管理），并在切换时断开相关连接。

#### 6.4.5 其他高频问题与调试方法

- **只调用 `TUndoManager::add` 却不刷新 UI**：`undo()`/`redo()` 必须调用相关 Handle 的 notify；`TUndoManager::somethingChanged` 不是视图刷新信号，主要用于 History UI/状态栏。可在 `TUndo` 基类中提供一个 `notifyAll()` 辅助方法统一发 `TXsheetHandle`/`TSceneHandle`/`TXshLevelHandle`/`TPaletteHandle` 通知。
- **`TXshColumn::isLocked()` 导致静默失败**：`TXsheet::setCell`/`updateCells`/`removeCells` 等遇到锁定列会直接返回，不抛异常；调试时在 `TXsheet::setCell` 与 `TXshCellColumn::setCell` 打断点，检查列状态位（`<status>` 反序列化值、`lock(false)`）。
- **`touchColumn` 悄悄替换列类型**：目标列为空且类型不匹配时会 remove/insert 重建列，导致列指针变化、FX 连接重建、列上的自定义状态丢失；若需要保留列元数据，先确保列非空或手工构造正确类型列再插入。
- **`TXsheet::saveData` 只保存到 `getFirstFreeColumnIndex()`**：在最后一个非空列之后插入的空列不会被保存；若新增列类型没有单元格内容但必须持久化，当前保存逻辑会漏掉它，需要调整 `getFirstFreeColumnIndex()` 相关保存条件或保证其空列也位于保存范围内（本仓库默认行为如此，扩展时需注意）。
- **`SceneResources` 的提交语义**：`SceneResources resources(...); resources.save(...);` 后若忘记 `resources.commit()`，析构时 `rollbackPaths()` 会把资源路径恢复；忘记 `updatePaths()` 时 untitled 场景另存后的资源路径映射可能不一致。
- **`TProjectManager` 与 Sandbox**：未明确设置工程时，`getCurrentProjectPath()` 回退到 `SandboxProjectName`；批处理或测试要显式 `loadSceneProject`/`setCurrentProjectPath`，否则资源目录、`+drawings` 解析会指向 Sandbox。`TProjectManager::createSandboxIfNeeded()` 可确保 Sandbox 存在。
- **调试断点建议**：
  - 场景加载/保存：`ToonzScene::loadNoResources`、`ToonzScene::loadTnzFile`、`ToonzScene::save`、`TProjectManager::loadSceneProject`、`TXsheet::loadData`/`saveData`、`TLevelSet::loadData`/`saveData`、`SceneResources::save`；
  - Xsheet 修改：`TXsheet::setCell`、`TXsheet::touchColumn`、`TXsheet::insertColumn`/`removeColumn`、`TXshCellColumn::setCell`、`TXsheet::updateFrameCount`；
  - 渲染/可见性问题：`Stage::visit`、`StageBuilder::addFrame`、`StageBuilder::addCell`、`StageBuilder::addCellWithOnionSkin`、`Stage::Player::image`、`Stage::RasterPainter::onImage`/`flushRasterImages`、`TPalette::setFrame` 调用点；
  - UI 不同步：在 `TXsheetHandle::notifyXsheetChanged`、`TSceneHandle::notifySceneChanged`、`TXshLevelHandle::notifyLevelChange`、`TPaletteHandle::notifyColorStyleChanged` 下断点，确认命令/Undo 路径是否调用；
  - 调试构建下可使用 `StageBuilder::dumpPlayerSet`/`dumpAll`（仅在 `#ifdef _DEBUG` 中编译于 `stage.cpp`）输出每帧 Player 列表、z 与遮罩结构；`TXsheet`/`TStageObjectTree` 的 `checkIntegrity()`（NDEBUG 关闭）也能在调试构建中暴露 pegbar 编号与父子关系错误；
  - 日志可使用 `toonz/sources/include/toonz/logger.h` 的 `TLogger`，它在 toonzlib 中有实现 `toonz/sources/toonzlib/logger.cpp`；也可以直接通过 `TStream`/`TOStream` 序列化局部对象到临时文件检查标签结构。
- **版本兼容**：`.tnz` 版本号在 `ToonzScene::loadTnzFile` 中由 `TIStream::setVersion` 传给各 `loadData`；`TStageObject` 对 `< 1.15` 的 handle 坐标做 `convertTo4InchCenterUnits`，`FX DAG` 对 `< 1.16` 重新分配 FX ID，`ToonzScene` 对旧 `<tab>`/`<levels>` 根标签有兼容逻辑。自定义持久化代码在读取新标签前应先判断 `is.getVersion()`，写入时通过 `PERSIST_IDENTIFIER` 注册新对象类型，并确保 `TPersist::getDeclaration()` 可用（`PERSIST_DECLARATION` 宏生成）。
