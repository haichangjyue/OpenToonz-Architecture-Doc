# OpenToonz 矢量平面图、自动区域识别与三角化渲染引擎深度源码解析

> **源码基准**：`/home/changjyue/projects/OpenToonz`（`tnzcore` / `tvrender` 模块）  
> **核心编译单元**：`toonz/sources/common/tvectorimage/tcomputeregions.cpp`、`tregion.cpp`、`tvectorimage.cpp`、`tl2lautocloser.cpp`、`drawutil.cpp`、`tstroke.cpp`、`toonz/sources/common/tgeometry/tcurveutil.cpp`、`toonz/sources/common/tvrender/tglregions.cpp`、`tregionprop.cpp`、`ttessellator.cpp`  
> **工程注记**：源码目录中存在 `toonz/sources/common/tvectorimage/tregionutil.cpp`，但经查 `toonz/sources/tnzcore/CMakeLists.txt`（L165）可知，当前实际编译链接的是 `tcomputeregions.cpp`；`tregionutil.cpp` 是早期使用 `std::list<Intersection>` 且尚未引入 `TL2LAutocloser` 与 `parallelFor` 的遗留版本。本文所有分析均以实际参与编译的主干实现为准。

---

## 1. 端到端管线总览

OpenToonz 的矢量填色引擎并非基于光栅化种子填充（Flood Fill），而是构建在**精确二次贝塞尔平面图（Quadratic Bézier Planar Graph）**之上的计算几何引擎。给定一组无序、可相交、甚至存在微小缺口的二次贝塞尔矢量笔画（`TStroke`），引擎将其转化为带孔洞层级的封闭拓扑面（`TRegion` 包含树），在局部编辑时自动继承原有填色风格（`styleId`），并在渲染阶段将带孔洞的曲线区域自适应离散化、通过 GLU Tessellator 三角化后提交给 OpenGL 绘制。

### 1.1 端到端计算与渲染管线

```mermaid
flowchart TD
    A["输入：无序二次贝塞尔笔画集合 m_strokes (VIStroke / TStroke)"] --> B["坐标量化与退化端点修正 roundStroke() (精度 1/128)"]
    B --> C["包围盒粗筛 TRectD::overlaps() + 同组过滤 m_groupId"]
    C --> D["多核并行求交 parallelFor() -> intersect(TStroke*, TStroke*)"]
    D --> E["交点去重与空间哈希索引 IntersectionGrid (cellSize = 4*epsilon)"]
    E --> F["矢量缺口自动闭合: TL2LAutocloser + P2P + P2L 注入虚拟笔画 (index < 0)"]
    F --> G["虚拟闭合段二次求交 (段-段 / 段-曲线) 与分支极角排序 addBranch()"]
    G --> H["半边链路连接 findNearestIntersection() + 悬挂边/伪交点剪枝 eraseDeadIntersections()"]
    H --> I["极角序半边环追踪 findRegion() 提取最小闭合面 TRegion"]
    I --> J["有向面积过滤 isValidArea() (m_quasiArea > 0.1 剔除外无穷面)"]
    J --> K["孔洞包含树构建 addRegion() -> TRegion::contains() -> m_includedRegionArray"]
    K --> L["样式继承启发式 transferColors() + 移除临时虚拟笔画"]
    L --> M["渲染触发 tglDraw() -> OutlineRegionProp::draw()"]
    M --> N["自适应曲线离散化 computeOutline() -> stroke2polyline() -> TRegionOutline"]
    N --> O["GLU 多边形三角化 TglTessellator::doTessellate() (GLU_TESS_WINDING_POSITIVE)"]
    O --> P["OpenGL 填充绘制 (实色/纹理) + 边缘抗锯齿 GL_LINE_LOOP"]
```

### 1.2 核心数据结构关系图

平面图拓扑由 `TVectorImage::Imp` 统一持有，其内部维护两大视图：**几何/拓扑平面图（`IntersectionData`）**与**面层级树（`m_regions`）**，二者通过 `TEdge` 建立双向关联。

```mermaid
classDiagram
    class TVectorImage_Imp {
        +vector~VIStroke*~ m_strokes
        +double m_autocloseTolerance
        +IntersectionData* m_intersectionData
        +vector~TRegion*~ m_regions
        +computeRegions() int
        +notifyChangedStrokes() void
        +addRegion(TRegion*, vector~TRectD~&) void
    }

    class VIStroke {
        +TStroke* m_s
        +bool m_isPoint
        +bool m_isNewForFill
        +list~TEdge*~ m_edgeList
        +TGroupId m_groupId
    }

    class IntersectionData {
        +UINT maxAutocloseId
        +VIList~Intersection~ m_intList
        +map~int, VIStroke*~ m_autocloseMap
        +vector~IntersectedStrokeEdges~ m_intersectedStrokeArray
        +IntersectionGrid m_intersectionGrid
        +SegmentGrid m_segmentGrid
    }

    class Intersection {
        +TPointD m_intersection
        +int m_numInter
        +VIList~IntersectedStroke~ m_strokeList
    }

    class IntersectedStroke {
        +TEdge m_edge
        +Intersection* m_nextIntersection
        +IntersectedStroke* m_nextStroke
        +bool m_visited
        +bool m_gettingOut
    }

    class TEdge {
        +TStroke* m_s
        +double m_w0
        +double m_w1
        +int m_index
        +TRegion* m_r
        +int m_styleId
        +bool m_toBeDeleted
    }

    class TRegion_Imp {
        +TRegionProp* m_prop
        +TRectD m_bBox
        +vector~TEdge*~ m_edge
        +vector~TRegion*~ m_includedRegionArray
    }

    class OutlineRegionProp {
        +double m_pixelSize
        +TOutlineStyleP m_colorStyle
        +TRegionOutline m_outline
        +computeRegionOutline() void
        +draw(TVectorRenderData&) void
    }

    TVectorImage_Imp "1" *-- "*" VIStroke
    TVectorImage_Imp "1" *-- "1" IntersectionData
    TVectorImage_Imp "1" *-- "*" TRegion_Imp
    IntersectionData "1" *-- "*" Intersection
    Intersection "1" *-- "*" IntersectedStroke : 极角序半边星
    IntersectedStroke "1" *-- "1" TEdge
    IntersectedStroke --> Intersection : m_nextIntersection
    IntersectedStroke --> IntersectedStroke : m_nextStroke
    TRegion_Imp "1" o-- "*" TEdge : 顺时针边界边
    TRegion_Imp "1" *-- "*" TRegion_Imp : 孔洞包含树
    TRegion_Imp "1" *-- "0..1" OutlineRegionProp
```

---

## 2. 二次贝塞尔笔画求交与原子边分割（Intersections & Planar Graph）

