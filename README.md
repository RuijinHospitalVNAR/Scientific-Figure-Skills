# Scientific-Figure-Skills

专业科研绘图集成平台：Nature 风格科研示意图、机制图、多面板组图，以及按实验设计选图的数据图（剂量-反应、配对前后、排序计数）。底层通用能力优先复用成熟开源生态，开发精力集中在生物医学专业性、科研表达准确性与个人视觉风格。

> 稳定基线为 v2.0-R4（PR #56）。R5 候选版加入生信可视化，合并前须通过双平台 CI 和独立审核。

## 生信可视化

输入已计算的结果表，支持森林图、NES 富集图、跨研究证据矩阵、火山图、UMAP、单细胞 DotPlot、空间坐标图和候选排序图。保留原始标识、来源行、阈值及缺失状态。详情见[数据格式与使用说明](skills/draw-nature-figures/references/bioinformatics.md)和[验证报告](docs/development/REPORT-R5.md)。

```sh
python -B skills/draw-nature-figures/scripts/bio_plot.py examples/r5/layout.json --synthetic --out bio_run
```

输出 SVG、PDF、PNG、summary.json 和 qa.json。请使用新的输出目录。真实数据将 `--synthetic` 换为 `--source "来源及比较方向"`。原始测序分析、差异检验和降维应在上游完成。

## 目录

| 路径 | 内容 |
|---|---|
| `skills/draw-nature-figures/` | 可安装技能包（`SKILL.md`、`scripts/`、`references/`、`assets/`、`scripts/_vendor/`） |
| `tests/benchmark/` | 固定基准脚本（10 个固定样例与 8 项任务） |
| `tests/regression/` | 独立回归与扩展验证 |
| `examples/` | 示例输入与成品（基线与 R1） |
| `docs/task-brief/` | 原始研发任务书 |
| `docs/review/` | 独立审核报告与证据 |
| `docs/development/` | 开发日志、交付报告、开源模块调研 |
| `third_party/` | 第三方依赖清单与许可证副本 |
| `tools/` | 仓库工具（`check_third_party.py`） |

## 快速开始

```powershell
python -B skills/draw-nature-figures/scripts/plot_data.py examples/r1/inputs/binding.csv --suggest
python -B skills/draw-nature-figures/scripts/qa_svg.py FIGURE.svg --json
python -B skills/draw-nature-figures/scripts/compose_svg.py --panels a.svg b.svg --width-mm 180 --out OUT --name M1
```

运行时依赖：Python 3.10+、fontTools、matplotlib、pandas、PyMuPDF、Pillow；PDF/PNG 导出与渲染实测回退需要 Inkscape（可选外部程序）。

## 测试

```powershell
python -B tests/benchmark/nature_figure_benchmark.py --out bench_run --baseline skills/draw-nature-figures/scripts/check_svg.py --candidate skills/draw-nature-figures/scripts/qa_svg.py
python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out regress_run
python -B tests/regression/test_plot_controls.py plot_run
python -B tests/regression/verify_qa_extended.py qa_ext_run   # 需要 Inkscape
python -B tests/regression/test_bio_plot.py
python tools/check_third_party.py
```

CI 在 Windows 与 Linux 上运行；Linux 安装 `fonts-liberation`、`fonts-noto-cjk`、Inkscape 以覆盖字体与渲染差异。

## 贡献与治理

见 [AGENTS.md](AGENTS.md)：开源优先、模块化复用、科学准确性、主分支稳定（分支 + PR + CI + 审核）。第三方来源、许可证与版本见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `third_party/manifest.json`。

## 许可证

本仓库为私有研发仓库，许可证待定（TBD）。仓库内第三方代码保留其原始许可证与版权声明，详见 `THIRD_PARTY_NOTICES.md`；在许可证确定前不得对外再分发。
