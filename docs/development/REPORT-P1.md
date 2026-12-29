# P1 交付与验证报告：高频湿实验/临床统计图、生信面板出版级增强与 2D 组图

- **分支**：`feat/p0-journal-presets`（承接 P0 提交 `87c0d9a`）
- **日期**：2026-12-29
- **范围**：P1-A（湿实验与临床统计图 5 类）、P1-B（生信 15 类面板出版级增强）、P1-C（`compose_svg.py` 二维多行/非对称跨格布局与光栅显微/WB 面板叠加矢量标注）

---

## 1. 设计原则与向后兼容承诺

1. **科学准确性优先于美观**：
   - 不自动拟合未请求的趋势线或统计检验（`correlation` 默认不拟合；`group-comparison` 与 `survival` 仅在显式 `--stat` / `--logrank` 或上游 `--bracket` / `--stat-note` 时标注显著性，多组比较采用 Holm–Bonferroni 校正）。
   - 技术复孔在独立实验单位内先合并再绘图与检验；个体独立观测点强制保留可见；缺失时间点显式断线并记录 `n=0`；负数时间、未知事件码、单类别 ROC 直接以 exit 2 拒绝。
   - 所有可编辑矢量文本在 SVG/PDF 中保持真实 `<text>`（不转 `<path>` 轮廓），避免破坏 Illustrator/Inkscape 二次编辑能力。
2. **100% 向后兼容**：
   - 原有 `plot_data.py` 三类任务（`dose-response`、`paired`、`ranked-counts`）CLI、函数签名与输出结构完全不变；新增 5 类任务通过 `--task` 透明路由至 `plot_clinical.py`。
   - 原有 `bio_plot.py`（R5/R6）`version="R6"`、默认无 `--journal` 行为与 schema 完全不变。
   - 原有 `compose_svg.py` 单行 `--panels` CLI 与 `compose()` 函数签名完全不变。

---

## 2. 交付内容明细

### 2.1 P1-A：高频湿实验与临床统计图（`scripts/plot_clinical.py` + `scripts/plot_data.py` 路由）

| `--task` | 核心能力 | 科学与溯源保障 |
| --- | --- | --- |
| `group-comparison` | `--style box\|violin\|bar` + 确定性对称散布的强制独立个体散点；支持上游 `--bracket A:B:LABEL` 或显式 `--stat mann-whitney\|welch`（多对比较自动 Holm–Bonferroni 校正） | 技术复孔（`--technical`）必须在独立单位（`--independent`）内先合并，缺独立单位即阻断；缺失行写入 `exclusions` |
| `survival` | 精确 Kaplan–Meier 阶梯曲线、删失竖线（`\|`）、Greenwood log-log 95% CI 阴影带（`--no-ci` 可关）、对齐 `Number at risk` 风险表、显式 `--logrank`（精确 Mantel–Cox 检验）或上游 `--stat-note` | 拒绝负生存时间与未知事件编码（exit 2）；风险表刻度与主轴严格同范围同刻度对齐 |
| `time-course` | 纵向曲线 `--error sd\|sem\|iqr` + 浅色个体轨迹（`--hide-individuals` 可关）+ 每组样本量 | 缺档时间点写入 `n=0` 且 `center=NaN` 显式断线，绝不跨档连线 |
| `correlation` | 双变量散点，默认不拟合趋势线；显式 `--trend pearson\|spearman\|linear` 时绘制回归线并报告 `r`/`R²`/`ρ` 与精确科学计数法 `P` 值 | 完整保留浮点精度，不将极小 `P` 值截断为 `0.00e+00` |
| `roc` | 支持原始 `--label`/`--score` 精确梯形 AUC 或预计算 `fpr`/`tpr`、等比例方图、随机基线对角线 | 单类别输入（全阳或全阴）直接 exit 2 拒绝；不虚构未请求的 AUC 置信区间 |

所有 5 类图均写出 `NAME.svg`、`NAME.pdf`、`NAME.png`、`NAME_plot_table.csv` 与 `NAME_summary.json`（含输入 SHA-256、行级排除、`reproduce` 命令），执行输出路径与输入文件碰撞防护，并自动运行 `qa_svg.py`（若失败则标记 `draft_qa_failed` 并退出 1）。

