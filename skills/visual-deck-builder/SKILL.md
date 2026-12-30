---
name: visual-deck-builder
description: >-
  Build image-model-driven PPT decks from a user topic, source materials, papers, reports, notes, datasets, existing slides, or style references. Use when the user asks to create, redesign, package, or QA a PowerPoint deck where every slide should first be generated as a high-quality full-slide image and packaged into PPTX with manifests, previews, and evidence-backed QA. Layered editable reconstruction is optional and only used when explicitly requested.
  This is the general deck-building entry. Prefer narrower skills only when the request is specifically an academic/research PPT workflow, a prompt/method clinic, a sci-employee course/video wrapper, or a recurring Chronicle research/script loop.
---

# Visual Deck Builder

Create high-quality visual PPT decks from whatever the user supplies: a topic, a document, a paper, a folder of materials, a style reference, or existing slide images. The main workflow is **spec first, page-description driven, full-slide image first, then image-only PPTX packaging**:

```
input -> intent/source resolver
      -> generate_slide_spec.py: LLM outline (title + page_role + banana 9-field layout_profile per slide,
                                cover = title/subtitle/presenter only)
                                 -> LLM per-page description (density-floor body_text + layout_profile + extra_fields)
      -> visual_style_contract.json from the preset library (exact hex/fonts/percentages)
      -> independent Stylist pass refines extra_fields against the style contract (aesthetics only, no semantic change)
      -> banana-style per-slide image prompt (演讲者备注 excluded, anti-duplication/anti-floating-text guards) -> full-slide image
      -> slide 1 image locked as shared style-anchor reference for slides 2..N
      -> deck.json -> image-only PPTX
      -> preview + render manifest + QA report (content density/page-role diversity, style-contract compliance, formal-PPT-feel, template-overfit axes)
```

The deck is not a fixed "paper mode" or "topic mode". Route by the user input, but the default final slide is a complete full-slide image inside PPTX. Use layered editable reconstruction only when the user explicitly asks for editable PPT objects and accepts the extra QA loop.

## Boundary With Related PPT Skills

Treat this skill as the default entry for actual PPT/deck creation, redesign, packaging, or QA. Route away only when the user's request clearly matches a narrower asset:

- Use `research-ppt-generation` when the task is specifically an academic or research deck and needs paper/PDF-to-narrative planning, research audience structure, figure grounding, or academic template logic.
- Use `ppt-image-generation` when the user is asking for slide-image prompting strategy, image-model page briefs, route selection, or diagnosis of weak PPT image prompts, not for an end-to-end deck package.
- Use `sci-employee-ppt-making` only for the sci-employee wrapper: research training course pages, PPT-to-video,讲稿/字幕/配音闭环, or persona-specific teaching delivery.
- Use `chronicle-ai-ppt-open-source-research-loop` only for the recurring AI PPT open-source ranking/gallery loop.
- Use `chronicle-weekly-ai-deck-script` only to turn an existing image-based AI frontier deck into a clean page-ordered speaker script.

Do not create another PPT skill for a new deck style until this routing fails for at least two real tasks.

## Core Rules

