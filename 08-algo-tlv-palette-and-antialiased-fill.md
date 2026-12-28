# OpenToonz `.tlv` 色板联动颜色模型与 `TPixelCM32` 抗锯齿上色引擎

> 本文基于 `/home/changjyue/projects/OpenToonz` 源码仓库深度剖析，所有文件路径、类与结构体定义、位域偏移量、掩码常量及数学混合公式均经源码直接验证。

---

## 1. `TPixelCM32` 32 位位域内存布局与设计哲学

### 1.1 精确到 bit 的 32 位内存布局

在 OpenToonz 中，`.tlv`（Toonz Level）光栅动画电平在内存中的底层像素容器为 `TRasterCM32`（`typedef TRasterT<TPixelCM32> TRasterCM32;`，定义于 `toonz/sources/include/trastercm.h`）。其核心像素类型 `TPixelCM32` 定义于 `toonz/sources/include/tpixelcm.h`，内部仅封装一个 32 位无符号整型成员 `TUINT32 m_value`，采用 **12 + 12 + 8 bit** 的紧凑位域编码：

```text
 31                    20 19                     8 7             0
+------------------------+------------------------+---------------+
|     ink (12 bits)      |    paint (12 bits)     | tone (8 bits) |
|     [0 .. 4095]        |     [0 .. 4095]        |   [0 .. 255]  |
+------------------------+------------------------+---------------+
  Mask: 0xFFF00000          Mask: 0x000FFF00        Mask: 0x000000FF
  Shift: >> 20              Shift: (>> 8) & 0xFFF   Shift: & 0xFF
```

```mermaid
flowchart LR
    subgraph "TPixelCM32::m_value (TUINT32, 32-bit)"
        direction LR
        INK["Bits 31..20: ink (12-bit) | Mask: 0xFFF00000 | Range: 0..4095"]
        PAINT["Bits 19..8: paint (12-bit) | Mask: 0x000FFF00 | Range: 0..4095"]
        TONE["Bits 7..0: tone (8-bit) | Mask: 0x000000FF | Range: 0..255"]
        INK --- PAINT --- TONE
    end
```

`toonz/sources/include/tpixelcm.h` 中对位域的构造、读取、写入与常量边界的精确源码实现如下：

| 操作 / 常量 | `TPixelCM32` 方法签名 | 精确位运算 / 返回值 | 源码语义 |
| :--- | :--- | :--- | :--- |
| 默认构造 | `TPixelCM32()` | `m_value(255)` | `ink=0, paint=0, tone=255`（完全透明的纯填充像素） |
| 三元组构造 | `TPixelCM32(int ink, int paint, int tone)` | `(ink << 20) \| (paint << 8) \| tone` | 断言 `0 <= ink < 4096`、`0 <= paint < 4096`、`0 <= tone < 256` |
| 读取 Ink | `int getInk() const` | `m_value >> 20` | 提取高 12 位线稿样式索引 |
| 读取 Paint | `int getPaint() const` | `(m_value >> 8) & 0xFFF` | 提取中 12 位填充样式索引 |
| 读取 Tone | `int getTone() const` | `m_value & 0xFF` | 提取低 8 位抗锯齿混合权重 |
| 写入 Ink | `void setInk(int ink)` | `(m_value & 0x000FFFFF) \| (ink << 20)` | 清除高 12 位后写入新 `ink`，无损保留 `paint` 与 `tone` |
| 写入 Paint | `void setPaint(int paint)` | `(m_value & 0xFFF000FF) \| (paint << 8)` | 清除中 12 位后写入新 `paint`，无损保留 `ink` 与 `tone` |
| 写入 Tone | `void setTone(int tone)` | `(m_value & 0xFFFFFF00) \| tone` | 清除低 8 位后写入新 `tone`，无损保留 `ink` 与 `paint` |
| 最大值常量 | `getMaxInk()` / `getMaxPaint()` / `getMaxTone()` | `4095` / `4095` / `255` | 对应 12-bit 与 8-bit 的无符号上限 |
| 掩码常量 | `getInkMask()` / `getPaintMask()` / `getToneMask()` | `0xfff00000` / `0xfff00` / `0xff` | 用于底层批量位操作与过滤 |
| 纯像素判定 | `isPureInk()` / `isPurePaint()` | `getTone() == 0` / `getTone() == 255` | 渲染快速路径与 Flood Fill 边界判定的核心谓词 |

### 1.2 最大样式数（4096）限制与保留索引语义

由于 `ink` 与 `paint` 字段各占 12 bit，单张 `.tlv` 图像所关联的 `TPalette` 最多支持 $2^{12} = 4096$ 个独立颜色样式（索引范围 $[0, 4095]$）。在 OpenToonz 的色板与上色子系统中，有若干具有特殊系统语义的保留或哨兵索引：

1. **样式 `0`（`color_0`）**：在 `TPalette::TPalette()`（`toonz/sources/common/tvrender/tpalette.cpp`）中固定初始化为 `TPixel32(255, 255, 255, 0)`，不可删除，代表**完全透明/未填充背景**。默认构造的 `TPixelCM32()`（`m_value = 255`）即指向 `paint = 0, tone = 255`。
2. **样式 `1`（`color_1`）**：固定初始化为 `TPixel32(0, 0, 0, 255)`，不可删除，代表**默认黑色主线稿（Ink）**。
3. **哨兵索引 `4095`（`TPixelCM32::getMaxInk()` / `TPixelCM32::getMaxPaint()`）**：
   - 在参考图层上色（Refer Fill）与自动闭合临时桥接（`gapClose`）中，`TRop::putRefImage`（`toonz/sources/common/trop/tropcm.cpp`）将参考线稿临时写入 `ink = 4095`，上色结束后由 `RefImageGuard` 析构函数调用 `TRop::eraseRefInks` 统一清除，避免污染真实线稿。
   - 在矩形框选填色（`AreaFiller::rectFill`）与套索填色（`AreaFiller::strokeFill`）中，`getMaxPaint()`（`4095`）用作边界反转掩码标记。
4. **次大哨兵索引 `4094`（`getMaxInk() - 1` / `getMaxPaint() - 1`）**：在 `toonz/sources/toonzlib/fillutil.cpp` 中被定义为 `const int damInk = TPixelCM32::getMaxInk() - 1;` 用于线稿分段（`InkSegmenter`）的“堤坝”阻断，也用于 `fill.cpp` 中透明色（`paint == 0`）启用 `m_extendFill` 时的临时占位填充色。

### 1.3 设计哲学：为什么在像素级正交解耦 Ink、Paint 与 Tone？

在传统 32-bit RGBA 全彩栅格（`TPixel32`）中，一条黑色抗锯齿线稿的边缘像素是“半透明灰像素”。一旦对其进行区域填色或二次改色，会出现三个工业级痛点：

