# Changelog

本文件记录所有值得注意的变更。格式参考 Keep a Changelog，版本遵循语义化版本。

## [Unreleased]

### 视觉/PPT 融合优化与第三方清单登记 · 2026-12-30

- **瘦身 `visual-deck-builder/SKILL.md`**：从 623 行渐进式精简至 126 行，详细规程无损下沉至 `references/runtime-and-revision.md` 与 `references/full-workflow-guide.md`。
- **打通论文图 → PPT 调色板与字体桥接**：新增零依赖脚本 [`skills/visual-deck-builder/scripts/export_journal_palette.py`](skills/visual-deck-builder/scripts/export_journal_palette.py)，直接读取 `draw-nature-figures/scripts/journal_presets.py` 输出 `nature`/`science`/`cell`/`pnas`/`personal` 统一配色与无衬线字体 JSON 契约。
- **第三方合规登记**：将迁入的 6 项视觉/PPT/动画技能按 `AGENTS.md` §3 规范登记至 `third_party/manifest.json`（标记 `pending-verification`，`tools/check_third_party.py` 15/15 通过）。
- **文档与 CI 覆盖**：更新顶层 [`README.md`](README.md) 补全 7 项技能总览与 `install.sh` 一键安装指引；新增跨平台离线回归测试 [`tests/regression/test_visual_palette_bridge.py`](tests/regression/test_visual_palette_bridge.py) 并接入 `.github/workflows/ci.yml`。

### 科研视觉、PPT 与动态演示技能迁入（去芜存菁） · 2026-12-30

- **迁入 6 项视觉/PPT/动画技能**：从姐妹仓库 `Academic-skills-and-plugin-development` 迁入 `visual-deck-builder`、`nature-paper2ppt`（已解耦跨仓库 `../nature-shared` 相对引用）、`nature-image2ppt`、`manim-agent`，以及加注边界声明的 `bizard`（图型选型参考）和 `giiisp-scientific-image-generation`（AI 概念草图辅助，禁用于定量数据图）。
- **去芜存菁**：不整包迁入 34.7 MB `nature-figure` 静态样图包，继续由自研 `draw-nature-figures` 作为出版级数据图/生信图/机制图唯一主力。
- **统一安装与记录**：新增多 Agent 安装器 [`install.sh`](install.sh)（支持 9 类 Agent 目标与 `--symlink`）与迁移记录 [`docs/development/MIGRATION-VISUAL-SKILLS.md`](docs/development/MIGRATION-VISUAL-SKILLS.md)。

### R5/R6 独立审核返修（#59、#60） · 2026-12-29

- **修复 #59（R5-01）**：`evidence` 面板中 `effect` 与 `q` 仅单侧为 `""`/`NA`/`N/A`/`ND` 时不再静默隐藏另一侧有效数值，改为 exit 2（`status="invalid"`）并指明文件、行号与两列取值；双侧同时缺失（`NA,NA`、`ND,ND`、`ND,`、`,`）及正常数值继续按既有规则通过。
- **修复 #60（R6-01）**：`network` 面板默认强制无向配对唯一性（反向重复 `A→B` / `B→A` 返回 exit 2 并指明重复行）与两层节点标识互斥（`source` 归属 `layers[0]`、`target` 归属 `layers[1]`，禁止跨列同名串层及未声明 `source == target`）；若配对双组学表有意共享裸基因名（如 `examples/r6/layout.json`），需显式声明 `"shared_feature_ids": true`。同步更新 `references/bioinformatics.md` 与 `test_bio_plot.py` / `test_bio_r6.py` 回归测试。

### P2 科研示意图组件库与 `nature_svg.py` 生物医学图元扩展 · 2026-12-29

