---
name: academic-pptx-generate-edit
description: "Generate or edit an academic PPTX on a given master/layout template from paper/research material and/or a starting deck: page planning by narrative role, targeted edits (rewrite for a new audience or language, compress/expand, insert/delete/reorder slides, replace numbers, insert real figures/tables), speaker notes, LibreOffice PDF export, slide-by-slide diff and version log against the starting deck, and a content map that checks every number against the source. Standard library only."
---

# Academic PPTX generation and editing with version records

Scripts: `P=/skills/weekly-skill/scripts/pptkit.py`. Commands: `references/pptkit-commands.md`. Plan format: `references/plan-schema.md`. Slide rules: `references/slide-rules.md`. Editing patterns: `references/edit-patterns.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. Time gates: plan.json by ~400 s, first build + checks by ~500 s, finalize by ~700 s. Read sources in large chunks (`sed -n '1,400p' /app/work/corpus.md`), crop all paper figures at once (`python3 $P figcrop-all <paper.pdf> --outdir /app/work/fig`), get locators/quotes in one batch (`python3 $P locate --corpus /app/work/corpus.json --query ...`). `check` + `verify` + `diff` are the QA: do not OCR rendered pages yourself. Table values: read them from the page text (`python3 -c "import json;print(json.load(open('/app/work/paper.json'))['pages'][N-1]['text'])"` prints page N in layout mode) - never OCR a crop. Do not execute reproduce.sh yourself (it is for reviewers).


Call discipline (aim for <= 30 calls): the pptkit commands are tested - never read `pptkit.py` source, never unzip decks to inspect XML (`extract` and `inspect` give you the starting deck's text, layouts, notes and media), never write your own checker or render scripts. If a check result looks wrong, record it in `exceptions`/`uncertainty` and continue.

`examples/` in this skill is an invented demo: never read it or reuse its files, numbers or templates in a case; work only from `/input`.

## Workflow

1. **Read the case.** `ls -R /input; cat /input/case.json /input/task.md` and the workorder (e.g. `artifacts/slide-workorder.json`) in full. Record: `case_id`, every `output_contract` key, the **mode** (generate new deck / edit the starting deck / adapt), audience, minutes, exact total slide count, language, which slides or elements must be preserved, template and starting-deck paths, required file names.
2. **Inspect everything (1 call):**
   `mkdir -p /app/work/fig /app/output/versions && python3 $P material /input --out /app/work/corpus.json && python3 $P inspect <template.pptx> --out /app/work/template.json`
   With a paper PDF add `python3 $P pdftext <paper.pdf> --out /app/work/paper.json` (page text in layout mode, captions). With a starting deck add `python3 $P inspect <start.pptx> --out /app/work/start.json && python3 $P extract <start.pptx> --out /app/work/start_plan.json --media /app/work/media && cp <start.pptx> /app/output/versions/v0_start.pptx`.
3. **Save a partial result:** `python3 $P result --case /input/case.json --set status=partial --out /app/output/result.json`.
4. **Plan the change, page by page** in `/app/work/edit_plan.md`: for every final slide - number, narrative role, source (starting-deck slide k / paper locator / new), action (keep, edit text, replace number, new, moved) and why. For each starting slide not kept: why it is deleted. Respect "must preserve" rules literally (keep those slides with `{"keep": k}` and only the requested edits).
5. **Write `/app/work/plan.json`:**
   - Editing a starting deck: use `{"keep": k}` for slides that stay (add `set` / `replace` / `notes` for targeted edits), new slides with a template `layout`, and order = final order. Kept slides keep their geometry, images and notes unless you change them.
   - Generating: every slide uses a template layout; see `references/slide-rules.md`.
   - Every content slide has `sources` (corpus locators or "starting deck slide k"), `notes` (not a copy of the bullets; ending with the source line, e.g. "来源：论文 p.5, Table 2"), `seconds` (sum = required minutes x 60; verify checks it); numbers copied exactly; figures are real files (`figcrop` from the paper PDF, media extracted from the deck, or matplotlib charts from real tables labelled "redrawn from ...").
6. **Build -> render -> check -> verify -> diff (1 chained call):**
   `python3 $P build --template <template.pptx> [--base <start.pptx>] --plan /app/work/plan.json --out /app/output/presentation.pptx && python3 $P render /app/output/presentation.pptx --outdir /app/output/render --png --contact && python3 $P check /app/output/presentation.pptx --template <template.pptx> --pdf /app/output/render/presentation.pdf --slides <N> --require-notes --out /app/output/compliance_checks.json && python3 $P verify --plan /app/work/plan.json --corpus /app/work/corpus.json --pptx /app/output/presentation.pptx --out /app/output/content_map.json --allow <N,minutes>`
   and with a starting deck `python3 $P diff <start.pptx> /app/output/presentation.pptx --build-report /app/output/presentation_build.json --out /app/output/slide_diff.json`.
   Fix FAIL/WARN/unsupported numbers in the plan and rebuild ("rendered text overflow" = the exported PDF really shows text outside its box: shorten that slide; "figure shown small" = give the figure a title-only layout or crop the panel). A new or retitled slide's title must hold for all of the paper's evidence on that point (state counter-cases, e.g. "ResNet-110 best; 1202 layers overfit", not "deeper is better"). Each rebuild: `cp /app/output/presentation.pptx /app/output/versions/v<k>.pptx` and append to `/app/output/change_log.md` (version, what changed, why, check result) so any version can be restored.
7. **Fair comparison (1 call, after the last rebuild):** `python3 $P deckgain --before <start.pptx> --after /app/output/presentation.pptx --after-pdf /app/output/render/presentation.pdf --corpus /app/work/corpus.json --template <template.pptx> --workdir /app/work/gain --out /app/output/deck_gain.json` (generate mode without a starting deck: `--naive` instead of `--before`, which builds a paragraph-order control deck from the same source on the same template). Same metrics on both decks: template checks, rendered overflow, page/section locators, numbers not in the source, dangling figure/table numbers, pasted paragraphs, notes present / repeating the slide, smallest font. In-run comparison, not the platform base agent - say so. Do not tune the deck to the metrics: locators belong in notes and captions, never in slide titles. A `worse` metric: fix it or explain it in `exceptions`.
8. **Finalize.** `mkdir -p /app/output/figures && cp /app/work/fig/*.png /app/work/fig/figures_index.json /app/output/figures/ 2>/dev/null`; `mkdir -p /app/output/sources && cp /app/work/corpus.json /app/work/corpus.md /app/output/sources/` (the locators in content_map point into it). `cp /app/work/plan.json /app/work/edit_plan.md /app/output/`; `mkdir -p /app/output/code && cp /skills/weekly-skill/scripts/pptkit.py /app/output/code/` and write `/app/output/reproduce.sh` with the exact commands you ran (inputs under /input), so `sh reproduce.sh` rebuilds the deck and checks. Write `/app/work/result_draft.json`: `case_id`, `status`, every contract field (`editable_source` = pptx path, `export_artifact` = PDF path, `content_map` = path + per-slide sources, `compliance_checks` = check/verify summaries incl. renderer and slide count, `exceptions`), plus `mode`, `slide_plan` (final slide -> role, origin, action), `change_records` (slide_diff summary, change_log versions, deleted slides with reasons), `time_plan`, `uncertainty`. Then `python3 $P result --case /input/case.json --base /app/work/result_draft.json --set-json compliance_checks=/app/output/compliance_checks.json --set-json content_map=/app/output/content_map.json --set-json deck_gain=/app/output/deck_gain.json --out /app/output/result.json` (use the contract's own key names; add `--set-json <key>=/app/output/slide_diff.json` for change records when a starting deck exists). Contract keys that name files hold the path string (`editable_source`, `export_artifact`).

## Validation

- Final slide count = requirement; preserved slides unchanged except requested edits (slide_diff shows `unchanged`/`edited` exactly where intended); no unexpected deletions.
- `compliance_checks.json` pass: template layouts, inheritance, theme and slide size unchanged, notes on every slide, no overflow (estimated and rendered), PDF pages = slides.
- `deck_gain.json` exists; no metric `worse` without an explanation in `exceptions`.
- `content_map.json` has no unsupported numbers; new text keeps the paper's terms, symbols and units.
- Version files and change_log let a reviewer step back to v0.
- `result.json` complete with the exact `case_id`.

## Failure modes

| Symptom | Action |
|---|---|
| Starting deck uses layouts not in the template | rebuild those slides as new slides on template layouts (copy text from `start_plan.json`, images from `/app/work/media`), record as "re-templated" |
| `replace` finds 0 runs (text split across runs) | use `set` on the placeholder with the full new paragraph list |
| Slide count would exceed the limit | merge or move to notes/backup per workorder; never exceed silently |
| Figure missing or bitmap without data | reuse the bitmap with its caption; do not redraw invented values; note in exceptions |
| Renderer missing | text-only PDF is labelled; status partial |
| Budget short | produce v1 with all required slides first, then refine |
