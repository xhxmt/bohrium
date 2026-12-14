#!/usr/bin/env python3
"""export_artwork.py <requirements.json> <figure_script.py> <output_dir>

Export the matplotlib Figure returned by make_figure() exactly to the requirements (TIFF / PDF / EPS:
physical size, resolution, colour mode, compression, fonts, transparency, minimum line width, file-size limit),
then measure the written file itself and write <output_dir>/preflight.json (required / measured / pass per item, all_pass)
and <output_dir>/export_log.json. Measurements come from reading the produced file (Pillow, PDF/EPS parsing,
pdfinfo/pdffonts/ghostscript when present) - never from the requested values.
Exit code 0 even when checks fail (see preflight.json); 2 only if no file could be produced.
"""
import importlib.util, io, json, math, os, re, shutil, subprocess, sys, tempfile, time, zlib

VERSION = "1.0.0"


# ------------------------------------------------------------------ requirements
def _num_unit(v, default_unit):
    if isinstance(v, (int, float)):
        return float(v), default_unit
    m = re.match(r"\s*([\d.]+)\s*([a-zA-Z%]*)", str(v))
    return (float(m.group(1)), (m.group(2) or default_unit).lower()) if m else (None, None)


def to_inch(v, unit):
    unit = (unit or "mm").lower()
    return v / 25.4 if unit == "mm" else v / 2.54 if unit == "cm" else v / 72.0 if unit == "pt" else v


def find(d, *keys, default=None):
    """Case-insensitive lookup through nested dicts (first match)."""
    if not isinstance(d, dict):
        return default
    low = {k.lower(): k for k in d}
    for k in keys:
        if k.lower() in low:
            return d[low[k.lower()]]
    for v in d.values():
        if isinstance(v, dict):
            r = find(v, *keys, default=None)
            if r is not None:
                return r
    return default


def parse_requirements(req):
    r = {}
    r["file_name"] = find(req, "file_name", "filename", "output_name", "name")
    fmt = find(req, "format", "file_format", "type")
    if not fmt and r["file_name"]:
        fmt = os.path.splitext(r["file_name"])[1].lstrip(".")
    fmt = (fmt or "pdf").lower().strip(". ")
    r["format"] = {"tif": "TIFF", "tiff": "TIFF", "pdf": "PDF", "eps": "EPS", "ps": "EPS", "epsf": "EPS"}.get(fmt, fmt.upper())
    if r["file_name"] and not os.path.splitext(r["file_name"])[1]:
        r["file_name"] += {"TIFF": ".tif", "PDF": ".pdf", "EPS": ".eps"}[r["format"]]
    if not r["file_name"]:
        r["file_name"] = "figure" + {"TIFF": ".tif", "PDF": ".pdf", "EPS": ".eps"}[r["format"]]
    unit = find(req, "unit", "units", "size_unit") or "mm"
    w = find(req, "width_mm", "width", "width_in", "width_cm")
    h = find(req, "height_mm", "height", "height_in", "height_cm")
    size = find(req, "size", "physical_size", "dimensions")
    if isinstance(size, dict):
        w = w or size.get("width") or size.get("width_mm")
        h = h or size.get("height") or size.get("height_mm")
        unit = size.get("unit", unit)
    elif isinstance(size, (list, tuple)) and len(size) >= 2:
        w, h = size[0], size[1]
    for k, u in (("width_mm", "mm"), ("width_in", "in"), ("width_cm", "cm")):
        if find(req, k) is not None:
            unit = u
    wv, wu = _num_unit(w, unit) if w is not None else (None, None)
    hv, hu = _num_unit(h, unit) if h is not None else (None, None)
    r["width_in"] = to_inch(wv, wu) if wv else None
    r["height_in"] = to_inch(hv, hu) if hv else None
    r["size_unit"] = wu or unit
    r["size_requested"] = {"width": wv, "height": hv, "unit": wu or unit}
    r["dpi"] = float(find(req, "dpi", "resolution", "resolution_dpi", "ppi") or (600 if r["format"] == "TIFF" else 300))
    cm = str(find(req, "color_mode", "colour_mode", "color_space", "colorspace", "mode") or "RGB").upper()
    r["color_mode"] = "CMYK" if "CMYK" in cm else "GRAY" if ("GRAY" in cm or "GREY" in cm or cm in ("L", "GRAYSCALE")) else "RGB"
    comp = find(req, "compression", "tiff_compression")
    r["compression"] = (str(comp).lower() if comp is not None else ("lzw" if r["format"] == "TIFF" else None))
    fonts = find(req, "fonts", "font", "font_embedding", "embed_fonts")
    r["fonts_raw"] = fonts
    fe = json.dumps(fonts).lower() if fonts is not None else ""
    r["font_embed"] = True if fonts is None else not ("false" in fe or "no" == fe.strip('"') or "outline" in fe or "path" in fe)
    r["font_outline"] = "outline" in fe or "path" in fe
    r["font_type"] = "Type42" if ("42" in fe or "truetype" in fe) else ("Type3" if "type3" in fe or "type 3" in fe else None)
    ff = find(fonts, "family", "font_family", "name") if isinstance(fonts, dict) else (
        fonts if isinstance(fonts, str) and not re.search(r"embed|type ?42|type ?3|truetype|outline|path|true|false|yes|no\b|subset|全部|嵌入", fonts.lower()) else None)
    ff = ff or find(req, "font_family", "typeface")
    r["font_family"] = ff
    tr = find(req, "transparency", "alpha", "transparent")
    trs = json.dumps(tr).lower() if tr is not None else ""
    r["transparency"] = "flatten" if ("flat" in trs or "none" in trs or "no" == trs.strip('"') or "false" in trs or (r["format"] == "EPS" and not trs)) else ("keep" if trs else None)
    r["transparent_background"] = "background" in trs and ("transparent" in trs or "true" in trs)
    lw = find(req, "min_line_width_pt", "min_line_width", "min_linewidth", "line_width_min", "minimum_line_width", "min_stroke_width", "line_width")
    if find(req, "min_line_width_mm") is not None:
        lw = "%s mm" % find(req, "min_line_width_mm")
    if isinstance(lw, dict):
        lw = lw.get("min") or lw.get("minimum")
    lv, lu = _num_unit(lw, "pt") if lw is not None else (None, None)
    r["min_line_width_pt"] = (lv * 72 / 25.4 if lu == "mm" else lv) if lv else None
    ms = find(req, "max_file_size", "max_size", "file_size_max", "max_file_size_mb", "max_file_size_kb", "file_size")
    mv, mu = _num_unit(ms, "mb") if ms is not None else (None, None)
    if find(req, "max_file_size_kb") is not None:
        mu = "kb"
    r["max_bytes"] = int(mv * (1024 * 1024 if mu in ("mb", "m") else 1024 if mu in ("kb", "k") else 1)) if mv else None
    bg = find(req, "background", "background_color")
    r["background"] = bg
    r["min_font_pt"] = find(req, "min_font_size", "min_font_pt", "minimum_font_size")
    return r