- **扩展 `scripts/nature_svg.py`**：新增 `ellipse`、`polygon`、`polyline`、`curved_arrow`、`orthogonal_arrow`、`inhibitory_arrow`（均携带 `data-tip`、`data-qa-arrow="1"` 与可选 `data-target` 元数据）、`badge`（自动测宽 + `data-container`）、`callout`、`multiline_text` 与延迟加载的 `fig.bio` 访问器，100% 保持原 API 向后兼容。
- **新增零外部依赖生物医学组件库 `scripts/bio_primitives.py`**：提供 4 大类 16 个参数化矢量组件（膜与细胞：`lipid_bilayer`、`cell`、`vesicle`；蛋白/受体/抗体：`gpcr_7tm`、`nanobody`、`antibody_igg`、`g_protein_trimer`、`receptor_rtk`、`protein_complex`；核酸与基因：`dna_helix`、`rna_strand`、`gene_locus`；湿实验与流程：`multiwell_plate`、`funnel_counts`、`checklist`、`schematic_curve_box`），严格遵守 `scientific-grammar.md`（7TM 规范、VHH/VNAR 单域非 Y 型、示意曲线强制 `schematic_note`），内置 `--list` 与 `--demo` 16 组件目录生成器（`qa_svg.py --journal nature` 实测 0 error、0 warning）。
- **测试与文档**：新增 `tests/regression/test_p2_bio_primitives.py` 并纳入 CI；更新 `SKILL.md`、`references/scientific-grammar.md`、`README.md` 与交付报告 `docs/development/REPORT-P2.md`。

### P1 高频湿实验/临床统计图、生信面板出版级增强与 2D 组图 · 2026-12-29

- **P1-A 湿实验与临床统计图**：新增 `scripts/plot_clinical.py` 并通过 `plot_data.py --task` 透明路由 `group-comparison`（box/violin/bar + 强制独立散点 + 技术复孔先合并 + `--bracket` / Holm 校正 `--stat`）、`survival`（精确 Kaplan–Meier + 删失刻度 + Greenwood 95% CI + 对齐风险表 + 显式 `--logrank`）、`time-course`（SD/SEM/IQR + 个体轨迹 + 缺档断线）、`correlation`（默认不拟合 + 显式 `--trend`）和 `roc`（精确梯形 AUC + 单类别拦截），保持 `summary.json`、`plot_table.csv`、输入防覆盖与 `qa_svg.py` 自检契约。
- **P1-B 生信面板增强**：`journal_presets.py` 新增 20 色扩展分类调色板 `extended_categorical` 与低饱和度连续色图 `resolve_colormap`（`nature_seq` / `nature_warm`）；`bio_plot.py` 与 `bio_advanced.py` 新增火山图计数图例及无重叠基因标注（`label_genes` / `top_n`）、20 簇 UMAP 与可编辑质心标签（`label_clusters`）、`umap_feature` FeaturePlot、空间图物理比例尺（`scale_bar`）、热图顶部 `col_annotations` 样本注释轨、GSEA `metric` 轨与上游 `nes`/`q` 显示、UpSet `show_set_sizes` 集合规模柱、网络图定量线宽图例及 `layout: "circular"`、细胞通讯顶部气泡面积图例与 `color_by: "q"`。
- **P1-C 二维与非对称跨格组图**：`compose_svg.py` 新增 `--grid ROWS COLS` 与 `--layout JSON`（支持跨行/跨列矩形布局、L 形非矩形跨格拒绝、可选本地光栅显微/WB 面板 `type: "image"` 叠加可编辑矢量 `scale_bar` / `channels` / `kda_markers`），单行 CLI 与原 `compose()` API 100% 向后兼容。
- **测试与文档**：新增 `tests/regression/test_p1_capabilities.py`（9 项离线回归）并纳入 CI；更新 `SKILL.md`、`references/`、`README.md` 与交付报告 `docs/development/REPORT-P1.md`。

### P0 多期刊规格预设、统一调色板与无障碍审计（R7 调研落地） · 2026-12-29

