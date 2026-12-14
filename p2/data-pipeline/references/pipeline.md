# Pipeline design: steps, contracts between steps, checkpoints

| Step | Input contract | Output contract (files) | Gate before next step |
|---|---|---|---|
| import | case.json, task, data files, dictionary | `inventory.json` (sha256, shapes, SQLite schema), `profile_<t>.json`, `field_map.csv` when > 1 source | every table the questions need is located; keys identified |
| clean | raw table(s) + `rules.json` (each rule cites its source) | `cleaned/cleaned.csv` (+ `source_row`), `flags.csv`, `changes.csv`, `duplicates.json`, `quality_report.json/.md` | `self_check.pass`; exclusions counted |
| analyse | cleaned table(s) | one JSON per question (`compare`/`corr`/`regress`/`chisq`/`describe`/`sql`) | n used = cleaned n minus documented exclusions |
| visualise | cleaned table + analysis JSON | `figures/<name>.png/.svg/.pdf`, `_spec.json`, `_caption.txt`, `_check.json` | chartcheck pass |
| report | all JSON | `report.md` (filled), `checknums` result | unmatched numbers = 0 |
| deliver | everything | `result.json` (contract-complete), `pipeline_state.json`, `reproduce.sh`, `code/` | `result` prints no unfilled/broken |

Why checkpoints: each record holds the sha256 and row counts of the step's outputs, so a reviewer (or a re-run) can see exactly where numbers changed; a step declared done whose outputs are missing is stored as failed automatically.

Field alignment template (`field_map.csv`):

```
source,field,canonical,type,unit,conversion,key_role,note
wine.csv,alcohol,alcohol,float,% v/v,,,
wine.sqlite:wine,alcohol,alcohol,float,% v/v,,,same snapshot as CSV
labs.csv,SampleID,sample_id,str,,upper+strip,primary,
```

Typical multi-table checks: `python3 $K sql DB --query "SELECT COUNT(*), COUNT(DISTINCT id) FROM t"` (key uniqueness); `"SELECT COUNT(*) FROM a LEFT JOIN b ON a.id=b.id WHERE b.id IS NULL"` (orphans); compare row counts and means of the same field across CSV and SQLite snapshots (`describe`) and report any difference.
