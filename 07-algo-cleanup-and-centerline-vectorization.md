# OpenToonz 扫描清稿与中线矢量化引擎（Scan Cleanup & Centerline Vectorization Engine）

本文基于 OpenToonz 源码仓库（`toonz/sources/toonzlib/`、`toonz/sources/include/toonz/` 与 `toonz/sources/tcleanupper/`）进行源码级深度剖析，系统阐述 OpenToonz 从传统手绘纸稿扫描图像出发，经由**扫描清稿引擎（`TCleanupper`）**生成带墨线索引与抗锯齿色调的 `.tlv` 彩色映射光栅（`TRasterCM32` / `TPixelCM32`），再经由**中线矢量化引擎（`VectorizerCore`）**提取像素轮廓、构建弱简单最优多边形、运行事件驱动直骨架（Straight Skeleton）波前推进、组织骨架图并拟合为带可变厚度二次贝塞尔样条 `TStroke` 的完整算法架构与工程实现。

---

## 1. 端到端管线总览

OpenToonz 的传统纸上动画数字化流程由两个既可串联又可独立运行的计算引擎组成：

1. **扫描清稿引擎（Scan Cleanup Engine，`TCleanupper`）**：将扫描得到的灰度图（`TRasterGR8`）或全彩图（`TRaster32P`）进行定位孔自动对齐与去倾斜（Autocenter）、直方图/黑电平自动校正（Auto-Adjust）、仿射重采样（Resample）、基于 HSV 空间的黑线/彩色阴影线分离（`preprocessColors`）、亮度/对比度查找表映射（`TransfFunction`）、去噪（`TRop::despeckle`）与形态学抗锯齿（`TRop::antialias`），最终输出 `TToonzImageP`（底层为 32 位 `TRasterCM32`，持久化为 `.tlv` + `.tpl`）。
2. **中线矢量化引擎（Centerline Vectorization Engine，`VectorizerCore`）**：既可直接消费清稿产出的 `TToonzImageP`（`TRasterCM32`），也可消费普通全彩/灰度光栅 `TRasterImageP`（`TRaster32P` / `TRasterGR8`）或非抗锯齿（NAA，如 RETAS）上色稿（经 `Naa2TlvConverter` 预处理为 `TToonzImageP`）。其内部执行 6 阶段计算几何管线：`polygonize` → `skeletonize` → `organizeGraphs` → `calculateSequenceColors` → `conversionToStrokes` → `applyStrokeColors`，并由 `VectorizerCore::vectorize` 应用仿射变换、区域填充上色（`applyFillColors`）和边界方向对齐，最终输出 `TVectorImageP`。

### 1.1 核心数据结构演进表

| 阶段 | 核心数据结构 / 类 | 定义文件 | 语义与内存表示 |
| :--- | :--- | :--- | :--- |
| 扫描输入 | `TRasterGR8` / `TRaster32P` (`TRasterImageP`) | `toonz/sources/include/trasterimage.h` | 8 位灰度或 32 位 RGBA 扫描原稿 |
| 清稿参数 | `CleanupParameters`、`TargetColors`、`TCleanupStyle` | `toonz/sources/include/toonz/cleanupparameters.h` | 相机/DPI、定位孔 FDG、线稿模式、黑白/彩色清理样式 |
| 清稿中间态 | `CleanupPreprocessedImage` | `toonz/sources/include/toonz/tcleanupper.h` | 缓存预处理后的 `TToonzImageP`、预览 LUT 与 `m_appliedAff` |
| 清稿输出 | `TRasterCM32` / `TPixelCM32` (`TToonzImageP`) | `toonz/sources/include/tpixelcm.h` | 32 位位域：`ink(12b) \| paint(12b) \| tone(8b)` |
| 轮廓追踪 | `Signaturemap`、`RawBorder`、`BorderList` | `toonz/sources/toonzlib/tcenterlinepolygonizer.cpp` | 0-padded 像素位图+签名图、整数网格像素角点环、内外轮廓层级 |
| 最优多边形 | `ContourNode`、`Contour`、`ContourFamily`、`Contours` | `toonz/sources/toonzlib/tcenterlinevectP.h` | 弱简单多边形顶点（含位置、角平分线速度、角动量、凹凸性） |
| 直骨架图 | `SkeletonGraph` (`Graph<T3DPointD, SkeletonArc>`) | `toonz/sources/toonzlib/tcenterlinevectP.h` | 3D 骨架节点 $(x, y, z)$（$z$ 为半线宽/高度）与生成元弧 |
| 拓扑组织 | `Sequence`、`JointSequenceGraph`、`VectorizerCoreGlobals` | `toonz/sources/toonzlib/tcenterlinevectP.h` | 将度 $\neq 2$ 的分叉点与度 $=2$ 的链条打包为序列图 |
| 矢量输出 | `TVectorImageP`、`TStroke`、`TThickPoint` | `toonz/sources/include/toonz/tcenterlinevectorizer.h` | 二次贝塞尔样条链（每控制点含 $(x, y, \text{thick})$）及闭合填充区域 |

### 1.2 端到端数据流架构图

```mermaid
flowchart TD
    A["扫描原稿 (TRasterGR8 / TRaster32P)"] --> B["TCleanupper::getResampleValues\n计算 DPI 缩放与 doAutocenter 定位孔对齐"]
    B --> C{"m_lineProcessingMode"}
    C -- "lpNone" --> D["TCleanupper::autocenterOnly\n仅几何校正输出光栅"]
    C -- "lpGrey" --> E["Auto-Adjust (Histogram / HistoL / BlackEq)\n+ TRop::resample"]
    C -- "lpColor" --> F["TRop::resample + 白底合成\n+ preprocessColors (HSV 黑线/彩线分离)"]
    E --> G["CleanupPreprocessedImage\n(暂存于 TImageCache)"]
    F --> G
    G --> H["TCleanupper::finalize\nTransfFunction 亮度/对比度 LUT\n+ TRop::despeckle + TRop::antialias"]
    H --> I["TToonzImageP (.tlv)\nTRasterCM32 (12b ink | 12b paint | 8b tone)"]

    I --> J["VectorizerCore::vectorize"]
    A -. "直接矢量化或 NAA 源" .-> J
    J --> K{"c.m_outline?"}
    K -- "true" --> L["newOutlineVectorize\n(轮廓模式矢量化)"]
    K -- "false" --> M["VectorizerCore::centerlineVectorize"]
    M --> N{"m_naaSource?"}
    N -- "true" --> O["Naa2TlvConverter::process / makeTlv\n转换为 TRasterCM32 + TRop::expandPaint"]
    N -- "false" --> P["输入 TRasterP\n(若为 TLV 则 clone + TRop::expandPaint)"]
    O --> Q["polygonize\nSignaturemap 二值化 + 轮廓追踪 + DP 最优多边形"]
    P --> Q
    Q --> R["skeletonize\n事件驱动 Straight Skeleton 波前推进"]
    R --> S["organizeGraphs\n提取单序列 / 环序列 / JointSequenceGraph"]
    S --> T["calculateSequenceColors\n沿骨架采样 ink 并在变色处切分序列"]
    T --> U["conversionToStrokes\nSequenceSimplifier 折线简化\n+ SequenceConverter 二次贝塞尔 L2 拟合"]
    U --> V["applyStrokeColors\n样式赋值 + 交叉口遮挡排序 (orderColoredStrokes)"]
    V --> W["后处理: reduceThickness / setSelfLoop / addFrameStrokes\n+ m_affine 变换 + applyFillColors + 方向对齐"]
    W --> X["TVectorImageP (TStroke 集合与 TRegion 区域)"]
```

### 1.3 命令行清稿工具 `tcleanupper` 与 `toonzlib` 的关系

OpenToonz 提供了独立的无头（Headless）批量清稿可执行程序，源码位于 `toonz/sources/tcleanupper/tcleanupper.cpp`（共 858 行）。其与 `toonzlib` 的协作逻辑如下：

