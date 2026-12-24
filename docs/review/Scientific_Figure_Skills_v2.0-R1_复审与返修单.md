# 科研绘图 v2.0-R1 独立复审与 R2 返修单

2026-12-24 · [主分支快照 c283b4d](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/commit/c283b4d91aa59a8fd2ba5efc302b731acee875a9) · [已合并 PR #26](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/pull/26) · [CI 51460516321](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/actions/runs/51460516321)

**建议保留 R1 的改进，暂缓发布稳定版。** 旧回归全部通过。新增测试发现，脚本可能覆盖输入 SVG、漏掉读数、把质控状态解释成筛选命中，完整复现脚本也可能错误报告成功。建议先修表 1 的六类问题，再开展新工具集成。以下条目可直接拆成开发任务。

## 1. 必须修复

| 编号与定位 | 实测证据 | R2 验收条件 |
|---|---|---|
| R2-01　[组图写盘](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/compose_svg.py#L489-L514) | `compose_input` 将 A.svg、B.svg 组图，输出也叫 A.svg。进程返回 0，A 的 SHA-256 从 df51298d 变为 17a2adbe。报告把修改后的哈希登记为输入。 | 写盘前比较所有输入和输出，包括解析后的路径、符号链接及已有文件的同一性。冲突时停止，保留原字节。读入时记录哈希，输出成功后复查。 |
| R2-02　[浓度数据处理](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L290-L328) | `duplicates` 同一次实验的 1 nM 有 10、90 两个读数，无 well 列，结果只保留 10，仍声称来自两行。`missing_group` 的 90 因 sample 为空被丢弃，排除记录为空。两例均返回 ok。 | 同组、同实验、同剂量多行时，先确认重复类型。有明确技术复孔时按规则合并，无依据时暂停。每个原始行号都须对应实际贡献或明确排除原因。缺失分组不得静默删除。 |
| R2-03　[命中字段识别](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L100-L124) | `qc_flag` 只有 clone、reads、qc_pass。脚本选用 qc_pass 为命中列，v1、v3 均带 †，返回 ok。该表完全没有筛选结果。 | 去掉任意二值列回退。只接受明确的命中字段或用户指定的 --flag。无命中证据时不标阳性。已知阴性和未知值建议分开表示。保留明确 screen_hit 的阳性对照。 |
| R2-04　[丰度标注](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L577-L626) | `fraction` 输入 abundance 为 0.6、0.3、0.1，柱长有差异，三个数值标签却全为 0，图注称合计 0 reads，返回 ok。 | 区分计数与相对丰度。reads 需要非负整数，比例需保留精度和单位。语义未明确时要求确认。禁止将比例强转整数或自动解释为 reads。 |
| R2-05　[坐标单位](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L527-L531) | `units` 的 dose、signal 均未带单位。按照 [命令帮助](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L648-L649) 指定 --unit nM，结果横轴显示 Dose (nM)，纵轴 Signal 丢失单位，返回 ok。 | 横轴单位取自剂量列或 --dose-unit，纵轴独立接受 --unit。加入两轴单位不同、仅指定纵轴、两轴均未指定三种测试。 |
| R2-06　[完整复现结果判定](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/run_all.py#L163-L179) | `gate` 在隔离目录模拟示意图生成失败，子步骤返回 17，随后 E1 返回 2。S1、S2、M2 和 E1 缺失，顶层仍返回 0 且 ok=true。 | 检查全部必需步骤退出码、产物清单、编辑保护结果、组图校验和 QA。缺一项即失败。[M2 子流程](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/make_r1_figures.py#L165-L181) 也应检查组图退出码。将正常复现和故障注入纳入 CI。 |

**实际风险**　上述五个正常输入场景（重复行、缺失分组、质控列、相对丰度、单位）均得到 ok 和零项图形 QA 错误。仅靠检查 SVG 是否重叠，无法发现数据解释错误。组图覆盖测试只使用了临时文件。故障注入结果与正常示例运行结果独立记录。

## 2. 同轮修复与验证

- **R2-07　独立实验的识别。** `replicate` 有 R1、R2 两组记录，另有 well 列。程序已记录歧义，却继续把六行合成 5、50、115 三个均值，最后因图例重叠报错。[当前分支判断](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L674-L679) 依赖提示文字前缀。对可能改变汇总方式的歧义，应在计算前返回 needs_confirmation。指定 --independent replicate 后应保留两条曲线。已有明确 run 且存在无关列的用例仍应通过。
- **R2-08　单次实验的图例。** `single_run` 正确算出 2、50、100，但 Sample 和 MFI 各绘制两遍，导致 draft_qa_failed。[创建图例](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L532-L537) 时仅在确需第二套图例时保留第一套。验收时检查文字数量和返回状态，保留 QA 的报错机制。
- **R2-09　指定图型但缺字段。** `missing_role` 指定 --task dose-response，输入只有 run 和 signal。[字段建议阶段](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/skills/draw-nature-figures/scripts/plot_data.py#L215-L220) 访问空数组，触发 IndexError。生成建议前先校验必需列，返回可解析的 JSON，说明缺什么及如何指定，退出码 2。
- **R2-10　M2 子图脚注。** 正常运行 run_all.py 得到 ok=false。生成的 M2_panel_a.svg 与仓库文件逐字节一致。自动选择 FontTools 时，[两组说明](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/make_r1_figures.py#L106-L114) 各报 0.624 mm 纵向边界框重叠。Inkscape 对同一文件报 0 项，合成后的 M2 也为 0 项。该差异不能证明肉眼一定看到重叠。优先精简重复说明并增大行距，在两个引擎下复测，避免放宽全局阈值。
- **R2-11　复现目录。** [示例入口](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/run_all.py#L47-L56) 即使指定新输出目录也重写 examples/r1/inputs。此次内容前后一致，但本地自定义输入有被替换的风险。将合成输入写到本轮产物目录，兼容仓库外的输出路径。验收时检查仓库工作树保持干净。

## 3. 复核范围与结果

对固定提交读取相关源码、脚本、依赖文件、示例和工作流，在 Linux 临时副本运行。采用 Python 3.12.16、Matplotlib 3.10.8、pandas 2.2.3、FontTools 4.61.1、Inkscape 1.4。Windows 结果来自 GitHub Actions。未测试 Illustrator 内实际编辑、未运行外部收费服务、未使用真实实验数据。未修改远端仓库或已安装版本。

| 检查 | 结果 |
|---|---|
| [仓库 CI](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/.github/workflows/ci.yml) | Ubuntu、Windows 成功。工作流未运行完整示例 run_all.py。 |
| 固定 SVG 基准 | 候选检出 5/5，正常样例通过 5/5。旧检查器检出 1/5。 |
| 上轮独立回归 | 21/21 通过。低浓度对数间隔、零对照、缺失断线、明确命中标记、局部编辑锁、SVG 引用等已有改善。 |
| 数据对照与扩展 QA | 本地日志分别打印 13 和 10 个 PASS 组，无失败。与 [R1 报告](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/docs/development/REPORT-R1.md) 的 14、12 计数口径不同。建议由脚本输出命名用例和统计，避免手工累加。 |
| 仓库已有的盲测变体 | 5/5 检出，评分器记录 0/8 误报，个别样例仍有警告。 |
| 正常完整示例 | 12 个 SVG 中 1 个文件报 2 项错误，S2 另有 1 项警告。S1、S2、M2a 均与仓库版本哈希一致。 |
| 本轮专项测试 | 2 个正常对照通过，10 个针对性场景未达预期，其中含 1 个故障注入。用例专为暴露边界问题设计，不能据此估算日常失败率。 |

## 4. 绘图质量与开源复用

直接渲染并查看仓库中的 [S1](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/S1_schematic.svg)、[S2](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/S2_pipeline.svg)、[D1](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/plots/D1.svg)、[M2](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/examples/r1/M2/M2.svg)。

- S1 的七跨膜与细胞内外方向清晰，结合假说明确。标题、上方声明、虚线解释和脚注多次重复，可以缩成一条图注。单域结合物内部的三枚同向箭头可适当简化，避免读者误解为三个独立结构域。
- S2 已区分模型评分、结合与功能，建议保留。左右栏下半部空白较多，中栏能量示意较小。若能量优化为可选项，可以将其移到流程下方并行显示，突出主要步骤。
- M2 的 b 图易于区分样本和实验轮次，但下方多行处理说明占用图面。建议在图内保留零对照、缺测标记和合成数据声明，将汇总规则放入独立图注，完整记录保留在摘要文件。
- [第三方清单](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/third_party/manifest.json) 有 7 条记录，校验脚本核对 6 个文件通过。已接入 svgelements 和 Research Skills 的字体、配色模块。SciPilot、figure-compositor 和 Scientific Visualization 仍列为待验证。下一轮可用同一组输入比较现有实现与上游模块，优先比较组图引用、源文件保护和可编辑文字。哈希通过仅说明文件与清单一致。
- [README](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/README.md#L5) 仍称 R1 待合并，实际已合并。GitHub 返回的 PR #26 正式评审记录为空，无法据此推断有无线下审核。建议按[仓库约定](https://github.com/RuijinHospitalVNAR/Scientific-Figure-Skills/blob/c283b4d91aa59a8fd2ba5efc302b731acee875a9/AGENTS.md#L59-L63)在下轮 PR 保留明确的批准记录。

## 5. 给开发 agent 的复现和交付要求

在新分支处理。将配套脚本置于仓库根目录，使用安装好项目依赖的环境。输出目录须为仓库内尚不存在的子目录。先在干净副本运行，以保护可能编辑过的示例输入。以下为三条独立命令，当前版后两条预期退出非零。

```bash
python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out audit_r1_existing
python -B figure_r1_checks.py skills/draw-nature-figures --out audit_r1_edges --gate
python -B examples/r1/run_all.py --out audit_r1_examples
```

脚本自动创建合成输入，记录角色、派生表、轴文字、QA、退出码和文件哈希。--gate 在临时目录模拟示例生成失败，不改写仓库源码。如重构示例入口，须保留等价的故障注入断言。完整证据见 figure_r1_evidence.json。

**合并前交付**　逐项提供修复提交、对应测试及前后证据。保留旧 21 项和两个正常对照，新增场景全部达到验收条件。正常全流程生成全部预期文件，任一必需步骤失败时顶层必须失败。提交新版 S1、S2 和 M2 的最终尺寸预览，供人工确认文字与科学含义。
