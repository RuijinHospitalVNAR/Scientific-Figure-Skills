# Scientific-Figure-Skills

专业科研绘图集成平台：Nature 风格科研示意图、机制图、多面板组图，以及按实验设计选图的数据图（剂量-反应、配对前后、排序计数）。底层通用能力优先复用成熟开源生态，开发精力集中在生物医学专业性、科研表达准确性与个人视觉风格。

> `main` 当前包含 v2.0-R4（PR #56）、R5（PR #57）与 R6（PR #58）；R5/R6 后续独立审核与 P0 多期刊规格统一在分支 `feat/p0-journal-presets` 推进（详见 [R7 开源重调研报告](docs/development/MODULE-SURVEY-R7.md)）。

## 多期刊规划预设与统一调色板 · P0

复用 K-Dense `scientific-visualization`（MIT，`cf1d86a1`）的 `publisher_profiles.json`、`color_palettes.py`、`palette_audit.py`、`style_presets.py` 与 Research Skills `validate_fonts.py`（BSD-3-Clause），通过 `scripts/journal_presets.py` 统一支持 `personal`、`nature`、`science`、`cell`、`pnas` 规划预设（栏宽 mm、面板标签大小写 `a,b` / `A,B`、最小字号校验、色盲友好配色与 WCAG 2.2 / CIE L\* 灰度可区分度审计）。各期刊参数基于带日期的官方页面快照，仅作规划起点，不构成期刊官方合规认证。

```sh
python -B skills/draw-nature-figures/scripts/journal_presets.py --list
python -B skills/draw-nature-figures/scripts/bio_plot.py examples/r5/layout.json --journal cell --synthetic --out cell_run
python -B skills/draw-nature-figures/scripts/qa_svg.py FIGURE.svg --journal science --check-palette --audit-accessibility --json
```

## 湿实验与临床统计图、生信增强与 2D 组图 · P1

在分支 `feat/p0-journal-presets` 上继续落地 P1 三大主干能力（详见 [P1 交付与验证报告](docs/development/REPORT-P1.md)）：

- **P1-A 高频湿实验与临床统计图（`scripts/plot_clinical.py`，支持通过 `plot_data.py --task <kind>` 路由）**：新增 `group-comparison`（箱线/小提琴/柱状图 + 强制独立个体散点 + 技术复孔先合并 + 显式 `--bracket` 或 Holm 校正 `--stat mann-whitney|welch`）、`survival`（精确 Kaplan–Meier + 删失刻度 + Greenwood 95% CI + 对齐 `Number at risk` 风险表 + 显式 `--logrank`）、`time-course`（均值±SD/SEM 或中位/IQR + 个体轨迹 + 缺档断线）、`correlation`（默认无拟合，显式 `--trend pearson|spearman|linear`）、`roc`（原始分数或预计算 FPR/TPR 精确梯形 AUC）。
- **P1-B 生信面板出版级增强（15 类图）**：火山图新增计数图例与无重叠基因标注（`label_genes` / `top_n`）；UMAP 扩展至 20 簇色盲友好调色并支持可编辑质心标签（`label_clusters`）；新增 `umap_feature`（FeaturePlot）；热图支持 `col_annotations` 多轨顶部样本注释条；GSEA 支持 `metric` 排序指标轨与上游 `nes`/`q` 展示；UpSet 支持 `show_set_sizes` 左侧集合规模柱；网络图新增定量线宽/显著性图例与 `layout: "circular"` 环形布局；细胞通讯新增顶部气泡面积图例与 `color_by: "q"`；DotPlot/空间图支持自定义低饱和度 `cmap`（`nature_seq` / `nature_warm`）与空间物理比例尺（`scale_bar`）。
- **P1-C 二维与非对称跨格组图（`scripts/compose_svg.py`）**：新增 `--grid ROWS COLS` 规则二维网格与 `--layout JSON` 声明式非对称跨格布局（拒绝 L 形或断开跨格），支持在 `--layout` 中嵌入局部光栅电镜/荧光/WB 图像（`type: "image"`）并叠加可编辑矢量 `scale_bar`、`channels` 与 `kda_markers`，保持 100% 单行 CLI 向后兼容。

## 科研示意图组件库与 `nature_svg.py` 图元扩展 · P2

在 `feat/p0-journal-presets` 分支新增零外部依赖纯矢量生物医学组件库 `scripts/bio_primitives.py`（16 类参数化组件，经 `fig.bio.<component>(...)` 调用）并扩展 `scripts/nature_svg.py`（`ellipse`、`polygon`、`polyline`、`curved_arrow`、`orthogonal_arrow`、`inhibitory_arrow`、`badge`、`callout`、`multiline_text`），全部保持低饱和度 Nature 矢量视觉、真实可编辑 `<text>` 与 `qa_svg.py` 几何元数据（`data-tip`、`data-target`、`data-container`），详见 [P2 交付与验证报告](docs/development/REPORT-P2.md)：

```sh
python -B skills/draw-nature-figures/scripts/bio_primitives.py --list
python -B skills/draw-nature-figures/scripts/bio_primitives.py --demo p2_catalog --journal nature
```

## 生信可视化 · 15 类图

