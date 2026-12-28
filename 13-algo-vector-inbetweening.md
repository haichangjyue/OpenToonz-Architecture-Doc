# OpenToonz 矢量自动补间引擎（`TInbetween`）深度技术专著

> 本文基于 OpenToonz 源码仓库（`/home/changjyue/projects/OpenToonz`）的直接静态剖析撰写，所有文件路径、类名、函数签名、常量阈值与数学公式均已逐行核验。核心分析覆盖 `toonz/sources/include/tinbetween.h`、`toonz/sources/common/tvrender/tinbetween.cpp`、`toonz/sources/toonz/filmstripcommand.cpp`、`toonz/sources/toonz/filmstrip.cpp`、`toonz/sources/toonz/inbetweencommand.cpp`、`toonz/sources/common/tvectorimage/tstroke.cpp` 及 `toonz/sources/common/tvectorimage/tvectorimage.cpp`。

---

## 1. 矢量自动补间架构与端到端数据流

### 1.1 模块定位与 PIMPL 封装

OpenToonz 的矢量自动补间引擎核心类为 `TInbetween`，声明于 `toonz/sources/include/tinbetween.h`（L22–L41），实现于 `toonz/sources/common/tvrender/tinbetween.cpp`（共 1574 行）。该类归属于 `tvrender` 库（导出宏 `DVAPI`），采用标准的 **PIMPL（Pointer to Implementation）** 惯用法将所有预处理状态与几何数据结构隐藏在私有类 `TInbetween::Imp`（`tinbetween.cpp:L631-L667`）中，对外仅暴露极简接口：

- `TInbetween(const TVectorImageP firstImage, const TVectorImageP lastImage)`：构造函数即刻触发 `Imp::computeTransformation()`，完成两帧之间所有配对笔画的角点检测、角点子集匹配与全局仿射变换分解；
- `TVectorImageP tween(double t) const`：根据归一化插值进度 $t \in [0, 1]$ 生成中间帧矢量图像，并按需重建拓扑区域与迁移填色；
- `static double interpolation(double t, enum TweenAlgorithm)`：静态缓动时间映射函数，将线性帧进度 $t$ 映射为带加减速特性的有效参数 $s$。

### 1.2 端到端数据流与调用链

在生产环境中，用户最常用的触发路径是 **Level Strip（胶片条）的 Inbetween 操作**：

1. **UI 触发与参数采集**：用户在 `FilmstripFrames` 中框选包含首尾关键帧的连续帧区间并点击 `Inbetween` 按钮，弹出 `InbetweenDialog` 对话框（`toonz/sources/toonz/filmstrip.cpp:L1695-L1730`），从 `QSettings` 读写 `"InbetweenInterpolation"`，将下拉索引映射为 `FilmstripCmd::InbetweenInterpolation` 枚举（`II_Linear` / `II_EaseIn` / `II_EaseOut` / `II_EaseInOut`），随后调用 `FilmstripCmd::inbetween(getLevel(), range.first, range.second, interpolation)`。
2. **撤销栈记录**：`FilmstripCmd::inbetween`（`toonz/sources/toonz/filmstripcommand.cpp:L2460-L2474`）收集 `[fid0, fid1]` 区间内所有 `TFrameId`，构造 `UndoInbetween`（`filmstripcommand.cpp:L2341-L2405`）保存原中间帧引用并压入 `TUndoManager`，然后调用 `FilmstripCmd::inbetweenWithoutUndo`。
3. **补间引擎实例化与逐帧生成**：`FilmstripCmd::inbetweenWithoutUndo`（`filmstripcommand.cpp:L2412-L2456`）提取首尾矢量帧 `img0` 与 `img1`，将 `FilmstripCmd::InbetweenInterpolation` 转换为 `TInbetween::TweenAlgorithm`，构造一次 `TInbetween inbetween(img0, img1)` 完成所有预处理；随后在 `for (int i = ia + 1; i < ib; ++i)` 循环中：
   - 计算线性帧进度 $t = \frac{i - i_a}{i_b - i_a}$；
   - 计算缓动后进度 $s = \text{TInbetween::interpolation}(t, \text{algorithm})$；
   - 调用 `inbetween.tween(s)` 生成中间帧 `TVectorImageP vi`；
   - 调用 `sl->setFrame(fids[i], vi)` 写回 `TXshSimpleLevel`，并通知 `IconGenerator::instance()->invalidate(...)` 刷新缩略图。
4. **场景脏标记与视图刷新**：循环结束后设置 `sl->setDirtyFlag(true)`、通知 `CurrentLevel` 变更，并在外层设置 `CurrentScene` 脏标记。

```mermaid
sequenceDiagram
    autonumber
    participant UI as "FilmstripFrames / InbetweenDialog"
    participant Cmd as "FilmstripCmd::inbetween()"
    participant Undo as "UndoInbetween"
    participant Engine as "TInbetween / TInbetween::Imp"
    participant Stroke as "TStroke (tstroke.cpp)"
    participant VImg as "TVectorImage (tvectorimage.cpp)"
    participant Level as "TXshSimpleLevel"

    UI->>Cmd: "inbetween(sl, fid0, fid1, interpolation)"
    Cmd->>Undo: "new UndoInbetween(sl, fids, interpolation)"
    Cmd->>Cmd: "inbetweenWithoutUndo(sl, fid0, fid1, interpolation)"
    Cmd->>Level: "getFrame(fid0), getFrame(fid1) -> img0, img1"
    Cmd->>Engine: "TInbetween(img0, img1)"
    activate Engine
    Engine->>Engine: "Imp::computeTransformation()"
    Engine->>Stroke: "detectCorners() / extract() / sample() / getCentroid()"
    Note right of Engine: "角点匹配 + 旋转/缩放/中心/平移分解 + 缓存 m_inverse"
    deactivate Engine

    loop "for i = ia + 1 to ib - 1"
        Cmd->>Engine: "s = TInbetween::interpolation(t, algorithm)"
        Cmd->>Engine: "vi = inbetween.tween(s)"
        activate Engine
        Engine->>Stroke: "按弧长重采样 + 逆仿射拉回 + 线性混合 + 正向仿射 M(s)"
        Engine->>Stroke: "TStroke::interpolate(points, 1.0, false)"
        Engine->>VImg: "Imp::transferColor(vi) -> findRegions()"
        Engine->>VImg: "TVectorImage::transferStrokeColors(img0, i, vi, i)"
        Engine-->>Cmd: "返回中间帧 TVectorImageP"
        deactivate Engine
        Cmd->>Level: "setFrame(fids[i], vi) & IconGenerator::invalidate()"
    end
    Cmd->>Level: "setDirtyFlag(true) & notifyLevelChange()"
```

