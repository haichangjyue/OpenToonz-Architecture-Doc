# OpenToonz 手绘输入平滑管线与 MyPaint 栅格/CM32 笔刷引擎深度解析

> 本文基于 OpenToonz 源码库（`opentoonz/opentoonz@376c65e`）的直接静态实证分析，系统剖析手绘输入从 Qt/数位板原始事件进入 `TInputManager`、`TTrack` 轨迹容器与 `TInputModifier` 链式滤波器（特别是三级级联 `TModifierSmooth`），再经由 `TMyPaintBrushStyle`、`mypaint::Surface` / `SurfaceCustom` 与 `MyPaintToonzBrush` 渲染至 `TRaster32P`（全彩栅格）及 `TRasterCM32P`（Toonz 色彩映射栅格）的完整算法、数学模型与增量脏矩形刷新机制。

---

## 1. 端到端手绘输入与笔刷渲染管线总览

在现代 OpenToonz 架构中，手绘工具（`ToonzRasterBrushTool`、`FullColorBrushTool`、`ToonzVectorBrushTool`）不再直接将离散鼠标/数位板事件喂给底层绘图器，而是统一经由 **`TInputManager` → `TTrack` 轨迹链表 → `TInputModifier` 链式滤波 → `TInputHandler` 回调分发 → 笔刷引擎渲染 → 局部脏矩形重绘** 的流水线处理。

对于栅格绘画，OpenToonz 在两个层次上集成了 `libmypaint`：
1. **全彩栅格（`FullColorBrushTool`）**：无论是否选用 `.myb` MyPaint 笔刷样式，底层均统一由 `MyPaintToonzBrush` 驱动（普通画笔通过 `applyClassicToonzBrushSettings()` 将粗细、硬度、不透明度映射到 `mypaint::Brush` 参数）。
2. **Toonz 栅格（`ToonzRasterBrushTool`，`TPixelCM32`）**：仅当当前调色板样式为 `TMyPaintBrushStyle`（`TagId == 4001`）时激活 `MyPaintToonzBrush` 分支，先在 32-bit 工作缓冲区 `m_workRas`（`TRaster32P`）上由 `libmypaint` 绘制连续抗锯齿 DAB，再通过 `putOnRasterCM()` 将 Alpha 覆盖率映射到 `TPixelCM32` 的离散 `ink` 索引与 8-bit `tone` 通道。

```mermaid
flowchart TD
    A["Qt / 数位板原始事件\n(position, pressure, tilt, TTimerTicks)"] --> B["Tool::handleMouseEvent()\n(ME_DOWN / ME_DRAG / ME_UP / ME_MOVE)"]
    B --> C["TInputManager::trackEvent()\n按 (deviceId, touchId) 二分查找或创建根 TTrack"]
    C --> D["TInputManager::processTracks()\n-> paintTracks()"]

    subgraph MOD["TInputModifier 链式滤波管线 (m_tracks[i] -> m_tracks[i+1])"]
        M1["TModifierTangents\n切线/三次样条插值器"]
        M2["TModifierSegmentation\n(平滑前预细分: Raster=(1,1) / Vector=2*m_pixelSize, maxLevel=3)"]
        M3["3x TModifierSmooth\n三级级联滑动均值滤波 (radius)"]
        M4["TModifierAssistants\n辅助线磁吸 (magnetism)"]
        M5["m_modifierReplicate\n对称/阵列复制器"]
        M6["TModifierSegmentation\n末端像素级细分"]
        M1 --> M2 --> M3 --> M4 --> M5 --> M6
    end

    D --> M1
    M6 --> E["TInputHandler::inputPaintTracks()\n按全局时间戳归并多轨并过滤 preview 点"]
    E --> F["Tool::inputPaintTrackPoint()\n仅消费已固化点 (!preview)"]

    F --> G1["FullColorBrushTool\napplyToonzBrushSettings()"]
    F --> G2["ToonzRasterBrushTool\n(m_painting.myPaint.isActive)"]

    G1 --> H["MyPaintToonzBrush::strokeTo()\n(可选中点二次细分 -> libmypaint::stroke_to)"]
    G2 --> H

    H --> I["Raster32PMyPaintSurface\n(mypaint::helpers::SurfaceCustom 48 模板特化)"]
    I -->|"getColor() / drawDab()"| J["RasterController::askRead() / askWrite(rect)\n1/8 预测扩张拷贝 m_workRas & m_backupRas + TTileSaver 保存"]
    I --> K["写入 TRaster32P 工作缓冲区 (m_workRas)"]

    K --> L1["FullColor: ras->extract(updateRect)->copy(m_workRaster)"]
    K --> L2["CM32: MyPaintToonzBrush::updateDrawing()\n备份恢复 + putOnRasterCM() 映射 ink/tone"]

    L1 --> M["invalidate(invalidateRect)\n画布增量局部重绘 & 抬笔提交 TUndoManager"]
    L2 --> M
```

> **架构差异提示**：对照 `toonzrasterbrushtool.cpp:1083-1114`、`toonzvectorbrushtool.cpp:1377-1404` 与 `fullcolorbrushtool.cpp:337-354` 可知，`ToonzRasterBrushTool` 与 `ToonzVectorBrushTool` 在 `smoothRadius > 0` 时均会插入 `m_modifierSmoothSegmentation` + `3 × TModifierSmooth`；而 `FullColorBrushTool::updateModifiers()` 并未挂载 `TModifierSmooth`，其平滑主要依赖 `libmypaint` 笔刷自身的 `slow_tracking` / `slow_tracking_per_dab` 机制。

---

## 2. `TInputManager` 与 `TTrack` 轨迹数据结构

### 2.1 `TTrackPoint` 与 `TTrackTransform` 字段定义

在 `toonz/sources/include/tools/track.h:76-109` 中，单点采样由 `TTrackPoint` 表示：

| 字段名 | 类型 | 默认值 | 语义说明 |
| :--- | :--- | :--- | :--- |
| `position` | `TPointD` | `(0.0, 0.0)` | 当前轨迹坐标系下的二维位置 |
| `pressure` | `double` | `0.5` | 归一化压感，范围 $[0, 1]$（MyPaint 鼠标默认 `0.5`，经典画笔默认 `1.0`） |
| `tilt` | `TPointD` | `(0.0, 0.0)` | 数位板笔杆倾斜向量 $(t_x, t_y) \in [-1, 1]^2$ |
| `originalIndex` | `double` | `0.0` | 该点映射回上游 `original` 轨迹的浮点索引（单调不减） |
| `time` | `double` | `0.0` | 相对本轨迹起始时刻的时间偏移（秒），`push_back` 时保证严格递增 |
| `length` | `double` | `0.0` | 从轨迹起点累加的欧氏弧长，`push_back` 时自动更新 |
| `final` | `bool` | `false` | 是否为抬笔终点（末点标记，一旦置 `true` 禁止再追加点） |