### 2.1 坐标量化与退化端点预处理

在 `TVectorImage::Imp::findIntersections()`（`toonz/sources/common/tvectorimage/tcomputeregions.cpp:2598`）开始求交前，引擎先对每条新加入或被修改的笔画执行两项预处理：

1. **点状笔画剔除（L2604-2610）**：若笔画包围盒满足 $\text{bbox.Lx} \le 2.1 \cdot \text{thick}_0$ 且 $\text{bbox.Ly} \le 2.1 \cdot \text{thick}_0$，则标记 `m_isPoint = true`，不参与区域求交（乘以 `2.1` 而非 `2.0` 是为了吸收浮点近似误差）。
2. **坐标量化与首尾退化段修复 `roundStroke()`（L155-182）**：
   - 使用宏 `REGION_COMPUTING_PRECISION`（定义于 `toonz/sources/include/tvectorimage.h:45`，值为 `128.0`）将所有控制点坐标量化到 $1/128$ 网格：
     $$\text{myRound}(x) = \frac{1}{128.0} \cdot \lfloor 128.0 \cdot x \rfloor_{\text{int32}}$$
   - 若笔画控制点数 $> 3$ 且首段或尾段二次贝塞尔退化为三点重合（$P_0 = P_1 = P_2$），则将 $P_1, P_2$ 推向 $P_3$（尾段同理推向 $P_{n-4}$），以防交点落在端点处时求出的参数 $w$ 无法严格等于 `0.0` 或 `1.0`。

### 2.2 分层包围盒剪枝与多核并行调度

每条 `TStroke` 由若干连续的二次贝塞尔段（`TThickQuadratic` chunk）组成。求交过程采用**两级包围盒剪枝 + 多核负载均衡**：

1. **笔画级粗筛与并行分发**（`tcomputeregions.cpp:2644-2664`）：
   - 仅遍历满足“至少有一条笔画 `m_isNewForFill == true`”、同属一个分组（`m_groupId` 相等）、非点状笔画且 `s1->getBBox().overlaps(s2->getBBox())` 的笔画对 $(i, j)$（$i \le j$，含 $i = j$ 自交）。
   - 估算总工作量 $\text{work} = \sum \text{chunkCount}(s_i) \times \text{chunkCount}(s_j)$。当 $\text{work} \ge \text{MinParallelWork}$（`20000`，`tcomputeregions.cpp:41`）时，通过 `parallelFor()`（基于 `QThreadPool::globalInstance()` 与原子游标 `std::atomic<int> next`）在所有空闲核上并行执行 `intersect(s1, s2, ...)`，随后**严格按原始笔画对顺序**单线程写入 `IntersectionData`，确保图拓扑构建的确定性。
2. **二次段级细筛与自交跳过**（`toonz/sources/common/tvectorimage/tstroke.cpp:2666-2789`）：
   - 外层循环遍历 $s_1$ 的 chunk $i$，内层遍历 $s_2$ 的 chunk $j$；跳过三点重合的退化 chunk。
   - **自交处理（$s_1 == s_2$）**：相邻 chunk 天然在连接点共享端点，因此内层循环从 $j = i + 2$ 开始（若中间存在退化 chunk 则继续递增跳过）。
   - 使用 `almostOverlaps(q1->getBBox(), q2->getBBox())`（容差 `1e-5`）进行段级包围盒剪枝，并跳过完全相同或反向重合的 chunk 对。
   - 若 $s_1 == s_2$ 且为自闭环（`s1->isSelfLoop()` 或 $s_1(0) == s_1(1)$），额外确保 `(0.0, 1.0)` 作为合法自交点被插入（L2772-2786）。

### 2.3 二次贝塞尔曲线求交的代数消元（四次多项式求根）

核心求交函数 `intersect(const TQuadratic &c0, const TQuadratic &c1, ...)` 位于 `toonz/sources/common/tgeometry/tcurveutil.cpp:170-285`。它并非采用递归细分，而是利用**解析隐式化与结式消元**直接转化为一元四次方程：

设两条二次贝塞尔曲线的参数方程展开为幂基形式（$t_0, t_1 \in [0, 1]$）：
$$c_0(t_0) = \begin{pmatrix} a t_0^2 + b t_0 + c \\ d t_0^2 + e t_0 + f \end{pmatrix}, \qquad c_1(t_1) = \begin{pmatrix} g t_1^2 + h t_1 + k \\ m t_1^2 + p t_1 + q \end{pmatrix}$$
其中 $a = P_{0x} - 2P_{1x} + P_{2x}$，$b = 2(P_{1x} - P_{0x})$，$c = P_{0x}$（其余系数同理）。

1. **退化为线段检测**：
   - 计算 $c_0$ 的线性相关性行列式 $\text{coeff} = b d - a e$（L186）。若 `areAlmostEqual(coeff, 0.0)`，说明 $P_0, P_1, P_2$ 共线，$c_0$ 退化为线段 $P_0 P_2$，直接退化调用线段-二次曲线求交 `intersect(TSegment, c1)` 并反算参数 `c0.getT(...)`；对 $c_1$ 同理检测 $h m - g p \approx 0$（L213）。
2. **消去 $t_0^2$ 得线性关系**：
   将 $c_0(t_0) = c_1(t_1)$ 的 $x$ 方程乘以 $d$、$y$ 方程乘以 $a$ 后相减，消去 $t_0^2$ 项，得到 $t_0$ 关于 $t_1$ 的显式二次表达式（L228-232, L266）：
   $$t_0 = \frac{a_2 t_1^2 + b_2 t_1 + c_2}{b d - a e}$$
   其中：
   $$a_2 = g d - a m, \quad b_2 = h d - a p, \quad c_2 = (k - c)d + (f - q)a$$
3. **代回构造一元四次多项式**：
   将 $t_0(t_1)$ 代回 $a \cdot c_{0x}(t_0) + d \cdot c_{0y}(t_0) = a \cdot c_{1x}(t_1) + d \cdot c_{1y}(t_1)$，得到关于 $t_1$ 的四次多项式 $P_4(t_1) = \sum_{r=0}^4 \alpha_r t_1^r = 0$（L238-249），调用 `rootFinding(t, solutions)` 求解实根。
4. **参数合法性与归并**：
   - 对每个实根 $t_1$ 和反算出的 $t_0$，若落在 $[-10^{-6}, 0)$ 或 $(1, 1 + 10^{-6}]$ 内，则钳位至 `0` 或 `1`；超出范围则丢弃（L255-278）。
   - 返回到 `tstroke.cpp:2754` 后，通过 `getWfromChunkAndT(s, chunkIdx, t)` 将局部段参数 $t \in [0, 1]$ 映射为整条笔画的全局归一化参数 $w \in [0, 1]$。若交点位于 chunk 边界（$t \approx 0$ 或 $t \approx 1$），执行容差 `1e-8` 的去重，避免共享控制点处重复产生两个交点。