### 1.3 源码考古：`inbetweencommand.cpp` 与多工具复用

- **未编译的遗留文件 `toonz/sources/toonz/inbetweencommand.cpp`**：源码树中存在一份 `inbetweencommand.cpp`（240 行），内部定义了一个原型类 `MyInbetweener`（仅做直段稳定化 `stabilizeSegments` 与逐控制点线性插值）。经核验 `toonz/sources/toonz/CMakeLists.txt`，**`inbetweencommand.cpp` 并未被加入构建目标**，实际编译链接的命令实现全部位于 `toonz/sources/toonz/filmstripcommand.cpp`。值得注意的是，该遗留文件中 `II_EaseIn`（$t^2$）与 `II_EaseOut`（$t(2-t)$）的公式甚至与正式引擎 `TInbetween::interpolation` 恰好相反，阅读源码时切勿混淆。
- **`tnztools` 中的广泛复用**：除胶片条矢量补间外，OpenToonz 的多个多帧范围工具（Frame Range 模式）也直接复用了 `TInbetween` 来在首尾帧之间插值选区、笔刷或橡皮路径，包括：
  - `toonz/sources/tnztools/vectorerasertool.cpp`（矢量橡皮擦多帧范围插值，同时调用 `TInbetween::interpolation` 与 `tween`）；
  - `toonz/sources/tnztools/rastererasertool.cpp`、`toonz/sources/tnztools/fullcolorerasertool.cpp`（栅格/全彩橡皮擦的矢量选区路径插值）；
  - `toonz/sources/tnztools/filltool.cpp`（填充工具多帧矩形/自由套索区域插值）；
  - `toonz/sources/tnztools/rastertapetool.cpp`（栅格封口工具多帧连线插值）；
  - `toonz/sources/tnztools/toonzvectorbrushtool.cpp`（矢量笔刷多帧范围绘制插值）。

---

## 2. 笔画配对、采样对齐与角点保留（Stroke Matching & Resampling）

矢量图形中，首尾两帧对应笔画的二次贝塞尔段数（`getChunkCount()`）与控制点分布几乎总是不一致。`TInbetween` 并不尝试在原始控制点索引上强行一一对应，而是采用 **“索引配对 → 角点/准角点检测 → 组合最优角点子集匹配 → 子笔画按弧长重采样与贝塞尔重拟合”** 的四阶段流水线。

### 2.1 笔画配对与退化快速路径

在 `Imp::computeTransformation()`（`tinbetween.cpp:L694-L760`）中，笔画配对严格遵循**数组下标顺序**：

```cpp
UINT strokeCount1 = m_firstImage->getStrokeCount();
UINT strokeCount2 = m_lastImage->getStrokeCount();
if (strokeCount1 > strokeCount2) strokeCount1 = strokeCount2;
```

- 仅对索引 $i \in [0, \min(N_1, N_2) - 1]$ 的笔画对 `(stroke1, stroke2)` 计算变换，多出的笔画将被直接忽略；
- **全等判定（`StrokeTransform::EQUAL`）**：若两笔画控制点数相同且所有 `TThickPoint`（含 `x, y, thick`）严格相等，标记为 `EQUAL`，在 `tween()` 时直接 `new TStroke(*stroke1)` 零开销复制；
- **零长度退化判定（`StrokeTransform::POINT`）**：若 `totalLen1 == 0 && totalLen2 == 0`（点状笔画），标记为 `POINT`；若仅其中一条长度为 0，则将 `m_inverse` 设为单位矩阵 `TAffine()`，并直接将角点索引表设为 `{0, getChunkCount()}`（不执行角点检测与仿射估计）。

### 2.2 角点与“准角点（Meta-Corners）”检测（`detectCorners`）

对于一般的非退化笔画（`StrokeTransform::GENERAL`），引擎调用静态函数 `detectCorners(stroke, startMinAngle, angles, minAngle, maxAngle)`（`tinbetween.cpp:L174-L308`），初始角度阈值为 `startMinAngle = 30.0`（度）。检测分为两趟扫描：

1. **第一趟：真实角点（Real Corners，L187-L220）**
   遍历每个内部二次贝塞尔段连接处 $j \in [1, \text{quadCount} - 1]$，取前一段终点速度 $\mathbf{v}_1 = Q_{j-1}'(1)$ 与当前段起点速度 $\mathbf{v}_2 = Q_j'(0)$，归一化为单位切向量 $\hat{\mathbf{t}}_1, \hat{\mathbf{t}}_2$，计算外积模 $|\hat{\mathbf{t}}_1 \times \hat{\mathbf{t}}_2|$：
   - 若点积 $\hat{\mathbf{t}}_1 \cdot \hat{\mathbf{t}}_2 < 0$（钝角折返），偏转角：
     $$\alpha = 180^\circ - \arcsin\big(\text{clamp}(|\hat{\mathbf{t}}_1 \times \hat{\mathbf{t}}_2|, -1, 1)\big) \cdot \frac{180}{\pi}$$
     无条件收录为角点 `(j, alpha)`；
   - 否则（锐角/直角偏转），当 $|\hat{\mathbf{t}}_1 \times \hat{\mathbf{t}}_2| \ge |\sin(\text{minDegree})|$ 时，计算 $\alpha = \arcsin(\dots) \cdot \frac{180}{\pi}$ 并收录。

