#!/usr/bin/env python3
"""relabel - fix / translate text labels inside a raster scientific figure, verifiably.

  env                                   tools available: Pillow, numpy, tesseract (+languages), CJK fonts
  ocr IMG --out ocr.json [--lang eng+chi_sim] [--scale 2]
                                        word + line boxes (pixel coords of the original image)
  find IMG --text "MAPs" [--ocr ocr.json] [--near x,y]
                                        locate a label (fuzzy match tolerant to OCR errors); prints candidate boxes
  fonts [--lang zh]                     list usable font files (CJK coverage tested)
  apply IMG --spec edits.json --out figure.png [--report edits_report.json]
                                        erase old text inside each box (background estimated from the box border,
                                        flat or gradient), typeset the new text in the box (wrap, shrink to min size,
                                        optional growth into free background), keep every other pixel
  plan-terms IMG --terms terms.json --ocr ocr.json --out edits.json [--mode zh|bilingual|en-fix]
                                        match every OCR'd label (incl. wrapped 2-line labels) to the confirmed term list
  verify ORIG NEW --spec edits.json --out labels_check.json [--lang ...]
                                        OCR read-back of each edited box vs expected text, pixel diff outside the
                                        edited boxes (must be 0), legibility (size, contrast), overlap with graphics

edits.json:
{"font": {"latin": "DejaVu Sans", "cjk": "Noto Sans CJK SC", "min_px": 11, "color": "auto"}, "uniform_size": true,   # same size per "group"
 "edits": [
   {"id": "L1", "old": "MAPs", "new": "MMPs", "box": [x0, y0, x1, y1]},             # box from `find` (pixels)
   {"id": "L2", "old": "Inflammation", "new": "炎症 Inflammation", "box": [...], "layout": "two-line",
    "grow": "right|left|down|both|none", "align": "center|left|right", "size_px": null, "bold": false},
   {"id": "L3", "delete": true, "box": [...]}                                         # remove a label
 ]}
"""
import argparse, json, math, os, re, shutil, subprocess, sys, unicodedata

try:
    from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageStat
except Exception as e:  # pragma: no cover
    Image = None
    PIL_ERR = str(e)

VERSION = "1.0.0"


def has_cjk(s):
    return any("㐀" <= ch <= "鿿" or "　" <= ch <= "〿" or "＀" <= ch <= "￯" for ch in s or "")


# ------------------------------------------------------------------ env / fonts
def font_files():
    out = []
    if shutil.which("fc-list"):
        r = subprocess.run(["fc-list", "--format", "%{file}|%{family}|%{style}|%{lang}\n"], capture_output=True, text=True, timeout=60)
        for line in r.stdout.splitlines():
            parts = line.split("|")
            if len(parts) >= 3 and parts[0].lower().endswith((".ttf", ".otf", ".ttc")):
                out.append({"file": parts[0], "family": parts[1].split(",")[0], "style": parts[2].split(",")[0], "zh": ":zh" in (parts[3] if len(parts) > 3 else "") or "zh" in (parts[3] if len(parts) > 3 else "").split("|")})
    else:
        for d in ("/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts")):
            for dp, dn, fn in os.walk(d):
                for f in fn:
                    if f.lower().endswith((".ttf", ".otf", ".ttc")):
                        out.append({"file": os.path.join(dp, f), "family": os.path.splitext(f)[0], "style": "", "zh": None})
    try:
        import matplotlib
        md = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
        for f in os.listdir(md):
            if f.endswith(".ttf"):
                out.append({"file": os.path.join(md, f), "family": os.path.splitext(f)[0], "style": "", "zh": False})
    except Exception:
        pass
    return out


def covers(font_path, text):
    """True if the font has glyphs for every non-space char of text (tested by rendering vs .notdef)."""
    try:
        f = ImageFont.truetype(font_path, 24)
    except Exception:
        return False
    try:
        from fontTools.ttLib import TTFont
        tt = TTFont(font_path, fontNumber=0, lazy=True)
        cmap = tt.getBestCmap() or {}
        return all(ord(ch) in cmap for ch in text if not ch.isspace())
    except Exception:
        pass
    notdef = f.getmask("￿").getbbox()
    for ch in set(text):
        if ch.isspace():
            continue
        m = f.getmask(ch)
        if m.getbbox() is None or (m.getbbox() == notdef and ch not in "￿"):
            return False
    return True


def pick_font(text, prefer=None, bold=False):
    files = font_files()
    cands = []
    want_cjk = has_cjk(text)
    for f in files:
        fam = f["family"].lower()
        score = 0
        if prefer and any(p.lower() in fam for p in prefer if p):
            score += 10
        st = (f["style"] or "").lower() + " " + os.path.basename(f["file"]).lower()
        if bold == ("bold" in st):
            score += 2
        if any(k in st for k in ("condensed", "light", "oblique", "italic", "thin", "black", "extra", "semi", "medium", "narrow")):
            score -= 4
        if any(k in (f["style"] or "").lower() for k in ("regular", "book", "normal")) or not (f["style"] or "").strip():
            score += 3
        if "mono" in fam:
            score -= 5
        if want_cjk and ("cjk" in fam or "hei" in fam or "song" in fam or "noto sans sc" in fam or "source han" in fam or "wenquanyi" in fam or f.get("zh")):
            score += 5
        if not want_cjk and any(k in fam for k in ("dejavu sans", "liberation sans", "arial", "helvetica", "noto sans")):
            score += 3
        cands.append((score, f))
    cands.sort(key=lambda x: -x[0])
    for score, f in cands[:80]:
        if covers(f["file"], text):
            return f
    return None


