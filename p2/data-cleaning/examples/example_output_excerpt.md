# EXAMPLE output excerpt (from `sh run_example.sh`; illustrative only, not a formal case result)

```
clean: 14 -> 13 rows, ... duplicate groups: 2 (S001 exact after case normalization -> merged; S002 conflicting nitrate 12.5 vs 12.6 -> both kept, flagged)
  nitrate   {'entry_missing': 2, 'out_of_range_flagged': 1, 'unparseable': 1}   (g/L and ug/mL rows converted to mg/L, unit column relabelled)
  lead_ugL  {'not_detected': 1, 'below_lod': 2}                                  (no imputation)
self_check=True
```

`compare` then reports Shapiro-Wilk per group, Brown-Forsythe, the chosen test with its reason (`decision_log`), Hedges g with analytic and bootstrap 95% CI, and Cliff's delta; `plot` writes PNG/SVG/PDF + `_spec.json` + caption; `chartcheck` re-derives every plotted statistic from `cleaned.csv`.
