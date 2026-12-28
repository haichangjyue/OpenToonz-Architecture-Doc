# OpenToonz `.tnz` 场景文件与 `.tpl` 调色板文件格式规范

> **文档定位**：本文档基于 OpenToonz 源码逐行核实，完整定义自定义流式序列化引擎（`TIStream` / `TOStream`）、场景文件（`.tnz`）与调色板文件（`.tpl`）的词法、语法、版本兼容分支及语义模型，可直接作为实现兼容 Python 解析器（如 `pyopentoonz`）的权威技术规范。

---

## 1. 概述与架构全景

OpenToonz 的核心工程持久化文件均采用同一套基于 `TPersist` 工厂与 `TIStream` / `TOStream` 引擎的**类 XML（XML-like）文本流格式**：

- **`.tnz`（Toonz Scene）**：场景主文件，存储全局属性、相机、输出设置、素材集合（LevelSet）、曝光表（Xsheet）、舞台层级变换树（Pegbars / StageObjectTree）、特效有向无环图（FX DAG）以及内容修改历史。默认以 UTF-8 无 BOM 纯文本写出，行缩进为每层 2 空格（`TOStream::cr()`）。
- **`.tpl`（Toonz Palette）**：调色板文件，既可独立保存（如 Studio Palette 与 Level 关联调色板），也可在旧版 `.tnz` 中内联。存储样式表（纯色、纹理、矢量笔刷、MyPaint 笔刷、Cleanup 样式等）、分页、快捷键、锁定状态及调色板关键帧动画。
- **对象指针去重机制**：`TOStream::operator<<(TPersist *)` 在单次流生命周期内维护 `std::map<TPersist *, int>`，首次写出对象时赋予自增 `id` 并展开完整子树（`<tag id='N'>...</tag>`），后续再次引用同一 C++ 指针时仅写出自闭合引用标签（`<tag id='N'/>`）。这一机制使得 `.tnz` 天然支持在 `<levelSet>`、`<cells>`、`<fxnodes>`、`<splines>` 之间表达有向无环图（DAG）与多处共享引用。

```mermaid
flowchart TD
    TStream["TIStream / TOStream Engine (tstream.h / tstream.cpp)"] --> Persist["TPersist Factory & Pointer Dedup Table (id='N')"]
    Persist --> TNZ["Root: tnz (framecount, version) [ToonzScene]"]
    Persist --> TPL["Root: palette (name / id) [TPalette]"]

    TNZ --> Gen["generator"]
    TNZ --> Prop["properties (TSceneProperties)"]
    TNZ --> LS["levelSet (TLevelSet)"]
    TNZ --> XSH["xsheet (TXsheet)"]
    TNZ --> Hist["history (TContentHistory)"]

    Prop --> Cam["cameras (TCamera)"]
    Prop --> Out["outputs (TOutputProperties)"]
    Prop --> OtherP["cleanupParameters / bgColor / markers / ..."]

    LS --> Levels["levels: level / childLevel / soundLevel / paletteLevel"]
    LS --> Folders["folder (name)"]

    XSH --> Cols["columns: levelColumn / soundColumn / zeraryFxColumn / paletteColumn"]
    XSH --> Pegs["pegbars (TStageObjectTree): splines + pegbar (id)"]
    XSH --> FxDag["fxnodes (FxDag): internal / terminal / xsheet / output"]

    TPL --> PVer["version (71 0)"]
    TPL --> PStyles["styles -> style (TColorStyle)"]
    TPL --> PPages["stylepages -> page (name, indices)"]
    TPL --> PAnim["animation -> style (id) -> keyframe (frame)"]
    TPL --> PShort["shortcuts / lock / refImgPath"]
```

---

## 2. `TIStream` / `TOStream` 词法与语法规范

核心实现位于 `toonz/sources/include/tstream.h` 与 `toonz/sources/common/tstream/tstream.cpp`。

### 2.1 容器层：明文与已废弃的 LZ4 压缩封装

`TIStream::TIStream(const TFilePath &fp)`（`tstream.cpp:801-879`）在打开文件后会先探测首字节 `peek()`：
- 若首字节为 `'<'`（或空白后接 `'<'`），按纯文本流直接解析。
- 若首字节为 `'T'`，则触发历史 LZ4 压缩容器解包（`TOStream` 构造函数已标注压缩特性不安全且废弃，但 `TIStream` 仍保留读取兼容）：
  - **`TABc` 格式**（`tstream.cpp:544-555`, `820-839`）：4 字节魔数 `"TABc"` + 4 字节字节序标记 `0x0A0B0C0D`（若读出 `0x0D0C0B0A` 则对后续两个 `TINT32` 字节交换）+ 4 字节解压后长度 `out_len` + 4 字节压缩长度 `in_len`（上限 `100,000,000` 字节）+ LZ4 Frame 负载。
  - **`TNZC` 格式**（Tab 3.0 beta，`tstream.cpp:816-819`）：4 字节魔数 `"TNZC"` + `size_t out_len` + `size_t in_len` + LZ4 Frame 负载。

### 2.2 标签、注释与属性词法（EBNF）

依据 `TIStream::Imp::matchIdent()`（`tstream.cpp:693-707`）、`matchValue()`（`tstream.cpp:711-731`）与 `matchTag()`（`tstream.cpp:735-797`）：

```ebnf
Document    ::= (Whitespace | Comment)* Element (Whitespace | Comment)*
Comment     ::= "<!--" (any char except "-->")* "-->"
Ident       ::= [A-Za-z0-9] [A-Za-z0-9_.-]*
AttrValue   ::= '"' ( [^"\\] | '\\' ( '"' | "'" | '\\' ) )* '"'
              | "'" ( [^'\\] | '\\' ( '"' | "'" | '\\' ) )* "'"
Attribute   ::= Ident ( Whitespace* '=' Whitespace* AttrValue )?
BeginTag    ::= '<' Whitespace* Ident ( Whitespace+ Attribute )* Whitespace* '>'
BeginEndTag ::= '<' Whitespace* Ident ( Whitespace+ Attribute )* Whitespace* '/' Whitespace* '>'
EndTag      ::= '<' Whitespace* '/' Whitespace* Ident Whitespace* '>'
```

关键细节：
1. **标识符首字符可以是数字**：`matchIdent` 检查 `isalnum(is.peek())`，因此合法的标签名或属性名可以以数字开头，后续允许字母、数字、`_`、`.`、`-`。
2. **属性可无值**：`matchTag()` 中遇到 `Ident` 后若未匹配到 `'='`，不会报错，而是直接继续循环解析下一个属性或闭合符。
3. **引号与反斜杠转义**：属性值支持单引号 `'` 或双引号 `"`；`TOStream::openChild` 写普通属性使用双引号 `attr="val"`，而 `TOStream::operator<<(TPersist *)` 写对象引用 `id` 使用单引号 `id='N'`（`tstream.cpp:594-609`）。转义仅允许 `\"`、`\'`、`\\` 三种，遇到其他 `\x` 在 `matchValue()` 中直接抛出 `TException("bad escape sequence")`。
4. **行号统计怪癖**：`TIStream::Imp::getNextChar()`（`tstream.cpp:669-675`）仅在遇到 `'\r'` 时递增 `m_line`，而 `getLine()` 返回 `m_line + 1`（Unix `\n` 换行文件行号始终为 `1`）。

### 2.3 字符串、数值与基础类型序列化规则