- 重新获取 5 个开源科研绘图项目最新源码并完成逐模块实测调研，详见 `docs/development/MODULE-SURVEY-R7.md`。
- 原样 vendor K-Dense `scientific-visualization`（MIT，`cf1d86a1`）的 `publisher_profiles.json`、`color_palettes.py`、`palette_audit.py`、`_common.py`、`style_presets.py` 并通过 SHA-256 清单校验。
- 新增统一适配层 `scripts/journal_presets.py`，消除仓库内 4 套分裂调色板，统一支持 `personal`、`nature`、`science`、`cell`、`pnas` 栏宽、字体模式（`reproducible` / `journal`）、面板标签大小写及 WCAG 2.2 / CIE L* 灰度审计。
- `qa_svg.py` 接通 `--journal`、`--strict-journal`、`--palette` 与 `--audit-accessibility`；`bio_plot.py`、`plot_data.py`、`compose_svg.py` 与 `nature_svg.Figure.from_journal` 接入多期刊预设（默认行为 100% 向后兼容）。
- 同步修复 `README.md` 状态说明与 `agents/openai.yaml` 的 Illustrator 验证边界口径；新增 `tests/regression/test_p0_journal_presets.py` 并纳入 CI。

### R6 生信可视化候选版 · 2026-12-29

- 延续 bio_plot.py 命令，新增 heatmap、pca、gsea、upset、network 与 communication，summary.json 的 version 更新为 R6。
- 记录聚类顺序与树、解释方差、曲线峰值和交集成员数。保留细胞通讯的方向与配体受体标识。
- 新增 6 组合成示例和双平台回归。仅层次聚类按需加载 SciPy。

### R5 生信可视化候选版 · 2026-12-28

- 新增独立的 bio_plot.py 命令、8 类图、1–8 个面板和来源记录，原有 CLI 保持不变。
- 新增显式缺失状态、证据集标记、坐标方向与严格 q 阈值校验，附离线示例和回归测试。
- 复用 K-Dense 的 MIT 样式文件并登记哈希，补充 SciPilot 和 figure-compositor 最小实测。

## [2.0.0-R4] - 2026-12-24

第四轮独立复审（快照 `b3f9c93`，PR #47 合并后）的返修版。4 项数据语义 + 1 项图面 + 1 项交付全部处理，逐项对照见 `docs/development/REPORT-R4.md`。

### Fixed
- **标识文本保真（R4-01）**：CSV 全文本文读入，仅确认定量的列转数值——克隆编号 `00` 不再变成 `0`，`00` 与 `0` 保持为两组。
- **多分组键（R4-02）**：`--group` 支持多列组合组标识（clone × condition 每个组合一条曲线），参数与列序不再改变分析结果。
- **命中字段语义（R4-03）**：`positive_control`（对照标记）、`screen_round`（轮次）不再被当作筛选命中；冲突候选以结构化 `design["blocking"]` 阻断（main 不再用字符串前缀判断停止）；`--flag` 优先。
- **计数列选择（R4-04）**：多个计数候选（reads_pre/reads_post）出图前阻断并要求 `--count`。
- **零浓度标识（R4-05）**：单孔橙色环与数据点共用最终坐标（含零浓度槽位的组内偏移），消除 3.95 mm 漂移。
- **交付（R4-06）**：CI 补入 R3/R4 两套数据语义检查步骤；README 状态更新；examples/r1 全部 SVG/PDF/PNG 与生成脚本重新同步。

### Changed
- `--group` 角色现为列名列表（与 `--independent` 一致）；CSV 读入策略为"文本优先、确认定量才转换"。

## [2.0.0-R3] - 2026-12-24

第三轮独立复审（快照 `11af42d`，PR #38 合并后）的返修版。5 项优先 + 3 项同轮完善全部处理，逐项对照见 `docs/development/REPORT-R3.md`。

