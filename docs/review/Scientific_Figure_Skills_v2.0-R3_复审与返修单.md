# Scientific-Figure-Skills v2.0-R3 独立复审与 R4 返修单

2026-12-24 · [主分支 b3f9c93](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/commit/b3f9c939b41996fab44aa7f6cf4460eca0e11e59) · [已合并 PR #47](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/pull/47) · [PR 测试](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/actions/runs/51513338572) · [主分支测试](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/actions/runs/51524475588)

**发布建议**　保留 R3 作为候选版。示意图和组图可继续试用。批量生成科研数据图前，先解决编号、分组、命中字段及计数列选择问题。已生成的数据图建议优先核对这四项。本报告基于 R3 实测，不推断缺陷最早出现的版本。

## 1. 上轮返修验收

| 项目 | 本地独立复测 | 验收意见 |
|---|---|---|
| 历史回归 | 21/21、12/12、17/17，合计 50/50 | 上轮专项脚本与上一轮证据中的 SHA-256 一致。输入保护、含点图名、同孔重复、供体组合、缺失键记录等既有用例通过 |
| 数据与 SVG | 13 组数据对照、10 组扩展 QA 均通过。固定基准异常检出 5/5、正常通过 5/5。盲测变体检出 5/5，评分器误报 0/8 | 数据对照中单个独立字段由字符串改成单元素列表，符合新的接口 |
| 完整复现 | 仓库内、外两个新目录各生成 12 个 SVG，均为 0 错误、0 警告。输入 CSV 的哈希保持一致。模拟子程序失败后顶层正确失败 | 上轮输出目录错误已解决 |
| 第三方依赖 | 清单 7 条，核验文件 6 个，结果通过 | SciPilot、figure-compositor、K-Dense 仍待实际运行验证 |
| GitHub Actions | 主分支 Ubuntu、Windows 均成功。工作树非空会让 CI 失败 | [工作流](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/.github/workflows/ci.yml) 运行旧 21 项和 12 项，未调用本轮入库的 17 项脚本，详见 R4-06 |
| 本轮新增 | 12 个合成输入场景及 1 个图面检查。5 项通过，8 项未达预期 | 7 个数据场景均返回 ok，且 SVG 检查为 0 错误，另 1 项为标记位置。用例为定向检查，不能估计日常出错率 |

## 2. 四项发布前需要解决的数据问题

### R4-01　克隆编号必须按原值保留

**实测**　排序图输入编号为 00、14、89，派生表和 SVG 均将 00 写成 0。另一张浓度表中，00 和 0 是两个独立编号，自动读取后成了同一组。两个克隆在 1 nM 的 10、90 被合并为 50，标成两个技术复孔。

**定位**　[CSV 读入](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L924-L926) 默认推断数字，标识列在字段识别之前已丢失前导零。对应 leading_zero_names、leading_zero_curves。

**验收**　保留原始标识文本，仅将确认为定量的字段转换为数值。图签、分组键、派生表逐项核对。00 和 0 同时出现时必须有两组，或明确暂停确认。单独出现的 00 须保持原样。检查 001、01、1 以及数字与字母混排的标识。

### R4-02　不能把处理组与对照组合并为技术复孔

**实测**　同一个克隆 C1、同一次实验、不同孔位。参数为 `--group clone --group condition` 时，只保留 clone，反向书写这两个参数时只保留 condition。仅改变参数次序就改变了分析结果。

| 剂量 nM | 对照组 | 处理组 | 先传 clone 时的错误输出 |
|---:|---:|---:|---:|
| 0 | 2 | 8 | 5 |
| 1 | 10 | 90 | 50 |
| 10 | 100 | 130 | 115 |

**定位**　[字段选择](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L246-L258) 已支持多列 independent，group 仍只取第一项。[聚合](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L425-L449) 随后失去条件信息。对应 two_group_keys、group_key_reversed。反向用例保留两条曲线仅因样例中只有一个克隆，仍须覆盖多克隆、多处理组合。

**验收**　将所有明确要求的分组字段纳入分组键，完整保留图例与派生表。暂不支持时应在计算前要求确认。参数和 CSV 列换序不得改变分组数量、各组读数与来源行。新增两个克隆乘两种条件的四曲线验证。

### R4-03　阳性对照、筛选轮次和筛选命中应分开识别

| 输入 | 实测 | 预期 |
|---|---|---|
| 只有 positive_control 标记 a 为对照 | a 被标为筛选命中 † | 无筛选结论，不标命中 |
| screen_round 为 1、2、2 | 第一轮的 a 被标为命中 † | 轮次不参与阳性判定 |
| screen_hit 与 hit 结论相反 | 摘要记录需要确认，仍输出 ok，图注声称没有提供命中列 | 暂停并提示指定列 |
| 明确指定 --flag screen_hit | 只标记 b | 正常对照通过 |

**定位**　[命中列候选规则](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L78-L89) 宽泛接受 positive_、screen_ 等前缀。[冲突识别](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L189-L194) 清空候选字段后，[主流程](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L844-L860) 未将该提示视为需要停止的条件。对应 positive_control_column、screen_round_column、conflicting_hit、selected_hit_control。

**验收**　采用明确的命中列名，保留用户明确指定字段的能力。不要根据列名前缀或二值数据推定筛选语义。多个候选冲突时返回 needs_confirmation，给出候选列和参数。使用明确的错误类型控制是否停止，避免通过提示字符串前缀判断。

### R4-04　多个计数列之间不能无提示选第一列

**实测**　reads_pre 中 a 为 100、b 为 1，reads_post 中 a 为 1、b 为 100。未指定计数列时程序默认按 reads_pre 将 a 排在第一位，显式指定 `--count reads_post` 后 b 排在第一位。图内标明了实际使用的列名，但用户未选择分析阶段。

**定位与验收**　[计数列选择](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L289-L300) 只取首列。候选计数列多于一项时，列出字段并要求指定。正常对照 explicit_counts_control 应继续通过。two_counts 应在出图前暂停。另加交换两列顺序的对照。

## 3. 图面与交付检查

### R4-05　零浓度的单孔标识错位

两组各 3 个浓度、每点 1 个有效孔，合计 6 个橙色标识。4 个正浓度标识与数据点重合，两个零浓度标识各偏离约 11.21 pt（约 3.95 mm），均留在中央。已用 Inkscape 渲染同一 SVG 并目检。附图为合成测试的原始渲染。

![零浓度橙色标记与两个数据点分离](R3_零浓度标记错位.png)

[绘制逻辑](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/skills/draw-nature-figures/scripts/plot_data.py#L671-L681) 对各组零浓度数据点做了横向偏移，橙色标识仍使用原始坐标。让标识与数据点共用最终坐标。验收时比较各标识与对应数据点的中心，单组和多组都需要验证。marker_alignment 依赖当前 Matplotlib 的 SVG 写法，若渲染器变化应同步维护该检查。

### R4-06　补齐自动测试和示例文件

- PR #47 说明称已把 17 项加入 CI。[主分支工作流](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/.github/workflows/ci.yml#L40-L60) 和实际运行步骤中均未见 figure_r2_checks.py。建议先补该项，再纳入本次测试。输出使用系统临时目录，或沿用已有忽略规则，保持工作树检查有效。
- [README](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/README.md#L5) 仍称 R2 为主分支版本，R3 正在进行。主分支实际已合并 R3。GitHub 返回的正式评审列表为空，仅凭该记录无法判断是否有线下审核。
- [S1 示例](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/examples/r1/S1_schematic.svg) 仍有三枚前景箭头，[生成脚本](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/examples/r1/make_r1_figures.py#L95-L101) 已改为两枚。重新生成的 M2 图中文字对象从 34 个减为 32 个，原有长说明仍出现在[仓库 M2 示例](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/b3f9c939b41996fab44aa7f6cf4460eca0e11e59/examples/r1/M2/M2.svg)。请同步更新 SVG 及其预览、对应报告。S2 本地与仓库 SVG 哈希一致。
- 重新生成的 S1、M2 说明更简洁。S2 中央能量示意仍偏小，左右留白明显。建议将其作为独立的视觉改进任务，和数据正确性验收分开。

## 4. 可直接交给开发 Agent 的复测流程

在可信仓库副本根目录放入 figure_r3_checks.py，使用安装好项目依赖的环境。每次使用全新输出目录。最后一条命令在当前版本预期返回 1。脚本只创建合成数据，不读取实验文件。

```bash
python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out audit_r1_legacy
python -B tests/regression/figure_r1_checks.py skills/draw-nature-figures --out audit_r1_gate --gate
python -B tests/regression/figure_r2_checks.py skills/draw-nature-figures --out audit_r1_data
python -B examples/r1/run_all.py --out audit_r1_examples_new
python -B examples/r1/run_all.py --out ../review_outside_new
python -B figure_r3_checks.py skills/draw-nature-figures --out audit_r1_semantics
```

交付时请提供关键输入、各组实际统计值、排除行及最终 SVG。以编号不变、分组正确、字段明确、标识与数据点重合为验收条件。保留原有正常对照，避免只用退出码判定通过。单次修复未支持某类输入时，可以先明确暂停并指出如何指定字段。

**验证边界**　代码与示例复测在 Linux 临时副本进行，Windows 结果来自 GitHub Actions。未使用真实实验数据，未验证 Illustrator 实机编辑、宿主触发或第三方项目运行。未修改远端仓库或已安装版本。详见 figure_r3_evidence.json。