| C++ 类型 | `TOStream::operator<<` 写出规则 | `TIStream::operator>>` 读取规则 | 源码位置 |
| :--- | :--- | :--- | :--- |
| `int` | 十进制整数 + 空格 `" "` | 标准 `std::istream >> int` | `tstream.cpp:365`, `894` |
| `double` | 默认精度下若 `areAlmostEqual(v, 0)` 则归零为 `0` 后加空格；若 `setFullPrecision(true)` 则使用 `classic` locale + `max_digits10` 精度无损写出 | `std::istream >> double`，兼容标准库将 subnormal 误标 `failbit` 的情况 | `tstream.cpp:378-395`, `901-913` |
| `std::string` / `QString` / `std::wstring` | 1. 空串写出 `"" `（含尾部空格）；<br>2. 若所有字符均满足 `iswalnum(c) \|\| c == '_' \|\| c == '%'` 且 ASCII 位于 `[32, 126]`，**不加引号**直接写出并附加空格 `" "`；<br>3. 否则用双引号包裹并调用 `escape(v)`，**注意：不附加尾部空格！** | 跳过空白后：<br>1. 若首字符为 `"`，读取至未转义的 `"`（`\"`/`\\`/`\'` 还原，其他 `\x` 保留两字符）；<br>2. 否则读首字符，并继续贪婪读取满足 `isalnum(c) \|\| c=='_' \|\| c=='&' \|\| c=='#' \|\| c==';' \|\| c=='%'` 的字符 | `tstream.cpp:399-480`, `924-995` |
| `TFilePath` | 转为 `std::wstring` 走字符串写出规则（会转义 `\\` 与 `\"`） | 若以 `"` 开头：读取至未转义的 `"`，**不剥离反斜杠 `\`**（`escapeChar` 仅防 `\"` 提前结束）；否则仅接受 `isalnum(c) \|\| c=='%' \|\| c=='_'` | `tstream.cpp:464-466`, `1103-1135` |
| `TPixel32` / `TPixel64` | 4 个十进制整数 `r g b m `（`0-255` 或 `0-65535`，空格分隔） | 连续读取 4 个 `int` 并赋给 `r, g, b, m` | `tstream.cpp:490-507`, `1015-1035` |
| `TPoint` / `TPointD` / `TRect` | 调用方显式逐分量 `os << p.x << p.y` 或 `x0 y0 x1 y1` | 调用方逐分量 `is >> x >> y` | 见各业务类 `saveData` |
| `TPersist *` | 首次：`<tag id='N'>\n  ...\n</tag>\n`；<br>复用：`<tag id='N'/>`（无换行） | 查 `m_table[id]`：未命中则 `TPersistFactory::create(tagName)` + 注册表项 + `loadData()`；已命中则要求必须为自闭合 `BeginEndTag` 并返回已有指针 | `tstream.cpp:594-615`, `1082-1122` |

### 2.4 `VersionNumber` 版本号传递机制

- `VersionNumber` 定义为 `std::pair<int, int>`（`tstream.h:35`），表示 `(major, minor)`。
- `TIStream` 内部维护 `m_versionNumber`（默认 `(0, 0)`）。解析 `.tnz` 根节点 `<tnz version="71.1">` 时，`ToonzScene::loadTnzFile()` 调用 `is.setVersion(versionNumber)`（`toonzscene.cpp:454`），之后所有子对象的 `loadData(TIStream &is)` 通过 `is.getVersion()` 读取该版本号执行兼容分支。
- **例外**：`.tpl` 调色板拥有**独立版本号**（`<version>71 0</version>`），由 `TPalette::loadData()` 读取并通过 `StyleReader::versionNumber()` 覆盖传递给各 `TColorStyle::loadData()`（`tpalette.cpp:609-612, 773-781`）。

### 2.5 与标准 XML 解析器的兼容性陷阱清单

在 Python 中**切勿直接使用 `xml.etree.ElementTree` 或 `lxml.etree` 严格模式**解析 `.tnz` / `.tpl`，源码存在以下 8 项与 W3C XML 1.0 不兼容的行为：

| 序号 | 陷阱现象 | 源码根因 | 标准 XML 解析器后果 |
| :--- | :--- | :--- | :--- |
| 1 | **无 XML 实体转义，使用反斜杠转义** | `escape()`（`tstream.cpp:24-40`）仅转义 `\`、`"`（Linux/FreeBSD 额外转义 `'`），**从不转义 `&`、`<`、`>`** | 路径或名称中出现 `&`（如 `R&D.png`）或 `<` 直接报 `XMLSyntaxError`；属性值中出现 `\"` 会被标准解析器误判为属性提前结束 |
| 2 | **引号字符串后紧贴下一个 token（无空格）** | `TOStream::operator<<(std::string)`（`tstream.cpp:414`）写出 `"..."` 后不加空格 | 如 `skin.tpl` 中的 `"|-1464902653_15724-0"color_0 3 ...`，若按空白分词会粘连成一个 token |
| 3 | **字符内容与子标签混排的流式 token 语法** | 如 `<cell>0 12 <level id='1'/> 0001 1</cell>`、`<level id='1'>A <info .../><path>...</path></level>` | 虽然属于 XML mixed content，但空格分隔的裸文本序列依赖状态机按类型逐个消费 |
| 4 | **无 `<?xml ...?>` 声明且允许二进制头** | 文件首字节可能是 `TABc` / `TNZC`（LZ4 压缩） | 标准 XML 解析器无法识别压缩容器 |
| 5 | **标签名可含特殊情况（如数字开头）** | `matchIdent` 允许 `[0-9]` 开头 | 违反 XML NameStartChar 规范 |
| 6 | **裸属性（无 `=...`）** | `matchTag()` 对缺失 `=` 的属性静默忽略 | 标准 XML 要求所有属性必须有 `="value"` |
| 7 | **平台差异化的单引号转义** | `tstream.cpp:28-32`：`#if defined(LINUX) \|\| defined(FREEBSD)` 会转义 `'` 为 `\'`，Windows/macOS 不转义 | 跨平台保存的 `.tnz`/`.tpl` 中字符串/属性可能包含 `\'`，标准 XML 不会反斜杠反转义 |
| 8 | **`TFilePath` 写出转义而读取不剥离反斜杠** | `TOStream::operator<<(const TFilePath&)`（`tstream.cpp:464-466`）经字符串写出规则转义 `\\` 与 `\"`，但 `TIStream::operator>>(TFilePath&)`（`tstream.cpp:1103-1135`）读取引号串时不剥离 `\`（仅防 `\"` 提前结束） | 解析器读取 `TFilePath` 时需将 `\\` 与 `\"` 反转义，同时保留孤立的单个 `\`（兼容未双写反斜杠的 Windows 路径 `C:\foo\bar`） |

---

## 3. `.tnz` 场景文件完整 Schema

### 3.1 根节点 `<tnz>` 与历史版本号分支

核心实现位于 `toonz/sources/toonzlib/toonzscene.cpp:432-520`（加载）与 `626-698`（保存）。

```xml
<tnz framecount="48" version="71.1">
  <generator>...</generator>
  <properties>...</properties>
  <levelSet>...</levelSet>
  <xsheet>...</xsheet>
  <history>...</history>
</tnz>
```

- **根标签名**：保存时固定为 `tnz`；加载时同时兼容历史根标签 `tab`（Toonz/Tab 旧版）。
- **属性**：
  - `version`（必填）：格式 `"MAJOR.MINOR"`。当前源码常量 `l_currentVersion(71, 1)`（`toonzscene.cpp:65`）。版本 `0.0` 或缺少小数点将抛出异常。
  - `framecount`（整型）：顶层 Xsheet 总帧数（供 `ToonzScene::loadFrameCount()` 快速预读）。

#### 源码中全部显式检查的 `.tnz` 版本号分支

| 版本门槛 | 源码位置 | 历史格式差异与解析兼容行为 |
| :--- | :--- | :--- |
| `< (1, 13)` | `tstageobject.cpp:1800` | `x`/`y` 通道单位需调用 `updateUnit()` 换算 |
| `< (1, 14)` | `tstageobject.cpp:1804` | `m_center` 与 `m_offset` 需乘以 `1.0 / Stage::inch` 缩放 |
| `< (1, 15)` | `tstageobject.cpp:1678` | `<parent>` 的 `handle` / `parentHandle` 需调用 `convertTo4InchCenterUnits()` |
| `< (1, 16)` | `tstageobject.cpp:301, 1809`<br>`tstageobjectspline.cpp:189`<br>`fxdag.cpp:270, 304`<br>`tfx.cpp:85`<br>`particlesfx.cpp:511` | 1. DAG 节点坐标 `nodePos`/`dagNodePos` 视为无效（返回 `TConst::nowhere`）；<br>2. `<pegbarspline>` 无子标签，直接连续流式存储 `x y thick` 点列；<br>3. `FxDag` 需重新分配 `assignUniqueId(fx)`；<br>4. 补全旧版 5.2 关键帧的 `m_scale` 关键帧 |
| `< (1, 17)` | `txshsoundcolumn.cpp:230` | `<soundColumn>` 旧格式直接流式存储 `path offset volume [status]`，而非 `volume levelCount <SoundCells>...` |
| `< (1, 18)` | `cleanupcolorstyles.cpp:200` | Cleanup 样式在 `>= 1.18` 时额外读取 `m_lineWidth` |
| `< (1, 20)` | `particlesfx.cpp:513`<br>`iwa_particlesfx.cpp:570` | 粒子 FX 参数布局兼容分支 |
| `< (1, 21)` | `plasticskeletondeformation.cpp:1056` | Plastic 骨骼形变旧版兼容 |
| `< (71, 1)` | `iocommand.cpp:740, 2177`<br>`tcomposer.cpp:235` | OpenToonz 1.4 对应 `71.0`，1.5+ 对应 `71.1`（引入 PNG Level 设置等默认行为差异） |