- **白边（Halo / Fringing）与锯齿**：如果 Flood Fill 在半透明灰像素处停止，填色与线稿之间会出现明显的浅色缝隙；如果强行覆盖半透明像素，则会破坏线稿本身的抗锯齿平滑过渡。
- **线稿与色块耦合导致改色不可逆**：填色与线稿混合为单一 RGBA 值后，无法再单独把“黑线”改成“深棕线”，也无法在保留阴影色块的同时无损擦除填色。
- **整段动画换色成本极高**：在 2D 日本赛璐璐动画制作中，同一个角色在夜晚、黄昏、室内等不同镜头下需要整体调整全套配色（Color Styling）。RGBA 栅格必须逐帧重新渲染或做易失真的色相偏移。

`TPixelCM32` 用极其优雅的 32 位正交编码一举解决了上述全部问题：
- **空间正交解耦**：同一像素可以同时记住自己“属于哪条线稿（`ink`）”以及“底下的区域是什么填充色（`paint`）”。上色时只需调用 `setPaint(newStyleId)`，丝毫不会改动 `ink` 与 `tone`；重染线稿时只需调用 `setInk(newInkId)`，丝毫不会破坏区域 `paint`。
- **单像素亚像素覆盖率（`tone`）**：`tone` 本质上是该像素内 **Paint 占比与 Ink 占比的线性混合权重**（$t = 0$ 表示 100% Ink，$t = 255$ 表示 100% Paint，$0 < t < 255$ 表示抗锯齿边缘过渡）。当上色算法将 `paint` 一直渗透到线稿的抗锯齿边缘像素时，渲染器会在展示阶段用新的 `paint` 颜色与原 `ink` 颜色按 `tone` 重新做精确混合——**天然零白边、零锯齿**。
- **间接寻址（Palette-Linked）**：像素只存 12 位样式 ID，不存具体 RGB 值，使得修改 `.tpl` 色板即可在 $O(1)$ 像素改写成本下实时驱动成百上千帧 `.tlv` 画面换色。

---

## 2. 色板动态查找与抗锯齿渲染混合公式

将 `TRasterCM32` 转换为可显示的 32-bit RGBA 栅格 `TRaster32` 的核心渲染管线分布在 `toonz/sources/common/trop/tropcm.cpp`（`TRop::convert`、`renderRas32`、`computePaletteFx`）与 `toonz/sources/common/trop/quickput.cpp`（`doQuickPutCmapped`）中。

### 2.1 色板预乘查找表（LUT）构建

在进入逐像素扫描循环之前，`TRop::convert`（`toonz/sources/common/trop/tropcm.cpp`）不会在热循环内反复调用虚函数 `palette->getStyle(i)->getAverageColor()`，而是预先分配两个线性查找表（Look-Up Table）：

```cpp
int count  = palette->getStyleCount();
int count2 = std::max({count, TPixelCM32::getMaxInk(), TPixelCM32::getMaxPaint()});
std::vector<TPixel32> paints(count2, TPixel32(255, 0, 0));
std::vector<TPixel32> inks(count2, TPixel32(255, 0, 0));
```

对于每个有效样式索引 $k \in [0, \text{count}-1]$，常规模式下预计算其**预乘 Alpha（Premultiplied RGBA）**颜色：

$$
\mathbf{C}_k = \text{premultiply}\Big(\text{palette}\to\text{getStyle}(k)\to\text{getAverageColor}()\Big) = \big(R_k^{\text{pre}},\, G_k^{\text{pre}},\, B_k^{\text{pre}},\, M_k\big)
$$

其中 `premultiply` 将直通颜色 $(r, g, b, m)$ 转换为 $(\lfloor r \cdot m / 255 \rfloor,\, \lfloor g \cdot m / 255 \rfloor,\, \lfloor b \cdot m / 255 \rfloor,\, m)$。常规渲染下 $\text{inks}[k] = \text{paints}[k] = \mathbf{C}_k$；而在透明检查模式（`transparencyCheck == true`）下，所有非零样式的 `paints[k]` 统一映射为灰色的 `c_transparencyCheckPaint = TPixel32(80, 80, 80, 255)`，`inks[k]` 映射为 `c_transparencyCheckInk = TPixel32::Black`，仅 `paints[0]` 强制设为 `TPixel32::Transparent`。

### 2.2 `TPixelCM32` → `TPixel32` 精确数学混合公式

设输入像素 $P = (i, p, t) = (\text{getInk}(),\, \text{getPaint}(),\, \text{getTone}())$，最大色阶常量 $T_{\max} = \text{TPixelCM32::getMaxTone()} = 255$，查表得到的预乘颜色分别为 $\mathbf{C}_{\text{ink}} = \text{inks}[i]$ 与 $\mathbf{C}_{\text{paint}} = \text{paints}[p]$。

根据 `toonz/sources/common/trop/tropcm.cpp` 与 `toonz/sources/include/tpixelutils.h` 中的 `blend(a, b, num, den)` 定义，输出预乘像素 $\mathbf{C}_{\text{out}}$ 遵循分段混合公式：

$$
\mathbf{C}_{\text{out}}(i, p, t) =
\begin{cases}
\mathbf{C}_{\text{ink}}, & t = 0 \quad (\text{纯线稿，}\texttt{isPureInk()}) \\[6pt]
\mathbf{C}_{\text{paint}}, & t = 255 \quad (\text{纯填充，}\texttt{isPurePaint()}) \\[6pt]
\text{blend}\big(\mathbf{C}_{\text{ink}},\, \mathbf{C}_{\text{paint}},\, t,\, 255\big), & 0 < t < 255 \quad (\text{抗锯齿过渡像素})
\end{cases}
$$

对于抗锯齿过渡像素（$0 < t < 255$），标量路径调用 `toonz/sources/include/tpixelutils.h` 中的整数 `blend` 模板，对 $c \in \{r, g, b, m\}$ 四个通道独立执行线性插值（整数截断）：

$$
C_{\text{out}}^{(c)} = \left\lfloor \frac{(255 - t)\, C_{\text{ink}}^{(c)} + t\, C_{\text{paint}}^{(c)}}{255} \right\rfloor, \qquad c \in \{r, g, b, m\}
$$

在 Windows x64 启用 `USE_SSE2` 的向量化路径中，`tropcm.cpp` 将预乘表额外拷贝为 16 字节对齐的 `TPixelFloat` 数组（`b, g, r, m` 四个 `float`），使用 SSE2 指令并行计算：

$$
\mathbf{C}_{\text{out}} = \text{round\_to\_uint8}\!\left( \frac{(255.0 - t)\,\mathbf{C}_{\text{ink}} + t\,\mathbf{C}_{\text{paint}}}{255.0} \right)
$$

