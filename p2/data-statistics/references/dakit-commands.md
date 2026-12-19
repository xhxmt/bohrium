# dakit command reference

`K=/skills/weekly-skill/scripts/dakit.py` (Python 3.8+, standard library core; uses scipy/matplotlib when present and says so in `env`).
Every command prints a short summary and, with `--out`, writes JSON that the report and `result.json` cite.
Every invocation is appended to `/app/output/reproduce.sh` automatically (set `DAKIT_LOG` to change), so the run can be replayed.

SRC forms: `file.csv` / `.tsv` / `.txt` (delimiter and encoding sniffed; headerless files get `col_1..col_n`),
`book.xlsx` or `book.xlsx::Sheet`, `records.json`, `db.sqlite::table`, `"db.sqlite::SELECT ... FROM ..."` (read-only).

| Need | Command | Main output keys |
|---|---|---|
| What files exist, sizes, sha256, table shapes, SQLite schema (tables, columns, PK, FK, row counts) | `python3 $K inventory --root /input --out /app/work/inventory.json` | `files[].tables`, `files[].columns`, `env` |
| Field profile: inferred type, missing-like tokens (blank, NA, -999, ND, <LOD), outliers (IQR 1.5/3, robust z), inline units, case/space variants, duplicate keys | `python3 $K profile SRC --key id[,id2] --out F` | `fields[]`, `key_duplicate_groups`, `normalized_key_duplicate_groups` |
| Rule-driven cleaning (never overwrites input) | `python3 $K clean SRC --rules rules.json --outdir D` (`python3 $K rules-help` prints the schema) | `D/cleaned.csv`, `flags.csv`, `changes.csv`, `duplicates.json`, `quality_report.json/.md` with `self_check` |
| SQL query, logged | `python3 $K sql DB --query "SELECT ..." --out F.csv` | prints rows; appends to `/app/work/sql_log.json` (errors recorded, not raised) |
| Descriptives by group (+95% CI of mean, Shapiro-Wilk) | `python3 $K describe SRC --cols a,b --by g --out F` | `results[]` |
| Group comparison with automatic, logged test choice | `python3 $K compare SRC --value v --group g [--groups A,B] [--paired-id id] --out F` | `assumptions`, `decision_log`, `primary_test`, `sensitivity_test`, `effect_size`, `posthoc` |
| Correlation (Pearson + Spearman, Fisher-z CIs, OLS slope CI) | `python3 $K corr SRC --x a --y b --out F` | `pearson`, `spearman`, `normality` |
| Multiple regression (coef CIs, VIF, residual normality, Breusch-Pagan) | `python3 $K regress SRC --y v --x a,b,c --out F` | `coefficients[]`, `r_squared`, `vif` |
| Contingency table (chi-square, Cramer's V, Fisher for 2x2) | `python3 $K chisq SRC --a col --b col --out F` | `table`, `chi2`, `p`, `cramers_v`, `min_expected` |
| Figure (PNG at --dpi, SVG with live text, PDF with embedded TrueType) + spec + caption | `python3 $K plot SRC --kind box/strip/bar/violin/hist/scatter/line/corr --y v [--x x] [--group g] [--error ci95/sd/se] [--fit] --xlabel "..." --ylabel "... (unit)" --out-prefix /app/output/figures/name` (`--width-mm 85` for exact column width) | `name_spec.json` (every plotted number), `name_caption.txt`, `name_plot.py` (short standalone matplotlib script that redraws the figure from the table), `checks` |
| Fair comparison: naive reading of the same raw input vs the cleaned table (n, means, test p per group; issues a naive analysis would miss) | `python3 $K gain --raw SRC --clean cleaned.csv --value v,w --group g --quality quality_report.json --out /app/output/gain_report.json` | `material_differences[]`, `issues_naive_would_miss[]`, `verdict`, `gain_report.md` |
| Re-derive every plotted number from the source and check files/dpi/fonts | `python3 $K chartcheck /app/output/figures/name_spec.json --out F` | `checks[]`, `pass` |
| Write report numbers from JSON, never by hand | `python3 $K fill template.md --json a.json,b.json --out report.md`; placeholder `{{a.primary_test.p\|p}}`, formats `\|p` `\|.2` `\|int` `\|pct` | missing keys listed |
| Check that every number in a report exists in result JSON | `python3 $K checknums report.md --json a.json,b.json [--allow 178] --out F` | `unmatched` (must be empty) |
| Contract-complete result.json | `python3 $K result --case /input/case.json --base /app/work/result_draft.json --out /app/output/result.json` | fills every `output_contract` field (null if absent and lists it in `_contract_check.unfilled_fields`), checks referenced paths; `--set-csv cleaned_table=/app/output/cleaned/cleaned.csv` inlines a table (<= 300 rows, else head) with path, sha256, columns; `--set-json k=F` inlines a JSON file |

Template placeholders use the JSON file's base name: `--json /app/output/results/alcohol_by_class.json` -> `{{alcohol_by_class.effect_size.hedges_g|.2}}`.

Exit code is 0 even for handled problems; read the `ERROR`/`error` lines and record them as exceptions.

Pipeline checkpoints (multi-step runs): `python3 $K checkpoint --step clean --status done --inputs /input/x.csv --outputs /app/output/cleaned/cleaned.csv --note "180->178 rows"` appends to `/app/output/pipeline_state.json` (existence, sha256, row counts; a step declared done with missing outputs is recorded as failed).

## plot: numeric grouping and replicated x
- `--group <numeric col> --group-bins 3` (quantile bins) or `--group-cuts 200,350` turns a continuous variable into ordered groups; the binned table is written to `<prefix>_data.csv`, used by the figure, `chartcheck` and `<prefix>_plot.py`; edges and n per bin are in the spec (`group_binning`). Do not write your own binning script.
- `--kind line` with several observations per x value plots the mean per x with error bars (`--error ci95|sd|se`) and the raw points faint underneath (never connects raw rows); per-x n/mean/err are in the spec (`aggregated_per_x`). Warnings flag x values with n < 3.
- Headerless or header-repaired inputs are frozen to `<prefix>_data.csv` so the standalone script redraws exactly what was plotted.
