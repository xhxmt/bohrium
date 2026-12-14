# EXAMPLE data dictionary (invented, for the minimal example only)
| field | meaning | type | unit | rules |
|---|---|---|---|---|
| sample_id | sample key, case-insensitive | str | - | primary key |
| site | sampling site | category | - | North/South/East/West |
| date | sampling date | date | - | ISO 8601 |
| nitrate | nitrate concentration | float | mg/L | unit per row in `unit`; g/L x1000, ug/mL x1; valid 0-500; -999 = not entered |
| lead_ugL | dissolved lead | float | ug/L | LOD 0.5; ND = not detected; never impute |
| group | treatment arm | category | - | control/treated |
