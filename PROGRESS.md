# OpenToonz 核心子系统架构图与开发文档 · 作战进度看板

- **目标源码仓库**：`opentoonz/opentoonz` 官方仓库（只读分析，保持 `git status` 洁净）
- **基线提交**：`376c65e` (`master` / `nightly`)
- **总指挥**：Antigravity (Gemini)
- **主力执行特工**：DeepSeek Harness (`dsh`, `workbuddy/deepseek-v4.1-flash` via Magpie) — 封装为 Antigravity `dsh-worker` 子代理

| 编号 | 模块 | 文档文件 | 执行引擎 | 状态 | 备注 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 00 | 全局架构总览与构建依赖拓扑 | `00-architecture-overview.md` | Antigravity (总指挥总装) | ✅ 已完成 | 905,516 LOC 实测统计 + 精确 CMake DAG + 8 条源码级纠偏 |
| 01 | 基础内核与图形基座 (`tnzcore` / `tnzbase` / `tnzext` / `common`) | `01-foundation-core.md` | `DSH (deepseek-v4.1-flash)` | ✅ 已完成 | 1,077 行 / 9 Mermaid 图 / 231 路径核验通过 |
| 02 | 场景与动画核心引擎 (`toonzlib`) | `02-scene-and-animation-engine.md` | `DSH (deepseek-v4.1-flash)` | ✅ 已完成 | 1,569 行 / 8 Mermaid 图 / 205 路径核验通过 |
| 03 | 特效节点图与媒体 I/O 管线 (`stdfx` / `colorfx` / `image` / `sound` / `plugins`) | `03-fx-and-media-io.md` | `DSH (deepseek-v4.1-flash)` | ✅ 已完成 | 1,370 行 / 7 Mermaid 图 / 155 路径核验通过 |
| 04 | 交互工具体系 (`tnztools` / `mousedragfilter`) | `04-interactive-tools.md` | `DSH (deepseek-v4.1-flash)` | ✅ 已完成 | 1,272 行 / 4 Mermaid 图 / 110 路径核验通过 |
| 05 | UI 框架与主应用工作区 (`toonzqt` / `toonz` / `stopmotion`) | `05-ui-and-application-shell.md` | `DSH (deepseek-v4.1-flash)` | ✅ 已完成 | 1,457 行 / 6 Mermaid 图 / 250 路径核验通过 |
| 06 | 渲染农场与独立工具链 (`toonzfarm` / `tcomposer` / `tcleanupper` / `tconverter` / `t32bitsrv`) | `06-render-farm-and-cli-tools.md` | `DSH (deepseek-v4.1-flash)` | ✅ 已完成 | 1,049 行 / 7 Mermaid 图 / 69 路径核验通过 |
| V1 | 高清架构视觉图 (`visuals/`) | `visuals/*.svg` + `README.md` | Antigravity (`research-visuals`) | ✅ 已完成 | 2 张矢量减法架构图 + 总导航 README |
| 07 | 算法专题 A1：扫描清稿与中线矢量化引擎 | `07-algo-cleanup-and-centerline-vectorization.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 418 行 / 49.7 KB / 2 Mermaid / 25/25 路径核验 |
| 08 | 算法专题 A2：`.tlv` 色板联动与 `TPixelCM32` 抗锯齿上色 | `08-algo-tlv-palette-and-antialiased-fill.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 432 行 / 43.4 KB / 4 Mermaid / 23/23 路径核验 |
| 09 | 算法专题 A3：Plastic 骨骼与三角网格实时变形 | `09-algo-plastic-mesh-deformation.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 495 行 / 51.0 KB / 2 Mermaid / 25/25 路径核验 |
| 10 | 格式规范 B1：`.tnz` 场景 XML 与 `.tpl` 调色板规范 | `10-format-tnz-and-tpl-spec.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 847 行 / 51.5 KB / 2 Mermaid / 34/34 路径核验 |
| 11 | 格式规范 B2：`.tlv` 与 `.pli` 二进制格式规范 | `11-format-tlv-and-pli-binary-spec.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 593 行 / 49.0 KB / 2 Mermaid / 15/15 路径核验 + hex 实证 |
| B3 | Python 解析工具库与实测套件 (`pyopentoonz`) | `tools/pyopentoonz/` | Antigravity (`self` 子代理) | ✅ 已完成 | 零外部依赖 + 纯 Python LZO1X-1；18/18 测试通过（9 `.tpl` + 84 `.pli` + 真机 `.tnz`/`.tlv` 实测） |
| 12 | 算法专题 P3-1：矢量平面图与自动区域识别 | `12-algo-vector-regions-and-planar-graph.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 460 行 / 44.1 KB / 3 Mermaid / 14/14 路径核验 |
| 13 | 算法专题 P3-2：矢量自动补间引擎 (`TInbetween`) | `13-algo-vector-inbetweening.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 351 行 / 35.8 KB / 2 Mermaid / 14/14 路径核验 |
| 14 | 算法专题 P3-3：手绘输入平滑与 MyPaint 笔刷引擎 | `14-algo-input-smoothing-and-mypaint-brush.md` | `dsh-worker` (Fallback 接管) | ✅ 已完成 | 462 行 / 42.3 KB / 2 Mermaid / 16/16 路径核验 |
