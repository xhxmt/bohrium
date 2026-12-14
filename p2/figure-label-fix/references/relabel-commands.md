# relabel command reference

`R=/skills/weekly-skill/scripts/relabel.py`. Pixel coordinates are those of the original image (x0, y0, x1, y1).

| Command | Purpose / output |
|---|---|
| `python3 $R env --out env.json` | Pillow, numpy, tesseract + languages, number of fonts, CJK-capable families |
| `python3 $R ocr IMG --out ocr.json [--lang eng+chi_sim]` | merged OCR lines from several tesseract page-segmentation modes (`lines`: text, box, conf, words; `all_line_readings`) |
| `python3 $R find IMG --text "old label" --ocr ocr.json [--near x,y] [--top 5]` | best-matching boxes (fuzzy: tolerant to OCR errors; word spans inside lines) |
| `python3 $R plan-terms IMG --terms terms.json --ocr ocr.json --out edits.json --mode zh/bilingual/en-fix` | label-by-label plan from a confirmed term list; joins wrapped 2-line labels; lists unmatched OCR lines and terms not found |
| `python3 $R fonts --lang zh` | font files that really contain the glyphs |
| `python3 $R apply IMG --spec edits.json --out figure.png` | erase each box (flat or gradient background), typeset the approved text; `figure_edits.json` records font, size, growth, strategy, colour |
| `python3 $R verify IMG figure.png --spec edits.json --out labels_check.json` | per label: expected, OCR read-back, match (plus symbol-tolerant match), exact-string typesetting, fit, size; global: pixels changed outside edited boxes |
| `python3 $R crop IMG --box x0,y0,x1,y1 --out c.png --scale 3` | zoomed crop for OCR of a small region |

edits.json

```json
{"font": {"latin": "DejaVu Sans", "cjk": "Noto Sans CJK SC", "min_px": 11, "color": "auto"},
 "uniform_size": true,
 "edits": [
  {"id": "L1", "object": "middle box", "old": "MAPs release", "new": "MMPs release", "box": [515, 230, 677, 249]},
  {"id": "L2", "object": "left box", "old": "Synovial\nfibroblast", "new": "滑膜成纤维细胞\nSynovial fibroblast", "box": [240, 215, 356, 263], "layout": "two-line", "group": "boxes"},
  {"id": "L3", "object": "note under arrow", "old": "TNF-a", "new": "TNF-α", "box": [592, 337, 651, 353], "align": "left"},
  {"id": "L4", "object": "threshold note", "delete": true, "box": [700, 400, 820, 418]}
 ]}
```

Keys: `old` (as printed, `\n` for line breaks; used to match the original size), `new` (approved text, exact), `box`, `align` (center/left/right), `grow` (both/horizontal/left/right/down/none), `layout` (`two-line`), `group` (same size within group when `uniform_size`), `size_px` (force), `min_px`, `font_family`, `bold`, `color` ([r,g,b]; default = original ink colour), `pad` (erase margin, default 2).

Layout strategy order (`layout_strategy` in the report): same size in the original box -> grow into free background beside it -> shrink to 85 % -> wrap to more lines (growing into free space above/below) -> shrink to `min_px` -> report not fitting.
