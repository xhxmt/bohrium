---
name: multistep-research-data-pipeline
description: "Run a multi-step research data analysis end to end in one environment - import and field alignment (CSV/XLSX/JSON/SQLite, multiple tables), dictionary-driven cleaning, assumption-checked statistics with effect sizes and CIs, verified figures, and a report whose numbers are filled from result files - with a checkpoint per step (inputs/outputs sha256, row counts), failure isolation and a replayable command log."
---

# Multi-step research data pipeline with checkpoints

Scripts: `K=/skills/weekly-skill/scripts/dakit.py`. Commands: `references/dakit-commands.md`. Methods: `references/method-guide.md`. Charts: `references/chart-guide.md`. Pipeline design: `references/pipeline.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. Batch several commands per call with `&&`/`;` and keep outputs short.

## Pipeline (each step ends with a checkpoint)

0. **Brief (2 calls).** `ls -R /input; cat /input/case.json /input/task.md`, then every dictionary/README/workorder (`head -c 6000`). Write `/app/work/plan.md`: questions Q1..Qn, tables and fields per question (with units), join keys, required outputs and `output_contract` keys, budget plan. Save `python3 $K result --case /input/case.json --set status=partial --out /app/output/result.json`.
1. **Import + field alignment.** `mkdir -p /app/work /app/output/{results,figures} && python3 $K inventory --root /input --out /app/output/inventory.json`, then `python3 $K profile SRC --key <key> --out /app/output/results/profile_<t>.json` per table. For several tables/sources write `/app/output/field_map.csv` (source, field, canonical name, type, unit, conversion, key role) and check join keys with `python3 $K sql` (SQLite) or `profile --key`. Mismatches (names, types, units, keys not found in the other table) go into `exceptions`.
   `python3 $K checkpoint --step import --status done --inputs <sources> --outputs /app/output/inventory.json --note "<tables, rows>"`
2. **Clean.** `/app/work/rules.json` from the dictionary (`python3 $K rules-help`): missing codes -> status (never 0), units, physical ranges (flag), category variants, dedup on the true key (conflicts kept and flagged). `python3 $K clean SRC --rules /app/work/rules.json --outdir /app/output/cleaned`; self_check must pass. No imputation unless the task defines it.
   `python3 $K checkpoint --step clean --inputs SRC --outputs /app/output/cleaned/cleaned.csv,/app/output/cleaned/quality_report.json --note "<rows in -> out, flags>"`
3. **Analyse.** One JSON per question: `compare` / `corr` / `regress` / `chisq` / `describe` / `sql` into `/app/output/results/`. Follow the `decision_log` (assumptions -> test), report effect sizes with CIs, adjust multiple tests (Holm). `checkpoint --step analyse --outputs <jsons>`.
4. **Visualise.** One verified figure per main question: `python3 $K plot ... --out-prefix /app/output/figures/<name>` then `python3 $K chartcheck /app/output/figures/<name>_spec.json`. `checkpoint --step visualise --outputs <png,svg,pdf,spec>`.
5. **Report.** `/app/work/report_template.md` with `{{file.key|fmt}}` placeholders -> `python3 $K fill ... --out /app/output/report.md` -> `python3 $K checknums /app/output/report.md --json <jsons>` (unmatched must be empty). Sections: question, data and exclusions (counts), method and why, results (statistic, df, p, effect size + CI), figure reference + caption, interpretation (statistical vs practical), limitations, needs human confirmation, how to re-run. `checkpoint --step report --outputs /app/output/report.md`.
6. **Deliver.** `cp -r /skills/weekly-skill/scripts /app/output/code; mkdir -p /app/output/work_files; cp /app/work/*.json /app/work/*.md /app/output/work_files/ 2>/dev/null`. Draft `/app/work/result_draft.json`: `case_id`, `status`, every contract field, `steps` (copy of pipeline_state: step, status, outputs), `answers` per question (numbers copied from JSON + file path), `data_quality`, `figures`, `exceptions`, `uncertainty`, `needs_human_confirmation`, `reproducibility` (`reproduce.sh`, inputs sha256, env). `python3 $K result --case /input/case.json --base /app/work/result_draft.json --out /app/output/result.json`.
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