1. **双模式输入**：既支持加载完整场景文件（`.tnz`，通过 `scene->loadNoResources(fp)` 并调用 `searchLevelsToCleanup` 遍历 Xsheet 及子 Xsheet 中的 `TZP_XSHLEVEL`/`OVL_XSHLEVEL`/`TZI_XSHLEVEL` 层级），也支持直接传入 `.cln` 清稿配置文件路径（自动查找同目录同名 `.tif` 或序列 `..tif` 并临时挂载到场景 Xsheet，`toonz/sources/tcleanupper/tcleanupper.cpp:631-671`）。
2. **参数优先级**：对每个待清稿层级，优先查找同路径同名 `.cln` 文件（`loadSettings`），若不存在则回退到场景全局 `CleanupParameters`（`restoreGlobalSettings`），随后调用 `TCleanupper::instance()->setParameters(params)`。
3. **清稿与 NoPaint 备份**：调用 `TCleanupper::process` 与 `TCleanupper::finalize` 生成 `.tlv`（当 `m_lineProcessingMode != lpNone` 时同时调用 `createToonzPaletteFromCleanupPalette()` 生成 `.tpl`），并根据偏好设置 `isSaveUnpaintedInCleanupEnable()` 将未上色备份写入 `nopaint/` 目录（后缀 `_np`）。

---

## 2. 扫描清稿（Cleanup）核心算法

扫描清稿的核心调度器是单例类 `TCleanupper`（`toonz/sources/toonzlib/tcleanupper.cpp`），其将清稿分为**预处理（`process`）**与**后处理（`finalize`）**两阶段，从而支持在 GUI 中对亮度、对比度、去噪和抗锯齿进行实时预览而无需重复执行昂贵的定位孔检测与重采样。

### 2.1 自动对齐与去倾斜（Autocenter / Pegbar）

自动对齐逻辑由 `TCleanupper::getResampleValues`（`tcleanupper.cpp:397-498`）、`TCleanupper::doAutocenter`（`tcleanupper.cpp:900-1007`）与底层定位孔识别模块 `toonz/sources/toonzlib/autopos.cpp` 协同完成。

#### 1. 定位孔模板（FDG）与两种对齐模式
`CleanupParameters` 通过 `FdgManager`（`toonz/sources/toonzlib/cleanupparameters.cpp:27-160`）加载配置目录 `fdg/` 下的 `.fdg` 规格表，存入 `CleanupTypes::FDG_INFO`：
- **`AUTOCENTER_CTR`**：固定中心校正模式，直接读取预设的 `ctr_x`、`ctr_y`（毫米转像素 `mmToPixel`）、`ctr_angle`（度）和 `ctr_skew`（剪切角，度）。
- **`AUTOCENTER_FDG`**：基于定位孔（Pegbar）自动视觉识别模式。

#### 2. 定位孔检测与三孔匹配（`autopos.cpp`）
在 `AUTOCENTER_FDG` 模式下：
1. 根据 `m_pegSide`（`PEGS_BOTTOM` / `PEGS_TOP` / `PEGS_LEFT` / `PEGS_RIGHT`）与 `compute_strip_pixel(&fdg_info, xdpi) + 1` 限定图像边缘的条带搜索区域。
2. `get_image_rotation_and_center`（`autopos.cpp:1239-1345`）调用 `find_dots` 在条带内提取暗色连通域（`DOT`，记录质心 $(x, y)$、包围盒与面积 `area`），并过滤掉面积小于 $\text{min\_area} \times \text{PERCENT}$ 的噪点。
3. `compare_dots`（`autopos.cpp:1350-1490`）遍历所有候选三元组 $(i, j, k)$，以**孔间距平方误差与面积绝对误差之和**作为代价函数寻找最优匹配：
   $$v(i, j, k) = (d_{ij} - d^{\text{ref}}_{01})^2 + (d_{ik} - d^{\text{ref}}_{02})^2 + |A_i - A^{\text{ref}}_0| + |A_j - A^{\text{ref}}_1| + |A_k - A^{\text{ref}}_2|$$
   其中 $d_{ij} = \sqrt{(x_i - x_j)^2 + (y_i - y_j)^2}$。
4. **旋转角与中心点计算**：利用匹配到的三个孔 $(p_0, p_1, p_2)$ 计算相邻两段倾角的平均值：
   - 当 `PEGS_LEFT` / `PEGS_RIGHT` 时：$\theta = \frac{1}{2}\sum_{i=0}^{1} \arctan\left(\frac{\Delta x_i}{\Delta y_i}\right)$
   - 当 `PEGS_BOTTOM` / `PEGS_TOP` 时：$\theta = -\frac{1}{2}\sum_{i=0}^{1} \arctan\left(\frac{\Delta y_i}{\Delta x_i}\right)$
   - 定位孔组中心 $(c_x, c_y)$ 以中间孔 $p_1$ 为基准沿 $\theta$ 方向补偿偏移量 $\frac{W_{\text{peg}}}{2} - \text{refPegOffset}$；输出图像中心 $(c_{p,\text{out}}, c_{q,\text{out}})$ 再根据 `dist_ctr_to_ctr_hole` 沿定位孔所在边方向平移（`tcleanupper.cpp:987-1000`）。

#### 3. 完整仿射变换矩阵与重采样滤波器
`TCleanupper::getResampleValues`（`tcleanupper.cpp:469-496`）按以下顺序复合仿射矩阵 $A$：
1. 剪切（仅 `AUTOCENTER_CTR` 且 $\text{skew} \neq 0$）：
   $$P_{\text{skew}} = \begin{pmatrix} \cos(\text{skew}) & 0 & 0 \\ \sin(\text{skew}) & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}$$
2. 缩放与自动旋转，并将输入中心 $(c_{x,\text{in}}, c_{y,\text{in}})$ 映射到输出中心 $(c_{p,\text{out}}, c_{q,\text{out}})$：
   $$A_0 = \text{place}\Big(S(s_x, s_y) \cdot P_{\text{skew}} \cdot R(\text{angle}),\ (c_{x,\text{in}}, c_{y,\text{in}}) \to (c_{p,\text{out}}, c_{q,\text{out}})\Big)$$
   其中 $s_x = \text{outDpi}_x / \text{dpi}_x,\ s_y = \text{outDpi}_y / \text{dpi}_y$（若原图无 DPI 则默认 `65.0`）。
3. 依次左乘用户定义的 90° 旋转（`m_rotate`）、水平/垂直镜像（`m_flipx`, `m_flipy`）及平移偏移（`m_offx * outDpi.x / 2`、`m_offy * outDpi.y / 2`，非 Camera Test 时生效）。
4. **锐度与模糊半径公式**（`tcleanupper.cpp:494-495`）：
   $$\text{max\_blur} = 20.0 \sqrt{|s_x|}, \qquad \text{blur} = (\text{max\_blur})^{\frac{100 - \text{sharpness}}{99}}$$
   当 `sharpness = 100` 时 $\text{blur} = 1.0$（最锐利）；当 `sharpness` 降低时模糊半径呈指数增长。
5. **重采样滤波器选择**（`tcleanupper.cpp:698-705`）：
   - 当输入输出 DPI 相同（`isSameDpi`，容差 `0.1`）：使用 `TRop::ClosestPixel`（最近邻，避免无缩放时引入模糊）；
   - Camera Test 预览：使用 `TRop::Triangle`（双线性/三角滤波）；
   - 正式清稿缩放：使用 `TRop::Hann2`（Hann 窗高质量滤波）。重采样后对 32 位图像调用 `TRop::addBackground(tmp_ras, TPixel32::White)` 将半透明边缘合成到白底。

### 2.2 预处理与线稿处理模式（Line Processing Modes）

