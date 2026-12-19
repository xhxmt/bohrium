#!/usr/bin/env python3
"""svgseries - make a series of SVG figures share one visual system (assets, palette, fonts, strokes, terms) and prove it.

  inspect A.svg B.svg ... [--out inv.json]        per figure: size, colours (fill/stroke incl. CSS), fonts and sizes, stroke widths,
                                                  texts (with ids), objects (ids/classes/data-*/title), <use>/<symbol>/<image>
  unify --style style.json [--assets assets_map.json] [--terms terms.csv] [--config series_config.json] --outdir D A.svg B.svg ...
                                                  rewrite copies: colour mapping (explicit map, palette roles, nearest-palette snap),
                                                  font family, font sizes by role (title/label/annotation by size rank), stroke widths,
                                                  term normalisation in text, object -> asset substitution (rect/image/use/g with box)
                                                  writes <D>/<name>.svg, series_config.json (reusable), changes.json
  check --config D/series_config.json D/*.svg [--orig A.svg ...] [--out consistency.json]
                                                  palette compliance, one font family, size ladder, stroke set, assets used,
                                                  every original scientific text preserved (after term mapping)
  render D/*.svg --outdir P [--dpi 200]           PNG previews (cairosvg / rsvg-convert / inkscape / LibreOffice, first available)

Standard library only (ElementTree); rendering uses whatever converter exists and records which.
"""
import argparse, colorsys, copy, csv, json, math, os, re, shutil, subprocess, sys
from xml.etree import ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
XL = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XL)
NAMED = {"black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000", "blue": "#0000ff", "gray": "#808080", "grey": "#808080",
         "orange": "#ffa500", "yellow": "#ffff00", "purple": "#800080", "none": None, "transparent": None, "currentcolor": None}
COLOR_RX = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgb\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)")


def tag(e):
    return e.tag.split("}")[-1]


def norm_color(c):
    if c is None:
        return None
    c = c.strip().lower()
    if c in NAMED:
        return NAMED[c]
    m = re.match(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c)
    if m:
        return "#%02x%02x%02x" % tuple(int(x) for x in m.groups())
    if re.match(r"^#[0-9a-f]{3}$", c):
        return "#" + "".join(ch * 2 for ch in c[1:])
    if re.match(r"^#[0-9a-f]{6}", c):
        return c[:7]
    return None


def rgb(c):
    c = norm_color(c)
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) if c else None


def lab_dist(c1, c2):
    a, b = rgb(c1), rgb(c2)
    if not a or not b:
        return 1e9
    def lab(c):
        r, g, b_ = [x / 255 for x in c]
        f = lambda u: ((u + 0.055) / 1.055) ** 2.4 if u > 0.04045 else u / 12.92
        r, g, b_ = f(r), f(g), f(b_)
        X = (0.4124 * r + 0.3576 * g + 0.1805 * b_) / 0.95047
        Y = 0.2126 * r + 0.7152 * g + 0.0722 * b_
        Z = (0.0193 * r + 0.1192 * g + 0.9505 * b_) / 1.08883
        h = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
        return 116 * h(Y) - 16, 500 * (h(X) - h(Y)), 200 * (h(Y) - h(Z))
    L1, L2 = lab(a), lab(b)
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(L1, L2)))