# ------------------------------------------------------------------ figure preparation
def load_figure(script):
    spec = importlib.util.spec_from_file_location("user_figure_script", script)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    spec.loader.exec_module(mod)
    fig = mod.make_figure()
    if not hasattr(fig, "savefig"):
        raise TypeError("make_figure() did not return a matplotlib Figure")
    return fig


def blend(c, bg=(1, 1, 1)):
    import matplotlib.colors as mc
    r, g, b, a = mc.to_rgba(c)
    return (r * a + bg[0] * (1 - a), g * a + bg[1] * (1 - a), b * a + bg[2] * (1 - a), 1.0)


def prepare(fig, r, log):
    import matplotlib
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.collections import Collection
    from matplotlib.text import Text
    if r["width_in"] and r["height_in"]:
        fig.set_size_inches(r["width_in"], r["height_in"], forward=True)
        log.append("figure size set to %.4f x %.4f in" % (r["width_in"], r["height_in"]))
    elif r["width_in"]:
        w0, h0 = fig.get_size_inches()
        fig.set_size_inches(r["width_in"], r["width_in"] * h0 / w0, forward=True)
        log.append("width set, height scaled to keep aspect")
    if r["font_family"]:
        for t in fig.findobj(Text):
            t.set_fontfamily(r["font_family"])
        log.append("font family set to %s" % r["font_family"])
    if r["min_font_pt"]:
        n = 0
        for t in fig.findobj(Text):
            if t.get_text() and t.get_fontsize() < float(r["min_font_pt"]):
                t.set_fontsize(float(r["min_font_pt"])); n += 1
        log.append("raised %d text sizes to %s pt" % (n, r["min_font_pt"]))
    if r["min_line_width_pt"]:
        n = 0
        mlw = r["min_line_width_pt"]
        for art in fig.findobj():
            try:
                if isinstance(art, Line2D) and art.get_visible() and art.get_linestyle() not in ("None", "", " ") and 0 < art.get_linewidth() < mlw:
                    art.set_linewidth(mlw); n += 1
                elif isinstance(art, Line2D) and art.get_marker() not in (None, "None", "", " ") and 0 < art.get_markeredgewidth() < mlw:
                    art.set_markeredgewidth(mlw); n += 1
                elif isinstance(art, Patch) and art.get_visible() and art.get_edgecolor()[3] > 0 and 0 < art.get_linewidth() < mlw:
                    art.set_linewidth(mlw); n += 1
                elif isinstance(art, Collection):
                    lws = art.get_linewidths()
                    if len(lws) and min(lws) > 0 and min(lws) < mlw:
                        art.set_linewidths([max(x, mlw) for x in lws]); n += 1
            except Exception:
                pass
        for ax in fig.axes:
            for sp in ax.spines.values():
                if sp.get_visible() and sp.get_linewidth() < mlw:
                    sp.set_linewidth(mlw); n += 1
            ax.tick_params(width=max(mlw, 0.5))
        log.append("raised %d line widths to >= %.3f pt" % (n, mlw))
    if r["transparency"] == "flatten":
        n = 0
        for art in fig.findobj():
            try:
                a = art.get_alpha() if hasattr(art, "get_alpha") else None
                if isinstance(art, Line2D):
                    c = art.get_color()
                    import matplotlib.colors as mc
                    if (a is not None and a < 1) or mc.to_rgba(c)[3] < 1:
                        art.set_color(blend(mc.to_rgba(c, a))); art.set_alpha(None); n += 1
                elif isinstance(art, Patch):
                    fc = art.get_facecolor()
                    if fc[3] < 1 and fc[3] > 0 or (a is not None and a < 1):
                        art.set_facecolor(blend(fc)); art.set_alpha(None); n += 1
                elif isinstance(art, Collection):
                    fcs = art.get_facecolors()
                    if len(fcs) and any(x[3] < 1 for x in fcs):
                        art.set_facecolors([blend(tuple(x)) for x in fcs]); art.set_alpha(None); n += 1
                    ecs = art.get_edgecolors()
                    if len(ecs) and any(0 < x[3] < 1 for x in ecs):
                        art.set_edgecolors([blend(tuple(x)) for x in ecs]); n += 1
            except Exception:
                pass
        fig.patch.set_alpha(1.0)
        fig.patch.set_facecolor("white")
        for ax in fig.axes:
            ax.patch.set_alpha(1.0)
        log.append("flattened %d semi-transparent artists onto white" % n)
    # keep everything inside the fixed canvas (no bbox_inches='tight': it would change the physical size)
    try:
        fig.set_layout_engine("constrained")
        fig.canvas.draw()
    except Exception:
        try:
            fig.tight_layout()
        except Exception:
            pass
    log.append("layout engine: constrained (content kept inside the fixed canvas)")