### Fixed
- **写盘保护（R3-01）**：`plot_data.py` 输出名逐字使用（`Fig.1.svg` 不再被 `with_suffix` 剥成 `Fig.svg`）；写出前对全部计划输出做解析路径与文件同一性检查，与输入冲突即 exit 2 不写盘；输入哈希在读入时记录。
- **命中判定（R3-02）**：排除 qc 前缀与泛用 `_flag` 后缀；多个命中候选冲突时计算前确认；`--flag` 显式指定优先，命中集合与列顺序无关。
- **独立实验（R3-03）**：`--independent` 支持多列组合实验标识（每个组合独立成线）；同一孔位在同一实验/剂量重复出现时先确认读数关系。
- **行级追溯（R3-04）**：分组/实验/剂量键缺失的行显式排除并记录行号与原因；缺失剂量绝不自动改为 0。
- **计数语义（R3-05）**：负数与百分比类计数列计算前拦截（显式映射同标准）；缺失计数的条目显式排除；图注计数措辞使用实际列名。
- **缺字段反馈（R3-06）**：每种图型前置校验全部必需字段，指名缺失字段与可用参数（修复 paired 缺 id、dose-response 缺剂量两处崩溃）。
- **复现路径（R3-07）**：清单相对路径以本轮输出目录为基准，支持仓库外 `--out`。
- **CI/文档（R3-08）**：工作树清洁检查改为显式断言；README 状态更新。
- **图面（§4）**：S1 结合物前片 3 枚同向箭头减为 2 枚；数据图图注精简为读取要点（对数轴、零对照、单孔环、来源），方法论说明移至 summary。

### Changed
- `--independent` 角色现为列名列表（单列为单元素列表）；数据图图注移除方法论语句（保留在 summary.processing_log）。

## [2.0.0-R2] - 2026-12-24

第二轮独立复审（快照 `c283b4d`，PR #26 合并后）的返修版。复审 6 项必须修复 + 5 项同轮修复全部处理，逐项对照见 `docs/development/REPORT-R2.md`。

### Fixed
- **组图写盘保护（R2-01）**：`compose_svg.py` 在写盘前比较全部输出（SVG/PDF/PNG/报告）与输入的解析路径及文件同一性，冲突即拒绝（exit 2，输入保留原字节）；读入时记录哈希，写出后复查输入未被修改。
- **重复行与缺失分组（R2-02）**：同实验同剂量多行且无技术复孔列 → 计算前返回 `needs_confirmation`（不再静默保留首行）；分组键为空的行显式排除并记录行号与原因（不再静默丢弃）。
- **命中字段（R2-03）**：移除任意二值列回退——`qc_pass` 之类的质控列不再被当成筛选命中；只接受命中命名字段或 `--flag`。
- **丰度语义（R2-04）**：计数列含小数 → 计算前确认（不再把 0.6 强转成 0 并宣称 "0 reads"）；柱标签按值格式化。
- **坐标单位（R2-05）**：`--unit` 只作用于纵轴；横轴单位仅取自剂量列名或 `--dose-unit`。
- **复现门控（R2-06）**：`run_all.py` 检查全部必需步骤退出码、E1 编辑状态、M1 校验与产物清单，任一失败顶层即失败；`make_r1_figures.py` 检查组图退出码；CI 纳入完整示例复现、故障注入与工作树清洁检查。
- **歧义列预检（R2-07）**：未分配的歧义列在实验/剂量组内取值不一致时，计算前返回确认（不再先聚合 6 行成 3 个均值）；指定 `--independent` 后正常出图。
- **单实验图例（R2-08）**：仅一组时不再重复 `add_artist`（消除 Sample/MFI 文本自重叠导致的 draft_qa_failed）。
- **缺字段崩溃（R2-09）**：`--task` 指定但必需列缺失时返回可解析 JSON 与退出码 2（修复 IndexError）。
- **M2 面板 a 脚注（R2-10）**：删除与图注重复的行内说明，脚注行距 26→34 单位；FontTools 与 Inkscape 双引擎零重叠。
- **复现目录（R2-11）**：合成输入写入本轮产物目录，不再改写仓库内 `examples/r1/inputs`；支持 `--inputs` 与仓库外输出路径。
- **跨平台字体（复审 §3 发现）**：matplotlib 统一 DejaVu-first（全平台随包分发，排版与 SVG 主字体一致）；`measured_wrap` 在 300 DPI 测量（110 DPI 的小字号提示量化曾使换行行在导出后超宽）。DejaVu 受限字体环境下 5 张图 0 错误。