### 3.2 `<generator>` 与 `<history>`

- **`<generator>`**：保存 `TEnv::getApplicationFullName()`（如 `"OpenToonz 1.7.1"`）。加载时用 `is.getString()` 读取（注意：若包含 `"2.2"`，会触发古老的 Tab 2.2 兼容标志 `reading22`）。
- **`<history>`**（可选）：保存 `TContentHistory::serialize()` 产生的历史记录字符串；为避免单行过长，`ToonzScene::save()` 按 `"||"` 分隔符切分为多段字符串并换行写出，加载时循环 `while (!is.eos()) { is >> s; historyData += s; }` 拼接还原（`toonzscene.cpp:492-498, 667-681`）。
- **废弃顶层子标签**（仅加载兼容）：`<palette>`（beta1 遗留，读后丢弃）、`<levels>`（Tab 2.2 遗留，替代 `<levelSet>`）。

### 3.3 `<properties>`（`TSceneProperties`）

核心实现：`toonz/sources/toonzlib/sceneproperties.cpp:213-825` 与 `toonz/sources/toonzlib/tcamera.cpp:144-173`。

| 子标签 | 内部格式 / 子标签 | 说明 |
| :--- | :--- | :--- |
| `<hGuides>` / `<vGuides>` | 若干 `double`（可选） | 水平/垂直参考线位置列表 |
| `<cameras>` | 多个 `<camera>` | 每个 `<camera>`（`TCamera`）包含：<br>- `<cameraSize>lx ly</cameraSize>`（物理尺寸，单位 inch，默认 `16 9`）<br>- `<cameraRes>lx ly</cameraRes>`（像素分辨率，默认 `1920 1080`；DPI 由 `res / size` 推算）<br>- `<cameraXPrevalence>0\|1</cameraXPrevalence>`<br>- `<interestRect>x0 y0 x1 y1</interestRect>`（预览 ROI 区域） |
| `<outputs>` | `<output name="main">` 与 `<output name="preview">` | 每个 `<output>` 包含：<br>- `<range>from to</range>`（`-1` 表示整段）<br>- `<step>int</step>`、`<shrink>int</shrink>`、`<applyShrinkToViewer>0\|1</applyShrinkToViewer>`<br>- `<fps>double</fps>`、`<path>TFilePath</path>`<br>- `<bpp>32\|64\|128</bpp>`<br>- `<linearColorSpace>0\|1</linearColorSpace>`、`<nonlinearBpp>32\|64\|128</nonlinearBpp>`、`<colorSpaceGamma>double</colorSpaceGamma>`、`<syncColorSettings>0\|1</syncColorSettings>`（仅 preview）<br>- `<multimedia>int</multimedia>`、`<threadsIndex>int</threadsIndex>`、`<maxTileSizeIndex>int</maxTileSizeIndex>`、`<subcameraPrev>0\|1</subcameraPrev>`<br>- `<stereoscopic>0\|1 shift</stereoscopic>`<br>- `<resquality>int</resquality>`（`0`=Standard, `1`=Improved, `2`=High, `100..113`=Triangle/Mitchell/Cubic/Hann/Hamming/Lanczos/Gauss/ClosestPixel/Bilinear 滤波器）<br>- `<fieldprevalence>0\|1\|2</fieldprevalence>`（0=NoField, 1=Even, 2=Odd）<br>- `<gamma>double</gamma>`、`<timestretch>from to</timestretch>`、`<offset>int</offset>`<br>- `<formatsProperties>` -> `<formatProperties ext="tif">...</formatProperties>`<br>- `<clapperboardSettings>`（可选）、`<frameFormat>`（`<padding>`、`<sepchar>`，可选） |
| `<cleanupParameters>` | `CleanupParameters` 子树 | 扫描清理参数及内嵌清理调色板 |
| `<scanParameters>` | `TScannerParameters` 子树 | 扫描仪参数 |
| `<vectorizerParameters>` | `VectorizerParameters` 子树 | 矢量化参数 |
| `<bgColor>` | `TPixel32`（`r g b m`） | 场景背景色（默认 `255 255 255 0`） |
| `<markers>` | `distance offset`（两整型） | Xsheet 帧标尺间隔与偏移 |
| `<subsampling>` | `fullcolorSubsampling tlvSubsampling` | 全彩与 TLV 预览降采样倍率 |
| `<fieldguide>` | `size aspectRatio`（整型 + 浮点） | 规格框（Field Guide）尺寸与宽高比 |
| `<columnColorFilterOnRender>` | `1`（可选） | 渲染时是否启用列滤色器 |
| `<cameraCaputureSaveInPath>` | `QString`（可选，注意源码拼写为 `Caputure`） | 相机采集保存路径 |
| `<noteColors>` | 7 个 `TPixel32`（共 28 个整数） | Xsheet 便签预设颜色 |
| `<cellMarks>` | 循环 `name(string) color(TPixel32)`（可选，非默认时写出） | 12 组单元格标记名称与颜色 |
| `<colorFilters>` | 循环 `name(string) color(TPixel32)`（可选，非默认时写出） | 11 组列滤色器名称与颜色 |

### 3.4 `<levelSet>`（`TLevelSet` 与各类 `TXshLevel`）

核心实现：`toonz/sources/toonzlib/levelset.cpp:312-358`。

`<levelSet>` 包含一个 `<levels>` 块和若干递归的 `<folder name="...">` 块（目录中通过自闭合指针引用 `<level id='N'/>` 关联到 `<levels>` 中已定义的 Level 对象）。

`<levels>` 下通过 `TPersist *` 多态写出，共有 5 种持久化 Level 标签：

| 标签名 | C++ 类 | 内部结构与属性 | 源码位置 |
| :--- | :--- | :--- | :--- |
| `<level id='N'>` | `TXshSimpleLevel` | 裸字符串 `name` + 自闭合 `<info .../>` + `<path>TFilePath</path>` + 可选 `<scannedPath>TFilePath</scannedPath>`。<br>**`<info>` 属性**：<br>- `dpiType="image"` 或 `dpix="..." dpiy="..."`（自定义 DPI）<br>- `type="s"`（扫描图 `TZI_XSHLEVEL`）<br>- `subsampling`、`antialias`、`premultiply`、`whiteTransp`、`isStopMotionLevel`、`colorSpaceGamma`。<br>**类型推断**：若无 `type="s"`，加载时按 `m_path` 扩展名推断：`pli`/`svg` -> `PLI_XSHLEVEL`，`tlv`/`tzu`/`tzp`/`tzl` -> `TZP_XSHLEVEL`，`tzi` -> `TZI_XSHLEVEL`，`mesh` -> `MESH_XSHLEVEL`，`tzm` -> `META_XSHLEVEL`，其余 -> `OVL_XSHLEVEL`（全彩光栅）。 | `txshsimplelevel.cpp:58, 906-1010, 1366-1406` |
| `<childLevel id='N'>` | `TXshChildLevel` | 内嵌一个完整的 `<xsheet id='M'>...</xsheet>` + `<name>wstring</name>`（即子场景 Sub-Xsheet） | `txshchildlevel.cpp:18, 41-62` |
| `<soundLevel id='N'>` | `TXshSoundLevel` | 裸字符串 `name` + `<type>sound</type>` + `<path>TFilePath</path>` | `txshsoundlevel.cpp:17, 109-145` |
| `<paletteLevel id='N'>` | `TXshPaletteLevel` | `<path>TFilePath</path>` + `<name>wstring</name>` | `txshpalettelevel.cpp:15, 49-71` |
| `<soundTextLevel id='N'>` | `TXshSoundTextLevel` | 裸字符串 `name` + 若干 `<frame>wstring</frame>`（逐帧文本对白）+ `<type>textSound</type>` | `txshsoundtextlevel.cpp:10, 44-79` |