2. **第二趟：准角点 / 可微急弯（Meta-Corners，L222-L307）**
   手绘平滑拟合后的笔画在急转弯处可能由 1–2 个短二次段平滑过渡，切线在连接点处 $C^1$ 连续但宏观上呈现尖角。`detectCorners` 使用 `ratioLen = 2.5`、`ratioAngle = 0.2`（前向扫描为 `0.1`）检测这类“准角点”：
   - 对非真实角点且左右相邻均非角点的索引 $j$，跨段比较 $\mathbf{v}_1 = Q_{j-2}'(1)$ 与 $\mathbf{v}_2 = Q_{j+1}'(0)$；
   - 若 $\hat{\mathbf{t}}_1 \cdot \hat{\mathbf{t}}_2 < 0$（跨段总转角 $> 90^\circ$），设定参考平直长度：
     $$L_{\text{meta}} = 2.5 \cdot \big(L(Q_{j-1}) + L(Q_j)\big)$$
   - 从 $j-3$ 向左回溯，要求沿途相邻段转角均 $\le 0.2 \alpha$ 且累计弧长 $> L_{\text{meta}}$；再从 $j+2$ 向右扫描，要求沿途相邻段转角均 $\le 0.1 \alpha$ 且累计弧长 $> L_{\text{meta}}$；
   - 若两侧均足够平直，说明 $j$ 确为孤立急弯，将其插入角点表并将权重降级为 `angle * 0.7`（`tinbetween.cpp:L298`），使其优先级低于真实角点。

### 2.3 角点数量不匹配时的三级配对求解器

若首尾两帧检测到的角点集合 `angles1`、`angles2` 中任一为空，则清空另一方（退化为整条笔画单一子段 `[0, chunkCount]`）。当 $|A_1| \neq |A_2|$ 时，引擎按复杂度上限 `maxSubSetNum = 1000 / strokeCount1`（`tinbetween.cpp:L701`）执行三级决策：

```mermaid
flowchart TD
    Start["detectCorners(stroke1, 30°) 与 detectCorners(stroke2, 30°)"] --> CheckEmpty{"任一角点集为空?"}
    CheckEmpty -- "是" --> ClearBoth["清空双方角点集<br/>角点表 = [0, chunkCount]"]
    CheckEmpty -- "否" --> CheckEq1{"|A1| == |A2|?"}
    CheckEq1 -- "是" --> DirectMap["直接按顺序一一对应"]
    CheckEq1 -- "否" --> CheckComp1{"isTooComplex(|A1|, |A2|, maxSubSetNum)?<br/>即 C(n, r) > 1000 / strokeCount1"}
    CheckComp1 -- "是" --> Sweep["角度阈值扫描 (L792-L868)<br/>寻找使 |n1-n2|/(n1+n2) 最小的 bestAngle<br/>eraseSmallAngles() 裁剪小角点"]
    CheckComp1 -- "否" --> ExactSearch["findBestSolution() (L328-L473)<br/>递归穷举所有 C(n, r) 子集组合<br/>最小化 E = varX + varY + varAng + varLen"]
    Sweep --> CheckEq2{"裁剪后 |A1| == |A2|?"}
    CheckEq2 -- "是" --> DirectMap
    CheckEq2 -- "否" --> CheckComp2{"仍然 isTooComplex?"}
    CheckComp2 -- "是" --> Greedy["trivialSolution() (L477-L537)<br/>按归一化弧长比例贪心匹配最近角点"]
    CheckComp2 -- "否" --> ExactSearch
```

- **组合数溢出防护（`isTooComplex`，L113-L154）**：令 $n = \max(n_1, n_2)$，$r = \min(n_1, n_2, n - \min(n_1, n_2))$。先检查 $n > 2^{\lfloor (32-1)/r \rfloor}$ 防止 `UINT` 乘法溢出，再精确计算 $\binom{n}{r} = \frac{n(n-1)\cdots(n-r+1)}{r!}$ 并与 `maxSubSetNum` 比较。
- **最优子集代价函数（`findBestSolution`，L328-L473）**：对多出角点的一方枚举所有大小为 $r$ 的有序子集，对匹配后的 $r$ 个角点与 $r+1$ 个子笔画段计算四项无量纲差异，并用**带离群值剔除的均值函数 `average(values, range = 2.5)`**（L18-L51）汇总：
  $$E = \bar{r}_X + \bar{r}_Y + \bar{r}_{\text{ang}} + \bar{r}_{\text{len}}$$
  其中：
  - 角度相对差：$r_{\text{ang}, j} = \frac{|\alpha_{1,j} - \alpha_{2,j}|}{\alpha_{1,j} + \alpha_{2,j}}$；
  - 归一化累积弧长差：$r_{\text{len}, j} = \left| \frac{s_1(k_{1,j})}{L_1} - \frac{s_2(k_{2,j})}{L_2} \right|$；
  - 包围盒归一化跨度差（以 $X$ 轴为例，$Y$ 轴对称）：令 $\Delta x_1 = |P_{1,\text{end}}.x - P_{1,\text{start}}.x|$、$\Delta x_2 = |P_{2,\text{end}}.x - P_{2,\text{start}}.x|$，
    $$r_{X, j} = \frac{|B_{1,x} \cdot \Delta x_2 - B_{2,x} \cdot \Delta x_1|}{B_{1,x} \cdot \Delta x_2 + B_{2,x} \cdot \Delta x_1}$$
