# 开源模块级调研报告（v2.0-R1，开源优先策略）

日期：2026-12-23　·　全部结论基于本机实际运行的命令与输出，证据文件在 `bench/r1/survey/runs/`。

## 1. 来源固定与获取方式

此前误判"GitHub 不可达 → 外部代码不可得"，实际只是 `git` 协议被重置；本轮经 `codeload.github.com` 整仓 zip + `api.github.com` commit 查询实际获取并核验。五个仓库的 HEAD 树与本地 zip 逐 blob 比对 **exact_match=true**（`runs/github_versions.json`，查询时间 2026-12-23T09:16Z）：

| 项目 | 仓库 | 分支/commit | 许可证 | 本地源码 |
|---|---|---|---|---|
| SciPilot Figure Skill | Haojae/scipilot-figure-skill | main @ `43098ddb`（2026-06-15） | MIT | `bench/r1/vendor_src/x_scipilot/` |
| Research Skills（figures 插件） | neuromechanist/research-skills | main @ `20e020cf`（2026-12-22） | BSD-3-Clause（© 2026 Seyed (Yahya) Shirazi） | `bench/r1/vendor_src/x_research-skills/` |
| Scientific SVG Redraw | ShiweiWu-545/Scientific-Svg-Redraw | main @ `ae2a9e8b`（2026-09-22） | **无许可证文件（GitHub SPDX=null）** | `bench/r1/vendor_src/x_svg-redraw/`（只读参考） |
| figure-compositor | chinure/figure-compositor | master @ `4217bb58`（2026-05-23） | MIT | `bench/r1/vendor_src/x_figure-compositor/` |
| scientific-agent-skills（含 scientific-visualization / scientific-schematics 技能） | K-Dense-AI/scientific-agent-skills | main @ `e4e38c16`（2026-12-21） | MIT | `bench/r1/vendor_src/x_scientific-agent-skills/` |

独立仓库 "Scientific-Visualization" / "scientific-visualization"：GitHub API **HTTP 404**，不存在同名独立仓库；用户所指应为 K-Dense scientific-agent-skills 内的 `scientific-visualization` 技能（已按上表获取）。

pip 包（装于 `bench/r1/pylib`，`runs/pip_install_*.txt`）：svgelements **1.9.6（MIT，© 2019 meerk40t，纯 Python，numpy 仅可选加速）**、svgpathtools **1.8.0（MIT，© 2015 Andrew Allan Port，依赖 numpy/scipy 二进制）**。

## 2. 几何库实测结论（决定 qa_svg 的替换方式）

证据：`runs/geom_exact_verification.json`、`runs/svg_libs_test_stdout.txt`、`runs/exact_affine_bbox_test.json`、`runs/matrix_parse_cases.json`（密集采样 2000 点为真值）。

| 能力 | svgpathtools 1.8.0 | svgelements 1.9.6 | 结论 |
|---|---|---|---|
| 圆弧极值 bbox（`M0 0A50 50 0 0 1 100 0`） | ✅ (0,-50,100,0) | ✅ (0,-50,100,0) | 两者均修复我们 v2.0 的 A7（高度 0）缺陷 |
| 一般 C/Q 极值 bbox | ✅ 误差 ≤1e-8 | ✅ 误差 ≤1e-8 | 任一库都优于自研控制点 bbox |
| **`s`/`t` 平滑链反射控制点** | ✅ 正确 | ❌ **少算 3.69 单位**（`M10 20q15-30 30 0t25 10s20 40 40 0z` 真值 y-max 47.778，se 给 44.084） | 我们在 `qa_svg.path_bbox` 先把 S/T 展开为显式 C/Q 再交给 svgelements，实测恢复 47.778 |
| SVG transform 字符串解析 | ❌ 需自写（探针 20 例 10 错） | ✅ `Matrix("translate…")` 与我们的 (a,b,c,d,e,f) 行向量约定一致（`matrix` 回归例误差 <1e-7） | 用 se.Matrix，失败时回退自研解析 |
| 依赖可移植性 | numpy+scipy 二进制，**不可跨平台 vendor** | 纯 Python 单文件（342KB），可 vendor | 选 **svgelements vendored**；svgpathtools 仅留在 bench 交叉验证 |

## 3. 逐项目逐模块复用决策

### 3.1 Research Skills / figures（BSD-3-Clause）——**本轮最大复用来源**
| 模块 | 实测 | 决策 |
|---|---|---|
| `agents/figure-qa-scripts/check_svg.py`（33KB） | 实跑 13 个固定 fixture（`runs/rs_check_svg_bench_default/`、`rs_check_svg_regress_default/`）。**对我们的 B1 文字-文字重叠返回 status=ship、findings=[]（漏报）**；几何段依赖 lxml+shapely，无 shapely 时整段 unavailable（`rs_check_svg_no_shapely_B1/`） | 不整体替换 `qa_svg.py`：它没有文字-文字重叠、data-container 语义、逐字 CJK 度量与 `--fix` 契约。**摘取调色板合规函数**（`_hex_to_rgb/_rgb_distance/_is_near_gray/_extract_fill_stroke_colors/_palette_compliance`）vendor 为 `scripts/_vendor/rs_palette.py`（去 lxml/theme 依赖，接个人调色板白名单） |
| `scientific-figure/scripts/validate_fonts.py` | 实跑自建 4 文本小字号 fixture：正确报出 2 处 <5pt（`runs/rs_validate_fonts_small/`）；物理 pt 换算（mm viewBox→pt）与我们实测一致 | **vendor 为 `scripts/_vendor/rs_validate_fonts.py`**（唯一改动：`from lxml import etree` 换成 lxml/stdlib ET 双导入，无 lxml 主机可运行），接入 `qa_svg --json` 的 `typography.journal_minimum_check` |
| `skills/svg-primitives/`（drawsvg 生成库 + fontTools 度量 + validation） | 读源码+接口：它是**生成端**图元库（LabeledBox/Arrow/Bracket），validation 面向它自己 drawsvg 输出的 layer 结构 | 不引入：与我们的手写/Matplotlib SVG 结构不匹配；其 metrics 思路（fontTools 优先、Pillow 回退）我们已实现 |
| `lib/theme.py`、`figure-bible` | 读接口：主题 JSON→调色板 | 暂不引入（个人风格已固化为 `PERSONAL_PALETTE` + style-reference.svg） |

