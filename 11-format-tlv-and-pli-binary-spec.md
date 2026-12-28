# OpenToonz `.tlv` 与 `.pli` 二进制文件格式规范

> **文档定位**：本文档面向二进制解析器开发者（如 Python 解析库 `pyopentoonz`），对 OpenToonz 的 **Toonz Raster（`.tlv` / `.tzp` / `.tzu` / `.plt`）** 与 **Toonz Vector（`.pli`）** 两大核心专用格式进行逐字节、源码实证级的二进制规范定义。所有魔数、偏移量、结构体布局、枚举值与压缩算法均直接核验自 `/home/changjyue/projects/OpenToonz` 源码树及仓库内真实 `.pli` 样本。

---

## 1. 格式体系总览与架构对比

OpenToonz 在二维动画生产管线中同时支持**光栅色图（Colormap Raster）**与**多帧矢量（Vector Level）**两类专用电平（Level）格式，底层存储架构截然不同：

| 格式扩展名 | 内部模块 | 容器架构 | 帧结构 | 像素 / 几何编码 | 压缩算法 | 调色板存储 | 核心源码入口 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`.tlv`** | `image/tzl` | 原生自定义二进制容器（TZL） | 单文件多帧（含 Frame Table 与 Icon Table） | 32-bit `TPixelCM32`（12-bit Ink + 12-bit Paint + 8-bit Tone） | **Raw LZO1X-1**（外挂 `lzocompress` / `lzodecompress`，头部附 12B `Header`） | 伴随 XML 文件 **`.tpl`**（以及可选历史文件 `.hst`） | `toonz/sources/image/tzl/tiio_tzl.cpp` |
| **`.tzp` / `.tzu`** | `image/tzp` | 标准 **TIFF 扩展**（libtiff + 自定义 Tag `34750..34753`） | 单文件单帧（旧版 Toonz 4.x 序列帧） | 16-bit CM16（`4+7+5` 或旧版 4.1 `4+4+5`）或 32-bit CM24（`8+8+8`） | `COMPRESSION_LZW` 或自定义 **`COMPRESSION_TOONZ1`（32881）** RLE | 伴随单行 TIFF **`.plt`** 文件（或内嵌 Tag 元信息） | `toonz/sources/image/tzp/tiio_tzp.cpp`、`toonzrle.cpp` |
| **`.plt`** | `image/tzp` | 标准 **TIFF 扩展**（高度 `h=1` 的 RGB/RGBA 扫描行） | 单文件调色板 | 32-bit RGBA / ABGR 色表 + `TOONZCOLORNAMES` AVL 树编码 | 标准 TIFF 压缩 | 本身即为 `.tzp`/`.tzu` 调色板 | `toonz/sources/image/tzp/tiio_plt.cpp` |
| **`.pli`** | `image/pli` | 原生 **Chunk Tag 流**（魔数 `PLIM`） | 单文件多帧（按 `IMAGE_BEGIN_GOBJ` / `IMAGE_GOBJ` 分帧） | 差分量化二次贝塞尔曲线（`THICK_QUADRATIC_CHAIN/LOOP_GOBJ`）+ 8-bit 厚度 | 变宽动态整数（8/16/32-bit 原码符号位 `SET_DATA_*_CNTRL`）+ 差分编码 | **内嵌**于文件头后的全局 `GROUP_GOBJ(PALETTE)`（包含多个 `STYLE_NGOBJ`） | `toonz/sources/image/pli/pli_io.cpp`、`tiio_pli.cpp` |

### 1.1 顶层二进制布局对比图

```mermaid
flowchart LR
    subgraph TLV[".tlv (TZL v14/v15 原生多帧容器)"]
        direction TB
        T1["File Header<br/>Magic(8B) + Creator(40B) + HeaderBody(28B)"]
        T2["Frame 1 Chunk<br/>Savebox(16B) + BufSize(4B) + DPI(16B) + CodecHdr(12B) + LZO1X Stream"]
        T3["Icon 1 Chunk<br/>IconLx/Ly(8B) + BufSize(4B) + CodecHdr(12B) + LZO1X Stream"]
        T4["... Frame N & Icon N Chunks (可能含增量写入空洞) ..."]
        T5["Frame Offset Table (@offsetTablePos)<br/>N x (FrameNum + Suffix + Offset + Length)"]
        T6["Icon Offset Table (@iconOffsetTablePos)<br/>N x (FrameNum + Suffix + Offset + Length)"]
        T1 --> T2 --> T3 --> T4 --> T5 --> T6
    end

    subgraph PLI[".pli (PLIM 多帧矢量 Chunk 流)"]
        direction TB
        P1["File Header<br/>Magic 'PLIM'(4B) + Ver(2B) + Creator(2+NB) + FileLen(4B) + Frames(2B) + AutoClose(3B)"]
        P2["Global Metadata Tags<br/>TEXT(历史记录) + STYLE_NGOBJ x K + GROUP_GOBJ(PALETTE)"]
        P3["Frame 1 Stream<br/>IMAGE_BEGIN_GOBJ -> SET_DATA_* / PRECISION_SCALE / COLOR / OUTLINE / THICK_QUADRATIC_* / INTERSECTION_DATA -> IMAGE_GOBJ"]
        P4["... Frame N Stream ..."]
        P5["END_CNTRL (0x00)"]
        P1 --> P2 --> P3 --> P4 --> P5
    end
```

---

## 2. `.tlv`（TZL 多帧容器）二进制格式规范

`.tlv`（Toonz Level）是 OpenToonz 默认的 Toonz Raster 多帧容器格式，底层读写类为 `TLevelReaderTzl` / `TLevelWriterTzl`（`toonz/sources/image/tzl/tiio_tzl.h`、`tiio_tzl.cpp`）。

### 2.1 魔数字符串与版本演进

`.tlv` 文件头前 8 字节为 ASCII 魔数字符串。读取器 `readVersion()`（`tiio_tzl.cpp:112-130`）仅比对前 5 字节（`"TLV10"` 至 `"TLV15"`），写入器 `TLevelWriterTzl`（`tiio_tzl.cpp:477`）在标准模式下写入 `"TLV14B1a"`，在支持多字符帧后缀模式下写入 `"TLV15B1a"`（由 `TFilePath::useStandard()` 控制，`tiio_tzl.cpp:41-44`）。

| 魔数字符串（8 字节） | 十六进制表示 | 版本号 `m_version` | 核心特性与结构演进（源码注释 `tiio_tzl.cpp:479-484`） |
| :--- | :--- | :---: | :--- |
| `TLV10B1a` | `54 4C 56 31 30 42 31 61` | **10** | 初始版本：无偏移表，帧按顺序连续排列 |
| `TLV11B1a` | `54 4C 56 31 31 42 31 61` | **11** | 新增 `offsetTablePos` 与帧 ID（`number` + 1B `letter`），无 `length` 字段 |
| `TLV12B1a` | `54 4C 56 31 32 42 31 61` | **12** | 支持增量写入（Free Chunks 空洞管理），偏移表条目新增 4B `length` |
| `TLV13B1a` | `54 4C 56 31 33 42 31 61` | **13** | 新增缩略图（Icon）数据块与 `iconOffsetTablePos` 索引表 |
| `TLV14B1a` | `54 4C 56 31 34 42 31 61` | **14** | 魔数后新增固定 **40 字节** `creator` 字符串（ASCII/Latin-1，零填充） |
| `TLV15B1a` | `54 4C 56 31 35 42 31 61` | **15** | 帧后缀从定长 1 字节 `char` 升级为变长 `int32 suffixLength + UTF-8 bytes` |

> **注意**：全文件所有多字节整数（`TINT32` / `TUINT32`）与 IEEE 754 `double` 均以 **Little-Endian（小端序）** 存储（`tiio_tzl.cpp:54-92` 在 `!TNZ_LITTLE_ENDIAN` 平台会主动字节翻转）。

### 2.2 文件头完整字节布局

不同版本的文件头长度分别为：**v10 为 28 字节**、**v11–v13 为 36 字节**、**v14–v15 为 76 字节**（`tiio_tzl.cpp:132-177, 608-634`）。