### 2.2 P1-B：生信面板出版级增强（`scripts/bio_plot.py`、`scripts/bio_advanced.py`、`scripts/journal_presets.py`）

- **`journal_presets.py` 扩展**：
  - `extended_categorical(base_palette, count)`：在 8 色基础上安全扩展至 20 色高区分度、色盲友好分类调色板。
  - `resolve_colormap(name, default)`：内置低饱和度连续色图 `nature_seq`、`nature_warm`，并兼容标准 Matplotlib colormap。
- **`bio_plot.py`（现支持 15 类面板）**：
  - `volcano`：顶部无冲突 `Up (n)` / `Down (n)` / `NS` 计数图例；支持 `label_genes` 与 `top_n`（每侧 0–10）确定性防重叠基因标注与细引导线，`labeled_genes` 写入 `summary.json`。
  - `umap`：组数上限扩至 20 簇；支持 `label_clusters: true` 在簇中位数处绘制带半透明白底的可编辑 `<text>` 标签（未使用会将文字转路径的 `path_effects`）。
  - `umap_feature`（新增）：在 UMAP 坐标上叠加连续表达量（FeaturePlot），默认使用 `nature_seq` 并支持自定义 `cmap`。
  - `spatial` & `dot`：支持自定义 `cmap`；`spatial` 新增物理比例尺 `scale_bar: {"length": 100, "unit": "µm"}`（自动兼容 `invert_y: true`）。
- **`bio_advanced.py`**：
  - `heatmap`：支持 `col_annotations`（相对 CSV/TSV，1–3 条样本注释轨）在列聚类树下方精确对齐绘制顶部样本注释条与图例。
  - `gsea`：支持可选第 4 列 `metric` 绘制排序指标填充轨，支持显式传入上游 `nes` 与 `q` 显示于面板右上角（不反推、不重算）。
  - `upset`：支持 `show_set_sizes: true` 在矩阵左侧绘制水平集合总规模柱。
  - `network`：补充 `|r|` 定量线宽与 `q < alpha` 实/虚线图例；新增 `layout: "circular"` 环形贝塞尔弦图布局。
  - `communication`：顶部新增定量气泡面积图例（与 DotPlot 一致）；支持 `color_by: "q"` 以 `-log10 q` 连续着色并加粗显著边圈。

### 2.3 P1-C：二维与非对称跨格组图（`scripts/compose_svg.py`）

- **规则二维网格（`--grid ROWS COLS`）**：与 `--panels` 联用，按列宽对齐排布多行多列，支持 `--relative-widths`（列权重）、`--row-gutter-mm`、`--equal-height` 与 `--journal`。
- **声明式非对称跨格布局（`--layout layout.json`）**：支持 `grid` 二维键矩阵（如 `[["a","b"],["a","c"],["d","d"]]`）、`col_weights` / `row_weights`、空槽位（`null`/`.`），严格校验每个面板的跨格必须为连续矩形（拒绝 L 形或断开跨格，exit 2），保持各面板原始纵横比不拉伸变形。
- **可选光栅图像面板（`type: "image"`）**：在 `--layout` 中支持本地 PNG/JPEG/TIFF/WEBP 显微/荧光/WB 图像，以 base64 `<image>` 嵌入嵌套 `<svg>`，并支持叠加可编辑**矢量**标注：
  - `scale_bar`（比例尺矩形 + 文字）
  - `channels`（多通道荧光标签 + 深色半透明衬底）
  - `kda_markers`（Western blot 分子量刻度线 + 标注）
  - 所有输入（SVG、光栅图、layout JSON）统一纳入读前 SHA-256 哈希、防写盘覆盖与写后未改动复核；`*_compose.json` 显式记录 `raster_panels` 与 `raster_images`。

---

## 3. 人工视觉复核与发现修复

在完成自动化测试后，对全部 5 张 P1-A 临床统计图及 2 张 P1-B 生信多面板组合图（共 14 个子面板）进行了实际 PNG 渲染与逐图目视检查，发现并当场修复了 5 处细节问题：