**为何必须在预乘 Alpha 空间进行线性插值？**
当抗锯齿线稿位于未填色区域（即 `paint == 0`，$\mathbf{C}_{\text{paint}} = (0, 0, 0, 0)$）上时，代入上式立即得到：

$$
\mathbf{C}_{\text{out}}(i, 0, t) = \frac{255 - t}{255} \mathbf{C}_{\text{ink}}
$$

RGB 通道与 Alpha 通道 $m$ 按完全相同的比例 $(255 - t)/255$ 衰减，这正是标准预乘 Alpha 的语义，绝不会把透明背景的 RGB 值（例如 `TPixel32(255, 255, 255, 0)` 中的白色）混入线稿边缘产生灰白脏边。而当 `paint` 填充为任意不透明或半透明颜色时，预乘空间下的加权平均自动保证颜色贡献按各自的不透明度正确加权。

### 2.3 视口快速合成（`doQuickPutCmapped`）中的特化分支

在交互视口渲染（`toonz/sources/common/trop/quickput.cpp` 的 `doQuickPutCmapped`）中，渲染器结合 `TRop::CmappedQuickputSettings`（定义于 `toonz/sources/include/trop.h`）直接完成“仿射采样 + CM32 查表 + 背景 Over 合成”：

1. **背景零开销跳过**：当 `t == 0xff && p_valid == 0` 时直接 `continue`，跳过绝大部分空白透明区域。
2. **仅线稿模式（`settings.m_inksOnly == true`）**：忽略 `paint` 通道，在 $0 < t < 255$ 时调用 `antialias(inkColor, 255 - t)`（定义于 `tpixelutils.h`）：
   $$
   \mathbf{C}_{\text{up}}^{(c)} = \left\lfloor \frac{(255 - t)\, C_{\text{ink}}^{(c)}}{255} \right\rfloor, \qquad c \in \{r, g, b, m\}
   $$
3. **透明检查强化边缘（`settings.m_transparencyCheck == true`）**：对过渡像素执行 `t = t / 2`，刻意提高线稿权重以在检查视图中更清晰地暴露未封口缝隙；若 `p_valid == 0` 则强制 `paintColor = TPixel::Transparent`。
4. **墨线/色块高亮检查（Ink Check / Ink#1 Check / Paint Check）**：通过 `m_inkCheckEnabled`、`m_ink1CheckEnabled`、`m_paintCheckEnabled` 覆盖对应样式的 LUT 颜色（优先级：样式 `1` 若被选中且开启常规 Ink Check，则使用 `m_inkCheckColor`，否则服从 `m_ink1CheckColor`）。
5. **最终 Alpha Over 合成**：
   - 若 `colorUp.m == 255`，直接覆写 `*dnPix = colorUp`；
   - 若 `0 < colorUp.m < 255`，调用 `quickOverPix(*dnPix, colorUp)`（`tpixelutils.h` 中的预乘 Porter-Duff Source-Over）：
   $$
   C_{\text{dst}}^{(c)} = \min\!\left(255,\; C_{\text{up}}^{(c)} + \left\lfloor \frac{C_{\text{dn}}^{(c)} (255 - M_{\text{up}})}{255} \right\rfloor\right), \quad c \in \{r, g, b\}
   $$
   $$
   M_{\text{dst}} =
   \begin{cases}
   255, & M_{\text{dn}} = 255 \\[4pt]
   255 - \left\lfloor \dfrac{(255 - M_{\text{dn}})(255 - M_{\text{up}})}{255} \right\rfloor, & M_{\text{dn}} < 255
   \end{cases}
   $$

### 2.4 特殊风格与栅格特效样式（`TColorStyle` / `TRasterStyleFx`）

`TPalette` 中的每个条目都是多态基类 `TColorStyle`（`toonz/sources/include/tcolorstyles.h`）的派生实例（最常见为 `TSolidColorStyle`，定义于 `toonz/sources/include/tsimplecolorstyles.h`）。当色板中包含纹理填充、程序化笔刷等栅格特效样式时，该样式会覆写 `isRasterStyle() == true` 并通过 `getRasterStyleFx()` 返回 `TRasterStyleFx*`。

当 `TRop::convert(..., applyFx = true)` 执行时，完整管线如下（`toonz/sources/common/trop/tropcm.cpp` 中的 `do_convert` → `renderRas32` → `computePaletteFx`）：

```mermaid
flowchart TD
    A["TRop::convert (applyFx = true)"] --> B{"palette->getFxRects()"}
    B --> C["renderRas32(): 扫描 palette 收集 isRasterStyle() 样式到 fxArray"]
    C --> D{"fxArray.empty()?"}
    D -- "Yes (纯实色快速路径)" --> E["TRop::convert(): LUT 查表 + blend()"]
    D -- "No (包含特殊栅格样式)" --> F["克隆输入栅格 _tileIn，调用 computePaletteFx()"]
    F --> G["提取特效 Paint 层: putSinglePaintInRaster() - 写入 mainColor 到 paintLayers[i] 并清零原栅格 paint=0"]
    G --> H["提取特效 Ink 层: putSingleInkInRasterGR8/RGBM() - 写入 (255 - tone) 到 inkLayers[i] 并置原栅格 tone=255"]
    H --> I["do_convert(..., applyFx=false): 渲染剩余常规像素到 rasOut"]
    I --> J["遍历 paintLayers[i]: rfx->compute(params) 并 TRop::over(rasOut, paintLayer, rasOut)"]
    J --> K["遍历 inkLayers[i]: rfx->compute(params) 并 TRop::over() 按先 Paint 后 Ink 顺序叠回 rasOut"]
```

这一“**剥离—常规渲染—离屏计算—分层 Over 叠回**”架构保证了：即使某些样式具有复杂的纹理或模糊外扩（通过 `TRasterStyleFx::getEnlargement(borderIn, borderOut)` 与 `TPalette::getFxRects` 计算输入输出边界膨胀），也不破坏常规实色像素的高速查表路径，且严格保证 Ink 永远压在 Paint 之上。

### 2.5 色板实时联动（Palette-Linked）零重绘原理

在 `TPalette`（`toonz/sources/include/tpalette.h` 与 `toonz/sources/common/tvrender/tpalette.cpp`）中，所有样式统一存储在连续数组：

```cpp
std::vector<std::pair<Page *, TColorStyleP>> m_styles;
```

- `TPalette::getStyle(int index)` 直接以 $O(1)$ 下标访问 `m_styles[index].second.getPointer()`（若 `index` 越界则返回静态红色哨兵 `TSolidColorStyle(TPixel32::Red)` 以警示缺失样式）。
- 当用户在 Palette Viewer 中修改某条样式的颜色（例如调用 `TSolidColorStyle::setMainColor(newColor)`），或时间轴推进触发色板关键帧动画（`TPalette::setFrame(frame)` 更新 `m_styleAnimationTable` 中的插值样式）时，**所有 `.tlv` 帧的 `TRasterCM32` 像素缓冲区完全无需修改**。
- 视口重绘或 `tcomposer` 最终合成时，仅需重新执行一次毫秒级的 `inks[]`/`paints[]` LUT 构建与 `TRop::convert` / `doQuickPutCmapped` 查表渲染，即可完成全序列的实时换色。