1. Treat `slide_spec.json` as the source of truth for content, evidence, rendered image paths, and optional editable text metadata.
2. Use an actual raster image generation/editing backend for each full-slide page image. Do not draw target slides with SVG, HTML, Canvas, PIL, matplotlib, PPT shapes, or screenshots and call that image generation.
3. Every slide gets a full-slide rendered image with complete composition and intended page text. This image is the default delivery source.
4. The default final PPTX is image-only: one full-slide picture per slide, with no required editable text boxes.
5. Do not judge image-only decks with the editable reconstruction gate. Use `scripts/audit_image_only_deck.py` for the primary path.
6. Layered editable reconstruction is an opt-in route. Never place editable text directly on top of the same text already burned into an image layer.
7. Keep source-grounded decks source-grounded. If the input is a topic only, allow the model to create plausible structure, but mark unsupported examples/data as assumptions or omit specific claims.
8. Build image prompts from `page_description` plus `visual_style_contract.json`, not by dumping spec field names into a provider prompt. The spec remains the source of truth; the page description is the design-facing handoff.
9. Save reproducible artifacts: `slide_spec.json`, `visual_style_contract.json`, `prompts/`, `slides/`, `deck.json`, `render_manifest.json`, PPTX, previews, and QA notes.
10. Keep the public workflow centered on this skill's own input routing, source grounding, spec planning, full-slide image QA, packaging, and release gates. Treat any vendored composer utility as an implementation detail, not as the product identity.
11. Never write API tokens into skill files, manifests, logs, prompts, or final replies. Read tokens from environment variables only.
12. Never stretch a generated slide image to fit PPTX. For a `16:9` deck, the source slide image itself must be close to `16:9`; if a backend returns `1:1` or another wrong ratio, mark the slide as failed and regenerate with a native wide backend or stop for user choice.
13. For Giiisp-backed deck generation, default to `imageSize: "1K"` unless the user explicitly asks for high-resolution output. A `2K` pass is an optional final regeneration/upscale step after the slide has passed VLM review, not the first default generation step.
14. Lock a shared style anchor after slide 1. Generate slide 1 with no reference image. Once it passes the basic image checks, set `visual_style_contract.reference_image` to slide 1's rendered image path and generate every remaining slide with that image attached as `referenceImage`/`imageBase64` (Giiisp's `--reference-image`, `reference_role: style_reference`). This is a real image-to-image call, confirmed against the live Giiisp `/api/generate-async` endpoint (undocumented for that endpoint but functionally honored; attaching an image measurably slows the initial request, so use a longer request timeout, about 150-180s, whenever a reference image is attached). The reference image only carries palette/typography/card/icon/texture language; each slide's own composition, chart type, and text still come from that slide's `page_description`. This directly targets cross-slide style drift, which was the single biggest visible-inconsistency gap found when auditing against banana-slides' own reference-image-based generation.
15. User-authorized single-slide repair must also use true image-to-image editing when the backend supports it: attach the slide's current rendered image as the reference image and instruct the model to edit it in place, not regenerate from a blank prompt. Only fall back to text-to-image if the original rendered image file is missing.
16. Build `visual_style_contract.json` with `scripts/build_style_contract.py --preset <key>` from the preset library in `scripts/style_presets.py`, not as a hand-written short style label. A style contract must carry explicit hex colors, named fonts, and spacing/accent-usage percentages; a one-line adjective description ("clean, modern, blue and white") gets reinterpreted differently by the image model on every independent per-slide call and is a known source of cross-slide drift. Run `scripts/validate_style_contract_richness.py` before release; treat a `fail` status the same as any other blocking QA failure.
17. Write each slide's design brief as `extra_fields` (`visual_elements`, `visual_focus`, `layout_notes`, `speaker_notes`) instead of a single freeform paragraph. `scripts/build_slide_image_prompt.py` only feeds `visual_elements` + `visual_focus` + `layout_notes` into the image prompt; `speaker_notes` never reaches the image model. Freeform `page_description` remains a compatibility route for older decks written before this field existed, not the default for new decks.
18. Before the first image generation call, run `scripts/stylist_refine_slide.py` once per slide as an independent aesthetic-refinement pass: it takes the draft `extra_fields` plus the style contract and returns a refined version that adds concrete visual detail without changing semantics, required labels, or exact visible text. If it is blocked (no `DASHSCOPE_API_KEY`, network failure), proceed with the unrefined draft and note the skip; it is a quality enhancement, not a hard gate that blocks generation.
19. VLM review must judge `style_contract_compliance`, `formal_ppt_feel`, and `template_overfit` in addition to the original five axes. Pass `--style-contract visual_style_contract.json` to `scripts/semantic_review_dashscope.py` so the reviewer can compare the actual image against the contract's real hex/font/spacing values instead of guessing at general aesthetics.
20. Generate content with `scripts/generate_slide_spec.py` (topic -> outline -> per-page description, mirroring banana-slides' two-stage `get_outline_generation_prompt` + `get_page_description_prompt`), not by having the agent hand-write `body_text`/`extra_fields` ad hoc. Ad hoc hand-written content is a known source of two failure modes confirmed against a real generated deck: pages reduced to 3-5 isolated 2-4 character labels (banana's default density floor is 2-6 short phrases/sentences per page, `DETAIL_LEVEL_SPECS` in its `prompts.py`), and a cover page with no subtitle/presenter information (banana requires "title, subtitle, and presenter information" on page 1). Only fall back to hand-writing the spec when `DASHSCOPE_API_KEY` is unavailable, and in that case explicitly apply the density and cover rules below yourself.
21. Every slide carries both `page_role` and `layout_profile`. `page_role` is `cover`, `content`, `data`, `comparison`, `timeline`, `summary`, or `section_divider`; `layout_profile` must mirror banana-slides' 9-field template-analysis schema (`template_role`, `layout_structure`, `content_capacity`, `text_regions`, `image_regions`, `visual_density`, `style_keywords`, `color_palette`, `notes`). A deck is not a chain of infographics: with 4+ slides, at least one slide must be `page_role: content` (text-forward: bullet lists, paragraphs, two-column text — not a diagram), and no `page_role` other than `cover` may repeat 4+ times in a row. Run `scripts/validate_content_density_and_roles.py` before release and treat `fail` as blocking, `warn` as needing a human look.
22. Run `scripts/build_slide_image_prompt.py`'s built-in anti-drift guards seriously: exact_visible_text is a whitelist, not a repetition requirement (one label = one instance unless the spec explicitly asks for repetition); one logical step in a flow/decision/mechanism diagram must become exactly one visual node (never duplicate a same-named card to fill space); every piece of visible text must sit inside its owning card/node/title/legend region, never floating outside a shape or sitting on a connector line; icons must follow the style contract's `icon_style` exactly (no solid dots/badges/stickers substituting for a required line-art icon style). These were added after a real repair failure (duplicated "生成候选版" card, floating "复查通过才替换" text, solid-dot lock icon) and must not be weakened.
23. When repairing a slide with true image-to-image editing, explicitly tell the model the reference image may itself contain the defects the critic listed and must not be preserved just because they appear in the reference (`repair_visual_deck.py`'s `build_guarded_repair_prompt`). Editing "in the style of the reference" does not mean copying its mistakes.
24. Distinguish an authentication/access-code blocker (401, invalid/expired token, provider auth error codes) from a generic "no image returned" blocker. On an auth blocker, stop the whole run immediately with a message pointing to the token refresh URL; do not keep retrying other slides against a token that will fail on every subsequent call.
25. After the main generation pass, always keep the VLM/visible-text review and give page-level repair advice, but do not start a repair pass by default. Wait for the user to confirm whether to repair and which pages to repair. For a user-authorized partial repair, invoke `scripts/repair_visual_deck.py <run_dir> --slides 01,03` so only the selected failed slides are regenerated as candidates. For regression tests or explicitly authorized all-failed-slide runs, set `VISUAL_DECK_AUTO_REPAIR=1` to invoke the single repair pass. Keep internal subprocess output (raw JSON dumps, provider logs) out of the user-visible stream; only the `deck_progress.py emit` narrative messages are user-facing.

## Journal Palette Bridge (`draw-nature-figures` Integration)

To keep manuscript figures and presentation decks visually consistent (colorblind-safe palettes + typography), export a journal palette contract directly from `draw-nature-figures` before styling slides:
```bash
python3 scripts/export_journal_palette.py --journal nature --out style_palette.json
```

## Detailed Guides (Load On Demand)

- [`references/runtime-and-revision.md`](references/runtime-and-revision.md): runtime streaming updates, upstream alignment checks, default intermediate artifacts, and revision behavior.
- [`references/full-workflow-guide.md`](references/full-workflow-guide.md): step-by-step standard workflow, QA gates, and repair loops.

## Input Routing

Classify input before generating:

- `topic_only`: user gives a topic, goal, audience, or theme but no source material.
- `source_grounded`: user provides papers, PDFs, reports, notes, webpages, data, or extracted text.
- `style_reference`: user provides screenshots, templates, brand images, color references, or old PPTs.
- `existing_slide_edit`: user provides slide images or PPT/PDF pages to redesign, continue, or make editable.
- `mixed`: combine source grounding with style references and user constraints.

Read [references/input-routing.md](references/input-routing.md) when routing is unclear.

## Output Structure

Use an isolated run directory:

```
visual_deck_runs/<timestamp>_<slug>/
|-- input_summary.md
|-- slide_spec.json
|-- prompts/
|   `-- 01-slide.md
|-- slides/
|   `-- 01.png
|-- deck.json
|-- render_manifest.json
|-- qa_report.json
|-- qa/
|   `-- image-only-pptx.json
|   `-- visible-text-review.json
|   `-- visible-text-review-audit.json
|-- previews/
|   `-- slide_01.png
`-- out/
    `-- deck-image.pptx
```

Optional editable reconstruction runs may additionally include `visual_targets/`, `layers/`, `layered_deck.json`, `layer_manifest.json`, overlay previews, and `out/deck-reconstructed-editable.pptx`.

## When To Read References

- Routing or mixed inputs: [references/input-routing.md](references/input-routing.md)
- JSON schema and editable layer contract: [references/slide-spec-contract.md](references/slide-spec-contract.md)
- Banana-style text-to-image aesthetic prompt contract: [references/aesthetic-generation.md](references/aesthetic-generation.md)
- Optional editable visual-target reconstruction route: [references/editable-reconstruction-route.md](references/editable-reconstruction-route.md)
- Optional reconstructed editable PPTX path: [references/reconstructed-editable.md](references/reconstructed-editable.md)
- Giiisp/SiTian, Codex imagegen, or provider token handling: [references/image-runtime.md](references/image-runtime.md)
- QA gates and avoiding "wrapper" positioning: [references/qa-and-originality.md](references/qa-and-originality.md)