此外，`TTrackTangent`（`track.h:116-132`）携带 `(position, pressure, tilt)` 三元组，既用于样条切线存储，也在 `TModifierSmooth` 中被复用为多通道滑动窗口累加器。`TTrackTransform`（`track.h:139-192`）提供仿射变换 `transform`、归一化倾斜矩阵 `tiltTransform` 与压感线性缩放/偏移 `pressureScale`/`pressureOffset`（注：`track.cpp:16-23` 中 `makeTiltTransform` 在计算 `l1`、`l2` 时存在上游代码笔误，两行均写了 `a.a11*a.a11 + a.a21*a.a22`）。

### 2.2 `TTrack` 双轨派生与 `fixed` / `preview` 三段式生命周期

`TTrack`（`track.h:236-491`、`track.cpp:41-177`）是一个支持**链式派生**与**增量回滚**的轨迹容器：

1. **上下游派生关系（`original` 指针链）**：
   - 根轨迹由 `TInputManager::createTrack()` 创建，`original == nullptr`，`level() == 0`，持有键盘/按键时间历史 `keyHistory` / `buttonHistory`。
   - 每个 `TInputModifier` 通过 `TSubTrackHandler` 为上游 `track` 创建派生子轨迹 `new TTrack(track)`，其 `original` 指向直接上游轨迹，`rootTimeOffset = original.rootTimeOffset + timeOffset`。
   - 借助 `originalIndex`，任意下游轨迹均可通过 `rootIndexByIndex(index)` 和 `calcRootPoint(index)` 递归追溯至根轨迹。

2. **已固化点（`fixed`）与预览点（`preview`）分区**：
   - `m_points` 存储全部采样点，总长度为 `size()`。
   - 前 `m_pointsFixed`（即 `fixedSize()`）个点为**已固化点（fixed）**：一旦固化即不可被 `pop_back()` / `truncate()` 撤销（`track.cpp:133` 断言 `size() - count >= m_pointsFixed`）。
   - 尾部 `previewSize() = size() - fixedSize()` 个点为**未固化预览点（preview）**：随着后续新采样点到达，滤波器可通过 `truncate(start)` 丢弃旧的预览尾段并重新计算。
   - 增量变更由三个 `mutable int` 计数器追踪：`pointsRemoved`、`pointsAdded`、`fixedPointsAdded`。只要三者任意非零，`changed()` 即返回 `true`。

3. **弧长与时间单调性维护（`TTrack::push_back`，`track.cpp:106-127`）**：
   每次压入新点 $p_k$（$k \ge 1$）时，强制保证索引、时间与弧长的单调性：
   $$
   \begin{aligned}
   \text{originalIndex}_k &\leftarrow \max(\text{originalIndex}_k,\; \text{originalIndex}_{k-1}) \\
   t_k &\leftarrow \max(t_k,\; t_{k-1} + \Delta t_{\text{step}}) \\
   s_k &\leftarrow s_{k-1} + \| \mathbf{p}_k - \mathbf{p}_{k-1} \|_2
   \end{aligned}
   $$
   其中 $\Delta t_{\text{step}} = \text{TToolTimer::step}$。

### 2.3 基于二分查找的弧长/时间/索引重采样与插值公式

`TTrack` 通过模板二分查找 `binarySearch<Field>(value)`（`track.h:372-389`）实现了 $O(\log N)$ 的逆向索引查询，支持三种参数域互转：
- `indexByOriginalIndex(origIdx)`
- `indexByTime(time)`
- `indexByLength(length)`

设查询值 $v$ 落在相邻两点 $[f_a, f_b]$ 之间（$b = a + 1$），当 $f_b - f_a \ge 0.5\epsilon$ 时，返回连续浮点索引：
$$
u(v) = a + \frac{v - f_a}{f_b - f_a}
$$

正向点求值 `calcPoint(u)` 优先调用自定义 `TTrackInterpolator::interpolate(u)`（如 `TTrackIntrOrig` 回溯上游插值，`TModifierTangents` 使用三次 Hermite 样条），否则回退到线性插值 `interpolateLinear(u)`。令 $i = \lfloor u + \epsilon \rfloor$，小数部分 $\lambda = \max(0, u - i) \in [0, 1]$：

- **线性插值**（`track.h:450-463`）：对 `position`、`pressure`、`tilt`、`originalIndex`、`time`、`length` 全部执行 $\mathbf{x}(\lambda) = (1 - \lambda)\mathbf{x}_i + \lambda\mathbf{x}_{i+1}$，`final = p_i.final && p_{i+1}.final`。
- **三次 Hermite 样条插值**（`track.h:439-488`）：仅对 `position` 采用 Hermite 基函数，而 `pressure`、`tilt`、`originalIndex`、`time`、`length` 保持线性插值（源码中压感与倾斜的样条插值被显式注释掉以防过冲）：
  $$
  \mathbf{P}(\lambda) = (2\lambda^3 - 3\lambda^2 + 1)\mathbf{P}_0 + (-2\lambda^3 + 3\lambda^2)\mathbf{P}_1 + (\lambda^3 - 2\lambda^2 + \lambda)\mathbf{T}_0 + (\lambda^3 - \lambda^2)\mathbf{T}_1
  $$

### 2.4 `TInputManager` 多修饰器级联调度与时间归并

`TInputManager`（`inputmanager.h:150-258`、`inputmanager.cpp:208-675`）维护 `m_tracks`（长度为 `m_modifiers.size() + 1` 的二维轨迹列表）与 `m_hovers`：
1. **事件入队（`trackEvent`，`inputmanager.cpp:498-524`）**：通过 `fixTicks(ticks)` 保证单调时钟滴答，按 `(deviceId, touchId)` 二分定位或新建根轨迹，以 `fixed = true` 调用 `addTrackPoint()`（根轨迹的点始终立即固化）。
2. **修饰器级联（`paintTracks`，`inputmanager.cpp:220-264`）**：依次执行 `m_modifiers[i]->modifyTracks(m_tracks[i], m_tracks[i+1])`，将上一级输出轨迹送入下一级。
3. **多轨按时间顺序消费（`TInputHandler::inputPaintTracks`，`inputmanager.cpp:157-201`）**：当存在复制器（如对称辅助线）产生多条输出轨迹时，循环在所有轨迹中选取全局时间 `(ticks - minTicks) * frequency + rootTimeOffset + current().time` 最早的未绘制点，依次调用 `inputPaintTrackPoint(point, track, firstTrack, preview)`；一旦 `pointsAdded <= previewSize()`，标记 `preview = true`（栅格笔刷直接跳过 `preview` 点，仅绘制固化点）。
4. **收尾清理**：当所有根轨迹与末端输出轨迹均满足 `fixedFinished()`（即末点为 `final` 且无残余未固化点），触发 `inputSetBusy(false)` 提交笔划并清空全部 `m_tracks`。

---

## 3. `TModifierSmooth` 多级滤波平滑数学原理

### 3.1 单级 `TModifierSmooth` 的滑动均值核与边界延拓

