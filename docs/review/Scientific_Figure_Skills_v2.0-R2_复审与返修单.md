# Scientific-Figure-Skills v2.0-R2 独立复审与 R3 返修单

2026-12-24 · [主分支 11af42d](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/commit/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca) · [已合并 PR #38](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/pull/38) · [PR CI](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/actions/runs/51497401750) · [主分支 CI](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/actions/runs/51498866605)

**建议保留 R2 作为候选版，完成下表前五项再发布稳定版。** 可以继续试用示意图及已人工核对的数据图。自动处理原始表格时，可能把错误的克隆标成阳性、合并独立实验或覆盖源文件。这里的缺陷属于 R2 仍可复现的行为，未逐一判定最早引入版本。

## 一、对上一轮返修的验收

PR 与合并后主分支的 Windows、Ubuntu CI 均已成功。本地在 Linux 临时副本运行本轮复测，核对范围为该提交相关源码、示例、测试和工作流。

| 复核范围 | 本轮实测 | 结论 |
|---|---|---|
| 上轮 21 项独立回归、12 项专项测试 | 全部通过。仓库中专项脚本与上一轮证据记录的 SHA-256 相同 | 已修复原定测试中的失败 |
| 图形 QA | 固定基准 5/5 检出、5/5 正常。盲测变体 5/5 检出、评分器误报 0/8。扩展 QA 10 组通过 | 原有测试无退化 |
| 数据对照、第三方文件 | 数据对照 13 组通过。第三方清单 7 条、核验文件 6 个通过 | 数据语义仍需独立验算 |
| 完整复现 | 仓库内新目录生成 12 个 SVG，均为 0 错误、0 警告。原输入 CSV 哈希前后一致。模拟生成失败后顶层返回 1，ok=false，列出 5 个缺失产物 | 主流程与异常传播通过。仓库外路径见 R3-07 |
| 新增专项测试 | 17 个定向场景，4 个通过，13 个未达预期。其中 8 个数据场景返回 ok 且图形 QA 零错误 | 用例按代码风险选择，不能用通过比例估计日常出错概率 |

**上轮部分验收条件仍需补齐。** R2-02、03、04 覆盖了原样例，但对其他关键列缺失、含 flag 的列名、整数百分数仍不稳健。R2-09 缺剂量列已返回 JSON，错误信息仍未指出缺少剂量。R2-11 已保护仓库输入，仓库外输出路径仍失败。组图脚本的同名保护通过，本轮发现的覆盖发生在数据绘图脚本。

## 二、优先处理的五项问题

下列测试均使用合成数据。本轮没有改写真实科研数据或远端仓库。

### R3-01　保护输入与已有图件

[写盘与哈希记录](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L775-L805) · input_collision、names

- 将 test_plot_table.csv 作为输入，输出到同一目录，名称指定为 test。原表 4 行被派生表 3 行覆盖，程序返回 ok。摘要中的输入哈希等于覆盖后的哈希，无法据此还原原始输入。
- 在同一目录依次用 Fig.1 和 Fig.2 输出两份数据，两个命令均成功。实际只有一套 Fig.svg、Fig.pdf、Fig.png，两个摘要却分别保留。图中 1 nM 的数值从 50 变为 20。
- **验收**　在写入前统一构造全部输出路径，扩展名追加到完整名称末尾。比较输入与所有目标的实际文件身份，冲突时在任何写盘前退出，哈希按原始输入计算。测试同名、符号链接、硬链接和带点的图名。

### R3-02　命中判定不应依赖列顺序

[字段匹配](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L72-L74) · [选择首个候选字段](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L253-L264) · qc_flag、explicit_hit_priority、reordered_hit、manual_hit

| 克隆 | reads | qc_flag | screen_hit |
|---|---:|---:|---:|
| a | 100 | 1 | 0 |
| b | 40 | 0 | 1 |
| c | 0 | 0 | 0 |

按上表顺序绘制，程序在 a 旁标 †。交换最后两列，标记转到 b。两次均返回 ok。只有 qc_flag 时仍会标阳性。手动指定 `--flag screen_hit` 后正确标记 b。R1 的 qc_pass 测试依然通过。

**验收**　显式指定优先，其次仅自动使用语义明确的命中字段。排除质控列和泛用 flag 后缀。多个候选冲突时先确认。将命中列、质控列随机换序，命中集合必须保持不变。

### R3-03　保留独立实验，按真实孔位计数

[实验字段选择](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L221-L229) · [复孔汇总](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L356-L365) · two_donors、duplicate_well、distinct_wells

- 同一 run 含两位供体，明确传入 `--independent run --independent donor`。design 保留两列，后续只采用 run。两组数据 2、10、100 和 8、90、130 混成了 5、50、115 一条曲线。
- 同一实验同一剂量两行均为 A2 孔，读数 10 和 90，结果记为 2 个孔、均值 50。对照中 A2、A3 两个不同孔取均值 50 符合预期。
- **验收**　支持组合实验标识，或在接收多个独立字段时明确拒绝并提示，不能无提示只取首项。同一实验、板、孔、剂量重复时先确认读数关系。技术复孔数与独立孔标识数量一致。

### R3-04　每个原始读数都要能追溯

[缺失值处理](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L341-L365) · null_run、null_dose

同一份 4 行表中，分别把读数 90 所在行的 run 或 dose_nM 留空。两次都只剩原始行号 0、1、3，读数 90 消失，exclusions 为空，结果返回 ok。

**验收**　聚合前逐列检查必要键。缺失时暂停或记录原始行号及排除原因。对每张表验证所有实际参与统计的来源行与排除行互斥，合并后覆盖输入全集。缺失剂量不能自动改为 0。

### R3-05　区分 reads、百分数和缺失读数

[计数前置检查](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L325-L338) · [绘图与图注](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L678-L710) · percent、negative_reads、missing_reads

- abundance_pct 为 60、30、10，自动标成共 100 reads。整数百分数不能靠是否有小数部分识别。
- 显式指定 `--count reads` 后，100、40、−5 被列为 3 个有效条目并合计 135 reads。自动识别与显式映射应采用同样的校验。
- reads 为空时绘图阶段抛出 ValueError，尝试把 NaN 转成整数。
- **验收**　计数必须为有限非负整数，比例应有独立单位和图注。未支持比例时先要求确认。缺失值明确保留或有记录地排除，不能当作零读数。三类输入均应返回可解析的结果。

## 三、同轮完善

- **R3-06　缺字段反馈。** [配对图](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L236-L250) 输入只有 pre、post 时触发 IndexError。指定剂量图但没有剂量列，得到数组长度错误。检查 [主流程](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/skills/draw-nature-figures/scripts/plot_data.py#L752-L774) 对每种图型的全部必需字段做校验，返回缺少的字段和可用参数。对应 paired_no_id、no_dose。
- **R3-07　复现路径。** [清单生成](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/examples/r1/run_all.py#L165-L172) 对仓库外目录执行 relative_to(ROOT)，生成图后因 ValueError 退出，未生成总报告。建议统一以本轮输出目录作为清单相对路径基准。复测仓库内、仓库外各一个全新目录。
- **R3-08　CI 与文档。** [CI 末步](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/.github/workflows/ci.yml#L48-L53) 仅打印 git status --porcelain，有修改时也能退出 0。建议显式断言输出为空，确保测试目录已排除。README 仍写 R2 进行中。PR #38 的 GitHub 正式评审记录查询为空，无法据此判断线下评审情况，建议下轮留存批准记录。

## 四、图面复核及后续开发

已用 Inkscape 渲染仓库中的 [S1](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/examples/r1/S1_schematic.svg)、[S2](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/examples/r1/S2_pipeline.svg)、[M2](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/examples/r1/M2/M2.svg)。本地重绘的 S1、S2、M2a 与仓库 SVG 哈希一致。M2a 的脚注间距已改善，自动引擎和 Inkscape 均报 0 项错误。

- S1 文字减少，结合物内部三枚同向箭头仍可能被误读为三个独立单元。建议简化。
- S2 左右栏下方留白较多，中间能量景观偏小。可缩短卡片、放大示意部分。
- M2 的 b 图下方处理说明仍占较大篇幅。图内建议保留合成数据声明、零对照和单孔标识释义，其余移到独立图注。
- [开发报告](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/11af42d65b8ad2bc194d4fd6abfa4e5df4b871ca/docs/development/REPORT-R2.md) 仍将 SciPilot、figure-compositor、K-Dense、Illustrator 实机与宿主触发列为未验证。本轮为代码与产物复审，未替这些集成作验收。

## 五、开发复测

将配套脚本放在可信的仓库副本根目录，确保依赖齐备，所有输出目录均须全新。以下命令独立执行。当前版前两条应成功，后两条用于复现本轮发现。

```bash
python -B tests/regression/figure_r1_checks.py skills/draw-nature-figures --out review_previous --gate
python -B examples/r1/run_all.py --out review_examples
python -B figure_r2_checks.py skills/draw-nature-figures --out review_new
python -B examples/r1/run_all.py --out ../review_outside
```

专项脚本在临时输出目录构造样例，碰撞测试会让当前有缺陷的版本改写其中专用的合成文件。请勿替换为真实实验数据。结果写入 review_new/results.json。测试允许在歧义时合理停止，仍需保留正常对照并人工核对错误原因。配套 figure_r2_evidence.json 保留输入、派生行、列映射、图中文字、退出码和哈希。

**交付要求**　逐项附修复提交、修复前后证据和测试结果。保留已有回归与正常对照。验收同时查看原数据、实际用于绘图的表和图中文字。避免用关闭自动绘图、放松断言或压制 QA 警告的方式通过测试。
