# Examples

| 目录 | 内容 |
|---|---|
| `v2.0-baseline/` | 独立审核前的 v2.0 候选版成品（**含已知缺陷**，仅作基线对照，不要直接使用）：S1/S2/E1/D2/D3/M1/M2 的 SVG/PDF/PNG、输入 CSV 与任务 prompts |
| `r1/` | v2.0-R1 返修版成品与生成脚本（分支 `r1/v2.0-R1` 提供） |

基线示例的已知问题见 `docs/review/Nature绘图_v2.0_独立审核与返修单.md`（浓度轴错位、命中判定、来源标注、图面说明过密等）。R1 示例由 `examples/r1/make_r1_figures.py` 与 `run_all.py` 从源数据重新生成，QA 必须零错误。
