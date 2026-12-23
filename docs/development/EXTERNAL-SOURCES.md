# 外部能力来源清单

## R1（2026-12-23，开源优先策略）补充

此前 T1 期"GitHub `git ls-remote` 被重置（无法克隆运行）"的结论**已修正**：只是 git 协议/域名直连被重置，`codeload.github.com` 整仓 zip 与 `api.github.com` 元数据均可达。R1 已实际获取五个仓库源码并固定 commit（逐 blob 与 HEAD 树比对 exact_match），完成模块级实测调研：**见 `bench/r1/survey/MODULE-SURVEY.md`**；许可证与版权声明见技能包内 `THIRD_PARTY_NOTICES.md`。已正式纳入的第三方模块（全部经固定基准 5/5+5/5、21 项审核回归、12 项扩展验证）：

| 纳入项 | 版本/commit | 许可证 | 位置与用途 |
|---|---|---|---|
| svgelements | 1.9.6 | MIT（© 2019 meerk40t） | `scripts/_vendor/svgelements/`：路径精确 bbox/轮廓、transform 解析 |
| Research Skills `validate_fonts.py` | v0.14.2 @ `20e020cf` | BSD-3-Clause（© 2026 Seyed (Yahya) Shirazi） | `scripts/_vendor/rs_validate_fonts.py`（仅 import 回退改动）：期刊最小字号校验 |
| Research Skills 调色板检查函数 | 同上 | 同上 | `scripts/_vendor/rs_palette.py`（摘取 5 函数，去 lxml 依赖）：`--check-palette` |
| Scientific-Svg-Redraw | `ae2a9e8b` | **无许可证** | **不纳入代码**，仅文档层面参考其 Illustrator 风险清单语义 |
| figure-compositor（MIT @ `4217bb58`）、SciPilot（MIT @ `43098ddb`）、K-Dense scientific-visualization（MIT @ `e4e38c16`） | 已固定 SHA | MIT | **待实跑验证清单**（MODULE-SURVEY.md §3.4），验证通过前不纳入 |
| "Scientific-Visualization" 独立仓库 | GitHub API 404 | — | 不存在同名独立仓库；实为 K-Dense scientific-agent-skills 内的技能 |

自研保留模块及开源方案无法覆盖的具体原因（原则 5）见 MODULE-SURVEY.md §4。下方 T1 表为 v2.0 期历史记录，其中"无法克隆运行"等表述以本节为准。

---

# 外部能力来源清单（T1，v2.0 期历史记录）

访问方式（历史）：GitHub `git ls-remote` 被重置（无法克隆运行）；`raw.githubusercontent.com` 可经 WebFetch 读取单文件。版本号以仓库元数据或文件内声明为准，无法固定提交号。网络请求仅在开发期读取公开文件，技能运行时不访问网络、不出境数据。

| 来源 | 许可 / 版本 | 实际做了什么 | 决定 | 本地替代 / 保留声明 |
| --- | --- | --- | --- | --- |
| SciPilot Figure（Haojae/scipilot-figure-skill） | MIT，Copyright 2026 Haojae；SKILL.md 未标版本 | 读取 SKILL.md、LICENSE、`scripts/profile_data.py`；**实际运行** profile_data.py 于合成 binding.csv（副本在 `bench/scratch/ext/scipilot/`，仅试验用，未装入技能） | **不复用代码**。它把 run/well 识别为 ordinal、sample 识别为 unknown，建议“箱线+stripplot”或“拆 24 个面板”，不区分技术复孔与独立实验；“两连续变量→散点+回归”与 D1 的不拟合要求冲突 | 采纳两条思路：选图前先问“论证目标”；维护一份主动拦截清单（写入 `references/data-plotting.md`）。配色沿用本项目 |
| Research Skills · Figures（neuromechanist/research-skills, plugins/figures） | BSD-3-Clause，plugin.json v0.14.2 | 仅读到 plugin.json：含 svg-primitives（mm 精确、auto-fit 文字、edge-snapped 箭头）、figure-qa（几何/字体检查、OCR） | **未验证，不集成**；记录需求 | `qa_svg.py` 自行实现文字范围、箭头尖端到目标边界、图层组合后 ID/引用重写 |
| Scientific Visualization（K-Dense-AI/scientific-agent-skills） | MIT，SKILL.md v1.4（2026-10-01） | 读取 SKILL.md 守则：不静默连接缺失观测；对数轴需声明 0/负值处理；区分 missing/zero/censored；`svg.fonttype=none` 保留可编辑文字 | **采纳规则，不集成代码** | 规则写入 `references/data-plotting.md`（D2 不补线、D1 零对照离轴、D3 ND）；期刊参数仍单独核对，不声称合规 |
| Figure Compositor（chinure/figure-compositor） | 许可未读到（README/SKILL 未含） | 读取 SKILL.md：以栅格（PIL）为主，含 `--vector-output`、期刊宽度表（Nature 183 mm 等）、按裁剪纵横比分配网格 | **未验证，不集成** | `compose_svg.py` 独立实现：固定物理宽度、等高或相对宽度、纵横比保持、嵌套 svg、ID 前缀改写；不采用其期刊尺寸表 |
| Scientific SVG Redraw（ShiweiWu-545） | 未读到许可 | 读取 README：栅格图手工重绘为 SVG，附 svg_primitives.py 与 ai_svg_check.py（Illustrator 兼容检查） | **暂缓**（任务书：首版仅处理已有 SVG，图片重绘留到下一轮） | — |
| Bioicons（duerrsimon）与 Scientific Schematics（K-Dense） | 未评估 | 未访问 | **暂缓**；后续逐素材记录作者与许可，默认不向第三方上传未发表材料 | — |

比较方法记录：SciPilot 与本地 `plot_data.py` 使用同一输入 binding.csv。SciPilot：不可编辑建议文本、依赖 numpy/pandas/scipy、运行约 2 s、建议不适合复孔结构；本地：输出 JSON 建议 + 派生表 + 可编辑 SVG/PDF/PNG，依赖 pandas/matplotlib，运行约 6 s，处理记录可追溯到具体单元格。