| 偏移 (v14/v15) | 偏移 (v11–v13) | 偏移 (v10) | 大小 | 类型 | 字节序 | 字段名 | 含义与约束 |
| :---: | :---: | :---: | :---: | :--- | :---: | :--- | :--- |
| `0x00` | `0x00` | `0x00` | 8 | `char[8]` | ASCII | `magic` | `"TLV14B1a"` / `"TLV15B1a"` 等，读取器匹配前 5 字节 |
| `0x08` | — | — | 40 | `char[40]` | Latin-1 | `creator` | **仅 v14+**：创建软件标识（如 `"OpenToonz ..."`），空时写 `"UNKNOWN"`，右侧 `\0` 填充 |
| `0x30` | `0x08` | `0x08` | 4 | `int32` | LE | `hdrSize` | 写入固定值 `3 * 4 + 4 = 16`（`tiio_tzl.cpp:611`），读取后未用于跳转 |
| `0x34` | `0x0C` | `0x0C` | 4 | `int32` | LE | `lx` | 画布逻辑宽度（像素） |
| `0x38` | `0x10` | `0x10` | 4 | `int32` | LE | `ly` | 画布逻辑高度（像素） |
| `0x3C` | `0x14` | `0x14` | 4 | `int32` | LE | `frameCount` | 总帧数（源码断言 `0 < frameCount < 60000`） |
| `0x40` | `0x18` | — | 4 | `int32` | LE | `offsetTablePos` | **仅 v11+**：Frame Offset Table 在文件中的绝对字节偏移（`SEEK_SET`） |
| `0x44` | `0x1C` | — | 4 | `int32` | LE | `iconOffsetTablePos` | **仅 v11+**：Icon Offset Table 绝对字节偏移（v11/v12 占位存在，v13+ 实际读取） |
| `0x48` | `0x20` | `0x18` | 4 | `char[4]` | ASCII | `codec` | 固定写入 `"LZO "`（`4C 5A 4F 20`） |

> **关键细节**：`TLevelWriterTzl::buildFreeChunksTable()`（`tiio_tzl.cpp:427-433`）直接硬编码首帧数据起始位置为：`v13 = 36` 字节，`v14+ = 76` 字节。若 `version > 10` 但 `offsetTablePos == 0` 或 `iconOffsetTablePos == 0`，读取器会回退至顺序帧模式（`tiio_tzl.cpp:251-262`）。

### 2.3 偏移表（Frame Offset Table & Icon Offset Table）

在文件末尾（由 `offsetTablePos` 与 `iconOffsetTablePos` 指向），按 `TFrameId` 升序连续存放 `frameCount` 条索引记录（`tiio_tzl.cpp:181-250, 526-573`）。

#### Frame Offset Table 条目结构

| 版本 | 字段序列（Little-Endian） | 条目字节数 | 说明 |
| :---: | :--- | :---: | :--- |
| **v11** | `int32 number` + `char letter` + `int32 offs` | 9 B | `length` 由下一条 `offs - prev_offs`（末条为 `offsetTablePos - offs`）推导 |
| **v12–v14** | `int32 number` + `char letter` + `int32 offs` + `int32 length` | 13 B | `letter == 0x00` 表示无字母后缀；非零为单 ASCII 字母（如 `'a'`） |
| **v15** | `int32 number` + `int32 suffixLength` + `char[suffixLength] suffix` + `int32 offs` + `int32 length` | `16 + suffixLength` B | `suffix` 为 UTF-8 编码，不含 `\0` 终止符；无后缀时 `suffixLength = 0` |

#### Icon Offset Table 条目结构（v13+）

位于 `iconOffsetTablePos`，共 `frameCount` 条，结构与对应版本的 Frame Offset Table 完全一致：
- **v13–v14**：`int32 number` + `char letter` + `int32 thumbnailOffs` + `int32 thumbnailLength`（13 B）
- **v15**：`int32 number` + `int32 suffixLength` + `char[suffixLength] suffix` + `int32 thumbnailOffs` + `int32 thumbnailLength`（`16 + suffixLength` B）

### 2.4 帧图像数据块（Frame Chunk）与 Icon 缩略图块

#### 1) Frame Chunk 结构（位于 `offs`，总长 `36 + buffSize` 字节）

源码参考：`TLevelWriterTzl::saveImage()`（`tiio_tzl.cpp:1004-1035`）与 `TImageReaderTzl::load14()`（`tiio_tzl.cpp:2081-2092`）。

| 块内偏移 | 大小 | 类型 | 字节序 | 字段名 | 含义 |
| :---: | :---: | :--- | :---: | :--- | :--- |
| `0x00` | 4 | `int32` | LE | `sbx0` | Savebox 左下角 X 坐标（`0 <= sbx0`） |
| `0x04` | 4 | `int32` | LE | `sby0` | Savebox 左下角 Y 坐标（`0 <= sby0`） |
| `0x08` | 4 | `int32` | LE | `sblx` | Savebox 宽度（`0 <= sblx <= lx`） |
| `0x0C` | 4 | `int32` | LE | `sbly` | Savebox 高度（`0 <= sbly <= ly`） |
| `0x10` | 4 | `int32` | LE | `buffSize` | 后续压缩缓冲区总字节数（**包含** 12 字节 `Codec Header`） |
| `0x14` | 8 | `double` | LE | `xdpi` | 水平 DPI（IEEE 754 float64） |
| `0x1C` | 8 | `double` | LE | `ydpi` | 垂直 DPI（IEEE 754 float64） |
| `0x24` | `buffSize` | `bytes` | — | `compressedBuffer` | `TRasterCodecLZO` 编码块（12B Header + Raw LZO1X 压缩流） |

> **空帧边界条件**：当 `savebox.isEmpty()`（例如 `sblx <= 0 || sbly <= 0`）时，写入器会创建一个 `1x1` 空白 `TRasterCM32` 进行压缩存储（`tiio_tzl.cpp:945-947`）；读取器在还原整幅 `(lx, ly)` 图像时，会将 Savebox 以外的区域填充为默认背景像素 `TPixelCM32()`（`m_value = 0x000000FF`，即 `ink=0, paint=0, tone=255`），再将解压出的 `(sblx, sbly)` 子区域拷贝至 `(sbx0, sby0)`（`tiio_tzl.cpp:2261-2276`）。

#### 2) Icon Chunk 结构（v13+，位于 `thumbnailOffs`，总长 `12 + buffSize` 字节）

| 块内偏移 | 大小 | 类型 | 字节序 | 字段名 | 含义 |
| :---: | :---: | :--- | :---: | :--- | :--- |
| `0x00` | 4 | `int32` | LE | `iconLx` | 缩略图逻辑宽度（默认 80，按画布比例调整） |
| `0x04` | 4 | `int32` | LE | `iconLy` | 缩略图逻辑高度（默认 60） |
| `0x08` | 4 | `int32` | LE | `buffSize` | 后续压缩缓冲区字节数（含 12B `Codec Header`） |
| `0x0C` | `buffSize` | `bytes` | — | `compressedBuffer` | `TRasterCodecLZO` 编码块 |

### 2.5 `TRasterCodecLZO` 压缩流格式（12 字节头 + Raw LZO1X-1）

尽管 `tcodec.cpp` 同时实现了 `TRasterCodecLz4`（用于内存缓存），但 `.tlv` 读写器**始终且唯一**使用 `TRasterCodecLZO`（`tiio_tzl.cpp:473, 1665, 2224`）。`compressedBuffer` 的精确布局如下（`toonz/sources/common/trasterimage/tcodec.cpp:25-44, 710-776`）：

| 偏移 | 大小 | 类型 | 字节序 | 字段名 | 说明 |
| :---: | :---: | :--- | :---: | :--- | :--- |
| `0x00` | 4 | `int32` | LE | `m_lx` | 实际被压缩光栅的宽度（等于 Savebox 宽 `sblx`，空帧为 `1`） |
| `0x04` | 4 | `int32` | LE | `m_ly` | 实际被压缩光栅的高度（等于 Savebox 高 `sbly`，空帧为 `1`） |
| `0x08` | 4 | `int32` | LE | `m_rasType` | 光栅像素类型枚举：`0=Raster32RGBM`, `1=Raster64RGBM`, **`2=Raster32CM`**, `3=RasterGR8`, `4=RasterGR16`, `5=RasterUnknown` |
| `0x0C` | `buffSize - 12` | `bytes` | — | `lzoPayload` | **无任何 LZO 封装头的纯 LZO1X-1 压缩数据流** |

通过检查 `thirdparty/lzo/driver/lzocompress.c:66` 与 `thirdparty/lzo/driver/lzodecompress.c:69` 实证：
- 压缩调用：**`lzo1x_1_compress(src, src_len, dst, &dst_len, wrkmem)`**（LZO 2.03）；
- 解压调用：**`lzo1x_decompress_safe(src, src_len, dst, &dst_len, wrkmem)`**；
- 解压后的预期输出长度严格等于 `4 * m_lx * m_ly` 字节（针对 `Raster32CM`），像素行序为 **Bottom-to-Top**（第 0 行为图像最底部，与 OpenToonz `TRaster` 内存坐标一致）。

