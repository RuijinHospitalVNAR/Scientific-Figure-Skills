# 开源项目模块级重调研报告（R7 / P0 准备，2026-12-29）

本报告落实 [AGENTS.md](../../AGENTS.md) 第 1、3 条“开源优先、模块化复用、实际获取源码并做最小实测”原则，对 5 个开源科研绘图仓库重新拉取最新源码、逐模块拆解功能/依赖/许可证，并基于实测证据确定 P0（Nature / Science / Cell / PNAS 主刊规格、统一调色板与无障碍对比度校验）及后续 P1/P2 的复用决策。

---

## 1. 源码获取与最新版本核验

全部仓库于 2026-12-29 通过 GitHub REST API 元数据查询与 `git clone --depth 1` 实际获取至隔离工作目录：

| 项目 | 仓库 | 最新 Commit（HEAD） | 推送日期 | 许可证（SPDX） | 较此前调研变化 |
|---|---|---|---|---|---|
| **Scientific Visualization / Schematics** | `K-Dense-AI/scientific-agent-skills` | `cf1d86a151032053f89089b79f24642240b754cb` | 2026-12-28 | **MIT** | **有重要更新**（原 R5 为 `e4e38c16`，新增/完善了 `publisher_profiles.json`、`style_presets.py`、`palette_audit.py`、`color_palettes.py`、`export_plan.py`、`image_metadata.py` 等完整纯标准库工具链） |
| **Research Skills · Figures** | `neuromechanist/research-skills` | `20e020cf9706edaa74c5d97ea3eea5047398d7be` | 2026-12-24 | **BSD-3-Clause** | Commit 一致；本次完整补审 `lib/theme.py`、`editor_prep.py`、`check_plot_script.py`、`journal-specs.md` |
| **SciPilot Figure Skill** | `Haojae/scipilot-figure-skill` | `43098ddb9e6a6d142218540c114f9ed38922fc42` | 2026-06-15 | **MIT** | Commit 一致；本次完整补审 `setup_style.py`、`visual_qa.py`、`layout_tools.py`、`check_figure.py` |
| **figure-compositor** | `chinure/figure-compositor` | `4217bb582bef89b8e03fd56059842cd479d778a9` | 2026-11-18 | **MIT** | Commit 一致；本次补审其 2D 网格配置与 `JOURNAL_DEFAULTS` 准确性 |
| **Scientific SVG Redraw** | `ShiweiWu-545/Scientific-Svg-Redraw` | `ae2a9e8b582deada4206fab254810be1070bad1d` | 2026-09-22 | **无（`null`）** | 仍无 LICENSE 文件，严格禁止复制代码，仅只读分析 |

---

## 2. 逐项目逐模块分析

### 2.1 K-Dense `scientific-agent-skills`（MIT，重点复用来源）

位置：`skills/scientific-visualization/` 与 `skills/scientific-schematics/`

| 模块 | 功能 | 依赖 | 实测结果 | 复用决策 |
|---|---|---|---|---|
| `assets/publisher_profiles.json` | 8 大出版商（Nature / Science / Cell / PLOS / Elsevier / IEEE / BMC / ACS）带核对日期与官方 URL 的栏宽 mm、最大高度、格式、DPI、色彩模式、文件大小限制快照，带显式非合规免责声明 | 纯 JSON（零依赖） | 核对官方口径准确（Nature 89/120/183 mm 小写标；Science 57/121/184 mm；Cell 85/114/174 mm 大写标）；实跑 `export_plan.py` 对 `r6_6panel/figure.svg`（180.34×235.33 mm）准确识别出偏离 Nature 183 mm / 超出 Cell 174 mm 与推荐高度 200 mm | **✅ P0 直接原样 vendor**（`scripts/_vendor/kdense/assets/publisher_profiles.json`） |
| `assets/color_palettes.py` | 11 套权威色盲友好 sRGB 调色板（Okabe-Ito、Okabe-Ito-on-white、Wong、Paul Tol Bright/High-Contrast/Vibrant/Muted/Medium-Contrast/Pale/Dark/Light）及荧光/DNA 色表 | 纯 Python 标准库（Matplotlib 仅 `apply_palette` 懒加载） | 实测成功加载全部 11 套配色并导出 hex 列表 | **✅ P0 直接原样 vendor**（`scripts/_vendor/kdense/assets/color_palettes.py`） |
| `scripts/palette_audit.py` + `scripts/_common.py` | 纯标准库 WCAG 2.2 相对亮度/对比度审计 + CIE L* 灰度可区分度筛查（`--role graphical/normal-text`、`--grayscale-min-delta`） | 纯 Python 标准库（零第三方依赖） | 实测审计个人 4 色板：检出 `#C99455` 对白底对比度 < 3.0（1 review）、灰度 ΔL* < 10 有 4 对；审计 R5/R6 8 色板：全部通过白底 3:1（0 review），但灰度 ΔL* < 10 有 27/28 对（量化证明必须保留形状/线型冗余编码） | **✅ P0 直接原样 vendor**（`scripts/_vendor/kdense/scripts/palette_audit.py`, `_common.py`） |
| `scripts/style_presets.py` | `default` / `nature` / `science` / `cell` / `minimal` / `presentation` 的 Matplotlib rcParams 字典、`figure_size_for_profile`、`style_context`（无全局污染） | 标准库（列表/查询）；Matplotlib（应用时懒加载） | 实测 `--list`、`--show cell`、`--show science` 全部成功，与 `publisher_profiles.json` 联动无错 | **✅ P0 直接原样 vendor**（`scripts/_vendor/kdense/scripts/style_presets.py`） |
| `assets/nature.mplstyle` | Nature 起始样式文件 | Matplotlib | SHA-256 与仓库既有文件完全一致（`f37a361c...`） | **✅ 保持既有位置不变**（向下兼容） |
| `scripts/export_plan.py` & `scripts/image_metadata.py` | 输出文件（SVG/PNG/TIFF/PDF）元数据提取与期刊规划核查 | 标准库 + 可选 Pillow/pypdf | 实测 `image_metadata.py` 正确读出 `r6_6panel/figure.png` 的 360 DPI、RGBA、180.34×235.31 mm；`export_plan.py` 正确按 Nature/Science/Cell 规则输出 findings | **⏳ P1/P2 按需评估**（P0 由适配层消费 `publisher_profiles.json` 完成 SVG 维度检查，避免引入 `pypdf` 新依赖） |
| `skills/scientific-schematics/` | AI 图像生成示意图脚本 | 外部生成 API | 需联网且生成位图，不符合离线可编辑矢量路线 | **❌ 不纳入** |

