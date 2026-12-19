---
name: multistep-research-data-pipeline
description: "Run a multi-step research data analysis end to end in one environment - import and field alignment (CSV/XLSX/JSON/SQLite, multiple tables), dictionary-driven cleaning, assumption-checked statistics with effect sizes and CIs, verified figures, and a report whose numbers are filled from result files - with a checkpoint per step (inputs/outputs sha256, row counts), failure isolation and a replayable command log."
---

# Multi-step research data pipeline with checkpoints

Scripts: `K=/skills/weekly-skill/scripts/dakit.py`. Commands: `references/dakit-commands.md`. Methods: `references/method-guide.md`. Charts: `references/chart-guide.md`. Pipeline design: `references/pipeline.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. Batch several commands per call with `&&`/`;` and keep outputs short.


Call discipline (aim for <= 40 calls): the dakit commands are tested - do not read `dakit.py`/`dakit_core.py` source; their JSON outputs, `self_check`, `chartcheck`, `checknums` and `gain` are the verification. Write a helper script only for something no command covers.

Hard budget gates (the run is cut at 64 calls / 900 s and an unfinished run scores badly): by call 25 or ~400 s a complete result.json and the main deliverables must exist (status `partial` if needed); after call 45 or ~650 s start nothing new (no extra figures/slides/scripts/sensitivity analyses) - only finalize result.json and the report; stop before call 55.

`examples/` in this skill is an invented demo: never read it or reuse its files, numbers or templates in a case; work only from `/input`.
Language: write the report/captions in the language of `task.md`/`case.json` (Chinese case -> Chinese text; keep column names, units and codes exactly as in the data). Figure axis/legend labels: Chinese only if `plot` finds a CJK font (no CJK WARNING); otherwise English labels with a Chinese caption. One version per figure - never a second language edition or a hand-written redraw script.

Input reading: `profile`/`inventory` print `NOTE` lines - headerless files (first row kept as data; UCI iris/wine/concrete columns named from the UCI catalogue, otherwise col_1..n: rename from the case dictionary/.names), header repaired (unquoted commas inside parentheses), and the SQLite table chosen when none is named (auxiliary tables such as `notes` are skipped). Check them against the case; name a table explicitly with `db.sqlite::table`. Record these decisions in result.json `data_quality`/`exceptions`.

## Pipeline (each step ends with a checkpoint)

0. **Brief (2 calls).** `ls -R /input; cat /input/case.json /input/task.md`, then every dictionary/README/workorder (`head -c 6000`). Write `/app/work/plan.md`: questions Q1..Qn, tables and fields per question (with units), join keys, required outputs and `output_contract` keys, budget plan. Save `python3 $K result --case /input/case.json --set status=partial --out /app/output/result.json`.
1. **Import + field alignment.** `mkdir -p /app/work /app/output/{results,figures} && python3 $K inventory --root /input --out /app/output/inventory.json`, then `python3 $K profile SRC --key <key> --out /app/output/results/profile_<t>.json` per table. For several tables/sources write `/app/output/field_map.csv` (source, field, canonical name, type, unit, conversion, key role) and check join keys with `python3 $K sql` (SQLite) or `profile --key`. Mismatches (names, types, units, keys not found in the other table) go into `exceptions`.
   `python3 $K checkpoint --step import --status done --inputs <sources> --outputs /app/output/inventory.json --note "<tables, rows>"`
2. **Clean.** `/app/work/rules.json` from the dictionary (`python3 $K rules-help`): missing codes -> status (never 0), units, physical ranges (flag), category variants, dedup on the true key (conflicts kept and flagged). `python3 $K clean SRC --rules /app/work/rules.json --outdir /app/output/cleaned`; self_check must pass. No imputation unless the task defines it.
   `python3 $K checkpoint --step clean --inputs SRC --outputs /app/output/cleaned/cleaned.csv,/app/output/cleaned/quality_report.json --note "<rows in -> out, flags>"`
2b. **Fair comparison (1 call, required).** `python3 $K gain --raw SRC --clean <the table you analysed, e.g. /app/output/cleaned/cleaned.csv> --value <main outcome columns, comma list> [--group <g>] [--quality /app/output/cleaned/quality_report.json] --out /app/output/gain_report.json`. It re-reads the same raw input the naive way (pandas defaults: no dedup, codes like -999 as numbers, labels not normalised) and lists every reported number or conclusion that would change. Add a short "naive vs checked reading" table to the report from `gain_report.md`, and pass `--set-json gain_report=/app/output/gain_report.json` to the final `result` call. If it shows no difference, say so - never inflate.
3. **Analyse.** One JSON per question: `compare` / `corr` / `regress` / `chisq` / `describe` / `sql` into `/app/output/results/`. Follow the `decision_log` (assumptions -> test), report effect sizes with CIs, adjust multiple tests (Holm). `checkpoint --step analyse --outputs <jsons>`.
4. **Visualise.** (continuous grouping variable: `--group <col> --group-bins 3`; replicated x in a line plot is averaged per x automatically) One verified figure per main question: `python3 $K plot ... --out-prefix /app/output/figures/<name>` then `python3 $K chartcheck /app/output/figures/<name>_spec.json`. `checkpoint --step visualise --outputs <png,svg,pdf,spec>`.
5. **Report.** `/app/work/report_template.md` with `{{file.key|fmt}}` placeholders -> `python3 $K fill ... --out /app/output/report.md` -> `python3 $K checknums /app/output/report.md --json <jsons>` (unmatched must be empty). Sections: question, data and exclusions (counts), method and why, results (statistic, df, p, effect size + CI), figure reference + caption, interpretation (statistical vs practical), limitations, needs human confirmation, how to re-run. `checkpoint --step report --outputs /app/output/report.md`.
6. **Deliver.** `cp -r /skills/weekly-skill/scripts /app/output/code; mkdir -p /app/output/work_files; cp /app/work/*.json /app/work/*.md /app/output/work_files/ 2>/dev/null`. Draft `/app/work/result_draft.json`: `case_id`, `status`, every contract field, `steps` (copy of pipeline_state: step, status, outputs), `answers` per question (numbers copied from JSON + file path), `data_quality`, `figures`, `exceptions`, `uncertainty`, `needs_human_confirmation`, `reproducibility` (`reproduce.sh`, inputs sha256, env). `python3 $K result --case /input/case.json --base /app/work/result_draft.json --set-json gain_report=/app/output/gain_report.json --out /app/output/result.json`.
   Contract fields that name an artifact (table, report, figure, code) get an object with `path` and the content itself when small: `--set-csv <field>=<table.csv>` inlines rows (<= 300), `--set-json <field>=<file.json>` inlines JSON; never only a bare path.

## Failure isolation and recovery

- A failing step records `checkpoint --status failed --note "<error>"` and the pipeline continues with what does not depend on it; dependent steps are `skipped` with the reason. Never fabricate a downstream number.
- Re-running is safe: commands only write under `/app/output` and `/app/work`; inputs are read-only and snapshotted with sha256 by `clean`.
- `/app/output/reproduce.sh` (auto-logged) + `pipeline_state.json` let anyone replay and compare hashes/row counts step by step.

## Validation

- `pipeline_state.json`: every step done or explained; row counts consistent (import -> clean -> analysis n).
- `quality_report.json.self_check.pass`, every `chartcheck` pass, `checknums` unmatched empty.
- Each answer in result.json cites its JSON/CSV file; every `output_contract` key present; `case_id` verbatim; status `complete` only if all questions answered.

## Failure modes

| Symptom | Action |
|---|---|
| Table/column not found, key mismatch between tables | inventory schema + `profile --key`; record unmatched keys and counts; join only on verified keys |
| Type mismatch (numbers as text, decimal commas, units in cells) | profile shows it; handle with rules (`type`, `convert`, `unit_column`) |
| Division by zero / empty group / n < 3 | command returns an `error` field; report descriptives only |
| SQLite locked/corrupt, encoding errors | logged by `sql`/`inventory`; try the CSV snapshot if provided; report |
| Time running out | finish result.json with completed steps; mark remaining steps `skipped` |
