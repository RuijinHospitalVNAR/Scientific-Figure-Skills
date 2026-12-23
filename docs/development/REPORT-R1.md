# 交付报告 — draw-nature-figures v2.0-R1（独立审核返修版）

日期 2026-12-23 · 状态：**工作区候选版，已本地验证，未发布** · 前序：v2.0 候选包（SHA-256 前 16 位 `748e136e427b5791`）经独立审核"退回修订"，本版按《Nature绘图_v2.0_独立审核与返修单》与"开源优先、模块化复用、专业能力自主扩展"九条原则完成返修。

## 1. 结果总览（全部实测）

| 验收项 | 命令（工作区根，全新目录） | 结果 |
| --- | --- | --- |
| 固定基准 | `python -B nature_figure_benchmark.py --out bench/run_r1_b --baseline …check_svg.py --candidate …qa_svg.py` | 原版 `B:1,G:5`；候选 **`B:5, G:5, invalid:0`** |
| 审核方 21 项独立回归 | `python -B bench/r1/figure_v20_regression.py draw-nature-figures --out bench/r1/regress_r1_b` | **21/21 PASS**（返修前 5/16 未通过；通过项零退化） |
| 扩展验证（审核单之外） | `python -B bench/r1/verify_qa_extended.py <新目录>` | 12/12 PASS：V1–V4/P 探针双引擎、基准 B/G 在 `--engine inkscape` 下全对、A5 逆映射（非零 viewBox/留白/`preserveAspectRatio=none`，与 FontTools 中心差 0.0 mm）、缺字渲染回退（模拟无 CJK 字体环境 `P_cjk_bad` 以 error 检出，`engine.complete=true`）、事务修复与复杂连接器转人工 |
| G0 一键复现 | `python -B deliverables_r1/run_all.py --out deliverables_r1/first_run_1` | 全部产物 SVG 0 QA 错误；原版/新版 10 个基准样例首次对照一致；清单含全部输入/输出 SHA-256 |

数据绘图对照（`bench/r1/test_plot_controls.py`，14/14 PASS）：标准三表、低浓度 0/0.01/0.1/1/10、整档缺失断线、文字型命中（yes/no/negative/unknown/true/false）、数字型样本号 101/102/103、列乱序/时间列/replicate 列稳定性、无零对照+6 次独立实验、缺前/缺后/全缺、单位规则（未指定不虚构、a.u. 仅显式）。

## 2. 开源策略转型（本轮核心）

按用户九条原则执行，完整调研见 **`bench/r1/survey/MODULE-SURVEY.md`**，许可证与版权声明见 **`draw-nature-figures/THIRD_PARTY_NOTICES.md`**。此前"GitHub 不可达"结论已修正：仅 git 协议被重置，本轮经 codeload/api.github.com 实际获取 5 个仓库并固定 commit（本地 zip 与 HEAD 树逐 blob `exact_match=true`，`bench/r1/survey/runs/github_versions.json`）。

**正式纳入（全部通过上述实测）：**
| 模块 | 版本/commit | 许可证 | 用途 |
| --- | --- | --- | --- |
| svgelements | 1.9.6 | MIT | `scripts/_vendor/svgelements/`：路径精确 bbox（弧线/贝塞尔极值）、transform 解析；`S/s`、`T/t` 先展开为显式曲线规避上游反射缺陷（实测误差 3.69→0） |
| Research Skills `validate_fonts.py` | v0.14.2 @ `20e020cf` | BSD-3-Clause | `scripts/_vendor/rs_validate_fonts.py`（仅 import 回退改动）：期刊最小字号物理校验 |
| Research Skills 调色板合规函数 | 同上 | 同上 | `scripts/_vendor/rs_palette.py`（摘取 5 函数）：`--check-palette` 个人调色板审计 |

**自研保留及理由**（原则 5，详见调研报告 §4）：FontTools 逐字多家族回退度量（候选开源为 0.45em 估宽，漏报 B1 文字重叠——已实测）、事务式 `--fix`（无开源实现满足 A4 验收语义）、固定基准 code 契约与 data-* 语义、嵌套视口/非零 viewBox 建模（svgelements reify 在该探针误差 95–149 单位）、Inkscape 渲染回退与校准。

**不纳入**：Scientific-Svg-Redraw（无许可证，只读参考其风险清单语义）；figure-compositor、SciPilot、K-Dense scientific-visualization（SHA 已固定，最小实跑未完成 → 待验证清单，原则 9）。

## 3. 审核单逐项返修对照

