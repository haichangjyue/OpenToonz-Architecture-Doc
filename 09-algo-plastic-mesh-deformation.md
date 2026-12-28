# OpenToonz Plastic 骨骼与三角网格实时变形数学原理

OpenToonz 的 **Plastic** 工具（塑料变形系统）是一套面向 2D 动画的实时网格绑定与变形引擎，核心实现位于 `toonz/sources/tnzext/` 与 `toonz/sources/include/ext/`。它将任意 2D 光栅图像自动剖分为三角网格（`TTextureMesh`），通过层级骨骼树（`PlasticSkeleton`）驱动控制点手柄（`PlasticHandle`），并采用 **Igarashi 等人 2005 年提出的两阶段 ARAP（As-Rigid-As-Possible）算法**的工程改进版，结合 **拉格朗日乘子（Lagrange Multipliers）重心约束** 与 **SuperLU 稀疏矩阵预分解**，在普通 CPU 上实现 60fps 级别的实时网格变形，同时支持基于测地距离插值的**层叠顺序（SO, Stacking Order）自遮挡渲染**与**超大纹理虚拟化切片**。

---

## 1. Plastic 系统架构与数据流

### 1.1 核心模块与分层职责

Plastic 系统在架构上清晰地划分为五个层次，自底向上解耦了几何剖分、骨骼运动学、数值求解、多级缓存与 OpenGL 渲染：

1. **网格几何与自动剖分层（Mesh Representation & Building）**：
   - `RigidPoint` / `TTextureVertex` / `TTextureMesh` / `TMeshImage`（`toonz/sources/include/tmeshimage.h`）：存储三角网格的 VEF（Vertex-Edge-Face）半边/邻接拓扑结构，每个顶点携带二维坐标 `(x, y)` 与刚度值 `rigidity`（默认 `1.0`）。
   - `buildMesh()`（`toonz/sources/tnzext/meshbuilder.cpp`）：从光栅图像提取外扩边界轮廓、通过 GLU 剖分并经五阶段边翻转/分裂/坍缩优化生成紧凑三角网格。
2. **骨骼树与极坐标运动学层（Skeleton & Kinematics）**：
   - `PlasticSkeleton` / `PlasticSkeletonVertex`（`toonz/sources/include/ext/plasticskeleton.h`、`toonz/sources/tnzext/plasticskeleton.cpp`）：以 `tcg::Mesh<PlasticSkeletonVertex, tcg::Edge, tcg::FaceN<3>>` 存储树状骨骼（节点含 `m_parent`、`m_minAngle`、`m_maxAngle`、`m_interpolate`）。
   - `PlasticSkeletonDeformation`（别名 `SkD`）与 `PlasticSkeletonVertexDeformation`（别名 `SkVD`）（`toonz/sources/include/ext/plasticskeletondeformation.h`、`toonz/sources/tnzext/plasticskeletondeformation.cpp`）：管理多套骨骼（`boost::bimap<int, PlasticSkeletonP>`）及按顶点名索引的三个可动画通道 `SkVD::ANGLE`、`SkVD::DISTANCE`、`SkVD::SO`。
3. **控制手柄与测地插值层（Handles & Geodesic Interpolation）**：
   - `PlasticHandle`（`toonz/sources/include/ext/plastichandle.h`）：从骨骼顶点转换而来的变形控制点（包含静止位置 `m_pos`、插值标志 `m_interpolate` 及局部层叠值 `m_so`）。
   - `buildDistances()` / `buildSO()`（`toonz/sources/tnzext/plastichandle.cpp`）：基于 Boost Graph Library（BGL）在网格图上做优先队列 BFS 近似测地距离，并按指数核插值全网格顶点的 SO 值。
4. **ARAP 数值求解与多级缓存层（Deformer & Storage）**：
   - `PlasticDeformer`（`toonz/sources/include/ext/plasticdeformer.h`、`toonz/sources/tnzext/plasticdeformer.cpp`）：实现 `initialize()` → `compile()` → `deform()` 三阶段求解管线，底层通过 `tlin` 封装（`toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp`）调用 SuperLU 完成稀疏 LU 分解与回代。
   - `PlasticDeformerStorage` / `PlasticDeformerDataGroup` / `PlasticDeformerData`（`toonz/sources/include/ext/plasticdeformerstorage.h`、`toonz/sources/tnzext/plasticdeformerstorage.cpp`）：以 `(TMeshImage*, PlasticSkeletonDeformation*, skeletonId)` 为复合键的线程安全全局缓存池，隔离昂贵的矩阵预分解与高频帧更新。
5. **纹理切片虚拟化与 OpenGL 渲染层（Texturing & Rendering）**：
   - `TTexturesStorage`（`toonz/sources/tnzext/ttexturesstorage.cpp`）与 `MeshTexturizer`（`toonz/sources/tnzext/meshtexturizer.cpp`）：管理 500MB `QCache` 与按 `GL_MAX_TEXTURE_SIZE`（上限 2048）递归二分的带透明边距纹理瓦片。
   - `tglDraw()`（`toonz/sources/tnzext/meshutils.cpp`）：按 `m_sortedFaces` 从低到高（Painter's Algorithm）逐三角形映射 UV 并分 RGB/Alpha 双 Pass 绘制变形结果。

### 1.2 系统架构图

```mermaid
flowchart TD
    A["输入光栅图像 TRasterP"] --> B["buildMesh() (meshbuilder.cpp)"]
    B --> C["TMeshImage / TTextureMesh (VEF 拓扑 + rigidity)"]

    D["PlasticSkeleton (Rest Pose 骨骼树)"] --> E["PlasticSkeletonDeformation (SkD / SkVD)"]
    E -->|"ANGLE / DISTANCE 极坐标前向运动学"| F["storeDeformedSkeleton() -> m_dstHandles"]
    D -->|"verticesToHandles()"| G["std::vector&lt;PlasticHandle&gt; (m_handles)"]
    E -->|"SkVD::SO"| H["buildSO() (plastichandle.cpp)"]

    C --> I["PlasticDeformerStorage::process()"]
    G --> I
    F --> I
    H --> I

    subgraph Cache["PlasticDeformerDataGroup (多级缓存)"]
        I --> J["processHandles()"]
        J --> K["processSO() -> m_so & m_sortedFaces"]
        K --> L["processMesh()"]
        L --> M["PlasticDeformer::initialize() & compile() (SuperLU dgstrf)"]
        L --> N["PlasticDeformer::deform() (SuperLU dgstrs)"]
    end

    A --> O["TTexturesStorage::loadTexture()"]
    O --> P["MeshTexturizer (Tile 切分 + 透明边距)"]

    N -->|"m_output (变形后顶点坐标)"| Q["tglDraw() (meshutils.cpp)"]
    K -->|"m_sortedFaces (SO 排序面表)"| Q
    P -->|"DrawableTextureData (Tile 纹理与几何)"| Q
    Q --> R["OpenGL 帧缓冲 (RGB/Alpha 分离混合 + 边界抗锯齿)"]
```

### 1.3 实时拖拽与帧更新时序图

```mermaid
sequenceDiagram
    participant UI as "PlasticTool / 时间轴播放"
    participant SkD as "PlasticSkeletonDeformation"
    participant Storage as "PlasticDeformerStorage"
    participant Deformer as "PlasticDeformer (SuperLU)"
    participant Render as "tglDraw() / TTexturesStorage"

    Note over UI,Render: 场景 A：拖拽骨骼关节点 (仅目标姿态变化，拓扑不变)
    UI->>SkD: updatePosition() / updateAngle() 更新 ANGLE, DISTANCE
    SkD->>SkD: Imp::onChange() 触发参数变更回调
    SkD->>Storage: invalidateDeformation(this, NONE) (仅置 m_outputFrame = max，保留 m_compiled)
    UI->>Render: 请求重绘当前帧 frame
    Render->>Storage: process(frame, meshImage, skd, skelId, affine, ALL)
    Storage->>Storage: m_outputFrame != frame => 清零 m_upToDate，保留 m_compiled
    Storage->>SkD: storeDeformedSkeleton(skelId, frame, deformedSkel)
    Storage->>Storage: processSO(): 若手柄 SO 未变则跳过重排
    Storage->>Deformer: 跳过 initialize/compile，直接调用 deform(m_dstHandles, m_output)
    Deformer->>Deformer: Step1 dgstrs -> Step2 逐面 4x4 dgstrs+归一化 -> Step3 X/Y 双 dgstrs
    Deformer-->>Storage: 写入 m_output (2 * vCount doubles)
    Storage-->>Render: 返回 PlasticDeformerDataGroup*
    Render->>Render: 按 m_sortedFaces 遍历面 + Tile 视锥剔除 + RGB/Alpha 双 Pass 绘制

    Note over UI,Render: 场景 B：增删骨骼顶点或修改刚度 (拓扑/权重变更)
    UI->>Storage: invalidateSkeleton(..., ALL) 或 invalidateMeshImage(..., MESH)
    Storage->>Storage: 清除对应 m_compiled 标志位
    Render->>Storage: process(frame, ...)
    Storage->>Deformer: initialize(mesh) -> compile(handles, faceHints) -> releaseInitializedData()
    Deformer->>Deformer: 重建 CSC 稀疏矩阵并执行 dgstrf 预分解
    Storage->>Deformer: deform(m_dstHandles, m_output)
```