> **路径别名（Project Folder Aliases）**：`<path>` 中的 `TFilePath` 常以 `+` 开头表示项目相对路径，例如 `+drawings/A.tlv`、`+inputs/...`、`+extras/...`、`+palettes/...`、`+outputs/...`、`+scenes/...`，解析时需结合场景所属 `*_otprj.xml` 工程目录映射展开。另注：`TXshZeraryFxLevel` 不出现在 `<levelSet>` 中，而是由 `<zeraryFxColumn>` 内部自动创建持有。

### 3.5 `<xsheet>`（`TXsheet` 与各类 `TXshColumn`）

核心实现：`toonz/sources/toonzlib/txsheet.cpp:1167-1317`。

`<xsheet>` 的直接子标签顺序如下：
1. `<columns>`：按列索引 `0, 1, ...` 顺序排列的 `TXshColumn *` 持久化对象；
2. `<cameraColumn>`（可选）：仅保存相机列的 `<cellMarks>`；
3. `<pegbars>`：`TStageObjectTree` 舞台对象树；
4. `<fxnodes>`：`FxDag` 特效节点图；
5. `<columnFan>`（可选）：折叠列状态；
6. `<noteSet>`（可选）：Xsheet 便签集合；
7. `<navigationTags>`（可选）：时间轴导航标签。

#### `<columns>` 中的全部 6 种列类型

多数列（`levelColumn` / `zeraryFxColumn` / `meshColumn` 的 `<status>` 与 `soundColumn` 的裸整数）使用 `TXshColumn` 整型位掩码（`toonz/sources/include/toonz/txshcolumn.h:76-82`）：
- `0x01`：`eCamstandVisible`（工作台可见）
- `0x02`：`ePreviewVisible`（预览/渲染可见）
- `0x08`：`eLocked`（列锁定）
- `0x10`：`eMasked`（列遮罩）
- `0x20`：`eCamstandTransparent43`（旧版半透明标志，加载时自动转为 `opacity = 128`）

| 列标签 | C++ 类 | 内部子标签与单元格编码 | 源码位置 |
| :--- | :--- | :--- | :--- |
| `<levelColumn id='N'>` | `TXshLevelColumn` | `<status>`、可选 `<camerastand_opacity>`（`< 255` 时写出）、可选 `<filter_color_id>`（`!= 0` 时写出）、`<cells>`、`<fx><levelColumnFx id='M'>...</levelColumnFx></fx>`、可选 `<cellMarks>` | `txshlevelcolumn.cpp:106-248, 375` |
| `<paletteColumn id='N'>` | `TXshPaletteColumn` | `<cells>`（同 `levelColumn` 的 RLE 编码，引用 `<paletteLevel id='...'/>`）、`<fx>`、可选 `<cellMarks>`（注意：不序列化 `<status>`，`loadData` 遇未知标签抛异常） | `txshpalettecolumn.cpp:51-117` |
| `<zeraryFxColumn id='N'>` | `TXshZeraryFxColumn` | 首个元素为 `<zeraryColumnFx id='M'>...</zeraryColumnFx>`，后接 `<status>`、`<cells>`（每条 `<cell>r n</cell>` 仅含起始行与持续行数）、可选 `<cellMarks>` | `txshzeraryfxcolumn.cpp:128-197` |
| `<soundColumn id='N'>` | `TXshSoundColumn` | 裸浮点 `volume` + 裸整数 `levelCount` + `levelCount` 个 `<SoundCells>startOffset endOffset startFrame <soundLevel id='...'/></SoundCells>` + 裸整数 `status` + 可选 `<cellMarks>` | `txshsoundcolumn.cpp:47-65, 228-286` |
| `<meshColumn id='N'>` | `TXshMeshColumn` | `<status>`、可选 `<camerastand_opacity>`、`<cells>`（同 `levelColumn`）、可选 `<cellMarks>` | `txshmeshcolumn.cpp:18, 82-205` |
| `<soundTextColumn id='N'>` | `TXshSoundTextColumn` | `<cells>`（每条 `<cell>` 为单行 `r fidNumber <soundTextLevel id='...'/>` 或引号区间 `"fromR-toR" fidNumber <soundTextLevel id='...'/>`）、可选 `<cellMarks>`（不序列化 `<status>`） | `txshsoundtextcolumn.cpp:70-163` |

#### `<cells>` 的稀疏 RLE + 等差数列压缩编码

在 `TXshLevelColumn::saveData()`（`txshlevelcolumn.cpp:200-241`）中，空白单元格完全省略，非空连续单元格按**等差数列游程（Run-Length + Increment）**编码为 `<cell>`：

```xml
<cell>
  r n <level id='1'/> fid inc
</cell>
```

5 个顺序字段含义：
1. `r`（`int`）：0-based 起始行号（即帧索引 `frame = r`）；
2. `n`（`int`）：连续单元格数量（`n >= 1`）；
3. `<level id='N'/>`（`TPersist *`）：指向 `<levelSet>` 中对应 Level（或 `<childLevel id='N'/>`）的指针引用；
4. `fid`（`std::string`）：起始帧编号字符串（`TFrameId::expand()`），例如 `"0001"`、带字母后缀 `"0001a"`、`"-"`（表示 `TFrameId::NO_FRAME`，常用于单帧静图），或 `"-1"`（`EMPTY_FRAME`）；
5. `inc`（`int`）：帧号步进增量。展开规则：对 `i = 0 .. n-1`，第 `r + i` 行的帧号为 `fidNumber + i * inc`（例如 `inc = 0` 表示定格保持 Hold，`inc = 1` 表示顺播 1,2,3...，`inc = -1` 表示倒播）。**带字母后缀的 `fid`（如 `0001a`）不合并，固定 `n = 1, inc = 0`**。

#### `<cellMarks>` 格式（`txshcolumn.cpp:433-475`）

```xml
<cellMarks>
  <cellMark id="0">
    "0 5 12"
  </cellMark>
</cellMarks>
```
按标记 `id` 分组，内容为空格分隔的帧号字符串（单帧时无引号，多帧时双引号包裹）。

### 3.6 `<pegbars>`（`TStageObjectTree`、`TStageObject` 与 `TDoubleParam`）

核心实现：`toonz/sources/toonzlib/tstageobjecttree.cpp:377-485`、`tstageobject.cpp:124-142, 215-238, 1604-1835`、`tstageobjectspline.cpp:186-286`、`tdoubleparam.cpp:1070-1255`、`tdoublekeyframe.cpp:22-162`。

#### 节点 ID 命名规则（`TStageObjectId`）

| ID 字符串格式 | 对象类型 | 索引规则 |
| :--- | :--- | :--- |
| `"Table"` | 舞台根节点（默认父节点） | 无索引 |
| `"Camera1"`, `"Camera2"`, ... | 相机对象 | 1-based（`"Camera1"` -> `CameraId(0)`） |
| `"Peg1"`, `"Peg2"`, ... | 定位尺（Pegbar） | 1-based（`"Peg1"` -> `PegbarId(0)`） |
| `"Col1"`, `"Col2"`, ... | Xsheet 列对应的舞台对象 | 1-based（`"Col1"` -> `ColumnId(0)`，对应 `<columns>` 第 0 列） |
| `"None"` | 空引用 | 无父节点 |

#### `<pegbars>` 直接子标签

