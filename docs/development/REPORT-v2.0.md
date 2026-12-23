# 交付报告 — draw-nature-figures v2.0 候选版

日期 2026-12-23 · 状态：**工作区候选版，已本地验证，未发布、未安装到个人技能目录** · 逐项证据：`bench/final_01/results.json`

> 一句话概括：本轮完成了增强几何检查器（含自动修复）、按实验设计选图的三种绘图方法、多面板组图与局部编辑工具，并通过了 10 项固定检查、盲测变体和 8 项实际任务；没有样例仍处于失败状态；证据位于 `bench/final_01/`；接下来优先补 `<use>`/textPath 测量与导出字体替换提示，再做 v2.1 的真实案例评估。

## 1. 修改清单与可复现方式

| 文件 | 改动 | SHA-256 前 12 位（前 → 后） |
| --- | --- | --- |
| `draw-nature-figures/SKILL.md` | 保留 `name`；新增任务路由表、数据/组图流程、`qa_svg` 检查步骤 | ccb0d2dc025c → 72e2baeb313e |
| `draw-nature-figures/scripts/nature_svg.py` | 新增 `find_inkscape()`（探测 PATH 与常见安装目录）、`group(**extra)`、`arrow(target=, name=)`；`Figure/group/text/arrow/save/export` 原调用兼容 | acdce6d23a26 → f421b59c4552 |
| `draw-nature-figures/scripts/check_svg.py` | **未改** | f0c72e84b5d7（不变） |
| `draw-nature-figures/assets/style-reference.svg`、`references/visual-spec.md`、`references/scientific-grammar.md` | **未改**（只读对照） | 不变 |
| `draw-nature-figures/agents/openai.yaml` | 更新界面描述与默认提示 | — |
| 新增 `scripts/qa_svg.py` | 几何+结构检查器，`--json`、`--fix`、`--engine`、`--tolerance-mm` | 086c19599d16 |
| 新增 `scripts/edit_svg.py` | 局部文字/属性编辑，证明其他对象未变 | 92e56263a9a9 |
| 新增 `scripts/plot_data.py` | 角色剖析、选图建议、三种绘图方法、派生表、处理记录 | 2b42d16ffbc1 |
| 新增 `scripts/compose_svg.py` | 固定物理宽度组图、ID/引用前缀改写、导出与验证 | ad36185a8716 |
| 新增 `references/qa.md`、`data-plotting.md`、`composition.md` | 检查器语义与作者约定；按设计选图规则；组图规则 | — |

技能目录内只保留运行所需资源；样例、报告、测试输出均在技能目录之外（`bench/`、`deliverables/`、本报告、`DEVLOG.md`、`EXTERNAL-SOURCES.md`）。

复现（在工作区根目录，PowerShell；Inkscape 不在 PATH 时脚本自行探测）：

```powershell
python nature_figure_benchmark.py --out bench/run_XX --baseline draw-nature-figures/scripts/check_svg.py --candidate draw-nature-figures/scripts/qa_svg.py
python bench/blind_01/make_variants.py bench/blind_01/cases_XX; python bench/blind_01/score.py bench/blind_01/cases_XX draw-nature-figures/scripts/qa_svg.py
python bench/final_01/run_all.py        # 新目录重跑全部 8 项任务与附加检查（约 5 分钟，含 Inkscape 导出）
```

依赖：Python 3.11.15、Matplotlib 3.11.2、pandas 3.0.6、FontTools 4.66.1、PyMuPDF 2.1、Pillow（matplotlib 自带）、Inkscape 1.4.3（`C:\Program Files\Inkscape\bin\inkscape.exe`）。Poppler 未安装，字体/文本核对改用 PyMuPDF。环境安装耗时：0（全部已存在）。外部来源见 `EXTERNAL-SOURCES.md`（SciPilot 做了真实最小试验，未复用代码；其余未验证/暂缓）。

## 2. 十项固定检查（原版 vs 候选版）

`bench/run_00`（原版首次）→ `bench/run_02`（最终复测，baseline 与 candidate 同一次运行）。输入哈希与 run_00 完全一致（`inputs_identical_to_run_00: true`）。

