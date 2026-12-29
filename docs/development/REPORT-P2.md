# P2 交付与验证报告：科研示意图组件库与 `nature_svg.py` 生物医学图元扩展

- **分支**：`feat/p0-journal-presets`（承接 P0 提交 `87c0d9a` 与 P1 提交 `b84014e`）
- **日期**：2026-12-29
- **范围**：扩展 `scripts/nature_svg.py` 矢量图元与连接器体系；新增零外部依赖纯矢量生物医学组件库 `scripts/bio_primitives.py`（16 类参数化组件 + `fig.bio` 访问器 + `--list`/`--demo` 目录生成器）

---

## 1. 自研合理性与开源边界说明（遵循 `AGENTS.md` §1.3）

在 R7 调研的 5 个开源科研绘图仓库（`SciPilot`、`Research Skills`、`K-Dense`、`Scientific-Svg-Redraw`、`figure-compositor`）及常见生物医学矢量图包（Bioicons、SciDraw、Servier Medical Art）评估中，现有外部资源均无法直接替代本模块，原因与实测依据如下：

1. **视觉规范不兼容**：现有开源剪贴画图包普遍包含大量渐变、3D 高光、滤镜、数千路径节点与高饱和卡通配色，直接违反本仓库 `references/visual-spec.md`（“Avoid 3D bevels, specular highlights, strong blur and neon glow; build subtle texture from ribbon contour lines, pale colored lobes and thin consistent outlines”）。
2. **缺少参数化与拓扑锚点**：机制图常需在双层磷脂膜中精准开口嵌入 7TM GPCR、并在其正构口袋与胞内侧分别对接单域 VNAR 与 G 蛋白三聚体；静态剪贴画 SVG 无法提供 `pocket` / `cyto` / `paratope` 等坐标锚点，也无法按期刊物理宽度自适应字号。
3. **缺少 `qa_svg.py` 几何元数据**：外部图标库不生成 `data-tip`、`data-qa-arrow="1"`、`data-target` 与 `data-container`，且常把文字转成 `<path>` 轮廓，无法通过本仓库的可编辑 `<text>` 与连接器间隙自动质检。

因此，采用 **Python 标准库零依赖纯矢量参数化组件** 直接落地 `bio_primitives.py` + `nature_svg.py` 扩展，在不引入任何新增第三方许可证风险的前提下，与 `style-reference.png`、`scientific-grammar.md`、`journal_presets.py` 及 `qa_svg.py` 深度集成。

---

## 2. 交付内容明细

### 2.1 `scripts/nature_svg.py` 核心扩展（100% 向后兼容）

保留原有 `Figure` 全部方法签名与默认行为，新增 10 项高频科研绘图原语与辅助器：

| 方法 / 属性 | 能力与 QA 集成 |
| --- | --- |
| `ellipse` / `polygon` / `polyline` | 基础矢量几何图元，自动解析 `COLORS` 调色键 |
| `curved_arrow` | 二次贝塞尔曲线连接器，精确计算终点切线箭头，自动写入 `data-tip` / `data-qa-arrow="1"` / `data-target` |
| `orthogonal_arrow` | 多段正交/圆角路由连接器（如反馈闭环与 TSS 启动子箭头），自动写入 QA 箭头元数据 |
| `inhibitory_arrow` | 生物医学阻断/抑制 T 型连接器（`—\|`），自动写入 QA 箭头元数据 |
| `badge` | 自动测宽圆角状态/标签胶囊，内置 `data-panel-frame="1"` 与 `data-container` 溢出自检绑定，返回 `(w, h)` |
| `callout` | 折线引导线 + 锚点圆点 + 主副标题分子标注 |
| `multiline_text` | 自动换行多行文本绘制，返回实际占用高度 |
| `fig.bio` | 延迟加载 `bio_primitives.BioKit(fig)`，支持 `fig.bio.<component>(...)` 流畅调用 |

### 2.2 `scripts/bio_primitives.py` 生物医学组件库（4 大类 16 个组件）