def cmd_env(a):
    info = {"relabel": VERSION, "python": sys.version.split()[0], "pillow": None, "numpy": None, "tesseract": None, "tesseract_langs": [], "fonts": 0, "cjk_fonts": []}
    try:
        import PIL
        info["pillow"] = PIL.__version__
    except Exception:
        pass
    try:
        import numpy
        info["numpy"] = numpy.__version__
    except Exception:
        pass
    if shutil.which("tesseract"):
        info["tesseract"] = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.splitlines()[0] if True else None
        r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True)
        info["tesseract_langs"] = [l.strip() for l in (r.stdout + r.stderr).splitlines()[1:] if l.strip() and " " not in l.strip()]
    fl = font_files()
    info["fonts"] = len(fl)
    if Image:
        info["cjk_fonts"] = sorted({f["family"] for f in fl if covers(f["file"], "图表中文")})[:10]
    print(json.dumps(info, ensure_ascii=False, indent=1))
    if a.out:
        json.dump(info, open(a.out, "w"), ensure_ascii=False, indent=1)


def cmd_fonts(a):
    text = "汉字测试" if a.lang == "zh" else "Aa0μ±°"
    for f in font_files():
        if covers(f["file"], text):
            print("%s | %s | %s" % (f["family"], f["style"], f["file"]))


# ------------------------------------------------------------------ OCR
def tesseract_words(img, lang, scale=2.0, psm=11):
    if not shutil.which("tesseract"):
        raise RuntimeError("tesseract not installed: OCR unavailable")
    import tempfile
    tmp = tempfile.mkdtemp()
    im = img.convert("L")
    if scale != 1 and max(img.size) * scale > 3200:
        scale = max(1.0, 3200 / max(img.size))  # large figures: no need to upscale (speed)
    if scale != 1:
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    p = os.path.join(tmp, "in.png")
    im.save(p)
    words = []
    for ps in ([psm] if isinstance(psm, int) else psm):
        try:
            r = subprocess.run(["tesseract", p, "stdout", "-l", lang, "--psm", str(ps), "tsv"], capture_output=True, text=True, timeout=120,
                               env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        except subprocess.TimeoutExpired:
            continue
        rows = r.stdout.splitlines()
        if not rows:
            continue
        hdr = rows[0].split("\t")
        for line in rows[1:]:
            c = line.split("\t")
            if len(c) != len(hdr):
                continue
            d = dict(zip(hdr, c))
            t = d.get("text", "").strip()
            if not t or float(d.get("conf", -1)) < 0:
                continue
            x, y, w, h = [int(int(d[k]) / scale) for k in ("left", "top", "width", "height")]
            words.append({"text": t, "box": [x, y, x + w, y + h], "conf": float(d["conf"]), "line": "%s-%s-%s-%s" % (ps, d["block_num"], d["par_num"], d["line_num"])})
    shutil.rmtree(tmp, ignore_errors=True)
    return words


def group_lines(words):
    lines = {}
    for w in words:
        lines.setdefault(w["line"], []).append(w)
    out = []
    for k, ws in lines.items():
        ws.sort(key=lambda w: w["box"][0])
        sep = "" if all(has_cjk(w["text"]) for w in ws) else " "
        box = [min(w["box"][0] for w in ws), min(w["box"][1] for w in ws), max(w["box"][2] for w in ws), max(w["box"][3] for w in ws)]
        out.append({"text": sep.join(w["text"] for w in ws), "box": box, "conf": round(sum(w["conf"] for w in ws) / len(ws), 1), "words": ws})
    out.sort(key=lambda l: (l["box"][1], l["box"][0]))
    return out


PSMS = [11, 3]  # sparse text + automatic layout; add 12/6 with --psm if labels are missed


def ocr_lines(img, lang, scale=2.0, psms=None):
    """Run several tesseract page-segmentation modes and merge lines (dedupe overlapping boxes, keep the best-confidence reading)."""
    words = tesseract_words(img, lang, scale, psms or PSMS)
    lines = group_lines(words)
    lines = [l for l in lines if re.search(r"[\w\u3400-\u9fff]", l["text"])]
    merged = []
    for l in sorted(lines, key=lambda l: -(l["conf"] * min(len(l["text"]), 40))):
        if any(_iou(l["box"], m["box"]) > 0.5 for m in merged):
            continue
        merged.append(l)
    return sorted(merged, key=lambda l: (l["box"][1], l["box"][0])), lines


def cmd_ocr(a):
    img = Image.open(a.image)
    lines, raw = ocr_lines(img, a.lang, a.scale, [int(x) for x in a.psm.split(",")] if a.psm else None)
    words = raw
    res = {"image": a.image, "size": img.size, "lang": a.lang, "scale": a.scale, "psm_modes": PSMS, "lines": lines, "all_line_readings": raw}
    json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)
    print("ocr %s %s: %d merged lines (from %d readings) -> %s" % (a.image, img.size, len(lines), len(raw), a.out))
    for l in lines:
        print("  %-40s box=%s conf=%s" % (l["text"][:40], l["box"], l["conf"]))


def _norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"\s+", "", s)