### 3.2 svgelements 1.9.6（MIT）——**vendor 直接复用**
vendor 至 `scripts/_vendor/svgelements/`（未改源文件，附 LICENSE）。用途：`path_bbox`/`path_outline`（弧线/贝塞尔精确极值，配 S/T 展开）、`parse_transform` 首选解析、圆/椭圆内点判定辅助。无 numpy 环境验证可用（纯 Python 回退精确）。

### 3.3 Scientific SVG Redraw（无许可证）——**只读参考，不复用代码**
`scripts/ai_svg_check.py`（stdlib ET）的高风险标签/属性清单（foreignObject/script/animate…、 Illustrator 导入风险 WARN 表）与 `check_svg` 思路可参考；因无许可证，**任何代码不复制**，只在文档层面借鉴风险清单语义。`scripts/svg_primitives.py` 同样只读。

### 3.4 figure-compositor（MIT）与 SciPilot（MIT）——**待实跑验证（原则 9 清单）**
- figure-compositor `compose_figure.py`（97KB 单文件）：R1 调研代理在中止前未完成其最小实跑；**列入待验证清单**，不提前纳入。若后续实测其 ID/clip 重写优于 `compose_svg.py` 再评估 vendor（C1 现已用单次映射实现并通过 custom_refs/clip_ref 回归）。
- SciPilot `check_figure.py`/`visual_qa.py`：v2.0 期 T1 做过初步试验（`bench/scratch/ext/scipilot/`），R1 未重跑；**列入待验证清单**。
- K-Dense scientific-visualization 的 `assets/nature.mplstyle`/`style_presets.py`：与个人 Nature 风格（原则 7 保留）重叠，未实跑对比；**列入待验证清单**，不直接替换风格资产。

## 4. 自研保留模块及开源实现无法满足的具体原因（原则 5）

| 自研模块 | 保留原因 |
|---|---|
| `FontToolsEngine` 逐字多家族回退度量 | RS check_svg 用 0.45em 经验估宽（其注释自认"keeps tightly-fitted labels from being flagged"），无法支撑我们 0.6mm 容差的 overlap/overflow 判定；svg_primitives metrics 无逐字回退与 unresolved 主字体追踪 |
| `--fix` 事务式局部修复 | 无任何候选项目实现"移动文字本身、保留组变换、修后全图复检、失败回滚、同路径拒绝"语义（A4 验收为审核单独有要求） |
| 检查 code 契约与 data-* 语义 | 固定基准与审核回归钉死 `text_overlap/outside_canvas/overflow/arrow_gap/duplicate_id` 等 code 与 `data-container/data-target/data-tip` 语义 |
| 嵌套 `<svg>` 视口/非零 viewBox/preserveAspectRatio 建模 | RS check_svg 完全不处理嵌套视口；svgelements 的 reify bbox 在嵌套视口探针中误差达 95–149 单位（`svg_libs_test_stdout.txt`） |
| Inkscape 渲染回退与校准 | P_cjk_bad 缺字场景需要渲染实测兜底；候选项目均无此机制 |

## 5. 纳入清单（通过实测后才正式纳入，原则 8）

| 纳入项 | 版本/commit | 许可证 | 验证 |
|---|---|---|---|
| `scripts/_vendor/svgelements/` | 1.9.6 (PyPI wheel，文件未改) | MIT（附 LICENSE） | 固定基准 5/5+5/5、21/21 回归、扩展 12 项（含 arc/平滑链/矩阵） |
| `scripts/_vendor/rs_validate_fonts.py` | figures v0.14.2 @ `20e020cf`，仅改 import 回退 | BSD-3-Clause（附 LICENSE-research-skills.txt） | 小字号 fixture 报 2 处 <5pt；无 lxml 环境实测可用；`typography.journal_minimum_check` 输出 |
| `scripts/_vendor/rs_palette.py` | 同上，函数摘取+签名简化 | BSD-3-Clause（同上） | D1 实图 palette 合规 0 命中；`--check-palette` 输出 off_palette |
| `scripts/_vendor/rs_xml_compat.py` | 自研胶水（stdlib ET→lxml 子集） | 项目自有 | 供上两项无 lxml 回退 |

复核命令（工作区根）：`python -B bench/r1/verify_qa_extended.py <全新目录>`；版本证据 `bench/r1/survey/runs/github_versions.json`。
