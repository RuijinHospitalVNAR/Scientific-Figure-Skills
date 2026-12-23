# 开发日志 — draw-nature-figures v2.0 候选版

日期 2026-12-23 · 工作区 `d:\github_local\draw-nature-figures` · 技能目录 `draw-nature-figures/` · 所有测试输出在 `bench/`（技能目录外）

## R1 返修轮（独立审核"退回修订"后，开源优先策略转型）

- **网络结论修正**：v2.0 期"GitHub 不可达"仅因 git 协议被重置；本轮经 codeload/api.github.com 实际获取 5 个仓库源码并固定 commit（zip 与 HEAD 树逐 blob `exact_match=true`，`bench/r1/survey/runs/github_versions.json`）。 Scientific-Visualization 独立仓库 404，实为 K-Dense scientific-agent-skills 内技能。
- **模块级实测调研**（`bench/r1/survey/MODULE-SURVEY.md`，部分探针由后台调研代理完成后被中止时已落盘，其余由主会话补测）：svgelements 1.9.6 与 svgpathtools 1.8.0 对密集采样真值的 bbox 精度、`s`/`t` 平滑链缺陷（svgelements 差 3.69 单位）、RS check_svg 对 B1 漏报、无 shapely 不可用等。
- **正式纳入（实测后）**：vendor `svgelements`（MIT）、RS `validate_fonts` 与调色板函数（BSD-3-Clause）→ `scripts/_vendor/`，声明见 `THIRD_PARTY_NOTICES.md`；无许可证的 SVG Redraw 只读参考；figure-compositor/SciPilot/K-Dense 列待验证清单。
- **qa_svg.py 重写**（ vendored 几何 + 保留钉住 API）：A1 嵌套视口父坐标裁剪框/preserveAspectRatio、A2 锚定块+缺字 Inkscape 渲染回退、A3 真实轮廓距离/独立容器边框/深度插入降 warning/`clipped_text`/豁免来源输出、A4 事务式修复（拒绝同路径、只移文本自身、复检回滚、复杂连接器转人工）、A5 完整页矩阵正逆映射（校准用 (x,y,w,h) 格式修正）、A6 结构化退出码/估测禁修/qa 失败向上传递、A7 精确弧 bbox；新增 `shape_text_overlap`、`unsupported_structure`、`qa_ignores_active`、`typography`（正文/辅助物理字号 + RS 期刊校验）与 `--check-palette`。
- **plot_data.py 重写**：角色互斥+显式覆盖优先+候选制 response、真实 log10 剂量坐标（取消 dodge）、0 对照独立槽位、run 线型循环（次数不限）、缺档断线（重索引到全剂量网格）、命中显式解析、ND 无 rank、单位不虚构、来源仅显式、summary 记哈希/行号/排除/reproduce、QA 失败退出 1；`finish()` 物理高度预算（脚注不压坐标轴）。
- **compose_svg.py / edit_svg.py / nature_svg.py**：C1 单次映射重写+类作用域、C3 静态白名单、C4 参数校验+标题实测换行+完整 reproduce；E1 tspan 拒绝扁平化+锁定失败不写文件（事务式）；卡片独立边框 `data-panel-frame` + `data-container` 绑定 + 换行增高；箭头默认带 `data-tip`/`data-qa-arrow`。
- **验证**：固定基准 5/5+5/5（`bench/run_r1_final`）、21/21 审核回归（`bench/r1/regress_final`）、扩展 12 项（`bench/r1/qa_ext_out2/3`）、数据对照 14 项（`bench/r1/plot_controls_out5`）、G0 一键复现（`deliverables_r1/first_run_1`）。中途发现并修复：Inkscape 校准比较格式错误、B1 测试兄弟断言未排除被移动元素、svgelements S/T 反射缺陷（展开规避）。
- **图面返修**：S1 单候选+Ig β 折叠+Hypothetical binding；S2 通用阶段名；M2a 图符文字横排、字号提升（合成后最小 6.16 pt）；D1 与 M2b 同源联动（`deliverables_r1/`）。
- **文档**：EXTERNAL-SOURCES.md R1 节、qa.md/composition.md/data-plotting.md/SKILL.md 触发收窄；REPORT-R1.md 为本版交付报告。

## 环境探测（本次实测）