`CleanupParameters::m_lineProcessingMode` 定义三种模式（`cleanupparameters.h:127`）：
- **`lpNone` (0)**：不做线稿分离，仅执行 `autocenterOnly` 几何校正并输出普通光栅（默认格式 `m_lpNoneFormat = "tif"`）。
- **`lpGrey` (1)**：灰度清稿模式。
  - 若启用 `m_autoAdjustMode`（`AUTO_ADJ_HISTOGRAM` 帧间直方图匹配、`AUTO_ADJ_HISTO_L` 或 `AUTO_ADJ_BLACK_EQ` 黑电平均衡，实现在 `toonz/sources/toonzlib/autoadjust.cpp`），在重采样前先将原图转灰度并在反变换裁剪窗口内完成亮度均衡（`tcleanupper.cpp:587-646`）。
  - 预处理阶段**不做阈值分割**，直接将 8 位灰度值暂存在 `TRasterCM32` 的低位中，全部阈值与色调映射推迟到后处理的 `brightnessContrastGR8` 完成（`tcleanupper.cpp:729-755`）。
- **`lpColor` (2)**：彩色线稿模式（支持黑线 + 最多 7 种彩色阴影线，由 `#define MAX_N_PENCILS 8` 限制）。预处理阶段调用 `preprocessColors` 执行 HSV 空间分离。

### 2.3 黑线与彩色线稿分离数学模型

清稿调色板中，索引 `0` 为纸张背景（Paper），索引 `1` 为 `TBlackCleanupStyle`（主轮廓黑线，TagId `2002`），索引 $\ge 2$ 为 `TColorCleanupStyle`（红/蓝/绿等 Match-Line 彩色线稿，TagId `2001`）。

在 `TargetColors::update`（`toonz/sources/toonzlib/cleanuppalette.cpp:94-124`）中，样式参数被统一打包到 `TargetColor`：
- 对 `TBlackCleanupStyle`：`m_hRange` 存储 `m_colorThreshold`（默认 `70`），`m_threshold` 存储 `m_whiteThreshold`（默认 `10`）。
- 对 `TColorCleanupStyle`：`m_hRange` 存储色相容差 `m_hRange`（默认 `60.0`），`m_threshold` 存储 `m_lineWidth`（默认 `90.0`）。
- 若 `m_noAntialias == true`，所有样式的 `m_contrast` 被强制置为 `100`（二值硬边）。

#### 1. HSV 色彩空间转换与参数预计算
`TCleanupper::preprocessColors`（`tcleanupper.cpp:1079-1122`）将目标样式转换为 `TargetColorData`（`tcleanupper.cpp:159-177`）：
- 对每个彩色线稿 $i \ge 2$（色相 $H_i \in [0, 360)$）：
  - 饱和度下限：$S_{\text{lower}, i} = 1.0 - \frac{\text{lineWidth}_i}{100.0}$
  - 色相区间：$[H_{\text{lower}, i}, H_{\text{upper}, i}] = \left[(H_i - \frac{\text{hRange}_i}{2}) \bmod 360,\ (H_i + \frac{\text{hRange}_i}{2}) \bmod 360\right]$
- 对黑线样式（索引 `1`，原始明度 $V_1$）：
  - 有效明度上限（被视为潜在黑线的阈值）：
    $$V_{\text{black}} = V_1 + \left(1.0 - \frac{\text{whiteThreshold}}{100.0}\right)$$
  - 色度（Chroma）仲裁阈值：
    $$C_{\text{thres}} = \left(1.0 - \frac{\text{colorThreshold}}{100.0}\right)^2$$

#### 2. 逐像素分离与混合 Tone 公式（`preprocessColor`，`tcleanupper.cpp:1013-1075`）
对每个不透明（`pix.m == 255`）且非纯白的像素，计算其 $(H, S, V)$：

1. **步骤一：彩色线稿（Match-Line）最近色相匹配**
   在所有彩色线稿 $i \in \{2, \dots, N-1\}$ 中寻找环形色相距离最小者 $i^*$：
   $$d_H(H, H_i) = \min\big(|H - H_i|,\ 360^\circ - |H - H_i|\big)$$
   若满足 $S > S_{\text{lower}, i^*}$ 且 $H$ 落在 $[H_{\text{lower}, i^*}, H_{\text{upper}, i^*}]$ 环形区间内，则像素归属为彩色线稿 $\text{idx} = i^*$，其初始色调（Tone）由饱和度线性映射：
   $$T_{\text{color}} = 255.0 \cdot \frac{1.0 - S}{1.0 - S_{\text{lower}, i^*}}$$
   （$S = 1 \implies T = 0$ 纯墨；$S \to S_{\text{lower}} \implies T \to 255$ 透明纸底）。否则 $\text{idx} = -1,\ T = 255$。

2. **步骤二：黑线（Outline）检测与黑/彩交叉混合**
   若像素明度 $V < V_{\text{black}}$，则判定为黑线敏感像素，**无论此前是否匹配到彩色线稿，其 Tone 均乘以明度衰减因子**：
   $$T_{\text{final}} = T \cdot \frac{V}{V_{\text{black}}}$$
   - 若此前未匹配彩线（$T = 255$），则 $T_{\text{final}} = 255 \cdot \frac{V}{V_{\text{black}}}$；
   - 若此前已匹配彩线（交叉争议像素），则 $T_{\text{final}} = 255 \cdot \frac{1 - S}{1 - S_{\text{lower}, i^*}} \cdot \frac{V}{V_{\text{black}}}$，该**乘积混合（Product Blending）**保证了黑线与红蓝阴影线交汇处的抗锯齿过渡平滑自然。
   - **最终归属仲裁（Chroma Test）**：若 $\text{idx} < 0$ 或像素色度 $S \cdot V < C_{\text{thres}}$，则归属为黑线 $\text{idx} = 1$；否则保留彩色线稿索引 $\text{idx} = i^*$。

3. **步骤三：写入 `TPixelCM32`**
   若 $\text{idx} > 0$ 且 $T_{\text{final}} < 255$，写入 `TPixelCM32(idx, 0, tone)`；否则写入默认纸张像素 `TPixelCM32()`（`ink=0, paint=0, tone=255`）。

### 2.4 亮度/对比度 LUT 与 `TPixelCM32` 位编码

在 `toonz/sources/include/tpixelcm.h:20-76` 中，`TPixelCM32` 采用紧凑的 32 位无符号整型 `m_value` 编码：
$$\text{m\_value} = (\text{ink} \ll 20) \mid (\text{paint} \ll 8) \mid \text{tone}$$
- **`ink`（高 12 位，0..4095）**：墨线调色板样式索引；
- **`paint`（中 12 位，0..4095）**：填色调色板样式索引（清稿阶段恒为 `0`）；
- **`tone`（低 8 位，0..255）**：墨线与填色之间的混合权重（`0` 为纯墨 `isPureInk()`，`255` 为纯纸/纯填色 `isPurePaint()`）。

在 `TCleanupper::finalize` 后处理阶段，`TransfFunction`（`tcleanupper.cpp:193-223`）为每支画笔 $p$（`brightness` $b \in [-100, 100]$，`contrast` $c \in [0, 100]$）预计算 256 项分段线性查找表：
$$b_1 = \text{round}(2.55\,b), \quad c_1 = \text{round}(2.55\,c), \quad \text{cont} = \max(1, 255 - c_1), \quad p_2 = 255 - b_1, \quad p_1 = p_2 - \text{cont}$$
$$\text{LUT}_p[t] = \begin{cases} 0, & t \le p_1 \\ \min\left(255,\ \left\lfloor \dfrac{255(t - p_1)}{\text{cont}} \right\rfloor\right), & p_1 < t < p_2 \\ 255, & t \ge p_2 \end{cases}$$
随后依次执行：
1. `brightnessContrast` / `brightnessContrastGR8`：将 `tone` 通过 LUT 映射为 `newTone`，若 `newTone == 255` 则清空为纸张像素，否则将 `ink` 映射为调色板实际 `styleId`（`colors.getColor(ink).m_index`）。
2. `TRop::despeckle(cmout, m_parameters->m_despeckling, ...)`：消除面积低于阈值的孤立噪点。
3. 若启用 `m_postAntialias`：调用 `TRop::antialias(cmout, newRas, 10, m_parameters->m_aaValue)` 执行形态学抗锯齿。

