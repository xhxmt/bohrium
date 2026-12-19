---
name: research-table-cleaning-audit
description: "Dictionary- and workorder-driven cleaning of research tables (CSV/TSV/XLSX/JSON/SQLite, including transcribed published aggregate tables with injected storage/encoding faults): missing-value status codes (entry missing vs not detected vs below LOD vs true zero), physical-range outliers, key-based duplicate groups, unit/decimal/encoding/date normalization, and a field-level quality report whose numbers are self-checked against the cleaned table. No imputation; every change is logged and reversible."
---

# Research table cleaning with an auditable, reversible change log

Scripts: `K=/skills/weekly-skill/scripts/dakit.py` (stdlib core). Commands: `references/dakit-commands.md`. Rule authoring: `references/cleaning-rules.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. Scripts do the counting; you decide the rules from the documents.


Call discipline (aim for <= 40 calls): the dakit commands are tested - do not read `dakit.py`/`dakit_core.py` source; their JSON outputs, `self_check`, `chartcheck`, `checknums` and `gain` are the verification. Write a helper script only for something no command covers.

Hard budget gates (the run is cut at 64 calls / 900 s and an unfinished run scores badly): by call 25 or ~400 s a complete result.json and the main deliverables must exist (status `partial` if needed); after call 45 or ~650 s start nothing new (no extra figures/slides/scripts/sensitivity analyses) - only finalize result.json and the report; stop before call 55.

`examples/` in this skill is an invented demo: never read it or reuse its files, numbers or templates in a case; work only from `/input`.
## Workflow

Language: write the report/captions in the language of `task.md`/`case.json` (Chinese case -> Chinese text; keep column names, units and codes exactly as in the data). Figure axis/legend labels: Chinese only if `plot` finds a CJK font (no CJK WARNING); otherwise English labels with a Chinese caption. One version per figure - never a second language edition or a hand-written redraw script.

Input reading: `profile`/`inventory` print `NOTE` lines - headerless files (first row kept as data; UCI iris/wine/concrete columns named from the UCI catalogue, otherwise col_1..n: rename from the case dictionary/.names), header repaired (unquoted commas inside parentheses), and the SQLite table chosen when none is named (auxiliary tables such as `notes` are skipped). Check them against the case; name a table explicitly with `db.sqlite::table`. Record these decisions in result.json `data_quality`/`exceptions`.


1. **Read everything first.** `ls -R /input`; `cat /input/case.json` and the task file; then the data dictionary, the per-metric unit/QC rules and the cleaning workorder in full (`head -c 8000` per file if long). Note: `case_id`; every `output_contract` key; each workorder step (number them W1, W2, ...); the true primary key; each field's type, unit, allowed range, missing codes, LOD/LOQ, rounding/significant digits; what must NOT be done (e.g. no imputation, no population statistics).
2. **Inventory and profile (one call):**
   `mkdir -p /app/work /app/output && python3 $K inventory --root /input --out /app/output/inventory.json && python3 $K profile SRC --key <key> --out /app/output/profile_before.json`
   Read the profile summary: missing-like tokens per field, `-999`-style sentinels, `<x` censored cells, text in numeric fields, inline units, case/space variants, mojibake cells, key and normalized-key duplicate groups, `headerless` note.
3. **Save a partial result immediately:** `python3 $K result --case /input/case.json --set status=partial --out /app/output/result.json`.
4. **Write `/app/work/rules.json`** (schema: `python3 $K rules-help`; worked example in `references/cleaning-rules.md`). One entry per field the dictionary/QC rules govern, each with `"source"` citing the dictionary row / QC rule / workorder step. Decide, per field:
   - which raw tokens mean entry missing, not detected, below LOD, not reported, not applicable (status, never a number);
   - target unit and conversion factors for every unit spelling seen in the profile (`mg/L`, `mg L-1`, `ug/mL`, `μg/mL`), with the unit column if units are per row;
   - physical range and action (`flag` by default; `set_missing` only when the rule says impossible values are invalid; `cap` only if the workorder asks);
   - categories map for case/space/spelling variants; date formats; `mean_sd` for "12.3 ± 1.2" / "12.3 (1.2)" cells; `fix_mojibake: true` when the profile shows Ã/Â/Î sequences or the file was not UTF-8;
   - dedup key, normalization and keep policy from the workorder; conflicting duplicates stay and are flagged.
   Do not impute, interpolate, average or "correct" a value unless a rule explicitly gives the replacement.
5. **Run:** `python3 $K clean SRC --rules /app/work/rules.json --outdir /app/output/cleaned`. Outputs: `cleaned.csv` (with `source_row` back-reference and `row_flags`), `flags.csv`, `changes.csv`, `duplicates.json`, `raw_snapshot/` (byte copy + sha256), `quality_report.json/.md` with `self_check`. Repeat for every table in scope. If self_check fails or the summary shows a surprise (e.g. many `unparseable`), fix the rule (not the data) and rerun.
6. **Verify against the workorder:** `python3 $K profile /app/output/cleaned/cleaned.csv --key source_row --out /app/output/profile_after.json`. Make a table W-step -> what was done -> evidence file/count. If a step cannot be done from the given material, say so.
6b. **Fair comparison (1 call, required).** `python3 $K gain --raw SRC --clean <the table you analysed, e.g. /app/output/cleaned/cleaned.csv> --value <main outcome columns, comma list> [--group <g>] [--quality /app/output/cleaned/quality_report.json] --out /app/output/gain_report.json`. It re-reads the same raw input the naive way (pandas defaults: no dedup, codes like -999 as numbers, labels not normalised) and lists every reported number or conclusion that would change. Add a short "naive vs checked reading" table to the report from `gain_report.md`, and pass `--set-json gain_report=/app/output/gain_report.json` to the final `result` call. If it shows no difference, say so - never inflate.
7. **Report** `/app/output/cleaning_report.md`: inputs (paths, sha256, encoding detected), rules table (field, rule, source), per-field counts copied from `quality_report.json` (or filled with `python3 $K fill`), duplicate groups and decisions, every flagged value needing human confirmation, what was deliberately not done (no imputation), how to re-run (`sh /app/output/reproduce.sh` with `DAKIT=/app/output/code/dakit.py`). Run `python3 $K checknums /app/output/cleaning_report.md --json /app/output/cleaned/quality_report.json` and fix unmatched numbers.
8. **Finalize:** `cp -r /skills/weekly-skill/scripts /app/output/code; mkdir -p /app/output/work_files; cp /app/work/*.json /app/work/*.md /app/output/work_files/ 2>/dev/null; cp /app/work/rules.json /app/output/rules.json`. Write `/app/work/result_draft.json` with `case_id`, `status`, all contract fields (map each to the produced evidence: cleaned table path, quality report numbers, rules, logs), `workorder_steps` (step, action, evidence, status), `field_issues` (field, issue, count, action, rule source), `duplicates`, `exceptions` (unparseable values, unknown units, conflicts, missing files) and `needs_human_confirmation`, `reproducibility` (inputs + sha256, rules.json, reproduce.sh, tool version). Then `python3 $K result --case /input/case.json --base /app/work/result_draft.json --set-csv <cleaned-table contract field>=/app/output/cleaned/cleaned.csv --set-json <quality-report field>=/app/output/cleaned/quality_report.json --set-json <rules field>=/app/output/rules.json --set-json gain_report=/app/output/gain_report.json --out /app/output/result.json` (use the contract's own key names).
   Contract fields that name an artifact (table, report, rules, figure, code) get an object with `path` and the content itself when small: `--set-csv <field>=<table.csv>` inlines rows (<= 300), `--set-json <field>=<file.json>` inlines JSON; never only a bare path.

## Validation

- `quality_report.json.self_check.pass` is true for every table; counts in the report and result.json equal the CSV row counts.
- Each rule has a `source`; each workorder step has an evidence line; nothing imputed unless a rule says so.
- `cleaned.csv` keeps `source_row`; `changes.csv` holds raw -> new for every altered cell; raw input untouched (`raw_snapshot` sha256 = inventory sha256).
- Units after cleaning are single per field and written in the header or rule; decimals not silently truncated (rounding only when the dictionary specifies significant digits).
- Every `output_contract` field present; `case_id` verbatim; status `complete` only if every workorder step is done.

## Failure modes

| Symptom | Action |
|---|---|
| Decode notes / mojibake in inventory | `fix_mojibake: true`; check `changes.csv` encoding_repaired rows; unknown cases -> human confirmation |
| Unit spelling not in convert map (`unit_unknown`) | add the spelling only if the dictionary defines it; otherwise leave flagged |
| Same key, different values | stays as `duplicate_conflict`; list both rows and fields; never pick one silently |
| Value outside physical range | flag (or remove/cap only per rule); show raw value and rule |
| Headerless or ragged file | inventory note; map `col_n` names from the dictionary via `rename`; report ragged rows |
| Empty table / all-missing column / missing file | record in `exceptions`, keep going with other tables |
| Budget short | result.json from step 3 exists; update with finished tables and list the rest as not done |
