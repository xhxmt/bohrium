# Image-generation model protocol (series asset + style unification)

The platform may give the agent an image-generation tool. This Skill uses it **only where a model adds value and cannot damage scientific content**, and always under the confirmed style lock.

## When to call it
| Situation | Use the image model? | What to do instead / additionally |
|---|---|---|
| Restyle existing figures (colours, fonts, strokes, terms) | **No** - pixels are not editable and text/values could drift | deterministic `svgseries unify` on the SVG |
| Object must use an approved asset that is supplied (SVG) | **No** | place the supplied asset with the asset map |
| Case asks for a **new or replacement icon** and no approved asset exists | **Yes**, if a tool is available | `svgseries prompts` -> call the tool with the prompt -> verify -> add to the asset map |
| Input figure is raster only (PNG/JPG) | Only for missing icons | keep the raster, report that pixels were not restyled; never repaint data |

Never ask the model to draw data marks, axes, numbers, text, labels or a whole figure. Scientific content always comes from the original file.

## Prompt (generated, not hand-written)
`python3 $S prompts --config /app/output/series/series_config.json --objects <object list> --out /app/output/image_prompts.json`
Each prompt locks: flat vector icon, palette from the confirmed series config (hex values), outline stroke width, no text/shadows/gradients, plain background, size. A negative prompt excludes text, numbers, axes and extra objects.

## Verify every generated image
1. File opens and has the requested size.
2. Dominant colours lie inside the palette (otherwise reject and regenerate once, then fall back).
3. No text/digits visible.
4. Placed only where the asset map says; re-run `check` and `stylegain`.

## Record (result.json `image_model_use`)
`{"status": "used" | "not_available" | "not_needed", "tool": <name or null>, "prompts": "/app/output/image_prompts.json", "generated": [{"object", "file", "checks"}], "reason": "..."}`
If no tool exists in the run, write `not_available` (or `not_needed` when every object has an approved asset) and keep the deterministic SVG result. Never claim a model call that did not happen.

## Reuse for a new figure
The same `series_config.json` (palette, font, size ladder, strokes, terms, asset map) and the same `image_prompts.json` are applied to any new or replacement figure: `svgseries unify --config series_config.json <new.svg>` then `check`/`stylegain`.