---

## 3. 轮廓提取与多边形化（Polygonization）

中线矢量化的第一阶段 `polygonize`（`toonz/sources/toonzlib/tcenterlinepolygonizer.cpp`）负责将任意光栅转换为一组**弱简单（Weakly Simple）最优多边形** `Contours`（`std::vector<ContourFamily>`），其中每个 `ContourFamily` 包含 1 条外轮廓和若干条内孔洞轮廓，且保证待细化的墨线（黑色）区域恒位于轮廓有向边的**右侧**。

### 3.1 多光栅类型二值化与 `Signaturemap`

`PixelEvaluator<T>::getBlackOrWhite(x, y)`（`tcenterlinepolygonizer.cpp:108-149`）针对三种底层光栅类型定义了统一的墨线/背景二值化准则（`black = 1` 表示墨线，`white = 0` 表示背景）：
- **`TPixel32`（全彩图）**：采用 HSV 明度（Value）并按 Alpha 通道加权（全透明像素被视为白色纸底）：
  $$\max(r, g, b) < m\_\text{threshold} \cdot \frac{m}{255.0}$$
- **`TPixelGR8`（灰度图）**：$\text{value} < m\_\text{threshold}$
- **`TPixelCM32`（Toonz 彩色映射图）**：直接依据色调通道判定（无视墨线本身颜色的明暗，确保浅黄/白色墨线也能被正确提取）：
  $$\text{getTone}() < m\_\text{threshold}$$

`Signaturemap`（`tcenterlinepolygonizer.cpp:159-231`）在原图四周额外填充 1 像素宽的白色（`0`）边界，每个像素占 1 字节：最低位（bit 0）存二值颜色，高 7 位（`>> 1`）存轮廓追踪签名（`inner=0, outer=1, none=2, invalid=3`）。

### 3.2 像素级轮廓追踪、歧义点判定与层级构建

1. **光栅扫描与路径追踪（`extractBorders` & `extractPath`，`tcenterlinepolygonizer.cpp:277-470`）**：
   从下到上、从左到右扫描 `Signaturemap`，每当像素颜色发生黑白跳变且该位置签名为 `none` 时，调用 `extractPath` 沿像素网格左下角点（`RawBorderPoint`）追踪闭合环：
   - 外轮廓（进入黑区）初始方向为向上 `(0, 1)`，内轮廓（进入白孔洞）初始方向为向右 `(1, 0)`。
   - 每步检查前进方向左侧与右侧两个像素（`nextLeftPixel`, `nextRightPixel`）：双黑左转、双白右转、左白右黑直行。
   - **棋盘格歧义角点（Ambiguous Turn）处理**：当 `nextRightPixel == white && nextLeftPixel == black` 时（即 $2 \times 2$ 邻域呈对角黑白交替），调用 `getMinorityCheck`（`tcenterlinepolygonizer.cpp:236-243`）统计外围 8 个像素的黑像素个数；若黑像素 $> 4$（白为少数派），则右转并标记 `RawBorderPoint::right`，否则左转并标记 `RawBorderPoint::left`，以优先连通少数派颜色。
   - **有向面积与去噪（Despeckling）**：追踪过程中实时累加格林公式面积 $\text{area} \mathrel{+}= y \cdot \text{dirX}$。若 $|\text{area}| < m\_\text{despeckling}$，将路径签名标记为 `invalid` 并丢弃。
2. **内外轮廓嵌套层级（`extractBorders`，`tcenterlinepolygonizer.cpp:445-470`）**：
   追踪内孔洞时记录其左侧最近有效外边界的 `xOuterPixel`。扫描结束后，依次将每条外轮廓的签名重置为 `none`，再检查所有未归属的内轮廓的 `(xOuterPixel, y0)` 签名是否变为 `none`，若是则将其归入该外轮廓的 `BorderFamily`，从而以极低开销建立完整的「外轮廓 + 孔洞」树状层级。

### 3.3 Potrace 风格最优多边形化算法

`reduceBorder`（`tcenterlinepolygonizer.cpp:780-845`）实现了类似 Potrace 的五步最优折线逼近算法，在保证多边形**弱简单性**（任意两边不严格相交）的前提下最小化顶点数与几何偏差：

1. **最大可行直段搜索（`furthestKs`，`tcenterlinepolygonizer.cpp:524-628`）**：
   对每个顶点 $i$，寻找最远顶点 $k(i)$，使得存在直线 $\ell$ 满足对所有 $i \le j \le k(i)$ 均有 $L_\infty$ 距离 $d_\infty(\ell, j) \le \frac{1}{2}$（等价于 $d_\infty(j, \overline{ik}) \le 1$）。算法通过维护左右约束向量 `leftConstraint`、`rightConstraint` 构成的锥形可行域并利用 `findNextCorners` 跳步加速；若 4 个轴方向全部出现则立即终止。遇到歧义角点时，强制收紧对应侧约束向量为 `shift`，确保不产生自交。
2. **区间单调化与裁剪（`calculateForwardArcs`，`tcenterlinepolygonizer.cpp:635-701`）**：
   计算 $K[i] = \min_{j \in [i, K[i])} k[j]$，并对端点做单位裁剪 $\text{res}[j] = K[j-1] - 1$，同时当 `m_maxThickness > 0.0` 时执行 `ambiguitiesCheck` 防止多边形中出现 $0^\circ$ 退化角。
3. **前缀和预计算与 $O(1)$ 线段惩罚函数（`calculateSums` & `penalty`，`tcenterlinepolygonizer.cpp:708-771`）**：
   预计算相对坐标前缀和 $\sum x, \sum y, \sum x^2, \sum y^2, \sum xy$。对任意候选边 $(a, b)$（包含 $n = b - a + 1$ 个原始像素点，法向 $\mathbf{v} = \text{rotate90}(P_b - P_a)$），其均方距离惩罚可在 $O(1)$ 时间内算出：
   $$\text{penalty}(a, b) = \sqrt{\frac{v_y^2 F_1 + v_x^2 F_2 - 2 v_x v_y F_3}{n}}$$
   其中 $F_1 = \sum (x_k - x_a)^2,\ F_2 = \sum (y_k - y_a)^2,\ F_3 = \sum (x_k - x_a)(y_k - y_a)$。
4. **动态规划全局最优解（`reduceBorder`，`tcenterlinepolygonizer.cpp:798-827`）**：
   利用 `longestArcFrom` 的弱单调性，先贪心求出最少顶点数 $m$，再从 $j = m-1$ 逆向 DP 最小化累计惩罚 $\text{penaltyToEnd}[k]$，最终输出 `Contour`（每个顶点封装为 `ContourNode` 并继承 `AMBIGUOUS_LEFT/RIGHT` 标志）。

---

## 4. 中线骨架提取（Skeletonization）

第二阶段 `skeletonize`（`toonz/sources/toonzlib/tcenterlineskeletonizer.cpp`，共 2014 行）实现了基于**三维屋顶模型（Roof-Flooding）与波前推进（Wavefront Propagation）**的事件驱动 **Straight Skeleton（直骨架）**算法。

### 4.1 节点运动学方程与 3D 射影表示

在直骨架算法中，多边形的每条有向边以单位法向速度向右侧（墨线内部）匀速平行收缩，同时其高度 $z$ 以单位速度上升（$z$ 轴高度即等于波前推进时间 $t$，也恰好等于该点到原始轮廓边的垂直距离，即**半线宽 / 半径**）。

