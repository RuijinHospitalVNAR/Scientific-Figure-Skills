# Examples

| 目录 | 内容 |
|---|---|
| `v2.0-baseline/` | 独立审核前的 v2.0 候选版成品（**含已知缺陷**，仅作基线对照，不要直接使用）：S1/S2/E1/D2/D3/M1/M2 的 SVG/PDF/PNG、输入 CSV 与任务 prompts |
| `r1/` | v2.0-R1 返修版成品与生成脚本：S1/S2/M2 面板 a 的 SVG/PDF/PNG、plots/D1、M2 双面板合成、输入 CSV、`make_r1_figures.py`、`run_all.py` |

复现 R1 示例（仓库根目录）：

```powershell
python -B examples/r1/make_r1_figures.py examples/r1
python -B examples/r1/run_all.py --out examples/r1/repro_run   # 全新目录；含原版/新版首次对照
```

生成后每个 SVG 必须通过 `qa_svg.py` 零错误；`run_all.py` 会写入 RUN_REPORT.json 与 SHA-256 清单。基线示例的已知问题见 `docs/review/Nature绘图_v2.0_独立审核与返修单.md`。