`TModifierSmooth` 定义于 `toonz/sources/include/tools/modifiers/modifiersmooth.h:27-43` 与 `toonz/sources/tnztools/modifiers/modifiersmooth.cpp:13-93`，核心参数为整型半径 `radius`（默认 `10`）。

对于上游轨迹 `track`（长度 $N = \text{track.size()}$），若 $r = |\text{radius}| > 0$，其输出子轨迹 `subTrack` 的长度为：
$$
N_{\text{out}} = N + 2r
$$
利用 `TTrack::operator[](idx)` 的端点钳位特性（`track.h:273`：`clampIndex(idx) = \min(\max(idx, 0), N-1)`），算法对输入序列在首尾各隐式延拓 $r$ 个端点副本（即 $\tilde{\mathbf{x}}_k = \mathbf{x}_{\operatorname{clamp}(k, 0, N-1)}$），并执行窗口宽度为 $W = 2r + 1$ 的均匀盒式滑动平均（Boxcar Moving Average），权重系数 $k = \frac{1}{2r + 1}$：
$$
\mathbf{y}_i = \frac{1}{2r + 1} \sum_{j = i - 2r}^{i} \tilde{\mathbf{x}}_j, \qquad i \in [0,\; N + 2r - 1]
$$
在 `modifiersmooth.cpp:47-80` 的实际循环中，使用增量滑动窗口累加器 `TTrackTangent accum` 将复杂度从 $O(N \cdot r)$ 降至 $O(N)$：每步加上前端点 `track[i]`、输出均值 `accum * k`，再减去尾端点 `track[i - 2*radius]`。

**为何首尾各多出 $r$ 个点（总计 $+2r$）？**
- 当 $i = 0$ 时，窗口覆盖 $[-2r, 0]$，全部钳位到 $\mathbf{x}_0$，故 $\mathbf{y}_0 = \mathbf{x}_0$（**严格固定起点**）。
- 当 $i = N + 2r - 1$ 时，窗口覆盖 $[N - 1, N + 2r - 1]$，全部钳位到 $\mathbf{x}_{N-1}$，故 $\mathbf{y}_{N+2r-1} = \mathbf{x}_{N-1}$（**严格固定终点**）。
- 中间点 $i \in [r, N + r - 1]$ 对应的中心输入索引为 $i - r \in [0, N - 1]$，与输入轨迹对称零相位对齐！

为保证 `originalIndex` 在新增的首尾过渡点上依然严格单调递增，`modifiersmooth.cpp:57-66` 构造了分段线性索引映射：
$$
\text{originalIndex}(i) =
\begin{cases}
\dfrac{i}{r + 1}, & i \le r \\[8pt]
i - r, & r < i < N + r - 1 \\[8pt]
(N - 1) - \dfrac{(N + 2r - 1) - i}{r + 1}, & i \ge N + r - 1
\end{cases}
$$

### 3.2 三级级联滤波：从盒式均值到近似高斯 / B-Spline 核

单次盒式滤波的频域响应为 $\operatorname{sinc}$ 函数，存在振铃效应。OpenToonz 在 `ToonzRasterBrushTool`（`toonzrasterbrushtool.cpp:807-808, 1096-1104`）和 `ToonzVectorBrushTool`（`toonzvectorbrushtool.cpp:815-817, 1393-1398`）中采用了**预细分 + 三级级联 `TModifierSmooth`** 的经典组合：
1. 先经 `m_modifierSmoothSegmentation` 对快速拖动时的稀疏点做最多 3 层递归（单段最多 8 细分）均匀加密，消除采样率波动对滤波半径的影响。两者步长策略不同：
   - **栅格笔刷**（`ToonzRasterBrushTool`，`toonzrasterbrushtool.cpp:807`）：构造时设为固定 `TPointD(1, 1)`（画布 1 像素步长），且 `updateModifiers()` 不覆写该步长；
   - **矢量笔刷**（`ToonzVectorBrushTool`，`toonzvectorbrushtool.cpp:815, 1382-1383`）：构造时虽以 `TPointD(1, 1)` 初始化，但每次落笔前在 `updateModifiers()` 中都会按当前视口缩放覆写为世界坐标步长 `m_modifierSmoothSegmentation->setStep(TPointD(2 * m_pixelSize, 2 * m_pixelSize))`（同时将末端 `m_modifierSegmentation` 设为 `TPointD(m_pixelSize, m_pixelSize)`）；
2. 再串联 3 个相同半径 $r$ 的 `TModifierSmooth`。

由中心极限定理与卷积性质，连续 3 次宽度为 $W = 2r + 1$ 的矩形核卷积等价于**二次 B-Spline（近似高斯）平滑核**：
$$
K_{\text{eff}} = \underbrace{\text{Box}_W * \text{Box}_W * \text{Box}_W}_{3\text{ 级级联}}
$$
其总支撑宽度为 $6r + 1$，等效标准差 $\sigma_{\text{eff}} = \sqrt{3 \cdot \frac{W^2 - 1}{12}} = \sqrt{r(r+1)}$，且由于每级都是 $O(1)$ 滑动加减，总时间复杂度仍严格为 $O(N)$。

### 3.3 延迟固化与 `fixed` vs `preview` 实时预览策略

观察 `modifiersmooth.cpp:40-90` 在落笔、拖动、抬笔三阶段的索引与固化行为：

| 阶段 | 上游 `track` 状态 | `subTrack.truncate(start)` | `subTrack` 固化策略 | 视觉与延迟行为 |
| :--- | :--- | :--- | :--- | :--- |
| **落笔** | `size=1, fixedSize=1, pointsAdded=1` | `start = 0`，生成 $1+2r$ 个点 | `fix_to(1)`：仅固化 `subTrack[0]`（起点） | 尾部 $2r$ 个点作为 `preview` 保留 |
| **拖动** | 新点压入使 `size=N, fixedSize=N` | `start = N - pointsAdded`，截断尾部旧的 $2r$ 个预览点并重算 | `fix_to(track.fixedSize())`：固化至第 $N$ 个点，始终保留最新 $2r$ 个点为未固化 `preview` | 由于前 $N$ 个输出点的滑窗最远依赖 `track[N-1]`，因此新到达的原始点使已固化前沿滞后 $r$ 步（三级级联则滞后约 $3r$ 步），彻底避免已落墨像素回退 |
| **抬笔** | 末点 `final=true`，`fixedFinished()==true` | 截断旧尾段，生成完整 $N+2r$ 个点（仅最后一点 `final=true`） | `subTrack.fix_all()`：将尾部 $2r$ 个收尾过渡点一次性全部固化 | 笔划平滑收敛到精确抬笔坐标 `track[N-1]` |

### 3.4 多通道同步平滑分析