在 `ContourNode::buildNodeInfos`（`tcenterlineskeletonizer.cpp:544-582`）中，设顶点 $P$ 的入边单位方向为 $\mathbf{e}_{\text{prev}}$、出边单位方向为 $\mathbf{e}$：
1. **凹凸性判定**：若 $\mathbf{e} \times \mathbf{e}_{\text{prev}} < 0$，则该顶点为**凹顶点（Reflex / Concave，`m_concave = 1`）**，否则为凸顶点。
2. **平面角平分线单位方向**：
   $$\mathbf{d}_{xy} = \begin{cases} \dfrac{\mathbf{e} - \mathbf{e}_{\text{prev}}}{\|\mathbf{e} - \mathbf{e}_{\text{prev}}\|} \cdot (\text{m\_concave} ? -1 : 1), & \|\mathbf{e} - \mathbf{e}_{\text{prev}}\| > 0.01 \\ \text{rotate270}(\mathbf{e}), & \text{otherwise} \end{cases}$$
3. **3D 速度向量与高度斜率**：
   $$d_z = \max\big(0,\ \mathbf{d}_{xy} \times \mathbf{e}\big), \qquad \mathbf{m\_direction} = (d_x, d_y, d_z)$$
   注意这里参数化为**平面单位位移步长** $s$（`m_displacement`），因此顶点轨迹为：
   $$\mathbf{P}(s) = \mathbf{P}_0 + s \cdot \mathbf{m\_direction}, \qquad h(s) = z_0 + s \cdot d_z$$
   由于两条夹角为 $\alpha$ 的边相交时，$d_z = \sin(\alpha/2)$，故 $d_z$ 越小意味着尖角越锐利、波前节点在平面上移动越快（$\frac{\mathrm{d}s}{\mathrm{d}h} = \frac{1}{d_z}$）。
4. **普吕克角动量（Plücker Angular Momentum）**：
   $$\mathbf{L} = \mathbf{P}_0 \times \mathbf{m\_direction}$$
   算法大量使用 3D 射线的普吕克内积 $\mathbf{d}_1 \cdot \mathbf{L}_2 + \mathbf{d}_2 \cdot \mathbf{L}_1$ 来直接判定两条空间射线（角平分线或屋顶斜板边界）的相对侧向与共面距离，极大简化了 3D 碰撞检测。

### 4.2 退化修复（Linear Axis）与尖角骨架节点预置

在 `VectorizationContext::prepareContours`（`tcenterlineskeletonizer.cpp:474-540`）中，波前启动前会执行三项关键预处理：
1. **尖角节点预置**：若凸顶点满足 $d_z < 0.6$（较锐利的外角）且 `m_maxThickness > 0`，直接将其作为初始骨架端点压入 `SkeletonGraph` 并标记 `SK_NODE_DROPPED`。
2. **歧义点微扰**：对带 `AMBIGUOUS_RIGHT` 属性的节点沿 `m_direction` 前推 `0.02`，打破严格重合退化。
3. **凹尖角线性轴修复（`repairDegenerations` & `addLinearNodeBefore`，`tcenterlineskeletonizer.cpp:412-468`）**：当凹顶点 $d_z < 0.3$（极尖锐凹角，波前移动极快易引发数值不稳定）且非 `AMBIGUOUS_LEFT` 时，在其前方插入一个零长度虚拟边与新节点（`LINEAR_ADDED`），将极快凹角拆分为两个较慢顶点，并把彼此的边加入 `m_notOpposites` 防止立即自碰撞。

### 4.3 五类波前事件与优先队列调度

所有未来可能发生的拓扑碰撞被抽象为 `Event`（`tcenterlineskeletonizer.cpp:142-186`），按高度 `m_height` 升序（同高度按类型优先级 `special < edge < vertex < split_regenerate < split < failure`）排入最小堆 `Timeline`（`std::priority_queue<Event, std::vector<Event>, EventGreater>`）：

1. **边事件（`Event::edge` / `processEdgeEvent`）**：
   由凸顶点（及凹顶点的邻边检查）触发。联立相邻两顶点的平面射线求交，计算位移 $d_1, d_2$ 与事件高度 $h$（`calculateEdgeEvent`，`tcenterlineskeletonizer.cpp:729-858`）。当某条边收缩为 0 时，消除其两端点并插入一个强制凸的新节点；若新节点 $d_z < 0.7$ 或任一原端点已落点（`SK_NODE_DROPPED`），则在 `SkeletonGraph` 中创建新骨架节点并连接双向 `SkeletonArc`。
2. **三角形极大事件（`processMaxEvent`，`tcenterlineskeletonizer.cpp:1330-1350`）**：
   当某活动轮廓环仅剩最后 3 个顶点（`m_next->m_next == m_prev`）且发生边事件时，三条边同时收缩到一点，输出最终骨架节点并从 `IndexTable` 中彻底移除该活动环。
3. **分裂事件（`Event::split` & `split_regenerate` / `processSplitEvent`）**：
   仅由凹顶点触发（`calculateSplitEvent`，`tcenterlineskeletonizer.cpp:862-911`）。检测凹顶点射线是否撞击同轮廓或其他活动轮廓的对边（`testRayEdgeCollision` 利用屋顶斜板法向 `roofSlabOrthogonal` 和两侧 `SlabGuard` 普吕克角动量判定）。撞击位移公式（`splitDisplacementWith`，`tcenterlineskeletonizer.cpp:1049-1064`）：
   $$s = \frac{\mathbf{n}_{\text{slab}} \cdot (\mathbf{P}_{\text{slab}, xy} - \mathbf{P}_{\text{gen}, xy}) + z_{\text{slab}} - z_{\text{gen}}}{d_{z, \text{gen}} + \mathbf{n}_{\text{slab}} \cdot \mathbf{d}_{\text{gen}, xy}}$$
   事件发生时消除原凹顶点，在撞击点分裂出左右两个新凸节点（并对 `newRightNode` 施加 `0.02 * m_direction` 微扰避免多重碰撞）。通过 `IndexTable` 维护拓扑：**若撞击同一轮廓则一分为二（Split），若撞击不同轮廓（如外轮廓与孔洞）则合二为一（Merge）**。
4. **顶点事件（`Event::vertex` / `processVertexEvent`）**：
   凹顶点射线恰好撞击另一条边的端点（两个波前节点正面相撞），同时消除 `m_generator` 与 `m_coGenerator` 并生成两个新节点（不可强制为凸，可能产生新的凹节点）。
5. **特殊 V 型事件（`Event::special` / `processSpecialEvent`）**：
   夹在两个凹顶点之间的凸顶点同时在左右两条边上发生边事件（$|d_{\text{next}} - d_{\text{prev}}| < 0.1$ 且两凹射线空间距离 $< 0.03$），一次性消除 3 个连续节点并合并为 1 个新节点。

### 4.4 内存上界定理与 `m_maxThickness` 截断机制

- **非原始节点内存上界**（`VectorizationContext::prepareGlobals`，`tcenterlineskeletonizer.cpp:355-384`）：设轮廓族共有 $n$ 个原始节点、$m$ 条轮廓环，则整个波前推进过程中产生的新节点总数严格不超过 $n + 3m - 6$，因此算法可一次性预分配连续数组 `m_nodesHeap`，全程零动态堆分配。
- **`m_maxThickness` 截断与轮廓退化**（`skeletonize`，`tcenterlineskeletonizer.cpp:1660-1755`）：
  当事件高度 $h \ge m\_\text{maxThickness}$ 时提前终止波前循环。所有尚未消除的活动轮廓节点被推进至 $z = m\_\text{maxThickness}$ 平面，沿其所在环首尾相连形成闭合环边，并标记 `SkeletonArc::SS_OUTLINE` / `SS_OUTLINE_REVERSED`。特别地，当 `m_maxThickness == 0.0` 时，完全跳过波前推进，直接将多边形轮廓作为闭合外框输出（等效于轮廓矢量化）。

