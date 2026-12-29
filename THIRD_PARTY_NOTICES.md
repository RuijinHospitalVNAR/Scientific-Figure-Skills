# Third-Party Notices（v2.0-R6）

第三方组件的版本、许可证、测试结果和文件校验值见 [依赖清单](third_party/manifest.json)。

## 1. svgelements

- 路径：`scripts/_vendor/svgelements/`（`svgelements.py`、`__init__.py`，未修改源文件）
- 版本：1.9.6（PyPI wheel `svgelements-1.9.6`）
- 来源：https://github.com/meerk40t/svgelements （commit 证据见 bench/r1/survey/runs/github_versions.json）
- 许可证：MIT。版权声明（原文，见 `scripts/_vendor/svgelements/LICENSE`）：

  Copyright (c) 2019 meerk40t

  Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

  The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

- 用途：SVG 路径（弧线/贝塞尔）精确包围盒与轮廓采样、transform 矩阵解析。本技能对 `S/s`、`T/t` 平滑命令先展开为显式 `C/Q` 后再调用（规避上游反射控制点缺陷，见 MODULE-SURVEY.md §2）。

## 2. Research Skills — figures 插件（部分文件 vendor）

- 来源：https://github.com/neuromechanist/research-skills ，`plugins/figures`，插件版本 v0.14.2，固定 commit `20e020cf9706edaa74c5d97ea3eea5047398d7be`（main，2026-12-22）
- 许可证：BSD-3-Clause。版权声明（原文，见 `scripts/_vendor/LICENSE-research-skills.txt`）：

  Copyright (c) 2026, Seyed (Yahya) Shirazi

  Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met: （……完整三条款文本见上述 LICENSE 文件……）
  THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. …

- Vendor 文件与改动：
  1. `scripts/_vendor/rs_validate_fonts.py` ← `plugins/figures/skills/scientific-figure/scripts/validate_fonts.py`。
     改动：仅将 `from lxml import etree` 替换为 lxml / 标准库 `rs_xml_compat` 双导入；验证逻辑未改动。
  2. `scripts/_vendor/rs_palette.py` ← `plugins/figures/agents/figure-qa-scripts/check_svg.py` 中
     `_hex_to_rgb`、`_rgb_distance`、`_is_near_gray`、`_extract_fill_stroke_colors`、`_palette_compliance` 五个函数。
     改动：去除 lxml/theme_lib 依赖，改为显式十六进制白名单入参；函数体逻辑未改动。
  3. `scripts/_vendor/rs_xml_compat.py`：本技能自研的 stdlib ElementTree→lxml 子集适配层（非第三方代码）。

- 用途：期刊最小物理字号校验（`typography.journal_minimum_check`）与个人调色板合规审计（`--check-palette`）。

## 3. 运行时依赖（不随技能分发，由宿主环境提供）

| 包 | 用途 | 许可证 |
|---|---|---|
| SciPy（按需加载） | 层次聚类和树状图，实测 1.17.0，未随包分发 | BSD-3-Clause |
| fontTools | 文字度量引擎 | MIT（BSD-3-Clause 兼容） |
| matplotlib（可选） | 数据图生成 | PSF/BSD 风格 |
| pandas（可选） | 数据表读取 | BSD-3-Clause |
| Inkscape（可选外部程序，GPL-3.0+） | PDF/PNG 导出、渲染实测回退 | 以独立进程调用，不链接其代码，本技能不分发 |
| PyMuPDF、Pillow（可选） | 导出校验 | AGPL-3.0 / HPND；仅校验脚本可选使用 |

## 4. 明确不纳入

- Scientific-Svg-Redraw（无许可证文件）：仅文档层面参考其 Illustrator 风险清单语义，未复制任何代码。
- figure-compositor 与 SciPilot 已完成最小实跑，仅作为参考，未分发代码。结果见 [R5 报告](docs/development/REPORT-R5.md)。

## 5. K-Dense scientific-visualization

- `skills/draw-nature-figures/assets/kdense/`（commit `e4e38c16181e688f379e7fbe287a9fae882b447d`）：复用 [nature.mplstyle](https://github.com/K-Dense-AI/scientific-agent-skills/blob/e4e38c16181e688f379e7fbe287a9fae882b447d/skills/scientific-visualization/assets/nature.mplstyle)，随附 [LICENSE.md](skills/draw-nature-figures/assets/kdense/LICENSE.md)（MIT，Copyright (c) 2025 K-Dense Inc.）。
- `skills/draw-nature-figures/scripts/_vendor/kdense/`（commit `cf1d86a151032053f89089b79f24642240b754cb`）：原样复用 `assets/publisher_profiles.json`、`assets/color_palettes.py`、`scripts/_common.py`、`scripts/palette_audit.py`、`scripts/style_presets.py` 及 [LICENSE.md](skills/draw-nature-figures/scripts/_vendor/kdense/LICENSE.md)（MIT，Copyright (c) 2025 K-Dense Inc.），经 `scripts/journal_presets.py` 提供 Nature / Science / Cell / PNAS 期刊规划预设、色盲友好调色板及 WCAG 2.2 / CIE L* 灰度审计。各期刊快照仅作规划起点，不代表期刊官方合规认可；详见 [R7 调研报告](docs/development/MODULE-SURVEY-R7.md)。