对照 `modifiersmooth.cpp:50-73`，各通道的处理方式明确如下：
- **参与同步平滑的通道**：`position`（$(x, y)$）、`pressure`（压感）、`tilt`（$(t_x, t_y)$ 倾斜）三者**完全同步**通过同一 `TTrackTangent accum` 以相同权重 $k = \frac{1}{2r+1}$ 平滑。这保证了线条走位变平滑时，笔触粗细与笔锋倾角同步平滑过渡，不会产生相位错位。
- **不参与均值平滑的通道**：
  - `time`：取自 `subTrack.pointFromOriginal(i - radius)`（即窗口中心点时间），再由 `TTrack::push_back` 通过 `max(p.time, prev.time + TToolTimer::step)` 强制保持严格递增；
  - `length`：由 `TTrack::push_back` 基于平滑后的新 `position` 重新累加计算；
  - `originalIndex`：按上述分段公式重算；
  - `final`：仅在 `p.final && i == size - 1` 时为 `true`。

### 3.5 `TModifierSmooth` 与历史遗留 `Smooth()` / 传统平滑架构对比

在 `toonzrasterbrushtool.cpp:674-735` 中仍残留有未被引用的历史函数 `static void Smooth(std::vector<TThickPoint> &points, const int radius, const int readIndex, const int level)`（旧版 `SmoothStroke` 时代的遗迹），将其与现行 `TModifierSmooth` 架构对比如下：

| 对比维度 | 历史遗留 `Smooth()`（`toonzrasterbrushtool.cpp:674`） | 现行 `TModifierSmooth` 管线（`modifiersmooth.cpp`） |
| :--- | :--- | :--- |
| **架构定位** | 耦合在单个画笔工具内部的 `std::vector<TThickPoint>` 原地数组滤波 | 解耦的 `TInputModifier` 插件，所有工具（Vector / ToonzRaster）共享 |
| **数据通道** | 仅平滑 `(x, y, thick)`，无 `tilt` 与 `time` 语义 | 同步平滑 `(position, pressure, tilt)` 并维护 `time`/`length`/`originalIndex` |
| **计算复杂度** | 双层嵌套循环 $O(N \cdot r)$ | 滑动累加器增量更新 $O(N)$ |
| **端点处理** | 原地修改 `points[1..n-2]` 后，额外对首尾做 `CatmullRomInterpolate` 补点 | 隐式端点钳位延拓 $+2r$ 点，严格固定起止点且零相位偏移 |
| **实时预览与修饰器协作** | 无法与辅助线磁吸、对称复制器组合 | 天然支持 `fixed`/`preview` 增量协议，可自由串联 `TModifierSegmentation`、`TModifierAssistants` 与 `TReplicator` |

---

## 4. `libmypaint` 适配器与 `MyPaintToonzBrush` 引擎

### 4.1 `TMyPaintBrushStyle`：`.myb` 加载与参数覆盖机制

`TMyPaintBrushStyle`（`toonz/sources/include/toonz/mypaintbrushstyle.h:47-140`、`toonz/sources/toonzlib/mypaintbrushstyle.cpp:97-582`）继承自 `TColorStyle` 与 `TImageStyle`，注册的调色板样式标签为 `TagId = 4001`（`mypaintbrushstyle.h:93`）。

1. **双副本与 `.myb` 版本兼容加载（`loadBrush`，`mypaintbrushstyle.cpp:277-302`）**：
   - 内部维护 `m_brushOriginal`（文件原始参数）与 `m_brushModified`（叠加用户覆盖后的工作参数）两个 `mypaint::Brush` 实例。
   - 搜索路径依次为绝对路径 → 当前场景相对路径 → `m_libraryDir + "mypaint brushes"` → 系统 `GenericDataLocation/mypaint/brushes`。
   - 若 `.myb` 文件包含旧版纯文本格式 `"version 2"`，先经静态函数 `mybToVersion3()`（`mypaintbrushstyle.cpp:192-275`）实时转译为 Version 3 JSON 字符串，再调用 `m_brushOriginal.fromString(str)`（底层为 `mypaint_brush_from_string`）载入 `libmypaint`。
   - 同步加载同目录下 `<brushname>_prev.png` 作为预览图标 `m_preview`。

2. **全量 `MyPaintBrushSetting` 映射与增量覆盖（`m_baseValues`）**：
   - `TMyPaintBrushStyle` 将 `libmypaint` 的全部 `MYPAINT_BRUSH_SETTINGS_COUNT` 项设置（radius_logarithmic、hardness、opaque、smudge、dabs_per_basic_radius、offset_by_random 等）通用暴露为 `TColorStyle` 的 `DOUBLE` 参数（`getParamCount()` / `getParamRange()` / `setParamValue()`，`mypaintbrushstyle.cpp:526-575`）。
   - `setBaseValue(id, enable, value)`（`mypaintbrushstyle.cpp:395-405`）仅当 `enable && fabsf(value - def) > 0.01` 时才将覆盖值存入 `std::map<MyPaintBrushSetting, float> m_baseValues` 并写入 `m_brushModified`，序列化 `saveData()` 也只存储增量覆盖项，极大减小 `.tpl` 调色板文件体积。

3. **工具级运行时参数注入与 HSV 颜色映射**：
   - 在 `FullColorBrushTool::applyToonzBrushSettings()`（`fullcolorbrushtool.cpp:1203-1244`）中，先将 `TPixel32` 转换为 `TPixelD`，再通过 `RGB2HSV` 写入 `libmypaint` 的 HSV 通道：
     - `MYPAINT_BRUSH_SETTING_COLOR_H = colorH / 360.0`
     - `MYPAINT_BRUSH_SETTING_COLOR_S = colorS`
     - `MYPAINT_BRUSH_SETTING_COLOR_V = colorV`
   - 尺寸与透明度修饰器按对数/乘法叠加：
     - `MYPAINT_BRUSH_SETTING_RADIUS_LOGARITHMIC = baseSize + m_modifierSize * ln(2)`（工具栏每 `+1` 档位半径翻倍）
     - `MYPAINT_BRUSH_SETTING_OPAQUE = baseOpacity * (0.01 * m_modifierOpacity)`
   - 若处于全彩经典笔刷模式（非 `TMyPaintBrushStyle`），`applyClassicToonzBrushSettings()`（`fullcolorbrushtool.cpp:1116-1201`）甚至直接把普通画笔的最小/最大粗细、不透明度与硬度动态构造成 `MYPAINT_BRUSH_INPUT_PRESSURE` 两点映射曲线交给 `libmypaint` 渲染。

### 4.2 `mypaint::Surface` C++ 桥接层与 `SurfaceCustom` 渲染数学原理

