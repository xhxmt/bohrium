# svgseries command reference

`S=/skills/weekly-skill/scripts/svgseries.py`

| Command | Output |
|---|---|
| `python3 $S inspect a.svg b.svg ... --out inventory.json` | per figure: size/viewBox, fill and stroke colours (attributes, style, CSS), font families and sizes, stroke widths, texts, objects (id/class/data-*/title/desc), `<use>`, `<image>`; hint list of inconsistent fonts |
| `python3 $S unify a.svg b.svg ... --style style.json [--assets assets_map.json] [--terms terms.csv] --outdir D [--snap 35] [--font Arial]` | `D/<name>.svg` (unified copies), `D/series_config.json` (reusable decisions), `D/changes.json` (every change with old/new/reason) |
| `python3 $S check D/*.svg --config D/series_config.json --orig a.svg b.svg ... --out consistency.json` | pass/fail table: one font, palette compliance, size ladder, stroke set, assets used, texts preserved, no text lost |
| `python3 $S render D/*.svg --outdir P [--dpi 150]` | PNG previews + `render.json` (renderer used) |

Style file keys understood (any subset): `palette` / `colors` (role -> hex, or list), `color_map` (old hex -> new hex), `font_family` / `font` (string or `{family}`), `font_sizes` (`{"title": 16, "label": 12, "annotation": 10}`), `stroke_width` (number or `{"outline": 1.5, "connector": 2}`).
Asset map: `{"assets": [{"object": "sample tube", "file": "sample_tube.svg", "aliases": ["tube"], "max_count": 2}]}` or `{"sample tube": "sample_tube.svg"}`. An element is replaced when its id/class/data-object/title matches the object name or an alias; the asset is scaled to the element's box (rect/image/use/circle/ellipse or a group containing them) and centred.
Terms (CSV/JSON): columns like `variant,canonical` (also alias/preferred/source/target); `a;b` lists several variants.
Size roles are decided per figure: largest size -> title (if the style has one), smallest of >= 3 sizes -> annotation, others -> label.

## stylegain
`python3 $S stylegain <unified.svg ...> --orig <original.svg ...> --config series/series_config.json --out /app/output/style_gain.json` - identical style metrics on originals and unified figures (font families, off-palette colours, off-ladder font sizes, off-style stroke widths, text count, assets placed); writes `style_gain.json/.md` with per-figure before/after and a summary (`deviations_before/after`).

## prompts
`python3 $S prompts --config series/series_config.json --objects tube,incubator --out /app/output/image_prompts.json` - style-locked prompts (palette hex, stroke width, flat icon, no text) for an image-generation model, plus the post-generation checks and the fallback rule. See `references/image-model-protocol.md`.