### 2.4 交点合并、空间哈希与平面图数据结构

求得的 `(w0, w1)` 通过 `addIntersection()`（`tcomputeregions.cpp:2513-2571`）写入 `IntersectionData`：

- **端点吸附**：若 `areAlmostEqual(w, 0.0, 1e-5)` 则强制置 `0.0`；若接近 `1.0`（容差 `1e-5`）则置 `1.0`。
- **空间网格去重（`IntersectionGrid`）**（`tcomputeregions.cpp:259-313`）：
  - 以 `cellSize = 4 * TConsts::epsilon` 建立 2D 网格哈希表 `std::unordered_map<GridCell, vector<pair<int, Intersection*>>>`。
  - 查找新交点 `point = s[ii]->m_s->getPoint(w0)` 所在网格及其 $3 \times 3$ 邻域内是否存在满足 `entry->m_intersection == point` 的已有节点（矢量化的场景 `isVectorized` 即 `m_autocloseTolerance < 0` 时，退回线性扫描并使用 `1e-2` 容差）。
  - 若节点已存在，调用 `addBranches()` 将新笔画的入/出半边按极角插入该节点的分支列表；若不存在，创建新的 `Intersection` 节点并调用 `makeIntersection()` 初始化其分支星（Branch Star）。

**平面图核心内存布局**：
- `VIList<Intersection> m_intList`：自定义侵入式双向链表（继承 `VIListElem`），避免 `std::list` 额外节点分配开销，保存平面图所有顶点。
- `Intersection`：每个顶点保存坐标 `m_intersection`、有效连接度 `m_numInter` 以及一条侵入式循环顺序链表 `VIList<IntersectedStroke> m_strokeList`。
- `IntersectedStroke`（即**有向半边 / Branch**）：
  - `m_gettingOut`：`true` 表示从该交点沿参数 $w$ 递增方向出发；`false` 表示沿参数 $w$ 递减方向出发。因此一条笔画穿过内部交点（$0 < w < 1$）时会生成**一正一反两条半边**；若交点恰好在端点（$w = 0$ 或 $w = 1$），则仅生成一条有效方向的半边。
  - `m_edge`（`TEdge`）：记录所属笔画 `m_s`、笔画索引 `m_index`（真实笔画 $\ge 0$，虚拟自动闭合段 $< 0$）、起点参数 `m_w0`、终点参数 `m_w1`、归属区域 `m_r` 以及填色样式 `m_styleId`。
  - `m_nextIntersection` 与 `m_nextStroke`：指向沿同一笔画前进方向到达的**下一个最近交点**及其对应的反向半边（孪生半边）。

### 2.5 原子边链接与悬挂边剪枝

所有交点插入完成后，`computeIntersections()`（`tcomputeregions.cpp:2772-2790`）执行两个关键步骤完成平面图拓扑闭合：

1. **原子边链接 `findNearestIntersection()`（L1278-1333）**：
   - 将所有交点上的半边按 `m_edge.m_index` 分桶，对于每条尚未链接的半边 `p2`，沿方向 `versus = p2->m_gettingOut ? 1 : -1` 寻找同一笔画上方向相反（`pp2->m_gettingOut == !p2->m_gettingOut`）且 $\Delta w = \text{versus} \cdot (w_{\text{pp2}} - w_{\text{p2}}) > 0$ 最小的半边 `p2Res`。
   - 互设 `m_nextIntersection`、`m_nextStroke`，并将双方的 `m_edge.m_w1` 设为对方的 `m_w0`，同时递增两个顶点的 `m_numInter`。至此，原始 `TStroke` 被逻辑分割为一系列首尾相连的原子边 `TEdge`。
2. **退化拓扑剪枝**：
   - `eraseDeadIntersections()`（L774-821）：物理删除度为 1 的孤立端点，以及“伪交点”（`m_strokeList.size() == 2` 且两分支属于同一笔画的同一 $w_0$，此时将前后两段直接缝合）。
   - `markDeadIntersections()`（L1346-1409）：递归剥离拓扑度 `m_numInter == 1` 的**悬挂边（Dangling Edges / 死胡同毛刺）**，将其 `m_nextIntersection` 置空并级联递减邻接顶点的 `m_numInter`，彻底消除无法围成封闭面的开枝。

---

## 3. 半边环追踪与面（Region）提取算法

### 3.1 交点处的切向量极角排序与相切消歧

为了在平面图中仅通过局部转向规则就能精确绕出最小闭合面，每个 `Intersection` 节点的 `m_strokeList` 必须严格按照出射切向量的**顺时针极角序**排列。

1. **有向切向量计算**：`getTangent()`（`tcomputeregions.cpp:2322-2326`）按半边方向取速度矢量：
   $$\vec{T} = (\text{m\_gettingOut} \ ? \ +1 : -1) \cdot s.\text{getSpeed}(w_0, \text{m\_gettingOut})$$
2. **顺时针夹角公式**：`getAngle(p0, p1)`（L1456-1464）使用 `atan2(x, y)`（注意参数顺序为 $(x, y)$ 而非 $(y, x)$，即以 $+y$ 轴为 $0^\circ$ 顺时针递增），计算从 $\vec{p}_0$ 顺时针旋转到 $\vec{p}_1$ 的夹角 $\theta \in [0^\circ, 360^\circ)$。
3. **2-路交点与角点处理**：
   - 在 `makeIntersection()`（L1579-1666）中，先通过 `getSpeedTwoValues(w0, p0, p0b)` 检测是否为角点（左右导数不等）。
   - 若为光滑相交且叉积 $\vec{p}_0 \times \vec{p}_1 \neq 0$，直接根据叉积符号确定 4 条半边的交替顺时针次序。
   - 若为角点或两曲线**相切**（$\vec{p}_0 \times \vec{p}_1 \approx 0$），转入 `makeEdgeIntersection()`（L1490-1575），对 4 条出射切向量计算相对基准 `p1a` 的夹角并按 3-bit 比较掩码 `fac` 排序。
4. **相切曲率消歧 `getNearAngle()`（L1469-1486）**：
   - 当两条半边在交点处切线夹角小于 `1e-9`（在 `addBranch()` 中为 `1e-8`）时，仅凭一阶导数无法分辨谁在左谁在右。
   - 引擎以弧长步长 $dl = \min(L_1, L_2) / 1000$ 沿各自半边方向同步向前步进，重新采样速度向量并计算 `getAngle`，直到夹角显著非零（$> 10^{-9}$）。这种沿弧长前探的方法等效于利用高阶导数（曲率差异）对相切分支进行几何消歧。