OpenToonz 的 `libmypaint` C++ 封装分层非常清晰：
- **`mypaint::Brush` 与 `mypaint::Surface`**（`toonz/sources/include/toonz/mypaint.h:25-248`）：封装 `MyPaintBrush*` 与 `MyPaintSurface` C 结构体，通过 `InternalSurface` 的静态函数指针 `internalDrawDab` / `internalGetColor` 转发至 C++ 虚函数 `drawDab(const Dab&)` 与 `getColor(...)`。（注：`mypaint.h:62` 构造函数初始化列表存在一处上游细微笔误 `colorize(lockAlpha)`，将 `colorize` 误用 `lockAlpha` 初始化，实际使用时因多数笔刷 `lockAlpha == 0` 影响较小。）
- **`mypaint::helpers::SurfaceCustom<read, write, askRead, askWrite>`**（`toonz/sources/include/toonz/mypainthelpers.hpp:38-599`）：核心软件光栅化器，通过 **9 个布尔模板参数**（`enableAspect`, `enableAntialiasing`, `enableHardnessOne`, `enableHardnessHalf`, `enablePremult`, `enableBlendNormal`, `enableBlendLockAlpha`, `enableBlendColorize`, `enableSummary`）在编译期展开 48 份无分支内循环特化版本，极大提升每像素吞吐量。
- **`Raster32PMyPaintSurface` 与 `RasterController`**（`toonz/sources/tnztools/mypainttoonzbrush.h:13-85`、`mypainttoonzbrush.cpp:69-125`）：将 `TRaster32P` 的 `TPixel32`（`r, g, b, m` 8-bit 通道除以 `255.0` 归一化）绑定到 `SurfaceCustom`，并将矩形读写权限委托给 `RasterController::askRead(TRect)` / `askWrite(TRect)`。

#### (1) `drawDab()` 极小半径/大长宽比补偿与椭圆距离场

在进入光栅化前，`SurfaceCustom::drawDab()`（`mypainthelpers.hpp:543-597`）使用四个物理下限常量防止极细笔触闪烁或除零：
- `minRadiusX = 0.66f`（与抗锯齿核宽度 `antialiasing = 0.66f` 相等）
- `minRadiusY = 3.f * minRadiusX = 1.98f`
- `maxAspect = 10.f`
- `minOpaque = 1.f / 256.f`

当 `radius < minRadiusX` 或 `aspectRatio > maxAspect` 或短轴 `radiusYh < actualMinRadiusY` 时，代码按面积守恒原则将超限维度钳位，同时按比例衰减 `dab.opaque`（能量守恒抗闪烁）。

对包围盒 $[x_0, x_1] \times [y_0, y_1]$ 内的像素中心 $(x + 0.5, y + 0.5)$，令 $\Delta x = x + 0.5 - x_c$、$\Delta y = y + 0.5 - y_c$、旋转角 $\theta = \text{angle} \cdot \frac{\pi}{180}$、$r^{-1} = 1/\text{radius}$、长宽比 $A = \text{aspectRatio}$，局部归一化椭圆坐标增量递推为（`mypainthelpers.hpp:124-149`）：
$$
u = (\Delta x \cos\theta + \Delta y \sin\theta) \cdot r^{-1}, \qquad v = (\Delta y \cos\theta - \Delta x \sin\theta) \cdot (r^{-1} A)
$$
归一化距离平方为 $d^2 = u^2 + v^2$。

#### (2) 硬度（Hardness）衰减曲线与解析抗锯齿积分

当**关闭抗锯齿**（`!enableAntialiasing`）时，设硬度 $h \in (0, 1)$，辅助系数 $h_k = \frac{h}{h - 1} < 0$，DAB 径向轮廓函数 $f(d^2)$ 为分段线性函数（`mypainthelpers.hpp:254-264`）：
$$
f(d^2) =
\begin{cases}
1, & h \approx 1 \text{ 且 } d^2 \le 1 \\
1 - d^2, & h \approx 0.5 \text{ 且 } d^2 \le 1 \\
\dfrac{1}{h_k} d^2 + 1 = 1 - \dfrac{1 - h}{h} d^2, & 0 \le d^2 < h \\
h_k d^2 - h_k = \dfrac{h}{1 - h}(1 - d^2), & h \le d^2 \le 1 \\
0, & d^2 > 1
\end{cases}
$$
可见在 $d^2 = h$ 处左右极限均为 $h$，曲线连续且总积分受控。

当**开启抗锯齿**（`enableAntialiasing == true`，默认当笔刷 `ANTI_ALIASING > 0.5` 时由 `MyPaintToonzBrush` 构造函数接管并把 `libmypaint` 自身的 `ANTI_ALIASING` 置 0，`mypainttoonzbrush.cpp:140-147`）：
`SurfaceCustom` 并非进行超采样，而是对 $f(\xi)$ 在像素覆盖区间 $[d^2 - \delta_r,\; d^2 + \delta_r]$ 上求**解析定积分**（`mypainthelpers.hpp:152-252`）！
其中半宽 $\delta_r$（圆对称时）为：
$$
\delta_r = 2 \cdot \text{aa} \sqrt{d^2} + \text{aa}^2, \qquad \text{aa} = \frac{0.66}{\text{radius}}
$$
记 $F(\xi) = \frac{1}{2}\int_0^\xi f(|t|)\,dt$ 为偶延拓后的解析原函数（由系数 `ka0 = 0.25/hk`, `ka1 = 0.25*hk`, `kb1 = -0.5*hk`, `kc1`, `kc2` 构造的 5 段二次多项式），则单像素最终覆盖率：
$$
o = \text{opaque} \cdot \frac{F(d^2 + \delta_r) - F(d^2 - \delta_r)}{\delta_r}
$$
这种解析盒式卷积在 $O(1)$ 算术指令内消除了小半径笔刷的边缘走样，无需任何子像素循环。

#### (3) Alpha 合成、擦除、`lockAlpha` 与 `colorize` 公式

像素通道读取后（注意 `drawDabCheckBlendColorize` 调用 `drawDabCustom` 时硬编码 `enablePremult = false`，`mypainthelpers.hpp:374, 386`），按顺序执行三种混合模式（`mypainthelpers.hpp:288-341`）：
1. **常规混合与擦除（`enableBlendNormal`）**：
   $$
   w_n = (1 - \text{lockAlpha})(1 - \text{colorize}), \quad o_a = w_n \cdot o, \quad o_b = 1 - o_a, \quad o_a' = o_a \cdot \text{alphaEraser}
   $$
   $$
   C_{\text{dst}} \leftarrow o_a' \cdot C_{\text{dab}} + o_b \cdot C_{\text{dst}}, \qquad A_{\text{dst}} \leftarrow o_a' + o_b \cdot A_{\text{dst}}
   $$
   （当 `alphaEraser == 0` 即纯橡皮擦模式时，$o_a' = 0$，像素按 $o_b = 1 - o_a$ 线性衰减透明。）
2. **锁定透明（`enableBlendLockAlpha`）**：仅修改 RGB，保持 $A_{\text{dst}}$ 不变：
   $$
   o_a = \text{lockAlpha} \cdot o, \qquad C_{\text{dst}} \leftarrow (o_a A_{\text{dst}}) \cdot C_{\text{dab}} + (1 - o_a) \cdot C_{\text{dst}}
   $$
3. **着色模式（`enableBlendColorize`）**：使用 Rec.601 亮度权重 $(l_r, l_g, l_b) = (0.30, 0.59, 0.11)$ 保持目标像素亮度，按色域边界裁剪后与 $C_{\text{dst}}$ 混合。