### 2.6 `TPixelCM32` 像素位域布局

每个解压后的 32-bit Little-Endian 无符号整数 `TUINT32 m_value` 定义于 `toonz/sources/include/tpixelcm.h:22-77`：

```
Bit:  31              20 19               8 7        0
     +------------------+------------------+----------+
     |   Ink (12 bit)   |  Paint (12 bit)  |Tone(8bit)|
     +------------------+------------------+----------+
      Mask: 0xFFF00000     Mask: 0x000FFF00  0x000000FF
      Range: 0..4095       Range: 0..4095    0..255
```

- **提取公式**：
  - `ink = (m_value >> 20) & 0xFFF`（线稿样式 ID，`0` 表示透明/无墨线）
  - `paint = (m_value >> 8) & 0xFFF`（填充样式 ID，`0` 表示透明/未上色）
  - `tone = m_value & 0xFF`（混合权重：`0` = 纯 Ink，`255` = 纯 Paint，`1..254` = 抗锯齿过渡色，线性插值系数 `t = tone / 255.0`）
- **默认空白像素**：`TPixelCM32()` 构造值为 `m_value = 255`（`0x000000FF`，即 `ink=0, paint=0, tone=255`）。

### 2.7 伴随调色板 `.tpl` 与历史文件 `.hst`

`.tlv` 容器**不内嵌调色板**。`TLevelReaderTzl::readPalette()`（`tiio_tzl.cpp:1443-1469`）将文件路径替换为同目录同名 `.tpl`（`m_path.withNoFrame().withType("tpl")`），以 XML `<palette>` 标签读取。若 `.tpl` 缺失，则自动回退生成含 160 个默认浅蓝色 `TPixel32(127, 150, 255)` 样式的调色板。若存在同名 `.hst` 文件，则在构造时一并加载为 `TContentHistory`（`tiio_tzl.cpp:1491-1505`）。

---

## 3. `.tzp` / `.tzu` / `.plt`（TIFF 扩展格式）规范

`.tzp`（已上色）与 `.tzu`（未上色）是 Toonz 4.x 遗留的单帧光栅格式，`.plt` 为其配套调色板。三者均为**标准 TIFF 文件**，通过 libtiff 自定义 Private Tag 与自定义压缩编码器扩展实现。

### 3.1 `toonztags.h` 全部自定义 TIFF Tag 规范

源码位于 `toonz/sources/image/tzp/toonztags.h:9-27`、`filetzup.cpp:407-473`、`tiio_tzp.cpp:116-165` 与 `tiio_plt.cpp:178-277`。

| Tag 宏名 | 十进制 ID | 十六进制 | TIFF 数据类型 | 元素数 | 详细字段结构与用途 |
| :--- | :---: | :---: | :--- | :---: | :--- |
| **`TIFFTAG_TOONZPALETTE`** | `34750` | `0x87BE` | `SHORT` (`uint16[]`) | 16 (`TOONZPALETTE_COUNT`) | `[0]`: `pltType`（`3`=无偏移, `4`=有偏移；`.plt` 中 `2`/`4` 为 RGBA、`3` 为 ABGR）<br/>`[1]`: `cmap.offset`<br/>`[2]`: `cmap_size`（若 `>0xFFFF` 则写 `0`）<br/>`[3]`: `tone_offs`（恒为 `0`）<br/>`[4]`: `tone_bits`<br/>`[5]`: `color_offs`<br/>`[6]`: `color_bits`<br/>`[7]`: `pencil_offs`<br/>`[8]`: `pencil_bits`<br/>`[9]`: `offset_mask`<br/>`[10]`: `n_colors`（Paint 数量）<br/>`[11]`: `n_pencils`（Ink 数量）<br/>`[12..14]`: 保留 `0`<br/>`[15]`: bit0 表示 EDU 教育版标记 |
| **`TIFFTAG_TOONZCOLORNAMES`** | `34751` | `0x87BF` | `ASCII` (`char*`) | 变长 | 仅 `.plt` 使用：存储所有色板分组、颜色名、快捷键与 ComboInk 姐妹索引的文本串（由 `cdb_decode_all()` 解析） |
| **`TIFFTAG_TOONZWINDOW`** | `34752` | `0x87C0` | `SHORT` (`uint16[]`) | 16 (`TOONZWINDOW_COUNT`) | Savebox 与画布窗口元信息：<br/>`[0]`: `x0`（Savebox 左偏移 `xD`）<br/>`[1]`: `y0`（Savebox 下偏移 `yD`）<br/>`[2]`: 完整画布宽 `lx`（`xsize`）<br/>`[3]`: 完整画布高 `ly`（`ysize`）<br/>`[4]`: `extra_mask`<br/>`[5..15]`: 保留 `0` |
| **`TIFFTAG_TOONZHISTORY`** | `34753` | `0x87C1` | `ASCII` (`char*`) | 变长 | 文件修改历史文本记录 |

### 3.2 `.tzp` / `.tzu` 像素位深与解包规则

`TzpReader::readLine()`（`toonz/sources/image/tzp/tiio_tzp.cpp:184-281`）根据 `TIFFTAG_BITSPERSAMPLE`（`bps`）与 `palette[10]/palette[11]` 将三种旧版 CM 像素解包为 `TPixelCM32`（`inkOffset = m_nColor`）：

| 模式 | `bps` | 判定条件 | 原始位域布局（由低位到高位） | 映射到 `TPixelCM32` |
| :--- | :---: | :--- | :--- | :--- |
| **CM24** | 32 | `bps == 32` | `tone[7:0]` \| `paint[15:8]` \| `ink[23:16]` \| `0[31:24]` | `tone`, `paint`, `ink = ComboInkIndex[ink]` 或 `ink + m_nColor`（首行若 `(line[i] >> 24) != 0` 触发字节序翻转） |
| **CM16 (New)** | 16 | `bps == 16` 且非 `OldCmap13` | `tone[3:0]`（4b）\| `paint[10:4]`（7b）\| `ink[15:11]`（5b） | `tone = (t << 4) \| t`（4b 扩展至 8b），`paint`，`ink + m_nColor` |
| **CM16 (Old 4.1)** | 16 | `bps == 16` 且 `nColor==128 && nPencil==32` | `unused[2:0]` \| `ink[7:3]`（5b）\| `tone[11:8]`（4b）\| `paint[15:12]`（4b） | `tone = (t << 4) \| t`，`paint`，`ink` 查 `ComboInkIndex` 或 `+ m_nColor` |

> `tcm.h:25-30` 中亦定义了三组经典 `TCM_INFO` 默认参数：`Tcm_old_default_info`（4+5+2 bit, mask `0x0800`）、`Tcm_new_default_info`（4+7+5 bit, 128 colors, 32 pencils）、`Tcm_24_default_info`（8+8+8 bit, 256 colors, 256 pencils）。

### 3.3 `COMPRESSION_TOONZ1`（32881）RLE 算法要点

`toonz/sources/image/tzp/toonzrle.cpp:528-530` 向 libtiff 注册了自定义压缩方案号 **`32881`（`0x8071`）**（`Toonz1Decode`），按扫描行解码：
- **CM24（`bps == 32`，`tif_toonz1_decode_cm24`，`toonzrle.cpp:401-516`）**：状态机维护当前 32-bit 寄存器 `outval`（高 24 位保存 `xub/ink/paint`）。逐字节读取 `inval`：
  - `0x00..0xF5`：直接输出 `outval | inval`（1 像素）；
  - `0xFF <t>`：转义输出 `outval | t`（用于 `tone >= 0xF6`）；
  - `0xF7 <c1>` / `0xF8 <c2_be>` / `0xF9 <c3_be>`：连续输出 `count + 1` 个纯 Paint 像素 `outval | 0xFF`；
  - `0xFA` / `0xFB`：将 `paint` / `ink` 清零；`0xFC <p>` / `0xFD <i>` / `0xF6 <x>`：更新 `paint` / `ink` / 高 8 位；
  - `0xFE <subcmd>`：行结束标记（`0`=直接结束，`1`=输出 1 个 `outval | 0xFF` 后结束，`2`=读取 4 字节大端原始像素后结束）。
