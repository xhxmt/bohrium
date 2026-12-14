---
name: figure-label-fix-bilingual
description: "Correct and re-typeset text labels inside an existing scientific figure (PNG/JPG): fix typos, symbols and units with the approved text, translate labels with a confirmed Chinese-English term list (Chinese, English or bilingual versions), re-flow long labels into free space without covering graphics, keep every non-target pixel unchanged, and verify each label by OCR read-back. Works for a text-only model: labels are located with OCR, edited deterministically with Pillow, and checked automatically."
---

# Figure label correction and bilingual typesetting

Script: `R=/skills/weekly-skill/scripts/relabel.py` (Python + Pillow; tesseract for OCR; fontTools optional). Command details: `references/relabel-commands.md`. Typesetting rules: `references/label-rules.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. You cannot see the image: rely on OCR boxes and the case text, and let the script measure. `verify` is the quality check - do not write your own pixel/numpy analysis; if OCR is slow, it is single-threaded already, do not re-run it with other settings unless labels are missing (then `--psm 11,3,12,6`). Time gates: edits.json by ~300 s, apply+verify by ~400 s, finalize by ~600 s.

## Workflow

1. **Read the case (1 call).** `ls -R /input; cat /input/case.json /input/task.md /input/font_rules.json /input/capability_scope.json` and any term list (`terms.json`, csv). Record: `case_id`, every `output_contract` key (e.g. `figure` -> `figure.png`, `labels_check` -> `labels_check.json`), the exact list of labels to change (old text, approved new text, object/position description), the required language version (zh only / en only / bilingual same figure / separate files), font rules (families, minimum size, colour), and what must not change. Never translate or shorten on your own; never switch an English figure to Chinese because the prompt is in Chinese.
2. **Environment + OCR (1 call):** `mkdir -p /app/work /app/output && python3 $R env --out /app/work/env.json && python3 $R ocr /input/original.png --out /app/work/ocr.json --lang eng` (add `+chi_sim` when the figure already has Chinese). Read the printed lines with boxes.
3. **Save a partial result now:** write `/app/output/result.json` with `case_id`, status `partial` and the contract keys pointing to the files you will produce (do not deliver the unedited original as the answer).
4. **Locate every target label.** For each requested change: `python3 $R find /input/original.png --text "<old text as printed>" --ocr /app/work/ocr.json [--near x,y]` and take the box of the whole label (a wrapped two-line label = union of both lines; a phrase whose length changes = the whole line, so the rest of the line re-flows). Use the position/object description to choose between duplicates. For a full translation with a term list: `python3 $R plan-terms /input/original.png --terms <terms.json> --ocr /app/work/ocr.json --out /app/work/edits.json --mode zh|bilingual|en-fix` and review `terms_not_found_in_image` (search them with `find`) and `ocr_lines_unmatched` (variables, numbers, symbols stay unchanged unless the task lists them).
5. **Write `/app/work/edits.json`** (format in `references/relabel-commands.md`): one entry per label with `id`, `object`, `old` (with `\n` where the original breaks lines), `new` (the approved string, copied exactly - Unicode symbols such as α, μ, °, ±, ₂, ⁻ as given), `box`; `layout: "two-line"` for bilingual stacks (Chinese line then English line unless the task orders otherwise), `align` (center for labels in shapes, left for labels that start at an anchor), `group` for labels that must share one size; `"uniform_size": true`; font families and `min_px` from `font_rules.json` (`font.latin`, `font.cjk`). Deletions: `{"id": ..., "delete": true, "box": ...}`.
6. **Apply + verify (1 call):**
   `python3 $R apply /input/original.png --spec /app/work/edits.json --out /app/output/figure.png && python3 $R verify /input/original.png /app/output/figure.png --spec /app/work/edits.json --out /app/output/labels_check.json`
   Read the per-label lines: `fits`, size, growth, `layout_strategy`, OCR read-back. Fix and re-run if a label does not fit (allow two lines, give a larger box that is really free, or a `group` size), if OCR read-back fails for plain words (wrong box or old text left), or if pixels changed outside the boxes (box too small / pad). Symbols misread by OCR are acceptable when `exact_string_typeset` is true (note it).
   If the task asks for separate language versions, run apply once per version with its own edits file and output name from the contract.
7. **Finalize.** Write `/app/output/result.json`: `case_id`, `status` (`complete` only if every requested label passed), every `output_contract` key with the real file names (e.g. `"figure": "figure.png"`, `"labels_check": "labels_check.json"`), `language_version`, `labels` (id, object, old, new, box, font, size, check result), `unchanged_elements` (pixel-diff result outside edited boxes), `image_model_use` (whether an image-generation/editing model was available per `capability_scope.json`/resources and why deterministic typesetting was used for exact text), `fonts_used`, `exceptions` (labels not found, symbols only verified by typesetting, missing fonts), `sources` (original sha256 from env/ocr, edits.json). Also copy `/app/work/edits.json` and `/app/work/ocr.json` to `/app/output/`.

## Validation

- Every requested label appears exactly once with the approved string (`exact_string_typeset` true), in the required language version; no extra labels changed.
- `labels_check.json` checks pass: 0 pixels changed outside edited boxes, all labels fit, font size >= minimum, OCR read-back ok (symbols may need the typesetting guarantee).
- Same-level labels share a size (`uniform_size`); bilingual order and line breaks as required; scientific qualifiers not dropped.
- `result.json` has every contract key and the exact `case_id`; output file names exactly as in `output_contract`.

## Failure modes

| Symptom | Action |
|---|---|
| OCR misses a label | `ocr --lang eng+chi_sim`, `find --near x,y` with the described position; as last resort estimate the box from neighbouring labels' boxes and say so |
| Text does not fit | two lines (`layout: "two-line"`), larger free box, or smaller `group` size >= `min_px`; never drop words of the approved text |
| No font covers a character (e.g. CJK) | `python3 $R fonts --lang zh`; use the listed family; if none, report in exceptions, status partial |
| Gradient / textured background | apply uses row interpolation from the box border; check `erase.method`; widen `pad` if residue shows in read-back |
| Old text left visible | box too tight: enlarge by a few px (`pad`) and re-run |
| Image model available | may be used only for background reconstruction; final text is always typeset from the approved string; record usage |
