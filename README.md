# OpenToonz Architecture & Developer Docs (Human + AI Skill)

[![Baseline](https://img.shields.io/badge/OpenToonz_Baseline-376c65e-1E40AF.svg)](https://github.com/opentoonz/opentoonz/commit/376c65e)
[![Codebase](https://img.shields.io/badge/Analyzed-905%2C516_LOC_%7C_2%2C282_Files-0F766E.svg)](00-architecture-overview.md)
[![Diagrams](https://img.shields.io/badge/Diagrams-63_Mermaid_%2B_2_SVG-575B5F.svg)](visuals/01_layered_architecture.svg)
[![Python Parser](https://img.shields.io/badge/pyopentoonz-93_Real_Files_Verified-2563EB.svg)](tools/pyopentoonz)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

一套**基于源码实证、同时面向人类开发者与 AI Coding Agent** 的 [OpenToonz](https://github.com/opentoonz/opentoonz) 核心子系统架构图与二次开发文档，并内置标准 **Agent Skill (`SKILL.md`)** 与 **`llms.txt`** 渐进式检索索引。

![OpenToonz 六层架构与精确 CMake 依赖拓扑](visuals/01_layered_architecture.svg)

---

## 核心特色

- **100% 源码实证**：基于官方 `opentoonz/opentoonz` Commit `376c65e`（`toonz/sources/` 共 2,282 个 C/C++/ObjC++ 文件、905,516 行代码），全套文档引用的 **1,000+ 条源码路径均经自动化脚本逐一核验**，并在 [00-architecture-overview.md](00-architecture-overview.md) 中整理了 8 条高价值“源码级认知纠偏”。
- **图谱丰富**：内置 **63 张 Mermaid 架构图/类图/时序图**（GitHub 原生渲染）与 **2 张高清矢量 SVG 架构图**。
- **AI-Native 渐进式披露**：自带 [skills/opentoonz-architecture/SKILL.md](skills/opentoonz-architecture/SKILL.md) 与 [llms.txt](llms.txt)，AI 编程助手无需一次性塞入约 1.05 MB 全文，而是按子系统路由表按需读取，极大节省上下文并防止幻觉。

---

## 文档导航（推荐阅读顺序）

| 序号 | 文档 | 覆盖源码目录 | 规模 | 核心看点 |
| :---: | :--- | :--- | :---: | :--- |
| **00** | **[全局架构总览与构建依赖拓扑](00-architecture-overview.md)** | 全仓库 `toonz/sources/` | 256 行 · 4 Mermaid | 90 万行代码分布、精确 CMake 依赖 DAG、8 条源码级纠偏、3 条端到端数据流、二次开发决策矩阵 |
| **01** | **[基础内核与图形基座](01-foundation-core.md)** | `tnzcore` / `tnzbase` / `tnzext` / `common` / `include` | 1,078 行 · 9 Mermaid | `TSmartObject` 智能指针、`TRaster`/`TVectorImage`/`TMeshImage`、`TImageCache`、多线程 `TRenderer`、`TDoubleParam`、SuperLU 塑料变形 |
| **02** | **[场景与动画核心引擎](02-scene-and-animation-engine.md)** | `toonzlib` | 1,570 行 · 8 Mermaid | `ToonzScene`、`TXsheet` 三维正交图、`TXshLevel` 家族、`Stage::visit` 舞台合成、`.tnz` 持久化、`TUndoManager` 与 Handle 总线 |
| **03** | **[特效节点图与媒体 I/O 管线](03-fx-and-media-io.md)** | `stdfx` / `colorfx` / `image` / `sound` / `plugins` | 1,371 行 · 7 Mermaid | `TRasterFx` 四段式求值、`TPassiveCacheManager`、OpenGL GLSL `ShaderFx`、纯 C ABI 外部插件宿主（`toonzqt`）、`.tlv`/`.pli`/FFmpeg 管线 |
| **04** | **[交互工具体系与手绘引擎](04-interactive-tools.md)** | `tnztools` / `mousedragfilter` | 1,273 行 · 4 Mermaid | `TTool` 静态自注册、`TTool::Application`/`TToolViewer` 双向解耦、`TInputManager`/`TModifierSmooth` 笔画平滑、`TPropertyGroup` 选项自动映射、`PlasticTool` 状态机 |
| **05** | **[UI 框架与主应用工作区](05-ui-and-application-shell.md)** | `toonzqt` / `toonz` / `stopmotion` | 1,458 行 · 6 Mermaid | `TApp` 状态总线、`MainWindow`/`Room`/`TPanel` 停靠系统、`CommandManager` 快捷键体系、懒连接面板联动、`stopmotion` 定格采集集成 |
| **06** | **[渲染农场与独立工具链](06-render-farm-and-cli-tools.md)** | `toonzfarm` / `tcomposer` / `tcleanupper` / `tconverter` / `t32bitsrv` / `toonzpreview` | 1,050 行 · 7 Mermaid | `TFarmController`/`TFarmServer` TCP 文本 RPC 协议、`tcomposer` 无头批量渲染、`tcleanup`/`tconverter`、`t32bitsrv` IPC 与 `toonzpreview` COM 扩展 |

### Phase 2 & 3 · 六大核心算法深潜专题

| 序号 | 文档 | 覆盖源码目录 | 规模 | 核心看点 |
| :---: | :--- | :--- | :---: | :--- |
| **07** | **[扫描清稿与中线矢量化引擎](07-algo-cleanup-and-centerline-vectorization.md)** | `toonzlib/tcleanupper.cpp` / `tcenterline*.cpp` | 418 行 · 2 Mermaid | HSV 黑/彩线分离与乘积混合、Potrace 风格弱简单最优多边形化、3D 屋顶事件驱动直骨架波前推进、二次贝塞尔 $L^2$ 厚度加权拟合 |
| **08** | **[`.tlv` 色板联动与 `TPixelCM32` 抗锯齿上色引擎](08-algo-tlv-palette-and-antialiased-fill.md)** | `include/tpixelcm.h` / `common/trop/` / `toonzlib/fill*.cpp` / `autoclose.cpp` | 432 行 · 4 Mermaid | `TPixelCM32` 12/12/8 位域布局、预乘 LUT 查表混合与 `TRasterStyleFx` 分离合成、单调 `tone` 谷值扫描线抗锯齿上色、两阶段空间哈希 Autoclose 闭合 |
| **09** | **[Plastic 骨骼与三角网格实时变形数学原理](09-algo-plastic-mesh-deformation.md)** | `tnzext/meshbuilder.cpp` / `plasticdeformer*.cpp` / `meshtexturizer.cpp` | 495 行 · 2 Mermaid | `tcg::gluTriangulate` 网格生成、重心坐标与对称不定 KKT 块两阶段 ARAP 变形、`SuperLU` 预分解/回代、`boost::multi_index` 缓存、BGL 测地距离 SO 与 2048px 分块纹理 |
| **12** | **[矢量平面图、自动区域识别与三角化渲染引擎](12-algo-vector-regions-and-planar-graph.md)** | `common/tvectorimage/tcomputeregions.cpp` / `tregion.cpp` / `tvrender/tglregions.cpp` | 460 行 · 3 Mermaid | 解析 4 次多项式二次贝塞尔求交、顺时针半边环与孔洞包含树、负索引无损虚拟 Autoclose 缝合、`OutlineRegionProp` 与 `GLU_TESS_WINDING_POSITIVE` 三角化 |
| **13** | **[矢量自动补间引擎 (`TInbetween`)](13-algo-vector-inbetweening.md)** | `common/tvrender/tinbetween.cpp` / `toonz/filmstripcommand.cpp` | 351 行 · 2 Mermaid | 全局仿射分解最优旋转枢轴 $O=(-B/2A,-D/2A)$ 防坍缩、两阶段角点/元角点三级匹配、传统动画 `EaseIn`/`EaseOut` 缓动公式、边重叠区域样式传递 |
| **14** | **[手绘输入平滑管线与 MyPaint 笔刷引擎](14-algo-input-smoothing-and-mypaint-brush.md)** | `tnztools/inputmanager.cpp` / `modifiersmooth.cpp` / `mypainttoonzbrush.cpp` | 462 行 · 2 Mermaid | `TTrack` 双轨 `fixed`/`preview`、3 级级联 $O(N)$ 滑动均值等效二次 B 样条滤波、48 路编译期特化 `drawDabCustom` 解析盒式积分、`putOnRasterCM` 写回与 1/8 脏矩形扩张 |

### Phase 2 · 专属文件格式规范与 Python 解析库（方向 2）

| 序号 | 文档 / 工具 | 覆盖源码目录 | 规模 | 核心看点 |
| :---: | :--- | :--- | :---: | :--- |
| **10** | **[`.tnz` 场景 XML 与 `.tpl` 调色板格式规范](10-format-tnz-and-tpl-spec.md)** | `common/tstream/` / `toonzlib/toonzscene.cpp` / `txsheet.cpp` / `tpalette.cpp` | 847 行 · 2 Mermaid | `TIStream`/`TOStream` 非标准类 XML 词法、`id='N'` 指针 DAG 去重、`71.1` 版本门控、Xsheet 稀疏 RLE + 等差帧号、10 类 `TDoubleKeyframe` 插值段、`.tpl` 样式前缀协议 |
| **11** | **[`.tlv` 与 `.pli` 二进制格式规范](11-format-tlv-and-pli-binary-spec.md)** | `image/tzl/` / `image/tzp/` / `image/pli/` | 593 行 · 1 Mermaid | `.tlv` (`TLV10B1a`..`TLV15B1a`) 多帧容器 + Raw LZO1X-1 + `TPixelCM32`、`.tzp`/`.tzu` TIFF 私有 Tag (`34750`..`34753`)、`.pli` (`PLIM`) Sign-Magnitude 变长 Chunk 与 `circle.pli`/`otlogo.pli` 逐字节解码 |
| **Tool** | **[`pyopentoonz` 零依赖 Python 3 解析库与 CLI](tools/pyopentoonz/README.md)** | `tools/pyopentoonz/` | 23/23 测试通过 | 纯 Python 3 标准库实现（含纯 Python LZO1X-1 解压），覆盖 `.tnz`/`.tpl`/`.pli`/`.tlv`/`.tzp`，实测通过官方仓全部 **9/9 `.tpl` + 84/84 `.pli`** 真实样例 |

### 高清矢量架构图
- **[01 - 分层架构与精确 CMake 依赖拓扑](visuals/01_layered_architecture.svg)**
- **[02 - 端到端核心数据流（交互绘制 / FX 求值 / 分布式渲染）](visuals/02_end_to_end_pipeline.svg)**

---

## 作为 AI Agent Skill 使用

本仓库遵循开放 Agent Skills 规范（`plugin.json` + `skills/opentoonz-architecture/SKILL.md` + `llms.txt`），可直接安装到主流 AI 编程工具中，让 AI 在改动 OpenToonz 代码时自动拥有完整的架构地图与防踩坑守则。

> **推荐安装方式：整仓插件安装（Whole-Repo Plugin Install）**。`SKILL.md` 路由表通过相对路径 `../../XX.md` 按需读取同仓的 `00`～`14` 文档；整仓作为插件安装后，所有文档均可在本地离线解析，无需访问外网。

- **Google Antigravity (AGY) — 推荐（整仓插件安装）**：
  将本仓库作为完整插件目录克隆到全局插件目录或工作区插件目录（自动识别根目录 `plugin.json` 与 `skills/opentoonz-architecture/SKILL.md`）：
  ```bash
  # 全局安装（对所有工作区生效）
  git clone https://github.com/haichangjyue/OpenToonz-Architecture-Doc.git ~/.gemini/config/plugins/opentoonz-architecture

  # 或工作区级安装（在 OpenToonz 源码仓库根目录执行）
  git clone https://github.com/haichangjyue/OpenToonz-Architecture-Doc.git .agents/plugins/opentoonz-architecture
  ```
  *(也可在 Antigravity 支持的 CLI 环境下使用 `agy plugin install https://github.com/haichangjyue/OpenToonz-Architecture-Doc` 进行整仓插件安装，或在 **Customizations / Plugins** 页面管理启停。)*
- **Vercel Skills CLI / 单目录拷贝（Claude Code / Cursor / Codex 等）**：
  ```bash
  npx skills add haichangjyue/OpenToonz-Architecture-Doc --skill opentoonz-architecture
  ```
  > **注意**：`npx skills add ... --skill opentoonz-architecture` 或仅拷贝 `skills/opentoonz-architecture/` 子目录时，只会安装 `SKILL.md` 本身，不会一并拉取上级目录中的 `00`～`14` 详细文档；此时路由表中的 `../../` 相对路径无法在本地解析，AI Agent 将按 `SKILL.md` 中的回退指引改读 GitHub 远程地址 `https://github.com/haichangjyue/OpenToonz-Architecture-Doc/blob/main/<filename>`。
- **任意 LLM / RAG 工具**：直接读取根目录的 [llms.txt](llms.txt) 作为入口索引。

---

## 方法论与透明声明

- **生成与核验方式**：本套文档采用多 Agent 协同模式产出——由 Antigravity (Gemini) 负责全局架构拆解、CMake 依赖提取、源码交叉验证与视觉图总装，由 6 路并发 DeepSeek Harness (`dsh`, `workbuddy/deepseek-v4.1-flash`) 分模块只读深挖源码，并对每份文档引用的全部 `toonz/sources/...` 路径执行自动化存在性校验。
- **许可协议**：本仓库全部内容（包括所有架构文档、视觉图、AI Skill 以及 `tools/pyopentoonz` Python 解析库与测试套件）均采用 [MIT License](LICENSE) 开源；OpenToonz 源码版权归官方 [opentoonz/opentoonz](https://github.com/opentoonz/opentoonz) 项目所有（Modified BSD License）。