- **CM16（`bps == 16`，`tif_toonz1_decode_cm16`，`toonzrle.cpp:100-398`）**：基于 **4-bit Nibble 流** 状态机，高 4 位 `0x0..0xE` 直接作为 `tone` 输出像素，`0xF` 作为转义前缀，后接低 4 位操作码（`0x0..0x7` 变长 RLE 重复纯 Paint，`0x8..0xD` 清零或设置 4b/8b `color`/`pencil`，`0xE`/`0xF` 结束行）。

---

## 4. `.pli`（Toonz Vector）二进制 Chunk 格式规范

`.pli`（PaperLess Image）是 OpenToonz 的多帧矢量动画格式，由 `ParsedPli` / `ParsedPliImp`（`toonz/sources/image/pli/pli_io.h`、`pli_io.cpp`）与 `TLevelReaderPli` / `TLevelWriterPli`（`tiio_pli.cpp`）实现。

### 4.1 文件头精确字节布局

源码参考：`ParsedPliImp::ParsedPliImp(filename)`（`pli_io.cpp:525-605`）、`loadInfo()`（`pli_io.cpp:621-644`）与 `writePli()`（`pli_io.cpp:2695-2723`）。

| 偏移 | 大小 | 类型 | 字节序 | 字段名 | 详细说明与版本分支 |
| :---: | :---: | :--- | :---: | :--- | :--- |
| `0x00` | 4 | `uint32` / `char[4]` | 判定依据 | `magic` | **Little-Endian 文件**：字节为 `50 4C 49 4D`（ASCII `"PLIM"`），按小端读取为 `c_magicNt = 0x4D494C50`。<br/>**Big-Endian（IRIX）文件**：字节为 `4D 49 4C 50`（ASCII `"MILP"`），按小端读取为 `c_magicIrix = 0x504C494D`，触发 `m_isIrixEndian = true`。 |
| `0x04` | 1 | `uint8` | — | `majorVersion` | 主版本号（当前上限 `c_majorVersionNumber = 150`；常见值：`71`=标准、`120`=含 `AutoCloseToleranceTag`、`150`=支持多字符帧后缀） |
| `0x05` | 1 | `uint8` | — | `minorVersion` | 次版本号（当前 `c_minorVersionNumber = 0`） |
| `0x06` | `2 + L` | `uint16 + char[L]` | 文件字节序 | `creator` | **仅版本 `>= 5.8`**：2 字节无符号长度 `L` + `L` 字节 Latin-1 字符串（无 `\0`） |
| `0x08 + L` | 4 | `uint32` | 文件字节序 | `fileLength` | 历史遗留字段：`writePli()` 固定写 `0`，`loadInfo()` 读取后**直接丢弃** |
| `0x0C + L` | 2 | `uint16` | 文件字节序 | `framesNumber` | 总帧数 |
| *(旧版)* | 1 | `uint8` | — | `maxThickness` | **仅版本 `< 5.7`**：全局最大厚度，`m_thickRatio = maxThickness / 255.0`；`>= 5.7` 移至每条笔画块内 |
| `0x0E + L` | 1 | `uint8` | — | `s` | **仅版本 `>= 6.5`**：Autoclose 符号编码（`tsign(tol) + 1`，正数为 `2`，`0` 为 `1`，负数为 `0`；`< 6.5` 默认 `s = 2`） |
| `0x0F + L` | 1 | `uint8` | — | `ii` | **仅版本 `>= 5.0`**：Autoclose 整数部分 |
| `0x10 + L` | 1 | `uint8` | — | `d` | **仅版本 `>= 5.0`**：Autoclose 小数部分（百分位）。还原公式：`autocloseTolerance = (s - 1) * (ii + 0.01 * d)` |

> **实证陷阱提示**：在 OpenToonz 仓库自带的 `circle.pli`、`otlogo.pli`、`arrow.pli` 中，`creator` 长度字段为 `0x0013`（19 字节，`"OpenToonz 1.7.1 CM("`），紧随其后的 4 字节 `fileLength` 竟为 `66 31 29 00`（ASCII `"f1)\0"`）。因为 OpenToonz `loadInfo()` 会无条件读取并忽略 `fileLength`，解析器切勿对 `fileLength` 做等于文件大小的断言！

### 4.2 Chunk Header 与变长长度编码

文件头之后即连续的 Chunk（Tag）流，直到遇到 `END_CNTRL`（`0x00`）。每个 Chunk 的头部由 `readTagHeader()` / `writeTagHeader()`（`pli_io.cpp:760-805, 2065-2085`）编解码：

1. 读取首字节 `b0`（`uint8`）：
   - **标准短 Tag（`b0 != 0xFF`）**：
     - `tagLengthId = (b0 >> 6) & 0x03`（高 2 bit）
     - `tagType = b0 & 0x3F`（低 6 bit，范围 `0..62`）
   - **扩展长 Tag（`b0 == 0xFF`）**：再读取 2 字节 `uint16 t16`（文件字节序）：
     - `tagLengthId = (t16 >> 14) & 0x03`（高 2 bit）
     - `tagType = t16 & 0x3FFF`（低 14 bit）
2. 根据 `tagLengthId` 读取负载字节长度 `m_tagLength`：
   - `0x0`：`m_tagLength = 0`（无长度字段，直接进入下一 Tag）
   - `0x1`：读取 1 字节 `uint8`（适用于 `1..255` 字节）
   - `0x2`：读取 2 字节 `uint16`（适用于 `256..65534` 字节）
   - `0x3`：读取 4 字节 `uint32`（适用于 `>= 65535` 字节）

### 4.3 动态整数宽度状态机与**原码（Sign-Magnitude）**编码

`.pli` 维护一个解析状态变量 `m_currDynamicTypeBytesNum`（简称 `dynW`，初始值为 **`2`**，每次 `loadInfo()` / `loadFrame()` 重置为 `2`）。遇到控制 Tag `SET_DATA_8_CNTRL`（1）、`SET_DATA_16_CNTRL`（2）、`SET_DATA_32_CNTRL`（3）时，立即切换 `dynW` 为 `1`、`2` 或 `4` 字节。

**极易踩坑的核心规则**：`.pli` 中的有符号动态整数（`readDynamicData(TINT32&)`, `pli_io.cpp:1022-1071`）**不是二进制补码（Two's Complement）**，而是**原码（Sign-Magnitude）**（最高位为符号位，低位为绝对值）：
- `dynW = 1`：`neg = (u & 0x80) != 0`，`val = -(u & 0x7F)` 若 `neg` 否则 `(u & 0x7F)`
- `dynW = 2`：`neg = (u & 0x8000) != 0`，`val = -(u & 0x7FFF)` 若 `neg` 否则 `(u & 0x7FFF)`
- `dynW = 4`：`neg = (u & 0x80000000) != 0`，`val = -(u & 0x7FFFFFFF)` 若 `neg` 否则 `(u & 0x7FFFFFFF)`

**定点数 `FloatData` 编码**（用于 `STYLE_NGOBJ` 的 `SP_INT`/`SP_DOUBLE`、`DOUBLEPAIR_OBJ`、`GEOMETRIC_TRANSFORMATION_GOBJ`，`pli_io.cpp:1495-1509`）：
由一个有符号动态整数 `valInt`（含 `isNegative` 标志，即便 `valInt == 0` 时 `-0.5` 的符号位也为 `1`！）与一个无符号动态整数 `valDec` 组成：
$$\text{val} = \begin{cases} \text{valInt} - \dfrac{\text{valDec}}{65536.0} & \text{if isNegative} \\[6pt] \text{valInt} + \dfrac{\text{valDec}}{65536.0} & \text{otherwise} \end{cases}$$

### 4.4 全部 Chunk Tag 枚举表（`PliTag::Type`）

完整提取自 `toonz/sources/image/pli/pli_io.h:54-83`：