---

### 2.2 Research Skills · Figures（BSD-3-Clause）

位置：`plugins/figures/`

| 模块 | 功能 | 依赖 | 实测结果 | 复用决策 |
|---|---|---|---|---|
| `skills/scientific-figure/scripts/validate_fonts.py` | 精确计算 SVG 变换链与物理单位下的有效字号 pt，内置 `JOURNAL_MIN_PT`（`nature: 5.0, science: 6.0, cell: 6.0, pnas: 6.0, generic: 5.0`） | `lxml`（已在本仓库适配 stdlib `rs_xml_compat` 回退） | **已纳入**（`rs_validate_fonts.py`）；本次实测 `--journal science` / `--journal cell` 对 `r6_6panel/figure.svg` 均正确完成 95 个文本对象校验 | **✅ P0 深化接入**：在 `qa_svg.py` 暴露 `--journal`，不再写死 `"nature"`，并将违规写入正式 `findings` |
| `agents/figure-qa-scripts/check_svg.py`（调色板 5 函数） | SVG 十六进制颜色提取与 RGB 欧氏距离合规检查 | 纯 Python | **已纳入**（`rs_palette.py`）；本次实测发现对热图连续色与未同步的新增色有 98 处误报 | **✅ P0 升级适配**：在 `qa_svg.py` 接入统一多预设白名单并支持指定 `--palette` |
| `lib/theme.py` + `schemas/theme.schema.json` | 项目级 theme bible（`JOURNAL_PROFILES`、WCAG `contrast_ratio`、schema 校验） | 纯 Python（可选 `jsonschema`） | 实测 `contrast_ratio('#FFFFFF', '#527FA2') = 4.272`；其 `JOURNAL_PROFILES` 将 Science/Cell `min_pt` 全写 5.0（与自家 `validate_fonts.py` 的 6.0 冲突），且缺少官方核对日期与格式/DPI 字段，不如 K-Dense `publisher_profiles.json` + `palette_audit.py` 完整 | **📋 reference-only**（借鉴其 `pnas` 87/178 mm 参考数据与 `theme` 统一配置思想） |
| `skills/svg-figure/scripts/editor_prep.py` | 将 SVG 转为 Illustrator/Affinity 安全方言（烘焙 `marker-end`、展开 `text-anchor`、拍平嵌套 `<svg>`、精简 `font-family` 栈、换算 `px` 字号） | **强依赖 `lxml` + `svgpathtools` + `fontTools`** | 本机未装 `lxml` 时直接 `ModuleNotFoundError`；功能直击 Illustrator 导入痛点 | **⏳ P2 高价值候选**（待去除 `lxml`/`svgpathtools` 硬依赖改为适配 `rs_xml_compat` + `svgelements` 并在实机 Illustrator 验证后评估纳入） |
| `agents/figure-qa-scripts/check_plot_script.py` | AST 静态扫描绘图脚本的 rcParams 字号与 `savefig` 参数 | 纯 Python | 仅面向自由编写脚本的静态提醒，不替代产物级 `qa_svg.py` | **📋 reference-only** |
| `skills/svg-primitives/` | `drawsvg` 封装的流程图图元库（自动缩放文字、边缘吸附箭头、括号分组） | `drawsvg`、`fontTools` | 面向 `drawsvg` 独立管线，与本仓库手写/Matplotlib SVG 管线不兼容 | **📋 reference-only**（P2 升级 `nature_svg.py` 贝塞尔箭头与分组括号时参考接口） |

