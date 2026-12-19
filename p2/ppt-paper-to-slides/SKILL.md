---
name: paper-to-academic-pptx
description: "Turn a research paper (PDF, JSON/JATS-like material, Markdown) into an editable academic PPTX built on the supplied master/layout template: storyline extracted from the paper's own contribution, one claim per slide, real figures cropped from the paper by caption, numbers verified against the source, speaker notes, LibreOffice PDF export, and a slide-level content map back to pages/sections/figures/tables. Standard library only (no python-pptx needed)."
---

# Paper -> academic PPTX with an evidence map

Scripts: `P=/skills/weekly-skill/scripts/pptkit.py` (stdlib; LibreOffice/poppler/Pillow used if present). Commands: `references/pptkit-commands.md`. Plan format: `references/plan-schema.md`. Slide rules: `references/slide-rules.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. Scripts do file work; spend your calls on reading and on the plan. Time gates: plan.json written by ~400 s, first build + checks by ~500 s, finalize no later than ~700 s (improvements after that only if cheap).


Call discipline (aim for <= 30 calls): the pptkit commands are tested - never read `pptkit.py` source, never unzip decks to inspect XML, never write your own checker or render scripts. If a check result looks wrong, record it in `exceptions`/`uncertainty` and continue.

`examples/` in this skill is an invented demo: never read it or reuse its files, numbers or templates in a case; work only from `/input`.

## Workflow

1. **Read the case (1-2 calls).** `ls -R /input; cat /input/case.json /input/task.md`; then every workorder/requirement file (e.g. `artifacts/slide-workorder.json`) in full. Write down: `case_id`, every `output_contract` key, required mode, audience, minutes, exact slide count (or range), language, template path, required file names, source-preservation and uncertainty rules.
2. **Corpus + template (1 call):**
   `mkdir -p /app/work/fig /app/output && python3 $P material /input --out /app/work/corpus.json && python3 $P inspect <template.pptx> --out /app/work/template.json`
   and for a PDF paper also `python3 $P pdftext <paper.pdf> --out /app/work/paper.json` (captions with pages, headings, scanned pages).
3. **Save a partial result now:** `python3 $P result --case /input/case.json --set status=partial --out /app/output/result.json`.
4. **Read the paper with locators (3-5 calls max).** `/app/work/corpus.md` holds the paper in reading order with locators `[paper.pdf#p<page>.<para>]`; read it in large chunks (`sed -n '1,400p' /app/work/corpus.md`, then the next 400 lines - abstract, introduction end, method core, main results, conclusion; skip related work and references). Do not print pages one by one. After each chunk append to `/app/work/storyline.md`: question/gap, core method, 2-4 key results (figure/table number + page + exact numbers), authors' conclusion, stated limitations - each with its locator.
5. **Figures (1 call):** `python3 $P figcrop-all <paper.pdf> --outdir /app/work/fig` crops every captioned figure/table and lists them with page, caption and a sanity flag in `figures_index.json`; pick the 2-4 you need (a `placement: tall` figure needs a title-only layout or a cropped panel). Only for a `suspect` crop use `figcrop --box x0,y0,x1,y1` (page fractions) or use a table slide with values instead. If the material supplies image files, use them directly. Never draw data that is not in the paper; a chart redrawn from a table must say "redrawn from Table K". For exact quotes/locators of key claims run one batch: `python3 $P locate --corpus /app/work/corpus.json --query "<phrase>" --query "<number>" ...`.
6. **Write `/app/work/plan.json`** (schema in references): exactly the required slide count; `layout` names from `template.json`; per slide `role`, a claim-style title, <= 5 short bullets, `image`/`table` where evidence is shown, `notes` (40-120 words: message, what to point at, number with source, transition, likely question; end with the source line, e.g. "来源：论文 p.5, Table 2"), `sources` (locators), `claims` with verbatim `quote`s (from `locate`) for the 3-5 key statements only, `seconds` adding up exactly to the required minutes (verify reports `time_plan.matches_target`). Set `"min_font_pt": 16` (font policy to state in result.json: titles/body >= 16 pt, figure captions and table text 14 pt) and `"footer": true` if the template has footer/slide-number placeholders.
7. **Build, render, check, verify (1 call, chained):**
   `python3 $P build --template <template.pptx> --plan /app/work/plan.json --out /app/output/presentation.pptx && python3 $P render /app/output/presentation.pptx --outdir /app/output/render --png --contact && python3 $P check /app/output/presentation.pptx --template <template.pptx> --pdf /app/output/render/presentation.pdf --slides <N> --require-notes --min-font 14 --out /app/output/compliance_checks.json && python3 $P verify --plan /app/work/plan.json --corpus /app/work/corpus.json --pptx /app/output/presentation.pptx --out /app/output/content_map.json --allow <slide count, minutes>`
   Fix every FAIL / overflow warning / "figure shown small" warning / unsupported number by editing the plan (shorten, split, correct the number, add the locator, give a figure a title-only layout) and rebuild. `check` now also matches every rendered PDF line to its slide shape: "rendered text overflow" means the text really runs out of its box in the export - shorten that slide. `check` + `verify` ARE the visual/text QA: do not OCR or re-parse the rendered pages yourself. Table values: read them from the page text (`python3 -c "import json;print(json.load(open('/app/work/paper.json'))['pages'][N-1]['text'])"` prints page N in layout mode) - never OCR a crop. Do not execute reproduce.sh yourself (it is for reviewers). Unsupported numbers that are genuinely derived (e.g. a difference) must say so on the slide or in notes with the inputs.
8. **Fair comparison (1 call, after the last rebuild):** `python3 $P deckgain --after /app/output/presentation.pptx --after-pdf /app/output/render/presentation.pdf --corpus /app/work/corpus.json --template <template.pptx> --naive --workdir /app/work/gain --out /app/output/deck_gain.json` - the same metrics (template checks, rendered overflow, page/section locators, numbers not in the paper, dangling figure/table numbers, pasted paragraphs, notes repeating the slide, smallest font) on a paragraph-order control deck built from the same paper on the same template and on your deck. It is an in-run control, not the platform base agent - say so. Do not tune the deck to the metrics: locators belong in notes and captions, never in slide titles. A `worse` metric: fix it, or explain it in `exceptions`.
9. **Finalize.** `mkdir -p /app/output/sources && cp /app/work/corpus.json /app/work/corpus.md /app/output/sources/` (the locators in content_map point into it). `cp /app/work/plan.json /app/work/storyline.md /app/output/; mkdir -p /app/output/figures && cp /app/work/fig/* /app/output/figures/ 2>/dev/null`; `mkdir -p /app/output/code && cp /skills/weekly-skill/scripts/pptkit.py /app/output/code/` and write `/app/output/reproduce.sh` with the exact commands you ran (inputs under /input), so `sh reproduce.sh` rebuilds the deck and checks. Write `/app/work/result_draft.json`: `case_id`, `status`, every contract field - typically `editable_source`: "/app/output/presentation.pptx", `export_artifact`: "/app/output/render/presentation.pdf", `content_map`: path + per-slide summary (slide, title, sources), `compliance_checks`: the check/verify summaries (pass flags, renderer, slide count, notes, overflow, unsupported numbers), `exceptions`: anything not extracted/verified (scanned pages, image-only equations, missing fonts, renderer missing) - plus `slide_plan` (role/title/seconds per slide), `time_plan`, `storyline`, `figures` (file, paper figure number, page, crop method), `uncertainty`, `change_records` (build log). Then `python3 $P result --case /input/case.json --base /app/work/result_draft.json --set-json compliance_checks=/app/output/compliance_checks.json --set-json content_map=/app/output/content_map.json --set-json deck_gain=/app/output/deck_gain.json --out /app/output/result.json` (use the contract's own key names; add `--set-json <key>=/app/output/slide_diff.json` for change records when a starting deck exists). Contract keys that name files hold the path string (`editable_source`, `export_artifact`).

## Validation

- Slide count equals the requirement; every slide has notes; total `seconds` within the time limit.
- `compliance_checks.json` pass=true: layouts from the template, placeholder inheritance intact, theme/size equal template, no overflow (estimated and rendered), PDF pages = slides, titles present in PDF text.
- `deck_gain.json` exists and no metric is `worse` without an explanation in `exceptions`.
- Slide titles hold for all the paper's evidence on that point (state counter-cases such as an over-deep model that is worse).
- `content_map.json`: no unsupported numbers; every content slide has sources; quotes found.
- Storyline follows the paper's contribution (problem -> method -> evidence -> conclusion -> limits), not paragraph order; figure numbers on slides match the paper.
- `result.json` has every `output_contract` key, the exact `case_id`, real paths.

## Failure modes

| Symptom | Action |
|---|---|
| Paper is scanned (`low_text_pages`) | OCR with `tesseract` if present (`pdftoppm -r 200` then `tesseract page.png out`); mark OCR-derived text as uncertain |
| Figure crop wrong or caption not found | `figcrop --box x0,y0,x1,y1` (fractions of the page) or use a table slide with values copied from the text; record in `exceptions` |
| Layout name missing in template | use `inspect` names; the builder lists available layouts on error |
| Text overflow warning | shorten bullets / split the slide / move detail to notes |
| LibreOffice missing | render writes a labelled text-only PDF; set status partial and state it |
| Equation as image | put a cropped image or write the equation in words; do not retype uncertain symbols |
| Budget tight | build a complete but simpler deck early (step 7), then improve |