#### (4) `getColor()` 涂抹（Smudge）加权圆盘采样

`SurfaceCustom::getColor(x, y, radius, ...)`（`mypainthelpers.hpp:520-541`）直接复用 `drawDabCustom` 模板（`enableHardnessHalf = true, enableSummary = true`，关闭所有写入混合），以权重 $o_i = 1 - d_i^2$ 遍历圆盘内所有像素：
$$
C_{\text{avg}} = \frac{\sum o_i C_i}{\sum o_i A_i} \quad (\text{若 } \sum o_i A_i > \epsilon), \qquad A_{\text{avg}} = \frac{\sum o_i A_i}{\sum o_i}
$$
该返回值被 `libmypaint` 用于 Smudge（涂抹/混色）状态机的动态取色。

### 4.3 `MyPaintToonzBrush` 笔划生命周期与二次细分时序

`MyPaintToonzBrush`（`mypainttoonzbrush.h:93-149`、`mypainttoonzbrush.cpp:131-230`）维护 `m_previous` / `m_current` 两个 6 维参数包 `(x, y, pressure, tx, ty, time)`。
- 落笔首个点（`m_reset == true`）：不触发 `stroke_to`，而是直接将 `MYPAINT_BRUSH_STATE_X/Y/ACTUAL_X/Y` 跳转至初始坐标，防止从上一笔划终点拉出飞线。
- 后续拖动点：当 `m_interpolation == true` 时，使用深度上限 `maxLevel = 16`、距离平方阈值 `thresholdSqr = 1.0` 的非递归栈式二次中点细分（Chaikin/Quadratic Bézier 细分，以 `median(m_previous, m_current)`、`m_current`、`median(m_current, next)` 为控制点）将大跨度线段加密到亚像素级再调用 `m_brush.strokeTo()`；当 `m_interpolation == false`（如 `ToonzRasterBrushTool` 与 `FullColorBrushTool` 当前默认配置，因为上游已有 `TModifierSegmentation`）时直接透传 `m_brush.strokeTo()`。

```mermaid
sequenceDiagram
    participant Tool as BrushTool (FullColor / ToonzRaster)
    participant MTB as MyPaintToonzBrush
    participant LP as libmypaint (mypaint::Brush)
    participant Surf as Raster32PMyPaintSurface
    participant Ctrl as RasterController (Tool)

    Tool->>MTB: beginStroke()
    MTB->>LP: mypaint_brush_reset() & new_stroke()

    Note over Tool,MTB: 首个固化点 (firstPoint)
    Tool->>MTB: strokeTo(pos0, pressure0, tilt0, dt)
    MTB->>LP: setState(X, Y, ACTUAL_X, ACTUAL_Y = pos0)

    loop 每个后续固化点 (!preview)
        Tool->>MTB: strokeTo(pos, pressure, tilt, dt)
        MTB->>LP: mypaint_brush_stroke_to(surface, x, y, p, tx, ty, dt)
        opt Smudge 启用的笔刷
            LP->>Surf: internalGetColor(x, y, r)
            Surf->>Ctrl: askRead(bbox)
            Ctrl-->>Surf: 预扩 1/8 拷贝 m_workRas & 保存 Undo 瓦片
            Surf-->>LP: 返回 (R, G, B, A) 加权均值
        end
        loop libmypaint 按 dabs_per_radius 步进生成多个 DAB
            LP->>Surf: internalDrawDab(dab)
            Surf->>Ctrl: askRead(bbox) & askWrite(bbox)
            Ctrl-->>Surf: 合并 strokeSegmentRect + 更新工作/备份图 + TTileSaver::save
            Surf->>Surf: SurfaceCustom::drawDabCustom() 写入 m_workRas
        end
        Tool->>Tool: 将 m_workRas(updateRect) 拷贝/合成到目标栅格
        Tool->>Tool: invalidate(invalidateRect)
    end

    Note over Tool,MTB: 抬笔末点 (lastPoint)
    Tool->>MTB: endStroke()
    MTB->>LP: beginStroke() 重置内部状态
```

---

## 5. MyPaint 笔刷写入 `TPixelCM32`（Toonz Raster）的特殊机制

Toonz Raster Level 的像素格式 `TPixelCM32` 为 32-bit 打包结构，仅包含离散的 **12-bit `ink` 样式索引**、**12-bit `paint` 填充索引**与 **8-bit `tone` 通道**（`tone = 0` 表示 100% 纯墨线，`tone = 255` 表示 100% 纯填充/无墨线），而 `libmypaint` 原生输出连续 32-bit RGBA。OpenToonz 通过**双缓冲离屏渲染 + 像素级 Alpha-to-Tone 映射**弥合了这一语义鸿沟。

### 5.1 中间缓冲区与橡皮擦特殊预处理

在 `ToonzRasterBrushTool::inputSetBusy(true)`（`toonzrasterbrushtool.cpp:1258-1297`）与 `updateWorkAndBackupRasters()`（`toonzrasterbrushtool.cpp:1706-1755`）中：
1. 工具维护两张与画布同尺寸的缓存：
   - `m_workRas`（`TRaster32P`）：作为 `Raster32PMyPaintSurface` 的渲染目标；
   - `m_backupRas`（`TRasterCM32P`）：保存当前笔划开始前的原始 CM32 像素。
2. **常规绘制模式**：当 `askWrite(rect)` 首次触及某区域时，`m_workRas` 从 `ras`（`TRasterCM32P`）拷贝（或初始化）并由 `libmypaint` 在其上不断累积 Alpha 覆盖率（`inPix->m`）。
3. **橡皮擦模式（`m_painting.myPaint.eraser == true`）**：
   - 判断条件：`m_modifierEraser.getValue() || baseBrush.getBaseValue(MYPAINT_BRUSH_SETTING_ERASER) > 0.5f`。
   - 由于 `libmypaint` 无法在一个全透明的覆盖掩码上执行“擦除”（`alphaEraser = 0` 会使空画布保持全 0），OpenToonz 在 `toonzrasterbrushtool.cpp:1284-1297` **刻意将笔刷的 `ERASER` 与 `LOCK_ALPHA` 基础值及全部输入映射归零**，同时在 `updateWorkAndBackupRasters()` 中将 `m_workRas` 对应区域**清空为全 0**！
   - 于是 `libmypaint` 像普通画笔一样把“擦除强度掩码”绘制到 `m_workRas` 的 Alpha 通道 `inPix->m` 中，随后交由 `putOnRasterCM()` 执行精确的 CM32 擦除运算。

### 5.2 `putOnRasterCM()` 的 `ink` / `paint` / `tone` 精确映射公式

