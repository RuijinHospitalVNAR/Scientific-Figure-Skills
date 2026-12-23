# Changelog

本文件记录所有值得注意的变更。格式参考 Keep a Changelog，版本遵循语义化版本。

## [Unreleased]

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