---

### 2.3 SciPilot Figure Skill（MIT）

| 模块 | 功能 | 依赖 | 实测结果 | 复用决策 |
|---|---|---|---|---|
| `scripts/setup_style.py` | Nature / Science / IEEE / General 样式 + CJK 字体按优先级检测与负号修正 | Matplotlib（可选 SciencePlots） | 实测 `--list-fonts` 正确列出 16 种 CJK 字体（`Noto Sans CJK SC` 居首）；但其 `JOURNAL_PRESETS` 将 Science 单栏错设为 3.5 in（实际 57 mm / 2.25 in）且无 Cell 预设 | **📋 reference-only**（借鉴其 `CJK_FONT_PRIORITY` 排序与 `axes.unicode_minus=False` 策略；样式与期刊宽度采用更准确的 K-Dense） |
| `scripts/visual_qa.py` | 在 Matplotlib 内存对象上双通道（`warnings` + `logging`）拦截缺字，并检测用户文本越界和刻度重叠 | Matplotlib | 实测 `demo` 正确报出越界文本与刻度重叠；但本仓库产物级 `qa_svg.py`（FontTools + Inkscape 精确几何）覆盖面更广 | **📋 reference-only**（可借鉴双通道缺字捕获用于后续增强 `bio_plot.py` / `plot_data.py` 渲染告警） |
| `scripts/layout_tools.py` | `add_panel_labels()` 统一 points 偏移对齐子图编号 + `finalize_figure()` | Matplotlib | 代码简洁，但将 `science` 面板标签设为小写（与 Science 官方大写 `A, B, C` 规范不符） | **📋 reference-only** |
| `scripts/check_figure.py` | PDF 字体类型与位图 DPI 检查 | Pillow、pypdf | R5 已证实其 PDF 字体检查对 CID TrueType 误报“可能未嵌入”，不如 PyMuPDF 与 K-Dense `image_metadata.py` 准确 | **❌ 不纳入** |
| `scripts/profile_data.py` | 自动数据画像与选图建议 | pandas、numpy、scipy | T1 已证实无法识别技术复孔与独立实验 | **❌ 不纳入** |

---

### 2.4 figure-compositor（MIT）

| 模块 | 功能 | 依赖 | 实测结果 | 复用决策 |
|---|---|---|---|---|
| `figure_compositor/compose_figure.py`（2484 行） | 2D 网格/自定义 hero 布局多面板拼图、A4 画布约束、矢量/位图混合导出 | Pillow（必需）、PyMuPDF（可选） | 源码审查发现其 `JOURNAL_DEFAULTS` 存在多处错误（如将 Cell 面板标写成小写、IEEE 双栏写成 252 mm、Nature 标签写成 15 pt）；架构以光栅拼装为主，不如本仓库 `compose_svg.py` 的可编辑 SVG 命名组与语义引用重写干净 | **📋 reference-only**（P1 升级 `compose_svg.py` 2D 网格布局时参考其 JSON 配置语法，不复制代码） |

---

### 2.5 Scientific SVG Redraw（无许可证）

| 模块 | 功能 | 依赖 | 核验结果 | 复用决策 |
|---|---|---|---|---|
| `scripts/ai_svg_check.py` / `scripts/svg_primitives.py` / `references/redraw_guidelines.md` | Illustrator 兼容风险静态清单（`marker`/`symbol`/`use`/`filter`/`dominant-baseline`/`rgba()`/`var()` 等）与简易 SVG 拼装函数 | 纯 Python | 2026-12-29 复查仓库根目录与 GitHub API：**仍无 LICENSE 文件，`license: null`** | **🚫 `not-included`（严格禁止复制任何代码）** |

---

## 3. P0 复用与自研边界总结

1. **直接原样 vendor（零改动源文件，SHA-256 入库 `third_party/manifest.json`）**：
   - K-Dense `publisher_profiles.json`、`color_palettes.py`、`_common.py`、`palette_audit.py`、`style_presets.py`（全部 MIT，经本轮实跑验证通过）。
2. **深化利用已 vendor 模块**：
   - Research Skills `rs_validate_fonts.py`（接通 `--journal nature/science/cell/pnas` 与 formal findings）。
   - Research Skills `rs_palette.py`（接通统一多预设允许色列表）。
3. **适配层自研（`scripts/journal_presets.py`）的必要性**：
   - 上游没有单一库同时整合：K-Dense 期刊宽度/样式/WCAG+灰度审计 + Research Skills 最小字号契约 + 本项目个人低饱和 Nature 风格（`personal`）+ 跨平台可复现字体模式（`reproducible` vs `journal`）+ 现有 CLI 100% 向后兼容契约。通过薄适配层 `journal_presets.py` 作为全技能包的 Single Source of Truth，彻底消除此前 4 套分裂调色板与硬编码画布宽度的问题。
