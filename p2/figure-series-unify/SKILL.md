---
name: figure-series-style-unify
description: "Guide an AI (with an image-generation model protocol: style-locked prompts, verification, honest fallback) to unify a series of scientific figures (SVG drawings plus a style config, asset map with approved asset SVGs and an optional term list): same objects drawn with the same approved assets and counts, one palette, one font family, a role-based font-size ladder, consistent stroke widths and terminology, while every scientific text and value stays exactly as it was. Produces the unified figures, PNG previews, a reusable series_config.json (asset mapping and style decisions) and a consistency report; new or replaced figures reuse the same config."
---

# Series figures: shared assets and one visual style

Script: `S=/skills/weekly-skill/scripts/svgseries.py` (standard library; PNG previews with cairosvg / rsvg-convert / inkscape / LibreOffice, whichever exists). Commands: `references/svgseries-commands.md`. Rules: `references/series-rules.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. The script edits and checks; you decide mappings.

**Hard rules.** Use only materials from `/input` (style, asset map, asset SVGs, terms). `examples/` in this skill is a fake demo - never read or use it in a case. If the case supplies no asset map/asset files, do **not** pass `--assets`: no object is replaced, only colours, fonts, sizes, strokes and terms change. Geometry (positions, sizes, paths, transforms) of everything that is not a mapped asset must stay identical - `check` verifies it.

## Workflow

1. **Read the case (1 call).** `ls -R /input; cat /input/case.json /input/task.md` and any manifest (`input_manifest.json`), `style.json`, `assets_map.json`, `terms.csv`. Record: `case_id`, every `output_contract` key and required file names, which figures form the series, which objects must use which asset and how many times, what must be preserved, whether a new/replacement figure must follow the same rules.
2. **Inspect (1 call):** `mkdir -p /app/work /app/output && python3 $S inspect <all series .svg> --out /app/work/inventory.json` and read: colours per figure, fonts and sizes, stroke widths, texts, object ids/classes/titles, `<use>`/`<image>` elements. Also `cat` each asset SVG's first lines (viewBox, title) and the style file. Note every inconsistency.
3. **Save a partial result:** write `/app/output/result.json` with `case_id`, status `partial`, contract keys pointing to the files you will produce.
4. **Decide the mapping** in `/app/work/style_plus.json` (copy of style.json plus your decisions, each with a reason): `color_map` for every colour that carries meaning, decided by the **object's role** (the colour of the sample objects -> palette "sample", instruments -> "instrument", readout/measurement marks or text -> "readout", text -> "text", connectors -> "connector") - perceptual snapping (`--snap`) is only a fallback for decorative colours; object aliases in a copy of the asset map when the figures name objects differently (`"aliases": ["tube", "sample_tube", "Eppendorf"]`), `font_sizes` roles if missing (title/label/annotation), stroke widths. Do not touch texts except term normalisation from the term list.
5. **Unify + check + render (1 call):**
   `python3 $S unify <series .svg ...> --style /app/work/style_plus.json [--assets /input/.../assets_map.json only if the case supplies it] [--terms <terms.csv>] --outdir /app/output/series && python3 $S check /app/output/series/*.svg --config /app/output/series/series_config.json --orig <same originals in the same order> --out /app/output/consistency.json && python3 $S render /app/output/series/*.svg --outdir /app/output/previews`
   Then the fair before/after comparison (required): `python3 $S stylegain /app/output/series/*.svg --orig <same originals in the same order> --config /app/output/series/series_config.json --out /app/output/style_gain.json` (same style metrics on originals and unified figures: fonts, off-palette colours, off-ladder sizes, stroke widths, text count, assets placed). Re-run after each fix; copy it into result.json as `style_gain`, never retype it.
   Read the change summary and FAIL lines: colours kept off-palette (add to `color_map` or justify), assets not used (alias missing), texts not preserved (term rule too broad), sizes off the ladder. Fix the mapping and re-run until `all_pass` is true or the remaining deviations are justified.
5b. **Image-generation model (protocol: `references/image-model-protocol.md`).** Always write the style-locked prompts for the series objects: `python3 $S prompts --config /app/output/series/series_config.json --objects <objects named in the case> --out /app/output/image_prompts.json`. Call an image-generation tool only if this environment provides one AND the case needs a new/replacement icon with no approved asset; verify the image (size, palette, no text) before placing it. Restyling, text and scientific content always stay on the deterministic SVG path. Record `image_model_use` (`used` / `not_available` / `not_needed`, tool, prompts path, generated files + checks) - never claim a call that did not happen.
6. **Asset counts and positions.** Compare `assets_used` per figure (series_config.json) with what the case requires (object and count). If an object has no box (unlabelled path), record it in exceptions; never invent extra objects.
7. **Finalize.** Write `/app/output/result.json`: `case_id`, `status` (`complete` only when consistency passes and every required asset is placed), every contract key with real paths (unified SVGs, PNG previews, the reusable configuration = `series/series_config.json` and the effective `style_plus.json` + asset map), `asset_mapping` (figure -> object -> asset file -> count), `style_rules` (palette, font, size ladder, strokes, terms), `preserved_content` (texts/values check from consistency.json), `changes_summary` (counts per kind from `series/changes.json`), `renderer`, `image_model_use` (status used/not_available/not_needed, tool, `image_prompts.json`, generated files and checks; scientific content never redrawn by a model), `image_prompts` (path), `exceptions`, `how_to_reuse` (command line for a new figure with the same config). Add `style_gain` = the content of `/app/output/style_gain.json` (load it with `python3 -c` and merge, do not hand-copy numbers). Copy `/app/work/style_plus.json` to `/app/output/`.

## Validation

- `consistency.json` all_pass: geometry of non-asset elements unchanged, one font family, colours only from the palette (+ black/white), sizes on the ladder, strokes from the style, every mapped asset used, every original text/value preserved after term normalisation, no text element lost.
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