---

## 3. Flood Fill（区域上色）算法深潜

OpenToonz 的 CM32 区域上色引擎核心位于 `toonz/sources/include/toonz/fill.h`、`toonz/sources/toonzlib/fill.cpp` 与 `toonz/sources/toonzlib/fillutil.cpp`，由工具层 `toonz/sources/tnztools/filltool.cpp` 统一调度。

### 3.1 `FillParameters` 结构体源码级语义全解

定义于 `toonz/sources/include/toonz/fill.h` 的 `FillParameters` 完整控制了单次上色的全部算法行为：

| 字段名 | 类型 | 默认值 | 源码级语义 |
| :--- | :--- | :--- | :--- |
| `m_styleId` | `int` | `0` | 目标填充样式 ID（`0` 表示透明擦除填充） |
| `m_fillType` | `std::wstring` | `L""` | 工具层传入的填充目标类型：`L"Areas"`、`L"Lines"` 或 `L"Lines & areas"`（`ALL`） |
| `m_emptyOnly` | `bool` | `false` | 选择性填充（Selective）：为 `true` 时，若点击像素已有填色（`getPaint() != 0` 且非擦除/非 Shift），直接中止填充 |
| `m_segment` | `bool` | `false` | 线稿填充模式下是否启用分段模式（调用 `inkSegment` 而非全连通 `inkFill`） |
| `m_minFillDepth` | `int` | `0` | 普通点击时的填充深度（范围 `0..15`），控制抗锯齿边缘的 `tone` 渗透阈值 |
| `m_maxFillDepth` | `int` | `0` | 按住 Shift 点击（`m_shiftFill == true`）时的最大填充深度（范围 `0..15`） |
| `m_shiftFill` | `bool` | `false` | 是否处于 Shift 增强填充模式；若点击像素已是目标色且开启此项，会先用 `m_maxFillDepth` 擦除为 `0` 再重填 |
| `m_p` | `TPoint` | `(0, 0)` | 栅格像素坐标系下的种子点击坐标 |
| `m_palette` | `TPalette *` | `nullptr` | 非空时启用 **Autopaint Lines** 功能：填色触及相邻墨线时自动将带 Autopaint 标志的墨线染成目标色 |
| `m_prevailing` | `bool` | `true` | 线稿渗透优先标志：允许填色向纯线稿（`tone == 0`）内部最多延伸 10 像素（在矩形/套索边界恢复填色时关闭以允许贴边回退） |
| `m_defRegionWithPaint` | `bool` | `DEF_REGION_WITH_PAINT` | 是否将不同 `paint` 颜色的交界也视为封闭区域边界（源自全局首选项 `DefRegionWithPaint`） |
| `m_usePrevailingReferFill` | `bool` | `USE_PREVAILING_REFER_FILL` | 参考图层上色时是否允许填充色渗透至参考线稿（`ink == 4095`）下方 |
| `m_extendFill` | `bool` | `false` | 是否启用狭缝延伸填充（`extendFill` / `extendInk2InkFill` / `extendNormalFill`），自动补填锐角尖端残余像素 |

### 3.2 扫描线种子填充（Scanline Flood Fill）主循环

`fill(const TRasterCM32P &r, const FillParameters &params, TTileSaverCM32 *saver, const TRaster32P &Ref)`（`toonz/sources/toonzlib/fill.cpp`）采用**非递归显式栈扫描线算法**，核心种子结构为：

```cpp
class FillSeed {
public:
  int m_xa, m_xb; // 父扫描线已填充区间的左右端点 [xa, xb]
  int m_y, m_dy;  // 父扫描线行号 y 与垂直推进方向 dy ∈ {+1, -1}
};
```

主循环的关键机制如下：

1. **RAII 参考图层注入**：通过 `RefImageGuard refGuard(r, Ref);`（`toonz/sources/include/toonz/fill.h`），若存在参考图层或自动闭合桥接线，`RefImageGuard` 构造时调用 `TRop::putRefImage` 将参考像素以 `ink = 4095` 临时写入 `r`，并在函数返回（无论正常结束还是提前退出）时由析构函数自动调用 `TRop::eraseRefInks` 擦除，确保 Undo 内存与原始线稿均不受污染。
2. **Fill Depth 映射与阈值化**：将 UI 层的 `fillDepth`（$d \in [0, 15]$）经 `adjustFillDepth(d)` 映射为 8-bit 阈值：
   $$
   \tau = ((15 - d) \ll 4) \mid (15 - d) = 17 \times (15 - d) \in \{255, 238, \dots, 17, 0\}
   $$
   随后在垂直扫描扩展时，通过 `threshTone(pix, \tau)` 对像素 `tone` 做上限钳制：
   $$
   \tilde{t}(pix) =
   \begin{cases}
   255, & \tau < 255 \land \text{tone}(pix) > \tau \\
   \text{tone}(pix), & \text{otherwise}
   \end{cases}
   $$
   当 $d$ 越大时，$\tau$ 越小，越多半透明抗锯齿边缘像素会被视为“高 `tone` 填充区”，从而允许填色更深地切入抗锯齿边缘；反之当 $d = 0$ 时 $\tau = 255$，严格保留原始 `tone` 梯度。
3. **初始化与栈推进**：
   - 先对点击行调用 `fillRow(r, p, xa, xb, ...)`，再向 `std::stack<FillSeed> seeds` 同时压入向上（`dy = +1`）与向下（`dy = -1`）两个初始种子。
   - 弹出种子 `(xa, xb, oldy, dy)` 后，定位到目标行 `y = oldy + dy`，通过增量步进 `line += (y - lasty) * wrap` 直接移动行指针。
   - 遍历 `x ∈ [xa, xb]`，判断垂直连通条件：
     ```cpp
     if (pixPaint != paint && tone <= oldtone && tone != 0 &&
         (pixPaint == paintAtClickedPos || !defRegionWithPaint) &&
         (pixPaint != pix->getInk() || pixPaint == paintAtClickedPos))
     ```
     核心不变量 `tone <= oldtone && tone != 0` 保证了垂直扩散**只能从高 `tone`（区域内部）走向低 `tone`（线稿边缘），绝不反向跨越线稿波谷穿透到线稿另一侧**！
