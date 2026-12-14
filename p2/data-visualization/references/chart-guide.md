# Chart guide: data structure + purpose -> chart, encoding, annotation, export

## 1. Choose the chart (and say why the others were rejected)

| Purpose | Data | Recommended (`dakit plot --kind`) | Avoid, because |
|---|---|---|---|
| Compare groups | 1 continuous x 2-8 unordered groups | `box` (box + every point), `strip` (points + mean +/- CI) | bar-of-means hides n and spread; pie charts do not compare magnitudes |
| Compare group means for a report | same, n large, means are the claim | `bar` with `--error ci95` (axis from 0) | bars without error definition; truncated bar axis |
| Distribution | 1 continuous (optionally by group) | `hist` (state bins), `violin` for n >= 30/group | too few/many bins; violin for tiny n |
| Relationship | 2 continuous | `scatter` (`--fit` adds OLS line); `--logx/--logy` only if the data span decades and the axis says "log" | line plot of unordered x; fitting a line to a curve without saying so |
| Trend | continuous over ordered time/dose | `line` (sorted by x, markers on observed points) | parallel bars for time series |
| Many-variable association | >= 4 continuous | `corr` (fixed -1..1 diverging scale, values in cells; `--method spearman` for skewed) | rainbow colormap; unbounded colour scale |
| Composition | parts of one whole, <= 5 parts | stacked bar (make with matplotlib by hand if needed) | pie with many slices; 3D anything |

More than 8 categories: show the top k and "other", or facet; never more than 8 colours in one panel.

## 2. Encoding rules (all applied by `dakit plot`)

- Position/length first; colour only for group identity (Okabe-Ito palette, colour-blind safe) and every group also gets a marker/hatch so grayscale prints stay readable.
- Bar charts start at 0; log axes are labelled; one y-axis per panel (dual axes only when units differ and both are labelled - avoid).
- Error bars always defined in the caption: SD (spread of data), SE (precision of mean) or 95% CI (default). n per group printed under each category.
- Axis labels carry quantity and unit: `Compressive strength (MPa)`, `Alcohol (% v/v)`; tick labels readable at final size.

## 3. Sizes and export (journal-style defaults)

| Target | Width | dakit flags |
|---|---|---|
| single column | 3.35-3.5 in (85-89 mm) | `--width 3.5 --height 2.8` (default) |
| 1.5 column | 5.5 in | `--width 5.5 --height 3.8` |
| double column | 7.0-7.2 in (178-183 mm) | `--width 7.1 --height 4` |
| slide 16:9 | 10 x 5.6 in | `--width 10 --height 5.6 --dpi 200` |

Fonts 7-9 pt at final size, lines >= 0.5 pt; PNG >= 300 dpi (600 for line art if asked); SVG keeps live text; PDF embeds TrueType (Type 42). Chinese labels need a CJK font (the plot reports `fonts.cjk_fonts`; if empty, keep English labels and say why).

## 4. Caption checklist (the caption must stand alone)

What is plotted (variable, unit, groups) - what marks mean (box = median/IQR, whiskers 1.5 IQR, points = observations; error bar = 95% CI of the mean) - n per group - data source/table and any exclusions (missing, duplicates, outliers) - statistical test and p/effect size if significance marks are drawn - panel letters explained.

## 5. Element-to-data verification

`dakit chartcheck <spec>` recomputes n, mean, median, quartiles, SD for every plotted group from the source and compares them with what was drawn, checks dpi and physical size, live-text labels in SVG and embedded fonts in PDF. Report its pass/fail table. For scatter/line it records ranges and fit coefficients; compare them with `dakit corr`.