1. **`<splines>`**（可选）：包含多个 `<pegbarspline id='N'>`，每个样条包含 `<splineId>`、可选 `<name>`、`<isOpened>`、`<pos>x y</pos>`、`<stroke>n x0 y0 thick0 x1 y1 thick1 ...</stroke>`（二次 Bézier 粗细点控制列）。
2. **`<pegbar id="...">`**：
   - 相机节点可选属性：`active="yes"`（当前渲染相机）、`activepreview="yes"`（当前预览相机）、`activeboth="yes"`（两者均为当前相机）、`columnLocked="yes"`、`columnFolded="yes"`。
   - 内部子标签：
     - `<parent handle="B" id="Table" parentHandle="B"></parent>`：父子拓扑与锚点句柄（`B` 表示中心，或 `H1`..`H20` 挂钩）。
     - `<name>`（可选）、`<isOpened>0|1</isOpened>`、`<groupIds>` / `<groupNames>`（可选分组）。
     - `<center>cx cy -ox -oy</center>`：**注意符号反转！** 写出时为 `m_center.x m_center.y -m_offset.x -m_offset.y`，加载时读入后执行 `m_offset = -m_offset`（`tstageobject.cpp:1625, 1692-1693`）。
     - `<status>int</status>`（`0`=XY 模式，`1`=Path 路径模式）、可选 `<noScaleZ>int</noScaleZ>`、可选 `<splinep><pegbarspline id='N'/></splinep>`。
     - **11 个动画变换通道**（仅在非默认值 `!isDefault()` 时写出）：`<x>`、`<y>`、`<z>`、`<so>`（堆叠顺序 Stacking Order）、`<sx>`、`<sy>`、`<sc>`（等比缩放）、`<rot>`、`<pos>`（路径百分比）、`<shx>`、`<shy>`（错切）。
     - 可选 `<cycle>1</cycle>`、可选 `<plasticSD>`（Plastic 骨骼形变）、`<nodePos>x y</nodePos>`（Schematic DAG 坐标）。
     - 若为相机节点：内嵌 `<camera>`（与 `<properties><cameras>` 同构）。
3. **`<grid_dimension>`**：Schematic 网格维度整数。

#### `TDoubleParam` 与 `TDoubleKeyframe` 关键帧段语法

每个动画通道内部由 `TDoubleParam` 序列化：
```xml
<x>
  <default>0</default>
  <cycle>enabled</cycle> <!-- 可选 -->
  <keyframes>
    <L>0 0</L>
    <S>
      <prev>10 -3.33 0</prev>
      10 10 3.33 0
    </S>
  </keyframes>
</x>
```

`<keyframes>` 内每个子标签代表一个关键帧及其**向后延伸（出射）的插值段类型**，属性可选 `lnk="no"`（断开手柄联动）和 `step="N"`（`N > 1` 时的抽帧步长）。若存在前驱段，则在正文前可选包含 `<prev>` 子标签记录入射值与入射手柄：

| 段标签 | `TDoubleKeyframe::Type` | `<prev>` 负载（当前一帧为此类型时写出） | 标签正文顺序字段 |
| :--- | :--- | :--- | :--- |
| `<n>` | `None` | 无 | 无（加载时丢弃） |
| `<C>` | `Constant`（阶跃保持） | 无 | `frame value` |
| `<L>` | `Linear`（线性） | `value` | `frame value` |
| `<Exp>` | `Exponential`（指数） | 无 | `frame value` |
| `<S>` | `SpeedInOut`（三次 Bézier 速度曲线） | `value speedIn.x speedIn.y` | `frame value speedOut.x speedOut.y` |
| `<E>` | `EaseInOut`（缓入缓出帧数） | `value speedIn.x` | `frame value speedOut.x` |
| `<Ep>` | `EaseInOutPercentage`（百分比缓动） | `value speedIn.x` | `frame value speedOut.x` |
| `<Ex>` | `Expression`（表达式） | 无 | `frame expressionText unitName` |
| `<F>` | `File`（外部曲线文件） | 无 | `frame filePath fieldIndex unitName` |
| `<SimShape>` | `SimilarShape` | 无 | `frame value expressionText similarShapeOffset` |

> **历史兼容**：`TDoubleParam::loadData()` 还兼容旧版 5.2 格式的 `<type>`、`<k>`、`<expr>`、`<file>` 以及 2003 年以前的裸 `t v` 对序列（`tdoubleparam.cpp:1100-1226`）。角度单位 `°`（U+00B0）在写出时会被硬编码替换为字面字符串 `"\u00b0"`（`tdoublekeyframe.cpp:54-56`）。

### 3.7 `<fxnodes>`（`FxDag` 与 `TFx`）

核心实现：`toonz/sources/toonzlib/fxdag.cpp:232-338`、`toonz/sources/common/tfx/tfx.cpp:729-935`、`toonz/sources/toonzlib/tcolumnfxset.cpp:95-115`。

```mermaid
flowchart LR
    Col1["levelColumnFx id='5' (defined in columns)"] --> Blur["blurFx id='8' (internal / terminal)"]
    Col2["levelColumnFx id='6'"] --> XshFx["xsheetFx id='10' (xsheet)"]
    Blur --> XshFx
    XshFx --> OutFx["outputFx id='11' (output)"]
```

- **`<internal>`**：包含所有内部特效节点，每个节点包裹在 `<fxnode><具体FxTag id='N'>...</具体FxTag></fxnode>` 中。
- **`<terminal>`**：包含直接接入 Xsheet 合成器的末端节点（同样以 `<fxnode>` 包裹，通常为自闭合指针引用 `<blurFx id='8'/>` 或 `<levelColumnFx id='5'/>`）。
- **`<xsheet>`**：包含全局 `<xsheetFx id='...'/>` 节点，汇聚所有 `<terminal>` 节点的输出。
- **`<output>`**：可出现多次（多输出节点），每个包含 `<outputFx id='...'>`，其 `<ports><source>...</source></ports>` 指向 `<xsheetFx>` 或任意中间 FX。
- **`<grid_dimension>`**：FX Schematic 网格维度整数。
- **`TFx` 通用子标签**：
  - `<params>`：按参数名展开子标签（每个参数调用自身 `TParam::saveData()`，如 `TDoubleParam`、`TIntParam`、`TPixelParam`、`TPointParam` 等）；若多个 FX 参数联动，非根节点写出 `<paramsLinkedTo><fxTag id='...'/></paramsLinkedTo>`。
  - `<ports>`：列出所有输入端口名（如 `<Source>`、`<Up>`、`<Down>`），若端口已连接，则内部写出上游节点的 `TPersist *`（首次出现或自闭合 `<tag id='N'/>`）。
  - 元数据：`<dagNodePos>x y</dagNodePos>`、`<numberId>int</numberId>`、可选 `<passiveCacheId>`、`<name>`、`<fxId>`、`<enabled>0|1</enabled>`、`<opened>0|1</opened>`、可选 `<groupIds>`/`<groupNames>`、可选 `<fxVersion>`（默认 `1`）。

### 3.8 精简完整 `.tnz` 示例（100% 符合源码语法）