# ------------------------------------------------------------------ export
def export(fig, r, outdir, log):
    import matplotlib
    path = os.path.join(outdir, r["file_name"])
    fonttype = 42 if r["font_type"] in (None, "Type42") else 3
    matplotlib.rcParams["pdf.fonttype"] = fonttype
    matplotlib.rcParams["ps.fonttype"] = fonttype
    if r["font_outline"]:
        log.append("requirement asks for outlined text: converted after export with ghostscript (-dNoOutputFonts) when available")
    tool = {"python": sys.version.split()[0], "matplotlib": matplotlib.__version__}
    if r["format"] == "TIFF":
        from PIL import Image
        tool["Pillow"] = __import__("PIL").__version__
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=r["dpi"], facecolor="white" if not r["transparent_background"] else "none", transparent=r["transparent_background"])
        buf.seek(0)
        im = Image.open(buf)
        im.load()
        W, H = int(round(fig.get_size_inches()[0] * r["dpi"])), int(round(fig.get_size_inches()[1] * r["dpi"]))
        if im.size != (W, H):
            log.append("raster %s resized to exact %dx%d px (rounding)" % (im.size, W, H))
            im = im.resize((W, H), Image.LANCZOS)
        if r["transparency"] == "flatten" or r["color_mode"] in ("CMYK", "GRAY"):
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, "white")
                bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[3])
                im = bg
        mode = {"RGB": "RGB", "CMYK": "CMYK", "GRAY": "L"}[r["color_mode"]]
        if r["transparent_background"] and mode == "RGB":
            mode = "RGBA"
        im = im.convert(mode)
        comp = {"lzw": "tiff_lzw", "zip": "tiff_adobe_deflate", "deflate": "tiff_adobe_deflate", "none": None, "uncompressed": None, "packbits": "packbits", "jpeg": "jpeg"}.get((r["compression"] or "none").lower(), "tiff_lzw")
        kw = {"dpi": (r["dpi"], r["dpi"])}
        if comp:
            kw["compression"] = comp
        im.save(path, format="TIFF", **kw)
        log.append("TIFF written via matplotlib(Agg PNG) -> Pillow (%s, %s)" % (mode, comp))
    elif r["format"] in ("PDF", "EPS"):
        fmt = r["format"].lower()
        if fmt == "eps" and r["color_mode"] in ("CMYK", "GRAY") and not r["font_outline"]:
            fig.savefig(path, format="eps", dpi=r["dpi"], facecolor="white")
            ps = open(path, "rb").read()

            def conv(m):
                rr, gg, bb = [float(x) for x in m.group(1, 2, 3)]
                if r["color_mode"] == "GRAY":
                    return ("%.4f setgray" % (0.299 * rr + 0.587 * gg + 0.114 * bb)).encode()
                k = 1 - max(rr, gg, bb)
                c, mm, y = [(1 - v - k) / (1 - k) if k < 1 else 0 for v in (rr, gg, bb)]
                return ("%.4f %.4f %.4f %.4f setcmykcolor" % (c, mm, y, k)).encode()
            ps2, n = re.subn(rb"(\d*\.?\d+)\s+(\d*\.?\d+)\s+(\d*\.?\d+)\s+setrgbcolor", conv, ps)
            imgs = len(re.findall(rb"colorimage|/DeviceRGB", ps2))
            open(path, "wb").write(ps2)
            log.append("EPS colour operators converted to %s in place (%d operators; naive device conversion without ICC profile; BoundingBox kept)%s" % (
                r["color_mode"], n, "; %d RGB raster images remain" % imgs if imgs else ""))
            return path, tool
        tmp = path if r["color_mode"] == "RGB" and not r["font_outline"] else path + ".rgb." + fmt
        fig.savefig(tmp, format=fmt, dpi=r["dpi"], facecolor="white" if not r["transparent_background"] else "none")
        if tmp != path:
            gs = shutil.which("gs") or shutil.which("gswin64c")
            if gs:
                dev = "pdfwrite" if fmt == "pdf" else "eps2write"
                cmd = [gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=" + dev, "-dEmbedAllFonts=true", "-dSubsetFonts=true"]
                if r["color_mode"] == "CMYK":
                    cmd += ["-sColorConversionStrategy=CMYK", "-dProcessColorModel=/DeviceCMYK"]
                elif r["color_mode"] == "GRAY":
                    cmd += ["-sColorConversionStrategy=Gray", "-dProcessColorModel=/DeviceGray"]
                if r["font_outline"]:
                    cmd += ["-dNoOutputFonts"]
                if fmt == "pdf":
                    cmd += ["-dCompatibilityLevel=1.4"]
                cmd += ["-sOutputFile=" + path, tmp]
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                tool["ghostscript"] = subprocess.run([gs, "--version"], capture_output=True, text=True).stdout.strip()
                if p.returncode != 0 or not os.path.exists(path):
                    log.append("ghostscript conversion failed (%s); RGB file kept as fallback" % p.stderr[-200:])
                    shutil.copy(tmp, path)
                else:
                    log.append("converted with ghostscript %s (%s%s)" % (dev, r["color_mode"], ", text outlined" if r["font_outline"] else ""))
                os.remove(tmp)
            else:
                shutil.move(tmp, path)
                log.append("ghostscript not available: %s colour conversion / outlining NOT done (file stays RGB with fonts)" % r["color_mode"])
        log.append("%s written via matplotlib %s backend (fonttype %d)" % (r["format"], fmt, fonttype))
    return path, tool


# ------------------------------------------------------------------ measurement
def pdf_streams(data):
    out = []
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        raw = data[start:end]
        head = data[max(0, m.start() - 400):m.start()]
        if b"FlateDecode" in head:
            try:
                out.append(zlib.decompress(raw.rstrip(b"\r\n")))
                continue
            except Exception:
                try:
                    out.append(zlib.decompressobj().decompress(raw))
                    continue
                except Exception:
                    pass
        out.append(raw)
    return out


def measure_pdf(path, r):
    m = {}
    data = open(path, "rb").read()
    m["header"] = data[:8].decode("latin-1", "replace")
    m["readable"] = data.startswith(b"%PDF")
    boxes = re.findall(rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", data)
    if boxes:
        x0, y0, x1, y1 = [float(v) for v in boxes[0]]
        m["page_size_in"] = [round((x1 - x0) / 72, 4), round((y1 - y0) / 72, 4)]
    m["pages"] = len(re.findall(rb"/Type\s*/Page[^s]", data))
    streams = pdf_streams(data)
    allc = b"\n".join(streams)
    lws = [float(x) for x in re.findall(rb"(?:^|[\s\n])(\d*\.?\d+)\s+w(?=[\s\n])", allc)]
    m["line_widths_pt"] = sorted(set(round(x, 4) for x in lws))[:30]
    m["min_line_width_pt"] = min([x for x in lws if x > 0], default=None)
    fonts = re.findall(rb"/BaseFont\s*/([A-Za-z0-9+_\-,]+)", data)
    m["fonts"] = sorted(set(f.decode() for f in fonts))
    m["font_files_embedded"] = len(re.findall(rb"/FontFile[23]?\b", data))
    m["type3_fonts"] = len(re.findall(rb"/Subtype\s*/Type3", data))
    if shutil.which("pdffonts"):
        out = subprocess.run(["pdffonts", path], capture_output=True, text=True, timeout=60).stdout.splitlines()[2:]
        m["pdffonts"] = [l.split()[:2] + [("yes" in l.split()[-5:-4] or l.split()[-5] == "yes") if len(l.split()) >= 5 else None] for l in out]
        emb = []
        for l in out:
            cols = l.split()
            if len(cols) >= 7:
                emb.append(cols[-5] == "yes")
        m["all_fonts_embedded"] = all(emb) if emb else (m["font_files_embedded"] > 0 or not fonts)
    else:
        m["all_fonts_embedded"] = (m["font_files_embedded"] >= len(set(fonts)) or m["type3_fonts"] > 0) if fonts else True
    m["text_as_fonts"] = bool(fonts)
    cs = {"DeviceRGB": len(re.findall(rb"/DeviceRGB|\brg\b|\bRG\b", allc + data)), "DeviceCMYK": len(re.findall(rb"/DeviceCMYK|\bk\b|\bK\b", allc + data)),
          "DeviceGray": len(re.findall(rb"/DeviceGray|\bg\b|\bG\b", allc + data))}
    m["color_operators"] = cs
    rgb_ops = len(re.findall(rb"[\d.]+\s+[\d.]+\s+[\d.]+\s+(?:rg|RG)\b", allc)) + len(re.findall(rb"/DeviceRGB", data))
    cmyk_ops = len(re.findall(rb"[\d.]+\s+[\d.]+\s+[\d.]+\s+[\d.]+\s+(?:k|K)\b", allc)) + len(re.findall(rb"/DeviceCMYK", data))
    m["color_space"] = "CMYK" if cmyk_ops and not rgb_ops else "RGB" if rgb_ops and not cmyk_ops else "GRAY" if not rgb_ops and not cmyk_ops else "MIXED"
    m["transparency_objects"] = len(re.findall(rb"/SMask\s*\d|/CA\s+0?\.\d|/ca\s+0?\.\d", data))
    return m


def measure_eps(path, r):
    m = {}
    data = open(path, "rb").read()
    m["header"] = data[:20].decode("latin-1", "replace").strip()
    m["readable"] = data.startswith(b"%!PS") or data[:4] == b"\xc5\xd0\xd3\xc6"
    bb = re.search(rb"%%HiResBoundingBox:\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", data) or re.search(rb"%%BoundingBox:\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", data)
    if bb:
        x0, y0, x1, y1 = [float(v) for v in bb.groups()]
        m["page_size_in"] = [round((x1 - x0) / 72, 4), round((y1 - y0) / 72, 4)]
        m["bounding_box_pt"] = [x0, y0, x1, y1]
    lws = [float(x) for x in re.findall(rb"(?:^|\s)(\d*\.?\d+)\s+(?:setlinewidth|w)\b", data)]
    m["min_line_width_pt"] = min([x for x in lws if x > 0], default=None)
    m["line_widths_pt"] = sorted(set(round(x, 4) for x in lws))[:30]
    fonts = re.findall(rb"%%DocumentFonts:\s*(.+)", data) + re.findall(rb"/FontName\s*/([A-Za-z0-9+_\-]+)", data)
    m["fonts"] = sorted(set(f.decode("latin-1").strip() for f in fonts))
    m["font_programs_embedded"] = len(re.findall(rb"%%BeginResource:\s*font|%!PS-TrueTypeFont|/sfnts\s*\[|%!PS-AdobeFont|/CharStrings", data))
    m["all_fonts_embedded"] = m["font_programs_embedded"] > 0 or not re.search(rb"findfont|selectfont", data)
    m["text_as_fonts"] = bool(re.search(rb"findfont|selectfont|/FontName", data))
    rgb = len(re.findall(rb"setrgbcolor|/DeviceRGB|colorimage", data))
    cmyk = len(re.findall(rb"setcmykcolor|/DeviceCMYK", data))
    m["color_space"] = "CMYK" if cmyk and not rgb else "RGB" if rgb and not cmyk else "GRAY" if not rgb and not cmyk else "MIXED"
    m["transparency_objects"] = 0  # PostScript has no transparency model
    return m


def measure_tiff(path, r):
    from PIL import Image
    m = {}
    im = Image.open(path)
    m["readable"] = True
    m["format"] = im.format
    m["px"] = list(im.size)
    m["mode"] = im.mode
    dpi = im.info.get("dpi")
    m["dpi"] = [round(float(dpi[0]), 2), round(float(dpi[1]), 2)] if dpi else None
    m["compression"] = im.info.get("compression")
    if dpi:
        m["page_size_in"] = [round(im.size[0] / float(dpi[0]), 4), round(im.size[1] / float(dpi[1]), 4)]
    m["has_alpha"] = im.mode in ("RGBA", "LA") or "transparency" in im.info
    m["color_space"] = {"RGB": "RGB", "RGBA": "RGB", "CMYK": "CMYK", "L": "GRAY", "LA": "GRAY", "1": "GRAY"}.get(im.mode, im.mode)
    return m


def render_check(path, fmt, outdir):
    """Render the produced file and look for ink touching the outer border (clipped content) and blank output."""
    from PIL import Image
    png = None
    tmpd = tempfile.mkdtemp()
    try:
        if fmt == "TIFF":
            im = Image.open(path).convert("L")
        elif fmt == "PDF" and shutil.which("pdftoppm"):
            subprocess.run(["pdftoppm", "-r", "100", "-png", "-singlefile", path, os.path.join(tmpd, "r")], capture_output=True, timeout=120)
            im = Image.open(os.path.join(tmpd, "r.png")).convert("L")
        elif shutil.which("gs"):
            dev = ["-sDEVICE=png16m", "-r100"] + (["-dEPSCrop"] if fmt == "EPS" else [])
            subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER"] + dev + ["-sOutputFile=" + os.path.join(tmpd, "r.png"), path], capture_output=True, timeout=120)
            im = Image.open(os.path.join(tmpd, "r.png")).convert("L")
        else:
            return {"rendered": False, "renderer": None, "note": "no renderer (pdftoppm/ghostscript) to check visual integrity"}
        W, H = im.size
        px = im.load()
        ink = sum(1 for y in range(0, H, 2) for x in range(0, W, 2) if px[x, y] < 200)
        border = 0
        for x in range(W):
            border += (px[x, 0] < 128) + (px[x, H - 1] < 128)
        for y in range(H):
            border += (px[0, y] < 128) + (px[W - 1, y] < 128)
        prev = os.path.join(outdir, "preflight_preview.png")
        im.convert("RGB").save(prev)
        return {"rendered": True, "renderer": "Pillow" if fmt == "TIFF" else ("pdftoppm" if fmt == "PDF" and shutil.which("pdftoppm") else "ghostscript"),
                "render_px": [W, H], "ink_fraction": round(ink / max(1, (W // 2) * (H // 2)), 4), "dark_pixels_on_outer_border": border, "preview": prev}
    except Exception as e:
        return {"rendered": False, "error": str(e)[:200]}
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def artist_min_linewidth(fig):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.collections import Collection
    vals = []
    for art in fig.findobj():
        try:
            if not art.get_visible():
                continue
            if isinstance(art, Line2D) and art.get_linestyle() not in ("None", "", " "):
                vals.append(art.get_linewidth())
            elif isinstance(art, Patch) and art.get_edgecolor()[3] > 0 and art.get_linewidth() > 0 and art is not fig.patch:
                vals.append(art.get_linewidth())
            elif isinstance(art, Collection):
                vals += [x for x in art.get_linewidths() if x > 0]
        except Exception:
            pass
    vals = [float(v) for v in vals if v and v > 0]
    return min(vals) if vals else None


def figure_bounds(fig):
    """Do all artists lie inside the canvas? (tight bbox vs figure bbox, in inches)."""
    try:
        fig.canvas.draw()
        tb = fig.get_tightbbox(fig.canvas.get_renderer())
        w, h = fig.get_size_inches()
        return {"tight_bbox_in": [round(float(tb.x0), 3), round(float(tb.y0), 3), round(float(tb.x1), 3), round(float(tb.y1), 3)], "canvas_in": [round(float(w), 3), round(float(h), 3)],
                "inside": bool(tb.x0 >= -0.01 and tb.y0 >= -0.01 and tb.x1 <= w + 0.01 and tb.y1 <= h + 0.01)}
    except Exception as e:
        return {"error": str(e)[:200]}


def item(req, meas, ok, method):
    return {"required": req, "measured": meas, "pass": bool(ok), "method": method}


def build_preflight(r, path, m, rc, bounds, tool, log):
    pf = {}
    fmt = r["format"]
    ext_ok = os.path.splitext(path)[1].lower() in ({"TIFF": (".tif", ".tiff"), "PDF": (".pdf",), "EPS": (".eps",)}[fmt])
    pf["file_name"] = item(r["file_name"], os.path.basename(path), os.path.basename(path) == r["file_name"], "file system")
    real = (m.get("format") or ("PDF" if m.get("header", "").startswith("%PDF") else "EPS" if m.get("header", "").startswith("%!PS") or m.get("header", "").startswith("\xc5") else None))
    pf["format"] = item(fmt, real if fmt != "TIFF" else ("TIFF" if m.get("format") == "TIFF" else m.get("format")), ext_ok and (real == fmt or (fmt == "TIFF" and m.get("format") == "TIFF")), "file signature")
    pf["readable"] = item(True, bool(m.get("readable")) and rc.get("rendered", True) is not False, bool(m.get("readable")) and rc.get("rendered", True) is not False, "parsed + rendered")
    if r["width_in"]:
        meas = m.get("page_size_in")
        tol = 0.5 / 25.4  # 0.5 mm
        ok = bool(meas) and abs(meas[0] - r["width_in"]) <= tol and (not r["height_in"] or abs(meas[1] - r["height_in"]) <= tol)
        unit = r["size_unit"]
        conv = (lambda v: round(v * 25.4, 2)) if unit == "mm" else (lambda v: round(v * 2.54, 3)) if unit == "cm" else (lambda v: round(v, 4))
        pf["physical_size"] = item({"width": r["size_requested"]["width"], "height": r["size_requested"]["height"], "unit": unit},
                                   {"width": conv(meas[0]), "height": conv(meas[1]), "unit": unit} if meas else None, ok,
                                   "TIFF px / dpi tag" if fmt == "TIFF" else "MediaBox" if fmt == "PDF" else "BoundingBox")
    if fmt == "TIFF":
        dpi = m.get("dpi")
        pf["resolution_dpi"] = item(r["dpi"], dpi, bool(dpi) and abs(dpi[0] - r["dpi"]) < 0.5 and abs(dpi[1] - r["dpi"]) < 0.5, "TIFF XResolution/YResolution")
        if r["width_in"]:
            exp = [int(round(r["width_in"] * r["dpi"])), int(round((r["height_in"] or 0) * r["dpi"]))]
            pf["pixel_dimensions"] = item(exp, m.get("px"), m.get("px", [0])[0] == exp[0] and (not r["height_in"] or m.get("px", [0, 0])[1] == exp[1]), "image size")
        want = (r["compression"] or "none").lower()
        got = (m.get("compression") or "raw")
        okc = (want in ("none", "uncompressed") and got in ("raw", None)) or (want == "lzw" and got == "tiff_lzw") or (want in ("zip", "deflate") and "deflate" in got) or (want == got)
        pf["compression"] = item(want, got, okc, "TIFF Compression tag")
        if r["min_line_width_pt"]:
            lm = m.get("artist_min_line_width_pt")
            pf["min_line_width_pt"] = item(round(r["min_line_width_pt"], 3), lm, lm is not None and lm + 1e-6 >= r["min_line_width_pt"],
                                           "matplotlib artists just before rasterisation (a raster file has no line-width record)")
    else:
        pf["fonts_embedded"] = item(r["font_embed"] if not r["font_outline"] else "outlined (no font objects)",
                                    {"fonts": m.get("fonts"), "all_embedded": m.get("all_fonts_embedded"), "text_as_fonts": m.get("text_as_fonts")},
                                    (m.get("all_fonts_embedded") if r["font_embed"] and not r["font_outline"] else (not m.get("text_as_fonts")) if r["font_outline"] else True),
                                    "pdffonts / font objects in file" if fmt == "PDF" else "EPS font resources")
        if r["font_type"]:
            t3 = m.get("type3_fonts", 0)
            pf["font_type"] = item(r["font_type"], "Type3 present" if t3 else "no Type3 (TrueType/Type42/CID)", (t3 == 0) if r["font_type"] == "Type42" else (t3 > 0), "font subtype")
        lmin = m.get("min_line_width_pt")
        if r["min_line_width_pt"]:
            pf["min_line_width_pt"] = item(round(r["min_line_width_pt"], 3), lmin, lmin is not None and lmin + 1e-6 >= r["min_line_width_pt"], "line-width operators in the content streams")
    pf["color_mode"] = item(r["color_mode"], m.get("color_space") if fmt != "TIFF" else {"mode": m.get("mode"), "space": m.get("color_space")},
                            (m.get("color_space") == r["color_mode"]) or (r["color_mode"] == "GRAY" and m.get("color_space") == "GRAY"),
                            "TIFF mode" if fmt == "TIFF" else "colour operators / colour spaces in file")
    if r["transparency"]:
        if fmt == "TIFF":
            meas = "alpha channel" if m.get("has_alpha") else "no alpha"
            ok = (not m.get("has_alpha")) if r["transparency"] == "flatten" else True
        else:
            meas = "%d transparency objects" % m.get("transparency_objects", 0)
            ok = m.get("transparency_objects", 0) == 0 if r["transparency"] == "flatten" else True
        pf["transparency"] = item(r["transparency"], meas, ok, "alpha channel / SMask, CA, ca entries")
    size = os.path.getsize(path)
    if r["max_bytes"]:
        pf["file_size"] = item({"max_bytes": r["max_bytes"]}, {"bytes": size}, size <= r["max_bytes"], "file system")
    if rc.get("rendered"):
        pf["content_inside_canvas"] = item("no ink on the outer border; all artists inside the canvas",
                                           {"dark_pixels_on_outer_border": rc.get("dark_pixels_on_outer_border"), "artists_inside": bounds.get("inside")},
                                           rc.get("dark_pixels_on_outer_border", 0) <= 4 and bounds.get("inside", True) is not False and rc.get("ink_fraction", 0) > 0.001,
                                           "render of the produced file (%s) + matplotlib tight bbox" % rc.get("renderer"))
    out = {"file": os.path.basename(path), "bytes": size}
    out.update(pf)
    out["all_pass"] = all(v["pass"] for k, v in pf.items())
    out["checks"] = [dict(name=k, **v) for k, v in pf.items()]
    out["measured_with"] = tool
    out["render"] = rc
    out["notes"] = ["Values under 'measured' are read back from the written file, not copied from the requirements.",
                    "No compatibility with external software (Illustrator, journal portals) is claimed unless it was actually tested."]
    return out


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 2
    req_path, script, outdir = argv[1], argv[2], argv[3]
    os.makedirs(outdir, exist_ok=True)
    log = []
    t0 = time.time()
    req = json.load(open(req_path, encoding="utf-8"))
    r = parse_requirements(req)
    log.append("parsed requirements: %s" % json.dumps({k: v for k, v in r.items() if k != "fonts_raw"}, ensure_ascii=False))
    import matplotlib
    matplotlib.use("Agg")
    try:
        fig = load_figure(script)
    except Exception as e:
        json.dump({"all_pass": False, "error": "make_figure() failed: %s: %s" % (type(e).__name__, e)}, open(os.path.join(outdir, "preflight.json"), "w"), indent=1)
        print("ERROR make_figure() failed:", e)
        return 2
    prepare(fig, r, log)
    bounds = figure_bounds(fig)
    path, tool = export(fig, r, outdir, log)
    if not os.path.exists(path):
        json.dump({"all_pass": False, "error": "no output written"}, open(os.path.join(outdir, "preflight.json"), "w"), indent=1)
        return 2
    m = measure_tiff(path, r) if r["format"] == "TIFF" else measure_pdf(path, r) if r["format"] == "PDF" else measure_eps(path, r)
    m["artist_min_line_width_pt"] = artist_min_linewidth(fig)
    rc = render_check(path, r["format"], outdir)
    pf = build_preflight(r, path, m, rc, bounds, tool, log)
    pf["requirements_file"] = os.path.abspath(req_path)
    pf["figure_script"] = os.path.abspath(script)
    _d = lambda o: o.item() if hasattr(o, "item") else str(o)
    json.dump(pf, open(os.path.join(outdir, "preflight.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=_d)
    json.dump({"tool": "export_artwork.py %s" % VERSION, "requirements": r, "log": log, "measurements_raw": m, "bounds": bounds, "seconds": round(time.time() - t0, 2)},
              open(os.path.join(outdir, "export_log.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print("exported %s (%d bytes); all_pass=%s" % (path, os.path.getsize(path), pf["all_pass"]))
    for c in pf["checks"]:
        print("  [%s] %-22s required=%s measured=%s" % ("ok" if c["pass"] else "FAIL", c["name"], json.dumps(c["required"], ensure_ascii=False)[:60], json.dumps(c["measured"], ensure_ascii=False)[:90]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
