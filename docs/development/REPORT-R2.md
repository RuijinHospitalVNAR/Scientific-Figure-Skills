# 交付报告 — Scientific-Figure-Skills v2.0-R2（第二轮独立复审返修）

日期 2026-12-24 · 分支 `r2/v2.0-R2` · 基线：`main` @ `c283b4d`（PR #26 合并后的 R1）· 复审单与证据：`docs/review/`（`Scientific_Figure_Skills_v2.0-R1_复审与返修单.md`、`figure_r1_evidence.json`、`figure_r1_checks.py`）

## 1. 结果总览

| 验收项 | 结果 |
|---|---|
| 复审专项检查（含 `--gate` 故障注入） | **12/12 PASS**（返修前 10/12 FAIL） |
| 旧 21 项独立回归 | 21/21 PASS（零退化） |
| 数据对照 | 13 项全 PASS（零退化） |
| 盲测变体 | 检出 5/5，误报 0/8 |
| 固定基准 | candidate `{B:5, G:5, invalid:0}` |
| 完整示例复现 | `ok=true`、12 个 SVG 0 QA 错误、原版/新版对照一致、工作树保持干净 |
| DejaVu 受限字体环境（模拟 Linux） | S1/S2/M2a/M2/D1 全部 0 错误（复审测得的 M2a 2 错误、S2 1 警告已消除） |

## 2. 逐项修复

| 编号 | 修复 | 验证 |
|---|---|---|
| R2-01 组图写盘 | 写盘前对全部输出路径做解析路径与 `os.path.samefile` 同一性检查，冲突 exit 2 不写；读入记录哈希、写出后复查 | compose_input PASS（输入字节不变、rc=2） |
| R2-02 重复行/缺分组 | 无技术列时同实验同剂量多行 → 计算前 `needs_confirmation`；空分组键显式排除并记录 | duplicates→declined；missing_group→ok 且 exclusions≥1 |
| R2-03 命中字段 | 删除二值列回退；qc_pass 不再触发 †/hit_state | qc_flag→ok 无命中标注；flag_control（screen_hit）仍正常 |
| R2-04 丰度 | 计数列含小数 → 计算前确认；标签按值格式化（不再 `int()` 强转） | fraction→declined |
| R2-05 单位 | `--unit` 只进纵轴；横轴仅剂量列名/`--dose-unit` | units→"Signal (nM)" 且 "Dose" 无 nM |
| R2-06 门控 | run_all 检查全部步骤 rc、E1 状态、M1 校验、产物清单；make_r1_figures 检查组图 rc；CI 增完整复现+故障注入+工作树检查 | gate→rc=1 且 ok≠true；正常复现 ok=true |
| R2-07 歧义列 | 未分配歧义列在实验/剂量组内取值变化 → 计算前确认；`--independent` 后出两条曲线 | replicate→declined；指定后 ready |
| R2-08 图例 | 仅一组时不 `add_artist`（消除自重叠） | single_run→ok（QA 0 错误） |
| R2-09 缺字段 | suggest 空角色守卫；返回可解析 JSON、exit 2 | missing_role→declined |
| R2-10 脚注 | 删除行内重复说明；脚注行距 26→34 | 双引擎 0 重叠 |
| R2-11 目录 | 合成输入写入产物目录；`--inputs`；工作树干净 | 复现后 `git status --porcelain` 为空 |

附加（复审 §3 发现的跨平台偏差）：matplotlib 改为 DejaVu-first（排版字体与 SVG 主字体在全平台一致）；`measured_wrap` 在 300 DPI 测量（修正 110 DPI 小字号提示量化导致的导出后超宽）。

## 3. 未处理项（如实标注）

- §4 建议：S1 β 链箭头简化、S2 能量景观布局调整、M2b 处理说明移出图面——本轮完成 S1 图注合并与 M2a 说明精简，其余属视觉建议，留待下轮与人工确认一起处理。
- Illustrator 实机、宿主触发、figure-compositor/SciPilot/K-Dense 最小实跑：仍未验证（沿用 #14/#20/#24）。

## 4. 复现命令（仓库根，输出目录须为全新子目录）

```bash
python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out audit_r1_existing
python -B tests/regression/figure_r1_checks.py skills/draw-nature-figures --out audit_r1_edges --gate
python -B examples/r1/run_all.py --out audit_r1_examples
git status --porcelain   # 期望为空
```

新版 S1、S2、M2 最终尺寸预览见 `examples/r1/`（由 `make_r1_figures.py` 重新生成）与本 PR 描述。