1. **`plot_clinical.py` 多对显著性括号循环缺陷**：原先 `if not brackets:` 写在循环体内，导致 3 组比较只画了第 1 个括号；改为循环前计算 `auto_brackets = not brackets` 后全部 Holm 校正组对均正确绘制，并增大阶梯间距 `0.13 → 0.165`。
2. **`plot_clinical.py` 生存曲线 x 轴刻度隐藏与风险表贴字**：`sharex=ax` 配合 `ax_r.set_xticklabels([])` 导致主图 x 轴刻度数字消失，且组名紧贴 `t=0` 计数；改为独立 x 轴同范围同刻度、`x_pad = 5%` 留白与 `pad=6` 内边距后主图刻度与风险表严格对齐且视觉清爽。
3. **`plot_clinical.py` 极小 P 值格式化**：相关性 `p_value` 曾被 `round(..., 6)` 截断为 `0.0` 并渲染为 `P = 0.00e+00`；改为保留完整浮点精度并增加 `p < 1e-300` 保护，实测正确渲染 `P = 5.40e-18`。
4. **`plot_clinical.py` 时间序列样本量显示**：当每时间点样本量一致时不再显示 `n=4–4`，简化为 `n=4`。
5. **`bio_plot.py` UMAP 质心标签可编辑性**：`path_effects.withStroke` 会让 Matplotlib SVG 后端将文字转为 `<path>` 轮廓；改为半透明白底 `bbox` 后，既保持视觉清晰，又使所有簇标签保持 100% 可编辑 `<text>`。

---

## 4. 全量离线验证结果

验证环境：Linux（Ubuntu 24.04），Python 3.12 隔离虚拟环境（`fonttools 4.69.1`、`matplotlib 3.11.2`、`pandas 3.1.2`、`pymupdf 2.3`、`pillow 13.0.0`、`scipy 1.18.1`）。

| 测试套件 | 命令 | 结果 |
| --- | --- | --- |
| 第三方清单校验 | `tools/check_third_party.py` | 9 entries / 14 files，`ok: true` |
| 固定基准 | `tests/benchmark/nature_figure_benchmark.py` | candidate B=5/5, G=5/5, invalid=0 |
| v2.0 独立回归 | `tests/regression/figure_v20_regression.py` | 21/21 PASS |
| 数据绘图对照 | `tests/regression/test_plot_controls.py` | 13/13 PASS |
| 盲测变体 | `tests/blind/make_variants.py` + `score.py` | 5/5 检出，0/8 误报 |
| R1/R2/R3 边缘检查 | `figure_r1_checks.py` / `r2` / `r3` | 全部 PASS（r1 非 `--gate` 模式） |
| R5 & R6 生信回归 | `test_bio_plot.py` & `test_bio_r6.py` | 4/4 + 4/4 OK |
| P0 多期刊预设回归 | `test_p0_journal_presets.py` | 6/6 OK |
| **P1 新能力回归** | **`tests/regression/test_p1_capabilities.py`** | **9/9 OK**（含全部 P1-A/B/C 场景、异常拒绝与 `qa_svg.py` 0 错误校验） |

---

## 5. 未验证项声明

遵循 `AGENTS.md` 实测边界规范，以下项目在当前无 GUI / 无 Inkscape 的远端 Linux 容器中**未验证**，须由 GitHub Actions 双平台 CI 或本机实测补充确认：

1. **Inkscape 导出链路**：`compose_svg.py --export pdf png` 及 `tests/regression/verify_qa_extended.py` 的 Inkscape 分支、以及 `examples/r1/run_all.py` 中依赖 Inkscape 的步骤在本容器未安装 Inkscape，未本地运行（CI 中 Linux + Windows 均安装 Inkscape 覆盖）。
2. **Adobe Illustrator 实机导入**：嵌套 `<svg>` 2D 跨格组图与带 base64 `<image>` + 矢量标注的复合图在真实 Adobe Illustrator 中的图层/字体导入表现**未验证**。
3. **Windows 实机运行**：将在 PR 触发的 GitHub Actions `windows-latest` 矩阵任务中验证。