---

## 2. 三角网格自动剖分（Mesh Building）

OpenToonz 的三角网格构建入口为 `buildMesh(const TRasterP &ras, const MeshBuilderOptions &options)`（`toonz/sources/tnzext/meshbuilder.cpp:447-479`）。需要特别指出的是：**OpenToonz 并未引入外部 Triangle 库或直接实现 Bowyer-Watson Delaunay 剖分器，而是采用「模糊外扩二值化 → 像素边界追踪与最短路径简化 → OpenGL GLU 曲面细分（`tcg::gluTriangulate`）→ 五阶段增量网格优化（`tcg::refineMesh`）」的纯自研/GLU 混合管线**。

### 2.1 配置参数结构（`MeshBuilderOptions`）

定义于 `toonz/sources/include/ext/meshbuilder.h:22-31`：
- `m_margin`（`int`）：网格边界相对原始图形轮廓的外扩像素边距。
- `m_targetEdgeLength`（`double`）：期望的目标三角形边长（像素单位）。
- `m_targetMaxVerticesCount`（`int`）：期望的最大顶点数上限（用于防止大图边长过小导致顶点数爆炸）。
- `m_transparentColor`（`TPixel64`）：全彩/灰度图像中被视为透明背景的基准色。

### 2.2 图像二值化与 Margin 外扩（`thresholdRaster`）

在 `meshbuilder.cpp:117-166` 中，`thresholdRaster()` 完成从任意像素格式到 8 位二值掩码（前景 `0` 黑色，背景 `255` 白色）的转换与外扩：
1. **多格式阈值化**：
   - `TRasterCM32`（Toonz Colormap）：`pix->isPurePaint() && !pix->getPaint()` 判为背景 `255`，其余（墨线或已上色区域）判为前景 `0`（`thresholdRasterCM32`, L105-113）。
   - `TRaster32` / `TRaster64`：`pix->m && *pix != transp` 判为前景 `0`，否则为背景 `255`（L75-86）。
   - `TRasterGR8` / `TRasterGR16`：`*pix != transp` 判为前景 `0`，否则为 `255`（L91-101）。
2. **基于模糊核的形态学膨胀（Margin 外扩）**（L159-165）：
   ```cpp
   TRasterGR8P result(ras->getLx(), ras->getLy());
   TRop::blur(result, binaryRas, opts.m_margin, 0, 0);
   thresholdRasterGr(result, result, TPixelGR8::White);
   ```
   原理极为巧妙：原始前景为 `0`、背景为 `255`。经半径为 `opts.m_margin` 的 `TRop::blur()` 模糊后，距离原始前景边界不超过 `m_margin` 像素的区域灰度值均严格小于 `255`；随后再次以 `TPixelGR8::White`（`255`）为透明色执行阈值化，所有非纯白像素全部归为 `0`（前景），从而等价实现半径约 `m_margin` 像素的平滑形态学膨胀，确保变形时图像边缘抗锯齿像素不会因网格裁剪而丢失。

### 2.3 轮廓提取与多边形简化（`extractBorders`）

在 `meshbuilder.cpp:200-346` 中，定义了三级轮廓层次结构：`Polygon`（闭合多边形顶点序列）→ `Family`（一个外轮廓 + 若干内孔洞轮廓）→ `Tribe`（图像中所有独立连通域的集合）：
1. **像素网格拓扑读取**：调用 `TRop::borders::readMeshes(ras, reader)` 扫描二值图，利用 `BordersReader`（继承自 `ImageMeshesReaderT<TPixelGR8>`）将前景面标记为 `fc.imageIndex() = 1`、背景/孔洞标记为 `0`，并将每条像素级折线边界存入 `m_borders`。
2. **最短路径折线简化（`reduceBorder`, L285-298）**：
   对每条像素级 `RasterBorder` 构造循环迭代器 `tcg::cyclic_iterator`，以误差容限 `2.0` 像素创建 `RasterEdgeEvaluator`，调用 `tcg::sequence_ops::minimalPath()` 求解最少顶点的近似多边形，大幅去除锯齿像素点同时保持轮廓拓扑。
3. **递归构建 `Tribe`（`reduceBorders`, L302-334）**：深度遍历连通域嵌套树，每遇到黑色前景面（`fc.imageIndex() != 0`）即创建一个 `Family`，压入其外边界与所有直接子孔洞的内边界，并继续递归处理孔洞内部的孤岛。

### 2.4 面积自适应最小边长控制（`buildMinimumEdgeLength`）

为防止用户输入过小的 `m_targetEdgeLength` 导致顶点数失控，`meshbuilder.cpp:352-391` 根据 `Tribe` 的净面积（外轮廓面积减去所有内孔洞面积）推导最小允许边长：

$$A = \sum_{\text{fam} \in \text{Tribe}} \left( \left|\text{Area}(\text{outer})\right| - \sum_{\text{hole} \in \text{fam}} \left|\text{Area}(\text{hole})\right| \right)$$

源码按正三角形网格的顶点密度关系给出下界公式（L390）：

$$e_{\min} = \sqrt{\frac{A}{\sqrt{1.5} \cdot V_{\max}}}$$

其中 $V_{\max}$ 为 `options.m_targetMaxVerticesCount`（注：代码注释 L386 写为 `A = l^2 * sqrt(3/2) / 2`，实际几何中边长为 $l$ 的正三角形面积为 $\frac{\sqrt{3}}{4}l^2$，源码实现最终取常数 $\sqrt{1.5} \approx 1.2247$ 作为近似密度系数）。随后在 `buildMesh()`（L459）中取：

$$L_{\text{target}} = \max\left(\text{options.m\_targetEdgeLength},\; e_{\min}\right)$$

### 2.5 GLU 三角剖分与五阶段网格优化（`gluTriangulate` & `refineMeshes`）

1. **初始剖分（L462-466）**：调用 `tcg::gluTriangulate(tribe->begin(), tribe->end(), reader)`，借助 OpenGL GLU Tessellator 将每个含孔洞的 `Family` 剖分为初始 `TTextureMesh`。由于 GLU 剖分倾向于产生狭长的纵向条带三角形，必须进行后处理优化。
2. **五阶段增量网格优化（`refineMeshes`, L397-440）**：对每个 `TTextureMesh` 使用 `tcg::TriMeshStuff::DefaultEvaluator<TTextureMesh>` 连续调用五次 `tcg::refineMesh()`：
   - **Pass 1（纯边翻转 / Edge Swaps）**：`collapseValue = 0.0`, `splitValue = +∞`，消除 GLU 生成的狭长钝角三角形（类似局部 Delaunay 翻转）。
   - **Pass 2（联合细化与简化，上限 20000 迭代）**：`collapseValue = 0.6 * L`，`splitValue = 1.4 * L`，使所有边长收敛至 $[0.6L, 1.4L]$ 区间。
   - **Pass 3（纯分裂）**：`collapseValue = 0.0`, `splitValue = 1.4 * L`，彻底消除残余过长边，直至收敛。
   - **Pass 4（纯坍缩）**：`collapseValue = 0.6 * L`, `splitValue = +∞`，彻底消除残余过短边，直至收敛。
   - **Pass 5（最终均匀化，上限 1000 迭代）**：恢复 `collapseValue = 0.6 * L`, `splitValue = 1.4 * L`，执行最终平滑平衡。