### Added
- `tests/regression/figure_r1_checks.py`：复审方 12 项专项检查（含 `--gate` 故障注入）纳入 CI。

## [2.0.0-R1] - 2026-12-23

独立审核返修版（分支 `r1/v2.0-R1`，经 Pull Request 审核）。审核单 A1–A7、B1–B5、C1–C4、D1–D3、E1–E4、G0 逐项处理，详见 `docs/development/REPORT-R1.md`。

### Fixed
- **原图保护**：`--fix` 拒绝与输入同路径；只移动文本自身坐标，不再改写祖先变换；每次移动后全图复检、锁定区避让、失败回滚；多段/子变换连接器转人工。
- **测量完整性**：`--engine approximate` 与缺字场景输出结构化结果并标记 `measurement_incomplete`，几何错误降级为 warning；缺字时自动用 Inkscape 渲染框回退。
- **几何**：嵌套 `<svg>` 视口裁剪框在父坐标系建立；非零 viewBox 与 preserveAspectRatio 精确建模；弧线/贝塞尔精确 bbox；箭头尖端到圆形真实边界距离；独立容器边框；被裁文字单独报告。
- **数据绘图**：角色互斥与显式覆盖优先；真实 log10 剂量坐标（取消 dodge）；0 对照独立槽位；缺整档断线；命中显式解析 true/false/unknown；ND 无 rank；来源与单位不虚构；QA 自检失败退出非 0。
- **组图/编辑**：ID 与所有引用单次映射重写（含 `data-target`/`data-container`/CSS）；类选择器面板作用域；静态 SVG 白名单；标题换行与参数校验；tspan 默认拒绝扁平化；锁定失败不写目标文件。

### Added
- 开源模块纳入：svgelements 1.9.6（MIT）、Research Skills `validate_fonts.py` 与调色板函数（BSD-3-Clause），见 `third_party/manifest.json` 与 `THIRD_PARTY_NOTICES.md`。
- 新增独立回归：21 项审核回归、12 项扩展验证、14 项数据对照、盲测变体评分。
- `qa_svg.py` 新增 `typography`（物理字号正文/辅助分类 + 期刊最小字号校验）、`--check-palette`、`shape_text_overlap`、`clipped_text`、`unsupported_structure`、豁免对象来源输出。
- 仓库治理：AGENTS.md、第三方清单校验工具、Windows/Linux CI、规范目录结构。

## [2.0.0-baseline] - 2026-12-23

独立审核前的 v2.0 候选版，作为本仓库初始开发基线保留（文件哈希与审核包一致）。

### Added
- 增强几何检查器 `qa_svg.py`（`--json`、`--fix`、`--engine`、`--tolerance-mm`）与旧接口 `check_svg.py`。
- 按实验设计选图的 `plot_data.py`（剂量-反应、配对前后、排序计数）。
- 组图与导出 `compose_svg.py`、局部编辑 `edit_svg.py`、可编辑 SVG 工具 `nature_svg.py`。
- 参考文档 `visual-spec.md`、`scientific-grammar.md`、`qa.md`、`data-plotting.md`、`composition.md`。
- 固定基准 `tests/benchmark/nature_figure_benchmark.py` 与原始研发任务书、独立审核报告。

### Known issues (v2.0)
- 独立审核结论：退回修订（阻断 7 项、应修 13 项、建议 5 项），详见 `docs/review/`。R1 返修见分支 `r1/v2.0-R1`。