```xml
<tnz framecount="12" version="71.1">
  <generator>
    "OpenToonz 1.7.1"
  </generator>
  <properties>
    <cameras>
      <camera>
        <cameraSize>
          16 9 
        </cameraSize>
        <cameraRes>
          1920 1080 
        </cameraRes>
        <cameraXPrevalence>
          1 
        </cameraXPrevalence>
        <interestRect>
          0 0 -1 -1 
        </interestRect>
      </camera>
    </cameras>
    <outputs>
      <output name="main">
        <range>
          0 -1 
        </range>
        <step>
          1 
        </step>
        <shrink>
          1 
        </shrink>
        <applyShrinkToViewer>
          0 
        </applyShrinkToViewer>
        <fps>
          24 
        </fps>
        <path>
          "+outputs/.tif"
        </path>
        <bpp>
          32 
        </bpp>
        <multimedia>
          0 
        </multimedia>
        <threadsIndex>
          2 
        </threadsIndex>
        <maxTileSizeIndex>
          0 
        </maxTileSizeIndex>
        <subcameraPrev>
          0 
        </subcameraPrev>
        <stereoscopic>
          0 0.05 
        </stereoscopic>
        <resquality>
          0 
        </resquality>
        <fieldprevalence>
          0 
        </fieldprevalence>
        <gamma>
          1 
        </gamma>
        <timestretch>
          24 24 
        </timestretch>
        <formatsProperties>
        </formatsProperties>
      </output>
    </outputs>
    <bgColor>
      255 255 255 0 
    </bgColor>
    <markers>
      6 0 
    </markers>
    <subsampling>
      1 1 
    </subsampling>
    <fieldguide>
      12 1.77778 
    </fieldguide>
  </properties>
  <levelSet>
    <levels>
      <level id='1'>
        A 
        <info dpiType="image"/>
        <path>
          "+drawings/A.tlv"
        </path>
      </level>
    </levels>
    <folder name="Cast" type="default">
      <levels>
        <level id='1'/>
      </levels>
    </folder>
  </levelSet>
  <xsheet>
    <columns>
      <levelColumn id='2'>
        <status>
          0 
        </status>
        <cells>
          <cell>
            0 12 <level id='1'/>0001 1 
          </cell>
        </cells>
        <fx>
          <levelColumnFx id='3'>
            <params>
            </params>
            <ports>
            </ports>
            <dagNodePos>
              25000 25000 
            </dagNodePos>
            <numberId>
              0 
            </numberId>
            <name>
              LevelColumn 
            </name>
            <fxId>
              "" 
            </fxId>
            <opened>
              0 
            </opened>
          </levelColumnFx>
        </fx>
      </levelColumn>
    </columns>
    <pegbars>
      <pegbar id="Camera1" activeboth="yes">
        <parent handle="B" id="None" parentHandle="B">
        </parent>
        <isOpened>
          0 
        </isOpened>
        <center>
          0 0 0 0 
        </center>
        <status>
          0 
        </status>
        <nodePos>
          24500 25550 
        </nodePos>
        <camera>
          <cameraSize>
            16 9 
          </cameraSize>
          <cameraRes>
            1920 1080 
          </cameraRes>
          <cameraXPrevalence>
            1 
          </cameraXPrevalence>
          <interestRect>
            0 0 -1 -1 
          </interestRect>
        </camera>
      </pegbar>
      <pegbar id="Table">
        <parent handle="B" id="None" parentHandle="B">
        </parent>
        <isOpened>
          0 
        </isOpened>
        <center>
          0 0 0 0 
        </center>
        <status>
          0 
        </status>
        <nodePos>
          24500 25500 
        </nodePos>
      </pegbar>
      <pegbar id="Col1">
        <parent handle="B" id="Table" parentHandle="B">
        </parent>
        <isOpened>
          0 
        </isOpened>
        <center>
          0 0 0 0 
        </center>
        <status>
          0 
        </status>
        <x>
          <default>
            0 
          </default>
          <keyframes>
            <L>
              0 0 
            </L>
            <L>
              <prev>
                5 
              </prev>
              11 5 
            </L>
          </keyframes>
        </x>
        <nodePos>
          24620 25500 
        </nodePos>
      </pegbar>
      <grid_dimension>
        1 
      </grid_dimension>
    </pegbars>
    <fxnodes>
      <terminal>
        <fxnode>
          <levelColumnFx id='3'/>
        </fxnode>
      </terminal>
      <xsheet>
        <xsheetFx id='4'>
          <params>
          </params>
          <ports>
          </ports>
          <dagNodePos>
            25120 25000 
          </dagNodePos>
          <numberId>
            0 
          </numberId>
          <name>
            Xsheet 
          </name>
          <fxId>
            "" 
          </fxId>
          <opened>
            0 
          </opened>
        </xsheetFx>
      </xsheet>
      <output>
        <outputFx id='5'>
          <params>
          </params>
          <ports>
            <source>
              <xsheetFx id='4'/>
            </source>
          </ports>
          <dagNodePos>
            25240 25000 
          </dagNodePos>
          <numberId>
            0 
          </numberId>
          <name>
            Output 
          </name>
          <fxId>
            "" 
          </fxId>
          <opened>
            0 
          </opened>
        </outputFx>
      </output>
      <grid_dimension>
        1 
      </grid_dimension>
    </fxnodes>
  </xsheet>
</tnz>
```

---

## 4. `.tpl` 调色板文件完整 Schema

核心实现：`toonz/sources/common/tvrender/tpalette.cpp:620-900`、`tcolorstyles.cpp:498-575`、`tsimplecolorstyles.cpp:767-781`。

### 4.1 顶层结构

```xml
<palette name="1464902653_15724"> <!-- 或 <palette id='1'> -->
  <version>71 0</version>
  <refImgPath fids="...">...</refImgPath> <!-- 可选 -->
  <styles>
    <style [pickedpos="x,y,frame"] [trailCycle="..."] [trailFrameOffset="..."] [trailSizeMultiplier="..."]>
      ...
    </style>
  </styles>
  <stylepages>
    <page>
      <name>...</name>
      <indices>0 1 2 ...</indices>
    </page>
  </stylepages>
  <animation> <!-- 可选，仅动画调色板存在 -->
    <style id="1">
      <keyframe frame="0">...</keyframe>
    </style>
  </animation>
  <shortcuts>0 1 -1 -1 -1 -1 -1 -1 -1 -1</shortcuts> <!-- 可选，非默认时写出 -->
  <lock>1</lock> <!-- 可选，锁定时写出 -->
</palette>
```

- **根节点 `<palette>`**：
  - 由 `TOStream << palettePtr`（如 Level 调色板 `Toonz_Vector_Palette.tpl`）写出时带 `id='1'`；
  - 由 Studio Palette（如 `skin.tpl`、`Cleanup_Palette.tpl`）写出时带 `name="<globalName>"` 属性（通常是时间戳加随机数的全局 ID，如 `"1464902653_15724"`），用于跨场景关联同步。
- **`<version>`**：两个整数 `major minor`，当前固定写出 `71 0`。加载时若 `version > VersionNumber(71, 0)` 直接抛出异常（`tpalette.cpp:779-780`）。
- **`<refImgPath>`**（可选）：参考图/模型路径（`TFilePath`），可选属性 `fids` 指定参考帧列表。
- **`<stylepages>`**：定义调色板分页，每页包含 `<name>` 与 `<indices>`（空格分隔的样式索引列表，对应 `<styles>` 中 0-based 下标）。
- **`<shortcuts>`**（可选）：固定 10 个整数，分别对应快捷键 `'0'` 到 `'9'` 绑定的样式索引，`-1` 表示未绑定。仅当存在 `shortcut[i] != i` 时写出。
- **`<lock>`**（可选）：`1` 表示调色板只读锁定。

### 4.2 `<style>` 内部词法协议与 `tagId` 类型表

每个 `<style>` 在 `<styles>` 中的出现顺序即为其 0-based `styleId`（**约定：`styleId == 0` 恒为透明背景色，RGBA 通常为 `255 255 255 0`**）。

依据 `TColorStyle::save()` / `load()`（`tcolorstyles.cpp:498-575`），`<style>` 正文按以下严格顺序流式编码：

```text
[ _<flags> ] [ |<globalName> [ @<origName> | @@<origName> ] ] <name> <tagId> <styleSpecificPayload...>
```

1. **可选标志位 `_<flags>`**：当 `m_flags > 0` 或名称是单字符数字/下划线时写出（如 `_1`，其中 bit 0 `0x1` 用于 Autopaint 自动上色等标志）。加载时仅当首 token 长度为 2 且形如 `_0`..`_9` 时解析为 `flags`。
2. **可选全局名称 `|<globalName>`**：源自 Studio Palette 的样式携带 `|` 前缀的全局 ID（因含 `|` 和 `-`，会被 `TOStream` 双引号包裹，如 `"|-1464902653_15724-0"`，**且后面紧贴下一个 token 无空格！**）。
3. **可选原始名称 `@<origName>` / `@@<origName>`**：仅紧跟在 `|<globalName>` 之后出现；单 `@` 表示未修改，双 `@@` 表示 `m_isEditedFromOriginal = true`。
4. **样式名称 `<name>`**：若原名以数字 `0-9` 或 `_` 开头，写出时额外前置一个 `_` 防止与 `tagId` 混淆；加载时剥离首字符 `_`。若未写出名称直接遇到数字，则将其视为 `tagId` 且名称默认为 `"color"`。
5. **样式类型 `tagId`（整型）及其专属负载**：

