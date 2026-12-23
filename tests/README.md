# Tests

| 目录 | 内容 | 运行 |
|---|---|---|
| `benchmark/` | 固定基准：10 个固定样例 + 8 项任务，输入哈希与期望固定，不得退化 | `python -B tests/benchmark/nature_figure_benchmark.py --out bench_run --baseline skills/draw-nature-figures/scripts/check_svg.py --candidate skills/draw-nature-figures/scripts/qa_svg.py` |
| `regression/` | 独立回归（21 项审核回归）、扩展验证、数据对照 | `python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out regress_run` |
| `blind/` | 盲测变体生成与评分（答案在 expected.json，检查器不读取） | `python -B tests/blind/make_variants.py blind_run` |

规则：
- 输出目录必须是全新目录；脚本只在其中创建测试文件。
- 不得以删除失败用例代替修复；接口变更须附等价证据。
- `regression/` 中的审核回归针对技能内部 API（`qa_svg.Document`、`plot_data.prepare` 等），修改这些 API 必须同步更新断言并说明。
- 需要 Inkscape 的用例在无 Inkscape 环境会跳过或降级；CI 的 Linux 与 Windows runner 都安装 Inkscape。
