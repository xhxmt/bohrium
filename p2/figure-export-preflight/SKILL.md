---
name: figure-export-preflight
description: "Export a matplotlib figure script (make_figure()) to a journal/print specification - TIFF, PDF or EPS with exact physical size, dpi, RGB/CMYK/grayscale, compression, embedded fonts (Type42) or outlined text, flattened transparency, minimum line width and file-size limit - and write preflight.json whose measured values are read back from the produced file (TIFF tags, PDF/EPS content streams, fonts, colour operators, page box, rendering). Run as: python3 /skills/weekly-skill/export_artwork.py <requirements.json> <figure_script.py> <output_dir>."
---

# Specification export and file preflight

Script (package root): `X=/skills/weekly-skill/export_artwork.py` - call exactly `python3 $X <requirements.json> <figure_script.py> <output_dir>`. Rules and measurement methods: `references/preflight-rules.md`.
Budget: 64 model calls, 900 s. The script does the export and the measuring in one run (seconds).

## Workflow

1. **Read the case (1 call).** `ls -R /input; cat /input/case.json /input/task.md`; `cat` the requirements JSON and the figure script. Record `case_id`, every `output_contract` key, the required `file_name`, format, size + unit, dpi, colour mode, compression, font rule (embed / Type42 / outline), transparency rule, minimum line width, maximum file size. Note requirement keys the script may not know (it reads common spellings: `file_name`, `format`, `width_mm`/`height_mm` or `size{width,height,unit}`, `dpi`, `color_mode`, `compression`, `fonts`, `transparency`, `min_line_width(_pt|_mm)`, `max_file_size(_mb|_kb)`); if a key is unusual, write `/app/work/req_normalized.json` with the standard keys AND keep the original values (state this in result.json).
2. **Export + measure (1 call):** `mkdir -p /app/output && python3 $X <requirements.json> <figure_script.py> /app/output`
   Output: the file named exactly `file_name`, `preflight.json` (each item: `required`, `measured`, `pass`, `method`; `all_pass`; `checks` list), `export_log.json` (parsed requirements, every adjustment such as raised line widths or flattened alpha), `preflight_preview.png` (render of the produced file).
3. **Read `preflight.json`.** For each failing item decide: (a) a script-side fix exists (e.g. unusual key -> normalized requirements, missing font family -> install-free alternative named in the requirement) -> re-run; (b) the requirement cannot be met in this environment (e.g. CMYK PDF without ghostscript, outlined text without ghostscript) -> keep the honest FAIL and explain. Never edit `preflight.json` by hand; values must come from the file.
4. **Finalize.** Write `/app/output/result.json`: `case_id`, `status` (`complete` only if `all_pass` is true), every `output_contract` key with the real file names (exported file, `preflight.json`), `requirements` (as given + normalized), `adjustments` (from export_log: size set, line widths raised, transparency flattened, colour conversion method), `tools` (`measured_with`), `exceptions` (each failing item with the reason), and the statement that no external software compatibility was tested unless it was.

## Validation

- The exported file exists with exactly the required name and format signature; `preflight.json` has `required` / `measured` / `pass` for every specified item and `all_pass`.
- Physical size within 0.5 mm; TIFF pixel dimensions = size x dpi and the dpi tag set; compression tag as required; colour mode as required.
- PDF/EPS: fonts embedded (or no font objects when outlining is required), minimum line width measured from the content stream, transparency objects absent when flattening is required.
- Rendered preview has content and no ink on the outer border (nothing clipped); `result.json` complete with exact `case_id`.

## Failure modes

| Symptom | Action |
|---|---|
| `make_figure()` raises | read the script error, report; do not rewrite the scientific content |
| Size wrong after export | the script fixes size before export (no tight bbox); check units in requirements (mm/cm/in/pt) |
| CMYK/grayscale PDF needs ghostscript and it is absent | file stays RGB, item FAILS honestly; TIFF/EPS conversions work without it |
| Text must be outlined | needs ghostscript (`-dNoOutputFonts`); otherwise FAIL + explanation |
| Raster upscaling requested | never claim restored detail by changing the dpi tag; the figure is re-rendered at the requested dpi from vector content |
| File too large | TIFF: use LZW/ZIP if allowed; PDF/EPS: reduce rasterised elements; report if impossible |
