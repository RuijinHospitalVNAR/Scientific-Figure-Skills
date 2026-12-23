# Third-Party Notices

本仓库当前（v2.0 基线）**未纳入任何第三方代码**；技能运行时依赖由宿主环境提供，参考项目仅做思路借鉴，未复制代码。

## 运行时依赖（不随仓库分发）

| 包 / 程序 | 用途 | 许可证 |
|---|---|---|
| fontTools | 文字度量引擎 | MIT |
| matplotlib | 数据图生成（可选） | PSF/BSD 风格 |
| pandas | 数据表读取（可选） | BSD-3-Clause |
| PyMuPDF | 导出校验（可选） | AGPL-3.0 |
| Pillow | 图像校验（可选） | HPND |
| Inkscape（外部程序） | PDF/PNG 导出、渲染实测回退（可选） | GPL-3.0+（独立进程调用，不链接不分发） |

## 参考项目（仅思路借鉴，未复制代码）

| 项目 | 许可证 | 说明 |
|---|---|---|
| SciPilot Figure Skill（Haojae/scipilot-figure-skill） | MIT | v2.0 期做过最小试验，未复用代码 |
| Research Skills · Figures（neuromechanist/research-skills） | BSD-3-Clause | v2.0 期仅读说明，未集成 |
| Scientific Visualization（K-Dense-AI/scientific-agent-skills） | MIT | 采纳规则，未集成代码 |
| Figure Compositor（chinure/figure-compositor） | MIT | 未验证，未集成 |
| Scientific SVG Redraw（ShiweiWu-545/Scientific-Svg-Redraw） | 无许可证文件 | 仅文档层面参考风险清单语义，未复制代码 |

R1 返修版在分支 `r1/v2.0-R1` 引入经实测的第三方模块（svgelements、Research Skills 部分函数），来源、版本与许可证见该分支的 `third_party/manifest.json` 与更新后的本文件。