4. **U 型折返与子段合并**：
   - 触发新区间 `[xc, xd]` 后，若左端超出父区间（`xc < xa`），压入反向种子 `(xc, xa - 1, y, -dy)`；若右端超出（`xd > xb`），压入反向种子 `(xb + 1, xd, y, -dy)`，从而处理凹多边形与 U 型回绕。
   - 同方向 `dy` 的相邻区间通过 `if (oldxd >= xc - 1) oldxd = xd;` 合并为连续大段再入栈，大幅减少栈空间占用与重复扫描。

### 3.3 `fillRow` 抗锯齿边缘渗透：为何绝不产生白边也不穿透细线？

传统 Flood Fill 面对抗锯齿线稿时极易产生白边或击穿 1 像素半透明细线。`fillRow`（`toonz/sources/toonzlib/fill.cpp`）通过一套精妙的 **Tone 梯度波谷检测与回退算法** 完美解决该问题：

1. **向右 / 向左单调递减扫描**：从种子 `pix0` 出发，维护前一个像素的 `oldtone` 与当前 `tone`。
   - 遇到 `pix->getPaint() == paint`、`tone == 0`（到达纯线稿核心）或不同色块边界（`defRegionWithPaint`）立即停止。
   - **关键波谷判定**：一旦检测到 `tone > oldtone`（说明 `tone` 在下降到某个局部极小值后又开始回升——即正在**离开抗锯齿线稿核心、滑向线稿另一侧**！）：
     - 若处于 `prevailing` 模式且当前像素非纯填充且 `ink != paint`，直接 `break`；
     - 否则执行回退循环（`while (pix != pix0)` 往回退），回退到局部最低 `tone` 像素之前（同时检查上下邻居 `upPix->getTone() > pix->getTone() && downPix->getTone() > pix->getTone()`，确保不误伤 1 像素细线核心），从而精确止步于线稿中轴，既完全填满朝向本侧的全部抗锯齿过渡像素（消除白边），又绝不溢出到线稿背面。
2. **纯线稿内 10 像素 `prevailing` 渗透**：若停止在 `tone == 0` 且 `prevailing == true`，`fillRow` 会继续向纯线稿内部最多探索 10 像素（`tmp_limit = pix + 10`），只要 `tone == 0` 且 `ink` 样式一致（`preVailingInk == oldPrevailingInk`），就顺带把这些纯线稿像素的 `paint` 字段也设为目标色——因为 `tone == 0` 时渲染只显示 `ink` 颜色，这样做视觉上完全无副作用，却能防止后续擦除或微调线稿时露出未上色的底洞。
3. **Autopaint Lines 联动**：写入 `pix->setPaint(paint)` 时，若 `palette != nullptr && pix->isPurePaint() && paint != 0`，则通过 `getNeighborInks` 检查上下左右 4 邻域墨线像素；若邻接墨线样式带有 Autopaint 标记（`palette->getStyle(ink)->getFlags() != 0`），立即调用 `inkFill(r, pInk, paint, 0, saver)`（8 连通 DFS）将整条自动上色线稿同步染为 `paint`。
4. **狭缝延伸填充（`extendFill`）**：当 `params.m_extendFill == true` 且扫描线在行 `y` 上未能填出纯填充像素（`!filled`）时，调用 `extendFill`：针对 Autopaint 线稿与普通线稿夹角调用 `extendInk2InkFill`，针对普通锐角夹角调用 `extendNormalFill`（基于 4/8 邻域 `hasValidNeighbors` 约束，防止泄漏出狭缝），自动补齐抗锯齿锐角尖端的微小留白。

### 3.4 工具层交互模式调度（Normal / Rectangular / Freehand / Polyline）

`toonz/sources/tnztools/filltool.cpp` 将 4 种交互几何模式与 3 种填充类型映射到 `fill.cpp` / `fillutil.cpp` 的不同底层算法：

| 交互模式（`m_fillType`） | 底层核心类 / 函数 | 核心算法机制 |
| :--- | :--- | :--- |
| **`NORMALFILL` (`L"Normal"`)** | `doRefFill` → `fill()` / `inkFill()` / `inkSegment()` | 单点或拖拽连续触发：`AREAS` 调用扫描线 `fill()`；`LINES` 在 `m_segment==false` 时调用 8 连通 `inkFill()`，在 `m_segment==true` 时调用基于 `SkeletonLut` 的 `inkSegment()`（在交叉点架设 `damInk = 4094` 堤坝阻断）；`ALL` 依次执行两者。 |
| **`RECTFILL` (`L"Rectangular"`)** | `AreaFiller::rectFill` / `rectFastFill`（`fillutil.cpp`） | **边界反转屏蔽法**：提取选区 `ras` 并克隆 `backupRas`；沿选区四条非图像边缘以哨兵色 `getMaxPaint()`（`4095`）向内做 Flood Fill，所有触及选区边框的开放区域被标记为 `4095`；最后逐像素调用 `processPixel(..., invert=true)`，仅对**未被 `4095` 标记的完全闭合内部区域**写入目标色，并恢复外部像素。 |
| **`FREEHANDFILL` (`L"Freehand"`)** 与 **`POLYLINEFILL` (`L"Polyline"`)** | `AreaFiller::strokeFill`（`fillutil.cpp`） | **矢量轮廓求交 + 外部屏蔽法**：将手绘/折线轮廓 `TStroke` 沿路径调用 `fillOutsideOfStroke` 填涂哨兵色 `4094`；将 `stroke` 放入临时 `TVectorImage` 并 `findRegions()`；对闭合区域调用 `fillRegionExcept` 按扫描线求交将非 `4094` 像素标记为 `4095`；最后由 `processPixel(..., invert=false)` 仅对 `4095` 区域执行上色。 |

```mermaid
flowchart TD
    UI["FillTool::leftButtonDown / leftButtonUp (filltool.cpp)"] --> MODE{"m_fillType 模式分支"}
    MODE -- "Normal" --> REF1["buildFillInfo() / computeRefImgsIfNeeded() 生成 Refer / gapClose 参考图 refImg"]
    REF1 --> DOREF["doRefFill()"]
    DOREF --> FT{"m_fillType (Areas / Lines / All)"}
    FT -- "Areas / All" --> CMFILL["fill(ras, params, &tileSaver, refImg) - RefImageGuard 注入 ink=4095"]
    CMFILL --> LOOP["std::stack(FillSeed) 扫描线主循环"]
    LOOP --> FROW["fillRow(): Tone 梯度波谷回退 + prevailing 10px 渗透 + Autopaint 4邻域 inkFill + extendFill"]
    FROW --> GUARD["RefImageGuard 析构: TRop::eraseRefInks() 清除 ink=4095"]
    FT -- "Lines / All" --> LMODE{"m_segment?"}
    LMODE -- "false" --> INKFILL["inkFill(): 8-连通 DFS 重染同色墨线"]
    LMODE -- "true" --> INKSEG["inkSegment(): 骨架交叉点架设 damInk=4094 分段重染"]

    MODE -- "Rectangular" --> ARECT["AreaFiller::rectFill() - 四边哨兵 4095 屏蔽 + processPixel(invert=true)"]
    MODE -- "Freehand / Polyline" --> ASTROKE["AreaFiller::strokeFill() - fillOutsideOfStroke(4094) + findRegions() + fillRegionExcept(4095) + processPixel(invert=false)"]
```

