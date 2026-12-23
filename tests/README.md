# Tests

| 目录 | 内容 | 运行 |
|---|---|---|
| `benchmark/` | 固定基准：10 个固定样例 + 8 项任务，输入哈希与期望固定，不得退化 | `python -B tests/benchmark/nature_figure_benchmark.py --out bench_run --baseline skills/draw-nature-figures/scripts/check_svg.py --candidate skills/draw-nature-figures/scripts/qa_svg.py` |
| `regression/` | 独立回归：21 项审核回归、12 项扩展验证（Inkscape 引擎/逆映射/缺字回退/事务修复）、14 项数据对照 | `python -B tests/regression/figure_v20_regression.py skills/draw-nature-figures --out regress_run` |
| `blind/` | 盲测变体生成与评分（答案在 expected.json，检查器不读取） | `python -B tests/blind/make_variants.py blind_run && python -B tests/blind/score.py blind_run skills/draw-nature-figures/scripts/qa_svg.py` |

技能目录可用环境变量 `SKILL_DIR` 覆盖（默认 `skills/draw-nature-figures`）。`SKIP_INKSCAPE=1` 时跳过依赖 Inkscape 的扩展用例（CI 在 Windows 安装失败时自动设置）。

规则：
- 输出目录必须是全新目录；脚本只在其中创建测试文件。
- 不得以删除失败用例代替修复；接口变更须附等价证据。
- 审核回归针对技能内部 API（`qa_svg.Document`、`plot_data.prepare` 等），修改这些 API 必须同步更新断言并说明。
- CI 在 Windows 与 Linux 上运行全部测试；Linux 安装 `fonts-liberation`、`fonts-noto-cjk`、Inkscape 覆盖字体与渲染差异。
