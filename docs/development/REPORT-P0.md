# 交付报告 — P0 多期刊规格预设、统一调色板与无障碍审计（R7 开源重调研落地）

日期：2026-12-29 · 分支：`feat/p0-journal-presets` · 基线：`main` @ `72821db` · 开源模块调研证据：[MODULE-SURVEY-R7.md](MODULE-SURVEY-R7.md)

## 1. 开源重调研与模块复用结果

对 5 个目标开源项目（`K-Dense-AI/scientific-agent-skills`、`neuromechanist/research-skills`、`Haojae/scipilot-figure-skill`、`chinure/figure-compositor`、`ShiweiWu-545/Scientific-Svg-Redraw`）重新拉取最新源码并完成逐模块实测：

- **直接原样 vendor（MIT，`cf1d86a1`，6 个文件全部通过 `tools/check_third_party.py` SHA-256 校验）**：
  - `skills/draw-nature-figures/scripts/_vendor/kdense/assets/publisher_profiles.json`
  - `skills/draw-nature-figures/scripts/_vendor/kdense/assets/color_palettes.py`
  - `skills/draw-nature-figures/scripts/_vendor/kdense/scripts/_common.py`
  - `skills/draw-nature-figures/scripts/_vendor/kdense/scripts/palette_audit.py`
  - `skills/draw-nature-figures/scripts/_vendor/kdense/scripts/style_presets.py`
  - `skills/draw-nature-figures/scripts/_vendor/kdense/LICENSE.md`
- **深化复用已有 vendor 模块（BSD-3-Clause，`20e020cf`）**：
  - `rs_validate_fonts.py` 在 `qa_svg.py` 正式接通 `--journal nature|science|cell|pnas|personal`；
  - `rs_palette.py` 在 `qa_svg.py` 接入统一多预设允许色表。
- **不纳入/参考**：`SciPilot` 与 `figure-compositor` 保持 `reference-only`；`Scientific-Svg-Redraw` 经复查仍无 LICENSE（`license: null`），严格维持 `not-included`，未复制任何代码。

## 2. P0 核心变更

1. **统一适配层 `scripts/journal_presets.py`（Single Source of Truth）**：
   - 统一维护 `personal`、`nature`、`science`、`cell`、`pnas` 规划预设（栏宽 mm、推荐/最大高度、最小字号校验阈值、面板标签大小写 `a,b` vs `A,B`、字体模式 `reproducible` / `journal`）。
   - 彻底合并此前分散在 4 处的调色板定义，提供 `personal`、`personal_4` 以及 K-Dense 11 套色盲友好调色板（`okabe_ito_on_white`、`tol_muted`、`tol_bright` 等），接入 WCAG 2.2 背景对比度 + CIE L\* 灰度可区分度审计。
2. **全脚本链接入（100% 向后兼容）**：
   - `qa_svg.py`：新增 `--journal`、`--strict-journal`、`--palette`、`--audit-accessibility`，生成 `journal_check`、`accessibility` 报告块及 `font_below_journal_min` / `journal_width_exceeded` / `journal_height_exceeded` / `low_contrast_color` findings。
   - `bio_plot.py` / `bio_advanced.py`：新增 `--journal`、`--column`、`--width-mm`、`--palette`、`--font-mode`、`--lang`，支持精确按期刊单/双栏宽度和大小写标签出图，并在 `summary.json` 记录调色板无障碍审计摘要。
   - `plot_data.py`：新增 `--journal`、`--column`、`--palette`、`--font-mode`，默认行为与 4 参数内部接口保持不变。
   - `compose_svg.py`：新增 `--journal`、`--column`，自动推导目标期刊宽度与面板标签大小写（显式参数优先）。
   - `nature_svg.py`：新增 `Figure.from_journal(...)`，支持显式 `mm` 物理尺寸输出，消除无单位画布导致的 `root_scale_uncertain` 隐患。
3. **治理与文档同步**：
   - 同步 `README.md`、`CHANGELOG.md`、`THIRD_PARTY_NOTICES.md`、`skills/draw-nature-figures/THIRD_PARTY_NOTICES.md`、`SKILL.md`、`references/visual-spec.md`、`references/qa.md`、`agents/openai.yaml`（统一 Illustrator 实机未验证口径）及 `.github/workflows/ci.yml`。

## 3. 验证与未验证项

- **已本地验证**（Python 3.12 + FontTools 4.69.1 + Matplotlib 3.11.2 + pandas 3.1.2 + PyMuPDF 2.3 + Pillow 13.0.0 + SciPy 1.18.1）：
  - `tools/check_third_party.py`：9 条记录、14 个文件哈希全部一致（`ok: true`）。
  - `tests/regression/test_p0_journal_presets.py`：6/6 PASS（覆盖预设规格、WCAG/灰度审计、`qa_svg --journal --strict-journal`、`bio_plot --journal cell/science`、`plot_data --journal nature --palette okabe_ito_on_white`、`compose_svg --journal science`、`Figure.from_journal`）。
  - 全套既有基准与回归零退化：固定基准 5/5+5/5、v2.0 回归 21/21、数据控制 13/13、盲测 5/5 检出 0/8 误报、R1/R2/R3 专项（11/17/13 项）、R5（4 组）与 R6（4 组）。
- **未验证项**：本机无 Inkscape，未本地运行 `verify_qa_extended.py` Inkscape 分支与 `Figure.export`（需依赖双平台 GitHub Actions CI）；Adobe Illustrator 实机导入与编辑仍为**未验证**。