| 项目 | 实测 | 与任务书差异 |
| --- | --- | --- |
| Python | 3.11.15（`python`，无 `python3` 别名） | 任务书写 3.12，版本不同但满足 3.10+ |
| Inkscape | 1.4.3，位于 `C:\Program Files\Inkscape\bin\inkscape.exe`，**不在 PATH** | 原 `nature_svg.export()` 只查 PATH → 已增加常见安装目录探测 |
| Matplotlib / pandas / FontTools | 3.11.2 / 3.0.6 / 4.66.1 | 一致 |
| PyMuPDF | 2.1（MuPDF 1.28.6） | 一致 |
| Poppler | 未安装（无 `pdffonts`） | 用 PyMuPDF 替代做字体/文本核对 |
| 字体 | Arial、Arial Bold、Microsoft YaHei、Noto Sans SC（VF）、SimHei；DejaVu Sans 仅随 matplotlib 分发，未装为系统字体 | Inkscape 导出时把 SVG 中的 `DejaVu Sans` 替换为 Verdana（PDF 字体表可见） |
| 网络 | GitHub `git ls-remote` 连接被重置；`raw.githubusercontent.com` 经 WebFetch 可读 | 外部代码不能克隆运行，仅能读文件 |

## T0 冻结基线

- 六个原文件 SHA-256 前 12 位与任务书**全部一致**（SKILL.md ccb0d2dc025c、nature_svg.py acdce6d23a26、check_svg.py f0c72e84b5d7、style-reference.svg 411914ae0e31、visual-spec.md efc1c16ebb4e、scientific-grammar.md 29ba1564ec51）。
- `python nature_figure_benchmark.py --out bench/run_00 --baseline draw-nature-figures/scripts/check_svg.py` → `baseline {'B': 1, 'G': 5, 'invalid': 0}`，退出码 0，与任务书“原版检出 1/5，无误报”一致。旧版对 B1–B4 均返回空 `errors`（漏报），仅 B5 检出重复 ID。
- 工作区不是 git 仓库；差异以文件哈希和本报告的修改清单交付。

## T1 外部能力取舍

见 `EXTERNAL-SOURCES.md`。结论：SciPilot Figure 做了一次真实最小试验（`profile_data.py` 跑 binding.csv），把 run/well 识别为 ordinal、建议箱线+stripplot 或拆面板，不区分技术复孔与独立实验，且建议“两连续变量→散点+回归”与 D1 的“不拟合”冲突 → **不复用代码**，只采纳“先问论证目标”和“主动拦截清单”两条思路。其余仓库只能读到说明或元数据，登记为“未验证/未集成”，全部本地实现。

## T2 几何检查与局部修图

改动：新增 `scripts/qa_svg.py`（约 1 250 行）；`nature_svg.py` 增 `find_inkscape()`、`group(**extra)`、`arrow(target=, name=)`，原有调用签名兼容。`check_svg.py` 未改（哈希不变），其结果嵌入报告 `legacy` 字段。

测量引擎决策：Inkscape `--query-all` 实测每次约 9.3 s，输出为 CSS px（1 user unit = 0.9449 px，已用 translate(10 20) 矩形校准：期望/实测 9.449/18.898/47.244/18.898）。因此默认引擎为 FontTools（真实字体度量 + 逐字形回退），`--engine inkscape` 作为可选的实际渲染校核。两者对 10 个固定样例判定一致（B5 的重复 ID 在 Inkscape 下会把两个同 ID 文本解析为同一元素 → 已对重复 ID 禁用渲染框，避免假重叠）。

运行证据：
- `bench/run_01`：候选 `{'B': 5, 'G': 5, 'invalid': 0}`，退出 0；每个缺陷定位到对象（a、b / a / box、t / link、target / a）。
- 风格参考 `assets/style-reference.svg`：88 个文字对象全部测得（Arial/Arial Bold），0 发现 —— 作为误报对照。
- 盲测 `bench/blind_01/cases_02`：4 对变体（改文本与 ID；嵌套平移+缩放且画布比例改为 0.4 mm/unit；容器高度；带 transform 的向下箭头）4/4 检出、0/4 误报；中文对 1/1 检出、对照无误报；希腊字母/tspan/下标无假错误；不存在的字体族给出 `font_unresolved` 警告。第一轮 `cases` 中 V4 样例本身没有文字触发了 `no_text`，属于样例设计缺陷，已修正。
- 修复前后：`--fix` 对 B1–B4 均自动应用（移动标签 x、调整组的 translate、移入容器、沿原方向延伸连接线到目标边缘），复查 0 错误；修复后 B4 与 G4 几何一致。对照图 `bench/fix_01/before_after_B1-B4.png`。
- 检查器在开发中真实拦下的问题：matplotlib 图的脚注和 y 轴标签被裁切（fixed `add_axes` 边距过小）、M2 面板 a 的长注释出画布与标签重叠、S2 可选分支回流箭头距目标 3.1 mm。均按建议修正后复查通过。

