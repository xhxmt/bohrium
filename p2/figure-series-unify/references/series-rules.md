# Series rules

1. **Same object, same asset.** Every occurrence of a mapped object (sample tube, incubator, plate reader...) uses the approved asset file, scaled to the old object's box, same orientation; respect the required count; do not add objects.
2. **Palette.** Colours come from the style palette (roles such as sample / instrument / readout / text / connector / accent) plus black and white. Data colours that encode categories keep the same category->colour mapping in every figure.
3. **Typography.** One font family; sizes by role (title / label / annotation) identical across figures; text colour from the palette's text role.
4. **Lines.** Outlines and connectors have one width each across the series.
5. **Terms.** One preferred term per concept (term list); numbers, units, conditions (37 °C, 24 h, OD600 = 0.42) are scientific content and never change.
6. **Preservation.** Layout, positions, arrows and relations stay; only visual attributes, terms and mapped objects change. `check --orig` proves texts and values are preserved.
7. **Reuse.** `series_config.json` + the effective style file + asset map are the reusable configuration: a new or replaced figure is unified with the same command and checked against the same config.
8. **Honesty.** Generative image models are not used to redraw scientific content; anything not unifiable (raster images, unlabelled objects) is listed in exceptions.
