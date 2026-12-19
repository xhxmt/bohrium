---
name: research-figure-from-data
description: "Turn a research data table (CSV/XLSX/JSON/SQLite) into publication-ready, verifiable figures: data-structure-driven chart choice with rejected alternatives, colour-blind and grayscale-safe encoding, axis labels with units, defined error bars, n per group, standalone captions, PNG >= 300 dpi + live-text SVG + font-embedded PDF at journal column width, and an element-by-element check that every plotted number is recomputed from the source. Includes the cleaning and statistics records the figure depends on."
---

# Research figures with element-to-data verification

Scripts: `K=/skills/weekly-skill/scripts/dakit.py`. Commands: `references/dakit-commands.md`. Chart rules: `references/chart-guide.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. One `plot` call makes PNG+SVG+PDF+spec+caption; spend the calls on choices and checks.


Call discipline (aim for <= 40 calls): the dakit commands are tested - do not read `dakit.py`/`dakit_core.py` source; their JSON outputs, `self_check`, `chartcheck`, `checknums` and `gain` are the verification. Write a helper script only for something no command covers.

Hard budget gates (the run is cut at 64 calls / 900 s and an unfinished run scores badly): by call 25 or ~400 s a complete result.json and the main deliverables must exist (status `partial` if needed); after call 45 or ~650 s start nothing new (no extra figures/slides/scripts/sensitivity analyses) - only finalize result.json and the report; stop before call 55.

`examples/` in this skill is an invented demo: never read it or reuse its files, numbers or templates in a case; work only from `/input`.
## Workflow

Language: write the report/captions in the language of `task.md`/`case.json` (Chinese case -> Chinese text; keep column names, units and codes exactly as in the data). Figure axis/legend labels: Chinese only if `plot` finds a CJK font (no CJK WARNING); otherwise English labels with a Chinese caption. One version per figure - never a second language edition or a hand-written redraw script.

Input reading: `profile`/`inventory` print `NOTE` lines - headerless files (first row kept as data; UCI iris/wine/concrete columns named from the UCI catalogue, otherwise col_1..n: rename from the case dictionary/.names), header repaired (unquoted commas inside parentheses), and the SQLite table chosen when none is named (auxiliary tables such as `notes` are skipped). Check them against the case; name a table explicitly with `db.sqlite::table`. Record these decisions in result.json `data_quality`/`exceptions`.


1. **Read the case.** `ls -R /input`; `cat /input/case.json` + task file + dictionary/requirements in full. Record `case_id`, every `output_contract` key and required file name/format, the figure purpose (compare / distribution / relationship / trend / composition), required size (column width, dpi, format), language of labels, and any statistics to annotate.
2. **Inventory + profile:** `mkdir -p /app/work /app/output/figures /app/output/results && python3 $K inventory --root /input --out /app/output/inventory.json && python3 $K profile SRC --key <key> --out /app/output/results/profile.json`.
3. **Partial result now:** `python3 $K result --case /input/case.json --set status=partial --out /app/output/result.json`.
4. **Data decisions before drawing** (missing codes, duplicates on the true key, impossible values per dictionary, units). If needed: `/app/work/rules.json` + `python3 $K clean SRC --rules /app/work/rules.json --outdir /app/output/cleaned` and plot `cleaned.csv`. Write the counts you excluded into the caption.
4b. **Fair comparison (1 call, required).** `python3 $K gain --raw SRC --clean <the table you analysed, e.g. /app/output/cleaned/cleaned.csv> --value <main outcome columns, comma list> [--group <g>] [--quality /app/output/cleaned/quality_report.json] --out /app/output/gain_report.json`. It re-reads the same raw input the naive way (pandas defaults: no dedup, codes like -999 as numbers, labels not normalised) and lists every reported number or conclusion that would change. Add a short "naive vs checked reading" table to the report from `gain_report.md`, and pass `--set-json gain_report=/app/output/gain_report.json` to the final `result` call. If it shows no difference, say so - never inflate.
5. **Choose the chart** with `references/chart-guide.md` and write `/app/output/figure_plan.md`: data types, purpose, chosen kind, encoding (x, y, colour/marker, facets), error-bar definition, size/dpi/format, and 1-2 rejected alternatives with the reason.
6. **Statistics the figure shows or implies** (only if asked or if significance marks are drawn): `python3 $K compare SRC --value v --group g --out /app/output/results/<v>_by_<g>.json` or `corr`. Never draw stars without the test file behind them; the caption names the test.
7. **Draw** (a continuous variable that should colour/group the data: `--group <col> --group-bins 3` or `--group-cuts a,b`, never a hand-made binning script; `--kind line` with several observations per x automatically plots mean ± error per x over faint raw points): `python3 $K plot SRC --kind <kind> --y <v> [--x <x>] [--group <g>] [--order A,B,C] [--error ci95|sd|se] [--fit] --xlabel "<Name (unit)>" --ylabel "<Name (unit)>" [--panel a] --width-mm <mm> --height-mm <mm> --dpi <dpi> --out-prefix /app/output/figures/<name>`.
   Look at the printed `checks` and `WARNING` lines (CJK font missing, > 8 categories). Rework if any check fails. Use `--caption "..."` to supply a complete caption (see chart guide section 4), otherwise edit the auto caption in `/app/output/figures/<name>_caption.txt`.
8. **Verify:** `python3 $K chartcheck /app/output/figures/<name>_spec.json --out /app/output/figures/<name>_check.json` -> pass must be true (recomputed n/mean/median/quartiles equal the plotted ones; dpi, size, live text, embedded fonts).
9. **Finalize.** `cp -r /skills/weekly-skill/scripts /app/output/code; mkdir -p /app/output/work_files; cp /app/work/*.json /app/work/*.md /app/output/work_files/ 2>/dev/null`. Write `/app/work/result_draft.json`: `case_id`, `status`, every contract field (figure paths for each format, caption text, code = `/app/output/figures/<name>_plot.py` (standalone matplotlib redraw) plus `reproduce.sh`, data used), `chart_choice` (chosen, why, rejected), `elements` (taken from the spec: per group n/mean/CI or ranges/fit), `checks` (from chartcheck), `data_quality` (exclusions with counts), `exceptions`, `uncertainty`, `reproducibility` (inputs + sha256, `reproduce.sh`, env). Then `python3 $K result --case /input/case.json --base /app/work/result_draft.json --set-json gain_report=/app/output/gain_report.json --out /app/output/result.json` and fix unfilled fields / broken paths.
   Contract fields that name an artifact (table, report, rules, figure, code) get an object with `path` and the content itself when small: `--set-csv <field>=<table.csv>` inlines rows (<= 300), `--set-json <field>=<file.json>` inlines JSON; never only a bare path.

## Validation

- Every requested figure exists in every requested format; PNG dpi and inch size equal the requirement (chartcheck).
- Axis labels have units; error bars defined; n shown; caption readable without the text; legend entries match series.
- Plotted numbers = recomputed numbers (chartcheck pass); bar axes start at zero; log axes labelled.
- Palette colour-blind safe with marker/hatch redundancy; <= 8 categories per panel.
- `result.json` has every `output_contract` key and the exact `case_id`; status `complete` only when all figures pass.

## Failure modes

| Symptom | Action |
|---|---|
| Chinese labels requested, `cjk_fonts` empty | report the limitation; use English labels or install-free fallback (SVG text with a CJK font-family list) and say glyphs depend on the viewer |
| > 8 groups | top-k + "other" or facet; say so in plan |
| Non-numeric or missing values in plotted column | plot excludes them; caption + result state how many |
| Required format not produced (e.g. EPS/TIFF) | use matplotlib directly (`fig.savefig(path, format=..., dpi=...)`) after the spec exists, then re-run chartcheck on the spec; report what was verified |
| matplotlib unavailable | SVG fallback is written; record it as a limitation |
| Budget short | partial result exists; finish the main figure first, then extras |