```mermaid
stateDiagram-v2
    [*] --> PrepareContours: "构建双向环、单位边向、buildNodeInfos"
    PrepareContours --> RepairDegenerations: "凹尖角 (dz < 0.3) 插入 Linear Axis 节点"
    RepairDegenerations --> BuildTimeline: "随机打乱节点顺序计算初始 Event 入堆"
    BuildTimeline --> PopEvent: "m_maxThickness > 0"
    BuildTimeline --> CapAtMaxThickness: "m_maxThickness == 0"

    state PopEvent {
        [*] --> CheckHeight
        CheckHeight --> ValidateEvent: "event.m_height < m_maxThickness"
        CheckHeight --> [*]: "队列空或高度达到 m_maxThickness"
        ValidateEvent --> Recalculate: "coGenerator 已消除或 updateTime 过期"
        Recalculate --> CheckHeight: "重新计算 Event 入堆"
        ValidateEvent --> Dispatch: "事件有效, algorithmicTime++"
        Dispatch --> EdgeOrMax: "edge (余3点则 MaxEvent)"
        Dispatch --> SplitEvent: "split / split_regenerate"
        Dispatch --> VertexEvent: "vertex"
        Dispatch --> SpecialEvent: "special (V型3点合并)"
        EdgeOrMax --> CheckHeight: "新节点计算 Event 入堆"
        SplitEvent --> CheckHeight: "左右新节点入堆 + IndexTable 分裂/合并"
        VertexEvent --> CheckHeight: "左右新节点入堆 + IndexTable 分裂/合并"
        SpecialEvent --> CheckHeight: "新节点入堆"
    }

    PopEvent --> CapAtMaxThickness: "波前循环结束"
    CapAtMaxThickness --> [*]: "剩余活动环推进至 maxThickness\n标记 SS_OUTLINE 输出 SkeletonGraph"
```

---

## 5. 骨架优化与曲线拟合（Adjustments & Conversion）

### 5.1 骨架图组织与交叉口恢复（`tcenterlineadjustments.cpp`）

1. **图拓扑重组（`organizeGraphs`，`tcenterlineadjustments.cpp:42-182`）**：
   直骨架输出的 `SkeletonGraph` 是细粒度的像素级节点网络。`organizeGraphs` 将其按节点度数分类重构：
   - 孤立单点（`nodesCount == 1`）存入 `globals->singlePoints`；
   - 无分叉的两端序列（仅含度 1 与度 2 节点）存入 `globals->singleSequences`；
   - 含度 $\ge 3$ 分叉点的连通分量构建为 `JointSequenceGraph`（以所有度 $\neq 2$ 的节点为顶点，以连接两分叉点的度 2 链条 `Sequence` 为有向边），存入 `globals->organizedGraphs`；
   - 因 `m_maxThickness` 截断产生的剩余闭合度 2 环（Circular Sequences）同样提取到 `globals->singleSequences`。

2. **交叉口恢复（`junctionRecovery`，`tcenterlineadjustments.cpp:188-981`）**：
   直骨架在粗线交叉处常会产生“短桥”畸变（将 X 型交叉拆成两个相邻的 Y 型分叉）。`tcenterlineadjustments.cpp` 完整实现了 5 步交叉口重构算法：
   - **主干道识别（`findRoads`）**：沿序列寻找斜率 $|m\_\text{slope}| < 0.3$（`roadsMaxSlope`）且累计长度大于最大高度 $h_{\max}$ 的平缓段，标记为 `SkeletonArc::ROAD`。
   - **交叉区扩张（`JunctionArea::expandArea`）**：从分叉点出发沿非 `ROAD` 边扩张，吸收相邻分叉点直至遇到 `ROAD` 边（记为 `EnteringSequence`）。
   - **轮廓形态检查（`checkShape`）**：验证交叉区对应的原始多边形边界是否落入进入方向带宽 $h \cdot \text{shapeDistMul}$ 内。
   - **高度加权最小二乘交点求解（`solveJunctionPosition`）**：对所有进入射线 $(\mathbf{P}_k, \mathbf{v}_k, h_k)$ 最小化加权点到直线距离平方和，求解 $2 \times 2$ 线性方程组：
     $$\begin{pmatrix} \sum h_k v_{kx}^2 & \sum h_k v_{kx} v_{ky} \\ \sum h_k v_{kx} v_{ky} & \sum h_k v_{ky}^2 \end{pmatrix} \mathbf{J} = \begin{pmatrix} \sum h_k (v_{ky}^2 P_{kx} - v_{kx} v_{ky} P_{ky}) \\ \sum h_k (v_{kx}^2 P_{ky} - v_{kx} v_{ky} P_{kx}) \end{pmatrix}$$
   - **最优厚度分配（`makeHeights` + `checkCircles`）与回退平滑接入（`sequencesPullBack` + `apply`）**。
   - **源码现状说明**：在 `toonz/sources/toonzlib/tcenterlinevectorizer.cpp:204` 中，`// junctionRecovery(polygons);` 目前处于**注释禁用状态**（原注释指出其与 `m_maxThickness < INF` 尚不兼容），实际生产管线跳过此步骤直接进入颜色采样与曲线拟合。

### 5.2 序列颜色采样与变色切分（`tcenterlinecolors.cpp`）

当输入为 `TRasterCM32` 且 `m_maxThickness > 0` 时，`calculateSequenceColors` 调用 `sampleColor`（`tcenterlinecolors.cpp:108-250`）在转换为贝塞尔曲线**之前**沿原始骨架折线等距采样 `sampleCount = max(L / max(meanThickness, 1.0), 3.0) + 1` 个点：
- 避开序列两端距离端点 $\le z_{\text{end}}$ 的不可靠交叉区；
- 若检测到 `pix.getTone() < threshold` 且 `pix.getInk()` 发生变化，调用 `firstInkChangePosition`（`tcenterlinecolors.cpp:47-81`）在像素步长内二分/线性定位精确变色中点，在此处插入带 `SAMPLECOLOR_SIGN` 标记的新节点并将原序列切分为多条同色子序列。
- 曲线生成后，`applyStrokeColors`（`tcenterlinecolors.cpp:660-700`）为每条 `TStroke` 赋样式 ID，并调用 `orderColoredStrokes` / `sortJS` 根据交叉口的主导墨色（`getBranchPredominance`）对矢量笔画进行前后层级（Z-order）排序。

### 5.3 折线简化与二次贝塞尔样条最小二乘拟合（`tcenterlinetostrokes.cpp`）

> **关键源码核实**：OpenToonz 的 `TStroke` 底层几何表示是**带可变厚度的二次贝塞尔曲线链（Quadratic Bézier Spline，控制点类型为 `TThickPoint(x, y, thick)`）**，而非三次贝塞尔曲线。`tcenterlinetostrokes.cpp` 将每条骨架 `Sequence` 通过两级 Bellman 最短路动态规划转换为最优 `TStroke`。

#### 1. 阶段一：3D 折线简化（`SequenceSimplifier`，`tcenterlinetostrokes.cpp:32-167`）
在 $(x, y, z)$ 三维空间中，以字典序 `(段数 n, 累计平方距离 l)` 为代价运行 Bellman 最短路算法。候选直段 $(a, b)$ 有效的充要条件是所有中间节点 $c$ 到 3D 直线 $\overline{ab}$ 的平方距离满足：
$$d^2(P_c, \overline{ab}) \le \min\big(z_c \cdot 0.75,\ 1.0\big)$$
其中 `Polyg_eps_mul = 0.75`、`Polyg_eps_max = 1.0`。

#### 2. 阶段二：加权 3D 二次贝塞尔对偶拟合（`SequenceConverter`，`tcenterlinetostrokes.cpp:178-690`）
1. **中点插入（`addMiddlePoints`）**：在简化后相邻两内部顶点之间插入中点，形成交替序列（偶数索引为连接锚点，奇数索引为切向引导点）。
2. **厚度加权内积（`ellProd`，`tcenterlinetostrokes.cpp:240-242`）**：为防止线宽剧烈抖动，对 $z$（厚度）分量赋予 **5 倍权重**：
   $$\langle \mathbf{u}, \mathbf{v} \rangle_E = u_x v_x + u_y v_y + 5\, u_z v_z$$