---

## 4. 区域自动闭合（Autoclose / Gap Closing）算法

OpenToonz 代码库中存在两套同名类 `TAutocloser`：
- `toonz/sources/include/tautoclose.h` + `toonz/sources/common/trop/tautoclose.cpp`：早期的 `trop` 基础实现，仅支持朴素 $O(N^2)$ 端点配对与 `drawSegment` 直线绘制。
- `toonz/sources/include/toonz/autoclose.h` + `toonz/sources/toonzlib/autoclose.cpp`：现代生产级 `toonzlib` 实现，引入了 `AutocloseSettings` 参数结构体、动态空间哈希网格加速、Autopaint 线稿忽略（`m_autoPaintStyles`）、`DEF_REGION_WITH_PAINT` 拓扑修剪（`closeSegment`）以及线程安全的静态线段缓存（`TAutocloser::m_cache`，上限 `MAX_CACHE_SIZE = 50` 帧）。

以下以生产级 `toonz/sources/toonzlib/autoclose.cpp` 为主干展开完整算法解析。

### 4.1 二值工作栅格构建与边界剥离骨架化（Skeletonization）

1. **带哨兵边框的字节栅格 `fillByteRaster`**：
   为输入 `TRasterCM32P`（尺寸 $L_x \times L_y$）分配四周各扩充 2 像素的 `TRasterGR8P`（尺寸 $(L_x + 4) \times (L_y + 4)$），每个字节的各个 bit 承担不同状态标记：
   - **Bit 0 (`0x01`)**：当前骨架/墨线存活标志（`isInk`）；
   - **Bit 1 (`0x02`)**：原始输入墨线标志（所有 `tone != 255` 的像素初始化为 `3 = 0x03`，用于 `notInsidePath` 判定桥接线是否完全落于原墨线内部）；
   - **Bit 2 (`0x04`)**：边界绕行标记（`circuitAndMark`）；
   - **Bit 3 (`0x08`)**：已记录端点标志；
   - **Bit 4 (`0x10`)**：方向计算 DFS 访问标记（`visitPix`）；
   - **Bit 6 (`0x40`)**：已生成的闭合桥接线段标记（`drawInByteRaster` 写入 `0x41`）；
   - **Bit 7 (`0x80`)**：图像外围 1 像素哨兵围栏（初始化为 `131 = 0x83 = 0x80 | 0x02 | 0x01`），防止射线探测（`exploreRay`）把图像边框误判为真实墨线。

2. **查表驱动的迭代细化（`skeletonize`）**：
   利用 `toonz/sources/toonzlib/skeletonlut.h` 中的 8 邻域查表（`neighboursCode` 将周围 8 像素的 Bit 0 打包为 8-bit 编码 `0..255`）：
   - `findSeeds` 扫描所有未标记边界墨水像素（`notMarkedBorderInk`），查 `FirstPreseedTable[code]` 寻找首个轮廓跟踪种子（孤立单像素 `preseed == 8` 直接记为端点），并用 `circuitAndMark` 沿 `NextPointTable` 标记整条封闭边界。
   - `erase` 循环调用 `circuitAndCancel` 沿轮廓剥离外层像素：若当前像素满足 `ConnectionTable[neighboursCode(previous)]`（删除后不破坏局部 8 连通性），则清除其 Bit 0（`eraseInk`）；当轮廓跟踪步进方向发生 180° 折返（`displ == prewalker`）时，说明抵达单像素细线末端，将其坐标压入 `endpoints` 向量。

### 4.2 缺口方向估计与两阶段端点配对策略

获取全部骨架端点后，`findMeetingPoints` 首先将参数角度 `m_spotAngle`（默认 `60.0°`，表示半角）转换为弧度，并迭代执行**两阶段匹配**，直至不再产生新的闭合线段：

1. **局部骨架回溯切向估计（`calculateWeightAndDirection`）**：
   对每个端点 $p_0$，调用 `visitEndpoint` → `visitPix` 沿骨架内部递归遍历最多 `m_closingDistance`（默认 `30` 像素）步，累加相对于 $p_0$ 的位移向量，得到平均内部偏移 $\bar{\mathbf{d}} = \frac{1}{N_{\text{visited}}} \sum \mathbf{d}_k$。由于 $\bar{\mathbf{d}}$ 指向线稿内部，取其反方向即可得到缺口向外延伸的预测目标点：
   $$
   p_1 = p_0 - \bar{\mathbf{d}}
   $$
   并将 $p_1$ 裁剪到图像边界 $[0, L_x] \times [0, L_y - 1]$ 内，构成有向端点 `Segment(p_0, p_1)`。

2. **阶段一：端点对端点匹配（`spotResearchTwoPoints`）**：
   - **空间加速策略**：当端点数 $< 60$ 时直接走暴力 $O(N^2)$ 匹配；当端点数 $\ge 60$ 时启用**动态密度空间哈希网格**，按目标每格 8 个端点计算单元格边长：
     $$
     \text{CELL\_SIZE} = \text{clamp}\!\left(\left\lfloor \sqrt{\frac{8.0}{\rho}} \right\rfloor,\; \max\!\left(5, \frac{D}{4}\right),\; \min\!\left(50, \max\!\left(2D, \frac{\max(L_x, L_y)}{10}\right)\right)\right)
     $$
     其中 $\rho = N_{\text{endpoints}} / (L_x L_y)$，$D = \text{m\_closingDistance}$（若端点数 $> 500$ 则额外缩放 $2/3$）。搜索半径为 `cellRadius = (D + CELL_SIZE - 1) / CELL_SIZE`。
   - **四重几何与拓扑判据**：对候选端点对 $(p, q)$，仅当以下 4 个条件**同时成立**时才生成闭合线段：
     1. **欧氏距离阈值**：$\|p - q\|^2 \le D^2$（且快速包围盒 $|p_x - q_x| \le D, |p_y - q_y| \le D$）。
     2. **双扇区三角形相交（`exploreTwoSpots`）**：以 $p \to p_1$ 和 $q \to q_1$ 为中轴，各向左右旋转半角 $\theta_{\text{lim}} = \text{m\_spotAngle} / 10$（限制在 $0^\circ \sim 36^\circ$），构造左右两个三角形扇区，调用 `intersect_triangle` 检验两端的视锥是否相交——确保两个缺口“迎面相对”。
     3. **非路径内部（`notInsidePath(p, q)`）**：沿 $p \to q$ 做 Bresenham 采样，确认至少存在一个像素的 Bit 1（原始墨线）为 `0`，防止在粗线稿内部重复连线。
     4. **中间无阻挡（`!hasInkBetween(p, q)`）**：沿 $p \to q$ 统计非零字节数，若超过 2 个（即除两端点外中间还穿过其他线稿），则拒绝连接。