5. **多路交点插入**：当第 3 条及以上笔画经过同一交点时，`addBranch()`（L2330-2425）遍历已有极角序列表，找到满足 $\text{angle}(\text{lastTan}, \text{tanRef}) < \text{angle}(\text{lastTan}, \text{curTan})$ 的首个位置插入（相切时同样调用 `getNearAngle()` 消歧）。

### 3.2 半边环追踪（Cycle Tracing）

在 `TVectorImage::Imp::computeRegions()`（`tcomputeregions.cpp:3310-3345`）中，遍历所有交点 `p1` 及其有效半边 `p2`，对每条未访问（`!p2->m_visited`）的半边调用 `findRegion()`（`tcomputeregions.cpp:2818-2866`）：

```cpp
// toonz/sources/common/tvectorimage/tcomputeregions.cpp:2818-2866 (核心逻辑精简)
static TRegion *findRegion(VIList<Intersection> &intList, Intersection *p1,
                           IntersectedStroke *p2, bool minimizeEdges) {
  TRegion *r = new TRegion();
  IntersectedStroke *pStart = p2;

  while (!p2->m_visited) {
    p2->m_visited = true;

    // 在当前交点 p1 的极角循环链表中，取 p2 的下一条有效出边（最紧左转/右转）
    do {
      p2 = p2->next();
      if (!p2) p2 = p1->m_strokeList.first();
      if (!p2) { delete r; return 0; }
    } while (!p2->m_nextIntersection);

    nextp1 = p2->m_nextIntersection;
    nextp2 = p2->m_nextStroke;   // 到达对端交点的入边（孪生半边）

    // 同步/传播边上的填色 styleId ...
    r->addEdge(&p2->m_edge, minimizeEdges);

    if (nextp2 == pStart) return r; // 回到起始半边，闭合面提取完成
    p1 = nextp1;
    p2 = nextp2;
  }
  delete r;
  return 0;
}
```

**算法要点**：
- 每次沿半边到达对端交点 `nextp1` 的对应入边 `nextp2` 后，将 `nextp2` 标记为 `m_visited = true`，然后在 `nextp1->m_strokeList` 中取**顺时针极角序的下一条有效出边**继续前行。
- 由于每条有效半边恰好被访问一次，整个平面图的所有最小面（包括每个连通分量的外部无穷面）均在 $O(|E|)$ 时间内被无重复地全部提取。
- 若启用 `m_minimizeEdges`，`TRegion::addEdge()`（`tregion.cpp:1138-1149`）会将同一笔画上参数首尾相接（`areAlmostEqual(back->m_w1, e->m_w0, 1e-5)`）且非零粗细的连续边合并。

### 3.3 有向面积区分外轮廓与内孔洞（剔除外无穷面）

平面图半边追踪必然会同时追踪出**内部有限面**与包裹连通分量的**外部无穷面（Outer Unbounded Face）**。二者在拓扑上的唯一区别在于边界环的绕行方向（顺时针 vs 逆时针）。

OpenToonz 通过 `isValidArea(*region)`（`tcomputeregions.cpp:3124-3128`）调用 `computeRegionFeature()` 与 `TRegionClockWiseFormula`（L3038-3120）计算边界折线近似的**两倍有向面积**：

$$Q = \sum_{k} (y_{k+1} + y_k)(x_k - x_{k+1}) = -2 \cdot \text{SignedArea}$$

- 采样策略（`computeRegionFeature`，L3052-3120）：遍历区域每条 `TEdge`，按参数方向采集该边跨越的偶数索引控制点（即二次贝塞尔段的端点）；若该边跨越控制点 $\le 2$ 个，则额外插入 $1/3$ 与 $2/3$ 两个参数采样点，保证每条封闭环至少有 4 个顶点。
- **判定阈值**：`TRegionClockWiseFormula::isClockwise()` 判定 `m_quasiArea > 0.1`。
  - 在 OpenToonz 的右手坐标系（$x$ 向右，$y$ 向上）中，顺时针绕行的有限面满足 $Q > 0.1$，被保留为合法 `TRegion`；
  - 逆时针绕行的外部无穷面（或退化的零面积缝隙）满足 $Q \le 0.1$，直接 `delete region` 丢弃！

> **注意**：一个孤立封闭图形的内孔洞（如圆环的内圆），其内部自身也是一个顺时针绕行的合法 `TRegion`（可独立填色）；它同时作为外环的**子区域（孔洞）**挂载到外环的 `m_includedRegionArray` 中。这种设计使得“孔洞本身也是可填色的区域”，天然支持任意深度的**岛中湖、湖中岛**多层嵌套结构。

### 3.4 扫描线精确点包含判定与孔洞包含树构建

#### 1. 点在二次贝塞尔区域内判定（`TRegion::Imp::contains(const TPointD &p)`）
位于 `toonz/sources/common/tvectorimage/tregion.cpp:685-755`（以及更严格的解析版本 `leftScanlineIntersections`，L759-969）：
- 先用 `getBBox().contains(p)` 快速拒绝。
- 从测试点 $p = (p_x, p_y)$ 向左发射水平射线 $y = p_y, x \le p_x$，直接对每条边的每个 `TThickQuadratic` chunk 求解解析二次方程：
  $$\alpha t^2 + 2(y_1 - y_0)t + (y_0 - p_y) = 0, \qquad \alpha = y_0 - 2y_1 + y_2$$
  - 若 $|\alpha| > 10^{-10}$，判别式 $\Delta = y_1^2 - y_0 y_2 + p_y \alpha$；若 $\Delta \ge 0$，求得两实根 $t_{a,b} = \frac{y_0 - y_1 \pm \sqrt{\Delta}}{\alpha}$，检验根是否在边参数区间 $[t_0, t_1)$ 内且 $x(t) \le p_x$。
  - 若 $|\alpha| \le 10^{-10}$，曲线退化为线性段，直接解 $t = (p_y - y_0)/(y_2 - y_0)$。
  - **顶点尖点（Cusp）消歧**：`findSides()` 返回交点落在端点 $t_1$ 时曲线的垂直单侧方向 `side`（$+1$ 或 $-1$），传递给下一段；若下一段在起点 $t_0$ 再次与射线相交且方向相反（形成尖点/极值点），则忽略该次交点，保证奇偶计数严格正确。
  - **隐式闭合段补偿**：循环步长为 `m_edge.size() * 2`，奇数步自动检查相邻两条边端点 $p_0 = e_k(w_1)$ 与 $p_1 = e_{k+1}(w_0)$ 之间的微小间隙（$> 10^{-2}$ 时构造直线段参与射线求交）。