3. **弦长参数化（`parametrize`）**：对区间 $[a, b]$ 按 3D 欧氏弧长归一化参数化到 $t \in [0, 2]$，其中 $[0, 1]$ 对应第一段二次贝塞尔弧，$[1, 2]$ 对应第二段二次贝塞尔弧。
4. **切线约束下的 $C^1$ 连续双二次弧闭式求解（`calculateCPs`，`tcenterlinetostrokes.cpp:452-538`）**：
   固定首尾锚点 $\mathbf{a} = P_i,\ \mathbf{e} = P_j$ 以及首尾切方向 $\mathbf{x} = P_{i+1} - \mathbf{a},\ \mathbf{y} = P_{j-1} - \mathbf{e}$，令两段二次贝塞尔曲线的 5 个控制点为：
   $$\mathbf{C}_0 = \mathbf{a}, \quad \mathbf{C}_1 = \mathbf{a} + \lambda_1 \mathbf{x}, \quad \mathbf{C}_2 = \frac{\mathbf{C}_1 + \mathbf{C}_3}{2}, \quad \mathbf{C}_3 = \mathbf{e} + \lambda_2 \mathbf{y}, \quad \mathbf{C}_4 = \mathbf{e}$$
   由于 $\mathbf{C}_2 = \frac{1}{2}(\mathbf{C}_1 + \mathbf{C}_3)$，两段二次弧在连接点 $\mathbf{C}_2$ 处天然满足 $C^1$ 一阶导数连续。以连续 $L^2$ 积分误差
   $$E(\lambda_1, \lambda_2) = \int_0^1 \big\|B_1(t) - \gamma(t)\big\|_E^2\,\mathrm{d}t + \int_1^2 \big\|B_2(t-1) - \gamma(t)\big\|_E^2\,\mathrm{d}t$$
   对 $\lambda_1, \lambda_2$ 求偏导并令其为 0，导出精确的 $2 \times 2$ 对称线性方程组：
   $$\begin{pmatrix} \frac{1}{3}\langle \mathbf{x}, \mathbf{x} \rangle_E & \frac{1}{5}\langle \mathbf{x}, \mathbf{y} \rangle_E \\ \frac{1}{5}\langle \mathbf{x}, \mathbf{y} \rangle_E & \frac{1}{3}\langle \mathbf{y}, \mathbf{y} \rangle_E \end{pmatrix} \begin{pmatrix} \lambda_1 \\ \lambda_2 \end{pmatrix} = \begin{pmatrix} l_1 \\ l_2 \end{pmatrix}$$
   右端项通过分段线性折线与多项式基的解析积分函数 `int_H`、`int_K` 精确计算。要求矩阵非奇异（$|\det M| \ge 0.01$）、$\lambda_1 \ge 0, \lambda_2 \ge 0$ 且控制点厚度 $C_{1,z} \ge 0, C_{3,z} \ge 0$。
5. **自适应误差阈值校验（`penalty`，`tcenterlinetostrokes.cpp:587-690`）**：
   通过 `int_B0a` / `int_B1a` / `int_B2a` / `int_a2` 计算精确积分残差 $p$，并与由区间平均厚度积分 $p_{\text{thick}}$ 及用户惩罚参数 `m_penalty` 决定的上限比较：
   $$p \le p_{\max} = \min\big(\sqrt{p_{\text{thick}}} \cdot m\_\text{penalty},\ \infty\big)$$
   外层再次使用 Bellman 最短路（按字典序 `(二次弧数 n, 积分误差 l)`，并带剪枝 `l_ji.n == infinity` 时 `break`）拼装出全局最优 `TStroke`。

### 5.4 `VectorizerParameters` 与 `CenterlineConfiguration` 完整参数映射

在源码中，场景持久化与 UI 面板使用的是 `VectorizerParameters`（`toonz/sources/include/toonz/vectorizerparameters.h:222-286`），而传入底层 `VectorizerCore` 的是 `CenterlineConfiguration`（继承自 `VectorizerConfiguration`）。两者通过 `VectorizerParameters::getCenterlineConfiguration(double frame)`（`toonz/sources/toonzlib/vectorizerparameters.cpp:225-244`）精确转换（`frame` 为当前帧在序列中的归一化权重 $\in [0, 1]$）：

| UI / 场景参数 (`VectorizerParameters`) | 底层参数 (`CenterlineConfiguration` / 基类) | 精确转换公式与默认值 | 生效阶段与算法作用 |
| :--- | :--- | :--- | :--- |
| `m_cThreshold` | `m_threshold`（基类） | `m_cThreshold * 25`（默认 `200`） | `polygonize` 二值化阈值（HSV V / GR8 value / CM32 tone）及 `sampleColor` 采样阈值 |
| `m_cAccuracy` $\in [1, 10]$ | `m_penalty` | `10 - m_cAccuracy`（默认 `0.5`） | `SequenceConverter::penalty` 误差上限系数 $p_{\max} = \sqrt{p_{\text{thick}}} \cdot m\_\text{penalty}$；精度越高，`m_penalty` 越小，分段越密 |
| `m_cDespeckling` | `m_despeckling` | `m_cDespeckling * 2`（默认 `10`） | `extractPath` 最小轮廓面积阈值，丢弃 $|\text{area}| < m\_\text{despeckling}$ 的噪点环 |
| `m_cMaxThickness` | `m_maxThickness` | `m_cMaxThickness / 2.0`（默认 `100.0`） | `skeletonize` 波前推进高度截断上限（半径像素）；设为 `0.0` 退化为纯轮廓闭合线 |
| `m_cThicknessRatioFirst` / `m_cThicknessRatioLast` | `m_thicknessRatio` | $(1 - w) R_{\text{first}} + w R_{\text{last}}$（默认 `100.0`） | `centerlineVectorize` 末尾 `reduceThickness` 按百分比线性缩放所有控制点 `thick` |
| `m_cMakeFrame` | `m_makeFrame` | 直接透传（默认 `false`） | `addFrameStrokes` 在图像边界添加样式 0 的闭合透明框，辅助边界区域闭合填色 |
| `m_cPaintFill` | `m_leaveUnpainted`（基类） | `!m_cPaintFill`（默认 `true`） | `VectorizerCore::vectorize` 中控制 `applyFillColors` 是否为闭合区域自动填色 |
| `m_cNaaSource` | `m_naaSource` | 直接透传（默认 `false`） | `centerlineVectorize` 开头调用 `Naa2TlvConverter` 将无抗锯齿彩稿转为 `TRasterCM32` |
| `m_cAlignBoundaryStrokesDirection` | `m_alignBoundaryStrokesDirection`（基类） | 直接透传（默认 `false`） | `VectorizerCore::vectorize` 末尾统一边界笔画为顺时针方向 |
| （运行期注入） | `m_affine` / `m_thickScale`（基类） | 单位阵 / `1.0` | `VectorizerCore::vectorize` 将像素坐标系的笔画变换到矢量坐标系并缩放线宽 |
| `m_isOutline` | `m_outline`（基类） | `false`（中线）/`true`（轮廓） | `VectorizerCore::vectorize` 顶层分支：分流至 `centerlineVectorize` 或 `newOutlineVectorize` |

---

## 6. 精确源码映射表与工程调优指南

### 6.1 核心源码映射表

