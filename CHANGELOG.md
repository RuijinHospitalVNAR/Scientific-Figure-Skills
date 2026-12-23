# Changelog

本文件记录所有值得注意的变更。格式参考 Keep a Changelog，版本遵循语义化版本。

## [Unreleased]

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
