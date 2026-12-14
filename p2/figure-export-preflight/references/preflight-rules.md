# Preflight items and how they are measured (from the produced file)

| Item | TIFF | PDF | EPS |
|---|---|---|---|
| format | Pillow format signature | `%PDF` header | `%!PS` header |
| physical_size | pixels / dpi tag (tolerance 0.5 mm) | MediaBox / 72 | (HiRes)BoundingBox / 72 |
| resolution_dpi / pixel_dimensions | XResolution/YResolution tags; image size = size x dpi | - (vector) | - |
| compression | Compression tag (tiff_lzw, tiff_adobe_deflate, raw) | - | - |
| color_mode | image mode (RGB, CMYK, L) | colour operators (rg/RG vs k/K) and colour spaces in decompressed streams | setrgbcolor vs setcmykcolor / setgray |
| fonts_embedded / font_type | - | pdffonts emb column (or FontFile objects); Type3 presence | font programs (Type42 sfnts / Type1) in file |
| min_line_width_pt | artists just before rasterisation (raster has no line record) | every `w` operator in decompressed content streams | every `setlinewidth` |
| transparency | alpha channel present? | SMask / CA / ca < 1 entries | PostScript has no transparency (flattened before export) |
| file_size | bytes on disk | bytes | bytes |
| content_inside_canvas | render: dark pixels on the outer border + matplotlib tight bbox inside the canvas | render via pdftoppm | render via ghostscript |

Adjustments the exporter makes (all logged): set the exact figure size; constrained layout so nothing leaves the fixed canvas (no `bbox_inches='tight'`, which would change the size); raise line widths below the minimum; blend semi-transparent colours onto white when flattening; Type42 (TrueType) font embedding by default; CMYK/gray: Pillow conversion for TIFF, operator conversion for EPS, ghostscript for PDF. Conversions are device-level (no ICC profile) and stated as such.
Honesty rules: measured values are read back from the file; a failing item stays failing with its reason; no claim of compatibility with software that was not run; changing a dpi tag or interpolating pixels is never presented as higher native resolution.
