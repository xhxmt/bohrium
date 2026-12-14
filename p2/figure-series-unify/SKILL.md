---
name: figure-series-style-unify
description: "Unify a series of scientific figures (SVG drawings plus a style config, asset map with approved asset SVGs and an optional term list): same objects drawn with the same approved assets and counts, one palette, one font family, a role-based font-size ladder, consistent stroke widths and terminology, while every scientific text and value stays exactly as it was. Produces the unified figures, PNG previews, a reusable series_config.json (asset mapping and style decisions) and a consistency report; new or replaced figures reuse the same config."
---

# Series figures: shared assets and one visual style

Script: `S=/skills/weekly-skill/scripts/svgseries.py` (standard library; PNG previews with cairosvg / rsvg-convert / inkscape / LibreOffice, whichever exists). Commands: `references/svgseries-commands.md`. Rules: `references/series-rules.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. The script edits and checks; you decide mappings.

## Workflow

1. **Read the case (1 call).** `ls -R /input; cat /input/case.json /input/task.md` and any manifest (`input_manifest.json`), `style.json`, `assets_map.json`, `terms.csv`. Record: `case_id`, every `output_contract` key and required file names, which figures form the series, which objects must use which asset and how many times, what must be preserved, whether a new/replacement figure must follow the same rules.
2. **Inspect (1 call):** `mkdir -p /app/work /app/output && python3 $S inspect <all series .svg> --out /app/work/inventory.json` and read: colours per figure, fonts and sizes, stroke widths, texts, object ids/classes/titles, `<use>`/`<image>` elements. Also `cat` each asset SVG's first lines (viewBox, title) and the style file. Note every inconsistency.
3. **Save a partial result:** write `/app/output/result.json` with `case_id`, status `partial`, contract keys pointing to the files you will produce.
4. **Decide the mapping** in `/app/work/style_plus.json` (copy of style.json plus your decisions, each with a reason): `color_map` for colours that must map to a specific palette role (e.g. old sample red -> palette "sample"), object aliases in a copy of the asset map when the figures name objects differently (`"aliases": ["tube", "sample_tube", "Eppendorf"]`), `font_sizes` roles if missing (title/label/annotation), stroke widths. Do not touch texts except term normalisation from the term list.
5. **Unify + check + render (1 call):**
   `python3 $S unify <series .svg ...> --style /app/work/style_plus.json --assets <assets_map(.json)> [--terms <terms.csv>] --outdir /app/output/series && python3 $S check /app/output/series/*.svg --config /app/output/series/series_config.json --orig <same originals in the same order> --out /app/output/consistency.json && python3 $S render /app/output/series/*.svg --outdir /app/output/previews`
   Read the change summary and FAIL lines: colours kept off-palette (add to `color_map` or justify), assets not used (alias missing), texts not preserved (term rule too broad), sizes off the ladder. Fix the mapping and re-run until `all_pass` is true or the remaining deviations are justified.
6. **Asset counts and positions.** Compare `assets_used` per figure (series_config.json) with what the case requires (object and count). If an object has no box (unlabelled path), record it in exceptions; never invent extra objects.
7. **Finalize.** Write `/app/output/result.json`: `case_id`, `status` (`complete` only when consistency passes and every required asset is placed), every contract key with real paths (unified SVGs, PNG previews, the reusable configuration = `series/series_config.json` and the effective `style_plus.json` + asset map), `asset_mapping` (figure -> object -> asset file -> count), `style_rules` (palette, font, size ladder, strokes, terms), `preserved_content` (texts/values check from consistency.json), `changes_summary` (counts per kind from `series/changes.json`), `renderer`, `image_model_use` (deterministic SVG editing used; no generative redraw of scientific content), `exceptions`, `how_to_reuse` (command line for a new figure with the same config). Copy `/app/work/style_plus.json` to `/app/output/`.

## Validation

- `consistency.json` all_pass: one font family, colours only from the palette (+ black/white), sizes on the ladder, strokes from the style, every mapped asset used, every original text/value preserved after term normalisation, no text element lost.
- Required objects use the approved asset the required number of times; no object replaced that is not in the map.
- Previews exist for every unified figure (or the missing renderer is stated).
- `result.json` has every contract key and the exact `case_id`.

## Failure modes

| Symptom | Action |
|---|---|
| Object not recognised for an asset | add the figure's id/class/title text to `aliases`; objects without any identifier and no box stay as they are -> exceptions |
| Colour kept (dE too large) | explicit `color_map` entry if the style defines its role; otherwise keep and justify (e.g. data colour that must not change) |
| Text changed unexpectedly | term rule matched inside another word; make the variant more specific |
| Figure uses CSS classes | unify rewrites colours, fonts and sizes in `<style>` too; check again |
| Raster `<image>` inside SVG | cannot restyle pixels; keep, report |
| No SVG renderer | deliver SVGs, state previews unavailable |
