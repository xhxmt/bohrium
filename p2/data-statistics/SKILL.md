---
name: research-stats-evidence
description: "Statistical analysis and interpretation of research tables (CSV/XLSX/JSON/SQLite) with a recomputable evidence chain: data-dictionary-first cleaning of missing values, outliers and duplicates, assumption checks that drive the test choice, effect sizes with confidence intervals, multiple-comparison control, and a plain-language interpretation whose every number is filled from result JSON. Use for group comparisons, correlation/regression, contingency tables and descriptive statistics in a fixed case."
---

# Research statistics with a recomputable evidence chain

Scripts: `K=/skills/weekly-skill/scripts/dakit.py` (stdlib core; scipy/matplotlib used when present). Command table: `references/dakit-commands.md`. Method rules: `references/method-guide.md`.
Budget: 64 model calls, 900 s, 16k tokens per reply. Let the scripts compute; never type a statistic by hand.

## Workflow

1. **Read the case completely.** `ls -R /input`, then `cat /input/case.json` and the task file, every dictionary/README/workorder/schema note (`head -c 6000` for long files). Write down: `case_id`, every `output_contract` field (exact key names, types, file names), every question asked, the unit and meaning of each field used, declared missing codes, the grouping variable and the design (independent groups, paired/repeated, regression).
2. **Inventory + profile (one call).**
   `mkdir -p /app/work /app/output/results /app/output/figures && python3 $K inventory --root /input --out /app/work/inventory.json`
   then `python3 $K profile SRC --key <true primary key> --out /app/output/results/profile_<table>.json` for every table you will analyse (SQLite: `db.sqlite::table`).
3. **Save a partial result now** (status `partial`): `python3 $K result --case /input/case.json --set status=partial --out /app/output/result.json`.
4. **Decide the analysis set from the profile + dictionary** and write it to `/app/work/plan.md` (question -> variable(s) -> design -> command). Record exclusions *before* testing:
   - missing codes (`-999`, `NA`, `ND`) are missing, never 0; censored values (`<LOD`) are not imputed;
   - duplicates are judged on the real key (normalized case/space); identical duplicates are removed once, conflicting ones are kept and reported;
   - outliers: keep unless physically impossible per the dictionary; report a sensitivity analysis with/without them when they matter.
   If any cleaning is needed, write `/app/work/rules.json` (`python3 $K rules-help`) and run `python3 $K clean SRC --rules /app/work/rules.json --outdir /app/output/cleaned`; analyse `/app/output/cleaned/cleaned.csv`.
5. **Run the statistics** (each to its own JSON in `/app/output/results/`):
   - groups: `python3 $K compare SRC --value v --group g [--groups A,B] [--paired-id id] --out /app/output/results/<v>_by_<g>.json`
   - association: `python3 $K corr SRC --x a --y b --out ...`; several predictors: `python3 $K regress SRC --y v --x a,b,c --out ...`
   - categorical: `python3 $K chisq SRC --a c1 --b c2 --out ...`; descriptives: `python3 $K describe SRC --cols a,b --by g --out ...`
   - SQL questions: `python3 $K sql DB --query "..." --out /app/output/results/q1.csv` (query text, row count and errors are logged).
   `compare` checks normality (Shapiro-Wilk per group) and equal variance (Brown-Forsythe), then picks Welch t / Mann-Whitney / ANOVA / Welch ANOVA / Kruskal-Wallis / paired t, adds the alternative test as sensitivity, Hedges g / eta^2 / omega^2 / epsilon^2 / Cliff's delta with CIs, and Tukey or Holm-adjusted post-hoc. Read its `decision_log`; override only with a reason written in the report.
   When several outcomes are tested, adjust across them (Holm) and say so.
6. **One figure per main question** that shows the data, not just means: `python3 $K plot SRC --kind box --y v --group g --ylabel "Name (unit)" --out-prefix /app/output/figures/<v>_by_<g>` (scatter `--fit` for correlations), then `python3 $K chartcheck /app/output/figures/<v>_by_<g>_spec.json`.
7. **Report with filled numbers.** Write `/app/work/report_template.md` using placeholders like `{{alcohol_by_class.primary_test.p|p}}`, then
   `python3 $K fill /app/work/report_template.md --json <all result JSONs> --out /app/output/report.md` and
   `python3 $K checknums /app/output/report.md --json <same JSONs> [--allow N_total]`. Fix until `unmatched` is empty.
   For each question the report states: n per group (and exclusions), descriptives with units, assumption results and the chosen test with its reason, statistic (df) and exact p, effect size with 95% CI and direction, post-hoc if any, a plain-language conclusion that separates statistical significance from practical size, limitations (design, missingness, outliers, multiple testing, causality), and what needs human confirmation.
8. **Finalize.** `cp -r /skills/weekly-skill/scripts /app/output/code; mkdir -p /app/output/work_files; cp /app/work/*.json /app/work/*.md /app/output/work_files/ 2>/dev/null` (so `reproduce.sh` runs with `DAKIT=/app/output/code/dakit.py`). Write `/app/work/result_draft.json` with `case_id`, `status`, every contract field filled from your result files (numbers copied from JSON), `analyses` (question, method, key statistics, effect size + CI, conclusion, file paths), `data_quality` (missing, duplicates, outliers, exclusions with counts), `exceptions`, `uncertainty`, `needs_human_confirmation`, `reproducibility` (inputs with sha256 from the inventory, `reproduce.sh`, environment from any JSON `env`). Then
   `python3 $K result --case /input/case.json --base /app/work/result_draft.json --out /app/output/result.json` and fix any `unfilled_fields` / `broken_paths` it prints.
   Contract fields that name an artifact (table, report, rules, figure, code) get an object with `path` and the content itself when small: `--set-csv <field>=<table.csv>` inlines rows (<= 300), `--set-json <field>=<file.json>` inlines JSON; never only a bare path.

## Validation (run before finishing)

- Every `output_contract` field present with the exact key name; `case_id` copied verbatim; status `complete` only if every question was answered.
- `checknums` unmatched list is empty; every figure has `chartcheck` pass=true.
- n used in each test equals the profiled n minus the documented exclusions.
- Effect size and CI reported for every test; p-values never written as 0 (use `< 0.001`); "significant" never turned into "proved".
- Files referenced in `result.json` exist (the `result` command lists broken paths).

## Failure modes

| Symptom | Action |
|---|---|
| Column/unit meaning unclear | Use the dictionary; if absent, state the assumption in `needs_human_confirmation`, do not guess silently |
| Group n < 3, zero variance, all values missing | `compare` returns `error`; report the descriptive result and why no test was run |
| Non-normal small groups / unequal variances | Follow `decision_log` (rank test / Welch); report the other test as sensitivity |
| SQL error or empty result | Keep the logged error, re-check table/column names from the inventory schema, report if still failing |
| matplotlib missing | `plot` writes an SVG fallback; say so |
| Running out of budget | `result.json` already exists from step 3; update it with what is verified and mark the rest as not done |
