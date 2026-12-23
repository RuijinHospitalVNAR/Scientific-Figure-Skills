# AGENTS.md — Scientific-Figure-Skills

本文件是本仓库对所有人和 AI 代理的统一工作约定。目标：把技能建成**专业科研绘图集成平台**——开发精力集中在生物医学专业性、科研表达准确性和个人视觉风格，底层通用绘图技术优先复用成熟开源生态。

## 1. 核心原则

1. **开源优先、模块化复用**：实现任何通用能力（SVG 几何、路径求交、字体度量、组图合成、调色板审计…）前，先调研并**实际获取源码**做最小实测；成熟库直接调用或 vendor，已验证的脚本/参考文档优先复用，用适配接口统一调用方式与视觉风格。
2. **不因单一功能不符放弃整个项目**：一个模块不满足需求时，仍要评估该项目其他模块的复用价值。
3. **专业能力自主扩展**：只有当现有开源实现无法满足**具体**需求时才自研，并在 `docs/development/` 或 PR 中写明无法替代的原因与实测证据。
4. **科学准确性优先于美观**：不拟合、不推导未测得的亲和力/功能；区分假设与测量；零、缺失、未检出（ND）分别处理；单位与数据来源必须显式，未知就写"未指定"，绝不虚构。
5. **主分支稳定**：`main` 只接受通过独立审核与全量测试的版本；候选功能一律走分支 + Pull Request，未经审核不得发布为正式版本。

## 2. 目录结构

```
skills/draw-nature-figures/   可安装技能包（SKILL.md、scripts/、references/、assets/、scripts/_vendor/ 第三方）
tests/benchmark/              固定基准（nature_figure_benchmark.py，输入哈希与期望固定）
tests/regression/             独立回归（21 项审核回归、扩展验证、数据对照）
tests/blind/                  盲测变体生成与评分
examples/                     示例输入与成品（v2.0-baseline 与 r1）
docs/task-brief/              原始研发任务书
docs/review/                  独立审核报告、证据、核查清单
docs/development/             开发日志、交付报告、模块调研
third_party/                  第三方依赖清单（manifest.json）与许可证副本
tools/                        仓库工具（第三方清单校验等）
.github/workflows/            CI（Windows + Linux）
```

## 3. 开源依赖管理（必须遵守）

- 引入任何第三方代码/数据前：记录**来源 URL、固定 commit 或包版本、许可证、版权声明、本地路径、实测证据**。
- 纳入即登记 `third_party/manifest.json`（机器可读），并把许可证全文放入 `third_party/licenses/` 或保留在 vendor 目录内；顶层 `THIRD_PARTY_NOTICES.md` 汇总。
- **只有通过实际测试的模块才可标记 `status: included`**；未完成实跑的标记 `pending-verification`，无许可证的标记 `not-included` 且不得复制代码。
- 修改 vendor 代码必须在文件头注明来源 commit 与本地改动；`python tools/check_third_party.py` 校验 vendor 文件哈希与 manifest 一致（CI 强制）。
- 发现上游缺陷（如 svgelements 的 `S/T` 反射控制点问题）时：在适配层规避并记录，不静默修改 vendor 源文件。

## 4. 科学与数据规范

- **按实验设计选图**：先识别独立实验单位；技术复孔在实验内合并，独立实验保持可见。
- **剂量轴**：正剂量按真实 log10 坐标，零对照独立槽位且永不与对数段相连；缺整档断线；不做 dodge。
- **命中/ND**：命中旗标显式解析 true/false/unknown，未知不高亮；零计数为"未检出"，无 rank。
- **来源与单位**：`--synthetic` 或 `--source` 才标注来源；单位未给就写"未指定"。
- **可追溯**：summary JSON 必须记录输入哈希、行号、排除原因、实际参数与可运行 reproduce 命令；QA 自检失败时退出非 0 并标记草稿。
- 示意图必须标注 schematic/hypothetical；模型名称、预测接触、能量景观不得暗示已测结果。

## 5. 代码与测试规范

- Python 3.10+，标准库优先；CLI 契约（命令名、`--json` 结构、`code` 名、退出码）保持向后兼容，改动须在 PR 中说明并提供等价证据。
- 新功能先加测试：固定基准不得退化；独立回归 21 项不得以删用例通过；新增独立探针放 `tests/regression/`。
- 提交前本地运行：
  ```powershell
  python -B tests/benchmark/nature_figure_benchmark.py --out bench_run --baseline skills/draw-nature-figures/scripts/check_svg.py --candidate skills/draw-nature-figures/scripts/qa_svg.py
  python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out regress_run
  python tools/check_third_party.py
  ```
- CI 必须在 Windows 与 Linux 双平台通过；Linux 需安装 `fonts-liberation`、`fonts-noto-cjk`、Inkscape 以覆盖字体与渲染差异。
- 不使用会破坏可复现性的网络请求于测试中；所有 fixture 由脚本生成或随仓库提交。

## 6. 分支、审核与发布

- `main`：稳定基线。所有变更经 Pull Request，CI 全绿 + 至少一名审核人批准后方可合并。
- 分支命名：`r1/v2.0-R1`、`fix/<issue>`、`feat/<topic>`。
- Issue 按严重程度使用标签：`severity:blocker`、`severity:should-fix`、`severity:suggestion`；审核发现的问题必须逐条登记并在 PR 中引用关闭。
- 发布版本须有：交付报告、基准与回归结果、第三方清单校验、未验证项清单。

## 7. 文档规范

- 面向用户/审核者的说明用中文；代码、标识符、命令保持英文。
- 文档断言必须有实测依据；未验证（如 Illustrator 实机导入）必须显式标注"未验证"。
- 每次交付更新 `CHANGELOG.md` 与 `docs/development/` 下的报告。