| 十进制 | 十六进制 | 枚举名 | 分类 | 负载格式简述 |
| :---: | :---: | :--- | :--- | :--- |
| `0` | `0x00` | `END_CNTRL` | 控制 | 长度 0，文件流终止标记 |
| `1` | `0x01` | `SET_DATA_8_CNTRL` | 控制 | 长度 0，设置 `dynW = 1` |
| `2` | `0x02` | `SET_DATA_16_CNTRL` | 控制 | 长度 0，设置 `dynW = 2` |
| `3` | `0x03` | `SET_DATA_32_CNTRL` | 控制 | 长度 0，设置 `dynW = 4` |
| `4` | `0x04` | `TEXT` | 元数据 | `m_tagLength` 字节原始 ASCII/Latin-1 文本（用于 `TContentHistory`） |
| `5` | `0x05` | `PALETTE` | 旧色调板 | `N * 3` 字节 RGB 数组（每色 `r, g, b` 各 1B） |
| `6` | `0x06` | `PALETTE_WITH_ALPHA` | 旧色调板 | `N * 4` 字节 RGBA 数组（每色 `r, g, b, m` 各 1B） |
| `7..9` | `0x07..0x09` | `DUMMY1..DUMMY3` | 保留 | 未使用占位 |
| `10` | `0x0A` | `THICK_QUADRATIC_CHAIN_GOBJ` | 几何 | 开放二次贝塞尔笔画链（见 4.5 节） |
| `11..12` | `0x0B..0x0C` | `DUMMY4..DUMMY5` | 保留 | 未使用占位 |
| `13` | `0x0D` | `BITMAP_GOBJ` | 几何 | `uint16 lx` + `uint16 ly` + `lx*ly*4` 字节 BGRA/RGBA 像素 |
| `14` | `0x0E` | `GROUP_GOBJ` | 容器/分组 | `uint8 groupType` + `N x dyn_uint(tagOffset)`（见 4.5 节） |
| `15` | `0x0F` | `TRANSFORMATION_GOBJ` | 保留 | 仅定义枚举，未实现读写 |
| `16` | `0x10` | `IMAGE_GOBJ` | 帧容器 | `uint16 frameNum` + 后缀 + `N x dyn_uint(tagOffset)`（帧结束汇总表） |
| `17` | `0x11` | `COLOR_NGOBJ` | 样式状态 | `uint8 style` + `uint8 attribute` + `N x dyn_uint(styleId)` |
| `18` | `0x12` | `GEOMETRIC_TRANSFORMATION_GOBJ` | 几何变换 | `6 x FloatData(a11..a23)` + `dyn_uint(targetTagOffset)` |
| `19` | `0x13` | `DOUBLEPAIR_OBJ` | 几何辅助 | `FloatData(first)` + `FloatData(second)` |
| `20` | `0x14` | `STYLE_NGOBJ` | 调色板样式 | 内部强制 `dynW=2`：`uint16 id` + (`>=5.6`: `uint16 pageIndex`) + 变长 `TStyleParam` 列表 |
| `21` | `0x15` | `INTERSECTION_DATA_GOBJ` | 区域拓扑 | `uint32 branchCount` + `branchCount` 条交点分支记录（见 4.5 节） |
| `22` | `0x16` | `IMAGE_BEGIN_GOBJ` | 帧起始 | `uint16 frameNum` + 后缀（v150+: `uint32 len + UTF-8`；v6.6–149: `1B char`；`<6.6`: 无） |
| `23` | `0x17` | `THICK_QUADRATIC_LOOP_GOBJ` | 几何 | 闭合自环二次贝塞尔笔画链（负载结构与 Tag 10 完全一致，`m_isLoop = true`） |
| `24` | `0x18` | `OUTLINE_OPTIONS_GOBJ` | 样式状态 | `uint8 capStyle` + `uint8 joinStyle` + `dyn_int(miterLower*1000)` + `dyn_int(miterUpper*1000)` + 可选 `dyn_int(frameOffset)` + `dyn_int(frameStep)` |
| `25` | `0x19` | `PRECISION_SCALE_GOBJ` | 精度控制 | `dyn_int(precisionScale)`（默认 `REGION_COMPUTING_PRECISION = 128`，现代写入 `128² = 16384`） |
| `26` | `0x1A` | `AUTOCLOSE_TOLERANCE_GOBJ` | 帧属性 | `dyn_int(tolerance)`（实际浮点值 = `tolerance / 1000.0`） |

### 4.5 核心对象二进制布局详解

#### 1) `THICK_QUADRATIC_CHAIN_GOBJ` (10) 与 `THICK_QUADRATIC_LOOP_GOBJ` (23)

源码：`readThickQuadraticChainTag()`（`pli_io.cpp:1129-1231`）、`writeThickQuadraticChainTag()`（`pli_io.cpp:2159-2244`）。
一条笔画由 $N$ 段首尾相接的带厚度二次贝塞尔曲线 $Q_0, Q_1, \dots, Q_{N-1}$ 组成（$Q_i$ 的终点 $P_2$ 即为 $Q_{i+1}$ 的起点 $P_0$）。设坐标缩放系数 `scale = 1.0 / m_precisionScale`：

- **现代格式（版本 `>= 5.7`）负载布局**：
  1. `uint8 maxThickness`（1B）$\Rightarrow$ `thickRatio = maxThickness / 255.0`
  2. 初始起点 $P_0$：`dyn_int(x0)` + `dyn_int(y0)` + `uint8 w0_raw`
     - `p.x = x0 * scale`，`p.y = y0 * scale`，`p.thick = w0_raw * thickRatio`
  3. 曲线段数：$N = \dfrac{\text{tagLength} - 2 \cdot \text{dynW} - 2}{4 \cdot \text{dynW} + 2}$
  4. 循环 $i = 0 \dots N-1$（每段占 $4 \cdot \text{dynW} + 2$ 字节）：
     - `Q[i].P0 = p`
     - 读取 `dyn_int(dx1_raw)`、`dyn_int(dy1_raw)`、`uint8 w1_raw`
     - 读取 `dyn_int(dx2_raw)`、`dyn_int(dy2_raw)`、`uint8 w2_raw`
     - 计算浮点差分 `dx1 = dx1_raw * scale`、`dy1 = dy1_raw * scale`、`dx2 = dx2_raw * scale`、`dy2 = dy2_raw * scale`
     - **退化微调**（`pli_io.cpp:1194-1210`）：若 `dx1==0 && dy1==0` 且 `(dx2!=0 || dy2!=0)`，将 `dx1, dy1` 设为 `0.001*(dx2, dy2)`、`dx2, dy2` 乘 `0.999`；反之亦然
     - 累加坐标：`p.x += dx1; p.y += dy1; p.thick = w1_raw * thickRatio` $\Rightarrow$ `Q[i].P1 = p`
     - 累加坐标：`p.x += dx2; p.y += dy2; p.thick = w2_raw * thickRatio` $\Rightarrow$ `Q[i].P2 = p`
- **旧版格式（版本 `< 5.7`）差异**：无首字节 `maxThickness`（沿用文件头 `m_thickRatio`），且每段控制点 `P1` 的厚度为 2 字节有符号原码 `complement2(uint16)`（每段占 $4 \cdot \text{dynW} + 3$ 字节）。

#### 2) `GROUP_GOBJ` (14) 与 `IMAGE_GOBJ` (16) 的偏移引用机制

PLI 采用**扁平写入 + 文件偏移反向索引**架构：子对象先写入文件，随后 `GROUP_GOBJ` 或 `IMAGE_GOBJ` 记录子对象的**绝对文件偏移量**（`dyn_uint`）。
- **`GROUP_GOBJ`**：首字节为 `groupType`：`0=NONE`, `1=STROKE`（矢量笔画嵌套分组，可递归包含 `COLOR_NGOBJ`/`OUTLINE_OPTIONS_GOBJ`/`GROUP_GOBJ`/`THICK_QUADRATIC_*`）, `2=SKETCH_STROKE`, `3=LOOP`, `4=FILL_SEED`, `5=PALETTE`（全局调色板容器，子节点全为 `STYLE_NGOBJ`）。后续为 `(tagLength - 1) / dynW` 个子 Tag 绝对文件偏移。
- **`IMAGE_GOBJ`**：位于单帧所有几何与属性 Tag 之后，包含 `uint16 frameNum` + 帧后缀（v150+: `uint32 suffixLen + UTF-8`；v6.6–149: `char letter`）+ `(tagLength - headerLength) / dynW` 个顶层对象偏移。渲染/构建 `TVectorImage` 时按 `IMAGE_GOBJ` 引用列表顺序遍历，状态型 Tag（`COLOR_NGOBJ`、`OUTLINE_OPTIONS_GOBJ`）作用于其后的笔画直至再次变更（`tiio_pli.cpp:414-482`）。

#### 3) `STYLE_NGOBJ` (20) 与调色板编码约定

`readStyleTag()`（`pli_io.cpp:1330-1396`）在解析负载期间**临时强制 `dynW = 2`**（退出后恢复原值）：
- 字段：`uint16 id` +（v5.6+）`uint16 pageIndex` + 若干类型化参数 `TStyleParam`：
  - `1 (SP_BYTE)`：1B `uint8`
  - `2 (SP_INT)` / `3 (SP_DOUBLE)`：4B `FloatData`（2B `valInt` + 2B `valDec`）
  - `4 (SP_USHORT)`：2B `uint16`
  - `5 (SP_RASTER)`：`uint16 lx` + `uint16 ly` + `lx*ly*4` 字节像素
  - `6 (SP_STRING)`：`uint16 strLen` + `strLen` 字节字符串