- **贪心弧长兜底（`trivialSolution`，L477-L537）**：当裁剪后组合数仍超限时，按归一化弧长比例扫描较长角点集，每次挑选弧长位置最接近目标角点的候选点。

### 2.4 子笔画重采样、闭合笔画与分组结构处理

1. **弧长同步重采样与二次贝塞尔重拟合（`tween`，L1443-L1509）**：
   每对角点区间 $[c_j, c_{j+1}-1]$ 通过 `extract()`（L541-L567）切出独立子笔画 `subStroke1` 与 `subStroke2`。设子笔画弧长为 $L_1, L_2$，基准步长 `step = 5.0`（世界坐标单位）：
   - 对较长子笔画按 `step = 5.0` 步进，对较短子笔画按比例步长 $\text{step}_{\text{short}} = \frac{L_{\text{short}}}{L_{\text{long}}} \cdot 5.0$ 步进，从而保证采样点数完全一致且按归一化弧长对齐；
   - 循环结束后额外追加末端点 `(totalLen1, totalLen2)`；
   - 调用 `TStroke::interpolate(points, interpolateError = 1.0, false)`（`toonz/sources/common/tvectorimage/tstroke.cpp:L3722-L3749`）：先将 `(x, y, thick)` 转为 `T3DPointD` 拟合三次样条 `TCubicStroke`（`findCorners = false`，因为角点已在外层显式分段），再经 `computeQuadStroke()` 转换为二次贝塞尔 `TStroke` 并移除退化零段 `removeNullQuadratic()`；
   - 相邻子笔画拼接时，对交界角点做均值平滑：`controlPoints.back() = (controlPoints.back() + stroke->getControlPoint(0)) * 0.5`（L1498-L1499）。

2. **闭合笔画（`isSelfLoop()`）的真实处理逻辑**：
   - **特判快速路径（`tinbetween.cpp:L1408-L1416`）**：当且仅当两笔画均为闭合笔画 **且控制点数完全相等** 时（`cpCount1 == cpCount2 && stroke1->isSelfLoop() && stroke2->isSelfLoop()`），**直接跳过整个仿射变换分解与重采样流程**，改用逐控制点线性插值 $P_i(t) = (1-t)P_{0,i} + t P_{1,i}$！
   - **闭合标记恢复（L1512）**：若两笔画均为闭合笔画，对生成的中间帧笔画调用 `stroke->setSelfLoop()`（`tstroke.cpp:L2471-L2486`），强制令首尾控制点取中点重合 `(p0 + pn) * 0.5` 并置位 `m_selfLoop = true`。
   - **源码核验局限**：`tinbetween.cpp` **并未实现**闭合笔画的起点相位循环对齐，也**未实现**笔画绘制方向（顺/逆时针或首尾反转）的自动检测与 `changeDirection()` 翻转。若首尾关键帧同一闭合轮廓的起笔点错位或方向相反，补间会产生明显的“拧麻花”翻转。

3. **分组（Group）与外观样式继承（L1514-L1517）**：
   生成的中间帧笔画无条件继承**首帧**的描边样式、轮廓选项与分组 ID：
   ```cpp
   stroke->setStyle(stroke1->getStyle());
   stroke->outlineOptions() = stroke1->outlineOptions();
   VIStroke *vs = new VIStroke(stroke, m_firstImage->getVIStroke(i)->m_groupId);
   vi->m_imp->m_strokes.push_back(vs);
   ```
   因此，若尾帧更改了笔画描边 `styleId` 或重新编组，中间帧不会对样式或分组进行过渡，始终与 `m_firstImage` 保持一致。

---

## 3. 形状插值核心数学：全局仿射分解 + 局部残差线性形变

动画矢量补间中最经典的难题是 **刚体旋转坍缩（Shrinking during Rotation）**：若直接对首尾两帧采样点做笛卡尔线性插值 $(1-t)P_1 + t P_2$，一根旋转 $180^\circ$ 的直线会在 $t = 0.5$ 时坍缩为一个点。

源码核验表明，OpenToonz 的 `TInbetween` **既不是单纯的笛卡尔线性插值，也不是逐切向量的极坐标/角度-长度积分**，而是采用了一种极具工程实用价值的 **“全局相似/各向异性仿射分解 + 局部坐标系残差线性形变（Global Affine Decomposition + Residual Linear Morphing）”** 模型。

### 3.1 鲁棒统计聚合：离群值剔除均值

为了防止局部剧烈形变干扰整体刚体运动估计，`tinbetween.cpp` 定义了 `average()`（L18-L51）与 `weightedAverage()`（L55-L98），默认容差参数 `range = 2.5`。给定样本 $\{v_k\}$ 及权重 $\{w_k\}$：

1. 计算初始加权均值 $\mu = \frac{\sum w_k v_k}{\sum w_k}$ 与加权方差 $\sigma^2 = \frac{\sum w_k (v_k - \mu)^2}{\sum w_k}$；
2. 仅保留满足 $(v_k - \mu)^2 \le 2.5\,\sigma^2$（即约 $\pm 1.58\sigma$ 内）的内点重新求加权平均：
   $$\hat{\mu} = \frac{\sum_{k:\,(v_k - \mu)^2 \le 2.5\sigma^2} w_k v_k}{\sum_{k:\,(v_k - \mu)^2 \le 2.5\sigma^2} w_k}$$

### 3.2 全局变换四参数估计（`Imp::computeTransformation`）

每个配对子笔画段先调用 `sample(subStroke, 10, samplingPoint)`（L571-L586）按均匀弧长采样 `samplingPointNumber = 10` 个点，同时获取两笔画的弧长质心 $C_1 = \text{stroke1->getCentroid()}$、$C_2 = \text{stroke2->getCentroid()}$（`tstroke.cpp:L2452-L2467`，按 $\min(0.1 L, 10.0)$ 步长采样求均值）。