- `leftScanlineIntersections()`（L759-969）进一步使用 `tcg::poly_ops::solve_1` / `solve_2` 精确分析单调区间 `areInYRange()` 与极值点，支持水平/垂直双向扫描线计数，供 `TRegion::scanlineIntersectionsBefore()` 调用。

#### 2. 区域包含关系与包含树构建（`addRegion` / `addSubregion`）
- **区域包含判定 `TRegion::Imp::contains(const TRegion::Imp &r)`**（`tregion.cpp:990-1015`）：
  1. 包围盒包含：`getBBox().contains(r.getBBox())`；
  2. **无共享边**：遍历两区域所有 `TEdge`，若存在 `*r.m_edge[i] == *m_edge[j]`（即相邻接的面），直接返回 `false`；
  3. **单点抽样**：由于两区域无共享边且平面图已彻底切分，只要取 $r$ 首条边的中点 $m = e_0((w_0 + w_1)/2)$ 测试 `contains(m)` 即可充要判定包含关系。
- **包含树增量插入**：
  - `TVectorImage::Imp::addRegion(region, bboxes)`（`tcomputeregions.cpp:3441-3484`）维护顶层区域数组 `m_regions` 及其并行包围盒缓存 `bboxes`（避免频繁虚函数/指针跳转）。
  - 仅在同组（`getGroupId` 相同）且包围盒存在包含关系时触发 `contains()` 测试：
    - 若新 `region` 包含已有顶层区域 `r`，则将 `r` 以及后续所有被 `region` 包含的顶层区域全部吸纳为 `region` 的子区域（`region->addSubregion(r)`），并将 `region` 置为新的顶层节点；
    - 若已有顶层区域 `r` 包含新 `region`，则递归调用 `r->addSubregion(region)`（`tregion.cpp:1291-1317`），在 `m_includedRegionArray` 中继续按相同逻辑下沉或重组，最终形成严格的树状层次。

---

## 4. 矢量缺口自动闭合（Vector Autoclose）

手绘矢量动画中，线条端点经常存在肉眼不可见或极小的未闭合缝隙。OpenToonz 的自动闭合引擎在**完全不修改原始用户 `TStroke` 控制点**的前提下，通过向平面图动态注入**临时虚拟闭合段（Autoclose Segments）**实现无缝填色。

### 4.1 容差体系与包围盒扩张

- 默认自动闭合系数定义于 `toonz/sources/include/tvectorimage.h:47`：`const double c_newAutocloseTolerance = 1.15;`（存入 `TVectorImage::Imp::m_autocloseTolerance`；若 $< 0$ 表示矢量化图像模式 `isVectorized`）。
- 在 `findIntersections()`（`tcomputeregions.cpp:2690-2716`）中，对每对同组笔画 $(s_1, s_2)$ 扩张包围盒进行粗筛：
  $$\text{enlarge}_k = (\text{m\_autocloseTolerance} + 0.7) \cdot \max(\text{maxThickness}(s_k),\; 2.5)$$
- 若扩张后的包围盒重叠，则多线程并行调用 `getClosingSegments()`（L2172-2246），综合执行**三种几何缝合策略**。

### 4.2 三种缺口缝合算法

#### 1. 线对线曲率自动闭合（`TL2LAutocloser`）
实现于 `toonz/sources/common/tvectorimage/tl2lautocloser.cpp`（与 `tl2lautocloser.h`），用于自动闭合两条（或同一条）弯曲笔画之间相向弯曲形成的“瓶颈”缺口：
1. **等弧长采样与曲率计算**（`StrokePointSet`，L104-118；`getCurvature`，L55-74）：
   - 按全局步长 `VectorCloseValue`（默认 `5.0`，L16）沿笔画等弧长采样点集 `StrokePoint`，并计算每个采样点的离散曲率矢量：
     $$\vec{\kappa}(w) = \frac{d_x \ddot{d}_y - d_y \ddot{d}_x}{(d_x^2 + d_y^2)^{3/2}} \cdot \text{normalize}(\text{rotate90}(\vec{d}))$$
     记单位曲率方向为 $\hat{\kappa} = \text{crvdir}$。
2. **相交距离场（`StrokesIntersection`，L122-227）**：
   - 计算两笔画所有真实交点的弧长位置，对每个采样点预计算到最近真实交点的弧长距离 `m_ida[i]` / `m_idb[j]`（自闭环笔画通过 `wrap()` 做周期延拓）。
3. **均匀网格邻域搜索与几何过滤**（`PointGrid`，L232-304；`TL2LAutocloser::Imp::search`，L403-544）：
   - 最大搜索距离平方由调用方设为 `maxDist2 = (facMax + 0.7) * (maxThick1 + maxThick2)^2`（`tcomputeregions.cpp:2181`）。
   - 对 `psa` 的每个采样点 $i$，查询 `PointGrid` 中距离在半径内的候选点 $j$，令单位连线向量 $\hat{\delta} = (P_j - P_i) / \|P_j - P_i\|$，必须同时满足：
     - **距离范围**：$10^{-6} < \|P_j - P_i\|^2 \le \text{maxDist}^2$；
     - **相向凹性（Opposite Concavity）约束**（L455-456，核心判据，`cs = 0.005`）：
       $$\hat{\kappa}_i \cdot \hat{\delta} \le -0.005 \quad \text{且} \quad \hat{\kappa}_j \cdot \hat{\delta} \ge +0.005$$
       即两条曲线的法向曲率必须彼此背离连线方向（形成相对凸起的颈部/开口），避免在平行线或同向弯曲处误连；
     - **同笔画防自短接**：若 `sameStroke`，要求弧长差 $|s_i - s_j| \ge 1.5 \cdot \|P_j - P_i\|$；
     - **远离真实交点**：到最近交点的弧长距离必须大于缺口距离（`m_ida[i] >= dist` 且 `m_idb[j] >= dist`），避免在已有交点附近冗余缝合。
4. **局部最短桥归并**（L486-532）：将连续相邻的匹配点对按弧长距离聚类，每簇仅保留欧氏距离 `dist2` 最小的最佳闭合段，并在 `getClosingSegments()` 中用局部粗细和 $(r_0 + r_1)^2$ 做二次距离校验。

#### 2. 端点-端点缝合（P2P，`isCloseEnoughP2P`）
位于 `tcomputeregions.cpp:1762-1814`，检测非自闭环笔画的 4 组端点对 $(0,1), (0,0), (1,0), (1,1)$：
- 若某端点粗细为 0（如中心线/零粗细辅助线），借用另一端点的粗细；
- 闭合距离平方阈值：
  $$d_{\max}^2 = \text{facMax} \cdot (r_0 + r_1)^2$$
  若双端均无粗细（$d_{\max}^2 < 10^{-7}$），退化为 $\text{facMax} \cdot \min(2.5,\; L_1^2/4,\; L_2^2/4)$。
