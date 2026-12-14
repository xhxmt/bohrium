# Method guide: from design and data to test, effect size and wording

## 1. Test choice (what `dakit compare` does, so you can explain it)

| Design | Normal in every group (Shapiro p >= 0.05) or all n >= 30 | Otherwise (small, non-normal) | Effect size (95% CI) | Post-hoc |
|---|---|---|---|---|
| 2 independent groups | Welch t-test (default; Student t reported only for reference) | Mann-Whitney U | mean difference with Welch CI; Hedges g (analytic + bootstrap CI); rank-biserial / Cliff's delta | - |
| >= 3 groups, equal variances (Brown-Forsythe p >= 0.05) | one-way ANOVA | Kruskal-Wallis | eta^2 (bootstrap CI), omega^2; epsilon^2 for KW | Tukey HSD (scipy) or Holm-adjusted Welch t |
| >= 3 groups, unequal variances | Welch ANOVA | Kruskal-Wallis | as above | Holm-adjusted Welch t (Games-Howell substitute) |
| paired / repeated (same subject twice) | paired t on differences | Wilcoxon signed-rank | mean difference CI, Cohen dz | - |
| two continuous variables | Pearson r (linear) | Spearman rho (monotonic / outliers) | r or rho with Fisher-z CI; OLS slope CI | - |
| several predictors | OLS regression | report robust caveat if residuals non-normal / heteroscedastic (Breusch-Pagan) | coefficients with CI, R^2, adj R^2, VIF | - |
| two categorical variables | chi-square of independence | Fisher exact (2x2) or merge levels when expected < 5 | Cramer's V | standardized residuals by hand if asked |

Rules: never run a two-sample t-test on three groups; never treat paired data as independent; with k outcomes or k pairwise tests, control family-wise error (Holm) and say which family; bootstrap uses seed 20261214, B=2000, percentile CI.

## 2. Data handling before tests

- Missing codes from the dictionary (`-999`, `NA`, `ND`, `<LOD`) are missing or censored, never zero; report how many rows each analysis lost.
- Duplicates: decide on the dictionary's key, after trimming spaces and case. Remove exact duplicates once; keep and report conflicting duplicates.
- Outliers: flag with IQR 1.5/3 and robust z > 3.5; remove only values that are physically impossible per the dictionary (negative concentration, percentage > 100). If an extreme but possible value changes the conclusion, report both analyses.
- Units: analyse in the dictionary's unit; convert explicitly with a logged factor; state units in every table and axis.

## 3. Interpretation template (per question)

> Q: <question>. Data: <table>, n = <n per group> after excluding <k> rows (<reason>).
> Descriptives: <group> mean (SD) / median (IQR) in <unit>.
> Assumptions: Shapiro-Wilk <p per group>; Brown-Forsythe p = <p> -> <test> chosen because <reason>.
> Result: <statistic>(<df>) = <value>, p = <p>; <effect size> = <value> [95% CI <lo>, <hi>] (<direction>).
> Post-hoc: <pairs with adjusted p>.
> Meaning: <statistically significant or not> and <practically small/medium/large, using the CI, not p alone>. A non-significant result is "no evidence of a difference at this n", not "no difference".
> Limits: observational / not causal; multiple testing; missing data; outliers; assumptions; generalization.
> Needs human confirmation: <anything assumed about units, keys, design>.

Rough size words (Cohen, context matters): |g| 0.2 small, 0.5 medium, 0.8 large; eta^2 0.01/0.06/0.14; |r| 0.1/0.3/0.5; Cramer's V depends on df.

## 4. Common errors this guide prevents

| Error | Correct practice |
|---|---|
| Missing as 0, silent row deletion | explicit status per value; counts of excluded rows in report |
| Duplicates inflate n | dedup on true key before any statistic |
| p only, "p = 0.000" | statistic, df, p as `< 0.001`, effect size with CI |
| "p = 0.04 proves the treatment works" | "evidence of a difference; size g = ... [CI]; causal claims need the design" |
| Many tests without correction | Holm (family-wise) or BH (exploratory, say FDR) |
| Means of skewed data only | add medians/IQR; rank test when small and skewed |
| Numbers typed into the report | `dakit fill` + `dakit checknums` |