- **特殊约定**（`tiio_pli.cpp:193-260, 694-760`）：`GROUP_GOBJ(PALETTE)` 内首个 `STYLE_NGOBJ` 若含 `"refimage..."` 表示参考图路径；首个 `id=0, pageIndex=0` 且全为 `SP_STRING` 的 Tag 存储**调色板页名列表**（如 `"colors"`）；`numParams == 0` 的 Tag 表示动画调色板的关键帧号（`id = frame`）；普通色板样式由 `TColorStyle::load()` 反序列化（例如纯色为 `["color", SP_INT(3), R, G, B, A]`）。

#### 4) `INTERSECTION_DATA_GOBJ` (21) 区域填充拓扑

存储预计算的闭合区域交点分支表（`pli_io.cpp:1735-1785`）：
- 首 4 字节：`uint32 branchCount`
- 循环 `branchCount` 次：
  - `dyn_int strokeIndex`（笔画索引）
  - `dyn_int currInterSigned`（若 `< 0`：`gettingOut = false, currInter = -v - 1`；否则 `gettingOut = true, currInter = v - 1`）
  - `dyn_uint nextBranch`（下一分支索引）
  - `uint16 style`（填充区域样式 ID）
  - 参数 `w`（$w \in [0, 1]$）：读取首字节 `b`，若 `b & 0x80` 非零则为压缩单字节（`0x80` $\rightarrow$ `0.0`，`0x81` $\rightarrow$ `1.0`）；否则该字节为 IEEE 754 `double` 高 32 位 `hi` 的**大端**首字节（紧跟 3 字节组成大端 `hi`，再跟 4 字节文件字节序 `lo`，拼装为 64-bit `double`）。

### 4.6 真实文件逐字节 Hex Dump 解码实证

以下样本均直接读取自 `/home/changjyue/projects/OpenToonz/stuff/library/vector brushes/`。

#### 实证 1：`circle.pli`（完整 480 字节）

```text
0000: 50 4c 49 4d 78 00 13 00 4f 70 65 6e 54 6f 6f 6e  PLIMx...OpenToon
0010: 7a 20 31 2e 37 2e 31 20 43 4d 28 66 31 29 00 01  z 1.7.1 CM(f1)..
0020: 00 02 01 0e 44 98 7c 20 23 20 ...                ....D.| # ...
...
00be: 54 0d 00 00 00 00 06 06 00 63 6f 6c 6f 72 73     T........colors
00cd: 54 19 01 00 00 00 06 05 00 63 6f 6c 6f 72 02 03  T........color..
00dd: 00 00 00 01 00 01 00 01 00 01 ff                 ...........
00e8: 4e 05 05 be 00 cd 00                             N......
00ef: 56 03 01 00 00                                   V....
00f4: 02                                               .
00f5: 59 02 00 40                                      Y..@
00f9: 5a 02 74 04                                      Z.t.
00fd: 01                                               .
00fe: 51 03 01 03 01                                   Q....
0103: 03                                               .
0104: 58 0a 00 00 00 00 00 00 a0 0f 00 00              X...........
0110: 57 9a 08 00 ce 1a 00 80 cd 1a 00 ef 80 1c 0b 80  W...............
0120: 00 1c 0b 00 ef 80 b1 0f 80 00 00 00 00 ef ...    ..............
...
01ac: 58 0a 01 01 00 00 00 00 a0 0f 00 00              X...........
01b8: 01                                               .
01b9: 55 10 02 00 00 00 00 01 01 00 00 80 00 81 00 00  U...............
01c9: 00 81                                            ..
01cb: 02                                               .
01cc: 50 11 01 00 00 f5 00 f9 00 fe 00 04 01 10 01 ac  P...............
01dc: 01 b9 01                                         ...
01df: 00                                               .
```

**逐块偏移解码对照**：

| 偏移 | 原始字节（摘要） | Chunk / 字段解析 |
| :--- | :--- | :--- |
| `0x0000` | `50 4c 49 4d 78 00 13 00 ... 01 00 02 01 0e` | 文件头：Magic=`"PLIM"`(LE)，版本 `120.0`，`creator` 长 `19` (`"OpenToonz 1.7.1 CM("`)，`fileLen` 4B (`"f1)\0"`，忽略)，`frames=1`，`autoclose=(2,1,14)` $\rightarrow$ `1.14` |
| `0x0024` | `44 98 ...` | `b0=0x44` $\rightarrow$ `lenId=1, tag=4 (TEXT)`，长 `0x98=152` 字节，内容为 `TContentHistory` 文本 |
| `0x00be` | `54 0d 00 00 00 00 06 06 00 "colors"` | `tag=20 (STYLE_NGOBJ)`，长 13B：`id=0, page=0, SP_STRING("colors")`（调色板页名） |
| `0x00cd` | `54 19 01 00 00 00 06 05 00 "color" 02 03 00 00 00 01 00 01 00 01 00 01 ff` | `tag=20 (STYLE_NGOBJ)`，长 25B：`id=1, page=0`，纯黑色 `RGBA(0, 0, 0, 255)` |
| `0x00e8` | `4e 05 05 be 00 cd 00` | `tag=14 (GROUP_GOBJ)`，长 5B：`groupType=5 (PALETTE)`，引用 `[0x00be, 0x00cd]` |
| `0x00ef` | `56 03 01 00 00` | `tag=22 (IMAGE_BEGIN_GOBJ)`，长 3B：`frame=1, suffix=""` |
| `0x00f4` | `02` | `tag=2 (SET_DATA_16_CNTRL)` $\rightarrow$ `dynW = 2` |
| `0x00f5` | `59 02 00 40` | `tag=25 (PRECISION_SCALE_GOBJ)`，`0x4000 = 16384` $\Rightarrow$ `scale = 1 / 16384` |
| `0x00f9` | `5a 02 74 04` | `tag=26 (AUTOCLOSE_TOLERANCE_GOBJ)`，`0x0474 = 1140` $\Rightarrow$ `1.14` |
| `0x00fd` | `01` | `tag=1 (SET_DATA_8_CNTRL)` $\rightarrow$ `dynW = 1` |
| `0x00fe` | `51 03 01 03 01` | `tag=17 (COLOR_NGOBJ)`：`style=1 (SOLID), attr=3 (STROKE_COLOR), colorIds=[1]` |
| `0x0103` | `03` | `tag=3 (SET_DATA_32_CNTRL)` $\rightarrow$ `dynW = 4` |
| `0x0104` | `58 0a 00 00 00000000 a00f0000` | `tag=24 (OUTLINE_OPTIONS_GOBJ)`：`cap=0, join=0, miterLower=0.0, miterUpper=4000*0.001=4.0` |
| `0x0110` | `57 9a 08 00ce1a00 80cd1a00 ef ...` | `tag=23 (THICK_QUADRATIC_LOOP_GOBJ)`，长 `154`B：`isLoop=True, maxThick=8, thickRatio=8/255`；起点 `x0=0x001ACE00=1756672`（`107.2188`），`y0=0x001ACD80=1756544`（`107.2109`），`w0=239`（`7.4980`）；共 `(154-10)/18 = 8` 段曲线（详见下表） |
| `0x01ac` | `58 0a 01 01 00000000 a00f0000` | `tag=24 (OUTLINE_OPTIONS_GOBJ)`：恢复默认 `cap=1 (ROUND), join=1 (ROUND)` |
| `0x01b8` | `01` | `tag=1 (SET_DATA_8_CNTRL)` $\rightarrow$ `dynW = 1` |
| `0x01b9` | `55 10 02000000 00 01 01 0000 80 00 81 00 0000 81` | `tag=21 (INTERSECTION_DATA_GOBJ)`：`branchCount=2`；`B0=(stroke=0, currInter=0, out=True, next=1, style=0, w=0.0)`；`B1=(stroke=0, currInter=0, out=False, next=0, style=0, w=1.0)` |
| `0x01cb` | `02` | `tag=2 (SET_DATA_16_CNTRL)` $\rightarrow$ `dynW = 2` |
| `0x01cc` | `50 11 01 00 00 f500 f900 fe00 0401 1001 ac01 b901` | `tag=16 (IMAGE_GOBJ)`：`frame=1`，7 个对象偏移 `[0x00f5, 0x00f9, 0x00fe, 0x0104, 0x0110, 0x01ac, 0x01b9]` |
| `0x01df` | `00` | `tag=0 (END_CNTRL)`，EOF（480 字节精确消费完毕） |

