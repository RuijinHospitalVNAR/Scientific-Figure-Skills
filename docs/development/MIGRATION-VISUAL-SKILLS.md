# 科研视觉、PPT 与动画技能迁入记录（去芜存菁）

- **日期**：2026-12-30
- **来源仓库**：`RuijinHospitalVNAR/Academic-skills-and-plugin-development`（原 `protein-drug-design-plugin/skills/`）
- **目标分支**：`feat/visual-ppt-skills-migration`

## 迁入清单（6 项）

| 技能名 | 在本仓库的定位与边界 | 适配改动 |
|---|---|---|
| `bizard` | 798 例生物医学图型选型参考与灵感库 | 新增边界声明：定量数据图、生信图与矢量机制图由本仓库主力 `draw-nature-figures` 执行 |
| `giiisp-scientific-image-generation` | AI 概念草图、封面图与 TOC 示意图辅助 | 新增科学红线声明：**严禁用于定量数据图或替代真实实验图** |
| `visual-deck-builder` | 学术汇报与答辩 PPT 构建主力 | 清理 `__pycache__`，保持完整脚本与参考文档 |
| `nature-paper2ppt` | 论文转中文学术 PPTX | 解耦原 `../nature-shared/core/terminology-ledger.md` 跨仓库相对引用 |
| `nature-image2ppt` | 截图 / 扫描 PDF / 图页重构为可编辑 PPTX | 清理 `__pycache__` |
| `manim-agent` | 数学/分子机制动态演示视频 | 保持原样 |

## 明确剔除项（去芜存菁）

- **`nature-figure`（34.7 MB）**：不整包迁入。其主体为 34 MB 静态示例 PNG，且核心绘图、多期刊预设、色盲/灰度审计与 SVG QA 能力已由本仓库自研的 `draw-nature-figures` 全面超越。
- **`practical-course-producer`**：面向课程视频制作，与科研视觉主线偏离，已在源仓库归档。

## 未验证项声明

- 新迁入的 PPT/动画技能（`visual-deck-builder`、`nature-paper2ppt`、`nature-image2ppt`、`manim-agent`）的端到端外部渲染（如 PowerPoint / LibreOffice / Manim 实机导出）在本分支仅完成了目录解耦与 Python 语法编译检查，端到端实机渲染标记为**未验证**，后续在独立 PR 中逐步纳入自动化回归。