- 若为同一条笔画自闭合，额外要求包围盒尺寸 $\ge 2 \times 2$，避免极小噪点产生垃圾区域。

#### 3. 端点-线段缝合（P2L，`isCloseEnoughP2L`）
位于 `tcomputeregions.cpp:1919-2003`，仅在对应端点未触发 P2P 缝合时执行：
- 对端点 $p_0 = s_1(w_1)$ 调用 `s2->getNearestChunk(p0, t, index, dist2)` 寻找目标笔画上的最近投影点。
- **自闭合防近端吸附**：若 $s_1 == s_2$，先调用 `getCurlW()`（L1834-1872）沿笔画寻找同时经历 $x$ 与 $y$ 局部极值（即形成卷曲回环）的切分参数 $w_{\text{curl}}$，仅在切分后的远端部分上搜索最近点。
- 距离平方阈值为 $(\text{facMax} + 0.7) \cdot (r_0 + r_1)^2$（比 P2P 多出 `+0.7` 的宽容量）。

### 4.3 虚拟闭合段的平面图注入与非破坏性隔离

所有闭合段通过 `addAutocloseIntersection()`（`tcomputeregions.cpp:1686-1757`）注入平面图：
1. **重复连接防抖**：
   - 检查 `m_intList`（超过 16 次查询后自动启用 `m_intersectionsOnStroke` 哈希索引）中是否已有同一笔画对在相近参数（容差 `0.1`）处的交点；
   - 通过 `SegmentGrid`（`cellSize = 0.04`，L317-360）检查是否已存在端点在 `1e-2` 内的相同单段闭合线。
   - 若两端点坐标完全相等（`v[0] == v[1]`，说明数值求交漏掉了端点相交），直接补加真实交点而不生成虚拟段。
2. **负索引隔离机制**：
   - 构造一条仅含两控制点的直线 `TStroke(v)`，临时追加到 `m_strokes` 尾部（索引 $\ge \text{strokeSize}$）。
   - 在 `makeIntersection()`（L1596）与 `addBranch()`（L2344）中，凡索引 $\ge \text{strokeSize}$ 的虚拟闭合段，其 `TEdge::m_index` 被编码为**唯一负整数**：
     $$\text{m\_index} = -(\text{idx} + \text{maxAutocloseId} \times 100000)$$
     并将其 `VIStroke*` 所有权存入 `IntersectionData::m_autocloseMap[m_index]`。
   - `findIntersections()` 随后多核并行计算虚拟闭合段之间（段-段）以及虚拟闭合段与真实笔画之间（段-曲线）的二次求交（L2731-2761）。
3. **原始矢量零污染**：
   - 在 `computeRegions()` 末尾（L3366-3368），引擎直接将 `m_strokes` 中 `strokeSize` 之后的临时虚拟笔画全部 `erase`！因此对外暴露的 `getStrokeCount()` / `getStroke()` 完全看不到虚拟闭合段。
   - 而在 `TRegion` 中，虚拟闭合段作为 `m_index < 0` 的 `TEdge` 保留在 `m_edge` 列表里；渲染时 `computeOutline()`（`tregionprop.cpp:46`）直接跳过 `edge.m_index < 0` 的边，由多边形顶点序列的天然首尾相连（以及 GLU Tessellator 的闭环特性）自动拉直封口，**既实现无缝填色，又绝不将其作为可见笔画描边**。

---

## 5. 增量更新、样式保持与 OpenGL 区域三角化渲染

### 5.1 增量编辑与样式继承启发式（`notifyChangedStrokes` & `transferColors`）

当用户在画布上绘制、变形、移动或删除部分笔画时，OpenToonz 尽量复用未改动笔画的既有交点，并通过精细的边参数重叠启发式保留原有填色。

```mermaid
flowchart LR
    A["用户编辑笔画集合 strokeIndexArray"] --> B{"是否整组刚体变换? areWholeGroups()"}
    B -- "是" --> C["跳过求交! 仅 invalidateRegionPropAndBBox()"]
    B -- "否" --> D["深拷贝受影响笔画的旧边列表 oldEdgeListArray"]
    D --> E["eraseIntersections(strokeIndexArray) 摘除旧交点与关联负索引 autoclose"]
    E --> F["标记受影响笔画 m_isNewForFill = true"]
    F --> G["computeRegions(): 仅对含新笔画的对求交 + 重建 TRegion 树"]
    G --> H["阶段1: 对被新笔画切穿的旧笔画执行 transferColors(..., overwrite=true)"]
    H --> I["阶段2: 对被编辑笔画执行 transferColors(oldEdgeList, newEdgeList, isStrokeChanged=true)"]
```

1. **整组变换快速路径**（`tvectorimage.cpp:1179-1184`）：若 `oldStrokeArray.empty()` 且 `areWholeGroups(strokeIndexArray)` 为真（整个分组一起平移/旋转/缩放而未变形），拓扑结构完全不变，直接调用 `invalidateRegionPropAndBBox()` 刷新包围盒和渲染缓存，**零求交开销**。
2. **增量交点摘除**（`eraseIntersections()`，`tcomputeregions.cpp:862-907`）：
   - 先建立 `strokeIndex -> vector<Intersection*>` 倒排索引，仅遍历与被改笔画相关的交点，调用 `eraseBranchesOn()` 删除其半边；
   - 若某交点上移除了真实笔画，顺带收集从该交点端点出发的所有负索引 `autocloseStrokes`，级联从图和 `m_autocloseMap` 中清除。
   - 随后将受影响笔画标记 `m_isNewForFill = true`；`findIntersections()` 中的 `forEachNewPair` 仅对至少含一条新笔画的对执行求交，未变动笔画之间的旧交点（及其 `TEdge::m_styleId`）全部保留在 `m_intList` 中！