**`circle.pli` 笔画 `@0x0110` 完整 8 段二次贝塞尔曲线解码表**（半径 $R \approx 151.65$、中心 $(0, 0)$、恒定厚度 $w = 7.4980$ 的逆时针闭合圆）：

| 段号 | `dx1_raw, dy1_raw` | `P1 (x, y, w)` | `dx2_raw, dy2_raw` | `P2 (x, y, w)` |
| :---: | :--- | :--- | :--- | :--- |
| `Q[0]` | `-728192, +728064` | `(62.7734, 151.6484, 7.4980)` | `-1028480, 0` | `(0.0000, 151.6484, 7.4980)` |
| `Q[1]` | `-1027584, 0` | `(-62.7188, 151.6484, 7.4980)` | `-728960, -728064` | `(-107.2109, 107.2109, 7.4980)` |
| `Q[2]` | `-727936, -728320` | `(-151.6406, 62.7578, 7.4980)` | `-128, -1028224` | `(-151.6484, 0.0000, 7.4980)` |
| `Q[3]` | `0, -1028096` | `(-151.6484, -62.7500, 7.4980)` | `+728064, -728320` | `(-107.2109, -107.2031, 7.4980)` |
| `Q[4]` | `+728960, -728064` | `(-62.7188, -151.6406, 7.4980)` | `+1027584, 0` | `(0.0000, -151.6406, 7.4980)` |
| `Q[5]` | `+1028480, 0` | `(62.7734, -151.6406, 7.4980)` | `+728192, +728064` | `(107.2188, -107.2031, 7.4980)` |
| `Q[6]` | `+727936, +728320` | `(151.6484, -62.7500, 7.4980)` | `+128, +1028096` | `(151.6562, 0.0000, 7.4980)` |
| `Q[7]` | `-128, +1028224` | `(151.6484, 62.7578, 7.4980)` | `-727936, +728320` | `(107.2188, 107.2109, 7.4980)` |

#### 实证 2：`otlogo.pli`（3810 字节）头部与代表性 Chunk 摘要

- **文件头（`0x0000..0x0023`）**：`50 4c 49 4d 78 00 13 00 ... 01 00 02 01 0e`（Magic=`"PLIM"`，v120.0，1 帧，`autoclose=1.14`）。
- **`@0x0024`（`TEXT`）**：首字节 `0x84`（`lenId=2, tag=4`），后跟 2 字节小端长度 `7c 01`（`0x017C = 380` 字节），验证了 16-bit 长度编码分支。
- **`@0x01a3..0x0254`（调色板）**：包含 1 个页名 Tag（`id=0`）与 6 个颜色样式 Tag（`id=1..6`，含洋红 `(229,44,137)`、绿 `(116,180,27)`、红 `(232,1,29)`、蓝 `(90,144,196)`、黄 `(244,234,2)`），汇总于 `@0x0254` 的 `GROUP_GOBJ(PALETTE)`。
- **`@0x027a`（首条笔画 `THICK_QUADRATIC_LOOP_GOBJ`）**：长 208 字节，`dynW=4, maxThick=1`，共 11 段曲线，起点 `P0=(-95.0156, 6.1562, 0.0)`，末段闭环回归 `(-95.0156, 6.1562, 0.0)`。
- **`@0x0ed4`（`IMAGE_GOBJ`）**：引用 `[0x026b, 0x026f, 0x0dfb, 0x0e25]`（其中 `0x0dfb` 为顶层 `GROUP_GOBJ(STROKE)` 分组节点，嵌套管理所有标志笔画）。

---

## 5. Python 解析器实现指引（面向 `pyopentoonz`）

### 5.1 精确 `struct.unpack` 格式串速查

| 格式 / 结构体 | `struct` 格式串 | 字节数 | 说明 |
| :--- | :--- | :---: | :--- |
| `.tlv` v14/v15 文件头 | `<8s40s6i4s` | 76 | `(magic, creator, hdrSize, lx, ly, frameCount, offsPos, iconOffsPos, codec)` |
| `.tlv` v11–v13 文件头 | `<8s6i4s` | 36 | `(magic, hdrSize, lx, ly, frameCount, offsPos, iconOffsPos, codec)` |
| `.tlv` v12–v14 偏移表条目 | `<ic2i` | 13 | `(frameNum, letter_byte, offs, length)` |
| `.tlv` Frame Chunk 头部 | `<5i2d` | 36 | `(sbx0, sby0, sblx, sbly, buffSize, xdpi, ydpi)` |
| `.tlv` Icon Chunk 头部 | `<3i` | 12 | `(iconLx, iconLy, buffSize)` |
| `.tlv` `TRasterCodecLZO` 头 | `<3i` | 12 | `(m_lx, m_ly, m_rasType)`；`m_rasType == 2` 为 `TPixelCM32` |
| `.pli` 基础魔数与版本 | `<4sBB` | 6 | 需先校验 `magic in (b"PLIM", b"MILP")`，再确定字节序前缀 `e = "<"` 或 `">"` |
| `.pli` 文件头尾段（v6.5+） | `f"{e}IHBBB"` | 9 | `(fileLen, framesNum, s, ii, d)` |

### 5.2 `.tlv` Python 解析器核心骨架

> **压缩依赖**：`.tlv` 使用 **Raw LZO1X-1**，Python 需依赖 **`python-lzo`**（`lzo.decompress(payload, False, expected_size)`，注意第二个参数 `header=False` 表示无 `python-lzo` 专有 5 字节头）或纯 Python/Cython LZO1X 解压器；`.tzp`/`.tzu` 若使用标准 LZW 可用 `tifffile` + `imagecodecs`，若使用 `COMPRESSION_TOONZ1 (32881)` 需实现 3.3 节状态机。

```python
import struct
import lzo  # pip install python-lzo

def parse_tlv(path: str):
    with open(path, "rb") as f:
        magic = f.read(8)
        assert magic[:3] == b"TLV", f"Invalid TLV magic: {magic!r}"
        version = int(magic[3:5])
        creator = f.read(40).rstrip(b"\x00").decode("latin1") if version >= 14 else ""

        hdr_size, lx, ly, frame_count = struct.unpack("<4i", f.read(16))
        offs_pos, icon_offs_pos = (
            struct.unpack("<2i", f.read(8)) if version > 10 else (0, 0)
        )
        codec = f.read(4)  # b"LZO "

        # 1. 读取 Frame Offset Table
        frames = {}
        if version > 10 and offs_pos > 0:
            f.seek(offs_pos)
            for _ in range(frame_count):
                num = struct.unpack("<i", f.read(4))[0]
                if version >= 15:
                    slen = struct.unpack("<i", f.read(4))[0]
                    suffix = f.read(slen).decode("utf-8")
                else:
                    ch = f.read(1)
                    suffix = "" if ch == b"\x00" else ch.decode("latin1")
                offs = struct.unpack("<i", f.read(4))[0]
                length = struct.unpack("<i", f.read(4))[0] if version >= 12 else 0
                frames[(num, suffix)] = (offs, length)

        # 2. 解码指定帧（示例：首帧）
        first_fid, (offs, _) = next(iter(frames.items()))
        f.seek(offs)
        sbx0, sby0, sblx, sbly, buff_size, xdpi, ydpi = struct.unpack("<5i2d", f.read(36))
        buf = f.read(buff_size)
        ras_lx, ras_ly, ras_type = struct.unpack_from("<3i", buf, 0)
        assert ras_type == 2, f"Expected Raster32CM (2), got {ras_type}"

        raw_cm32 = lzo.decompress(buf[12:], False, ras_lx * ras_ly * 4)
        # 按小端 uint32 解包为 (ink, paint, tone)：
        # pix = struct.unpack(f"<{ras_lx * ras_ly}I", raw_cm32)
        # ink   = (v >> 20) & 0xFFF
        # paint = (v >> 8)  & 0xFFF
        # tone  =  v        & 0xFF
        return {
            "version": version, "creator": creator, "size": (lx, ly),
            "fid": first_fid, "savebox": (sbx0, sby0, sblx, sbly),
            "dpi": (xdpi, ydpi), "cm32_bytes": raw_cm32,
        }
```

### 5.3 `.pli` Python 解析器核心骨架