#### (1) 旋转角 $\theta$ 估计（L973-L1028）

对每个子笔画段的第 $p$ 个采样点 $(p_{\text{old}}, p_{\text{new}})$，计算相对各自质心的单位方向向量：
$$\hat{\mathbf{u}}_p = \frac{p_{\text{old}} - C_1}{\|p_{\text{old}} - C_1\|}, \qquad \hat{\mathbf{v}}_p = \frac{p_{\text{new}} - C_2}{\|p_{\text{new}} - C_2\|}$$
有向夹角与距离权重分别为：
$$\theta_p = \operatorname{atan2}(\hat{\mathbf{u}}_p \times \hat{\mathbf{v}}_p,\; \hat{\mathbf{u}}_p \cdot \hat{\mathbf{v}}_p) \in (-\pi, \pi], \qquad w_p = \|p_{\text{old}} - C_1\| + \|p_{\text{new}} - C_2\|$$
远离质心的点具有更高的角度信噪比，因而权重更大。每个子笔画经 `weightedAverage` 得 $\theta_{\text{sub}, j}$，再对所有子笔画取算术平均并转为角度制 `m_rotation`。**死区吸附阈值**：若 `isAlmostZero(transform.m_rotation, 2)`（即 $|\theta| < 2^\circ$），强制将旋转角归零 `m_rotation = 0.0`（L1020-L1023）。

#### (2) 缩放因子 $(s_x, s_y)$ 估计（L1032-L1200）

根据旋转角是否归零，缩放估计分为两条分支，均引入 `bboxSamplingWeight = samplingPointNumber / 2 = 5` 次包围盒比例加权以稳定结果：

- **分支 A：无旋转（$\theta = 0$，各向异性缩放 `m_scaleX`, `m_scaleY`，L1032-L1140）**
  对每个子笔画，分别在 $X$、$Y$ 轴上汇总两类比值：
  1. 子笔画控制点包围盒跨度比 $\frac{\Delta B_{2,x}}{\Delta B_{1,x}}$（当 $\Delta B_{1,x} > 0.1$ 时重复压入 5 次）；
  2. 各采样点相对质心坐标差比 $\frac{|p_{\text{new}}.x - C_2.x|}{|p_{\text{old}}.x - C_1.x|}$。
  经 `average()` 汇总子笔画后再对全部子笔画取 `average()`，若接近 1.0 则吸附为 `1.0`。

- **分支 B：存在旋转（$\theta \neq 0$，各向同性缩放 $s_x = s_y = s$，L1141-L1200）**
  因旋转与非均匀缩放不可交换且易引入剪切畸变，此处强制等比缩放：
  1. 将 `subStroke2` 的包围盒逆旋转 $-\theta$：`TRectD bbox2 = TRotation(m_rotation).inv() * subStroke2->getBBox()`，计算对角线长度比 $\sqrt{\frac{\|B_2^{\text{diag}}\|^2}{\|B_1^{\text{diag}}\|^2}}$ 并压入 5 次；
  2. 压入各采样点到质心的径向距离比 $\frac{\|p_{\text{new}} - C_2\|}{\|p_{\text{old}} - C_1\|}$。
  汇总后若 $|s - 1.0| < 10^{-5}$（L1190）则吸附为 `1.0`。

#### (3) 旋转缩放中心 $O$ 与附加平移 $\mathbf{d}$ 的解析推导（L1204-L1361）

取所有角点处（含首尾端点）的对应点对 $\{(p_{\text{old}, j}, p_{\text{new}, j})\}_{j=0}^{m-1}$：

- **当 $\theta = 0$ 且 $s_x = s_y = 1$（纯平移）**：$O = (0, 0)$，$\mathbf{d} = C_2 - C_1$。
- **当 $\theta = 0$ 且 $s_x \neq 1$（或 $s_y \neq 1$，轴向缩放）**：令缩放不动点满足 $s_x(p_{\text{old}}.x - O_x) + O_x = p_{\text{new}}.x$，解得单点不动点并取均值：
  $$O_x = \frac{1}{m}\sum_{j=0}^{m-1} \frac{s_x p_{\text{old}, j}.x - p_{\text{new}, j}.x}{s_x - 1}, \qquad d_x = 0$$
  若某一轴缩放为 1.0，则该轴 $O = 0$，$d = \frac{1}{m}\sum (p_{\text{new}} - p_{\text{old}})$。
- **当 $\theta \neq 0$（旋转 + 等比缩放 $s$）**：
  设全局变换为先绕中心 $O = (O_x, O_y)$ 旋转 $\theta$ 并缩放 $s$，再叠加平移 $\mathbf{d} = (d_x, d_y)$：
  $$p_{\text{new}} = O + R_s (p_{\text{old}} - O) + \mathbf{d}, \qquad R_s = \begin{pmatrix} c & -n \\ n & c \end{pmatrix},\; c = s\cos\theta,\; n = s\sin\theta$$
  整理得平移向量关于中心 $O$ 的函数：
  $$\begin{aligned}
  d_x(O) &= (c - 1) O_x - n O_y + K, \quad &K &= p_{\text{new}}.x - c\,p_{\text{old}}.x + n\,p_{\text{old}}.y \\
  d_y(O) &= n O_x + (c - 1) O_y + Q, \quad &Q &= p_{\text{new}}.y - n\,p_{\text{old}}.x - c\,p_{\text{old}}.y
  \end{aligned}$$
  为最小化附加平移的平方模长 $\|\mathbf{d}(O)\|^2 = d_x^2 + d_y^2$，展开得二次型：
  $$\|\mathbf{d}(O)\|^2 = A(O_x^2 + O_y^2) + B O_x + D O_y + K^2 + Q^2$$
  其中源码（`tinbetween.cpp:L1339-L1346`）直接给出了精确系数：
  $$\begin{aligned}
  A &= (c - 1)^2 + n^2 = s^2 + 1 - 2c \quad (\text{因 } \theta \neq 0 \text{ 恒有 } A > 0) \\
  B &= 2\big(K(c - 1) + n Q\big), \qquad D = 2\big(Q(c - 1) - n K\big)
  \end{aligned}$$
  令 $\nabla_O \|\mathbf{d}(O)\|^2 = \mathbf{0}$，解得解析最优中心：
  $$O_x = -\frac{B}{2A}, \qquad O_y = -\frac{D}{2A}$$
  对所有 $m$ 个角点求得的中心取算术平均即得 `m_rotationAndScaleCenter`，再回代求得 `m_translate`（注：源码 L1354–L1360 直接使用了循环最后一次迭代的 `constK`、`constQ` 计算 `m_translate`；另 L1294–L1295 调用 `getControlPoint(getControlPointCount())` 依赖 `TStroke::getControlPoint` 在 `tstroke.cpp:L1357` 处的越界钳位逻辑返回末控制点）。

