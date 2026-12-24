# 交付报告 — Scientific-Figure-Skills v2.0-R3（第三轮独立复审返修）

日期 2026-12-24 · 分支 `r3/v2.0-R3` · 基线：`main` @ `11af42d`（PR #38 合并后的 R2）· 复审单与证据：`docs/review/`（`Scientific_Figure_Skills_v2.0-R2_复审与返修单.md`、`figure_r2_evidence.json`、`figure_r2_checks.py`）

## 1. 结果总览

| 验收项 | 结果 |
|---|---|
| 复审专项 17 项（figure_r2_checks） | **17/17 PASS**（返修前 13 FAIL） |
| 上一轮 12 项专项（figure_r1_checks） | 12/12 PASS（零退化） |
| 21 项独立回归 | 21/21 PASS（零退化） |
| 数据对照 | 13/13 PASS（role_stability 断言按 R3-03 新契约更新：independent 角色现为列名列表） |
| 盲测 / 固定基准 | 5/5 检出、0/8 误报；candidate `{B:5, G:5, invalid:0}` |
| 完整复现（仓库内 + 仓库外各一） | 双双 `ok=true`、0 QA 错误、工作树干净；仓库外清单以本轮输出目录为基准（R3-07） |
| DejaVu 受限字体 QA | S1/S2/M2a/M2/D1 全部 0 错误 |

## 2. 逐项修复

| 编号 | 修复 | 验证 |
|---|---|---|
| R3-01 写盘保护 | 输出名逐字使用（`Fig.1` → `Fig.1.svg`，不再 `with_suffix` 剥离）；写出前对全部 5 个计划路径做解析路径 + `os.path.samefile` 同一性检查，冲突 exit 2 不写盘；输入哈希在读入时记录（摘要永远登记原始输入） | input_collision PASS（输入不变、rc=2）；names PASS（两套图并存） |
| R3-02 命中判定 | `flag_candidate()`：排除 qc 前缀与泛用 `_flag` 后缀；多个候选冲突 → 计算前确认；`--flag` 显式指定优先且不受列序影响 | qc_flag/qc_pass 无标注；explicit/reordered→stop；manual_hit→仅 b |
| R3-03 独立实验 | `--independent` 支持多列 → 组合实验标识（`run · donor`），每个组合独立成线，不再取首项静默合并；同一孔位重复记录 → 计算前确认 | two_donors PASS（6 行、dose1=[10,90]）；duplicate_well→stop |
| R3-04 行级追溯 | 分组/实验/剂量任一键缺失 → 显式排除并记录行号原因（不再被 groupby 静默丢弃，缺失剂量绝不改 0） | null_run/null_dose PASS（exclusions 含 row 2） |
| R3-05 计数语义 | 负数/非有限计数 → 计算前拦截（显式 `--count` 同样校验）；百分比类列名（pct/percent/ratio）→ 确认；缺失计数 → 显式排除；图注措辞使用实际列名 | negative/percent→stop；missing_reads→ok+exclusions |
| R3-06 缺字段 | 每种图型校验全部必需字段并指名缺失项与可用参数（paired 缺 subject、dose-response 缺剂量不再崩溃） | paired_no_id/no_dose→needs_confirmation 且指明字段 |
| R3-07 复现路径 | 清单以本轮输出目录为相对基准；仓库外 `--out` 正常产出 RUN_REPORT | 仓库内/外双目录 ok=true |
| R3-08 CI/文档 | 工作树检查改为显式断言（非空即 exit 1）；README 状态更新 | CI bash 步骤更新 |
| §4 图面 | S1 前片 3 枚同向箭头减为 2 枚（避免误读为三个单元）；D 图图注精简（保留对数轴/零对照/单孔环/来源声明，实验结构方法论移至 summary 日志） | 双引擎 0 错误；目检确认 |

## 3. 未处理项（如实标注）

- S2 卡片高度与能量景观尺寸、M2b 说明进一步外移：§4 建议，留待与人工图面复核一起处理。
- SciPilot / figure-compositor / K-Dense / Illustrator 实机 / 宿主触发：仍未验证（沿用既有 Issues）。
- PR 正式评审记录：本轮继续在 PR 页面请求人工批准后合并。

## 4. 复现命令（仓库根，输出目录须为全新）

```bash
python -B tests/regression/figure_r1_checks.py skills/draw-nature-figures --out review_previous --gate
python -B examples/r1/run_all.py --out review_examples
python -B tests/regression/figure_r2_checks.py skills/draw-nature-figures --out review_new
python -B examples/r1/run_all.py --out ../review_outside
```
