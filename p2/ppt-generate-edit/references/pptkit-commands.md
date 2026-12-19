# pptkit command reference (standard library only; LibreOffice/poppler/Pillow used when present)

`P=/skills/weekly-skill/scripts/pptkit.py`. Every command prints a short summary; JSON outputs are cited by result.json.

| Step | Command | Output |
|---|---|---|
| Inventory all inputs into a located corpus | `python3 $P material /input --out /app/work/corpus.json` | `corpus.json` (segments `{src, loc, text}`: JSON paths with paragraph ids, PDF `p<page>.<para>`, slide shapes) + `corpus.md` to read with locators |
| Paper text by page, captions, headings | `python3 $P pdftext paper.pdf --out /app/work/paper.json` | pages, `captions` (Figure/Table + page), `headings`, `low_text_pages` (scanned -> OCR needed) |
| Crop every captioned figure/table at once | `python3 $P figcrop-all paper.pdf --outdir /app/work/fig` | `fig<N>.png`/`tab<N>.png` + `figures_index.json` (page, caption, crop box, sanity ok/suspect, `aspect_h_over_w`, `placement` hint for tall/very wide crops). Crops stop at neighbouring captions, page headers, title blocks and running text; table side (above/below caption) follows the paper's own convention |
| Locators and exact quotes for phrases/numbers | `python3 $P locate --corpus /app/work/corpus.json --query "phrase" --query "25.03"` | `file#loc` + verbatim snippet per query (approximate matches flagged) |
| Crop a paper figure/table by its caption | `python3 $P figcrop paper.pdf --page 5 --label "Figure 4" --out /app/work/fig/fig4.png` | PNG + `_crop.json` (page, box, caption line, method); tables are cropped on the side where numeric rows are |
| Embedded raster images / page renders | `python3 $P pdffigs paper.pdf --outdir /app/work/figs --pages 3,5` | `figures.json` with page provenance |
| Template / deck structure | `python3 $P inspect template.pptx --out /app/work/template.json` | slide size, theme fonts/colours, master text sizes, every layout with placeholders (`type#idx@pt`), existing slides |
| Existing deck as an editable plan | `python3 $P extract start.pptx --out /app/work/start_plan.json --media /app/work/media` | per slide: layout, title, body (levels), tables, pictures (exported), notes, other text boxes |
| Build the deck | `python3 $P build --template template.pptx --plan /app/work/plan.json --out /app/output/presentation.pptx [--base start.pptx]` | PPTX + `presentation_build.json` (layout used per slide, placeholders, font fitting, warnings, removed slides) |
| Render | `python3 $P render /app/output/presentation.pptx --outdir /app/output/render --png --contact` | `presentation.pdf` (LibreOffice), `page-NN.png`, `contact_sheet.png`, `render.json` (renderer + version); without LibreOffice a clearly labelled text-only PDF |
| Technical checks | `python3 $P check /app/output/presentation.pptx --template template.pptx --pdf /app/output/render/presentation.pdf --slides N --require-notes --min-font 14 --out /app/output/checks.json` | zip/content-types/relationships/XML, layouts from template, placeholder inheritance, overflow estimate, min font, notes, pictures in bounds, theme/size equal template, PDF pages = slides, titles in PDF text, fonts embedded, **rendered text inside its frames** (every PDF text line is matched to its slide shape and must lie inside that shape's box: catches overflow from font substitution, CJK line height, wrapping, growing table rows) |
| Evidence check + content map | `python3 $P verify --plan /app/work/plan.json --corpus /app/work/corpus.json --pptx /app/output/presentation.pptx --out /app/output/content_map.json [--allow 12,15]` | per slide: sources, claims, numbers found in sources (with locators) / not found, quotes not found; `content_map.md` |
| Slide-by-slide diff vs a starting deck | `python3 $P diff start.pptx /app/output/presentation.pptx --build-report /app/output/presentation_build.json --out /app/output/slide_diff.json` | new / edited / unchanged / moved / deleted with text diff; `slide_diff.md` |
| Contract-complete result.json | `python3 $P result --case /input/case.json --base /app/work/result_draft.json --out /app/output/result.json` | every `output_contract` key present (null + listed if missing), referenced paths checked |

Notes
- `build` writes placeholders without geometry, so position, size, font, colour and bullets are inherited from the chosen layout and master (check: `explicit_geometry_placeholders` = 0). Text that would overflow is shrunk in 0.5 pt steps down to `min_font_pt` and reported; still-overflowing text is a warning: split the slide.
- A slide with body text plus an image/table on a one-content layout is switched to the template's two-content layout (`layout_switched` in the build report).
- If the template has no notes master, `build` creates a minimal one so speaker notes work in PowerPoint and LibreOffice.
- All template sample slides are removed unless kept with `{"keep": n}` (from `--base`).

## fitgain (template adaptation: fair before/after comparison)
`python3 $P fitgain <start.pptx> /app/output/presentation.pptx --template <target.pptx> --min-font 14 --out /app/output/fit_gain.json` runs the identical `check --template` on the starting deck and on the adapted deck and writes `fit_gain.json/.md`: deck checks before/after, theme rule map (template fonts/colours/size -> before -> after), per-slide rule map (layout before/after, issues before/after), `summary.fit_rate` and `fit_rate_gain_pp`. Machine-generated evidence: copy it into result.json with `--set-json fit_gain=...`, never retype it.

Baseline without a starting deck: `blank-template --out /app/work/default_tpl.pptx`, then `build --template /app/work/default_tpl.pptx --plan plan.json --out /app/work/baseline.pptx --map-unknown-layouts` (layout names missing in the default template are mapped by slide content and logged), then `fitgain /app/work/baseline.pptx /app/output/presentation.pptx --template <target>`.

`check` also flags residual template/prompt text on slides ("Click to add ...", "单击此处...", lorem ipsum, TODO, TBD, [insert ...], xxx).

## deckgain (fair before/after comparison of content, template and render quality)
`python3 $P deckgain --after /app/output/presentation.pptx --after-pdf /app/output/render/presentation.pdf --corpus /app/work/corpus.json --template <template.pptx> (--before <start.pptx> | --naive) --workdir /app/work/gain --out /app/output/deck_gain.json`
computes the same metrics on both decks and writes `deck_gain.json/.md`: template checks failed, slides with layout issues, slides with rendered overflow, content slides with a source locator (page/section/corpus locator), content slides with a figure/table, numbers not found in the source, dangling figure/table references (numbers the paper does not have), slides with pasted source paragraphs, slides with notes, notes repeating the slide text, slides over the text limit (>180 characters of Chinese / >320 of English body text), smallest title/body placeholder font (longest slide text and numbers found in the source are reported as information) - each with before/after and better/worse/same, plus per-slide detail.
- `--before <start.pptx>`: editing/adapting a starting deck (the natural baseline).
- `--naive` (no starting deck): builds a paragraph-order control deck from the same corpus on the same template with the same slide count (paragraphs pasted in reading order, notes repeating the page, no figures - the conversion the task names as the failure mode) under `--workdir`, renders it and compares; its PDF and plan are copied to `deck_gain_control/` next to the output JSON so reviewers can inspect the control. It is an in-run control, not the platform base agent: say so when you cite it.
Copy it into result.json with `--set-json deck_gain=/app/output/deck_gain.json`; never retype or round its numbers. If a metric is `worse`, fix it or explain it in `exceptions`.