| 模块 | 类 / 函数 | 文件路径 | 行号范围 | 核心职责 |
| :--- | :--- | :--- | :--- | :--- |
| 清稿参数 | `CleanupParameters` / `FdgManager` | `toonz/sources/toonzlib/cleanupparameters.cpp` | `30-260` | `.fdg` 定位孔模板解析、输出 DPI 与缩放比计算 |
| 清稿样式 | `TCleanupStyle` / `TColorCleanupStyle` / `TBlackCleanupStyle` | `toonz/sources/toonzlib/cleanupcolorstyles.cpp` | `12-379` | 清稿调色板样式（TagId 2001/2002）与参数存取 |
| 调色板桥接 | `TargetColors::update` / `createToonzPalette` | `toonz/sources/toonzlib/cleanuppalette.cpp` | `30-124` | 清稿样式转为 `TargetColors` 与输出 `.tpl` 调色板 |
| 清稿核心 | `TCleanupper::getResampleValues` / `process` | `toonz/sources/toonzlib/tcleanupper.cpp` | `397-783` | 仿射矩阵构建、Auto-Adjust、Hann2/ClosestPixel 重采样 |
| 自动对齐 | `TCleanupper::doAutocenter` / `get_image_rotation_and_center` | `toonz/sources/toonzlib/tcleanupper.cpp` / `autopos.cpp` | `900-1007` / `1239-1490` | 定位孔条带扫描、三孔误差最小匹配、倾角与中心计算 |
| 色彩分离 | `preprocessColor` / `TCleanupper::preprocessColors` | `toonz/sources/toonzlib/tcleanupper.cpp` | `1013-1122` | HSV 色相/饱和度/明度/色度分离与乘积 Tone 混合 |
| 清稿后处理 | `TransfFunction` / `finalize` / `doPostProcessing*` | `toonz/sources/toonzlib/tcleanupper.cpp` | `193-273`, `1128-1342` | 亮度/对比度 256 项 LUT、Despeckle、形态学抗锯齿 |
| 命令行清稿 | `main` / `searchLevelsToCleanup` | `toonz/sources/tcleanupper/tcleanupper.cpp` | `238-858` | 批量无头场景/CLN 清稿与 `nopaint/` 备份管理 |
| 矢量化入口 | `VectorizerCore::vectorize` | `toonz/sources/toonzlib/toutlinevectorizer.cpp` | `1612-1647` | 中线/轮廓分流、仿射变换、`applyFillColors`、边界对齐 |
| 参数转换 | `VectorizerParameters::getCenterlineConfiguration` | `toonz/sources/toonzlib/vectorizerparameters.cpp` | `225-244` | UI 参数到 `CenterlineConfiguration` 的映射与帧插值 |
| 中线主流程 | `VectorizerCore::centerlineVectorize` | `toonz/sources/toonzlib/tcenterlinevectorizer.cpp` | `160-234` | NAA 转换、串联 6 阶段管线、线宽缩放与画框生成 |
| 轮廓多边形 | `extractPath` / `extractBorders` / `reduceBorder` | `toonz/sources/toonzlib/tcenterlinepolygonizer.cpp` | `277-879` | 像素角点追踪、歧义点多数表决、DP 最优多边形化 |
| 直骨架引擎 | `ContourNode::buildNodeInfos` / `Timeline::build` / `Event::process*` / `skeletonize` | `toonz/sources/toonzlib/tcenterlineskeletonizer.cpp` | `412-1755` | 3D 运动学与普吕克动量、Linear Axis 修复、5 类波前事件 |
| 骨架拓扑 | `organizeGraphs` / `junctionRecovery` | `toonz/sources/toonzlib/tcenterlineadjustments.cpp` | `42-981` | `JointSequenceGraph` 构建与（当前禁用的）交叉口恢复 |
| 曲线拟合 | `SequenceSimplifier` / `SequenceConverter` / `conversionToStrokes` | `toonz/sources/toonzlib/tcenterlinetostrokes.cpp` | `32-816` | 3D 折线 Bellman 简化与 5 倍厚度加权双二次贝塞尔 $L^2$ 拟合 |
| 墨色提取 | `sampleColor` / `applyStrokeColors` / `orderColoredStrokes` | `toonz/sources/toonzlib/tcenterlinecolors.cpp` | `108-700` | 骨架变色点切分、样式映射与交叉口 Z-order 排序 |

### 6.2 面向动画管线与二次开发的工程调优指南

1. **红蓝绿阴影线分离调参（`TCleanupper`）**：
   - **黑线与彩线交界发灰或被黑线吞噬**：在 `preprocessColor` 中，争议像素的仲裁条件为 $S \cdot V < (1 - \text{colorThreshold}/100)^2$。若彩色线被误判为黑线，应**调高 `TBlackCleanupStyle::m_colorThreshold`**（降低 $C_{\text{thres}}$，使更低色度的像素也能保留为彩线）；反之若黑线边缘泛彩，应调低 `colorThreshold`。
   - **彩色铅笔线断线/发虚**：增大 `TColorCleanupStyle::m_lineWidth`（降低饱和度下限 $S_{\text{lower}}$）并适度调高 `m_hRange`（默认 `60°`），同时在后处理中微调该样式的 `Brightness` / `Contrast`。
   - **扫描分辨率与重采样陷阱**：若扫描 DPI 与目标 Camera DPI 几乎一致（差值 $< 0.1$），`getResampleValues` 会强制使用 `ClosestPixel` 最近邻重采样，避免旋转外额外模糊；但若存在轻微纸张歪斜旋转，最近邻可能引入锯齿，此时建议开启 `m_postAntialias` 或微调输出 DPI 触发 `Hann2` 滤波。

2. **中线矢量化调参实战（`VectorizerCore`）**：
   - **大面积黑块被误生成极粗单线条**：调低 `m_cMaxThickness`（底层 `m_maxThickness = m_cMaxThickness / 2.0`）。超过该半径的墨块会被 `skeletonize` 截断并生成带 `SS_OUTLINE` 标志的闭合外框，后续由 `applyFillColors` 填充实色而非单条巨粗笔画。
   - **线条抖动与控制点冗余平衡**：`m_cAccuracy` 映射到 `m_penalty = 10 - m_cAccuracy`。注意 `SequenceConverter::penalty` 阈值与 $\sqrt{p_{\text{thick}}}$ 成正比，即粗线允许略大的拟合误差、细线保持更高贴合度。常规手绘清稿推荐 `m_cAccuracy` 设在 `7~9`；若设为 `10`（`m_penalty = 0`），`p <= 0` 将导致所有双弧拟合失败而全部退化为极密集的 `lengthOfTriplet` 短弧，控制点数量暴增且不利于后续变形动画。
   - **处理 RETAS / 无抗锯齿上色稿**：务必勾选 `m_cNaaSource = true`，触发 `Naa2TlvConverter` 将平涂色块与线稿分离为合成 `TRasterCM32`，否则普通 `TRaster32P` 的 `PixelEvaluator` 会将深色填色区直接当作粗墨线进行骨架化。
   - **多色墨线（TLV）矢量化**：由于 `TPixelCM32` 的 `PixelEvaluator` 仅检测 `tone < m_threshold`，且 `calculateSequenceColors` 会沿骨架自动识别墨色切换点并切分笔画，建议先经 `TCleanupper` 产出 `.tlv` 再执行中线矢量化，以获得精确的分色矢量线条与交叉口前后遮挡关系。

3. **C++ 二次开发注意事项与已知陷阱**：
   - **无头调用 `TCleanupper`**：调用 `TCleanupper::process` 前必须先调用 `setParameters` 和 `setSourceDpi`，且注意 `process()` 内部会在重采样完成后主动释放入参 `TRasterImageP &image` 的引用以节约内存（`tcleanupper.cpp:712`）。
   - **恢复或改造 `junctionRecovery`**：若希望在二次开发中重新启用 `tcenterlinevectorizer.cpp:204` 被注释的 `junctionRecovery`，必须先解决 `SkeletonArc::SS_OUTLINE` 截断边在 `findRoads` 和 `checkShape` 中缺少合法 `m_leftGeneratingNode` / `m_rightGeneratingNode` 的越界访问问题。
   - **直骨架调试可视化**：`tcenterlineskeletonizer.cpp` 内置了完整的 Qt 可视化步进调试器 `SSDebugger`，取消文件头部 `//#define _SSDEBUG` 注释即可在单步按键下实时观察活动轮廓、角平分线射线和已生成的骨架图。