```python
import struct

def read_dyn_int(buf: bytes, off: int, w: int, e: str):
    fmt = {1: "B", 2: e + "H", 4: e + "I"}[w]
    u = struct.unpack_from(fmt, buf, off)[0]
    sign_bit = 1 << (w * 8 - 1)
    neg = bool(u & sign_bit)
    val = -(u & (sign_bit - 1)) if neg else (u & (sign_bit - 1))
    return val, neg, off + w

def decode_thick_quadratic_chain(payload: bytes, dyn_w: int, e: str,
                                 precision_scale: int, is_loop: bool,
                                 ver: tuple[int, int], header_thick_ratio: float = 1.0):
    new_thick = (ver > (5, 7)) or (ver == (5, 7))
    scale = 1.0 / float(precision_scale)
    off = 0
    if new_thick:
        max_thick = payload[off]; off += 1
        thick_ratio = max_thick / 255.0
    else:
        thick_ratio = header_thick_ratio

    x0, _, off = read_dyn_int(payload, off, dyn_w, e)
    y0, _, off = read_dyn_int(payload, off, dyn_w, e)
    px, py = x0 * scale, y0 * scale
    pw = payload[off] * thick_ratio; off += 1

    stride = 4 * dyn_w + (2 if new_thick else 3)
    num_q = (len(payload) - off) // stride
    curves = []
    for _ in range(num_q):
        p0 = (px, py, pw)
        dx1_r, _, off = read_dyn_int(payload, off, dyn_w, e)
        dy1_r, _, off = read_dyn_int(payload, off, dyn_w, e)
        if new_thick:
            w1 = payload[off] * thick_ratio; off += 1
        else:
            w1_raw, _, off = read_dyn_int(payload, off, 2, e)
            w1 = w1_raw * thick_ratio
        dx2_r, _, off = read_dyn_int(payload, off, dyn_w, e)
        dy2_r, _, off = read_dyn_int(payload, off, dyn_w, e)
        w2 = payload[off] * thick_ratio; off += 1

        dx1, dy1, dx2, dy2 = dx1_r * scale, dy1_r * scale, dx2_r * scale, dy2_r * scale
        if dx1 == 0 and dy1 == 0 and (dx2 != 0 or dy2 != 0):
            dx1, dy1, dx2, dy2 = 0.001 * dx2, 0.001 * dy2, 0.999 * dx2, 0.999 * dy2
        elif dx2 == 0 and dy2 == 0 and (dx1 != 0 or dy1 != 0):
            dx2, dy2, dx1, dy1 = 0.001 * dx1, 0.001 * dy1, 0.999 * dx1, 0.999 * dy1

        px += dx1; py += dy1; p1 = (px, py, w1)
        px += dx2; py += dy2; pw = w2; p2 = (px, py, pw)
        curves.append((p0, p1, p2))
    return {"is_loop": is_loop, "curves": curves}
```

### 5.4 关键边界条件清单

1. **`.tlv` 空 Savebox**：当 `sblx == 0 || sbly == 0` 时，LZO 块内为 `1x1` 哑光栅，还原画布时必须直接清空为 `TPixelCM32(0, 0, 255)`，不可执行越界拷贝。
2. **`.tlv` 增量写入空洞**：帧块在文件中不一定按帧号顺序连续排列，且块间可能存在未回收空洞（直到碎片率 `> 30%` 才 `optimize()` 重写）；解析器**必须**依据 `offsetTablePos` 跳转读取。
3. **`.pli` 原码负零**：`FloatData` 编码 `-0.5` 时，`valInt` 字节为 `0x8000`（`valInt = 0`, `isNegative = True`），`valDec = 32768`。切忌用 `valInt < 0` 判断负号，必须返回独立的 `isNegative` 布尔值。
4. **`.pli` `STYLE_NGOBJ` 宽度隔离**：读取 `STYLE_NGOBJ` 时强制使用 `dynW = 2`，完成后必须恢复进入前的 `dynW`。
5. **`.pli` `INTERSECTION_DATA_GOBJ` 混合字节序**：非压缩 8 字节 `m_w` 的高 32 位 `hi` 永远以 **Big-Endian** 写入（`pli_io.cpp:2365-2369`），而低 32 位 `lo` 遵循文件字节序。

---

## 6. 精确源码映射表

| 格式 / 主题 | 符号 / 常量 / 函数 | 源文件路径（相对于 `/home/changjyue/projects/OpenToonz`） | 行号范围 |
| :--- | :--- | :--- | :---: |
| `.tlv` 魔数与版本判定 | `readVersion()` / `TLevelWriterTzl::TLevelWriterTzl()` | `toonz/sources/image/tzl/tiio_tzl.cpp` | `L112-L130`, `L477-L484` |
| `.tlv` 文件头与偏移表读取 | `readHeaderAndOffsets()` | `toonz/sources/image/tzl/tiio_tzl.cpp` | `L132-L269` |
| `.tlv` 文件头与偏移表写入 | `writeHeader()` / `~TLevelWriterTzl()` | `toonz/sources/image/tzl/tiio_tzl.cpp` | `L526-L634` |
| `.tlv` 帧与 Icon 写入 | `TLevelWriterTzl::saveImage()` | `toonz/sources/image/tzl/tiio_tzl.cpp` | `L905-L1044` |
| `.tlv` 帧与 Icon 读取 (v14/v15) | `TImageReaderTzl::load14()` | `toonz/sources/image/tzl/tiio_tzl.cpp` | `L2057-L2290` |
| `.tlv` 伴随 `.tpl` 读取 | `TLevelReaderTzl::readPalette()` | `toonz/sources/image/tzl/tiio_tzl.cpp` | `L1443-L1469` |
| `TPixelCM32` 位域定义 | `class TPixelCM32` | `toonz/sources/include/tpixelcm.h` | `L22-L77` |
| `TRasterCodecLZO` 头与封装 | `Header` / `TRasterCodecLZO::compress/decompress` | `toonz/sources/common/trasterimage/tcodec.cpp` | `L25-L132`, `L593-L796` |
| Raw LZO1X-1 算法实证 | `lzo1x_1_compress` / `lzo1x_decompress_safe` | `thirdparty/lzo/driver/lzocompress.c`、`lzodecompress.c` | `L66`, `L69` |
| `.tzp`/`.plt` 自定义 TIFF Tag | `TIFFTAG_TOONZPALETTE` (`34750`) .. `HISTORY` (`34753`) | `toonz/sources/image/tzp/toonztags.h` | `L9-L27` |
| `.tzp` 像素解包 (CM24/CM16) | `TzpReader::open()` / `TzpReader::readLine()` | `toonz/sources/image/tzp/tiio_tzp.cpp` | `L74-L281` |
| `.plt` 调色板与颜色名解码 | `PltReader::open()` / `PltReader::readLine()` | `toonz/sources/image/tzp/tiio_plt.cpp` | `L130-L348` |
| `COMPRESSION_TOONZ1` RLE | `scheme = 32881` / `tif_toonz1_decode_cm16/cm24` | `toonz/sources/image/tzp/toonzrle.cpp` | `L32-L532` |
| `TCM_INFO` 默认色图位深表 | `Tcm_old/new/24_default_info` | `toonz/sources/image/tzp/tcm.h` | `L11-L30` |
| `.pli` 全部 Chunk Tag 枚举 | `PliTag::Type` (`0..26`)、`TStyleParam::Type`、`GroupTag` | `toonz/sources/image/pli/pli_io.h` | `L54-L135`, `L305-L348` |
| `.pli` 魔数与文件头读写 | `c_magicNt/Irix` / `ParsedPliImp` / `loadInfo` / `writePli` | `toonz/sources/image/pli/pli_io.cpp` | `L278-L279`, `L525-L756`, `L2695-L2727` |
| `.pli` Tag 头与动态原码读写 | `readTagHeader()` / `readTag()` / `readDynamicData()` | `toonz/sources/image/pli/pli_io.cpp` | `L760-L1072` |
| `.pli` 二次贝塞尔笔画读写 | `readThickQuadraticChainTag()` / `writeThickQuadraticChainTag()` | `toonz/sources/image/pli/pli_io.cpp` | `L1129-L1231`, `L2159-L2244` |
| `.pli` 交点分支与样式读写 | `readStyleTag()` / `readOutlineOptionsTag()` / `readIntersectionDataTag()` | `toonz/sources/image/pli/pli_io.cpp` | `L1330-L1480`, `L1735-L1785` |
| `.pli` 调色板与矢量图重建 | `buildPalette()` / `readPalette()` / `TImageReaderPli::doLoad()` | `toonz/sources/image/pli/tiio_pli.cpp` | `L180-L272`, `L400-L492`, `L668-L780` |
| `.pli` 默认精度常量 | `#define REGION_COMPUTING_PRECISION 128.0` | `toonz/sources/include/tvectorimage.h` | `L45` |