每当 `MyPaintToonzBrush::strokeTo()` 完成一段笔划，`ToonzRasterBrushTool::inputPaintTrackPoint()`（`toonzrasterbrushtool.cpp:1354-1363`）调用 `MyPaintToonzBrush::updateDrawing()`（`mypainttoonzbrush.cpp:234-246`）：
1. 计算目标矩形 `targetRect = bbox * ras->getBounds()`；
2. 先将 `m_backupRas` 对应区域**无损还原**回 `rasCM`（确保同一笔划内多次重叠的 DAB 不会对已写入的 `rasCM` 产生二次重复混合，所有笔划内自叠加均在 `m_workRas` 中一次性完成）；
3. 调用 `putOnRasterCM(rasCM->extract(targetRect), m_ras->extract(targetRect), styleId, lockAlpha, eraser, eraserMode)`（`mypainttoonzbrush.cpp:11-64`）。

对每个满足 `inPix->m > 0` 的像素（记 $a = \text{inPix->m} \in [1, 255]$，最大 tone $T_{\max} = \text{TPixelCM32::getMaxTone()} = 255$，原像素为 $(\text{ink}_0, \text{paint}_0, \text{tone}_0)$）：

1. **橡皮擦分支（`eraser == true`）**：
   支持三种模式 `MyPaintToonzEraserMode::{Lines, Areas, LinesAndAreas}`：
   - 若擦除填充区域（`eraseAreas`）：$\text{paint} \leftarrow 0$，否则保持 $\text{paint}_0$；
   - 若擦除墨线（`eraseLines`）：向 $T_{\max}$ 线性淡化（带四舍五入 $+127$）：
     $$
     \text{tone} = \text{tone}_0 + \left\lfloor \frac{a \cdot (255 - \text{tone}_0) + 127}{255} \right\rfloor
     $$
   - 清理残留墨线索引：若 $\text{tone} == 255$ 且 $\text{paint} == 0$，则强制 $\text{ink} \leftarrow 0$。

2. **`lockAlpha` 保护分支（`lockAlpha == true`）**：
   - 若原像素为空白（`!outPix->isPureInk() && paint_0 == 0 && tone_0 == 255`），直接跳过（不画出任何新像素）；
   - 若原像素已有内容，保持 $\text{tone} = \text{tone}_0$ 不变，仅允许替换其墨线样式索引 `ink`（实现“锁定透明重上色”）。

3. **常规墨线合成与样式索引仲裁**：
   令当前 DAB 对应的墨线灰度值为 $t_{\text{dab}} = 255 - a$（$a$ 越大、越不透明，则 $t_{\text{dab}}$ 越小、越深），判别 `sameStyleId = (styleId == ink_0)`：
   $$
   \text{tone} =
   \begin{cases}
   \text{tone}_0, & \text{lockAlpha} = \text{true} \\
   \left\lfloor \dfrac{\text{tone}_0 \cdot (255 - a)}{255} \right\rfloor, & \text{sameStyleId} = \text{true} \quad (\text{同色正片叠底加深}) \\
   \min(255 - a,\; \text{tone}_0), & \text{sameStyleId} = \text{false} \quad (\text{异色取更深 tone})
   \end{cases}
   $$
   墨线索引 `ink` 的归属规则为：
   $$
   \text{ink} =
   \begin{cases}
   \text{ink}_0, & \text{sameStyleId} = \text{false} \text{ 且 } \text{tone}_0 < 255 - a \quad (\text{原异色线条更深，保留原色}) \\
   \text{styleId}, & \text{其他情况}
   \end{cases}
   $$
   而 `paint` 填充通道在常规绘画模式下始终原样保留 `outPix->getPaint()`，从而完美维持 Toonz Raster 线稿与上色层的正交分离。

### 5.3 脏矩形（`TRect`）增量合并、1/8 预测扩张与 Undo 备份

两个栅格工具（`ToonzRasterBrushTool` 与 `FullColorBrushTool`）共享一套高度优化的增量脏矩形机制：
1. **DAB 级脏矩形捕获**：`SurfaceCustom::drawDabCustom()` 计算单个 DAB 的紧凑整数包围盒 $[x_0, x_1] \times [y_0, y_1]$，调用 `controller->askWrite(rect)`。
2. **三路同步更新（`askWrite`，`toonzrasterbrushtool.cpp:1074-1080`、`fullcolorbrushtool.cpp:324-332`）**：
   - 将 `rect` 并入当前段脏矩形 `strokeSegmentRect += rect`（以及全彩模式的整笔脏矩形 `m_strokeRect += rect`）；
   - 调用 `updateWorkAndBackupRasters(rect)`：为避免每绘制一个 DAB 就频繁执行小矩形拷贝，算法按扩张因子 `denominator = 8`（`dx = (Lx - 1)/8 + 1`, `dy = (Ly - 1)/8 + 1`）向受影响方向预扩张 `enlargedRect`，并通过 `ToolUtils::splitRect(enlargedRect, lastRect)` **仅将新增的差集子矩形**从原图拷贝至 `m_workRas` 和 `m_backupRas`；
   - 调用 `tileSaver->save(rect)`，将首次被修改的 64×64 瓦片压入 `TTileSetCM32` / `TTileSetFullColor`（用于 Undo 恢复）。
3. **画布局部刷新与 Undo 提交**：
   - 每步 `inputPaintTrackPoint` 仅更新 `updateRect = strokeSegmentRect * ras->getBounds()`，并将画布坐标系下的 `convert(strokeSegmentRect) - rasCenter`（连同笔刷光标前后位置包围盒）传入 `invalidate(invalidateRect)` 触发局部 OpenGL 重绘；
   - 抬笔 `commitPainting()` / `commitStroke()` 时，仅克隆 `ras->extract(affectedRect)` 封装进 `MyPaintBrushUndo` / `FullColorBrushUndo` 推入 `TUndoManager`。

---

## 6. 精确源码映射表与工程实践

### 6.1 核心类、函数与常量源码映射表