def parse_style_attr(s):
    out = {}
    for part in (s or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def style_str(d):
    return ";".join("%s:%s" % (k, v) for k, v in d.items())


def get_prop(e, k):
    st = parse_style_attr(e.get("style"))
    return st.get(k, e.get(k))


def set_prop(e, k, v):
    st = parse_style_attr(e.get("style"))
    if k in st:
        st[k] = v
        e.set("style", style_str(st))
    else:
        e.set(k, v)


def num(v, default=None):
    if v is None:
        return default
    m = re.match(r"\s*(-?[\d.]+)", str(v))
    return float(m.group(1)) if m else default


def text_of(e):
    return "".join(e.itertext()).strip()


def object_key(e):
    keys = []
    for k in ("id", "class", "data-object", "data-asset", "data-name", "inkscape:label", "{http://www.inkscape.org/namespaces/inkscape}label", "aria-label"):
        if e.get(k):
            keys.append(e.get(k))
    for ch in e:
        if tag(ch) in ("title", "desc") and (ch.text or "").strip():
            keys.append(ch.text.strip())
    return keys


# ------------------------------------------------------------------ inspect
def inspect_svg(path):
    tree = ET.parse(path)
    root = tree.getroot()
    info = {"file": path, "width": root.get("width"), "height": root.get("height"), "viewBox": root.get("viewBox"),
            "elements": {}, "fills": {}, "strokes": {}, "stroke_widths": {}, "fonts": {}, "font_sizes": {}, "texts": [], "objects": [], "uses": [], "images": 0, "css": []}
    css = " ".join((s.text or "") for s in root.iter("{%s}style" % SVG))
    if css.strip():
        info["css"] = re.findall(r"([^{}]+)\{([^}]*)\}", css)[:50]
        for c in COLOR_RX.findall(css):
            info["fills"][norm_color(c)] = info["fills"].get(norm_color(c), 0) + 1
    for e in root.iter():
        t = tag(e)
        info["elements"][t] = info["elements"].get(t, 0) + 1
        f = norm_color(get_prop(e, "fill"))
        s = norm_color(get_prop(e, "stroke"))
        if f:
            info["fills"][f] = info["fills"].get(f, 0) + 1
        if s:
            info["strokes"][s] = info["strokes"].get(s, 0) + 1
        sw = get_prop(e, "stroke-width")
        if sw:
            info["stroke_widths"][sw] = info["stroke_widths"].get(sw, 0) + 1
        ff = get_prop(e, "font-family")
        if ff:
            info["fonts"][ff] = info["fonts"].get(ff, 0) + 1
        fs = get_prop(e, "font-size")
        if fs:
            info["font_sizes"][fs] = info["font_sizes"].get(fs, 0) + 1
        if t == "text":
            info["texts"].append({"id": e.get("id"), "text": text_of(e), "x": e.get("x"), "y": e.get("y"), "font-size": get_prop(e, "font-size"), "class": e.get("class")})
        if t in ("g", "rect", "circle", "ellipse", "path", "use", "image", "polygon") and object_key(e):
            info["objects"].append({"tag": t, "keys": object_key(e)[:4], "box": [e.get("x"), e.get("y"), e.get("width"), e.get("height")], "transform": e.get("transform")})
        if t == "use":
            info["uses"].append(e.get("{%s}href" % XL) or e.get("href"))
        if t == "image":
            info["images"] += 1
    return info


def cmd_inspect(a):
    res = [inspect_svg(p) for p in a.svgs]
    if a.out:
        json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in res:
        print("== %s size=%sx%s viewBox=%s" % (r["file"], r["width"], r["height"], r["viewBox"]))
        print("   fills:", dict(sorted(r["fills"].items(), key=lambda kv: -kv[1])[:10]))
        print("   strokes:", dict(sorted(r["strokes"].items(), key=lambda kv: -kv[1])[:8]), "widths:", r["stroke_widths"])
        print("   fonts:", r["fonts"], "sizes:", r["font_sizes"])
        print("   texts:", [t["text"] for t in r["texts"]][:30])
        print("   objects:", [(o["tag"], o["keys"][:2]) for o in r["objects"]][:20], "uses:", r["uses"][:10], "images:", r["images"])
    allf = {}
    for r in res:
        for k in r["fonts"]:
            allf.setdefault(k, []).append(os.path.basename(r["file"]))
    print("INCONSISTENCY HINTS: font families across series:", allf)


# ------------------------------------------------------------------ unify
def load_terms(path):
    """CSV/JSON: variant -> canonical (columns like variant/alias/source/en + canonical/preferred/term/target)."""
    pairs = []
    if not path:
        return pairs
    if path.endswith(".json"):
        d = json.load(open(path, encoding="utf-8"))
        if isinstance(d, dict):
            d = d.get("terms", d)
        if isinstance(d, dict):
            pairs = [(k, v) for k, v in d.items() if isinstance(v, str)]
        else:
            for it in d:
                ks = {k.lower(): k for k in it}
                v = next((it[ks[k]] for k in ("variant", "alias", "source", "old", "from", "synonym", "non_preferred") if k in ks), None)
                c = next((it[ks[k]] for k in ("canonical", "preferred", "term", "target", "new", "to", "standard") if k in ks), None)
                if v and c:
                    for vv in re.split(r"[;|/]", v) if isinstance(v, str) else v:
                        pairs.append((vv.strip(), c))
        return pairs
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    for r in rows:
        ks = {k.lower().strip(): k for k in r if k}
        v = next((r[ks[k]] for k in ("variant", "variants", "alias", "aliases", "source", "old", "from", "synonym", "synonyms", "non_preferred") if k in ks), None)
        c = next((r[ks[k]] for k in ("canonical", "preferred", "term", "target", "new", "to", "standard", "preferred_term") if k in ks), None)
        if v and c:
            for vv in re.split(r"[;|/]", v):
                if vv.strip():
                    pairs.append((vv.strip(), c.strip()))
    return pairs


def palette_from_style(style):
    pal = {}
    for k in ("palette", "colors", "colours", "color_roles", "colour_roles"):
        v = style.get(k)
        if isinstance(v, dict):
            for role, c in v.items():
                if isinstance(c, str) and norm_color(c):
                    pal[role] = norm_color(c)
                elif isinstance(c, dict) and norm_color(c.get("hex") or c.get("color") or ""):
                    pal[role] = norm_color(c.get("hex") or c.get("color"))
        elif isinstance(v, list):
            for i, c in enumerate(v):
                cc = c if isinstance(c, str) else (c.get("hex") or c.get("color")) if isinstance(c, dict) else None
                if cc and norm_color(cc):
                    pal[(c.get("role") if isinstance(c, dict) and c.get("role") else "c%d" % i)] = norm_color(cc)
    return pal


def explicit_color_map(style):
    m = {}
    for k in ("color_map", "colour_map", "replace_colors", "color_mapping"):
        v = style.get(k)
        if isinstance(v, dict):
            for a, b in v.items():
                if norm_color(a) and norm_color(b):
                    m[norm_color(a)] = norm_color(b)
    return m


def style_font(style):
    for k in ("font_family", "font", "fonts", "typeface"):
        v = style.get(k)
        if isinstance(v, str):
            return v
        if isinstance(v, dict):
            return v.get("family") or v.get("font_family") or v.get("latin") or v.get("default")
    return None


def style_sizes(style):
    for k in ("font_sizes", "font_size", "text_sizes", "sizes"):
        v = style.get(k)
        if isinstance(v, dict):
            return {kk: num(vv) for kk, vv in v.items() if num(vv)}
        if isinstance(v, (int, float)):
            return {"label": float(v)}
    return {}


def style_strokes(style):
    for k in ("stroke_width", "stroke_widths", "line_width", "line_widths"):
        v = style.get(k)
        if isinstance(v, (int, float, str)) and num(v):
            return {"default": num(v)}
        if isinstance(v, dict):
            return {kk: num(vv) for kk, vv in v.items() if num(vv)}
    return {}


def bbox_of(e):
    t = tag(e)
    if t in ("rect", "image", "use", "svg") and e.get("width") and e.get("height"):
        return [num(e.get("x"), 0), num(e.get("y"), 0), num(e.get("width")), num(e.get("height"))]
    if t == "circle":
        r = num(e.get("r"), 0)
        return [num(e.get("cx"), 0) - r, num(e.get("cy"), 0) - r, 2 * r, 2 * r]
    if t == "ellipse":
        rx, ry = num(e.get("rx"), 0), num(e.get("ry"), 0)
        return [num(e.get("cx"), 0) - rx, num(e.get("cy"), 0) - ry, 2 * rx, 2 * ry]
    if t == "g":
        if e.get("data-bbox"):
            v = [float(x) for x in re.split(r"[ ,]+", e.get("data-bbox").strip())]
            return v[:4]
        boxes = [bbox_of(ch) for ch in e if tag(ch) in ("rect", "image", "use", "circle", "ellipse")]
        boxes = [b for b in boxes if b]
        if boxes:
            x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
            x1 = max(b[0] + b[2] for b in boxes); y1 = max(b[1] + b[3] for b in boxes)
            tr = re.match(r"translate\(\s*(-?[\d.]+)[ ,]+(-?[\d.]+)\s*\)", e.get("transform") or "")
            dx, dy = (float(tr.group(1)), float(tr.group(2))) if tr else (0, 0)
            return [x0 + dx, y0 + dy, x1 - x0, y1 - y0]
    return None


def load_asset(path):
    r = ET.parse(path).getroot()
    vb = r.get("viewBox")
    if vb:
        x, y, w, h = [float(v) for v in re.split(r"[ ,]+", vb.strip())]
    else:
        x, y, w, h = 0, 0, num(r.get("width"), 100), num(r.get("height"), 100)
    return r, (x, y, w, h)


def cmd_unify(a):
    style = json.load(open(a.style, encoding="utf-8"))
    os.makedirs(a.outdir, exist_ok=True)
    pal = palette_from_style(style)
    cmap = explicit_color_map(style)
    font = a.font or style_font(style)
    sizes = style_sizes(style)
    strokes = style_strokes(style)
    terms = load_terms(a.terms)
    assets = {}
    if a.assets:
        am = json.load(open(a.assets, encoding="utf-8"))
        items = am.get("assets", am.get("mapping", am)) if isinstance(am, dict) else am
        base = os.path.dirname(os.path.abspath(a.assets))
        if isinstance(items, dict):
            items = [dict(v, object=k) if isinstance(v, dict) else {"object": k, "file": v} for k, v in items.items()]
        for it in items:
            if not isinstance(it, dict):
                continue
            f = it.get("file") or it.get("asset") or it.get("svg") or it.get("path")
            obj = it.get("object") or it.get("name") or it.get("id") or it.get("key")
            if f and obj:
                fp = f if os.path.isabs(f) and os.path.exists(f) else os.path.join(base, os.path.basename(f))
                aliases = it.get("aliases") or it.get("match") or []
                if isinstance(aliases, str):
                    aliases = [aliases]
                assets[obj] = {"file": fp, "aliases": [obj] + list(aliases), "max_count": it.get("max_count") or it.get("count")}
    cfg = {"style_source": a.style, "palette": pal, "explicit_color_map": cmap, "font_family": font, "font_sizes": sizes, "stroke_widths": strokes,
           "terms": [{"variant": v, "canonical": c} for v, c in terms], "assets": {k: {"file": os.path.basename(v["file"]), "aliases": v["aliases"]} for k, v in assets.items()},
           "files": [], "color_decisions": {}}
    changes = []
    # gather size clusters across the series to map to roles: largest -> title, middle -> label, smallest -> annotation
    all_sizes = sorted({num(get_prop(e, "font-size")) for p in a.svgs for e in ET.parse(p).getroot().iter() if num(get_prop(e, "font-size"))}, reverse=True)
    role_of_size = {}
    roles = [r for r in ("title", "label", "annotation") if r in sizes] or list(sizes.keys())
    if sizes and all_sizes:
        if len(all_sizes) == 1:
            role_of_size[all_sizes[0]] = "label" if "label" in sizes else roles[0]
        else:
            for i, s in enumerate(all_sizes):
                if i == 0 and "title" in sizes and s >= 1.25 * all_sizes[-1]:
                    role_of_size[s] = "title"
                elif s == all_sizes[-1] and "annotation" in sizes and len(all_sizes) > 2:
                    role_of_size[s] = "annotation"
                else:
                    role_of_size[s] = "label" if "label" in sizes else roles[min(i, len(roles) - 1)]
    cfg["size_role_mapping"] = {str(k): v for k, v in role_of_size.items()}

    def map_color(c):
        n = norm_color(c)
        if not n:
            return c, None
        if n in cmap:
            return cmap[n], "explicit map"
        if not pal or n in pal.values():
            return n, None
        if n in ("#ffffff", "#000000") and a.keep_bw:
            return n, None
        best = min(pal.items(), key=lambda kv: lab_dist(n, kv[1]))
        if lab_dist(n, best[1]) <= a.snap:
            return best[1], "snapped to palette role %s (dE=%.1f)" % (best[0], lab_dist(n, best[1]))
        return n, "kept (no palette colour within dE %.0f; nearest %s dE=%.1f)" % (a.snap, best[0], lab_dist(n, best[1]))
    def per_file_roles(root):
        """Size roles within one figure: largest size used by a heading-like text -> title; smallest of >= 3 sizes -> annotation; rest -> label."""
        szs = sorted({num(get_prop(e, "font-size")) for e in root.iter() if num(get_prop(e, "font-size"))}, reverse=True)
        css_sz = [num(x) for x in re.findall(r"font-size\s*:\s*([\d.]+)", " ".join((st.text or "") for st in root.iter("{%s}style" % SVG)))]
        szs = sorted(set(szs) | {x for x in css_sz if x}, reverse=True)
        m = {}
        for i, sz in enumerate(szs):
            if i == 0 and "title" in sizes and len(szs) > 1:
                m[sz] = "title"
            elif len(szs) >= 3 and sz == szs[-1] and "annotation" in sizes:
                m[sz] = "annotation"
            else:
                m[sz] = "label" if "label" in sizes else (roles[0] if roles else None)
        return m
    cfg["size_role_mapping"] = {}
    for p in a.svgs:
        tree = ET.parse(p)
        root = tree.getroot()
        name = os.path.basename(p)
        fch = []
        if sizes:
            role_of_size = per_file_roles(root)
            cfg["size_role_mapping"][name] = {str(k): v for k, v in role_of_size.items()}
            for st in root.iter("{%s}style" % SVG):
                def rs(m):
                    v = float(m.group(1))
                    r = role_of_size.get(v)
                    return "font-size:%g%s" % (sizes[r], m.group(2)) if r else m.group(0)
                st.text = re.sub(r"font-size\s*:\s*([\d.]+)(px|pt)?", rs, st.text or "")
        # CSS colour rewriting
        for st in root.iter("{%s}style" % SVG):
            def rep(m):
                new, why = map_color(m.group(0))
                if why and new != m.group(0):
                    fch.append({"what": "css colour", "old": m.group(0), "new": new, "why": why})
                return new or m.group(0)
            st.text = COLOR_RX.sub(rep, st.text or "")
            if font:
                st.text = re.sub(r"font-family\s*:\s*[^;}]+", "font-family:%s" % font, st.text)
        for e in list(root.iter()):
            t = tag(e)
            for k in ("fill", "stroke", "stop-color"):
                v = get_prop(e, k)
                if v and norm_color(v):
                    new, why = map_color(v)
                    if new and norm_color(new) != norm_color(v):
                        set_prop(e, k, new)
                        fch.append({"what": k, "element": e.get("id") or t, "old": v, "new": new, "why": why})
                        cfg["color_decisions"][norm_color(v)] = {"new": new, "why": why}
                    elif why and why.startswith("kept"):
                        cfg["color_decisions"][norm_color(v)] = {"new": norm_color(v), "why": why}
            if t in ("text", "tspan", "g", "svg") and font and (get_prop(e, "font-family") or t == "text"):
                old = get_prop(e, "font-family")
                if old != font:
                    set_prop(e, "font-family", font)
                    if t == "text" or old:
                        fch.append({"what": "font-family", "element": e.get("id") or t, "old": old, "new": font})
            fs = num(get_prop(e, "font-size"))
            if fs and fs in role_of_size:
                target = sizes[role_of_size[fs]]
                if abs(target - fs) > 1e-6:
                    unit = re.sub(r"[-\d.\s]", "", str(get_prop(e, "font-size"))) or ""
                    set_prop(e, "font-size", ("%g%s" % (target, unit)))
                    fch.append({"what": "font-size", "element": e.get("id") or t, "old": fs, "new": target, "role": role_of_size[fs]})
            sw = num(get_prop(e, "stroke-width"))
            if sw is not None and strokes:
                role = "connector" if t in ("line", "polyline") or (t == "path" and get_prop(e, "fill") in (None, "none")) else "outline"
                target = strokes.get(role) or strokes.get("default") or (list(strokes.values())[0] if strokes else None)
                if target and abs(target - sw) > 1e-6:
                    set_prop(e, "stroke-width", "%g" % target)
                    fch.append({"what": "stroke-width", "element": e.get("id") or t, "old": sw, "new": target, "role": role})
            if t in ("text", "tspan") and terms:
                for node in [e]:
                    if node.text:
                        for v, c in sorted(terms, key=lambda x: -len(x[0])):
                            if v != c and re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(v), node.text):
                                newt = re.sub(r"(?<![\w-])%s(?![\w-])" % re.escape(v), c, node.text)
                                fch.append({"what": "term", "element": e.get("id") or t, "old": node.text, "new": newt, "rule": "%s -> %s" % (v, c)})
                                node.text = newt
        # asset substitution
        used = {}
        if assets:
            parent = {c: pp for pp in root.iter() for c in pp}
            for e in list(root.iter()):
                if tag(e) not in ("g", "rect", "image", "use", "circle", "ellipse"):
                    continue
                keys = " ".join(object_key(e)).lower()
                if not keys:
                    continue
                hit = None
                for obj, spec in assets.items():
                    if any(al and re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(al.lower().replace("_", " ")), keys.replace("_", " ").replace("-", " ")) for al in spec["aliases"]):
                        hit = obj
                        break
                if not hit or e not in parent:
                    continue
                box = bbox_of(e)
                if not box:
                    fch.append({"what": "asset", "object": hit, "element": e.get("id"), "status": "skipped: element box unknown"})
                    continue
                ar, (vx, vy, vw, vh) = load_asset(assets[hit]["file"])
                sc = min(box[2] / vw, box[3] / vh)
                ox = box[0] + (box[2] - vw * sc) / 2 - vx * sc
                oy = box[1] + (box[3] - vh * sc) / 2 - vy * sc
                g = ET.Element("{%s}g" % SVG, {"id": (e.get("id") or hit) + "", "data-asset": hit, "data-asset-file": os.path.basename(assets[hit]["file"]),
                                                "transform": "translate(%.3f %.3f) scale(%.5f)" % (ox, oy, sc)})
                for ch in list(ar):
                    if tag(ch) not in ("title", "metadata"):
                        g.append(copy.deepcopy(ch))
                pp = parent[e]
                idx = list(pp).index(e)
                pp.remove(e)
                pp.insert(idx, g)
                used[hit] = used.get(hit, 0) + 1
                fch.append({"what": "asset", "object": hit, "element": e.get("id"), "box": box, "file": os.path.basename(assets[hit]["file"])})
            for obj, n in used.items():
                mc = assets[obj].get("max_count")
                if mc and n > int(mc):
                    fch.append({"what": "asset", "object": obj, "status": "WARNING used %d times > allowed %s" % (n, mc)})
        out = os.path.join(a.outdir, name)
        tree.write(out, encoding="utf-8", xml_declaration=True)
        cfg["files"].append({"source": p, "output": out, "assets_used": used, "n_changes": len(fch)})
        changes.append({"file": name, "changes": fch})
        print("%s: %d changes (assets %s)" % (name, len(fch), used))
    cfg["how_to_reuse"] = "python3 svgseries.py unify --style <style.json> --assets <assets_map.json> --terms <terms.csv> --outdir <dir> <new.svg>  (or --config series_config.json to apply the same decisions)"
    json.dump(cfg, open(os.path.join(a.outdir, "series_config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(changes, open(os.path.join(a.outdir, "changes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("palette:", pal, "| font:", font, "| sizes:", sizes, "| size roles:", cfg["size_role_mapping"], "| strokes:", strokes)
    kept = {k: v for k, v in cfg["color_decisions"].items() if v["why"] and v["why"].startswith("kept")}
    if kept:
        print("colours kept (not near any palette colour; decide via color_map in style or --snap):", kept)


# ------------------------------------------------------------------ check
def cmd_check(a):
    cfg = json.load(open(a.config, encoding="utf-8"))
    pal = set((cfg.get("palette") or {}).values()) | set((cfg.get("explicit_color_map") or {}).values()) | {"#ffffff", "#000000"}
    infos = [inspect_svg(p) for p in a.svgs]
    res = {"files": [i["file"] for i in infos], "checks": []}

    def add(name, ok, detail=None):
        res["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    fonts = set()
    for i in infos:
        fonts |= set(i["fonts"])
    add("one font family across the series", len(fonts) <= 1 or (cfg.get("font_family") and fonts == {cfg["font_family"]}), sorted(fonts))
    if cfg.get("palette"):
        off = {}
        for i in infos:
            for c in list(i["fills"]) + list(i["strokes"]):
                if c and c not in pal:
                    off.setdefault(os.path.basename(i["file"]), set()).add(c)
        add("all colours from the palette (plus black/white)", not off, {k: sorted(v) for k, v in off.items()})
    sizes = set()
    for i in infos:
        sizes |= {num(s) for s in i["font_sizes"]}
    allowed = set((cfg.get("font_sizes") or {}).values())
    add("font sizes on the style ladder", not allowed or sizes <= allowed, {"used": sorted(x for x in sizes if x), "ladder": sorted(allowed)})
    sws = set()
    for i in infos:
        sws |= {num(s) for s in i["stroke_widths"]}
    allowed_sw = set((cfg.get("stroke_widths") or {}).values())
    add("stroke widths from the style", not allowed_sw or sws <= allowed_sw, {"used": sorted(x for x in sws if x is not None), "style": sorted(allowed_sw)})
    if cfg.get("assets"):
        used = {}
        for f in cfg.get("files", []):
            for k, v in (f.get("assets_used") or {}).items():
                used[k] = used.get(k, 0) + v
        add("every mapped asset used at least once in the series", all(k in used for k in cfg["assets"]), {"used": used, "mapped": list(cfg["assets"])})
    if a.orig:
        terms = [(t["variant"], t["canonical"]) for t in cfg.get("terms", [])]
        miss = []
        for o, n in zip(a.orig, a.svgs):
            ot = [t["text"] for t in inspect_svg(o)["texts"] if t["text"]]
            nt = " ".join(t["text"] for t in inspect_svg(n)["texts"])
            for t in ot:
                exp = t
                for v, c in sorted(terms, key=lambda x: -len(x[0])):
                    exp = re.sub(r"(?<![\w-])%s(?![\w-])" % re.escape(v), c, exp)
                if exp not in nt:
                    miss.append({"file": os.path.basename(n), "expected": exp})
        add("all original texts/values preserved (after term normalisation)", not miss, miss[:20])
        cnt = []
        for o, n in zip(a.orig, a.svgs):
            io_, in_ = inspect_svg(o), inspect_svg(n)
            for k in ("text", "line", "polyline", "path"):
                if io_["elements"].get(k, 0) and in_["elements"].get(k, 0) < io_["elements"].get(k, 0) and k == "text":
                    cnt.append({"file": os.path.basename(n), "element": k, "before": io_["elements"].get(k), "after": in_["elements"].get(k)})
        add("no text element lost", not cnt, cnt)
    if a.orig:
        GEO = ("x", "y", "width", "height", "cx", "cy", "r", "rx", "ry", "x1", "y1", "x2", "y2", "d", "points", "transform")

        def geo_sigs(root, skip_asset_groups):
            out = []
            def walk(e, inside_asset):
                ia = inside_asset or (skip_asset_groups and e.get("data-asset") is not None)
                if not ia and tag(e) in ("rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text", "image", "use"):
                    out.append((tag(e), e.get("id")) + tuple(e.get(k) for k in GEO))
                for ch in e:
                    walk(ch, ia)
            walk(root, False)
            return out
        changed = []
        cfgf = {f["output"]: f for f in cfg.get("files", [])}
        for o, n in zip(a.orig, a.svgs):
            ro, rn = ET.parse(o).getroot(), ET.parse(n).getroot()
            replaced_ids = {g.get("id") for g in rn.iter() if g.get("data-asset") is not None}
            so = [x for x in geo_sigs(ro, False) if not (x[1] and x[1] in replaced_ids)]
            sn = geo_sigs(rn, True)
            # elements that lived inside a replaced object group are expected to go
            inner = set()
            for e in ro.iter():
                if e.get("id") in replaced_ids:
                    inner |= {id(x) for x in e.iter()}
            so = [x for x, el in zip(geo_sigs(ro, False), [el for el in ro.iter() if tag(el) in ("rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text", "image", "use")])
                  if not (x[1] and x[1] in replaced_ids) and id(el) not in inner]
            from collections import Counter
            diff = Counter(so) - Counter(sn)
            if diff:
                changed.append({"file": os.path.basename(n), "missing_or_moved": [list(k) for k in list(diff)[:8]]})
        add("geometry of every non-asset element unchanged (positions, sizes, paths, transforms)", not changed, changed)
        n_assets = sum(sum((f.get("assets_used") or {}).values()) for f in cfg.get("files", []))
        res["assets_replaced_total"] = n_assets
    res["all_pass"] = all(c["pass"] for c in res["checks"])
    if a.out:
        json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("consistency all_pass=%s" % res["all_pass"])
    for c in res["checks"]:
        print("  [%s] %s %s" % ("ok" if c["pass"] else "FAIL", c["check"], "" if c["pass"] else json.dumps(c["detail"], ensure_ascii=False)[:300]))


def cmd_prompts(a):
    """Style-locked prompts for an image-generation model, derived only from the confirmed series_config.
    Use them only to draw a missing/replacement ICON asset; never to redraw data, text or a whole figure."""
    cfg = json.load(open(a.config, encoding="utf-8"))
    pal = cfg.get("palette") or {}
    sw = cfg.get("stroke_widths") or {}
    fam = cfg.get("font_family") or "sans-serif"
    roles = [r.strip() for r in (a.objects or "").split(",") if r.strip()] or [k for k in (cfg.get("assets") or {})] or list(pal)
    lock = ("flat vector scientific icon, plain white or transparent background, no text, no shadows, no gradients, no 3D, "
            "outline stroke %s px, palette limited to %s, consistent with the existing series (font for any later labels: %s)"
            % (sw.get("outline") or next(iter(sw.values()), 1.5), ", ".join("%s=%s" % (k, v) for k, v in pal.items()), fam))
    items = []
    for r in roles:
        colour = pal.get(r) or pal.get("sample") or next(iter(pal.values()), "#000000")
        items.append({"object": r, "fill_colour": colour,
                      "prompt": "Draw a single %s as a %s. Main fill %s; outline %s." % (r.replace("_", " "), lock, colour, pal.get("connector", "#4d4d4d")),
                      "negative_prompt": "text, numbers, axes, data marks, photo realism, extra objects, background scenery",
                      "size_px": [256, 256], "use": "icon asset only; place with svgseries unify via the asset map; scientific content stays from the original SVG"})
    out = {"tool": "svgseries prompts", "config": a.config, "style_lock": lock, "items": items,
           "verification_after_generation": ["image opens and has the requested size", "dominant colours within the palette (dE<10) - otherwise reject",
                                             "no text/digits in the image", "asset placed only where the asset map says; consistency check re-run"],
           "fallback": "no image-generation tool in this environment -> keep the deterministic SVG path (approved asset SVGs) and record image_model_use.status = not_available"}
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("prompts: %d style-locked prompt(s) written to %s" % (len(items), a.out))


def cmd_stylegain(a):
    """Fair before/after comparison: the same style metrics, computed with the same series_config, on the original
    figures and on the unified figures. Machine evidence for result.json (copy, never retype)."""
    cfg = json.load(open(a.config, encoding="utf-8"))
    pal = set((cfg.get("palette") or {}).values()) | set((cfg.get("explicit_color_map") or {}).values()) | {"#ffffff", "#000000"}
    ladder = set((cfg.get("font_sizes") or {}).values())
    sw_ok = set((cfg.get("stroke_widths") or {}).values())
    fam = cfg.get("font_family")
    cfgf = {os.path.basename(f.get("output", "")): f for f in cfg.get("files", [])}

    def metrics(path, after):
        i = inspect_svg(path)
        cols = {c for c in list(i["fills"]) + list(i["strokes"]) if c}
        sizes = {num(x) for x in i["font_sizes"]} - {None}
        sws = {num(x) for x in i["stroke_widths"]} - {None}
        m = {"file": os.path.basename(path), "font_families": sorted(i["fonts"]),
             "fonts_not_series_font": sorted(f for f in i["fonts"] if fam and f != fam),
             "distinct_colours": len(cols), "off_palette_colours": sorted(c for c in cols if pal and c not in pal),
             "font_sizes_off_ladder": sorted(x for x in sizes if ladder and x not in ladder),
             "stroke_widths_off_style": sorted(x for x in sws if sw_ok and x not in sw_ok),
             "texts": len([t for t in i["texts"] if t["text"]])}
        if after:
            f = cfgf.get(os.path.basename(path), {})
            m["assets_used"] = f.get("assets_used") or {}
        m["deviations"] = len(m["fonts_not_series_font"]) + len(m["off_palette_colours"]) + len(m["font_sizes_off_ladder"]) + len(m["stroke_widths_off_style"])
        return m
    rows = []
    for o, n in zip(a.orig, a.svgs):
        rows.append({"before": metrics(o, False), "after": metrics(n, True)})
    fam_b = sorted({f for r in rows for f in r["before"]["font_families"]})
    fam_a = sorted({f for r in rows for f in r["after"]["font_families"]})
    rep = {"tool": "svgseries stylegain", "config": a.config,
           "comparison": "identical style metrics (same series_config: palette, font family, size ladder, stroke widths) on the original "
                         "figures and on the unified figures; in-run self comparison, not the platform base agent.",
           "series_font_families": {"before": fam_b, "after": fam_a},
           "figures": rows,
           "summary": {"deviations_before": sum(r["before"]["deviations"] for r in rows),
                       "deviations_after": sum(r["after"]["deviations"] for r in rows),
                       "texts_before": sum(r["before"]["texts"] for r in rows), "texts_after": sum(r["after"]["texts"] for r in rows),
                       "assets_placed_after": sum(sum(r["after"].get("assets_used", {}).values()) for r in rows)}}
    json.dump(rep, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    md = ["# Series style: originals vs unified (same metrics, same config)", "", rep["comparison"], "",
          "| figure | deviations before | deviations after | off-palette colours before -> after | off-ladder sizes before -> after | texts before -> after |",
          "|---|---|---|---|---|---|"]
    for r in rows:
        b, f = r["before"], r["after"]
        md.append("| %s | %d | %d | %d -> %d | %d -> %d | %d -> %d |" % (f["file"], b["deviations"], f["deviations"], len(b["off_palette_colours"]),
                  len(f["off_palette_colours"]), len(b["font_sizes_off_ladder"]), len(f["font_sizes_off_ladder"]), b["texts"], f["texts"]))
    md.append("")
    md.append("Font families across the series: %s -> %s" % (fam_b, fam_a))
    open(os.path.splitext(a.out)[0] + ".md", "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("stylegain: deviations %d -> %d; font families %s -> %s; texts %d -> %d; written %s" % (
        rep["summary"]["deviations_before"], rep["summary"]["deviations_after"], fam_b, fam_a,
        rep["summary"]["texts_before"], rep["summary"]["texts_after"], a.out))


# ------------------------------------------------------------------ render
def cmd_render(a):
    os.makedirs(a.outdir, exist_ok=True)
    tool = None
    try:
        import cairosvg  # noqa
        tool = "cairosvg"
    except Exception:
        for t in ("rsvg-convert", "inkscape", "soffice", "libreoffice"):
            if shutil.which(t):
                tool = t
                break
    rec = {"renderer": tool, "files": []}
    for p in a.svgs:
        out = os.path.join(a.outdir, os.path.splitext(os.path.basename(p))[0] + ".png")
        try:
            if tool == "cairosvg":
                import cairosvg
                cairosvg.svg2png(url=p, write_to=out, dpi=a.dpi, scale=a.dpi / 96)
            elif tool == "rsvg-convert":
                subprocess.run(["rsvg-convert", "-d", str(a.dpi), "-p", str(a.dpi), "-z", str(a.dpi / 96), "-o", out, p], check=True, timeout=120)
            elif tool == "inkscape":
                subprocess.run(["inkscape", p, "--export-type=png", "--export-dpi=%d" % a.dpi, "--export-filename=" + out], check=True, timeout=180, capture_output=True)
            elif tool in ("soffice", "libreoffice"):
                import tempfile
                prof = tempfile.mkdtemp()
                subprocess.run([shutil.which(tool), "-env:UserInstallation=file://" + prof, "--headless", "--convert-to", "png", "--outdir", a.outdir, p], check=True, timeout=180, capture_output=True,
                               env=dict(os.environ, HOME=prof))
                shutil.rmtree(prof, ignore_errors=True)
            else:
                raise RuntimeError("no SVG renderer available (cairosvg, rsvg-convert, inkscape, LibreOffice)")
            rec["files"].append({"svg": p, "png": out, "ok": os.path.exists(out)})
        except Exception as e:
            rec["files"].append({"svg": p, "png": None, "ok": False, "error": str(e)[:300]})
    json.dump(rec, open(os.path.join(a.outdir, "render.json"), "w"), indent=1)
    print(json.dumps(rec, ensure_ascii=False)[:800])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("inspect"); p.add_argument("svgs", nargs="+"); p.add_argument("--out")
    p = sp.add_parser("unify"); p.add_argument("svgs", nargs="+"); p.add_argument("--style", required=True); p.add_argument("--assets"); p.add_argument("--terms")
    p.add_argument("--outdir", required=True); p.add_argument("--font"); p.add_argument("--snap", type=float, default=35.0, help="max CIE dE to snap a colour to the palette")
    p.add_argument("--keep-bw", action="store_true", default=True)
    p = sp.add_parser("check"); p.add_argument("svgs", nargs="+"); p.add_argument("--config", required=True); p.add_argument("--orig", nargs="*"); p.add_argument("--out")
    p = sp.add_parser("prompts"); p.add_argument("--config", required=True); p.add_argument("--objects", help="comma list of objects/roles; default: mapped assets or palette roles"); p.add_argument("--out", required=True)
    p = sp.add_parser("stylegain"); p.add_argument("svgs", nargs="+"); p.add_argument("--orig", nargs="+", required=True); p.add_argument("--config", required=True); p.add_argument("--out", required=True)
    p = sp.add_parser("render"); p.add_argument("svgs", nargs="+"); p.add_argument("--outdir", required=True); p.add_argument("--dpi", type=int, default=150)
    a = ap.parse_args()
    if not a.cmd:
        ap.print_help()
        return
    try:
        globals()["cmd_" + a.cmd](a)
    except Exception as e:
        import traceback
        print("ERROR %s: %s" % (type(e).__name__, e))
        traceback.print_exc(limit=3)


if __name__ == "__main__":
    main()