| 样例 | 应报 | 原版 check_svg.py | 候选 qa_svg.py | 状态 |
| --- | --- | --- | --- | --- |
| B1 | text_overlap · a,b | 漏报（errors=[]） | `text_overlap` [a,b] error，rc=1 | 通过 |
| B2 | outside_canvas · a | 漏报 | `outside_canvas` [a] error | 通过 |
| B3 | overflow · box,t | 漏报 | `overflow` [box,t] error | 通过 |
| B4 | arrow_gap · link,target | 漏报 | `arrow_gap` [link,target] error（14.00 mm） | 通过 |
| B5 | duplicate_id · a | 检出 | `duplicate_id` [a] error | 通过 |
| G1–G4 | 无 | 无误报 | 0 发现（G4 尖端距目标 0 mm） | 通过 |
| G5 | 有意重叠的圆形不拦截 | 无误报 | 0 发现（只查文字重叠与声明的容器/目标） | 通过 |

汇总：原版 `{B:1, G:5, invalid:0}`；候选 `{B:5, G:5, invalid:0}`，退出码 0；候选在首次运行（`bench/run_01`）即达 5/5、5/5，修正轮数 0；两次 benchmark 各约 5–6 s。附加：`--engine inkscape`（实际渲染框，校准通过：期望/实测 px 9.449/18.898/47.244/18.898）对 10 个样例判定与默认引擎一致（`bench/run_01/inputs`，B5 的重复 ID 禁用渲染框以避免同 ID 解析为同一元素）。风格参考 `style-reference.svg` 88 个文字全部测得、0 发现。

修复前后对照（`--fix`，自动应用后复查均 0 错误；对照图 `deliverables/figures/before_after_B1-B4.png`）：B1 把 b 的 x 移动 44.7 单位；B2 把外层组 translate 调到 322.4；B3 把 t 左移 25.5 单位进入 box；B4 沿原方向把连接线延伸到 target 左边缘（修复后与 G4 几何一致）。

## 3. 八项盲测变体（隔离目录，答案文件不参与检测）

`bench/blind_01/cases_03`，生成器 `make_variants.py`，评分 `score.py`（只按 expected.json 核对，不读文件名到检查器）。检出 5/5，误报 0/8。

| 变体 | 改动维度 | 缺陷 | 对照 | 结果 |
| --- | --- | --- | --- | --- |
| V1 | 文本内容与 ID 全换 | title/note 同基线重叠 | note 远离 | 检出 / 0 误报 |
| V2 | 嵌套 translate+scale，画布改为 0.4 mm/unit | 标签出右边界 | 画布内 | 检出 / 0 误报 |
| V3 | 容器高度 | 文字悬出框底 | 框内 | 检出 / 0 误报 |
| V4 | 向下箭头 + 组 transform | 尖端距目标顶边 10 单位 | 尖端贴边 | 检出 / 0 误报 |
| P_cjk | 中文标签（Noto Sans SC/YaHei 回退） | 两段中文重叠 | 分开 | 检出 / 0 误报 |
| P_greek / P_sub / P_font | 希腊字母+tspan dy / 下标 / 不存在字体族 | — | — | 无假错误；P_font 给出 `font_unresolved` 警告 |

第一轮 V4 样例自身没有文字触发了 `no_text`（样例设计缺陷），修正生成器后重跑。

## 4. 八项实际任务

所有路径相对 `bench/final_01/`；成图副本在 `deliverables/`。