3. **紧凑化（L438）**：调用 `mesh->squeeze()` 压缩 `tcg::list` 中的空洞，保证顶点、边、面索引为连续的 $0 \dots N-1$。这同时也是 `PlasticDeformer::Imp::initialize()`（`plasticdeformer.cpp:344-347`）入口处的 `assert` 前置条件。所有顶点的 `RigidPoint::rigidity` 默认初始化为 `1.0`。

---

## 3. 两阶段 ARAP（As-Rigid-As-Possible）变形数学推导

OpenToonz 的网格变形引擎实现在 `toonz/sources/tnzext/plasticdeformer.cpp` 中，源自 Igarashi、Moscovich 与 Hughes 于 SIGGRAPH 2005 发表的经典论文 *As-Rigid-As-Possible Shape Manipulation*。但在工程落地时，OpenToonz 在以下四个关键点上进行了重要扩展与重构：
1. **任意表面控制点（非仅限网格顶点）**：通过三角形重心坐标（Barycentric Coordinates）将手柄位置表达为所在三角形三个顶点的线性组合，并以**拉格朗日乘子（KKT 系统）**施加硬约束，而非原论文中直接将约束顶点消元移项到右端。
2. **代码拆分为三个物理步骤**：将论文中的「两阶段（Step 1: Scale-Free, Step 2: Scale Adjustment）」在代码中拆分为 **Step 1（无缩放相似变形）**、**Step 2（逐三角形刚性拟合与尺度归一化）** 与 **Step 3（拟合三角形拼接求解）**。
3. **旋转方向约定**：局部正交基采用**顺时针 90° 旋转** $R_{90^\circ}^{\text{CW}}$。
4. **逐顶点刚度图（Rigidity）加权**：允许画师在网格上绘制不同刚度区域（如骨骼硬区 vs 衣摆软区），刚度权重直接进入 Step 1 与 Step 3 的能量函数。

### 3.1 预处理：重心坐标约束与局部正交坐标系

#### 1. 控制点手柄的重心线性约束（`buildTriangularCoordinates`, L101-125）
给定静止网格中位于三角形 $f = (v_0, v_1, v_2)$ 内的手柄位置 $p$，调用 `tcg::point_ops::triCoords(p, p_0, p_1, p_2)`（`toonz/sources/include/tcg/point_ops.h:231-241`）求解满足 $p = p_0 + c_1(p_1 - p_0) + c_2(p_2 - p_0)$ 的参数，从而得到重心坐标 $k_0 = 1 - c_1 - c_2,\; k_1 = c_1,\; k_2 = c_2$，存入 `LinearConstraint`（L61-65）：

$$k_0 v_0 + k_1 v_1 + k_2 v_2 = p_{\text{dst}}$$

若某手柄几何位置落在网格外部（`faceIdx < 0`），`compile()` 会直接忽略该手柄，不将其加入 `m_handles` 与 `m_constraints1`（L369-388）。此外，仅当 `handles[h].m_interpolate == true` 时，该约束才会被加入 Step 3 的约束集 `m_constraints3`（L381）。

#### 2. 三角形局部正交坐标系（`ortCoords`, `tcg/point_ops.h:217-225`）
对于静止三角形的任意有序三顶点 $(p_0, p_1, p_2)$，定义边向量 $v_{01} = p_1 - p_0$，以及将其**顺时针旋转 90°** 的正交向量：

$$v_{01}^{\perp} = R_{90^\circ}^{\text{CW}} v_{01} = \begin{pmatrix} 0 & 1 \\ -1 & 0 \end{pmatrix} \begin{pmatrix} p_{1x} - p_{0x} \\ p_{1y} - p_{0y} \end{pmatrix} = \begin{pmatrix} p_{1y} - p_{0y} \\ p_{0x} - p_{1x} \end{pmatrix}$$

`tcg::point_ops::ortCoords(p_2, p_0, p_1)` 计算 $p_2$ 在局部正交基 $(v_{01}, v_{01}^{\perp})$ 下的坐标 $(p_x, p_y)$：

$$p_x = \frac{(p_1 - p_0) \cdot (p_2 - p_0)}{\|p_1 - p_0\|^2}, \qquad p_y = \frac{(p_{1y} - p_{0y})(p_{2x} - p_{0x}) - (p_{1x} - p_{0x})(p_{2y} - p_{0y})}{\|p_1 - p_0\|^2}$$

使得在静止状态下恒有精确重建关系：

$$p_2 = p_0 + p_x (p_1 - p_0) + p_y R_{90^\circ}^{\text{CW}} (p_1 - p_0)$$

由于该表达式仅依赖于夹角与边长比，它在**任意二维相似变换（平移 + 旋转 + 均匀缩放）**下保持完全不变。

---

### 3.2 Stage 1（代码 Step 1）：无缩放相似变换（Scale-Free Deformation）

#### 1. 能量函数 $E_1$
在 `initializeStep1()`（`plasticdeformer.cpp:458-492`）中，对每个三角形 $f = (v_0, v_1, v_2)$，代码并非只用一条边表达第三个顶点，而是**轮换全部三个顶点**（与 Igarashi 2005 一致，保证对称性），分别计算 $c_2 = \text{ortCoords}(p_2, p_0, p_1)$、$c_0 = \text{ortCoords}(p_0, p_1, p_2)$、$c_1 = \text{ortCoords}(p_1, p_2, p_0)$。

对于单个轮换项 $(v_0, v_1 \to v_2)$ 及其局部坐标 $(p_x, p_y)$，定义相似预测位置：

$$v_2^{\text{pred}} = v_0 + p_x (v_1 - v_0) + p_y R_{90^\circ}^{\text{CW}} (v_1 - v_0) = \begin{pmatrix} (1 - p_x) v_{0x} - p_y v_{0y} + p_x v_{1x} + p_y v_{1y} \\ p_y v_{0x} + (1 - p_x) v_{0y} - p_y v_{1x} + p_x v_{1y} \end{pmatrix}$$

赋予目标顶点 $v_2$ 的刚度权重 $w = \text{rigidity}(v_2)$，单个轮换项的相似误差能量为：

$$E_{1,\,(v_0,v_1 \to v_2)} = w \left\| v_2^{\text{pred}} - v_2 \right\|^2 = w \left( e_x^2 + e_y^2 \right)$$

其中：
$$\begin{aligned}
e_x &= (1 - p_x) v_{0x} - p_y v_{0y} + p_x v_{1x} + p_y v_{1y} - v_{2x} \\
e_y &= p_y v_{0x} + (1 - p_x) v_{0y} - p_y v_{1x} + p_x v_{1y} - v_{2y}
\end{aligned}$$

对所有三角形的三个轮换项求和，得到 Stage 1 总二次能量：

$$E_1(\mathbf{v}') = \sum_{f} \sum_{\text{cyc}(0,1,2)} w_{v_2} \left\| v_2'^{\text{pred}} - v_2' \right\|^2 = (\mathbf{v}')^T G \mathbf{v}'$$

其中未知向量 $\mathbf{v}' \in \mathbb{R}^{2N}$ 按交错顺序排列：$[v_{0x}', v_{0y}', v_{1x}', v_{1y}', \dots, v_{(N-1)x}', v_{(N-1)y}']^T$。

#### 2. 局部刚度矩阵累加（`addGValues`, L150-198）
令 $\bar{p}_x = 1 - p_x$，对 $E_{1,\,(v_0,v_1 \to v_2)}$ 求关于 $[v_{0x}, v_{0y}, v_{1x}, v_{1y}, v_{2x}, v_{2y}]^T$ 的半 Hessian 矩阵 $\frac{1}{2}\nabla^2 E_1 = w(J_x^T J_x + J_y^T J_y)$，定义源码中的四个中间量：

$$a = w(\bar{p}_x^2 + p_y^2), \quad b = w(p_x \bar{p}_x - p_y^2), \quad c = w(p_y \bar{p}_x + p_x p_y) \equiv w p_y, \quad d = w(p_x^2 + p_y^2)$$

则 `addGValues()` 向 $2N \times 2N$ 稀疏矩阵 `m_G` 累加的 $6 \times 6$ 对称块为：

$$G_{\text{local}} = \begin{pmatrix}
a & 0 & b & c & -w\bar{p}_x & -w p_y \\
0 & a & -w p_y & b & w p_y & -w\bar{p}_x \\
b & -w p_y & d & 0 & -w p_x & w p_y \\
c & b & 0 & d & -w p_y & -w p_x \\
-w\bar{p}_x & w p_y & -w p_x & -w p_y & w & 0 \\
-w p_y & -w\bar{p}_x & w p_y & -w p_x & 0 & w
\end{pmatrix}$$

