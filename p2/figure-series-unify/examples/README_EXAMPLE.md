# EXAMPLE (invented figures, not a formal case)
`series_a.svg` and `series_b.svg` draw the same sample tube differently (red rectangle vs. orange ellipse), use Times New Roman vs. Arial, 18/11 px vs. 16/13 px text, stroke widths 2.5/3 vs. 1, and say "Specimen" vs. "Sample".
Run:
```sh
python3 ../scripts/svgseries.py unify series_a.svg series_b.svg --style style.json --assets assets_map.json --terms terms.csv --outdir /tmp/series_out
python3 ../scripts/svgseries.py check /tmp/series_out/series_a.svg /tmp/series_out/series_b.svg --config /tmp/series_out/series_config.json --orig series_a.svg series_b.svg
```
Expected (EXAMPLE): both tubes replaced by `sample_tube.svg`, incubator and plate reader by their assets, Arial everywhere, titles 16 px and labels 12 px, outlines 1.5 and connectors 2, "Specimen" -> "Sample", "37 °C, 24 h" and "OD600 = 0.42" unchanged; consistency all_pass = true.