CONFUSABLE = str.maketrans({"α": "a", "β": "b", "γ": "y", "μ": "u", "µ": "u", "κ": "k", "ν": "v", "ρ": "p", "τ": "t", "χ": "x", "ω": "w", "ο": "o",
                            "°": "o", "×": "x", "−": "-", "–": "-", "—": "-", "₂": "2", "₃": "3", "²": "2", "³": "3", "⁺": "+", "⁻": "-", "Δ": "a", "Ω": "o", "λ": "a", "σ": "o"})


def symbol_tolerant_similarity(read, expected):
    return similarity((read or "").translate(CONFUSABLE), (expected or "").translate(CONFUSABLE))


def similarity(a, b):
    import difflib
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def cmd_find(a):
    img = Image.open(a.image)
    if a.ocr and os.path.exists(a.ocr):
        d = json.load(open(a.ocr))
        lines = d.get("all_line_readings") or d["lines"]
    else:
        lines = ocr_lines(img, a.lang, a.scale)[1]
    cands = []
    target = a.text
    for l in lines:
        s = similarity(l["text"], target)
        cands.append((s, l["text"], l["box"]))
        # word-level / sub-span matches inside a line
        ws = l["words"]
        for i in range(len(ws)):
            for j in range(i, min(len(ws), i + 6)):
                t = " ".join(w["text"] for w in ws[i:j + 1])
                b = [min(w["box"][0] for w in ws[i:j + 1]), min(w["box"][1] for w in ws[i:j + 1]), max(w["box"][2] for w in ws[i:j + 1]), max(w["box"][3] for w in ws[i:j + 1])]
                cands.append((similarity(t, target), t, b))
    if a.near:
        nx, ny = [float(v) for v in a.near.split(",")]
        cands = [(s - 0.0005 * math.hypot((b[0] + b[2]) / 2 - nx, (b[1] + b[3]) / 2 - ny), t, b) for s, t, b in cands]
    cands.sort(key=lambda c: -c[0])
    seen, out = set(), []
    for s, t, b in cands:
        k = tuple(b)
        if k in seen:
            continue
        seen.add(k)
        out.append({"score": round(s, 3), "text": t, "box": b})
        if len(out) >= a.top:
            break
    print(json.dumps({"query": target, "candidates": out}, ensure_ascii=False, indent=1))


# ------------------------------------------------------------------ editing
def border_pixels(img, box, pad=3):
    x0, y0, x1, y1 = box
    W, H = img.size
    px = []
    for x in range(max(0, x0 - pad), min(W, x1 + pad)):
        for y in (max(0, y0 - pad), min(H - 1, y1 + pad - 1)):
            px.append(img.getpixel((x, y)))
    for y in range(max(0, y0 - pad), min(H, y1 + pad)):
        for x in (max(0, x0 - pad), min(W - 1, x1 + pad - 1)):
            px.append(img.getpixel((x, y)))
    return px


def _med(vals):
    s = sorted(vals)
    return s[len(s) // 2]


def background_of(img, box, pad=3):
    px = border_pixels(img, box, pad)
    ch = len(px[0]) if isinstance(px[0], tuple) else 1
    if ch == 1:
        return _med(px), 0
    med = tuple(_med([p[i] for p in px]) for i in range(ch))
    spread = max(max(p[i] for p in px) - min(p[i] for p in px) for i in range(min(ch, 3)))
    return med, spread


def erase(img, box, pad=2):
    """Fill box with background: flat median, or per-row linear interpolation between left and right border (gradients)."""
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(img.width, x1 + pad), min(img.height, y1 + pad)
    bg, spread = background_of(img, [x0, y0, x1, y1], 2)
    d = ImageDraw.Draw(img)
    if spread < 24:
        d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=bg)
        return {"method": "flat", "bg": bg, "border_spread": spread}
    for y in range(y0, y1):
        L = img.getpixel((max(0, x0 - 2), y))
        Rr = img.getpixel((min(img.width - 1, x1 + 1), y))
        for x in range(x0, x1):
            t = (x - x0) / max(1, x1 - x0 - 1)
            if isinstance(L, tuple):
                img.putpixel((x, y), tuple(int(L[i] * (1 - t) + Rr[i] * t) for i in range(len(L))))
            else:
                img.putpixel((x, y), int(L * (1 - t) + Rr * t))
    return {"method": "row-interpolated (gradient background)", "bg": bg, "border_spread": spread}