| `tagId` | C++ 样式类 | 负载格式（`saveData` / `loadData`） | 源码位置 |
| :--- | :--- | :--- | :--- |
| `2` | `TCenterLineStrokeStyle` | 旧版中心线描边样式 | `tsimplecolorstyles.cpp:938` |
| `3` | **`TSolidColorStyle`**（最常用纯色） | `r g b m`（4 个 `0-255` 整数，即 `TPixel32`） | `tsimplecolorstyles.cpp:767-781` |
| `4` | **`TTextureStyle`**（光栅纹理） | 版本 `>= 71`：`texturePath(string) patternColor(TPixel32) isPattern(double 0\|1) type(double 0=FIXED\|1=AUTO\|2=RANDOM) scale rotation dispX dispY contrast`；版本 `< 71` 仅 `textureName` | `imagestyles.cpp:144, 794-859` |
| `99..201` | 矢量特殊描边样式（`colorfx/strokestyles.h`、`zigzagstyles.h`、`flowlinestrokestyle.h`） | 各自参数流（主色 + 浮点/整型参数） | `colorfx/strokestyles.h` 等 |
| `1125..1143` | 矢量特殊填充样式（渐变、斑点、棋盘等） | 各自参数流 | `colorfx/regionstyles.h` |
| `1150, 1151, 1160` | 光栅特殊样式（Airbrush 等） | 各自参数流 | `colorfx/rasterstyles.h` |
| `2000` | `TVectorImagePatternStrokeStyle` | 矢量图案描边 | `include/tsimplecolorstyles.h:293` |
| `2001` | `TColorCleanupStyle` | Cleanup 彩色墨水样式（主色 + 输出色 + 阈值 + `>=1.18` 含 `lineWidth`） | `cleanupcolorstyles.cpp:200, 223` |
| `2002` | `TBlackCleanupStyle` | Cleanup 黑线样式 | `cleanupcolorstyles.cpp:305` |
| `2800` | `TRasterImagePatternStrokeStyle` | 光栅图案描边 | `include/tsimplecolorstyles.h:396` |
| `3000` | `TVectorBrushStyle` | 矢量笔刷样式 | `include/tvectorbrushstyle.h:51` |
| `4001` | **`TMyPaintBrushStyle`**（MyPaint 笔刷） | `brushPath(string) color(TPixel32) baseSettingsCount [key(string) value(double)]*` | `mypaintbrushstyle.cpp:484-518` |

### 4.3 `<animation>` 调色板关键帧动画

当调色板随时间变化时，写出 `<animation>` 块（`tpalette.cpp:701-746, 842-894`）：
- 每个动画样式对应一个 `<style id="styleId">`；
- 内部包含按帧号递增的 `<keyframe frame="N" [trailCycle=...]>`，其正文与 `<styles>` 下的 `<style>` 完全一致（完整 `TColorStyle` 序列化）；
- 兼容旧版（Toonz 7.0 以前）：`<keycolor frame="N">r g b m</keycolor>`，仅克隆基础样式并替换主色。

### 4.4 真实 `.tpl` 样例逐字段注解

摘自 OpenToonz 仓库 `stuff/studiopalette/Global Palettes/skin.tpl`：

```xml
<palette name="1464902653_15724">          <!-- Studio Palette 全局 ID -->
  <version>
    71 0                                   <!-- 调色板格式版本 71.0 -->
  </version>
  <styles>
    <style>
      "|-1464902653_15724-0"color_0 3 255 255 255 0
      <!-- Token 1: "|..." = globalName (注意引号后紧贴 color_0 无空格!)
           Token 2: color_0 = 样式名称
           Token 3: 3       = TSolidColorStyle (纯色)
           Token 4-7: 255 255 255 0 = RGBA (styleId=0 透明色) -->
    </style>
    <style>
      "|-1464902653_15724-1"color_1 3 45 34 30 255
    </style>
  </styles>
  <stylepages>
    <page>
      <name>
        colors                             <!-- 分页名称 -->
      </name>
      <indices>
        0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24
      </indices>
    </page>
  </stylepages>
  <shortcuts>
    0 1 -1 -1 -1 -1 -1 -1 -1 -1            <!-- 键 '0'->style 0, '1'->style 1, 其余未绑定 -->
  </shortcuts>
</palette>
```

对照 `stuff/studiopalette/Global Palettes/Default Palettes/Toonz_Vector_Palette.tpl`（Level 默认调色板）：根节点为 `<palette id='1'>`，无 `globalName` 前缀，直接写出 `color_0 3 255 255 255 0` 与 `color_1 3 0 0 0 255`，快捷键为 `-1 0 1 -1 -1 -1 -1 -1 -1 -1`。

---

## 5. Python 解析器实现指引（面向 `pyopentoonz`）

### 5.1 推荐分层架构

由于第 2.5 节列出的 8 项非标准 XML 特性，建议在 `pyopentoonz` 中采用 **3 层流式架构**：

1. **容器解压层**：读取文件头 4 字节，若为 `b"TABc"` 或 `b"TNZC"` 则用 `lz4.frame.decompress` 解包为 UTF-8 字节串，否则直接解码文本（推荐 `utf-8` + `errors="replace"`）。
2. **兼容 `TIStream` 的词法/游标流（`TStreamReader`）**：
   - 维护字节/字符偏移 `pos`、当前预读标签 `current_tag`、标签栈 `tag_stack`、版本号 `version: tuple[int, int]` 与指针去重表 `persist_table: dict[int, Any]`。
   - 精确复刻 `read_string()`（双引号串支持 `\"`/`\\`/`\'` 反转义，结束后**不要求后续必须有空白**，完美解决 `"|..."color_0` 粘连）、`read_filepath()`（双引号串反转义 `\\` 和 `\"` 同时保留孤立单个 `\`）、`read_int()`、`read_float()`、`read_pixel32()`、`match_tag()`、`match_end_tag()`、`eos()`。
3. **领域数据模型（Dataclasses）**：

```python
from dataclasses import dataclass, field
from typing import Optional

@dataclass
class CellRun:
    start_row: int
    count: int
    level_id: int          # 指向 Level.persist_id
    start_fid: str         # 如 "0001", "0001a", "-"
    increment: int         # 0=Hold, 1=顺播, -1=倒播

@dataclass
class DoubleKeyframe:
    seg_type: str          # "L", "S", "E", "Ep", "C", "Exp", "Ex", "F", "SimShape"
    frame: float
    value: float = 0.0
    speed_in: tuple[float, float] = (0.0, 0.0)
    speed_out: tuple[float, float] = (0.0, 0.0)
    linked: bool = True
    step: int = 1
    expression: str = ""
    unit: str = ""

@dataclass
class ColorStyle:
    style_id: int
    tag_id: int            # 3=Solid, 4=Texture, 4001=MyPaint, ...
    name: str
    flags: int = 0
    global_name: str = ""
    original_name: str = ""
    is_edited: bool = False
    rgba: tuple[int, int, int, int] = (0, 0, 0, 255)
    raw_payload: list[str] = field(default_factory=list)