失败项 / 限制：`textLength`、`textPath`、竖排、`<use>` 不测量；tspan `dy` 忽略；旋转文字按外接矩形判定；字距（kerning）忽略，宽度略偏大。

## T3 按实验设计选图

改动：新增 `scripts/plot_data.py`；`references/data-plotting.md`。

- 角色推断：binding.csv → run=独立实验、well=技术复孔、concentration_nM=剂量（单位 nM）、sample=分组、MFI=响应；paired.csv → pre/post 同一供体；clones.csv → reads 计数、clone 标签、screen_hit 命中标记。第一版把 `screen_hit` 的 `_hit` 当单位、二值列当剂量 → 已限制单位白名单并排除二值列。
- `--suggest` 只输出建议、理由、备选和 do-not 列表。
- D1：48 行、47 有效、1 缺失（B run 2 well 2 10 nM）被列出；复孔按 run 合并（24 个派生点）；10 nM 下 A = 68.5/70.5/72.5、B = 48.5/50.0/52.5（派生表核对）；0 nM 控制单独放在对数轴左侧并用虚线分隔，不连线；单有效孔用橙色圈标出；不拟合。
- D2：7 个观测、3 条配对线，P3 水平线，P4 仅前测开点并在图例注明 post n/a，无补零无假连线。
- D3：180 reads，v3/v4 并列标为 rank 3=，命中 v2/v3/v5 橙色 + †，v5 以 ND（0 reads）单独标识，不推断亲和力。
- 三张图的 SVG 经 `qa_svg` 自检 0 发现；PDF 字体为 Arial 子集嵌入。

## T4 组图与导出

改动：新增 `scripts/compose_svg.py`；`references/composition.md`。

- M1：两幅同尺寸源图横排 180 mm；面板 86 × 34.4 mm（纵横比 2.5 保持）；同名 clip/plot/tag 均加前缀改写，0 重复 ID、0 未解析引用；PDF 180.0 × 43.3 mm，可提取 Panel A/Panel B/a/b，0 位图；PNG 2400 px，蓝紫两色均检出。
- M2：示意面板（640 单位画布、无内置标题）与 D1 等高并排，180 × 78 mm；PDF 180.0 mm，Arial/Arial Bold 嵌入，0 位图；A 蓝/B 紫在两面板一致。独立性：仅改面板 a 的文字后重组，panel-b 子树规范化 XML 完全一致。
- 第一版 M2 面板 a 沿用 1000 单位画布导致 5 pt 小字且标题重复，被自检拦下后改为面板模式。

## T5 入口与科学表达

改动：`SKILL.md` 保留 `name`，新增任务路由表、数据与组图流程、`qa_svg` 检查步骤；`agents/openai.yaml` 更新描述；新增 `references/qa.md`、`data-plotting.md`、`composition.md`。

- S1：七跨膜受体、胞外/胞内标注、两个单结构域 binder（A 蓝●、B 紫■）、虚线“预测接触（未测量）”、显式“假设/示意、不主张亲和力/激动/拮抗”。qa 0 发现。
- S2：模型框文字优先（名称+作用）；能量优化为可选分支（虚线进出），全图仅一幅标注 illustrative 的能量景观；反馈箭头回到生成卡片。qa 0 发现。
- E1：`edit_svg.py --replace-text Binding=结合检测 --expect-unchanged fixed`；仅 caption 改变，fixed 组规范化 XML 不变；PDF 100 × 40 mm，可提取 Alpha 与 结合检测，MicrosoftYaHei/MS-Gothic 子集嵌入，0 位图；fixed 区域渲染前后像素一致。
- 误触发测试（路由层，未自动执行）：“只翻译这段文字”→ 不绘图；“只建议图型”→ `plot_data.py --suggest`；“只改一个标签”→ `edit_svg.py`；“合并两张图”→ `compose_svg.py`。

## T6 独立复测

`bench/final_01/run_all.py` 在新目录重跑全部项目，结果见 `bench/final_01/results.json` 与 `REPORT.md`。

## 下一步（遗留）

1. `<use>`/textPath/竖排的测量；kerning；旋转文字更精确的相交判定。
2. Inkscape 导出时的字体替换（DejaVu→Verdana）：在导出核对中比较 PDF 字体与 SVG 字体族并提示。
3. 外部仓库代码未能运行验证；SciPilot 之外均登记未验证。
4. Illustrator 实机打开未做（本机无 Illustrator），只报告 SVG 结构与 PDF 文本验证。
5. v2.1：真实案例（HCMI 局部重绘、VNAR 筛选图、MC4R 流式数据）与带许可记录的组件库。