3. **阶段二：端点对线条匹配（`spotResearchOnePoint`）**：
   用于闭合“T 型缺口”（一条线稿的末端靠近另一条连续线稿的侧壁）。对尚未闭合的每个有向端点 `s = (p_0, p_1)`，调用 `exploreSpot`：
   - 首先沿主方向 $p_0 \to p_1$ 发射射线 `exploreRay`；
   - 若未命中，则以步进角 $\alpha = \text{m\_spotAngle} / \text{m\_aut\_spot\_samples}$ 交替向 $+\alpha$ 与 $-\alpha$ 方向旋转射线做扇形扫描；
   - `exploreRay` 使用 `EXPLORE_RAY_ISTR` 宏：先离开自身墨线（`inside_ink` 从 `1` 变为 `0`），随后击中第一个非边界哨兵的墨线像素（`(*br & 0x1) && !(*br & 0x80)`）即返回交点 $p$，经 `notInsidePath` 验证后生成闭合段 $(p_0, p)$ 并写入字节栅格（`drawInByteRaster`）。

4. **Autopaint 线稿过滤**：若 `AutocloseSettings::m_ignoreAPInks == true`，`TAutocloser::compute` 会在返回前剔除任意端点落在 `m_autoPaintStyles` 集合中的闭合段，防止自动上色色界线被错误封口。

### 4.3 闭合桥接线段写入与无损原线稿保护

`TAutocloser::Imp::draw` 将计算出的 `closingSegmentArray` 写入 `TRasterCM32P`，分为两种写入模式，两者均严格遵守**不破坏原有线稿与已有填充色**的原则：

1. **标准模式（`drawSegment`）**：使用整数 Bresenham 宏 `DRAW_SEGMENT` 遍历线段像素，核心写入宏为：
   ```cpp
   #define SET_INK \
     if (buf->getTone() == buf->getMaxTone()) \
       *buf = TPixelCM32(inkIndex, buf->getPaint(), 255 - opacity);
   ```
   **无损保护机制**：仅当像素为纯填充（`tone == 255`）时才写入闭合墨线，因此遇到原线稿像素（`tone < 255`）时直接跳过，绝不覆盖原线稿；同时保留 `buf->getPaint()` 不变，且通过 `255 - opacity` 精确控制闭合线的透明/色阶权重（`opacity = 255` 时写入 `tone = 0` 的实心墨线）。

2. **色块边界感知模式（`closeSegment`，当 `DEF_REGION_WITH_PAINT == true`）**：
   先用标准 Bresenham 仅在 `pix->isPurePaint()` 处写入 `ink` 与 `tone = 255 - opacity`，记录所有新写入像素 `paintedPoints`；随后执行**两遍 8 邻域连通性修剪**（`buildPaintnInkNeighborPattern` + 256 项 `connectivity_lut[256]` 查表）：若某个桥接像素移除后不影响周围线稿与色块的封闭连通性（`connectivity_lut[pattern] == 1`），则将其还原为 `TPixelCM32(0, pix->getPaint(), 255)`，从而消除斜线阶梯上的多余像素，使闭合线极度精简。

3. **临时闭合（Gap Close in Fill Tool）与永久闭合的协同**：
   - **永久闭合**（如 Cleanup / Edit → Close Gaps）：直接将 `TAutocloser` 作用于目标帧的 `TRasterCM32P`，写入用户指定的 `inkIndex`。
   - **临时闭合**（Fill Tool 开启 Gap Closing）：由 `toonz/sources/tnztools/filltool.cpp` 中的 `gapClose()` 执行：
     1. 克隆当前栅格 `TRasterCM32P tnzRas = raux->clone();`（若开启 Refer Fill 则先叠入参考图）；
     2. 以哨兵样式 `inkIndex = TPixelCM32::getMaxInk()`（`4095`）在克隆栅格上运行 `TAutocloser::exec()`；
     3. 通过 `TRop::quickPut(ras, tnzRas, palette, TAffine(), putSetting)`（其中 `putSetting.m_inksOnly = true`）将闭合线投影至临时 `TRaster32P` 参考图 `refImg`；
     4. 传入 `fill(ras, params, &tileSaver, refImg)`，借助 `RefImageGuard` 在上色瞬间将临时闭合线作为 `ink = 4095` 注入，填色完毕后自动 `eraseRefInks` 彻底抹除——**用户得到完美封口的上色结果，而原 `.tlv` 线稿保持 100% 纯净无损**。

```mermaid
flowchart LR
    A["输入 TRasterCM32P"] --> B["fillByteRaster(): 四周 +2px 扩展, 边界哨兵 0x83, 墨线 0x03"]
    B --> C["skeletonize(): SkeletonLut 8邻域查表剥离 + 提取端点"]
    C --> D["calculateWeightAndDirection(): visitPix 回溯估计缺口延伸方向 p1 = p0 - d_avg"]
    D --> E["阶段一: spotResearchTwoPoints() - 动态空间哈希网格 + 距离/双锥相交/无阻挡判定"]
    E --> F["阶段二: spotResearchOnePoint() - exploreSpot/exploreRay 扇形射线撞击墨线"]
    F --> G{"m_ignoreAPInks?"}
    G -- "Yes" --> H["剔除落在 m_autoPaintStyles 上的线段"]
    G -- "No" --> I{"写入模式"}
    H --> I
    I -- "永久闭合 / drawSegment" --> J["Bresenham SET_INK: 仅写入 tone==255 像素, 保留 paint"]
    I -- "DEF_REGION_WITH_PAINT / closeSegment" --> K["Bresenham 写线 + 两遍 connectivity_lut[256] 修剪"]
    I -- "FillTool 临时闭合 gapClose()" --> L["克隆栅格写入 ink=4095 -> quickPut(inksOnly) -> RefImageGuard 填色后自动 eraseRefInks"]
```

---

## 5. 精确源码映射表与工程实践

### 5.1 核心源码映射表

