# Template rules: mapping, inheritance, font ladder, consistency

## 1. Layout mapping by slide role

| Source slide role | Target layout (first available) | Notes |
|---|---|---|
| cover / title | Title Slide / 封面 (`type=title`) | title + subtitle (authors, venue, date) |
| agenda / outline | Title and Content | <= 6 items |
| section divider | Section Header / 章节页 (`secHead`) | short title, optional one-line body |
| text only | Title and Content (`obj`) | |
| text + figure/table | Two Content (`twoObj`) | text left, visual right; builder switches automatically |
| big figure / big table | Title Only (`titleOnly`) or Picture with Caption (`picTx`) | visual fills the content area, caption with source |
| closing / thanks / Q&A | Title Slide or Section Header | |
| comparison of two items | Comparison (`twoTxTwoObj`) or Two Content | |

Never place content on `Blank` unless the source slide is intentionally empty.

## 2. Inheritance (what makes the template "really applied")
- Slide -> layout -> master relationships come from the target template; placeholders on slides carry the layout's `type`/`idx` and no `xfrm`, so position, size, font, colour and bullets come from the layout/master. `check` counts placeholders with explicit geometry (should be 0) and reports any `idx` without a counterpart in the layout.
- Theme fonts and colours are never overwritten; text runs carry only `lang`, bold, and (when fitting) `sz`.
- Footers/slide numbers only through the layout's `dt`/`ftr`/`sldNum` placeholders.

## 3. Font-size ladder (projection-readable)

| Element | Template size | Minimum after fitting |
|---|---|---|
| Title | template title size (28-44 pt) | 24 pt (2 lines max) |
| Body level 1 | template body size (20-32 pt) | 16 pt |
| Body level 2 | ~0.9 x level 1 | 14 pt |
| Table text | 14-18 pt | 12 pt (split the table above 8 rows) |
| Captions / sources | 10-12 pt | 10 pt |

`build` shrinks in 0.5 pt steps only as far as `min_font_pt` and reports `font_adjustments`; beyond that it warns. In **adaptation** (content must stay unchanged) never split, shorten or move text: keep it at the minimum size and record the overflow risk in `exceptions`. Splitting/moving to notes is only for generation/editing tasks that allow it.

## 4. Figures and tables
- Fit inside the placeholder (or content area) with the original aspect ratio, centred; caption below with figure/table number and source.
- Vector/bitmap mix is fine; record bitmaps that are too small (< 600 px wide) as possible blur in exceptions.
- Table: header row bold; numbers aligned as in source; never re-round.

## 5. Deck-wide consistency checklist
Same layout for same role; title positions identical within a layout (inherited); slide numbers on every non-cover slide; the target template's own sample slides removed (the builder does this) but every slide of the starting deck kept 1:1; no slides on layouts outside the target template; notes kept; PDF page count = slide count.

## Slide numbers on the cover
`retemplate` sets `"footer": false` on slide 1 when it is a title/cover slide (no page number on the cover is the usual rule). If the workorder says the cover must carry a number/footer too, set `"footer": true` on that slide; if it says other title-like slides (section dividers) carry no number, set `"footer": false` there.
