# Writing rules.json: from dictionary/workorder to field rules

## 1. Status taxonomy (never collapse these into one "NA", never into 0)

| Raw examples | Status | Meaning | Value in cleaned.csv |
|---|---|---|---|
| blank, `NA`, `N/A`, `null`, `.` | `entry_missing` | not entered / lost in transcription | empty |
| `-999`, `-9999`, `9999` (declared) | `entry_missing` (map in `missing_tokens`) | sentinel code | empty |
| `-999` (NOT declared) | `sentinel_missing` | looks like a code; confirm with dictionary | empty + flag |
| `ND`, `n.d.`, `not detected`, `未检出` | `not_detected` | measured, below detection | empty (no imputation) |
| `<0.5`, `≤LOQ` | `below_lod` (censored) | measured, below limit; limit kept in `rule` | empty unless `"censored_value": "keep"` |
| `NR`, `not reported` | map to `not_reported` | publication did not report | empty |
| `0`, `0.0` | `ok` | true zero (only if the method can measure zero) | 0 |
| value < declared LOD | `below_lod` (flag) | numeric but under LOD | kept, flagged (or `below_lod_action: set_missing`) |
| outside physical range | `out_of_range_flagged` / `_removed` / `capped` | per `range_action` | per action |
| `abc`, `12..3` | `unparseable` | not a number | empty + flag |
| unit spelling not in `convert` | `unit_unknown` | cannot convert safely | empty + flag |

## 2. Worked example (dictionary rows -> rules)

Dictionary: `crp` reported value, target mg/L; `mg/dL` x10, `µg/L` x0.001, `μg/mL` x1; `NR` not reported; `<x` below detection.
Dictionary: key = (study_id, arm), case/space-insensitive. `n` integer >= 1, `-999` not entered. `age_years` "mean ± SD" or "mean (SD)".

```json
{
 "key": ["study_id", "arm"],
 "fix_mojibake": true,
 "missing_tokens": {"": "entry_missing", "-999": "entry_missing", "NR": "not_reported"},
 "columns": {
  "study_id": {"type": "str", "source": "dictionary: key"},
  "arm": {"type": "category", "map": {"control": "Control", "statin": "Statin"}, "map_strict": true, "source": "dictionary: arm"},
  "n": {"type": "int", "range": [1, null], "range_action": "flag", "source": "dictionary: n >= 1"},
  "age_years": {"type": "mean_sd", "spread": "sd", "nonnegative": true, "source": "dictionary + workorder W3"},
  "crp": {"type": "float", "unit": "mg/L", "unit_column": "crp_unit",
          "convert": {"mg/L": 1, "mg/dL": 10, "µg/L": 0.001, "μg/L": 0.001, "ug/L": 0.001, "μg/mL": 1, "µg/mL": 1, "ug/mL": 1},
          "source": "dictionary: crp + workorder W4"},
  "ldl": {"type": "float", "unit": "mmol/L", "range": [0.5, 10], "range_action": "flag", "source": "dictionary: plausible 0.5-10"},
  "followup_date": {"type": "date", "date_formats": ["%Y-%m-%d", "%d/%m/%Y"], "source": "workorder W6"}
 },
 "dedup": {"key": ["study_id", "arm"], "normalize": true, "keep": "first", "conflict": "flag", "source": "workorder W2"}
}
```

Notes: unit spellings are matched after lower-casing and mapping µ/μ to u, so `µg/L`, `μg/L`, `ug/L` all hit the same factor; list each spelling the profile shows anyway (it documents what was seen). `-999` must be in `missing_tokens` *and* the dictionary; if it is only in the data, leave it as `sentinel_missing` and ask. Keys are compared after trimming and lower-casing (`normalize: true`), so `garcia2021 ` / `statin` duplicates `Garcia2021` / `Statin`.

## 3. Duplicate decisions

| Group kind (duplicates.json) | Meaning | Action |
|---|---|---|
| `exact_after_normalization` | same record typed twice / case variants | keep one (policy), log the dropped `source_row` |
| `complementary_missing` | same key, one row has blanks the other fills | keep the most complete (`keep: most_complete`) only if the workorder allows; otherwise first + note |
| `conflicting_values` | same key, different non-missing values | keep all, `duplicate_conflict` flag, list fields; human confirmation |

## 4. Report numbers must match the table

`quality_report.json` is computed from the written files and re-checked (`self_check`): rows out, flags, changes, per-field non-missing counts. Copy numbers from it (or use `dakit fill`) and run `dakit checknums` on any prose report.