> **源码细节核对**：由于 $c = w(p_y(1-p_x) + p_x p_y) = w p_y$，该 $6 \times 6$ 矩阵严格对称（`(v0x, v1y)` 与 `(v1y, v0x)` 均为 `+c`，`(v0y, v1x)` 与 `(v1x, v0y)` 均为 `-w*py`）。在 `initializeStep1()` 中三次调用 `addGValues()` 分别传入 `vx2.P().rigidity`、`vx0.P().rigidity`、`vx1.P().rigidity`。

#### 3. 拉格朗日乘子 KKT 稀疏系统（`compileStep1`, L496-542）
设有效手柄数为 $M = |\text{m\_constraints1}|$。将所有手柄的重心线性约束写为矩阵形式 $A_1 \mathbf{v}' = \mathbf{q}_{\text{dst}}$，其中 $A_1 \in \mathbb{R}^{2M \times 2N}$ 的第 $2h$、$2h+1$ 行分别对应第 $h$ 个手柄的 $x, y$ 约束（由 `addConstraint2d()`, L137-147 填充）。

构造拉格朗日函数 $\mathcal{L}_1(\mathbf{v}', \boldsymbol{\lambda}) = \frac{1}{2} (\mathbf{v}')^T G \mathbf{v}' + \boldsymbol{\lambda}^T (A_1 \mathbf{v}' - \mathbf{q}_{\text{dst}})$，一阶驻点条件构成 $(2N + 2M) \times (2N + 2M)$ 稀疏对称不定 KKT 线性系统：

$$C \begin{pmatrix} \mathbf{v}' \\ \boldsymbol{\lambda} \end{pmatrix} = \begin{pmatrix} G & A_1^T \\ A_1 & \mathbf{0} \end{pmatrix} \begin{pmatrix} \mathbf{v}' \\ \boldsymbol{\lambda} \end{pmatrix} = \begin{pmatrix} \mathbf{0} \\ \mathbf{q}_{\text{dst}} \end{pmatrix}$$

> **与原论文及文件头注释的差异**：
> 1. **对比 Igarashi 2005**：原论文将自由顶点 $u$ 与约束顶点 $q$ 分块，消元后求解正定系统 $G_{uu} u' = -G_{uq} q$；OpenToonz 为支持三角形内部任意手柄，改为求解增广 KKT 系统 $C [\mathbf{v}'; \boldsymbol{\lambda}] = [\mathbf{0}; \mathbf{q}_{\text{dst}}]$（因此 $C$ 是对称不定矩阵，必须采用支持部分主元选取的稀疏 LU 分解 SuperLU，而不能使用 Cholesky 分解）。
> 2. **对比文件头注释**：`plasticdeformer.cpp:35-48` 注释中将右上块写作 $-A^T$，但实际 `addConstraint2d()`（L144-145）执行 `mat.at(varX, j) = mat(j, varX)`，即右上块为 $+A_1^T$（等价于将乘子 $\boldsymbol{\lambda}$ 取负号，不影响 $\mathbf{v}'$ 的解）。

---

### 3.3 Stage 2（代码 Step 2 + Step 3）：局部刚性拟合与尺度调整

Stage 1 允许三角形发生任意局部缩放（因为相似变换不限制尺度），导致拉伸手柄时网格出现不自然的膨胀或收缩。Stage 2（代码中分为 Step 2 与 Step 3）通过先对每个三角形做独立刚性尺度归一化，再将其重新拼接为连续网格来消除多余缩放。

