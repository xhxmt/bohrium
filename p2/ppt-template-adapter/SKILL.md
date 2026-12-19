---
name: academic-pptx-template-adapter
description: "Apply a target academic PPT template (masters, layouts, placeholders, theme fonts/colours, footers) to a whole deck or to paper material: maps every source slide to the right target layout, re-flows text into inherited placeholders with a font-size ladder instead of shrinking to unreadable sizes, fits figures/tables by aspect ratio, keeps notes, enforces deck-wide consistency, exports PDF with LibreOffice and records per-slide deviations. Standard library only (no python-pptx)."
---

# Academic PPT template and format adaptation

Scripts: `P=/skills/weekly-skill/scripts/pptkit.py`. Commands: `references/pptkit-commands.md`. Plan format: `references/plan-schema.md`. Rules: `references/slide-rules.md`, `references/template-rules.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. Time gates: first build + checks by ~400 s, finalize by ~650 s. `check` + `verify` + `diff` are the QA: do not OCR rendered pages yourself. Table values: read them from the page text (`python3 -c "import json;print(json.load(open('/app/work/paper.json'))['pages'][N-1]['text'])"` prints page N in layout mode) - never OCR a crop. Do not execute reproduce.sh yourself (it is for reviewers).


Call discipline (aim for <= 30 calls): the pptkit commands are tested - never read `pptkit.py` source, never unzip decks to inspect XML, never write your own checker scripts. If a check result looks wrong, record it in `exceptions`/`uncertainty` and continue. In adaptation mode build from the target template (no `--base`).

Hard budget gates (the run is cut at 64 calls / 900 s and an unfinished run scores badly): by call 25 or ~400 s a complete result.json and the main deliverables must exist (status `partial` if needed); after call 45 or ~650 s start nothing new (no extra figures/slides/scripts/sensitivity analyses) - only finalize result.json and the report; stop before call 55.

`examples/` in this skill is an invented demo: never read it or reuse its files, numbers or templates in a case; work only from `/input`.
## Workflow

1. **Read the case.** `ls -R /input; cat /input/case.json /input/task.md` and the workorder (e.g. `artifacts/slide-workorder.json`). Record `case_id`, every `output_contract` key, mode, target template path, starting deck path (if any), source material, audience, minutes, exact slide count, language, fonts/colours/footer rules, what must be preserved.
2. **Inspect (1 call):**
   `mkdir -p /app/work /app/output && python3 $P inspect <target.pptx> --out /app/work/template.json && python3 $P material /input --out /app/work/corpus.json`
   Read the material in ONE call (`head -c 60000 /app/work/corpus.md`: every page with its locator); never print pages one by one. For a table's exact values print only that page.
   With a starting deck: `python3 $P inspect <start.pptx> --out /app/work/start.json && python3 $P retemplate <start.pptx> --template <target.pptx> --out /app/work/plan.json --media /app/work/media`
   (`retemplate` maps each old slide to a target layout by its role - cover, section, content, two-content, title-only, picture - carries title, body levels, tables, first picture, notes, and lists anything not carried in `plan_layout_map.csv`).
   Without a starting deck: write the plan from the material (see `references/slide-rules.md`).
3. **Save a partial result:** `python3 $P result --case /input/case.json --set status=partial --out /app/output/result.json`.
4. **Review the mapping** (`cat /app/work/plan_layout_map.csv`). Adaptation preserves content **1:1**: same slides, same order, same wording, numbers, tables, pictures and notes - including slides that look like samples or leftovers - unless the workorder explicitly orders a deletion/split/merge. Only change: the layout each slide uses (e.g. results with figure -> two-content, big table -> title-only) and items in `not_carried` (place extra pictures/tables on the same slide via `textboxes`/second content placeholder when possible; otherwise list them in `exceptions`). Do not add new text (no "(cont.)", no new titles); a title-less source slide stays title-less in meaning (use the promoted first line only if it was on the slide). Overflow is solved by the font ladder down to the workorder minimum (body text; tables/captions may use the ladder's table/caption minimum); if text still overflows at the minimum, keep it and record it as an exception - never split or shorten. Save as `/app/work/plan.json` (keep `sources` = "starting deck slide k" and `origin_slide`).
5. **Build -> render -> check -> verify -> diff (1 chained call):**
   `python3 $P build --template <target.pptx> --plan /app/work/plan.json --out /app/output/presentation.pptx && python3 $P render /app/output/presentation.pptx --outdir /app/output/render --png --contact && python3 $P check /app/output/presentation.pptx --template <target.pptx> --pdf /app/output/render/presentation.pdf --slides <N> --min-font 14 --out /app/output/compliance_checks.json && python3 $P material <start.pptx> --out /app/work/start_corpus.json && python3 $P verify --plan /app/work/plan.json --corpus /app/work/start_corpus.json --pptx /app/output/presentation.pptx --out /app/output/content_map.json` (the source of an adapted deck is the starting deck, not the paper)
   plus with a starting deck `python3 $P diff <start.pptx> /app/output/presentation.pptx --out /app/output/slide_diff.json` (per-slide deviation record: layout before/after, text changes).
   **Fair before/after comparison (always required):** with a starting deck `python3 $P fitgain <start.pptx> /app/output/presentation.pptx --template <target.pptx> --min-font 14 --out /app/output/fit_gain.json`; without one (paper/material + template), first build the same plan on a default template as the baseline - kept in /app/work so /app/output holds a single pptx: `python3 $P blank-template --out /app/work/default_tpl.pptx && python3 $P build --template /app/work/default_tpl.pptx --plan /app/work/plan.json --out /app/work/baseline.pptx --map-unknown-layouts && python3 $P fitgain /app/work/baseline.pptx /app/output/presentation.pptx --template <target.pptx> --min-font 14 --out /app/output/fit_gain.json` - the identical template checks on the starting deck and on your deck, with a per-slide rule map (layout before/after, issues before/after) and theme rule map (template fonts/colours/size -> before -> after). Re-run it after every rebuild. It is machine evidence: put it in result.json with `--set-json`, never retype or round its numbers; if `remaining_issues_after` is not empty, fix or list them in `exceptions`.
   Every FAIL/overflow: shorten or split per `template-rules.md` font ladder, rebuild. Numbers must stay identical to the source (`verify` shows unsupported ones).
6. **Deck-wide consistency** (from `compliance_checks.json` + build report): all slides on target layouts; no explicit geometry on placeholders; same title position/size per layout; slide numbers/footers on every non-cover slide; font sizes on the ladder; pictures inside the slide and aspect preserved (`picture.aspect_preserved`).
7. **Finalize.** `cp /app/work/plan.json /app/work/plan_layout_map.csv /app/output/ 2>/dev/null; mkdir -p /app/output/code && cp /skills/weekly-skill/scripts/pptkit.py /app/output/code/` and write `/app/output/reproduce.sh` with the exact commands you ran (paths under /input and /app), so `sh reproduce.sh` rebuilds the deck. Write `/app/work/result_draft.json`: `case_id`, `status`, every contract field (`editable_source`, `export_artifact`, `content_map`, `compliance_checks`, `exceptions`, ...), plus `layout_mapping` (source slide -> target layout, reason; take layouts from `fit_gain.json` `slide_rule_map`), `template_inheritance` (layouts used, theme fonts/colours equal, explicit geometry count), `font_adjustments`, `deviations` (slide_diff summary + not-carried items), `renderer`, `uncertainty`. Then `python3 $P result --case /input/case.json --base /app/work/result_draft.json --set-json compliance_checks=/app/output/compliance_checks.json --set-json content_map=/app/output/content_map.json --set-json fit_gain=/app/output/fit_gain.json --out /app/output/result.json` (use the contract's own key names; add `--set-json <key>=/app/output/slide_diff.json` for change records when a starting deck exists). Contract keys that name files hold the path string (`editable_source`, `export_artifact`).

## Validation

- Exactly one `.pptx` in `/app/output` (baselines stay in /app/work). No residual template prompt text (`check` flags "Click to add", "单击此处", lorem, TODO/TBD, [insert]).
- `compliance_checks.json` pass: every slide's layout comes from the target template, theme fonts/colours and slide size equal the template, placeholders inherit (no orphan idx), no overflow, PDF pages = slides, titles found in PDF text.
- Same number and order of slides as the starting deck (unless the workorder orders otherwise); `slide_diff.json` shows no `new` and no deleted slides; text diff empty except layout changes.
- Nothing from the source silently dropped: each `not_carried` item is placed or listed in `exceptions`.
- Numbers/terms unchanged (`content_map.json` has no unsupported numbers); notes carried.
- Slide count and order as required; `result.json` complete with exact `case_id`.

## Failure modes

| Symptom | Action |
|---|---|
| Target template lacks a needed layout (e.g. no two-content) | use title-only + visual, or content layout with body only and the visual on its own slide; record as substitution |
| Placeholder missing in a layout (no body) | builder writes a text box only for title-less layouts; prefer another layout |
| Text too long for the target placeholder | font ladder down to the minimum, then split slide (if count allows) or move detail to notes; never below the minimum |
| Old slide has free-positioned text boxes / several pictures | retemplate folds text into body and keeps the first picture; place the rest deliberately or list them |
| Fonts missing in the render (`check`: titles not found in PDF text / fonts not embedded) | note the substitution; theme fonts stay as in template |
| Renderer missing | text-only preview PDF labelled; status partial |