R6/P1 涵盖聚类热图（含样本注释条）、PCA 得分图、GSEA 运行曲线（含指标轨）、UpSet 交集图（含集合规模柱）、双组学相关网络（二分/环形）、细胞通讯气泡图、森林图、NES 富集图、跨研究证据矩阵、火山图（含基因标注）、UMAP（支持 20 簇与质心标签）、UMAP FeaturePlot、单细胞 DotPlot、空间坐标图（含比例尺）和候选排序图。参见 [R6 验证报告](docs/development/REPORT-R6.md)、[P1 交付报告](docs/development/REPORT-P1.md) 和[数据格式与使用说明](skills/draw-nature-figures/references/bioinformatics.md)。

```sh
python -m pip install matplotlib scipy fonttools
python -B skills/draw-nature-figures/scripts/bio_plot.py examples/r6/layout.json --synthetic --out r6_run
python -B skills/draw-nature-figures/scripts/bio_plot.py examples/r5/layout.json --synthetic --out bio_run
```

输出 SVG、PDF、PNG、summary.json 和 qa.json。请使用新的输出目录。真实数据将 `--synthetic` 换为 `--source "来源及比较方向"`。原始测序分析、差异检验和降维应在上游完成。

## 技能全家桶（7 项）

| 技能 | 定位与职责边界 |
|---|---|
| `skills/draw-nature-figures/` | **核心主力**：多期刊预设、湿实验/临床统计图、15 类生信图、2D 组图、科研矢量示意图与 SVG QA |
| `skills/visual-deck-builder/` | 学术汇报与答辩 PPT 构建主力（支持 `scripts/export_journal_palette.py` 复用 `draw-nature-figures` 调色板与字体） |
| `skills/nature-paper2ppt/` | 论文转中文学术 PPTX |
| `skills/nature-image2ppt/` | 截图 / 扫描 PDF / 图页重构为可编辑 PPTX |
| `skills/bizard/` | 798 例生物医学图型选型参考与灵感库（实际绘图由 `draw-nature-figures` 执行） |
| `skills/giiisp-scientific-image-generation/` | AI 概念草图、封面图与 TOC 辅助（**严禁用于定量数据图**） |
| `skills/manim-agent/` | 数学与分子机制动态演示视频（Manim） |

> 一键多 Agent 安装（支持 `claude` / `trae` / `antigravity` / `codex` / `cursor` / `windsurf` / `opencode` / `generic`，可选 `--symlink`）：
> ```bash
> bash install.sh claude
> ```

## 目录

| 路径 | 内容 |
|---|---|
| `skills/` | 7 项科研视觉、绘图、PPT 与动画可安装技能包 |
| `install.sh` | 多 Agent 一键安装器（支持 `--symlink`） |
| `tests/benchmark/` | 固定基准脚本（10 个固定样例与 8 项任务） |
| `tests/regression/` | 独立回归与扩展验证 |
| `examples/` | 示例输入与成品（基线、R1、R5 和 R6） |
| `docs/task-brief/` | 原始研发任务书 |
| `docs/review/` | 独立审核报告与证据 |
| `docs/development/` | 开发日志、交付报告、开源模块调研与迁移记录 |
| `third_party/` | 第三方依赖清单与许可证副本 |
| `tools/` | 仓库工具（`check_third_party.py`） |

## 快速开始

```powershell
python -B skills/draw-nature-figures/scripts/plot_data.py examples/r1/inputs/binding.csv --suggest
python -B skills/draw-nature-figures/scripts/qa_svg.py FIGURE.svg --json
python -B skills/draw-nature-figures/scripts/compose_svg.py --panels a.svg b.svg --width-mm 180 --out OUT --name M1
python -B skills/visual-deck-builder/scripts/export_journal_palette.py --journal nature
```

运行时依赖：Python 3.10+、fontTools、matplotlib、pandas、PyMuPDF、Pillow、SciPy；PDF/PNG 导出与渲染实测回退需要 Inkscape（可选外部程序）。

## 测试

```powershell
python -B tests/benchmark/nature_figure_benchmark.py --out bench_run --baseline skills/draw-nature-figures/scripts/check_svg.py --candidate skills/draw-nature-figures/scripts/qa_svg.py
python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out regress_run
python -B tests/regression/test_plot_controls.py plot_run
python -B tests/regression/verify_qa_extended.py qa_ext_run   # 需要 Inkscape
python -B tests/regression/test_bio_plot.py
python -B tests/regression/test_bio_r6.py
python -B tests/regression/test_p0_journal_presets.py
python -B tests/regression/test_p1_capabilities.py
python -B tests/regression/test_p2_bio_primitives.py
python tools/check_third_party.py
```

CI 在 Windows 与 Linux 上运行；Linux 安装 `fonts-liberation`、`fonts-noto-cjk`、Inkscape 以覆盖字体与渲染差异。

## 贡献与治理

见 [AGENTS.md](AGENTS.md)：开源优先、模块化复用、科学准确性、主分支稳定（分支 + PR + CI + 审核）。第三方来源、许可证与版本见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `third_party/manifest.json`。

## 许可证

本仓库为私有研发仓库，许可证待定（TBD）。仓库内第三方代码保留其原始许可证与版权声明，详见 `THIRD_PARTY_NOTICES.md`；在许可证确定前不得对外再分发。