| 审核编号 | 修复 | 验证 |
| --- | --- | --- |
| A1 嵌套视口/非零 viewBox | 裁剪框在父坐标系建立后再映射；viewBox 原点与可见范围分离；`preserveAspectRatio` 精确建模，不支持的值报 `unsupported_structure` | 回归 nested_clip/nonzero_viewbox PASS；扩展 A5 四场景 PASS |
| A2 文字布局/缺字 | 父 text x/y 初始化、显式 x 划分锚定块、整块 anchor；缺字时 Inkscape 渲染框回退，不可回退则 `complete=false` 降级 warning | tspan_xy、`sim_linux_P_cjk_bad`（error 检出）PASS |
| A3 圆形边界/容器 | 箭头尖端到目标真实轮廓距离；容器取独立边框（`data-panel-frame`/frame id），不吸收被测文字；深度插入改 warning；豁免对象输出来源与理由；被裁文字报 `clipped_text` | 回归 circle PASS；新增 `shape_text_overlap` 检查图符压字 |
| A4 原图保护（阻断） | `--fix` 同路径/同文件拒绝（exit 2）；只移动纯文本自身 x/y，绝不改写祖先变换；每次移动后全图复检+锁定区避让+失败回滚；多段/子变换连接器转人工 | 回归 scale_preserved/input_protected PASS；扩展复杂连接器与 approximate 禁修 PASS |
| A5 Inkscape 逆映射 | 校准与查询均走完整页矩阵正/逆变换（非零原点、留白、非等比） | 校准期望=实测 px；扩展 A5 中心差 0.0 mm |
| A6 引擎统一/退出码（阻断） | `--engine approximate` 结构化 JSON、`measurement_incomplete`、几何错误降 warning；估测禁用全部文本修复；qa 失败时 plot_data 退出 1（`draft_qa_failed`）；qa_svg 退出 2 时输出结构化 JSON | 回归 approximate/qa_exit/provenance PASS |
| A7 弧线 bbox | svgelements 精确极值 + S/T 展开 | 回归 arc_bounds `(0,-50,100,0)` PASS |
| B1–B5（数据绘图，阻断） | 角色互斥与显式覆盖优先、response 候选制；剂量真实 log10 坐标（零 dodge）、0 对照独立槽位、run 线型循环、缺档断线；命中显式解析 true/false/unknown、无旗标不出阳性图例、ND 无 rank；来源仅显式声明（`--synthetic/--source/未指定`）；summary 记录哈希/行号/排除/实际参数/可运行 reproduce；QA 失败退出 1 | 回归 9 项 + 本地 14 项对照全 PASS |
| C1 组图引用（阻断） | 从原始值单次映射重写（id/url/href/ARIA/`data-target`/`data-container`/CSS），类选择器加 `#panel-x` 作用域 | 回归 custom_refs/clip_ref PASS |
| C3 白名单 | script/事件属性/foreignObject/@import/外部 url/动画元素全部拒绝且不写输出 | 冒烟 5 类拒绝 rc=1 无输出文件 |
| C4 参数校验 | 正宽/正权重/间隙/标题宽度校验，标题实测换行，`reproduce` 为完整 shlex 命令并记录输入哈希 | 冒烟长标题换行 PASS |
| E1 局部编辑 | tspan 子结构默认拒绝扁平化（`--allow-flatten` 显式）；锁定失败/目标缺失不写 `--out`（事务式） | 回归 edit_lock PASS；冒烟 not_written/lock_failed PASS |
| D 图面（S1/S2/D1/M2） | S1 单候选 + 可辨 Ig 样 β 三明治折叠 + "Hypothetical binding"；S2 通用阶段名、卡片独立边框 `data-container` 绑定、副标题实测换行；M2 面板 a 图符+文字横排、说明精简、合成后最小 6.16 pt（正文 ≥8.4 pt）；D1 与 M2b 同源联动重绘 | 全部图 qa_svg 0 错误 0 警告，期刊 5 pt 校验 0 问题；目检 PNG 确认 |
| E2/E4 文档 | composition.md 删除 Illustrator 未验证断言；qa.md 全面同步新行为（估测、裁剪、缺字、无元数据箭头、修复限制、物理字号报告）；SKILL.md 触发收窄 | 文档重写完成 |
| G0 验收包 | `deliverables_r1/run_all.py`（相对路径一键复现 8 项 + 原版/新版对照 + SHA 清单）、独立 D1 三格式、`M2_panel_a.svg`、生成脚本 `make_r1_figures.py` 入包 | `first_run_1` 实跑通过 |

未验证项（如实标注）：Illustrator 实机导入、宿主自动触发、Linux/无 Arial 环境（已用受限字体模拟替代验证）、figure-compositor/SciPilot/K-Dense 最小实跑（待验证清单）。

## 4. 复现命令

```powershell
python -B nature_figure_benchmark.py --out bench/run_r1_XX --baseline draw-nature-figures/scripts/check_svg.py --candidate draw-nature-figures/scripts/qa_svg.py
python -B bench/r1/figure_v20_regression.py draw-nature-figures --out bench/r1/regress_r1_XX
python -B bench/r1/verify_qa_extended.py bench/r1/qa_ext_XX
python -B bench/r1/test_plot_controls.py bench/r1/plot_controls_XX
python -B deliverables_r1/run_all.py --out deliverables_r1/first_run_XX
```

依赖同 v2.0（Python 3.11、Matplotlib、pandas、FontTools、PyMuPDF、Pillow、Inkscape 1.4）；新增 vendored 模块随技能分发、无需安装。交付物：`deliverables_r1/`（8 项任务成品 + RUN_REPORT）、返修包 `review_package_r1/` 与同名 zip。