最后，缓存完整变换 $M(1)$ 的逆矩阵（L1365-L1370）：
$$M(1) = T(\mathbf{d}) \cdot S(O, s_x, s_y) \cdot R(O, \theta), \qquad \text{m\_inverse} = M(1)^{-1}$$

### 3.3 中间帧正向-逆向混合公式（`Imp::tween`）

在 `Imp::tween(double t)`（`tinbetween.cpp:L1424-L1490`）中，给定有效插值参数 $t$：

1. 构造时间 $t$ 处的部分仿射矩阵（将平移、缩放、旋转参数各自线性插值）：
   $$M(t) = T(t\mathbf{d}) \cdot S\big(O,\; (1-t) + t s_x,\; (1-t) + t s_y\big) \cdot R(O,\; t\theta)$$
   （若 `m_inverse.isIdentity()`，如单侧零长度退化笔画，则 $M(t) = I$，自动回退为纯线性插值）。
2. 对每一对按弧长同步采样到的厚点 $P_1(u) = (x_1, y_1, w_1)$ 与 $P_2(u) = (x_2, y_2, w_2)$：
   - **逆仿射拉回**：先用 $M(1)^{-1}$ 将尾帧点坐标拉回首帧局部坐标系，厚度 $w_2$ 保持不变：
     $$\tilde{P}_2(u) = \big(M(1)^{-1} \cdot (x_2, y_2),\; w_2\big)$$
   - **局部残差线性混合**：在首帧坐标系中对位置与笔划厚度 $w$ 同步做线性插值：
     $$P_{\text{local}}(u, t) = (1 - t)\,P_1(u) + t\,\tilde{P}_2(u)$$
   - **正向仿射推进**：将混合后的空间坐标施加 $M(t)$ 推进至时刻 $t$，厚度保持线性插值结果：
     $$P_{\text{out}}(u, t) = \Big(M(t) \cdot P_{\text{local}}^{(xy)}(u, t),\;\; (1-t)w_1(u) + t w_2(u)\Big)$$

**为何能消除旋转坍缩？** 若尾帧笔画是首帧笔画的纯刚体旋转/缩放/平移，即 $P_2(u) = M(1) P_1(u)$，则逆拉回后 $\tilde{P}_2(u) \equiv P_1(u)$，局部残差为零，$P_{\text{local}}(u, t) \equiv P_1(u)$，最终输出 $P_{\text{out}}(u, t) = M(t) P_1(u)$——精确沿着圆弧旋转且长度丝毫不发生坍缩！而当笔画同时包含非刚体局部形变时，局部形变在去除全局刚体运动后的残差空间中平滑过渡，兼顾了刚体保形性与有机形变能力。

---

## 4. 缓动时间曲线（Timing / Easing）

`TInbetween::interpolation(double t, enum TweenAlgorithm algorithm)`（`tinbetween.cpp:L1559-L1572`）将均匀帧进度 $t \in [0, 1]$ 映射为非线性插值参数 $s(t)$，源码实现如下：

```cpp
double TInbetween::interpolation(double t, enum TweenAlgorithm algorithm) {
  // in tutte le interpolazioni : s(0) = 0, s(1) = 1
  switch (algorithm) {
  case EaseInInterpolation:  // s'(1) = 0
    return t * (2 - t);
  case EaseOutInterpolation:  // s'(0) = 0
    return t * t;
  case EaseInOutInterpolation:  // s'(0) = s'(1) = 0
    return t * t * (3 - 2 * t);
  case LinearInterpolation:
  default:
    return t;
  }
}
```

### 4.1 四种缓动曲线的数学特性对照

| 枚举常量 (`TInbetween::TweenAlgorithm`) | Filmstrip 命令映射 (`FilmstripCmd`) | 数学表达式 $s(t)$ | 一阶导数（速度）$s'(t)$ | 端点速度 | 动画物理含义 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `LinearInterpolation` | `II_Linear` | $s(t) = t$ | $s'(t) = 1$ | $s'(0)=1,\; s'(1)=1$ | 匀速直线运动 |
| `EaseInInterpolation` | `II_EaseIn` | $s(t) = t(2 - t) = 2t - t^2$ | $s'(t) = 2(1 - t)$ | $s'(0)=2,\; s'(1)=0$ | **传统动画 Slow In（缓入目标关键帧）**：起速快，靠近尾帧减速至零 |
| `EaseOutInterpolation` | `II_EaseOut` | $s(t) = t^2$ | $s'(t) = 2t$ | $s'(0)=0,\; s'(1)=2$ | **传统动画 Slow Out（缓出起始关键帧）**：离开首帧时静止起步，逐渐加速 |
| `EaseInOutInterpolation` | `II_EaseInOut` | $s(t) = t^2(3 - 2t) = 3t^2 - 2t^3$ | $s'(t) = 6t(1 - t)$ | $s'(0)=0,\; s'(1)=0$ | 三次 Hermite Smoothstep：两端静止，中点 $t=0.5$ 处达到峰值速度 $1.5$ |