3. **两阶段样式继承启发式 `transferColors()`**（`toonz/sources/common/tvectorimage/tvectorimage.cpp:993-1129`）：
   - **触发时机 1（旧笔画被新笔画切分）**：在 `findIntersections()`（L2674-2683）中，若一条旧笔画（`!m_isNewForFill`）因新笔画穿过而产生了新交点，其原有的 `m_edgeList` 会被备份到 `m_intersectedStrokeArray`；`computeRegions()` 完成后（L3347-3360）立即调用 `transferColors(..., isStrokeChanged=false, overwriteColor=true)`，将原区域的 `styleId` 继承给被分割后的新子区域。
   - **触发时机 2（笔画本身被变形/反转/插入）**：`notifyChangedStrokes()`（L1217-1222）和 `insertStrokeAt()`（`tcomputeregions.cpp:3651`）调用 `transferColors(oldEdgeList, newEdgeList, isStrokeChanged=true, areFlipped, ...)`。
   - **核心匹配算法**：
     - **同向匹配**：每条 `TEdge` 的方向（$w_0 < w_1$ 还是 $w_0 > w_1$）代表区域位于笔画的左侧还是右侧（若笔画被翻转 `isFlipped`，则方向取反）。旧边只能将颜色传递给**同侧**的新边。
     - **归一化区间重叠度最大化**：
       - 若笔画未变形（`!isStrokeChanged`），直接用参数区间 $[w_{\min}, w_{\max}]$ 作为范围；
       - 若笔画已变形（`isStrokeChanged`），将起止点映射为**归一化弧长比例区间** $[L(w_{\min})/L_{\text{tot}}, \; L(w_{\max})/L_{\text{tot}}]$，从而对局部拉伸、重采样保持高度鲁棒！
     - 计算新边区间 $[l_0, l_1]$ 与同向旧边区间 $[e_0, e_1]$ 的重叠量：
       $$\Delta = \min(l_1, e_1) - \max(l_0, e_0)$$
       取满足 $\Delta > 0.005$ 且重叠量最大的旧边样式 `newStyle`，写入新边所属整个区域 `(*it)->m_r->setStyle(newStyle)`。
     - **性能优化**：当 `oldCount > 16` 时，对同向旧边按区间起点排序并构建前缀最大终点数组 `m_maxEnds`（类似区间树），通过 `std::lower_bound` 实现对数级剪枝查询。

### 5.2 OpenGL 区域离散化、GLU 三角化与渲染管线

#### 1. 区域遍历与材质绑定（`tglregions.cpp`）
渲染入口为 `tglDraw(const TVectorRenderData &rd, const TVectorImage *vim, ...)`（`toonz/sources/common/tvrender/tglregions.cpp:693-713`）：
- `doDraw()` 按笔画分组（`TGroupId`）顺序绘制：对每个分组，**先绘制该组的所有区域（`tglDoDraw(rdRegions, region)`），再绘制该组的所有笔画**，保证描边自然覆盖在填色之上。
- `tglDraw(rd, TRegion *r, pushAttribs)`（L255-406）：
  - 根据 `r->getStyle()` 从 `rd.m_palette` 获取 `TColorStyleP`（若开启 Paint Check 或 Transparency Check 则临时替换为纯色样式）。
  - 懒加载/复用区域渲染代理 `TRegionProp`：若 `r->getProp()` 为空或样式指针变更，调用 `style->makeRegionProp(r)` 创建（对于实色/渐变/纹理等轮廓类样式，返回 `OutlineRegionProp`）。
  - 若开启 `rd.m_alphaChannel`，分两遍绘制以正确合成透明通道：第一遍 `glColorMask(R, G, B, FALSE)` + `GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA` 绘色；第二遍 `glColorMask(FALSE, FALSE, FALSE, A)` + `GL_ONE, GL_ONE_MINUS_SRC_ALPHA` 绘 Alpha。
  - 绘制完父区域后，**深度优先递归绘制所有子区域** `r->getSubregion(i)`（L403-404）。

#### 2. 自适应曲线离散化（`OutlineRegionProp` & `stroke2polyline`）
`OutlineRegionProp::draw()`（`toonz/sources/common/tvrender/tregionprop.cpp:151-178`）首先做视锥包围盒裁剪，然后根据当前屏幕像素尺寸 `pixelSize = sqrt(tglGetPixelSize2())` 检查缓存是否失效（缩放变化 $> 10^{-5}$、几何标记 `m_regionChanged` 或样式版本号变化）。若失效则调用 `computeRegionOutline()`（L121-141）：
- 对父区域本身调用 `computeOutline()` 生成外轮廓 `m_outline.m_exterior`；
- 对其**直接子区域**（`getSubregion(i)`，即一层孔洞）分别调用 `computeOutline()` 生成内孔洞轮廓集合 `m_outline.m_interior`。
- **跳过虚拟闭合边与零粗细对称离散化**（`computeOutline()`，L33-107）：
  - 仅处理 `edge.m_index >= 0 && edge.m_s` 的真实笔画边，自动闭合边（`m_index < 0`）直接跳过，由相邻真实边的端点在多边形中直线连接。
  - 若边为零粗细（`getAverageThickness() == 0.0`）且为反向（`w0 > w1`），强制按正向 `[w1, w0]` 离散化后再逆序拷贝顶点，确保相邻两个共享同一条零粗细边的区域采样出**完全一致的顶点坐标**，彻底消除无缝拼接处的亚像素裂缝！
- **曲率自适应步长公式**（`computeStep()`，`toonz/sources/common/tgeometry/tcurveutil.cpp:484-501`；被 `drawutil.cpp:82` 的 `stroke2polyline()` 调用）：
  对于二次贝塞尔段 $Q(t)$，二阶导数（加速度）为常量 $2A = 2(P_0 - 2P_1 + P_2)$。为使弦高误差不超过 $0.5 \cdot \text{pixelSize}$，利用抛物线弓高公式 $e = \frac{h^2}{8} \|Q''\| = \frac{h^2}{4}\|A\| \le \frac{1}{2}\text{pixelSize}$，导出最优参数步长：
  $$h = \sqrt{\frac{2 \cdot \text{pixelSize}}{\|P_0 - 2P_1 + P_2\|}}$$

#### 3. GLU 带孔洞多边形三角化与抗锯齿（`TglTessellator`）
以最常用的 `TSolidColorStyle::drawRegion()`（`tsimplecolorstyles.cpp:645-649`）为例，直接委托给 `TglTessellator::tessellate()`（`toonz/sources/common/tvrender/ttessellator.cpp:250-322`）：
- **绕数规则与孔洞反转**（`doTessellate()`，L187-246）：
  - 绑定回调 `GLU_TESS_BEGIN -> glBegin`、`GLU_TESS_END -> glEnd`、`GLU_TESS_VERTEX -> glVertex3dv`（纹理样式为 `tessellateTexture`，按 `u = 0.01x, v = 0.01y` 生成 UV）、`GLU_TESS_COMBINE -> myCombine`（在自交新顶点处分配 `GLdouble[3]` 并由全局互斥锁 `CombineDataGuard` 保护，结束时统一释放）。
  - 设置绕数规则为 `GLU_TESS_WINDING_POSITIVE`（GLU 1.2+）。
  - **外轮廓** `m_exterior` 按正向遍历（`begin() -> end()`）提交 `gluTessVertex`；
  - **内孔洞** `m_interior` 按**逆向遍历（`rbegin() -> rend()`）**提交 `gluTessVertex`！由于子区域本身也是顺时针提取的，将其逆序提交后变为逆时针，从而在 `GLU_TESS_WINDING_POSITIVE` 规则下与外轮廓的绕数相互抵消（$+1 + (-1) = 0$），精准镂空出所有孔洞！