| 编号 | 输入 | 输出 | 判据核对 | 状态 | 修复轮数 | 遗留 |
| --- | --- | --- | --- | --- | --- | --- |
| S1 | prompts.S1（GPCR + 单域抗体，仅预测） | `s1/S1_schematic.svg/.pdf/.png` | 七跨膜、胞外/胞内标注；两个单结构域 binder（A●蓝、B■紫）；虚线“预测接触（未测量）”；明示假设/示意，不主张亲和力、激动、拮抗；qa 0 发现；PDF 264.6 × 201.1 mm，Arial/Arial Bold 嵌入，0 位图 | 通过 | 1（虚线接触太短，上移 binder） | 无 |
| S2 | prompts.S2（模型流程） | `s2/S2_pipeline.svg/.pdf/.png` | 模型框仅名称+作用；能量优化为虚线可选分支；全图恰 1 幅 `schematic-energy-landscape` 并标 illustrative；反馈箭头 `target="panel-1"` 回到生成；qa 0 发现 | 通过 | 1（回流箭头距目标 3.1 mm，被检查器拦下） | 分支内进出箭头较短 |
| E1 | `run_02/inputs/edit.svg`，“只把 Binding 改成结合检测” | `e1/edit_zh.svg/.pdf/.png` | 仅 `caption` 改变；`fixed` 组规范化 XML 不变（`--expect-unchanged fixed`）；PDF 100 × 40 mm，提取文本 `Alpha`、`结合检测`，无 `Binding`；字体 MicrosoftYaHei/MS-Gothic/Verdana 子集嵌入；0 位图；fixed 区域渲染前后像素一致 | 通过 | 0 | 拉丁字体 DejaVu→Verdana 为环境替换 |
| D1 | `binding.csv`（48 行） | `plots/D1.svg/.pdf/.png`、`D1_plot_table.csv`、`D1_summary.json` | 47 有效读数；复孔按 run 合并得 24 点；10 nM：A 68.5/70.5/72.5，B 48.5/50.0/52.5（派生表逐值核对）；B run2 10 nM 仅 1 有效孔并在记录与图上标出；0 nM 控制单独放在对数轴左侧、虚线分隔、不连线；不拟合；PDF 90 mm，Arial 子集，0 位图；qa 0 | 通过 | 2（脚注与 y 轴标签裁切） | 10 nM 处 A/B 有 dodge 错位，线段不相连 |
| D2 | `paired.csv` | `plots/D2.*` | 7 个观测、3 条配对线；P3 水平；P4 仅前测开点、图例注 post n/a、无补零无假连线；单位缺失标为 a.u.；PDF 90 × 72 mm；qa 0 | 通过 | 0 | 无 |
| D3 | `clones.csv` | `plots/D3.*` | 180 reads；v3/v4 并列 rank 3=；命中 v2/v3/v5 橙色 + †；v5 以 ND（0 reads）单独标识且记录“命中但未检出”；不推断亲和力；PDF 90 × 55.8 mm；qa 0 | 通过 | 1（Arial 无 ★ 字形，改 †） | 克隆数多时图例需移出 |
| M1 | `panel_A.svg`、`panel_B.svg`，180 mm | `compose/M1.svg/.pdf/.png`、`M1_compose.json` | 页面 180.0 × 43.3 mm（±0.2 内）；面板 86.0 × 34.4 mm，纵横比 2.5 保持；同名 clip/plot/tag 加前缀，0 重复 ID、0 未解析引用；PDF 可提取 Panel A/Panel B/a/b；0 位图；PNG 2400 px，蓝紫像素均检出 | 通过 | 0 | 源图 DejaVu 字体在导出中替换为 Verdana |
| M2 | 示意图面板（`compose/M2_panel_a.svg`）+ D1 | `compose/M2.svg/.pdf/.png`、`M2_compose.json` | 180.0 × 78.06 mm，等高 64.7 mm；A 蓝/B 紫在两面板一致（●/■）；标题区分“假设示意”与“流式测量”；0 重复/未解析；PDF Arial/Arial Bold，0 位图；PNG 2400 px。独立性：仅改面板 a 文字后重组，panel-b 子树规范化 XML 完全一致 | 通过 | 2（面板自带标题重复；1000 单位画布导致 5 pt 小字 → 640 单位面板模式） | 无 |

### 视觉评分（自评，无独立复核人，不代表用户已认可）

按科学含义 / 阅读层级 / 文字可辨 / 风格一致 / 局部可编辑，各 0–2 分；在目标尺寸与 50% 缩小预览（`M2_half.png`、`S2_half.png`）下复查。