> [!IMPORTANT]
> **极易踩坑的术语反转（传统动画 vs CSS/Web）**：
> OpenToonz 遵循的是 **传统二维手绘动画（Disney/Toonz）术语**：`Ease In` 指“缓慢进入（减速落位到）下一个关键帧”，故 $s'(1)=0$（对应 CSS 的 `ease-out`）；`Ease Out` 指“缓慢离开（加速出发自）当前关键帧”，故 $s'(0)=0$（对应 CSS 的 `ease-in`）。二次开发者编写脚本或工具调用 `TInbetween::interpolation` 时务必核对导数条件。
> 此外，该函数内部**不对 $t$ 做 $[0, 1]$ 钳位**，调用方需保证输入 $t \in [0, 1]$（`filmstripcommand.cpp:L2448` 中 $t = \frac{i - i_a}{i_b - i_a}$ 天然满足 $0 < t < 1$）。

---

## 5. 填色区域与样式传递（Region & Style Preservation）

### 5.1 拓扑重建与边级弧长重叠样式迁移

在 `Imp::tween(double t)` 生成全部中间帧笔画后，若首帧曾经计算过填色区域（`m_firstImage->isComputedRegionAlmostOnce()`，`tinbetween.cpp:L1522`），引擎调用 `Imp::transferColor(vi)`（`tinbetween.cpp:L1536-L1551`）：

1. 复制调色板 `destination->setPalette(original->getPalette())`；
2. 调用 `destination->findRegions()`（`toonz/sources/common/tvectorimage/tvectorimage.cpp:L1231-L1242`），触发 `m_imp->computeRegions()` 重新求交并构建中间帧的闭合拓扑区域 `TRegion` 及每条笔画关联的有向边表 `VIStroke::m_edgeList`；
3. 若中间帧存在有效区域，遍历每对配对笔画 $i \in [0, \min(N_1, N_2) - 1]$，调用 `TVectorImage::transferStrokeColors(original, i, destination, i)`（`tvectorimage.cpp:L1132-L1141`），后者转发至核心函数 `transferColors(*sourceList, *destinationList, /*isStrokeChanged=*/true, /*isFlipped=*/false, /*overwriteColor=*/false)`（`tvectorimage.cpp:L993-L1128`）。

**`transferColors()` 并非基于区域索引或质心包含测试，而是基于“同向有向边的归一化弧长区间最大重叠”算法**：

- 每条 `TStroke` 被交点切分为若干有向边 `TEdge`，每条边记录起止参数 `(m_w0, m_w1)`、所属方向（正向 `m_w0 < m_w1` 或反向 `m_w0 > m_w1`，分别代表笔画左侧/右侧相邻的区域）以及对应区域的 `m_styleId`；
- 因 `isStrokeChanged == true`，函数将首帧旧边与中间帧新边的参数区间统一转换为**归一化弧长区间** $[l_0, l_1] \subseteq [0, 1]$：
  $$l_0 = \frac{L(\min(w_0, w_1))}{L_{\text{total}}}, \qquad l_1 = \frac{L(\max(w_0, w_1))}{L_{\text{total}}}$$
- 对中间帧中尚未着色的每条新边（`m_styleId == 0`），仅在**方向一致**的旧边中搜索归一化弧长重叠度 $\Delta = \min(l_1, e_{\text{old}}.\text{second}) - \max(l_0, e_{\text{old}}.\text{first})$ 最大的候选边；当 $\Delta > \text{deltaMax}$（初始阈值 `deltaMax = 0.005`，即 0.5% 弧长）时，采纳该旧边的 `m_styleId` 并赋给新边所属的 `TRegion`（`(*it)->m_r->setStyle(newStyle)`）；
- **大数据量加速**：当单条笔画旧边数 `oldCount > 16` 时，按方向构建有序区间索引 `Index`（维护起点数组 `m_starts` 与前缀最大终点 `m_maxEnds`），用 `std::lower_bound` 剪枝加速重叠查询（`tvectorimage.cpp:L1026-L1118`）。

### 5.2 补间扭曲与丢色的典型成因及工程实践建议

结合上述源码机制，可以精确诊断所有常见异常：

| 现象 | 源码根因 | 动画师 / 二次开发者工程实践建议 |
| :--- | :--- | :--- |
| **笔画跨元素错乱飞舞** | 严格按 `m_strokes` 数组下标 $i$ 配对，不识别语义或空间距离 | 动画师应从首帧复制（Clone/Duplicate）出尾帧后再变形编辑，**严禁在中间删除重画或改变笔画顺序**；若已错乱，使用 Reorder 工具或 `Group` 整理顺序。 |
| **闭合图形“拧麻花”翻转** | `tinbetween.cpp` 不做自闭合起点相位对齐，也不做笔画方向翻转检测；且 `cpCount` 相等的自闭合笔画走纯线性快速路径 | 绘制首尾闭合轮廓时保持一致的起笔点与顺/逆时针方向；若旋转超过 $90^\circ$ 且首尾闭合笔画控制点数恰巧相同，轻微增减一个控制点可强制走 `GENERAL` 仿射分解路径避免线性坍缩。 |
| **大角度旋转超过 $180^\circ$ 反转** | `atan2(sn, cs) ∈ (-π, π]` 始终取最短角路径 | 超过 $180^\circ$ 的旋转必须拆分为至少 2 段（如 $0^\circ \to 120^\circ \to 240^\circ$）的关键帧。 |
| **中间帧填色丢失（闪白）** | `transferColor` 仅从首帧单向迁移，且依赖 `findRegions()` 重建的拓扑闭合性与边方向一致；笔画在中间帧发生错位开口、自交拓扑突变或边重叠 $< 0.005$ 时均会丢色 | 尽量使用封闭轮廓或加大封口余量（Autoclose）；对复杂角色拆分为多个独立矢量层级（如头、躯干、四肢）分别补间；二次开发者可在 `transferColor` 中增加首尾双向回退或对未着色区域做质心最近邻样式兜底。 |
| **尾帧描边色或分组未生效** | `tween()` 无条件复制 `stroke1->getStyle()`、`outlineOptions()` 和 `m_firstImage->getVIStroke(i)->m_groupId` | 描边颜色与分组必须在首帧确定，或通过 Palette 关键帧动画驱动颜色变化，而非修改尾帧笔画 `styleId`。 |