#### 1. 代码 Step 2：逐三角形相似拟合与重心尺度归一化（`initializeStep2` / `deformStep2`, L591-731）
对每个三角形 $f = (v_0, v_1, v_2)$，设其在静止网格中 $p_2$ 相对 $(p_0, p_1)$ 的正交坐标为 $(p_x, p_y) = \text{m\_relativeCoords}[f]$，Step 1 求得的中间变形顶点为 $(v_0', v_1', v_2')$。

**第一步：最小二乘相似拟合（4×4 线性系统）**
寻找与原始三角形严格相似的拟合三角形 $(v_0^{\text{fit}}, v_1^{\text{fit}}, v_2^{\text{fit}})$，其中 $v_2^{\text{fit}}$ 由 $(v_0^{\text{fit}}, v_1^{\text{fit}})$ 唯一确定：

$$v_2^{\text{fit}} = v_0^{\text{fit}} + p_x (v_1^{\text{fit}} - v_0^{\text{fit}}) + p_y R_{90^\circ}^{\text{CW}} (v_1^{\text{fit}} - v_0^{\text{fit}})$$

最小化拟合三角形与 Step 1 三角形的顶点平方距离和：

$$E_{\text{fit}}(v_0^{\text{fit}}, v_1^{\text{fit}}) = \|v_0^{\text{fit}} - v_0'\|^2 + \|v_1^{\text{fit}} - v_1'\|^2 + \|v_2^{\text{fit}}(v_0^{\text{fit}}, v_1^{\text{fit}}) - v_2'\|^2$$

令 $\frac{1}{2} \nabla E_{\text{fit}} = 0$，得到关于 $\mathbf{v}_{\text{fit}} = [v_{0x}^{\text{fit}}, v_{0y}^{\text{fit}}, v_{1x}^{\text{fit}}, v_{1y}^{\text{fit}}]^T$ 的 $4 \times 4$ 线性方程组 $F \mathbf{v}_{\text{fit}} = \mathbf{c}$。对照 `buildF()`（L202-220）与 `build_c()`（L224-230）：

$$F = \begin{pmatrix}
1 + \bar{p}_x^2 + p_y^2 & 0 & p_x\bar{p}_x - p_y^2 & p_y \\
0 & 1 + \bar{p}_x^2 + p_y^2 & -p_y & p_x\bar{p}_x - p_y^2 \\
p_x\bar{p}_x - p_y^2 & -p_y & 1 + p_x^2 + p_y^2 & 0 \\
p_y & p_x\bar{p}_x - p_y^2 & 0 & 1 + p_x^2 + p_y^2
\end{pmatrix}, \quad
\mathbf{c} = \begin{pmatrix}
v_{0x}' + \bar{p}_x v_{2x}' + p_y v_{2y}' \\
v_{0y}' - p_y v_{2x}' + \bar{p}_x v_{2y}' \\
v_{1x}' + p_x v_{2x}' - p_y v_{2y}' \\
v_{1y}' + p_x v_{2y}' + p_y v_{2x}'
\end{pmatrix}$$

值得注意的是，$F$ 仅依赖于静止三角形的 $(p_x, p_y)$，与手柄位置无关！因此 OpenToonz 在 `initializeStep2()`（L608-626）中对每个三角形的 $4 \times 4$ 矩阵 $F$ 预先调用 SuperLU 分解并缓存于 `m_invF[f]`；在 `deformStep2()` 中只需构造 `m_c` 并回代即可求出 $(v_0^{\text{fit}}, v_1^{\text{fit}})$，再代入正交公式算出 $v_2^{\text{fit}}$（L667-674）。

**第二步：以重心为中心的刚性尺度归一化（L679-691）**
计算拟合三角形的重心 $B = \frac{1}{3}(v_0^{\text{fit}} + v_1^{\text{fit}} + v_2^{\text{fit}})$，并以静止边长 $\|p_1 - p_0\|$ 与拟合边长 $\|v_1^{\text{fit}} - v_0^{\text{fit}}\|$ 之比作为缩放因子：

$$s = \sqrt{\frac{\|p_1 - p_0\|^2}{\|v_1^{\text{fit}} - v_0^{\text{fit}}\|^2}}, \qquad \tilde{v}_k^{\text{fit}} = B + s \left( v_k^{\text{fit}} - B \right), \quad k \in \{0, 1, 2\}$$

经此归一化后，每个三角形 $(\tilde{v}_0^{\text{fit}}, \tilde{v}_1^{\text{fit}}, \tilde{v}_2^{\text{fit}})$ 与原始静止三角形完全全等（纯刚体旋转+平移），但相邻三角形之间存在裂隙。

#### 2. 代码 Step 3：X/Y 解耦拼接求解（`initializeStep3` / `compileStep3` / `deformStep3`, L737-843）
为将彼此分离的刚性拟合三角形重新拼接为连续网格，最小化所有三角形三条边的边向量误差能量：

$$E_3(\mathbf{v}'') = \sum_{f} \sum_{(i, j) \in \{(0,1),(1,2),(2,0)\}} w_{ij} \left\| (v_i'' - v_j'') - (\tilde{v}_i^{\text{fit}, f} - \tilde{v}_j^{\text{fit}, f}) \right\|^2$$

其中每条边的刚度权重取两个端点刚度的最小值（`plasticdeformer.cpp:695-709, 750-752`）：

$$w_{ij} = \min\left(\text{rigidity}(v_i),\; \text{rigidity}(v_j)\right)$$

**关键性质：X 与 Y 分量完全解耦！**
因为 $E_3$ 中不存在 $x$ 与 $y$ 的交叉项，对 $v_i''$ 求导后，$x$ 坐标与 $y$ 坐标共享完全相同的 $N \times N$ 稀疏图拉普拉斯矩阵 `m_H`（由 `addHValues()`, L234-239 累加）：

$$H_{ii} \mathrel{+}= w_{ij}, \quad H_{jj} \mathrel{+}= w_{ij}, \quad H_{ij} \mathrel{-}= w_{ij}, \quad H_{ji} \mathrel{-}= w_{ij}$$

右端项向量 $\mathbf{f}_x, \mathbf{f}_y \in \mathbb{R}^N$ 在 `deformStep2()` 循环末尾顺带累加（`add_f_values()`, L243-248），避免二次遍历网格：

$$f_{x, i} \mathrel{+}= w_{ij} (\tilde{v}_{ix}^{\text{fit}, f} - \tilde{v}_{jx}^{\text{fit}, f}), \qquad f_{x, j} \mathrel{-}= w_{ij} (\tilde{v}_{ix}^{\text{fit}, f} - \tilde{v}_{jx}^{\text{fit}, f})$$

（$\mathbf{f}_y$ 同理）。随后 `compileStep3()`（L758-813）仅将 `m_interpolate == true` 的 $M_3 = |\text{m\_constraints3}|$ 个手柄约束矩阵 $A_3 \in \mathbb{R}^{M_3 \times N}$ 通过 `addConstraint1d()`（L127-133）拼入增广 KKT 矩阵：

$$K = \begin{pmatrix} H & A_3^T \\ A_3 & \mathbf{0} \end{pmatrix} \in \mathbb{R}^{(N + M_3) \times (N + M_3)}$$

并对 $K$ 执行**一次** SuperLU 分解缓存为 `m_invK`。在 `deformStep3()`（L817-843）中，复用同一份 `m_invK` 连续求解两个一维线性系统：

$$K \begin{pmatrix} \mathbf{x}'' \\ \boldsymbol{\lambda}_x \end{pmatrix} = \begin{pmatrix} \mathbf{f}_x \\ \mathbf{q}_{\text{dst}, x}^{(3)} \end{pmatrix}, \qquad K \begin{pmatrix} \mathbf{y}'' \\ \boldsymbol{\lambda}_y \end{pmatrix} = \begin{pmatrix} \mathbf{f}_y \\ \mathbf{q}_{\text{dst}, y}^{(3)} \end{pmatrix}$$

将得到的 $(\mathbf{x}'', \mathbf{y}'')$ 交错写入 `dstVerticesCoords`，即完成最终的 ARAP 变形！

> **边界特例处理（`PlasticDeformer::Imp::deform`, L406-437）**：
> - 若 `!m_compiled || m_handles.size() == 0`：调用 `copyOriginals()` 原样拷贝静止顶点。
> - 若 `m_handles.size() == 1`：单手柄无法约束旋转，直接执行纯刚体平移 $v_{\text{dst}} = v_{\text{orig}} + (p_{\text{dst}} - p_{\text{src}})$，跳过全部线性求解。

---

### 3.4 刚度图（Rigidity）与层叠顺序（SO, Stacking Order）

在 OpenToonz Plastic 系统中，**Rigidity（刚度）** 与 **SO（Stacking Order，层叠顺序）** 是两个截然不同但协同工作的概念：

| 维度 | Rigidity（刚度） | SO（Stacking Order，层叠顺序） |
| :--- | :--- | :--- |
| **存储载体** | 网格顶点属性 `RigidPoint::rigidity`（`tmeshimage.h:43`），默认 `1.0`，绘制范围 `[1.0, 1e4]`（`meshutils.cpp:324`） | 骨骼顶点变形通道 `SkVD::SO`（可随时间轴关键帧动画），插值后存入 `PlasticDeformerData::m_so[f]` |
| **作用阶段** | **几何求解阶段**（Step 1 `m_G` 与 Step 3 `m_H`/`m_fx`/`m_fy` 的能量权重） | **OpenGL 光栅化渲染阶段**（决定三角形绘制先后顺序，实现 2D 自遮挡，如手臂折到躯干前方） |
| **数学机制** | Step 1 中用目标顶点 `vx.P().rigidity` 加权；Step 3 中用边两端 `std::min(p0.rigidity, p1.rigidity)` 加权。刚度越大，局部形变惩罚越重，越接近刚体 | 测地距离指数衰减核加权插值 + 面均值 + 全局排序 `m_sortedFaces` |
| **变更代价** | 修改刚度会改变 `m_G` 和 `m_H`，必须触发 `invalidateMeshImage(..., MESH)` 重新 `initialize()` + `compile()`（重做 LU 分解） | 仅改变手柄 SO 值不触碰 ARAP 矩阵，仅重算 `interpolateSO()` 与 `std::sort(m_sortedFaces)` |

#### SO 的测地距离指数插值数学公式（`plastichandle.cpp:106-179`）
为了让骨骼某关节点的 SO 值平滑且**高度局部化**地扩散到周围网格（避免远处肢体干扰），`buildSO()` 采用两步法：
1. **网格测地距离近似（`buildDistances`, L106-139）**：
   对于手柄所在三角形 $(v_0, v_1, v_2)$，初始化 $d(v_0) = d(v_1) = d(v_2) = 0$，以最小距离优先队列（`std::priority_queue` + `DistanceGreater`）驱动 `boost::breadth_first_visit` 遍历 `TTextureMesh`。当 `BFS_DistanceBuilder::tree_edge()` 发现新顶点 $v_1$ 时，在所有已访问邻接顶点中选取欧氏距离最近的 $v_0$，令 $d(v_1) = d(v_0) + \|p_{v_1} - p_{v_0}\|$。
2. **指数衰减核加权平均（`buildSO`, L143-179）**：
   取网格包围盒最大跨度 $L_{\text{bbox}} = \max(\text{bbox.lx}, \text{bbox.ly})$，设定衰减系数：
   $$k = -\frac{\ln(10^{-8})}{L_{\text{bbox}}}$$
   保证在距离等于包围盒尺寸时，指数项衰减至 $10^{-8}$。对每个位于网格内的手柄 $h$，计算其对顶点 $v$ 的权重与归一化 SO 值：
   $$w_h(v) = \frac{e^{-k \cdot d_h(v)}}{10^{-3} + d_h(v)}, \qquad \text{SO}(v) = \frac{\sum_h w_h(v)\, \text{SO}_h}{\sum_h w_h(v)}$$
3. **面均值与跨网格全局排序（`plasticdeformerstorage.cpp:259-325`）**：
   每个三角形面的层叠值取三顶点均值 $\text{SO}_f = \frac{1}{3}(\text{SO}_{v_0} + \text{SO}_{v_1} + \text{SO}_{v_2})$，存入 `data.m_so[f]`。最后 `updateSortedFaces()` 对 `TMeshImage` 中**所有子网格的全部三角形** `(faceIdx, meshIdx)` 按 `m_so` 升序执行 `std::sort`，生成 `PlasticDeformerDataGroup::m_sortedFaces`，渲染时按序绘制即可自然支持多网格与单网格自遮挡。

---

## 4. 稀疏矩阵预分解与 SuperLU 实时求解

### 4.1 稀疏矩阵数据结构与 CSC 转换（`tlin::spmat` → `SuperMatrix`）

在矩阵组装阶段（`initializeStep1`、`compileStep1`、`initializeStep3`、`compileStep3`），OpenToonz 使用自定义哈希稀疏矩阵 `tlin::spmat`（`toonz/sources/include/tlin/tlin_sparsemat.h:35-93`），其底层为 `tcg::hash<std::pair<int, int>, double, IdxFunctor>`，哈希函数为 `(row, col) -> row * nCols + col`，支持 $O(1)$ 随机累加 `mat.at(r, c) += val`。

当矩阵组装完毕准备送入 SuperLU 时，`tlin::traduceS()`（`toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:193-250`）利用一个精妙技巧将其 $O(\text{nnz} \log d)$ 转换为 SuperLU 所需的 **CSC（Compressed Sparse Column，即 `SLU_NC` / Harwell-Boeing）格式**：
1. 调用 `entries.rehash(cols)` 将哈希表桶数强制设为矩阵列数 `cols`——由于 `(row * cols + col) % cols == col`，**所有同一列的非零元自动落入同一个哈希桶 `buckets[col]`**！
2. 遍历每一列桶 `0 .. cols-1`，将桶内节点按行号 `rowLess` 排序，依次写入 `colptr`、`rowind`、`values`，并由 `dCreate_CompCol_Matrix(..., SLU_NC, SLU_D, SLU_GE)` 封装为双精度一般稀疏矩阵 `SuperMatrix`。

### 4.2 三阶段生命周期与 SuperLU 实时加速原理

`PlasticDeformer` 将计算严格拆分为低频预计算与高频实时求解，确保拖拽手柄时仅执行极速三角回代：

| 阶段 | 触发时机 | 核心矩阵操作 | SuperLU 调用链 | 复杂度与开销 |
| :--- | :--- | :--- | :--- | :--- |
| **`initialize(mesh)`** | 网格首次加载或刚度/拓扑改变 | 构建静止矩阵 `m_G` ($2N \times 2N$)、`m_H` ($N \times N$)；预计算各面 $(p_x, p_y)$ 并对每个三角形的 $4 \times 4$ 矩阵 $F$ 预分解存入 `m_invF[f]` | `traduceS` → `factorize` (`get_perm_c`, `sp_preorder`, `dgstrf`) × $F_{\text{count}}$ | 中等（仅执行一次，每个 $4 \times 4$ 分解极快） |
| **`compile(handles, faceHints)`** | 手柄集合增删、静止骨骼位置变化或 `skeletonAffine` 变化 | 计算手柄重心约束；将 `m_G` 扩展为 $C$ ($(2N+2M)^2$)、将 `m_H` 扩展为 $K$ ($(N+M_3)^2$)，执行稀疏 LU 预分解存入 `m_invC` 与 `m_invK` | `traduceS` → `factorize` (`get_perm_c(3, ...)`, `sp_preorder`, `dgstrf`) | **高**（核心耗时点，仅拓扑/静止姿态变更时执行一次） |
| **`releaseInitializedData()`** | `compile()` 完成后立即由 `processMesh()` 调用 | `swap` 释放 `m_G` 与 `m_H` 哈希表内存，仅保留分解因子 `m_invC`, `m_invF`, `m_invK` | 无 | 释放大量中间内存 |
| **`deform(dstHandles, dstCoords)`** | **每帧播放 / 鼠标每毫秒拖拽** | Step 1 填 `m_q` 回代 `m_invC`；Step 2 逐面填 `m_c` 回代 `m_invF[f]` 并归一化；Step 3 填 `m_fx`/`m_fy` 双次回代 `m_invK` | `tlin::solve` → `dgstrs(NOTRANS, L, U, perm_c, perm_r, BX, ...)` | **极低**（纯稀疏三角前代/回代，轻松 60fps） |

#### `tlin::factorize()` 的 SuperLU 参数细节（`tlin_superlu_wrap.cpp:278-323`）
1. **默认选项初始化**（L28-33）：启动时通过 `DefaultOptsInitializer` 调用 `set_default_options(&defaultOpt)` 并设置 `defaultOpt.PrintStat = NO` 关闭控制台统计输出。
2. **列置换排序**（L288）：调用 `get_perm_c(3, A, F->perm_c)`，参数 `3` 对应 **COLAMD**（Column Approximate Minimum Degree）排序算法，极大减少稀疏 LU 分解过程中的非零元填充（Fill-in）。
3. **符号预处理与消元树**（L293）：`sp_preorder(opt, A, F->perm_c, etree, &AC)` 生成列置换矩阵 $A_c = A P_c^T$ 与消元树 `etree`。
4. **数值 LU 分解**（L304-312）：根据 `SUPERLU_MAJOR_VERSION >= 5` 条件编译调用 `dgstrf(...)`，分解得到超节点下三角矩阵 $L$（`Destroy_SuperNode_Matrix` 管理）、压缩列上三角矩阵 $U$ 以及行置换向量 `perm_r`，全部封装于 `tlin::SuperFactors`（`tlin_superlu_wrap.h:47-52`）。若矩阵奇异（例如同一三角形内落入超过 3 个线性相关手柄导致 `result != 0`），则立即释放 `F` 并置 `m_compiled = false`。
5. **实时回代**（`tlin::solve`, L327-338）：直接调用 `dgstrs(NOTRANS, F->L, F->U, F->perm_c, F->perm_r, BX, &stat, &result)`，利用栈上零拷贝包装的稠密右端向量（`createD` 直接复用 `double*` 指针）完成 $P_r A P_c^T = L U$ 的高速求解。

### 4.3 多级缓存与失效策略（`PlasticDeformerStorage`）

`PlasticDeformerStorage`（`toonz/sources/tnzext/plasticdeformerstorage.cpp`）是一个由递归互斥锁 `QMutex m_mutex(QMutex::Recursive)` 保护的全局单例，核心容器为 `boost::multi_index_container`（`DeformersSet`, L48-61），支持三个索引维度：
1. 唯一主键 `Key = (const TMeshImage*, std::pair<const SkD*, int skelId>)`：允许同一网格绑定多套骨骼，也允许同一套骨骼驱动多个网格。
2. 非唯一索引 `tag<TMeshImage>`：用于按网格批量失效或释放（`invalidateMeshImage` / `releaseMeshData`）。
3. 非唯一索引 `tag<DeformedSkeleton>`：用于按骨骼或整个变形对象批量失效或释放（`invalidateSkeleton` / `invalidateDeformation` / `releaseSkeletonData` / `releaseDeformationData`）。

每个缓存条目 `PlasticDeformerDataGroup` 维护两个按位掩码状态标志（`HANDLES = 0x1`、`SO = 0x4`、`MESH = 0x8`）：
- **`m_compiled`**：记录源域数据（静止手柄坐标、`m_faceHints`、SO 拓扑、SuperLU 预分解因子）是否有效。
- **`m_upToDate`**：记录当前帧 `m_outputFrame` 的目标域计算结果（`m_dstHandles`、`m_so`/`m_sortedFaces`、`m_output`）是否最新。

#### 精细化失效触发矩阵

| 触发事件 | 调用接口 / 检测逻辑 | `m_compiled` 变化 | `m_upToDate` / `m_outputFrame` 变化 | 后续 `process()` 代价 |
| :--- | :--- | :--- | :--- | :--- |
| **切换时间轴帧** | `process()` 检测 `m_outputFrame != frame` | **保持不变** | `m_upToDate = NONE`，更新 `m_outputFrame` | 仅重算前向运动学 + `deform()`（若 SO 变则重排面） |
| **拖拽骨骼姿态（角度/长度/SO 关键帧）** | `SkD::Imp::onChange()` → `invalidateDeformation(this, NONE)` | **保持不变** | `m_outputFrame = DBL_MAX` | 同上，**完全跳过 LU 预分解** |
| **修改 `skeletonAffine` 矩阵** | `process()` 检测 `m_skeletonAffine != skeletonAffine` | 清零 `NONE` | 清零 `NONE` | 全量重编译（含 LU 分解） |
| **增删/移动静止骨骼顶点** | `invalidateSkeleton(..., ALL)` | 清除对应位 | `m_outputFrame = DBL_MAX` | 重建 `m_handles` + 重做 LU 分解 + `deform()` |
| **涂抹刚度图（Rigidity）** | `invalidateMeshImage(..., MESH)` | 清除 `MESH` 位 | `m_outputFrame = DBL_MAX` | 重做 `initialize` + `compile` + `deform` |
| **离线批量渲染（非交互）** | `PlasticDeformerStorage::processOnce()` | 不进入全局缓存 | 临时创建 `DataGroup` 由调用方 `delete` | 单次求解，避免污染交互缓存 |

---

## 5. 纹理切片与 OpenGL 渲染（`TTexturesStorage` & `MeshTexturizer`）

由于 2D 动画原画分辨率常超过 GPU 单张纹理限制，OpenToonz 通过 `TTexturesStorage`（缓存管理）+ `MeshTexturizer`（纹理虚拟化切片）+ `tglDraw()`（光栅化绘制）三者配合完成高质量纹理映射。

### 5.1 多上下文纹理缓存（`TTexturesStorage`, `ttexturesstorage.cpp`）

- **按 OpenGL Display Lists 空间隔离**：通过 `TGLDisplayListsManager::instance()->displayListsSpaceId(currentContext)` 获取当前 OpenGL 上下文所属的共享空间 `dlSpaceId`，在 `l_texturesContainers` 中为每个空间维护独立的 `TexturesContainer`（内含一个 `MeshTexturizer` 与键列表 `m_keys`）。
- **500MB LRU 缓存**：全局 `QCache<QString, DrawableTextureDataP> l_objects(500 * 1024)`（单位 KB，即 500MB）以 `dlSpaceId + "_" + textureId` 为键，按 `(lx * ly * pixelSize) >> 10` 计费。当超出容量时自动淘汰最久未用的 `DrawableTextureDataP`，其析构函数（L78-107）会自动切回对应 OpenGL 上下文（`proxy->makeCurrent()`）调用 `unbindTexture()` 释放显存并恢复原上下文。若 `dlSpaceId < 0`（无代理的临时上下文），则立即从缓存移除，退化为临时对象。
- **上下文销毁监听**：`TTexturesStorage` 继承自 `TGLDisplayListsManager::Observer`，在 `onDisplayListDestroyed()` 中安全清理对应空间的所有缓存纹理，防止显存泄漏。

### 5.2 超大图像递归二分瓦片化与双层透明边距（`MeshTexturizer`, `meshtexturizer.cpp`）

#### 1. 2 的幂次尺寸与最大瓦片限制
在 `bindTexture()`（L249-325）中：
- 通过 `getMaxTextureTileSize()`（L34-41）查询 `GL_MAX_TEXTURE_SIZE` 并与 `2048`（`1 << 11`）取最小值作为单瓦片最大边长，兼顾显存粒度与兼容性。
- 利用 `tcg::numeric_ops::GE_2Power()` 将原图尺寸加上总边距 `TOTAL_BORDER_2`（4 像素）向上对齐至 2 的幂次，并按规则网格切分为完整瓦片与边界余数瓦片。
- 对每个瓦片调用 `allocateTextures()`（L193-233）：先用 `GL_PROXY_TEXTURE_2D`（`testTextureAlloc`, L73-99）探测显存与驱动是否能分配该尺寸；若失败，则沿较长边**递归二分（Bisect）**，直至成功分配或尺寸缩至 1×1。

#### 2. 精密双层边距与颜色外扩（`textureAlloc`, L103-189）
为解决 `GL_LINEAR` 线性插值在瓦片接缝处的渗色以及 `GL_CLAMP` 在瓦片外部的拉伸伪影，每个瓦片四周预留了 `TOTAL_BORDER = 2` 像素的边距（L20-26）：
- **内层 1 像素（`COPIED_BORDER = 1`）**：从原图相邻区域直接拷贝的真实像素，确保相邻瓦片接缝处 `GL_LINEAR` 双线性滤波完全无缝。
- **外层 1 像素（`TRANSP_BORDER = 1`）**：透明边距（Alpha = 0），保证超出瓦片范围采样时经 `GL_CLAMP` 恒返回完全透明像素。
- **非预乘纹理防黑边处理（L149-154）**：当 `premultiplied == false` 且 `NONPREM_BORDER = 1` 时，对透明边距执行 `clearMatte_border()` 清零 Alpha 后调用 `TRop::expandColor(tex, true)` 将邻近不透明像素的 RGB 颜色向外扩散到透明边距中，彻底消除线性插值混合透明黑色导致的暗边光晕。

### 5.3 UV 仿射映射与 RGB/Alpha 分离双 Pass 绘制（`tglDraw`, `meshutils.cpp:337-526`）

#### 1. 静止顶点到瓦片 UV 的精确仿射映射（L367-376）
每个瓦片记录了包含双层边距在内的世界几何矩形 `tileRect = tileData.m_tileGeometry`：

$$\text{tileRect} = \text{geom}_{00} + \left[ s_x(x - 2),\; s_x(x + L_x + 2) \right] \times \left[ s_y(y - 2),\; s_y(y + L_y + 2) \right]$$

渲染前为每个瓦片预计算从网格静止坐标到归一化纹理坐标 $[0, 1]^2$ 的仿射矩阵：

$$T_{\text{tile}}^{(t)} = \text{Scale}\!\left(\frac{1}{\text{tileRect.lx}},\; \frac{1}{\text{tileRect.ly}}\right) \cdot \text{Translate}(-\text{tileRect.x0},\; -\text{tileRect.y0}) \cdot M_{\text{mesh}\to\text{tex}}$$

对于每个三角形，使用**静止顶点** $p_0, p_1, p_2$ 计算纹理坐标 $s_k = T_{\text{tile}}^{(t)} \cdot p_k$，而几何顶点位置则提交 `m_output` 中的**变形后坐标** $d_k$。

#### 2. SO 排序绘制、瓦片包围盒剔除与边界抗锯齿（L380-521）
`tglDraw()` 严格按 `group.m_sortedFaces`（SO 从小到大）逐面遍历，对每个三角形遍历所有瓦片：
1. **快速 AABB 剔除（L424-428）**：若三个顶点的 UV 坐标整体落在 $[0, 1]^2$ 之外（`min > 1.0` 或 `max < 0.0`），直接跳过该瓦片；仅在 `tileData.m_textureId != texId` 时才切换 `glBindTexture()` 减少状态切换开销。
2. **RGB 与 Alpha 分离双 Pass 混合（防止 Alpha 自乘失真）**：
   OpenToonz 渲染输出需要保持准确的**预乘 Alpha 帧缓冲**，输入纹理为**非预乘（Non-premultiplied）**。若直接用 `glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)` 同时写入 RGBA，目标 Alpha 会被错误地计算为 $\alpha_{\text{src}}^2 + (1 - \alpha_{\text{src}})\alpha_{\text{dst}}$。因此源码（L448-518）将每次绘制拆分为两个 Pass：
   - **RGB Pass**：`glColorMask(TRUE, TRUE, TRUE, FALSE)` + `glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)`，正确计算预乘颜色 $C_{\text{out}} = \alpha_{\text{src}} C_{\text{src}} + (1 - \alpha_{\text{src}}) C_{\text{dst}}$。
   - **Alpha Pass**：`glColorMask(FALSE, FALSE, FALSE, TRUE)` + `glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)`，正确计算合成透明度 $\alpha_{\text{out}} = \alpha_{\text{src}} + (1 - \alpha_{\text{src}}) \alpha_{\text{dst}}$。
3. **网格外边界抗锯齿（L463-498）**：在绘制每个三角形填充面（`GL_TRIANGLES`）之前，先检测其三条边是否为网格外边界（`ed.facesCount() < 2`），若是则开启 `GL_LINE_SMOOTH` 同样以 RGB/Alpha 双 Pass 绘制 1px 抗锯齿边界线（`GL_LINES`），有效消除变形轮廓锯齿。

---

## 6. 精确源码映射表

### 6.1 核心类与数据结构映射表

| 类 / 结构体 | 头文件与行号 | 实现文件与行号 | 核心职责 |
| :--- | :--- | :--- | :--- |
| `RigidPoint` / `TTextureMesh` / `TMeshImage` | `toonz/sources/include/tmeshimage.h:42-215` | `toonz/sources/common/tmeshimage/tmeshimage.cpp` | 三角网格 VEF 拓扑容器，顶点携带 `rigidity` 刚度属性 |
| `MeshBuilderOptions` / `buildMesh()` | `toonz/sources/include/ext/meshbuilder.h:22-53` | `toonz/sources/tnzext/meshbuilder.cpp:447-479` | 模糊外扩、边界提取、面积边长控制、GLU 剖分与五阶段优化 |
| `PlasticSkeletonVertex` / `PlasticSkeleton` | `toonz/sources/include/ext/plasticskeleton.h:59-170` | `toonz/sources/tnzext/plasticskeleton.cpp:25-579` | 树状骨骼结构、角度约束、`m_interpolate` 标志及手柄导出 |
| `SkVD` / `PlasticSkeletonDeformation` (`SkD`) | `toonz/sources/include/ext/plasticskeletondeformation.h:48-334` | `toonz/sources/tnzext/plasticskeletondeformation.cpp:486-960` | 多骨骼管理、极坐标前向运动学（`updateBranchPositions`）、关键帧动画 |
| `PlasticHandle` / `buildDistances` / `buildSO` | `toonz/sources/include/ext/plastichandle.h:30-82` | `toonz/sources/tnzext/plastichandle.cpp:106-179` | 变形手柄定义、BGL 优先队列测地距离、指数核 SO 插值 |
| `PlasticDeformer` / `PlasticDeformer::Imp` | `toonz/sources/include/ext/plasticdeformer.h:44-106` | `toonz/sources/tnzext/plasticdeformer.cpp:255-883` | 三步 ARAP 求解器（`initialize` / `compile` / `deform`）与 KKT 约束 |
| `PlasticDeformerData` / `DataGroup` / `Storage` | `toonz/sources/include/ext/plasticdeformerstorage.h:37-287` | `toonz/sources/tnzext/plasticdeformerstorage.cpp:36-655` | `boost::multi_index` 全局线程安全缓存池与细粒度失效管理 |
| `tlin::sparse_matrix<T>` (`tlin::spmat`) | `toonz/sources/include/tlin/tlin_sparsemat.h:35-93` | （头文件模板实现） | 基于 `tcg::hash` 的随机写入稀疏矩阵，支持 $O(\text{nnz}\log d)$ 转 CSC |
| `MeshTexturizer` / `TextureData` | `toonz/sources/include/ext/meshtexturizer.h:61-177` | `toonz/sources/tnzext/meshtexturizer.cpp:49-361` | 2048 瓦片化、递归二分分配、双层透明边距与非预乘色彩外扩 |
| `DrawableTextureData` / `TTexturesStorage` | `toonz/sources/include/ext/ttexturesstorage.h:27-121` | `toonz/sources/tnzext/ttexturesstorage.cpp:78-234` | 多 OpenGL 上下文隔离的 500MB `QCache` 纹理管理器 |
| `tglDraw()` / `tglDrawSO()` / `tglDrawRigidity()` | `toonz/sources/include/ext/meshutils.h:47-129` | `toonz/sources/tnzext/meshutils.cpp:290-526` | SO 排序绘制、瓦片 UV 映射、边界抗锯齿与 RGB/Alpha 双 Pass 混合 |

### 6.2 ARAP 数学符号 ↔ 源码实现映射表

| 数学概念 / 公式符号 | 源码变量 / 函数 | 文件路径与行号 | 说明 |
| :--- | :--- | :--- | :--- |
| 重心坐标 $(k_0, k_1, k_2)$ | `buildTriangularCoordinates()` / `LinearConstraint::m_k` | `toonz/sources/tnzext/plasticdeformer.cpp:61-65, 101-125` | 调用 `tcg::point_ops::triCoords()`（`tcg/point_ops.h:231`） |
| 局部正交坐标 $(p_x, p_y)$ | `tcg::point_ops::ortCoords()` / `Imp::m_relativeCoords` | `toonz/sources/include/tcg/point_ops.h:217-225` | 采用顺时针 90° 正交基 $R_{90^\circ}^{\text{CW}}(p_1 - p_0)$ |
| Stage 1 相似刚度矩阵 $G$ | `Imp::m_G` / `addGValues()` | `toonz/sources/tnzext/plasticdeformer.cpp:150-198, 458-492` | $2N \times 2N$ 稀疏矩阵，按三顶点轮换并乘以 `vx.P().rigidity` |
| Stage 1 KKT 系统矩阵 $C$ 与分解因子 | `C` / `Imp::m_invC` / `addConstraint2d()` | `toonz/sources/tnzext/plasticdeformer.cpp:137-147, 496-542` | $(2N+2M) \times (2N+2M)$ 对称不定矩阵，右上块为 $+A_1^T$ |
| Stage 1 右端项与中间解 $\mathbf{v}'$ | `Imp::m_q` / `Imp::m_out` | `toonz/sources/tnzext/plasticdeformer.cpp:546-585` | `m_q[2N .. 2N+2M-1]` 填入目标手柄坐标，结果存入 `m_out` |
| Step 2 局部拟合 $4 \times 4$ 矩阵 $F$ 与右端 $\mathbf{c}$ | `buildF()` / `build_c()` / `Imp::m_invF` | `toonz/sources/tnzext/plasticdeformer.cpp:202-230, 591-630` | 每个三角形独立预分解存入 `m_invF[f]` |
| Step 2 重心尺度归一化因子 $s$ 与 $\tilde{v}^{\text{fit}}$ | `scale` / `baricenter` / `Imp::m_fitTriangles` | `toonz/sources/tnzext/plasticdeformer.cpp:679-691` | $s = \sqrt{\|p_1-p_0\|^2 / \|v_1^{\text{fit}}-v_0^{\text{fit}}\|^2}$ |
| Step 3 拼接拉普拉斯矩阵 $H$ | `Imp::m_H` / `addHValues()` | `toonz/sources/tnzext/plasticdeformer.cpp:234-239, 737-754` | $N \times N$ 稀疏矩阵，边权重 $w_{ij} = \min(r_i, r_j)$ |
| Step 3 KKT 矩阵 $K$ 与分解因子 | `K` / `Imp::m_invK` / `addConstraint1d()` | `toonz/sources/tnzext/plasticdeformer.cpp:127-133, 758-813` | 仅包含 `m_interpolate == true` 的 $M_3$ 个手柄约束 |
| Step 3 解耦右端项与最终解 $(\mathbf{x}'', \mathbf{y}'')$ | `add_f_values()` / `m_fx`, `m_fy`, `m_x`, `m_y` | `toonz/sources/tnzext/plasticdeformer.cpp:243-248, 695-709, 817-843` | 复用同一 `m_invK` 分别求解 X、Y 两个一维系统 |
| SO 指数插值核 $w_h(v)$ | `buildSO()` | `toonz/sources/tnzext/plastichandle.cpp:143-179` | $k = -\ln(10^{-8}) / L_{\text{bbox}}$，$w = e^{-kd}/(10^{-3}+d)$ |

### 6.3 SuperLU API 调用点与作用对照表

| SuperLU C API | 所在文件与精确行号 | 封装函数 (`tlin`) | 调用阶段与作用 |
| :--- | :--- | :--- | :--- |
| `set_default_options` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:30` | `DefaultOptsInitializer` | 静态初始化全局默认选项并关闭 `PrintStat` 日志输出 |
| `dCreate_CompCol_Matrix` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:50, 68, 102, 118` | `tlin::allocS` / `tlin::createS` | 创建 `SLU_NC`（CSC 列压缩）、`SLU_D`（双精度）、`SLU_GE` 稀疏矩阵 |
| `dCreate_Dense_Matrix` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:59, 76, 110, 125` | `tlin::allocD` / `tlin::createD` | 创建 `SLU_DN` 稠密右端项/解向量（`deform` 中零拷贝包装 `double*`） |
| `get_perm_c(3, ...)` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:288` | `tlin::factorize` | 计算 COLAMD（`ispec = 3`）列置换向量 `perm_c` 以最小化填充元 |
| `sp_preorder` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:293` | `tlin::factorize` | 执行符号预处理，构建列置换矩阵 `AC` 与消元树 `etree` |
| `dgstrf` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:306, 310` | `tlin::factorize` | **预分解核心**：在 `initializeStep2` / `compileStep1` / `compileStep3` 中一次性计算 $L, U, P_r$（兼容 SuperLU 4.x 与 5.x `GlobalLU_t`） |
| `dgstrs` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:335` | `tlin::solve(SuperFactors*, ...)` | **实时回代核心**：在 `deformStep1` / `deformStep2` / `deformStep3` 中复用预分解因子做 $O(\text{nnz}(L+U))$ 极速前代/回代 |
| `Destroy_SuperNode_Matrix` / `Destroy_CompCol_Matrix` | `toonz/sources/tnzext/tlin/tlin_superlu_wrap.cpp:147-148` | `tlin::freeF` | 释放 `SuperFactors` 中的 $L$（超节点格式）、$U$（CSC 格式）与置换数组 |
