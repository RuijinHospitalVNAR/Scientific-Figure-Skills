# 交付报告 — Scientific-Figure-Skills v2.0-R4（第四轮独立复审返修）

日期 2026-12-24 · 分支 `r4/v2.0-R4` · 基线：`main` @ `b3f9c93`（PR #47 合并后的 R3）· 复审单与证据：`docs/review/`（`Scientific_Figure_Skills_v2.0-R3_复审与返修单.md`、`figure_r3_evidence.json`、`figure_r3_checks.py` 已入库 `tests/regression/`）

## 1. 结果总览

| 验收项 | 结果 |
|---|---|
| 第四轮专项 13 项（含 marker_alignment 图面检查） | **13/13 PASS**（返修前 8 FAIL） |
| 上一轮 12/17 项专项 + `--gate` | 12/12 + 17/17 PASS（零退化） |
| 21 项独立回归 / 数据对照 | 21/21、13/13 PASS |
| 盲测 / 固定基准 | 5/5 检出、0/8 误报；candidate `{B:5, G:5, invalid:0}` |
| 完整复现（仓库内 + 仓库外） | 双双 `ok=true`、0 QA 错误、工作树干净（examples/ 仅按 R4-06 要求同步再生成） |
| DejaVu 受限字体 QA | S1/S2/M2a/M2/D1 全部 0 错误 |

## 2. 逐项修复

| 编号 | 修复 | 验证 |
|---|---|---|
| R4-01 标识保真 | `load()` 改为全文本文读入：仅"确认定量"的列（测量/剂量/计数名、单位后缀、pre/post 词）转数值；标识名列（clone/sample/subject/donor/well/condition…）保持原文本；无名数值列仅在无前导零样式时转换（`00`/`01` 兄弟值即标识列） | leading_zero_names：`00` 原样；leading_zero_curves：`00`/`0` 两组、dose1=[10,90] |
| R4-02 多分组键 | `--group` 支持多列 → 组合组标识（`C1 · control`），每个组合独立成线；参数/列序不改变分组数量与读数 | two_group_keys/group_key_reversed PASS（建议下轮增加 2 克隆×2 条件四曲线用例） |
| R4-03 命中语义 | `flag_candidate` 收窄：exact 命名 + `flag_/hit_/screen_hit_` 前缀；`positive_control`（对照标记）、`screen_round`（轮次）、`percent_positive`（测量）不再成为候选；冲突候选 → `design["blocking"]` 结构化阻断（main 不再用字符串前缀判断停止） | positive_control/screen_round 无 †；conflicting_hit→stop；selected_hit_control→仅 b |
| R4-04 计数列选择 | 多个计数候选（reads_pre/reads_post）→ 计算前阻断要求 `--count`；显式指定正常 | two_counts→stop；explicit_counts_control→b 第一、reads_post=100 |
| R4-05 标识对齐 | 单孔橙色环使用与数据点相同的最终坐标（零浓度槽位含组内偏移），不再漂移 3.95mm | marker_alignment PASS（6 环、水平距 <0.01pt） |
| R4-06 交付 | CI 补入 `figure_r2_checks.py` 与 `figure_r3_checks.py` 步骤（输出走 `audit_*/` 忽略规则，工作树断言有效）；README 状态更新；examples/r1 的 S1/M2/M2a/D1 SVG、PDF、PNG 与生成脚本重新同步（S1 两枚箭头、精简图注），QA 全 0 错误 | CI 步骤更新；目检 S1；同步后全套件零退化 |

## 3. 未处理项与下一步（按用户方向）

- **下一轮开发重点（用户指示）**：专业科研绘图能力 + 开源项目复用为主线；SciPilot / figure-compositor / K-Dense 三个已固定 SHA 的仓库进入最小实跑验证（#24/#37），以"开源优先、模块化复用"扩大可复用面。
- S2 能量景观偏小的视觉改进：独立视觉任务，与本轮数据正确性分开。
- Illustrator 实机、宿主触发：沿用未验证标注（#14/#20）。
- 本轮 PR 合并前请在 GitHub 留正式 Review 批准记录。

## 4. 复现命令（仓库根，输出目录须为全新）

```bash
python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out audit_r1_legacy
python -B tests/regression/figure_r1_checks.py skills/draw-nature-figures --out audit_r1_gate --gate
python -B tests/regression/figure_r2_checks.py skills/draw-nature-figures --out audit_r1_data
python -B tests/regression/figure_r3_checks.py skills/draw-nature-figures --out audit_r1_semantics
python -B examples/r1/run_all.py --out audit_r1_examples_new
python -B examples/r1/run_all.py --out ../review_outside_new
```