```

### 5.2 必须处理的边界情况清单

1. **指针表作用域与前向/交叉引用**：`persist_table` 在整个 `.tnz` 文件内全局共享，但 `<childLevel>` 内的子 `<xsheet>` 也共享同一张 `TIStream::Imp::m_table`。遇到 `<tag id='N'/>`（自闭合）时直接查表返回已有对象引用，切勿重新构造或调用 `match_end_tag()`。
2. **未知 `tagId` 的容错跳过**：对于 `pyopentoonz` 暂未实现全部参数的特殊 `TColorStyle`（如 `103..1160`）或未知 `TFx` 插件节点，当识别到未知样式或 FX 时，可记录 `tag_id` 并调用 `skip_current_tag()`（改进版：跳过时需正确忽略引号与注释中的 `<` / `>`）以保证整个场景仍可成功解析。
3. **Xsheet RLE 展开与空帧**：`TXshLevelColumn` 中 `r` 为 0-based 行号；当 `fid` 含字母后缀（如 `0001a`）时 `count == 1`；当 `fid == "-"` 时为 `NO_FRAME`（静图单帧），切勿对其做 `int(fid)` 转换。
4. **`TStageObject` 的 `<center>` 偏移取反与默认父节点**：读入 `<center>cx cy ox oy</center>` 后必须令 `offset = (-ox, -oy)`；当未显式出现 `<pegbar id="ColN">` 时，默认父节点为 `Table`，所有通道取默认值（`sx=sy=sc=1.0`，其余 `0.0`）。
5. **`TFilePath` 别名展开**：解析 `+drawings/`、`+inputs/`、`+extras/`、`+palettes/`、`+outputs/`、`+scenes/` 时，需读取同工程目录下的 `*_otprj.xml` 映射表；若以独立模式（standalone）加载，则默认相对 `.tnz` 所在目录解析。
6. **`.tpl` 样式 0 透明色与默认快捷键**：即使文件省略 `<shortcuts>`，解析器应自动填充默认映射 `{str(i): i for i in range(10)}`；`style_id == 0` 应保留为透明色占位。
7. **版本号分支降级**：读取 `<tnz version="M.m">` 时务必解析为 `(int(M), int(m))` 元组进行比较（避免字符串比较 `"71.1" < "8.0"` 的经典 bug），并对 `< (1, 16)` 的旧版 `<pegbarspline>` 和 `< (1, 17)` 的旧版 `<soundColumn>` 提供兼容分支。

---

## 6. 精确源码映射表

所有路径均相对于 OpenToonz 源码仓库根目录核实：

| 标签 / 概念 | C++ 类 / 函数 | 源码文件相对路径 | 精确行号范围 |
| :--- | :--- | :--- | :--- |
| `TIStream` / `TOStream` 接口 | `TIStream`, `TOStream`, `VersionNumber` | `toonz/sources/include/tstream.h` | `L35-L304` |
| 词法、转义、压缩与指针表 | `escape`, `TOStream::*`, `TIStream::*` | `toonz/sources/common/tstream/tstream.cpp` | `L24-L40`, `L200-L1280` |
| `<tnz>` 根、`<generator>`、`<history>` | `ToonzScene::loadTnzFile`, `ToonzScene::save` | `toonz/sources/toonzlib/toonzscene.cpp` | `L65`, `L432-L520`, `L583-L698` |
| `<properties>`、`<outputs>`、`<bgColor>` 等 | `TSceneProperties::saveData`, `loadData` | `toonz/sources/toonzlib/sceneproperties.cpp` | `L213-L825` |
| `<camera>` | `TCamera::saveData`, `loadData` | `toonz/sources/toonzlib/tcamera.cpp` | `L144-L173` |
| `<levelSet>`、`<levels>`、`<folder>` | `TLevelSet::loadData`, `saveData` | `toonz/sources/toonzlib/levelset.cpp` | `L312-L358` |
| `<level>`、`<info>`、`<path>` | `TXshSimpleLevel::loadData`, `saveData` | `toonz/sources/toonzlib/txshsimplelevel.cpp` | `L58`, `L906-L1010`, `L1366-L1406` |
| `<childLevel>` | `TXshChildLevel::loadData`, `saveData` | `toonz/sources/toonzlib/txshchildlevel.cpp` | `L18`, `L41-L62` |
| `<paletteLevel>` | `TXshPaletteLevel::loadData`, `saveData` | `toonz/sources/toonzlib/txshpalettelevel.cpp` | `L15`, `L49-L71` |
| `<soundLevel>` | `TXshSoundLevel::loadData`, `saveData` | `toonz/sources/toonzlib/txshsoundlevel.cpp` | `L17`, `L109-L145` |
| `<soundTextLevel>` | `TXshSoundTextLevel::loadData`, `saveData` | `toonz/sources/toonzlib/txshsoundtextlevel.cpp` | `L10`, `L44-L79` |
| `<xsheet>`、`<columns>` | `TXsheet::loadData`, `saveData` | `toonz/sources/toonzlib/txsheet.cpp` | `L1167-L1317` |
| `<status>` 位掩码与 `<cellMarks>` | `TXshColumn`, `TXshCellColumn::saveCellMarks/loadCellMarks` | `toonz/sources/include/toonz/txshcolumn.h`<br>`toonz/sources/toonzlib/txshcolumn.cpp` | `L76-L82`<br>`L433-L475` |
| `<levelColumn>`、`<cells>`、`<cell>` | `TXshLevelColumn::loadData`, `saveData` | `toonz/sources/toonzlib/txshlevelcolumn.cpp` | `L106-L248`, `L375` |
| `<paletteColumn>` | `TXshPaletteColumn::loadData`, `saveData` | `toonz/sources/toonzlib/txshpalettecolumn.cpp` | `L51-L117` |
| `<zeraryFxColumn>` | `TXshZeraryFxColumn::loadData`, `saveData` | `toonz/sources/toonzlib/txshzeraryfxcolumn.cpp` | `L128-L197` |
| `<soundColumn>`、`<SoundCells>` | `ColumnLevel`, `TXshSoundColumn::loadData/saveData` | `toonz/sources/toonzlib/txshsoundcolumn.cpp` | `L47-L65`, `L228-L286`, `L1148` |
| `<meshColumn>` | `TXshMeshColumn::saveData`, `loadData` | `toonz/sources/toonzlib/txshmeshcolumn.cpp` | `L18`, `L82-L205` |
| `<soundTextColumn>` | `TXshSoundTextColumn::loadData`, `saveData` | `toonz/sources/toonzlib/txshsoundtextcolumn.cpp` | `L70-L163` |
| `<pegbars>`、`<splines>` | `TStageObjectTree::loadData`, `saveData` | `toonz/sources/toonzlib/tstageobjecttree.cpp` | `L377-L485`, `L694` |
| `<pegbar>`、`<parent>`、`<center>`、ID 规则 | `toStageObjectId`, `TStageObjectId::toString`, `TStageObject::saveData/loadData` | `toonz/sources/toonzlib/tstageobject.cpp` | `L124-L142`, `L215-L238`, `L1604-L1835` |
| `<pegbarspline>`、`<stroke>` | `TStageObjectSpline::loadData`, `saveData` | `toonz/sources/toonzlib/tstageobjectspline.cpp` | `L15`, `L186-L286` |
| `<default>`、`<keyframes>` | `TDoubleParam::loadData`, `saveData` | `toonz/sources/common/tparam/tdoubleparam.cpp` | `L461`, `L1070-L1255` |
| `<L>`/`<S>`/`<E>`/`<Ep>`/`<C>`/`<Ex>`/`<F>`/`<prev>` | `TDoubleKeyframe::saveData`, `loadData` | `toonz/sources/common/tparam/tdoublekeyframe.cpp` | `L22-L162` |
| `<fxnodes>`、`<internal>`、`<terminal>`、`<output>` | `FxDag::saveData`, `loadData` | `toonz/sources/toonzlib/fxdag.cpp` | `L232-L338` |
| `<fxnode>` 集合 | `TFxSet::loadData` | `toonz/sources/toonzlib/tcolumnfxset.cpp` | `L95-L115` |
| `<params>`、`<ports>`、`<paramsLinkedTo>` | `TFx::loadData`, `saveData` | `toonz/sources/common/tfx/tfx.cpp` | `L729-L935` |
| `<palette>`、`<version>`、`<styles>`、`<stylepages>`、`<animation>`、`<shortcuts>` | `TPalette::saveData`, `loadData` | `toonz/sources/common/tvrender/tpalette.cpp` | `L620-L900` |
| `<style>` 头部词法（flags/global/orig/name/tagId） | `TColorStyle::save`, `load` | `toonz/sources/common/tvrender/tcolorstyles.cpp` | `L498-L575` |
| 纯色样式 `tagId=3` | `TSolidColorStyle::getTagId`, `loadData`, `saveData` | `toonz/sources/common/tvrender/tsimplecolorstyles.cpp` | `L767-L781` |
| 纹理样式 `tagId=4` | `TTextureStyle::getTagId`, `loadData`, `saveData` | `toonz/sources/toonzlib/imagestyles.cpp` | `L144`, `L794-L859` |
| MyPaint 笔刷样式 `tagId=4001` | `TMyPaintBrushStyle::loadData`, `saveData` | `toonz/sources/toonzlib/mypaintbrushstyle.cpp` | `L484-L518` |