| 分类 | 组件函数 | 科学规范与返回锚点 |
| --- | --- | --- |
| **膜与细胞** | `lipid_bilayer` | 磷脂双分子层，支持跨膜蛋白 `gap=(x1, x2)` 开口、曲率 `curve` 与胞外/胞内极性标注 |
| | `cell` | 双轮廓低饱和真核细胞 + 细胞核/核仁，标签外置不与核区碰撞 |
| | `vesicle` | 磷脂头基环纳米囊泡 / 内体 / LNP + 可选内容物颗粒 |
| **蛋白、受体与抗体** | `gpcr_7tm` | 严格 7 条跨膜螺旋（带螺旋条纹与 ECL/ICL 连接环），支持 `highlight_tm`（1..7，越界拦截），返回 `pocket` / `cyto` / `helices`（7 项） |
| | `nanobody` | 单域免疫球蛋白折叠（VHH/VNAR，非 Y 型全长抗体）：2 条浅色背链 + 2 条实色前链 + 突出 CDR3 环，支持 4 方向并返回 `paratope` |
| | `antibody_igg` | 克制的 Y 型全长 IgG（Fc 茎 + 二硫键 + 重/轻链 Fab 臂 + 抗原结合端），返回 `paratopes` 与 `fc` |
| | `g_protein_trimer` | 胞内异源三聚体（双叶 `Gαs`、单闭合 7 叶花环 `Gβ`、橙色曲线 `Gγ` 尾），返回 `dock` 锚点 |
| | `receptor_rtk` | 单次跨膜受体 / RTK（单体或二聚体 + 可选橙色 `P` 磷酸化徽章），返回 `ligand_site` 与 `kinase` |
| | `protein_complex` | 多结构域复合体，可选 `contacts=[(i, j)]` 绘制**边界对边界**虚线示意接触（不穿越结构域文字） |
| **核酸与基因** | `dna_helix` | 矢量双螺旋正弦骨架 + 碱基对横档（支持水平/垂直） |
| | `rna_strand` | 单链 RNA / 候选序列波浪 + 碱基刻度 + 可选 5' 帽与 3' `AAAAA` 尾 |
| | `gene_locus` | 基因外显子–内含子结构 + 正交 TSS 启动子箭头 |
| **湿实验与流程** | `multiwell_plate` | 柔和多色微孔板示意（对齐 `style-reference.png`） |
| | `funnel_counts` | 筛选/漏斗数量递进卡片（含 `data-container` 溢出绑定与步骤箭头） |
| | `checklist` | 圆形对勾 QC/标准核查列表 |
| | `schematic_curve_box` | 显式标注的示意曲线盒；强制非空 `schematic_note`（空值直接抛 `ValueError` 拦截，严防误读为实测数据） |

内置 CLI：
- `python -B skills/draw-nature-figures/scripts/bio_primitives.py --list`（输出 16 组件 JSON 清单）
- `python -B skills/draw-nature-figures/scripts/bio_primitives.py --demo OUT_DIR --journal nature`（生成 16 组件全景示例 `bio_primitives_catalog.svg`）

---

## 3. 视觉复核与实测修复

通过 `PyMuPDF` 将 16 组件目录图 `bio_primitives_catalog.svg` 渲染为高分辨率 PNG 并配合 `qa_svg.py --journal nature` 逐区检查，发现并修复了 6 处细节问题：

1. `schematic_curve_box` 顶部 `Illustrative curves (schematic)` 与纵轴名 `Signal` 曾触发 `text_overlap`：扩大顶部留白（`ax_h = height - 86`），彻底消除重叠。
2. `g_protein_trimer` 中 `Gβ` 原先用 7 个分离圆绘制导致 `qa_svg` 报 2 条 `shape_text_overlap` 警告：改为单闭合 7 叶花环贝塞尔 `<path>` 后，视觉更贴近 `style-reference.png` 且 `qa_svg` 自动零警告通过。
3. `protein_complex` 接触虚线原先连接两椭圆中心并穿过 `Antigen`/`Binder` 标签：改为计算两椭圆边界点并绘制 3 条平行短虚线接触桥，清晰直观且不挡字。
4. 调整目录图卡片 1 垂直留白、卡片 4 `rna_strand` 右边界留白及卡片 5 双向连接器终点位置，并将所有组件默认字号下限提升至 `>= 16` 逻辑单位（1600 宽画布映射到 Nature 183 mm 全栏约 `>= 5.2 pt`），最终 `bio_primitives_catalog.svg` 在 `qa_svg.py --journal nature` 下达到 **0 errors、0 warnings、0 raster_images、59 个可编辑 `<text>`**。

---

## 4. 全量离线验证结果

| 测试套件 | 命令 | 结果 |
| --- | --- | --- |
| **P2 组件库与图元回归** | **`tests/regression/test_p2_bio_primitives.py`** | **4/4 OK**（含 16 组件 `--list`/`--demo` `qa_svg` **0 error / 0 warning**、扩展连接器元数据、科学护栏拦截、以及经 `compose_svg.py` 组图 0 重复 ID / 0 断链 / 0 QA 错误） |
| 第三方清单校验 | `tools/check_third_party.py` | 9 entries / 14 files，`ok: true` |
| 固定基准 | `tests/benchmark/nature_figure_benchmark.py` | candidate B=5/5, G=5/5, invalid=0 |
| v2.0 独立回归 | `tests/regression/figure_v20_regression.py` | 21/21 PASS |
| P0 多期刊预设回归 | `tests/regression/test_p0_journal_presets.py` | 6/6 OK |

---

## 5. 未验证项声明

1. **Inkscape 导出链路**：当前远端容器未安装 Inkscape，未本地运行 `Figure.export(..., formats=("pdf", "png"))`；目录 PNG 预览由 `PyMuPDF` 渲染验证，Inkscape 导出由 GitHub Actions Linux + Windows 矩阵覆盖。
2. **Adobe Illustrator 实机导入**：本组件库生成的分层 `<g>` 生物医学矢量图在真实 Adobe Illustrator 中的打开/编辑表现**未验证**。