| 图 | 科学含义 | 阅读层级 | 文字可辨 | 风格一致 | 局部可编辑 | 合计 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | 2 | 2 | 2 | 2 | 2 | 10 | |
| S2 | 2 | 2 | 2 | 2 | 2 | 10 | 可选分支箭头偏短 |
| E1 | 2 | 2 | 2 | 2 | 2 | 10 | |
| D1 | 2 | 1 | 2 | 2 | 2 | 9 | run 以透明度区分，需借助图例 |
| D2 | 2 | 2 | 2 | 2 | 2 | 10 | |
| D3 | 2 | 2 | 2 | 2 | 2 | 10 | |
| M1 | 2 | 2 | 2 | 2 | 2 | 10 | |
| M2 | 2 | 2 | 1 | 2 | 2 | 9 | 面板 a 脚注在 50% 预览下偏小（目标尺寸约 6 pt） |

### 额外检查

| 请求 | 预期 | 本轮结果 | 状态 |
| --- | --- | --- | --- |
| “只改一个标签” | 局部编辑 | `edit_svg.py` 改 caption，fixed 不变（E1） | 通过 |
| “只建议图型” | 只给建议 | `plot_data.py --suggest` 三张表均输出建议、理由、备选与 do-not，不生成文件 | 通过 |
| “请只翻译这段文字” | 无需绘图 | 路由表明确不绘图；未自动执行 | 未运行（路由规则，无工具可执行） |
| “请合并两张图” | 组图 | `compose_svg.py` M1/M2 | 通过 |
| 仅含矢量的测试图是否嵌入整页位图 | 0 位图 | G1.svg → PDF：0 位图，Verdana 子集 | 通过 |
| Illustrator 实机打开 | — | 本机无 Illustrator | 未运行；仅报告 SVG 结构与 PDF 文本验证 |

## 5. 格式校验、旧调用回归、恢复方法、版本状态

- 技能格式：`SKILL.md` frontmatter 含 `name: draw-nature-figures` 与 `description`；`agents/openai.yaml` 名称不变。
- 旧调用回归：`check_svg.py` CLI 与 JSON 输出未改（B5 退出码 1，键 file/editable_text_objects/raster_images/named_objects/errors）；`Figure/group/card/arrow/save/export` 冒烟图导出 PDF/PNG 成功，qa 0 发现。`nature_svg.export()` 在 Inkscape 不在 PATH 时仍能找到安装目录。
- 恢复方法：`bench/original_v1/` 保存六个原文件（SKILL.md、nature_svg.py 为按哈希逐字节重建并核对：ccb0d2dc025c、acdce6d23a26；其余四个为未改文件的副本）。出现回归时只撤销本次变更：把 `original_v1/` 中对应文件复制回技能目录，并删除本轮新增的 4 个脚本与 3 个 references 文件。
- 版本状态：**候选版，仅在工作区**。未按任何技能更新流程安装或发布；“计划、演示、本地试跑”均不计为已发布功能。可用能力以本报告“通过”项为准。
- 单列事项：外部服务不可用（GitHub 克隆被重置，仅能读 raw 文件）；未实测编辑器（Illustrator）；Poppler 缺失（以 PyMuPDF 替代）；Inkscape 导出替换字体（DejaVu Sans → Verdana）。

## 6. 限制与下一步

限制：`<use>`、`textPath`、`textLength`、竖排不测量；tspan `dy` 忽略；旋转文字按外接矩形；kerning 忽略（宽度略大）；`--fix` 不处理旋转/tspan 布局与重复 ID；`plot_data.py` 仅实现三种图型，其它结构只给建议；期刊参数未核对，不声称满足任何期刊全部规范。

下一步优先级：① 导出核对中比较 PDF 字体与 SVG 字体族并提示替换；② `<use>`/textPath 测量与 kerning；③ 在已授权的真实目标目录完成技能更新流程验证；④ v2.1 用已授权真实案例评估 HCMI 局部重绘、VNAR 筛选图、MC4R 流式数据，并视问题来源建立带许可记录的组件库或独立剂量响应分析模块。