| 模块 | 文件路径（相对于仓库根） | 核心类 / 结构体 | 关键函数 / 常量签名 | 核心职责 |
| :--- | :--- | :--- | :--- | :--- |
| 像素位域 | `toonz/sources/include/tpixelcm.h` | `TPixelCM32` | `getInk()`, `getPaint()`, `getTone()`, `setInk()`, `setPaint()`, `setTone()`, `isPureInk()`, `isPurePaint()`, `getMaxInk()` (`4095`) | 12+12+8 bit 紧凑位域封装与边界掩码 |
| 栅格容器 | `toonz/sources/include/trastercm.h` | `TRasterCM32`, `TRasterCM32P` | `typedef TRasterT<TPixelCM32> TRasterCM32` | CM32 栅格智能指针与行内存管理 |
| 色板系统 | `toonz/sources/include/tpalette.h`<br>`toonz/sources/common/tvrender/tpalette.cpp` | `TPalette`, `TPalette::Page` | `getStyle(int index)`, `getStyleCount()`, `getFxRects()`, `setFrame(int frame)` | 样式数组 `m_styles` 管理、保留色 `0/1`、色板动画与特效边界 |
| 颜色样式 | `toonz/sources/include/tcolorstyles.h`<br>`toonz/sources/include/tsimplecolorstyles.h`<br>`toonz/sources/common/tvrender/tcolorstyles.cpp`<br>`toonz/sources/common/tvrender/tsimplecolorstyles.cpp` | `TColorStyle`, `TRasterStyleFx`, `TSolidColorStyle` | `getAverageColor()`, `getMainColor()`, `isRasterStyle()`, `getRasterStyleFx()`, `getFlags()` | 多态颜色样式接口、栅格特效扩展与 Autopaint 标志位 |
| 像素混合 | `toonz/sources/include/tpixelutils.h` | 模板函数集 | `blend(a, b, num, den)`, `antialias(a, num)`, `overPix()`, `quickOverPix()` | 线性插值、抗锯齿缩放与预乘 Alpha Over 合成 |
| CM32 渲染 | `toonz/sources/include/tropcm.h`<br>`toonz/sources/common/trop/tropcm.cpp` | `TPixelFloat` (SSE2) | `TRop::convert()`, `renderRas32()`, `computePaletteFx()`, `TRop::putRefImage()`, `TRop::eraseRefInks()` | CM32→RGBA32 查表转换、SSE2 向量化、特效分层合成、参考图注入/擦除 |
| 视口合成 | `toonz/sources/include/trop.h`<br>`toonz/sources/common/trop/quickput.cpp` | `TRop::CmappedQuickputSettings` | `doQuickPutCmapped()`, `TRop::quickPut()` | 16-bit 定点数仿射采样 + CM32 查表 + 检查视图 + 背景 Over |
| 上色引擎 | `toonz/sources/include/toonz/fill.h`<br>`toonz/sources/toonzlib/fill.cpp` | `FillParameters`, `FillSeed`, `RefImageGuard` | `fill()`, `fillRow()`, `adjustFillDepth()`, `threshTone()`, `extendFill()`, `inkFill()`, `fillHoles()` | 扫描线种子填充、Tone 波谷回退、Autopaint 联动、狭缝延伸 |
| 区域/分段上色 | `toonz/sources/toonzlib/fillutil.cpp` | `AreaFiller`, `FullColorAreaFiller` | `AreaFiller::rectFill()`, `rectFastFill()`, `strokeFill()`, `processPixel()`, `inkSegment()` | 矩形/套索反转屏蔽填色、线稿骨架分段重染 |
| 工具层调度 | `toonz/sources/tnztools/filltool.h`<br>`toonz/sources/tnztools/filltool.cpp` | `FillTool`, `RasterFillUndo` | `doRefFill()`, `gapClose()`, `FillTool::leftButtonDown()`, `leftButtonDrag()` | 4 种几何模式分发、Undo 瓦片记录与临时自动闭合集成 |
| 自动闭合 | `toonz/sources/include/toonz/autoclose.h`<br>`toonz/sources/toonzlib/autoclose.cpp`<br>`toonz/sources/toonzlib/skeletonlut.h` | `TAutocloser`, `AutocloseSettings`, `TAutocloser::Imp` | `compute()`, `draw()`, `skeletonize()`, `findMeetingPoints()`, `spotResearchTwoPoints()`, `spotResearchOnePoint()`, `closeSegment()`, `drawSegment()` | 骨架细化、动态空间哈希配对、射线搜索、连通性修剪与线段缓存 |
| 早期自动闭合 | `toonz/sources/include/tautoclose.h`<br>`toonz/sources/common/trop/tautoclose.cpp` | `TAutocloser` (`trop`) | `compute()`, `skeletonize()`, `findMeetingPoints()` | `trop` 层早期基础版自动闭合实现 |

### 5.2 性能热点与工程优化剖析

1. **热循环外提 LUT 预计算与分支预测**：
   在 `TRop::convert` 与 `doQuickPutCmapped` 中，所有 `TPalette::getStyle(i)->getAverageColor()` 虚函数调用与 `premultiply()` 乘法均被外提至循环前的栈/堆数组 `inks[]` 与 `paints[]`（最多 4096 项，占 $4096 \times 4 = 16\text{ KB}$，可完全驻留于 CPU L1 数据缓存）。像素循环中通过 `switch (tt)`（`case 255` / `case 0` / `default`）将占整帧画面 90% 以上的纯填色与纯线稿像素导向零算术开销的直接查表拷贝，仅对极少数抗锯齿边缘像素执行 `blend`。
2. **SSE2 128-bit 向量化混合**：
   在 `tropcm.cpp` 的 `USE_SSE2` 路径中，4 个颜色通道被打包为 16 字节对齐的 `TPixelFloat`，单条 `_mm_mul_ps` / `_mm_add_ps` / `_mm_div_ps` 同时计算 $B, G, R, M$ 四个通道的插值，再通过 `_mm_cvtps_epi32` → `_mm_packs_epi32` → `_mm_packus_epi16` → `_mm_cvtsi128_si32` 将 4 个 32-bit 浮点无分支打包写回 32-bit `TPixel32`。
3. **`wrap` 跨度指针步进与定点数仿射增量**：
   - `fill.cpp` 主循环使用 `line += (y - lasty) * wrap` 直接基于行步长偏移指针，避免每次循环重新调用 `r->pixels(y)`；
   - `doQuickPutCmapped` 使用 `PADN = 16`（16.16 定点数）预计算逆仿射矩阵步进 `deltaXL`、`deltaYL`，内层像素循环仅用两次整数加法与右移（`xL += deltaXL; int xI = xL >> 16;`）完成坐标采样，彻底消除浮点乘加与取整开销。
4. **局部脏瓦片撤销（`TTileSaverCM32`）与自闭合缓存**：
   - 扫描线填充与画线操作通过 `saver->save(TRect(xa, p.y, xb, p.y))` 仅按需备份受修改扫描线触及的固定尺寸 Tile，而非深拷贝整张高清 `.tlv` 栅格；
   - `TAutocloser::m_cache` 在 `toonz/sources/include/toonz/autoclose.h` 中以图片 ID（结合 `FillOnlySavebox` 标志后缀 `"s"`）为键缓存计算好的闭合线段，配合 `std::mutex` 与 50 帧容量上限，避免用户在同一帧连续多次点击填色时重复执行耗时的骨架细化与端点匹配。