---

## 6. 精确源码映射表

| 模块 / 类别 | 类 / 结构体 / 函数签名 / 关键常量 | 精确文件路径与行号范围 | 核心职责 |
| :--- | :--- | :--- | :--- |
| 公共接口 | `class DVAPI TInbetween`、`enum TweenAlgorithm` | `toonz/sources/include/tinbetween.h:L22-L41` | 矢量补间引擎对外 PIMPL 声明与缓动算法枚举 |
| 统计辅助 | `average(values, range=2.5)`、`weightedAverage(values, weights, range=2.5)` | `toonz/sources/common/tvrender/tinbetween.cpp:L18-L98` | 基于 $2.5\sigma^2$ 离群值剔除的鲁棒均值/加权均值 |
| 组合复杂度 | `isTooComplex(n1, n2, maxSubsetNumber=100)` | `toonz/sources/common/tvrender/tinbetween.cpp:L113-L154` | 带位宽防溢出的组合数 $\binom{n}{r}$ 上限判定 |
| 角点检测 | `detectCorners(stroke, minDegree, corners, min, max)`（`ratioLen=2.5`, `ratioAngle=0.2`） | `toonz/sources/common/tvrender/tinbetween.cpp:L174-L308` | 两趟检测真实角点与可微急弯（准角点降权 `0.7`） |
| 角点匹配 | `findBestSolution(...)`、`trivialSolution(...)` | `toonz/sources/common/tvrender/tinbetween.cpp:L328-L537` | 递归穷举最优角点子集匹配与弧长比例贪心兜底 |
| 子笔画采样 | `extract(source, firstQuad, lastQuad)`、`sample(stroke, samplingSize, sampledPoint)` | `toonz/sources/common/tvrender/tinbetween.cpp:L541-L586` | 按二次段索引提取子笔画及等弧长采样 |
| 核心数据结构 | `class TInbetween::Imp`、`struct StrokeTransform`（`EQUAL` / `POINT` / `GENERAL`） | `toonz/sources/common/tvrender/tinbetween.cpp:L631-L667` | 存储每对笔画的仿射分解参数、逆矩阵 `m_inverse` 与角点表 |
| 预处理引擎 | `void TInbetween::Imp::computeTransformation()`（`samplingPointNumber=10`, `startMinAngle=30.0`） | `toonz/sources/common/tvrender/tinbetween.cpp:L680-L1373` | 角点匹配、旋转/缩放/解析不动点中心与平移分解 |
| 中间帧生成 | `TVectorImageP TInbetween::Imp::tween(double t) const`（`step=5.0`, `interpolateError=1.0`） | `toonz/sources/common/tvrender/tinbetween.cpp:L1377-L1532` | 弧长同步重采样、逆拉回-线性混合-正推进与贝塞尔重拟合 |
| 区域填色迁移 | `void TInbetween::Imp::transferColor(const TVectorImageP &destination) const` | `toonz/sources/common/tvrender/tinbetween.cpp:L1536-L1551` | 调用 `findRegions()` 并逐笔画触发 `transferStrokeColors` |
| 缓动曲线 | `double TInbetween::interpolation(double t, enum TweenAlgorithm algorithm)` | `toonz/sources/common/tvrender/tinbetween.cpp:L1559-L1572` | 线性、传统 Slow In ($t(2-t)$)、Slow Out ($t^2$) 与 Smoothstep |
| 胶片条命令 | `UndoInbetween`、`FilmstripCmd::inbetweenWithoutUndo`、`FilmstripCmd::inbetween` | `toonz/sources/toonz/filmstripcommand.cpp:L2341-L2474` | 撤销栈管理、逐帧调用 `TInbetween` 与 Level 帧写回 |
| UI 入口 | `FilmstripFrames::inbetween()`（`InbetweenDialog`） | `toonz/sources/toonz/filmstrip.cpp:L1695-L1730` | 弹出补间对话框并映射为 `FilmstripCmd::InbetweenInterpolation` |
| 遗留原型 | `class MyInbetweener`（未编译，未在 `CMakeLists.txt` 中） | `toonz/sources/toonz/inbetweencommand.cpp:L38-L120` | 早期简易控制点线性补间原型（供源码考古区分） |
| 笔画几何辅助 | `TStroke::getControlPoint`、`getCentroid`、`setSelfLoop`、`TStroke::interpolate` | `toonz/sources/common/tvectorimage/tstroke.cpp:L1354-L1378`, `L2452-L2486`, `L3722-L3749` | 控制点越界钳位、弧长质心、闭合首尾重合与三次转二次样条拟合 |
| 边级填色传递 | `transferColors(...)`（`deltaMax=0.005`, `oldCount > 16` 索引加速）、`TVectorImage::transferStrokeColors`、`findRegions` | `toonz/sources/common/tvectorimage/tvectorimage.cpp:L993-L1141`, `L1231-L1242` | 区域重建与基于归一化弧长区间最大重叠的 `TRegion` 样式迁移 |