- **边缘抗锯齿补描**（L271-321）：
  三角化填充完毕后，若 `antiAliasing && outline.m_doAntialiasing` 为真，则开启 `tglEnableLineSmooth()`，分别对外轮廓和内孔洞再绘制一遍 `GL_LINE_LOOP`，平滑多边形锯齿边缘。

---

## 6. 精确源码映射表

| 类别 | 核心符号 / 常量 | 作用与关键参数/数值 | 源码相对路径与行号 |
| :--- | :--- | :--- | :--- |
| **宏与常量** | `REGION_COMPUTING_PRECISION` | 控制点坐标量化网格精度 `128.0`（$1/128$） | `toonz/sources/include/tvectorimage.h:45` |
| **宏与常量** | `c_newAutocloseTolerance` | 默认矢量自动闭合容差系数 `1.15` | `toonz/sources/include/tvectorimage.h:47` |
| **宏与常量** | `MinParallelWork` | 启用多核并行的最小二次段对工作量阈值 `20000` | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:41` |
| **宏与常量** | `VectorCloseValue` | `TL2LAutocloser` 等弧长采样步长（默认 `5.0`） | `toonz/sources/common/tvectorimage/tl2lautocloser.cpp:16` |
| **核心数据结构** | `TVectorImage::Imp` | 持有 `m_strokes`、`m_intersectionData`、`m_regions`、`m_autocloseTolerance` | `toonz/sources/common/tvectorimage/tvectorimageP.h:126-265` |
| **核心数据结构** | `VIStroke` | 包装 `TStroke*`、`m_isNewForFill`、`m_edgeList`、`m_groupId` | `toonz/sources/common/tvectorimage/tvectorimageP.h:61-95` |
| **核心数据结构** | `IntersectionData` / `Intersection` / `IntersectedStroke` | 平面图顶点链表、极角序半边星、`m_autocloseMap`、空间网格索引 | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:210-445` |
| **核心数据结构** | `IntersectionGrid` / `SegmentGrid` | 交点哈希网格（`cellSize = 4 * TConsts::epsilon`）与闭合段网格（`0.04`） | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:259-360` |
| **核心数据结构** | `TEdge` / `TRegion` / `TRegion::Imp` | 原子边（`m_w0, m_w1, m_index, m_styleId`）与带孔洞区域（`m_includedRegionArray`） | `toonz/sources/include/tregion.h:67-260`, `toonz/sources/common/tvectorimage/tregion.cpp:43-116` |
| **曲线求交** | `intersect(TQuadratic, TQuadratic)` | 二次贝塞尔结式消元转一元四次方程求解（端点钳位 `1e-6`） | `toonz/sources/common/tgeometry/tcurveutil.cpp:170-285` |
| **曲线求交** | `intersect(TStroke*, TStroke*)` | 两级包围盒剪枝、自交 $j=i+2$ 跳过、chunk 边界 `1e-8` 去重 | `toonz/sources/common/tvectorimage/tstroke.cpp:2666-2789` |
| **建图与剪枝** | `TVectorImage::Imp::findIntersections()` | 坐标量化、并行求交、自动闭合注入、虚拟段二次求交 | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:2575-2765` |
| **建图与剪枝** | `makeIntersection()` / `addBranch()` / `getNearAngle()` | 交点分支顺时针极角排序与相切弧长前探消歧（`1e-9`/`1e-8`） | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:1469-1666`, `2330-2425` |
| **建图与剪枝** | `findNearestIntersection()` / `eraseDeadIntersections()` / `markDeadIntersections()` | 原子边首尾链接、伪交点合并与悬挂边递归剪枝 | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:774-821`, `1278-1409` |
| **面提取与包含树** | `findRegion()` / `TRegionClockWiseFormula` / `isValidArea()` | 半边环追踪与有向面积过滤（`m_quasiArea > 0.1` 剔除外无穷面） | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:2818-2866`, `3038-3128` |
| **面提取与包含树** | `TRegion::Imp::contains()` / `leftScanlineIntersections()` | 二次贝塞尔精确扫描线射线法点包含与尖点消歧 | `toonz/sources/common/tvectorimage/tregion.cpp:685-969`, `990-1015` |
| **面提取与包含树** | `TVectorImage::Imp::addRegion()` / `TRegion::Imp::addSubregion()` | 孔洞包含树（`m_includedRegionArray`）增量插入与子树重组 | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:3441-3484`, `tregion.cpp:1291-1317` |
| **自动闭合** | `TL2LAutocloser::Imp::search()` | 曲率驱动的线对线相向凹性闭合（`cs = 0.005`, `PointGrid`） | `toonz/sources/common/tvectorimage/tl2lautocloser.cpp:403-544` |
| **自动闭合** | `isCloseEnoughP2P()` / `isCloseEnoughP2L()` / `addAutocloseIntersection()` | 端点-端点、端点-线段闭合与负索引虚拟段注入 | `toonz/sources/common/tvectorimage/tcomputeregions.cpp:1686-2003`, `2172-2246` |
| **增量与样式继承** | `TVectorImage::Imp::notifyChangedStrokes()` / `eraseIntersections()` | 整组变换零求交优化、增量摘除旧交点与局部重算 | `toonz/sources/common/tvectorimage/tvectorimage.cpp:1164-1228`, `tcomputeregions.cpp:862-907` |
| **增量与样式继承** | `transferColors()` | 同侧边归一化弧长重叠度最大化样式继承（阈值 `deltaMax = 0.005`） | `toonz/sources/common/tvectorimage/tvectorimage.cpp:993-1129` |
| **离散化与渲染** | `computeStep()` / `stroke2polyline()` | 曲率自适应步长 $h = \sqrt{2\cdot\text{pixelSize}/\|A\|}$ 与折线离散化 | `toonz/sources/common/tgeometry/tcurveutil.cpp:484-501`, `tvectorimage/drawutil.cpp:82-151` |
| **离散化与渲染** | `tglDraw()` / `OutlineRegionProp::computeRegionOutline()` | 分组渲染、跳过负索引虚拟边、零粗细对称离散化与子区域递归 | `toonz/sources/common/tvrender/tglregions.cpp:255-406`, `tregionprop.cpp:33-178` |
| **离散化与渲染** | `TglTessellator::doTessellate()` / `tessellate()` | GLU `GLU_TESS_WINDING_POSITIVE` 外正内逆三角化与 `GL_LINE_LOOP` 抗锯齿 | `toonz/sources/common/tvrender/ttessellator.cpp:187-322` |