| 子系统 | 类 / 结构体 / 函数 | 关键常量 / 默认参数 / 公式要点 | 源码路径与行号 |
| :--- | :--- | :--- | :--- |
| **输入管理** | `TInputModifier` / `TInputHandler` / `TInputManager` | `m_tracks` 级联、`fixTicks()`、`drawPreview` | `toonz/sources/include/tools/inputmanager.h:53-258` |
| **输入调度** | `TInputManager::paintTracks()`, `trackEvent()`, `TInputHandler::inputPaintTracks()` | 多轨按 `(ticks - minTicks)*freq + rootTimeOffset + time` 归并 | `toonz/sources/tnztools/inputmanager.cpp:157-264`, `498-524` |
| **轨迹模型** | `TTrackPoint`, `TTrackTangent`, `TTrackTransform`, `TTrack` | 默认 `pressure = 0.5`；`binarySearch<Field>`；Hermite 仅插值 `position` | `toonz/sources/include/tools/track.h:76-491` |
| **轨迹操作** | `TTrack::push_back()`, `pop_back()`, `fix_points()`, `calcTangent()` | 强制 `time`、`originalIndex`、`length` 单调递增；`size() - count >= m_pointsFixed` | `toonz/sources/tnztools/track.cpp:106-162` |
| **平滑滤波** | `TModifierSmooth` / `modifyTrack()` | 默认 `radius = 10`；$N_{\text{out}} = N + 2r$；$k = 1/(2r+1)$；同步平滑 `pos/pressure/tilt` | `toonz/sources/include/tools/modifiers/modifiersmooth.h:27-43`, `toonz/sources/tnztools/modifiers/modifiersmooth.cpp:13-93` |
| **辅助修饰器** | `TModifierSegmentation::modifyTrack()` / `addSegments()` | 二分递归加密；平滑前预细分 `maxLevel=3`（Raster 固定 `(1,1)`，Vector 在 `updateModifiers()` 中覆写为 `2*m_pixelSize`） | `toonz/sources/tnztools/modifiers/modifiersegmentation.cpp:12-93` |
| **辅助线修饰器** | `TModifierAssistants::modifyTrack()` | `sensitiveLength = 50.0`；动态选择最佳 `TGuideline` 前延迟固化 | `toonz/sources/tnztools/modifiers/modifierassistants.cpp:36-139` |
| **MyPaint 封装** | `mypaint::Dab`, `mypaint::Surface`, `mypaint::Brush`, `mypaint::Setting` | 封装 `libmypaint` C API；`fromString()` / `strokeTo()` | `toonz/sources/include/toonz/mypaint.h:25-349` |
| **DAB 光栅化** | `mypaint::helpers::SurfaceCustom::drawDabCustom()`, `drawDab()`, `getColor()` | `precision=1e-4f`, `minRadiusX=0.66f`, `minRadiusY=1.98f`, `maxAspect=10.f`, `minOpaque=1/256`；48 模板特化；解析抗锯齿积分 | `toonz/sources/include/toonz/mypainthelpers.hpp:13-599` |
| **样式管理** | `TMyPaintBrushStyle` / `loadBrush()` / `mybToVersion3()` / `setBaseValue()` | `TagId = 4001`；双副本 `m_brushOriginal`/`m_brushModified`；`fabsf(v - def) > 0.01` 才存入 `m_baseValues` | `toonz/sources/include/toonz/mypaintbrushstyle.h:47-140`, `toonz/sources/toonzlib/mypaintbrushstyle.cpp:192-405` |
| **笔刷桥接** | `RasterController`, `Raster32PMyPaintSurface`, `MyPaintToonzBrush` | `strokeTo()` 可选栈式二次细分（`threshold=1.0`, `maxLevel=16`）；`updateDrawing()` | `toonz/sources/tnztools/mypainttoonzbrush.h:13-149`, `toonz/sources/tnztools/mypainttoonzbrush.cpp:69-246` |
| **CM32 合成** | 匿名命名空间 `putOnRasterCM()` | 橡皮擦 `Lines/Areas/LinesAndAreas`；`lockAlpha`；同色正片叠底 / 异色取更深 `tone` | `toonz/sources/tnztools/mypainttoonzbrush.cpp:11-64` |
| **CM32 工具** | `ToonzRasterBrushTool::updateModifiers()`, `askWrite()`, `inputSetBusy()`, `inputPaintTrackPoint()`, `updateWorkAndBackupRasters()` | `3 × TModifierSmooth`；橡皮擦清空 `m_workRas` 并归零笔刷 `ERASER`；1/8 预测扩张拷贝 | `toonz/sources/tnztools/toonzrasterbrushtool.cpp:803-813`, `1070-1114`, `1258-1370`, `1706-1755` |
| **全彩工具** | `FullColorBrushTool::updateModifiers()`, `askWrite()`, `inputPaintTrackPoint()`, `applyClassicToonzBrushSettings()`, `applyToonzBrushSettings()` | 统一走 `MyPaintToonzBrush`；`RGB2HSV` 映射；`modifierSize * ln(2)`；未挂 `TModifierSmooth` | `toonz/sources/tnztools/fullcolorbrushtool.cpp:271-354`, `543-615`, `1116-1244` |
| **历史遗留对比** | `static void Smooth(...)` & `CatmullRomInterpolate()` | 未被引用的旧版原地 `TThickPoint` 盒式平滑代码 | `toonz/sources/tnztools/toonzrasterbrushtool.cpp:674-735` |

### 6.2 工程实践与二次开发注意事项

1. **新增自定义 `TInputModifier` 的黄金法则**：
   - 必须通过 `track.handler`（继承 `TSubTrackHandler` 或 `TMultiTrackHandler`）保存每条轨迹的独立状态，以天然兼容多指触控与 `TReplicator` 对称复制器。
   - 严格遵守 `fixed` 不可变契约：`subTrack.truncate(start)` 的目标长度绝不能小于 `subTrack.fixedSize()`，否则会在 Debug 下触发 `assert(size() - count >= m_pointsFixed)` 崩溃；若算法需要向后窥视 $k$ 个未来点，只需将 `fix_to()` 滞后 $k$ 步并在 `track.fixedFinished()` 时调用 `fix_all()`。
   - 每次处理完毕务必调用 `track.resetChanges()`，否则下游修饰器会在下一帧重复重算。

2. **扩展或调试 `FullColorBrushTool` 平滑与 `MyPaint` 笔刷**：
   - 若希望为全彩栅格笔刷提供与 Toonz Raster 一致的输入平滑滑块，可直接参照 `ToonzRasterBrushTool::updateModifiers()` 在 `FullColorBrushTool` 中加入 `m_modifierSmoothSegmentation` + `3 × TModifierSmooth`，但需注意与 `.myb` 内部 `slow_tracking` 叠加导致的双重滞后感。
   - 修改 `mypainthelpers.hpp` 中 `SurfaceCustom::drawDabCustom()` 时，注意其 48 份模板特化对编译时间与指令缓存的影响，且当前 `drawDabCheckBlendColorize` 传给 `drawDabCustom` 的 `enablePremult` 为 `false`，若未来支持预乘 Alpha 表面需同步校验 `getColor()` 的权重归一化分母。

3. **CM32 MyPaint 渲染性能优化与已知边界**：
   - `putOnRasterCM()` 目前采用标量逐像素双层循环，且每次 `strokeTo()` 都会先 `rasCM->copy(rasBackupCM->extract(targetRect))` 再全量扫描 `targetRect`。对于超大半径笔刷（如 `radius > 100`），`targetRect` 随 DAB 数量频繁触发时可能成为 CPU 热点；在保证 `strokeSegmentRect` 紧凑合并的前提下，采用 SIMD 向量化或按行跳过 `inPix->m == 0` 块可显著降低延迟。
   - 源码中两处值得留意的上游小缺陷：`track.cpp:17-18` 的 `TTrackTransform::makeTiltTransform()` 中 `l2` 误写为与 `l1` 相同的表达式；`mypaint.h:62` 的 `Dab` 构造函数中 `colorize(lockAlpha)` 误用了 `lockAlpha` 参数。若二次开发涉及倾斜仿射缩放或 `colorize` 混合模式，需优先修正这两处。