def text_color_of(img, box, bg):
    """Darkest/most-contrasting pixel cluster inside the original box = the label's ink colour."""
    x0, y0, x1, y1 = [int(v) for v in box]
    crop = img.crop((x0, y0, x1, y1)).convert("RGB")
    best, bestd = None, -1
    bgc = bg if isinstance(bg, tuple) else (bg, bg, bg)
    counts = {}
    for p in crop.getdata():
        dist = sum(abs(p[i] - bgc[i]) for i in range(3))
        if dist > 150:
            q = tuple(v // 16 * 16 for v in p)
            counts[q] = counts.get(q, 0) + 1
    if not counts:
        return (0, 0, 0)
    q = max(counts, key=counts.get)
    pix = [p for p in crop.getdata() if tuple(v // 16 * 16 for v in p) == q]
    return tuple(_med([p[i] for p in pix]) for i in range(3))


def wrap_lines(text, font, max_w, layout=None):
    if layout == "two-line" and " " in text.strip() or "\n" in text:
        if "\n" in text:
            return text.split("\n")
        # split at the CJK/Latin boundary if present, else middle space
        m = re.match(r"^([㐀-鿿　-〿＀-￯（）()\s]+)\s+(.+)$", text) or re.match(r"^(.+?)\s+([㐀-鿿].*)$", text)
        if m:
            return [m.group(1).strip(), m.group(2).strip()]
    words = re.findall(r"[㐀-鿿　-〿＀-￯]|[^\s㐀-鿿]+|\s+", text)
    lines, cur = [], ""
    for w in words:
        trial = cur + w
        if cur and font.getlength(trial.strip()) > max_w:
            lines.append(cur.strip())
            cur = w.lstrip()
        else:
            cur = trial
    if cur.strip():
        lines.append(cur.strip())
    return lines or [""]


def ink_block(font, lines, pitch_ratio=1.2):
    """(width, height, top_offset) of the ink of stacked lines."""
    size = font.size
    bbs = [font.getbbox(l) if l else (0, 0, 0, 0) for l in lines]
    width = max((b[2] - b[0]) for b in bbs) if bbs else 0
    top = bbs[0][1]
    pitch = size * pitch_ratio
    height = (len(lines) - 1) * pitch + (bbs[-1][3]) - top
    return width, height, top


def size_matching_old(font_path, old_text, box):
    """Font size whose ink height for the OLD text equals the OCR ink box height (same visual size as before)."""
    f = ImageFont.truetype(font_path, 100)
    sample = (old_text or "Hg").split("\n")[0]
    bb = f.getbbox(sample)
    ink_h = max(1, bb[3] - bb[1])
    h = box[3] - box[1]
    n_lines = max(1, len((old_text or "").split("\n")))
    if n_lines > 1:
        return max(6, int(round(100 * h / (ink_h + (n_lines - 1) * 120))))
    s_h = 100 * h / ink_h
    ink_w = max(1, bb[2] - bb[0])
    s_w = 100 * (box[2] - box[0]) / ink_w
    return max(6, int(round(min(s_h, s_w * 1.08))))


def fit_text(text, font_path, box, start_px, min_px, layout=None, pitch=1.2):
    w, h = box[2] - box[0], box[3] - box[1]
    size = start_px
    while size >= min_px:
        f = ImageFont.truetype(font_path, size)
        lines = wrap_lines(text, f, w, layout)
        tw, th, top = ink_block(f, lines, pitch)
        if tw <= w + 1 and th <= h * 1.06 + 1:
            return size, lines, tw, th, True
        size -= 1
    f = ImageFont.truetype(font_path, min_px)
    lines = wrap_lines(text, f, w, layout)
    tw, th, top = ink_block(f, lines, pitch)
    return min_px, lines, tw, th, False


def free_extent(img, box, direction, bg, limit=400, tol=40):
    """How far the box can grow in a direction while staying on background pixels."""
    x0, y0, x1, y1 = box
    W, H = img.size
    bgc = bg if isinstance(bg, tuple) else (bg,) * 3
    rgb = img.convert("RGB")

    def clean_col(x):
        return all(sum(abs(a - b) for a, b in zip(rgb.getpixel((x, y)), bgc)) < tol for y in range(max(0, y0), min(H, y1)))

    def clean_row(y):
        return all(sum(abs(a - b) for a, b in zip(rgb.getpixel((x, y)), bgc)) < tol for x in range(max(0, x0), min(W, x1)))
    n = 0
    if direction == "right":
        while n < limit and x1 + n + 1 < W and clean_col(x1 + n + 1):
            n += 1
    elif direction == "left":
        while n < limit and x0 - n - 1 >= 0 and clean_col(x0 - n - 1):
            n += 1
    elif direction == "down":
        while n < limit and y1 + n + 1 < H and clean_row(y1 + n + 1):
            n += 1
    elif direction == "up":
        while n < limit and y0 - n - 1 >= 0 and clean_row(y0 - n - 1):
            n += 1
    return max(0, n - 3)


def plan_layout(work, box, new, font_path, start_px, min_px, e, bg):
    """Order of preference: same size on one line -> grow into free background beside the label -> shrink to 85% ->
    wrap to more lines (growing down/up into free space) -> shrink to the minimum. Returns size, lines, box, ok, grown, strategy."""
    grow = e.get("grow", "both")
    align = e.get("align", "center")
    multi = "\n" in new or e.get("layout") == "two-line"
    target = list(box)
    grown = {}
    f0 = ImageFont.truetype(font_path, start_px)

    def one_line_fit(sz, tb):
        f = ImageFont.truetype(font_path, sz)
        lines = new.split("\n") if multi else [new]
        if multi and len(lines) == 1:
            lines = wrap_lines(new, f, 10 ** 6, "two-line")
        tw, th, top = ink_block(f, lines)
        return tw <= tb[2] - tb[0] + 1 and th <= (tb[3] - tb[1]) * 1.06 + 1, lines, tw, th
    ok, lines, tw, th = one_line_fit(start_px, target)
    if ok:
        return start_px, lines, target, True, grown, "same size, fits original box"
    # grow horizontally into free background
    if grow != "none":
        need = int(tw - (target[2] - target[0])) + 4
        if need > 0:
            if align == "center" and grow in ("both", "horizontal"):
                r = min(free_extent(work, target, "right", bg), need // 2 + 2)
                l = min(free_extent(work, target, "left", bg), need // 2 + 2)
                m = min(r, l)
                if m > 0:
                    target[0] -= m; target[2] += m; grown["left"] = grown["right"] = m
            else:
                for direc in (["right", "left"] if align == "left" else ["left", "right"]) if grow in ("both", "horizontal") else [grow]:
                    need = int(tw - (target[2] - target[0])) + 4
                    if need <= 0 or direc not in ("left", "right"):
                        continue
                    g = min(free_extent(work, target, direc, bg), need)
                    if g > 0:
                        if direc == "right":
                            target[2] += g
                        else:
                            target[0] -= g
                        grown[direc] = g
        if multi:  # stacked lines need height
            need_h = int(th - (target[3] - target[1])) + 2
            if need_h > 0:
                up = min(free_extent(work, target, "up", bg), need_h // 2 + 1)
                dn = min(free_extent(work, target, "down", bg), need_h - up)
                target[1] -= up; target[3] += dn
                if up: grown["up"] = up
                if dn: grown["down"] = dn
    ok, lines, tw, th = one_line_fit(start_px, target)
    if not ok and grow != "none" and tw <= target[2] - target[0] + 1 and th > (target[3] - target[1]) * 1.06:
        need_h = int(th - (target[3] - target[1]) * 1.06) + 2  # e.g. CJK ink is taller than Latin x-height text
        up = min(free_extent(work, target, "up", bg), need_h // 2 + 1)
        dn = min(free_extent(work, target, "down", bg), need_h - up)
        target[1] -= up; target[3] += dn
        if up: grown["up"] = grown.get("up", 0) + up
        if dn: grown["down"] = grown.get("down", 0) + dn
    for sz in range(start_px, max(min_px, int(start_px * 0.85)) - 1, -1):
        ok, lines, tw, th = one_line_fit(sz, target)
        if ok:
            return sz, lines, target, True, grown, "kept line structure" + (", grew into free background" if grown else "") + (", shrank %d->%dpx" % (start_px, sz) if sz < start_px else "")
    if e.get("allow_wrap", True) and not multi:
        need_h = int(start_px * 1.2 * 2 - (target[3] - target[1]))
        if need_h > 0 and grow != "none":
            up = min(free_extent(work, target, "up", bg), need_h // 2 + 1)
            dn = min(free_extent(work, target, "down", bg), need_h - up)
            target[1] -= up; target[3] += dn
            if up: grown["up"] = grown.get("up", 0) + up
            if dn: grown["down"] = grown.get("down", 0) + dn
        sz, lines, tw, th, ok = fit_text(new, font_path, target, start_px, min_px, None)
        if ok:
            return sz, lines, target, True, grown, "wrapped to %d lines" % len(lines) + (", shrank %d->%dpx" % (start_px, sz) if sz < start_px else "")
    for sz in range(start_px, min_px - 1, -1):
        ok, lines, tw, th = one_line_fit(sz, target)
        if ok:
            return sz, lines, target, True, grown, "shrank %d->%dpx (no free space to grow)" % (start_px, sz)
    ok, lines, tw, th = one_line_fit(min_px, target)
    return min_px, lines, target, False, grown, "does not fit at minimum size"


def cmd_apply(a):
    spec = json.load(open(a.spec, encoding="utf-8"))
    if spec.get("uniform_size") and not getattr(a, "_dry", False):
        # dry run to learn each label's fitted size, then give every label of a group the group's smallest size
        import copy, tempfile
        b = copy.copy(a)
        b._dry = True
        tmpd = tempfile.mkdtemp()
        b.out = os.path.join(tmpd, "dry.png")
        b.report = os.path.join(tmpd, "dry.json")
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_apply(b)
        dry = {r.get("id"): r for r in json.load(open(b.report))["edits"]}
        groups = {}
        for e in spec["edits"]:
            if not e.get("delete") and not e.get("size_px") and dry.get(e.get("id"), {}).get("size_px"):
                groups.setdefault(e.get("group", "all"), []).append(dry[e["id"]]["size_px"])
        for e in spec["edits"]:
            g = groups.get(e.get("group", "all"))
            if g and not e.get("delete") and not e.get("size_px"):
                e["size_px"] = min(g)
        spec["_uniform_sizes"] = {k: min(v) for k, v in groups.items()}
        shutil.rmtree(tmpd, ignore_errors=True)
        tmp_spec = os.path.splitext(a.out)[0] + "_spec_uniform.json"
        json.dump(spec, open(tmp_spec, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        a.spec = tmp_spec
    img = Image.open(a.image)
    mode = img.mode
    work = img.convert("RGBA") if mode in ("P", "LA") else img.copy()
    if work.mode == "RGBA":
        bgflat = Image.new("RGBA", work.size, (255, 255, 255, 255))
    fcfg = spec.get("font", {})
    report = {"image": a.image, "size": img.size, "mode": mode, "edits": [], "fonts_used": {}}
    for e in spec["edits"]:
        box = [int(v) for v in e["box"]]
        rec = {"id": e.get("id"), "old": e.get("old"), "new": e.get("new"), "box_original": box}
        bg, spread = background_of(work, box)
        color = tuple(e["color"]) if e.get("color") and isinstance(e["color"], list) else (text_color_of(work, box, bg) if fcfg.get("color", "auto") == "auto" else tuple(int(fcfg["color"][i:i + 2], 16) for i in (1, 3, 5)))
        old_h = box[3] - box[1]
        rec["erase"] = erase(work, box, e.get("pad", 2))
        if e.get("delete"):
            rec["action"] = "deleted"
            report["edits"].append(rec)
            continue
        new = e["new"]
        prefer = [e.get("font_family")] if e.get("font_family") else []
        prefer += [fcfg.get("cjk")] if has_cjk(new) else []
        prefer += [fcfg.get("latin")]
        fnt = pick_font(new, prefer, e.get("bold", fcfg.get("bold", False)))
        if not fnt:
            rec["error"] = "no installed font covers every character of %r" % new
            report["edits"].append(rec)
            continue
        target = list(box)
        old_font = pick_font(e.get("old") or "Hg", [e.get("font_family"), fcfg.get("latin")]) if e.get("old") else fnt
        start_px = int(e.get("size_px") or max(fcfg.get("min_px", 11), size_matching_old((old_font or fnt)["file"], e.get("old"), box)))
        if has_cjk(new) and not has_cjk(e.get("old") or ""):
            start_px = int(e.get("size_px") or max(fcfg.get("min_px", 11), round(start_px * 0.95)))
        min_px = int(e.get("min_px") or fcfg.get("min_px", 11))
        size, lines, target, ok, grown, strategy = plan_layout(work, target, new, fnt["file"], start_px, min_px, e, bg)
        f = ImageFont.truetype(fnt["file"], size)
        d = ImageDraw.Draw(work)
        tw, th, top = ink_block(f, lines)
        y = target[1] + (target[3] - target[1] - th) / 2 - top
        fill = color + ((255,) if work.mode == "RGBA" and len(color) == 3 else ()) if isinstance(color, tuple) else color
        for ln in lines:
            bb = f.getbbox(ln) if ln else (0, 0, 0, 0)
            lw = bb[2] - bb[0]
            al = e.get("align", "center")
            x = target[0] - bb[0] + ((target[2] - target[0] - lw) / 2 if al == "center" else 0 if al == "left" else target[2] - target[0] - lw)
            d.text((x, y), ln, font=f, fill=fill)
            y += size * 1.2
        rec.update(action="replaced", font=fnt["family"], font_file=fnt["file"], size_px=size, start_px=start_px, lines=lines, color=list(color) if isinstance(color, tuple) else color,
                   box_final=target, grown=grown, fits=ok, shrunk=size < start_px, layout_strategy=strategy)
        if not ok:
            rec["warning"] = "text does not fit even at min size %dpx: consider two lines, a larger free area, or ask for a shorter approved form" % min_px
        report["fonts_used"][fnt["family"]] = fnt["file"]
        report["edits"].append(rec)
    out = work.convert(mode) if mode in ("P", "LA") else work
    params = {}
    if img.info.get("dpi"):
        params["dpi"] = img.info["dpi"]
    out.save(a.out, **params)
    rp = a.report or os.path.splitext(a.out)[0] + "_edits.json"
    json.dump(report, open(rp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("applied %d edits -> %s (report %s)" % (len(report["edits"]), a.out, rp))
    for r in report["edits"]:
        print("  %s %r -> %r size=%s/%s fits=%s grown=%s [%s] %s" % (r.get("id"), r.get("old"), r.get("new"), r.get("size_px"), r.get("start_px"), r.get("fits"), r.get("grown"), r.get("layout_strategy"), r.get("warning") or r.get("error") or ""))


def cmd_verify(a):
    spec = json.load(open(a.spec, encoding="utf-8"))
    o = Image.open(a.orig).convert("RGB")
    n = Image.open(a.new).convert("RGB")
    res = {"original": a.orig, "output": a.new, "size_equal": o.size == n.size, "labels": [], "checks": []}
    erep = {}
    rp = os.path.splitext(a.new)[0] + "_edits.json"
    if os.path.exists(rp):
        erep = {r.get("id"): r for r in json.load(open(rp, encoding="utf-8"))["edits"]}
    boxes = []
    for e in spec["edits"]:
        r = erep.get(e.get("id"), {})
        b = r.get("box_final") or e["box"]
        b0 = e["box"]
        boxes.append([min(b[0], b0[0]) - 3, min(b[1], b0[1]) - 3, max(b[2], b0[2]) + 3, max(b[3], b0[3]) + 3])
    # pixel diff outside edited boxes
    if o.size == n.size:
        diff = ImageChops.difference(o, n).convert("L")
        mask = Image.new("L", o.size, 255)
        md = ImageDraw.Draw(mask)
        for b in boxes:
            md.rectangle(b, fill=0)
        outside = ImageChops.multiply(diff.point(lambda v: 255 if v > 8 else 0), mask)
        changed = sum(1 for v in outside.getdata() if v)
        res["checks"].append({"check": "pixels changed outside edited label boxes", "measured": changed, "required": 0, "pass": changed == 0})
    else:
        res["checks"].append({"check": "image size unchanged", "measured": [n.size, o.size], "pass": False})
    have_ocr = bool(shutil.which("tesseract"))
    for e, b in zip(spec["edits"], boxes):
        r = erep.get(e.get("id"), {})
        lab = {"id": e.get("id"), "object": e.get("object"), "expected": None if e.get("delete") else e["new"], "original_text": e.get("old"), "box": r.get("box_final") or e["box"],
               "language": "zh" if has_cjk(e.get("new", "")) and not re.search(r"[A-Za-z]{2}", e.get("new", "")) else "bilingual" if has_cjk(e.get("new", "")) else "en",
               "font": r.get("font"), "size_px": r.get("size_px"), "lines": r.get("lines")}
        if have_ocr:
            pad = 4
            crop = n.crop((max(0, b[0] - pad), max(0, b[1] - pad), min(n.width, b[2] + pad), min(n.height, b[3] + pad)))
            lang = a.lang or ("chi_sim+eng" if has_cjk(e.get("new", "")) else "eng")
            words = tesseract_words(crop, lang, 3.0, [7, 6, 3])
            seen = []
            for ps in ("7", "6", "3"):
                t = (" " if not has_cjk(e.get("new", "")) else "").join(w["text"] for w in words if w["line"].startswith(ps + "-"))
                seen.append(t)
            read = max(seen, key=lambda t: similarity(t, e.get("new", "")) if not e.get("delete") else -len(t)) if seen else ""
            lab["ocr_readback"] = read
            if e.get("delete"):
                lab["match"] = round(1 - min(1, len(_norm(read)) / 5), 3)
                lab["pass"] = len(_norm(read)) == 0
            else:
                sim = similarity(read, e["new"])
                sim2 = symbol_tolerant_similarity(read, e["new"])
                lab["match"] = round(sim, 3)
                lab["match_symbol_tolerant"] = round(sim2, 3)
                lab["pass"] = sim >= 0.85 or sim2 >= 0.9
                lab["note"] = "OCR read-back is a sanity check; scientific symbols (Greek, sub/superscripts) can be misread by OCR - exact string is guaranteed by typesetting from the approved text" if sim < 1 else None
        else:
            lab["ocr_readback"] = None
            lab["pass"] = None
            lab["note"] = "tesseract unavailable: read-back not performed; text was typeset from the approved string"
        lab["exact_string_typeset"] = (r.get("lines") and "".join(r["lines"]).replace(" ", "") == (e.get("new") or "").replace("\n", "").replace(" ", "")) if not e.get("delete") else True
        lab["min_size_ok"] = (r.get("size_px") or 99) >= int(spec.get("font", {}).get("min_px", 11))
        lab["fits"] = r.get("fits", True)
        res["labels"].append(lab)
    res["checks"].append({"check": "every label typeset exactly from the approved string", "pass": all(l["exact_string_typeset"] for l in res["labels"])})
    res["checks"].append({"check": "all labels fit without overflow", "pass": all(l["fits"] for l in res["labels"])})
    res["checks"].append({"check": "font size >= minimum", "pass": all(l["min_size_ok"] for l in res["labels"])})
    if have_ocr:
        res["checks"].append({"check": "OCR read-back matches expected (>= 0.85)", "pass": all(l["pass"] for l in res["labels"]), "note": "advisory for symbols"})
    res["all_pass"] = all(c["pass"] for c in res["checks"] if c["check"] != "OCR read-back matches expected (>= 0.85)") and all(c["pass"] for c in res["checks"])
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("verify: all_pass=%s" % res["all_pass"])
    for c in res["checks"]:
        print("  [%s] %s %s" % ("ok" if c["pass"] else "FAIL", c["check"], c.get("measured", "")))
    for l in res["labels"]:
        print("  %s expected=%r ocr=%r match=%s" % (l["id"], l["expected"], l.get("ocr_readback"), l.get("match")))


def load_terms(path):
    """Accept {en: zh}, [{en, zh}], [{source, target}], [[en, zh]], {terms: [...]} -> list of (src, dst, raw)."""
    d = json.load(open(path, encoding="utf-8"))
    if isinstance(d, dict):
        for k in ("terms", "glossary", "items", "entries", "mapping", "labels"):
            if k in d:
                d = d[k]
                break
    out = []
    if isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, str):
                out.append((k, v, {k: v}))
            elif isinstance(v, dict):
                dst = v.get("zh") or v.get("cn") or v.get("target") or v.get("chinese") or v.get("translation")
                if dst:
                    out.append((k, dst, v))
    elif isinstance(d, list):
        for it in d:
            if isinstance(it, (list, tuple)) and len(it) >= 2:
                out.append((str(it[0]), str(it[1]), it))
            elif isinstance(it, dict):
                keys = {k.lower(): k for k in it}
                src = next((it[keys[k]] for k in ("en", "english", "source", "src", "original", "term_en", "label_en", "old") if k in keys), None)
                dst = next((it[keys[k]] for k in ("zh", "cn", "chinese", "target", "dst", "translation", "term_zh", "label_zh", "new") if k in keys), None)
                if src and dst:
                    out.append((str(src), str(dst), it))
    return out


def cmd_plan_terms(a):
    """Match every OCR'd label to the confirmed term list and write edits.json (zh | bilingual | en-fix)."""
    img = Image.open(a.image)
    ocr = json.load(open(a.ocr)) if a.ocr else {"lines": ocr_lines(img, a.lang, 2.0)[0]}
    lines = ocr["lines"]
    # dedupe near-identical boxes (psm 11 and 6 produce duplicates)
    uniq = []
    for l in sorted(lines, key=lambda l: -l["conf"]):
        if not any(_iou(l["box"], u["box"]) > 0.6 for u in uniq):
            uniq.append(l)
    lines = sorted(uniq, key=lambda l: (l["box"][1], l["box"][0]))
    terms = load_terms(a.terms)
    # candidate label groups: single lines and vertically stacked neighbours (wrapped labels)
    groups = [[i] for i in range(len(lines))]
    for i, l in enumerate(lines):
        for j, m in enumerate(lines):
            if j <= i:
                continue
            cx1, cx2 = (l["box"][0] + l["box"][2]) / 2, (m["box"][0] + m["box"][2]) / 2
            h = l["box"][3] - l["box"][1]
            if 0 <= m["box"][1] - l["box"][3] <= 1.2 * h and abs(cx1 - cx2) < 0.6 * max(l["box"][2] - l["box"][0], m["box"][2] - m["box"][0]):
                groups.append([i, j])
    scored = []
    for g in groups:
        text = " ".join(lines[k]["text"] for k in g)
        for src, dst, raw in terms:
            sim = similarity(text, src)
            if sim >= a.min_score:
                scored.append((sim + 0.02 * len(g), g, text, src, dst))
    scored.sort(key=lambda x: -x[0])
    used, edits = set(), []
    for sc, g, text, src, dst in scored:
        if any(k in used for k in g):
            continue
        used.update(g)
        box = [min(lines[k]["box"][0] for k in g), min(lines[k]["box"][1] for k in g), max(lines[k]["box"][2] for k in g), max(lines[k]["box"][3] for k in g)]
        new = dst if a.mode == "zh" else src if a.mode == "en-fix" else "%s\n%s" % (dst, src)
        edits.append({"id": "T%02d" % (len(edits) + 1), "old": "\n".join(lines[k]["text"] for k in g), "ocr_text": text, "term_source": src, "new": new,
                      "box": box, "match": round(sc, 3), "layout": "two-line" if a.mode == "bilingual" else None})
    unmatched = [{"text": l["text"], "box": l["box"], "conf": l["conf"]} for i, l in enumerate(lines) if i not in used and re.search(r"[A-Za-z]{2,}", l["text"])]
    spec = {"font": {"latin": a.latin, "cjk": a.cjk, "min_px": a.min_px}, "edits": edits,
            "_plan": {"image": a.image, "terms": a.terms, "mode": a.mode, "matched": len(edits), "terms_total": len(terms),
                      "terms_not_found_in_image": [t[0] for t in terms if t[0] not in {e["term_source"] for e in edits}],
                      "ocr_lines_unmatched": unmatched,
                      "note": "review: unmatched OCR lines stay unchanged (variables, numbers, symbols) unless the task lists them; terms not found may be OCR misses -> use `find`"}}
    json.dump(spec, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("plan-terms: %d edits from %d terms; %d terms not found; %d unmatched text lines -> %s" % (len(edits), len(terms), len(spec["_plan"]["terms_not_found_in_image"]), len(unmatched), a.out))
    for e in edits:
        print("  %s %-34r -> %-24r match=%s box=%s" % (e["id"], e["ocr_text"][:34], e["new"][:24], e["match"], e["box"]))
    for t in spec["_plan"]["terms_not_found_in_image"]:
        print("  NOT FOUND:", t)
    for u in unmatched:
        print("  UNMATCHED OCR:", u["text"], u["box"])


def _iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u else 0


def cmd_crop(a):
    im = Image.open(a.image)
    b = [int(v) for v in a.box.split(",")]
    c = im.crop(b)
    if a.scale != 1:
        c = c.resize((int(c.width * a.scale), int(c.height * a.scale)), Image.LANCZOS)
    c.save(a.out)
    print("crop", b, "->", a.out, c.size)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("env"); p.add_argument("--out")
    p = sp.add_parser("fonts"); p.add_argument("--lang", default="en")
    p = sp.add_parser("ocr"); p.add_argument("image"); p.add_argument("--out", required=True); p.add_argument("--lang", default="eng"); p.add_argument("--scale", type=float, default=2.0)
    p.add_argument("--both", action="store_true", help="(kept for compatibility)"); p.add_argument("--psm", help="tesseract page-segmentation modes, e.g. 11,3,12,6 (default 11,3)")
    p = sp.add_parser("find"); p.add_argument("image"); p.add_argument("--text", required=True); p.add_argument("--ocr"); p.add_argument("--near"); p.add_argument("--lang", default="eng")
    p.add_argument("--scale", type=float, default=2.0); p.add_argument("--top", type=int, default=5)
    p = sp.add_parser("apply"); p.add_argument("image"); p.add_argument("--spec", required=True); p.add_argument("--out", required=True); p.add_argument("--report")
    p = sp.add_parser("verify"); p.add_argument("orig"); p.add_argument("new"); p.add_argument("--spec", required=True); p.add_argument("--out", required=True); p.add_argument("--lang")
    p = sp.add_parser("plan-terms"); p.add_argument("image"); p.add_argument("--terms", required=True); p.add_argument("--ocr"); p.add_argument("--out", required=True)
    p.add_argument("--mode", default="zh", choices=["zh", "bilingual", "en-fix"]); p.add_argument("--lang", default="eng"); p.add_argument("--min-score", type=float, default=0.8)
    p.add_argument("--latin", default="DejaVu Sans"); p.add_argument("--cjk", default="Noto Sans CJK SC"); p.add_argument("--min-px", type=int, default=11)
    p = sp.add_parser("crop"); p.add_argument("image"); p.add_argument("--box", required=True); p.add_argument("--out", required=True); p.add_argument("--scale", type=float, default=1)
    a = ap.parse_args()
    if not a.cmd:
        ap.print_help()
        return
    if Image is None and a.cmd not in ("env",):
        print("ERROR Pillow unavailable: %s" % PIL_ERR)
        return
    try:
        globals()["cmd_" + a.cmd.replace("-", "_")](a)
    except Exception as e:
        import traceback
        print("ERROR %s: %s" % (type(e).__name__, e))
        traceback.print_exc(limit=3)


if __name__ == "__main__":
    main()
