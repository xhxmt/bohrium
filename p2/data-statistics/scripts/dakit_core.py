#!/usr/bin/env python3
"""dakit_core: table IO, type parsing and pure-Python statistics.

Standard library only. numpy / scipy are used opportunistically by callers when
present; every function here works without them so the kit runs in a bare
Python 3.8+ sandbox. Imported by dakit.py; not meant to be run directly.
"""
import csv, hashlib, io, json, math, os, random, re, sqlite3, statistics, zipfile
from xml.etree import ElementTree as ET

# --------------------------------------------------------------------------- IO
ENCODINGS = ["utf-8-sig", "utf-8", "gb18030", "big5", "shift_jis", "cp1252", "latin-1"]
MOJIBAKE = re.compile("(Ã.|Â.|â€|ï¿½|�|锟斤拷|Ð.|Ã)")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _decode_penalty(txt):
    pen = 0.0
    n = len(txt) or 1
    for k, ch in enumerate(txt):
        o = ord(ch)
        if 0xFF61 <= o <= 0xFF9F or 0xE000 <= o <= 0xF8FF or ch == "\ufffd":
            pen += 3  # halfwidth katakana / private use / replacement
        elif o < 32 and ch not in "\r\n\t":
            pen += 3
        elif 0x3400 <= o <= 0x9FFF:
            prev = txt[k - 1] if k else " "
            nxt = txt[k + 1] if k + 1 < len(txt) else " "
            if not ("\u3400" <= prev <= "\u9fff") and not ("\u3400" <= nxt <= "\u9fff"):
                pen += 2  # isolated CJK char between ASCII = typical mis-decode of a single high byte
            else:
                pen -= 0.5  # CJK runs are real Chinese text
        elif 0xC0 <= o <= 0xFF or 0x80 <= o <= 0xBF and ch not in "µ±°²³×·":
            prev = txt[k - 1] if k else " "
            nxt = txt[k + 1] if k + 1 < len(txt) else " "
            if ord(prev) >= 0x80 or ord(nxt) >= 0x80:
                pen += 1.5  # runs of accented/high Latin-1 chars = GBK/UTF-8 bytes read as cp1252
        elif ch in "µ±°²³×·μ":
            pen -= 0.5
    return pen / n * 1000


def decode_bytes(raw):
    """Return (text, encoding, notes). UTF-8 first; otherwise score candidate legacy encodings."""
    notes = []
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16", notes
    for enc in ("utf-8-sig", "utf-8"):
        try:
            txt = raw.decode(enc)
            bad = MOJIBAKE.findall(txt)
            if bad:
                notes.append("valid UTF-8 but contains mojibake-like sequences x%d (e.g. %r): text was double-encoded upstream; consider fix_mojibake" % (len(bad), bad[0]))
            return txt, enc, notes
        except UnicodeDecodeError:
            continue
    scored = []
    for enc in ("gb18030", "cp1252", "big5", "shift_jis", "latin-1"):
        try:
            txt = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        scored.append((_decode_penalty(txt), enc, txt))
    scored.sort(key=lambda x: x[0])
    pen, enc, txt = scored[0]
    notes.append("not valid UTF-8; decoded as %s (candidate penalties: %s)" % (enc, ", ".join("%s=%.1f" % (e, p_) for p_, e, _ in scored)))
    bad = MOJIBAKE.findall(txt)
    if bad:
        notes.append("possible mojibake x%d (e.g. %r)" % (len(bad), bad[0]))
    return txt, enc, notes


def sniff_delimiter(sample):
    lines = [l for l in sample.splitlines()[:30] if l.strip()]
    best, score = ",", -1
    for d in [",", "\t", ";", "|"]:
        counts = [len(next(csv.reader([l], delimiter=d))) for l in lines]
        if not counts:
            continue
        mode = max(set(counts), key=counts.count)
        s = (counts.count(mode) / len(counts)) * (mode if mode > 1 else 0)
        if s > score:
            best, score = d, s
    return best


def _xlsx_rows(path, sheet=None):
    z = zipfile.ZipFile(path)
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    sheets = [s.get("name") for s in wb.find("m:sheets", ns)]
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rid_target = {r.get("Id"): r.get("Target") for r in rels}
    sh_el = list(wb.find("m:sheets", ns))
    idx = 0
    if sheet is not None:
        idx = sheets.index(sheet) if sheet in sheets else int(sheet)
    rid = sh_el[idx].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
    target = rid_target.get(rid, "worksheets/sheet%d.xml" % (idx + 1)).lstrip("/")
    if not target.startswith("xl/"):
        target = "xl/" + target
    root = ET.fromstring(z.read(target))
    rows = []
    for r in root.iter("{%s}row" % ns["m"]):
        vals = {}
        for c in r.findall("m:c", ns):
            ref = c.get("r", "")
            col = 0
            for ch in re.match(r"[A-Z]+", ref).group(0) if ref else "A":
                col = col * 26 + ord(ch) - 64
            t = c.get("t")
            v = c.find("m:v", ns)
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
            else:
                val = v.text if v is not None else ""
            vals[col - 1] = val
        if vals:
            row = [""] * (max(vals) + 1)
            for k, v in vals.items():
                row[k] = v
            rows.append(row)
    return rows, sheets


def parse_src(src):
    """'file.csv' | 'db.sqlite::table' | 'db.sqlite::SELECT ...' | 'book.xlsx::Sheet'"""
    if "::" in src:
        p, q = src.split("::", 1)
        return p, q
    return src, None


UCI_CATALOGUE = {
    ("iris", 5): ["sepal_length_cm", "sepal_width_cm", "petal_length_cm", "petal_width_cm", "class"],
    ("bezdekiris", 5): ["sepal_length_cm", "sepal_width_cm", "petal_length_cm", "petal_width_cm", "class"],
    ("wine", 14): ["class", "alcohol", "malic_acid", "ash", "alcalinity_of_ash", "magnesium", "total_phenols", "flavanoids",
                   "nonflavanoid_phenols", "proanthocyanins", "color_intensity", "hue", "od280_od315", "proline"],
    ("concrete_data", 9): ["cement_kg_m3", "blast_furnace_slag_kg_m3", "fly_ash_kg_m3", "water_kg_m3", "superplasticizer_kg_m3",
                           "coarse_aggregate_kg_m3", "fine_aggregate_kg_m3", "age_day", "compressive_strength_mpa"],
}


def _uci_names(path, ncol):
    stem = re.sub(r"[^a-z_]", "", os.path.splitext(os.path.basename(path))[0].lower())
    return list(UCI_CATALOGUE.get((stem, ncol)) or []) or None


def _merge_split_header(header, rows):
    """Unquoted header cells like 'strength(MPa, megapascals)' split into two fields. Merge while parentheses are open,
    only if that makes the header width equal the dominant data-row width."""
    widths = {}
    for r in rows[:200]:
        widths[len(r)] = widths.get(len(r), 0) + 1
    if not widths:
        return None
    w = max(widths, key=widths.get)
    if len(header) <= w:
        return None
    out, buf = [], None
    for c in header:
        buf = c if buf is None else buf + "," + c
        if buf.count("(") <= buf.count(")") and buf.count("[") <= buf.count("]"):
            out.append(buf)
            buf = None
    if buf is not None:
        out.append(buf)
    return out if len(out) == w else None


AUX_TABLE_RE = re.compile(r"(?i)^(notes?|readme|meta(data)?|info|about|log|changelog|dictionary|data_dictionary|codebook|schema|sqlite_.*|provenance|source)$")


def pick_sqlite_table(con, meta=None):
    """Default table when none is named: skip auxiliary tables (notes/readme/metadata/...), then most rows, then most columns."""
    names = [r[0] for r in con.execute("select name from sqlite_master where type in ('table','view') and name not like 'sqlite_%' order by name")]
    cands = []
    for n in names:
        try:
            nrow = con.execute('select count(*) from "%s"' % n.replace('"', '""')).fetchone()[0]
            ncol = len(con.execute('select * from "%s" limit 0' % n.replace('"', '""')).description)
        except sqlite3.Error:
            continue
        cands.append({"table": n, "rows": nrow, "cols": ncol, "auxiliary": bool(AUX_TABLE_RE.match(n))})
    if not cands:
        raise ValueError("SQLite file has no tables")
    best = sorted(cands, key=lambda c: (c["auxiliary"], -c["rows"], -c["cols"], c["table"]))[0]
    if meta is not None:
        meta["table_choice"] = {"chosen": best["table"], "rule": "no table named: skipped auxiliary tables, then most rows/columns; name one with db.sqlite::table to override",
                                "candidates": cands}
    return best["table"]


def read_table(src, sheet=None):
    """Return dict(columns, rows(list of list of str), meta). Values stay raw strings."""
    path, sub = parse_src(src)
    ext = os.path.splitext(path)[1].lower()
    meta = {"source": src, "path": path}
    if ext in (".sqlite", ".db", ".sqlite3") or _is_sqlite(path):
        con = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(path), uri=True)
        q = sub
        if q is None:
            q = pick_sqlite_table(con, meta)
        if not re.match(r"(?is)^\s*(select|with)\b", q):
            meta["table"] = q
            q = 'SELECT * FROM "%s"' % q.replace('"', '""')
        cur = con.execute(q)
        cols = [d[0] for d in cur.description]
        rows = [["" if v is None else (repr(v) if isinstance(v, float) and v != v else str(v)) for v in r] for r in cur.fetchall()]
        nulls = None
        meta.update(query=q, kind="sqlite")
        con.close()
        return {"columns": cols, "rows": rows, "meta": meta}
    if ext == ".xlsx":
        rows, sheets = _xlsx_rows(path, sub or sheet)
        meta.update(kind="xlsx", sheets=sheets)
        return {"columns": [c.strip() for c in rows[0]], "rows": [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]], "meta": meta}
    raw = open(path, "rb").read()
    if ext == ".json":
        txt, enc, notes = decode_bytes(raw)
        data = json.loads(txt)
        if isinstance(data, dict):
            for k in ("data", "rows", "records", "table", "items"):
                if k in data and isinstance(data[k], list):
                    if "columns" in data and data[k] and isinstance(data[k][0], list):
                        return {"columns": data["columns"], "rows": [[_s(v) for v in r] for r in data[k]], "meta": meta}
                    data = data[k]
                    break
        if isinstance(data, list) and data and isinstance(data[0], dict):
            cols = []
            for d in data:
                for k in d:
                    if k not in cols:
                        cols.append(k)
            return {"columns": cols, "rows": [[_s(d.get(c)) for c in cols] for d in data], "meta": dict(meta, kind="json")}
        raise ValueError("JSON is not a list of records")
    txt, enc, notes = decode_bytes(raw)
    delim = "\t" if ext in (".tsv", ".tab") else sniff_delimiter(txt[:20000])
    rdr = list(csv.reader(io.StringIO(txt), delimiter=delim))
    rdr = [r for r in rdr if any(x.strip() for x in r)]
    # skip leading comment lines
    skipped = []
    while rdr and (rdr[0][0].startswith("#") and len(rdr[0]) <= 1):
        skipped.append(delim.join(rdr.pop(0)))
    if len(rdr) > 2:
        merged = _merge_split_header(rdr[0], rdr[1:])
        if merged is not None:
            meta["header_repaired"] = "header had %d fields but data rows have %d: merged fields split inside parentheses (unquoted commas)" % (len(rdr[0]), len(merged))
            rdr[0] = merged
    cols = [c.strip() for c in rdr[0]] if rdr else []
    n_num = sum(1 for c in cols if classify_raw(c)[0] == "number")
    # strict rule: every header cell numeric/empty. The looser "mostly numeric" rule is used only for files the UCI
    # catalogue knows (iris/wine/concrete with the right width): numeric headers such as years or doses stay headers.
    headerless = bool(cols) and (all(classify_raw(c)[0] in ("number", "missing") for c in cols) or
                                 (n_num * 2 >= len(cols) and bool(_uci_names(path, len(cols)))))
    if headerless:
        named = _uci_names(path, len(rdr[0]))
        cols = named or ["col_%d" % (i + 1) for i in range(len(rdr[0]))]
        rdr = [cols] + rdr
        meta["headerless"] = ("first row is data (numeric cells), so it is kept as a data row; " +
                              ("columns named from the UCI catalogue for %s (verify against the case dictionary/.names file)" % os.path.basename(path)
                               if named else "columns named col_1..col_n (map names from the data dictionary/.names file)"))
    rows = []
    ragged = 0
    for r in rdr[1:]:
        if len(r) != len(cols):
            ragged += 1
            r = (r + [""] * len(cols))[: len(cols)] if len(r) < len(cols) else r[: len(cols)] + ["|".join(r[len(cols):])] * 0
        rows.append(r)
    meta.update(kind="delimited", encoding=enc, delimiter=delim, encoding_notes=notes, ragged_rows=ragged, comment_lines=skipped)
    return {"columns": cols, "rows": rows, "meta": meta}


def _s(v):
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _is_sqlite(path):
    try:
        with open(path, "rb") as f:
            return f.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def write_csv(path, columns, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])


# ------------------------------------------------------------------ parsing
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "--", "—", ".", "?", "missing", "#n/a", "nil"}
SENTINELS = {"-999", "-9999", "-99", "-999.0", "-9999.0", "-99.0", "9999", "99999", "-1e30"}
ND_TOKENS = {"nd", "n.d.", "n.d", "not detected", "未检出", "未检测到", "bdl", "<dl", "<lod", "<loq", "below lod", "低于检出限"}
NM_TOKENS = {"nm", "n.m.", "not measured", "未检测", "未测"}
NUM_RE = re.compile(r"^\s*([<>≤≥]=?|~|≈)?\s*([+-]?(?:\d{1,3}(?:[ ,]\d{3})+|\d+)?(?:[.,]\d+)?(?:[eE][+-]?\d+)?)\s*([^\d\s].*)?$")


def classify_raw(s):
    """Classify a raw cell. Returns (kind, value, qualifier, unit_text).
    kind in number|missing|sentinel|not_detected|not_measured|censored|text"""
    t = s.strip() if isinstance(s, str) else str(s)
    low = t.lower()
    if low in MISSING_TOKENS:
        return "missing", None, None, None
    if low in SENTINELS:
        return "sentinel", float(low), None, None
    if low in ND_TOKENS:
        return "not_detected", None, None, None
    if low in NM_TOKENS:
        return "not_measured", None, None, None
    if re.match(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}", t) or re.match(r"^\d{1,2}:\d{2}", t):
        return "text", None, None, None  # date / time, not a number
    m = NUM_RE.match(t)
    if m and m.group(2) and re.search(r"\d", m.group(2)):
        num = m.group(2).replace(" ", "")
        if num.count(",") == 1 and "." not in num and re.search(r",\d{1,2}$", num) or (num.count(",") == 1 and re.search(r",\d{4,}$", num)):
            num = num.replace(",", ".")  # decimal comma
        else:
            num = num.replace(",", "")
        try:
            v = float(num)
        except ValueError:
            return "text", None, None, None
        q = m.group(1)
        unit = (m.group(3) or "").strip() or None
        if q in ("<", "≤", "<=", ">", "≥", ">="):
            return "censored", v, q, unit
        return "number", v, q, unit
    return "text", None, None, None


MEAN_SD_RE = re.compile(r"^\s*([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)\s*(?:±|\+/-|\+-|\u00b1)\s*(\d*\.?\d+(?:[eE][+-]?\d+)?)\s*([^\d\s].*)?$")
MEAN_PAREN_RE = re.compile(r"^\s*([+-]?\d*\.?\d+)\s*\(\s*(\d*\.?\d+)\s*\)\s*$")


def split_mean_spread(s):
    """'12.3 ± 1.2' / '12.3+/-1.2' / '12.3 (1.2)' -> (12.3, 1.2, unit) else None."""
    t = re.sub(r"(?<=\d),(?=\d{1,3}(?!\d))", ".", (s or "").strip())  # decimal comma (55,1 -> 55.1)
    m = MEAN_SD_RE.match(t) or MEAN_PAREN_RE.match(t)
    if not m:
        return None
    unit = m.group(3).strip() if m.re is MEAN_SD_RE and m.group(3) else None
    return float(m.group(1)), float(m.group(2)), unit


def fix_mojibake(s):
    """Repair UTF-8 text that was decoded as cp1252/latin-1 (e.g. 'Î¼g' -> 'μg'). Returns (text, changed)."""
    if not s or not MOJIBAKE.search(s) and not re.search("[ÃÂÎÏâ][\x80-\xbf\u0080-\u203a]", s):
        return s, False
    for enc in ("cp1252", "latin-1"):
        try:
            t = s.encode(enc).decode("utf-8")
            if t != s:
                return t, True
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return s, False


def to_float(s):
    k, v, q, u = classify_raw(s)
    return v if k == "number" else None


def column_values(tab, col):
    i = tab["columns"].index(col)
    return [r[i] for r in tab["rows"]]


def numeric(vals):
    out = []
    for v in vals:
        f = to_float(v)
        if f is not None and not math.isnan(f) and not math.isinf(f):
            out.append(f)
    return out


def infer_type(vals):
    kinds = {}
    for v in vals:
        k = classify_raw(v)[0]
        kinds[k] = kinds.get(k, 0) + 1
    n = len(vals) or 1
    nonmiss = n - kinds.get("missing", 0)
    if nonmiss == 0:
        return "empty", kinds
    if kinds.get("number", 0) + kinds.get("censored", 0) + kinds.get("sentinel", 0) >= 0.8 * nonmiss:
        nums = numeric(vals)
        if nums and all(abs(x - round(x)) < 1e-12 for x in nums):
            return "integer", kinds
        return "numeric", kinds
    dates = sum(1 for v in vals if re.match(r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|^\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}", v or ""))
    if dates >= 0.8 * nonmiss:
        return "date", kinds
    uniq = len(set(v.strip() for v in vals if v.strip()))
    if uniq <= max(20, 0.05 * n):
        return "categorical", kinds
    return "text", kinds


# ------------------------------------------------------------ distributions
def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 300, 3e-16, 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > FPMIN else FPMIN)
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > FPMIN else FPMIN)
        c = 1 + aa / c
        c = c if abs(c) > FPMIN else FPMIN
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > FPMIN else FPMIN)
        c = 1 + aa / c
        c = c if abs(c) > FPMIN else FPMIN
        de = d * c
        h *= de
        if abs(de - 1) < EPS:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a,b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    bt = math.exp(lbt)
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def gammainc(a, x):
    """Regularized lower incomplete gamma P(a,x)."""
    if x <= 0:
        return 0.0
    if x < a + 1:
        ap, s, d = a, 1 / a, 1 / a
        for _ in range(1000):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-15:
                break
        return s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    b, c, d = x + 1 - a, 1 / 1e-300, 1 / (x + 1 - a)
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = b + an / c
        c = c if abs(c) > 1e-300 else 1e-300
        de = d * c
        h *= de
        if abs(de - 1) < 1e-15:
            break
    return 1 - math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def norm_cdf(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))


def norm_ppf(p):
    # Acklam's algorithm + one Newton step
    if p <= 0 or p >= 1:
        raise ValueError("p out of range")
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    elif p > 1 - pl:
        q = math.sqrt(-2 * math.log(1 - p))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    else:
        q = p - 0.5
        r = q * q
        x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    e = norm_cdf(x) - p
    u = e * math.sqrt(2 * math.pi) * math.exp(x * x / 2)
    return x - u / (1 + x * u / 2)


def t_cdf(t, df):
    x = df / (df + t * t)
    p = 0.5 * betainc(df / 2, 0.5, x)
    return 1 - p if t > 0 else p


def t_sf2(t, df):
    """two-sided p"""
    return betainc(df / 2, 0.5, df / (df + t * t))


def t_ppf(p, df):
    lo, hi = -1e3, 1e3
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def f_sf(f, d1, d2):
    if f <= 0:
        return 1.0
    return betainc(d2 / 2, d1 / 2, d2 / (d2 + d1 * f))


def chi2_sf(x, k):
    if x <= 0:
        return 1.0
    return 1 - gammainc(k / 2, x / 2)


# ------------------------------------------------------------ descriptive
def describe(xs):
    n = len(xs)
    if n == 0:
        return {"n": 0}
    s = sorted(xs)
    mean = sum(xs) / n
    sd = statistics.stdev(xs) if n > 1 else None
    out = {"n": n, "mean": mean, "sd": sd, "se": sd / math.sqrt(n) if sd is not None else None,
           "min": s[0], "q1": quantile(s, 0.25), "median": quantile(s, 0.5), "q3": quantile(s, 0.75), "max": s[-1]}
    out["iqr"] = out["q3"] - out["q1"]
    if n > 1 and sd:
        tq = t_ppf(0.975, n - 1)
        out["ci95_mean"] = [mean - tq * out["se"], mean + tq * out["se"]]
        m2 = sum((x - mean) ** 2 for x in xs) / n
        m3 = sum((x - mean) ** 3 for x in xs) / n
        m4 = sum((x - mean) ** 4 for x in xs) / n
        out["skewness"] = m3 / m2 ** 1.5 if m2 > 0 else None
        out["excess_kurtosis"] = m4 / m2 ** 2 - 3 if m2 > 0 else None
        out["cv"] = sd / mean if mean else None
    return out


def quantile(sorted_xs, q):
    """Type-7 (R default / numpy linear) quantile."""
    n = len(sorted_xs)
    if n == 0:
        return None
    h = (n - 1) * q
    lo = math.floor(h)
    hi = min(lo + 1, n - 1)
    return sorted_xs[lo] + (h - lo) * (sorted_xs[hi] - sorted_xs[lo])


def mad(xs):
    m = statistics.median(xs)
    return statistics.median([abs(x - m) for x in xs])


# ------------------------------------------------------------ normality
def shapiro(xs):
    """Shapiro-Wilk W and p (Royston 1995). scipy if available."""
    n = len(xs)
    if n < 3:
        return None, None, "n<3"
    try:
        from scipy import stats as ss
        r = ss.shapiro(xs)
        return float(r[0]), float(r[1]), "scipy.stats.shapiro"
    except Exception:
        pass
    if n > 5000:
        return None, None, "n>5000"
    x = sorted(xs)
    if x[-1] - x[0] < 1e-300:
        return None, None, "zero range"
    m = [norm_ppf((i - 0.375) / (n + 0.25)) for i in range(1, n + 1)]
    mm = sum(v * v for v in m)
    u = 1 / math.sqrt(n)
    c = [v / math.sqrt(mm) for v in m]
    an = -2.706056 * u ** 5 + 4.434685 * u ** 4 - 2.07119 * u ** 3 - 0.147981 * u ** 2 + 0.221157 * u + c[-1]
    a = [0.0] * n
    if n > 5:
        an1 = -3.582633 * u ** 5 + 5.682633 * u ** 4 - 1.752461 * u ** 3 - 0.293762 * u ** 2 + 0.042981 * u + c[-2]
        phi = (mm - 2 * m[-1] ** 2 - 2 * m[-2] ** 2) / (1 - 2 * an ** 2 - 2 * an1 ** 2)
        a[-1], a[0], a[-2], a[1] = an, -an, an1, -an1
        for i in range(2, n - 2):
            a[i] = m[i] / math.sqrt(phi)
    else:
        phi = (mm - 2 * m[-1] ** 2) / (1 - 2 * an ** 2)
        a[-1], a[0] = an, -an
        for i in range(1, n - 1):
            a[i] = m[i] / math.sqrt(phi)
    if n == 3:
        a = [-math.sqrt(0.5), 0, math.sqrt(0.5)]
    mean = sum(x) / n
    W = sum(a[i] * x[i] for i in range(n)) ** 2 / sum((v - mean) ** 2 for v in x)
    W = min(W, 1.0)
    if n == 3:
        p = max(0.0, min(1.0, 6 / math.pi * (math.asin(math.sqrt(W)) - math.asin(math.sqrt(0.75)))))
        return W, p, "Royston (pure python)"
    lw = math.log(1 - W) if W < 1 else -50
    if n <= 11:
        g = -2.273 + 0.459 * n
        mu = 0.544 - 0.39978 * n + 0.025054 * n ** 2 - 0.0006714 * n ** 3
        sg = math.exp(1.3822 - 0.77857 * n + 0.062767 * n ** 2 - 0.0020322 * n ** 3)
        if lw > -50 and g - math.log(1 - W) > 0:
            z = (-math.log(g - math.log(1 - W)) - mu) / sg
        else:
            z = 10
    else:
        ln = math.log(n)
        mu = -1.5861 - 0.31082 * ln - 0.083751 * ln ** 2 + 0.0038915 * ln ** 3
        sg = math.exp(-0.4803 - 0.082676 * ln + 0.0030302 * ln ** 2)
        z = (lw - mu) / sg
    return W, 1 - norm_cdf(z), "Royston (pure python)"


# ------------------------------------------------------------ tests
def welch_t(a, b):
    na, nb = len(a), len(b)
    ma, mb = sum(a) / na, sum(b) / nb
    va, vb = statistics.variance(a), statistics.variance(b)
    se = math.sqrt(va / na + vb / nb)
    t = (ma - mb) / se if se > 0 else float("nan")
    df = (va / na + vb / nb) ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1)) if se > 0 else float("nan")
    p = t_sf2(t, df) if se > 0 else float("nan")
    tq = t_ppf(0.975, df) if se > 0 else float("nan")
    return {"test": "Welch two-sample t-test", "t": t, "df": df, "p": p, "mean_diff": ma - mb,
            "ci95_mean_diff": [ma - mb - tq * se, ma - mb + tq * se]}


def student_t(a, b):
    na, nb = len(a), len(b)
    ma, mb = sum(a) / na, sum(b) / nb
    sp2 = ((na - 1) * statistics.variance(a) + (nb - 1) * statistics.variance(b)) / (na + nb - 2)
    se = math.sqrt(sp2 * (1 / na + 1 / nb))
    t = (ma - mb) / se
    df = na + nb - 2
    tq = t_ppf(0.975, df)
    return {"test": "Student two-sample t-test (pooled variance)", "t": t, "df": df, "p": t_sf2(t, df),
            "mean_diff": ma - mb, "ci95_mean_diff": [ma - mb - tq * se, ma - mb + tq * se]}


def paired_t(a, b):
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    md = sum(d) / n
    sd = statistics.stdev(d)
    se = sd / math.sqrt(n)
    t = md / se
    tq = t_ppf(0.975, n - 1)
    return {"test": "paired t-test", "t": t, "df": n - 1, "p": t_sf2(t, n - 1), "mean_diff": md,
            "ci95_mean_diff": [md - tq * se, md + tq * se], "dz": md / sd}


def rankdata(xs):
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    ties = []
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[idx[j + 1]] == xs[idx[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            r[idx[k]] = avg
        if j > i:
            ties.append(j - i + 1)
        i = j + 1
    return r, ties


def mann_whitney(a, b):
    try:
        from scipy import stats as ss
        r = ss.mannwhitneyu(a, b, alternative="two-sided")
        U, p, how = float(r.statistic), float(r.pvalue), "scipy.stats.mannwhitneyu"
    except Exception:
        n1, n2 = len(a), len(b)
        r, ties = rankdata(a + b)
        R1 = sum(r[:n1])
        U = R1 - n1 * (n1 + 1) / 2
        N = n1 + n2
        tc = sum(t ** 3 - t for t in ties)
        sd = math.sqrt(n1 * n2 / 12 * ((N + 1) - tc / (N * (N - 1))))
        z = (abs(U - n1 * n2 / 2) - 0.5) / sd if sd > 0 else 0
        p, how = 2 * (1 - norm_cdf(z)), "normal approximation with tie and continuity correction"
    n1, n2 = len(a), len(b)
    rbc = 2 * U / (n1 * n2) - 1
    return {"test": "Mann-Whitney U (two-sided)", "U": U, "p": p, "method": how,
            "rank_biserial": rbc, "cliffs_delta": cliffs_delta(a, b)}


def cliffs_delta(a, b):
    gt = lt = 0
    sb = sorted(b)
    import bisect
    for x in a:
        lt += bisect.bisect_left(sb, x)
        gt += len(sb) - bisect.bisect_right(sb, x)
    return (lt - gt) / (len(a) * len(b))  # P(a>b) - P(a<b)


def anova_oneway(groups):
    k = len(groups)
    N = sum(len(g) for g in groups)
    grand = sum(sum(g) for g in groups) / N
    ssb = sum(len(g) * (sum(g) / len(g) - grand) ** 2 for g in groups)
    ssw = sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in groups)
    dfb, dfw = k - 1, N - k
    msw = ssw / dfw
    F = (ssb / dfb) / msw if msw > 0 else float("inf")
    sst = ssb + ssw
    return {"test": "one-way ANOVA (equal variances)", "F": F, "df1": dfb, "df2": dfw, "p": f_sf(F, dfb, dfw),
            "eta_squared": ssb / sst if sst else None,
            "omega_squared": (ssb - dfb * msw) / (sst + msw) if sst else None}


def welch_anova(groups):
    k = len(groups)
    n = [len(g) for g in groups]
    m = [sum(g) / len(g) for g in groups]
    v = [statistics.variance(g) for g in groups]
    w = [ni / vi for ni, vi in zip(n, v)]
    W = sum(w)
    mw = sum(wi * mi for wi, mi in zip(w, m)) / W
    A = sum(wi * (mi - mw) ** 2 for wi, mi in zip(w, m)) / (k - 1)
    tmp = sum((1 - wi / W) ** 2 / (ni - 1) for wi, ni in zip(w, n))
    B = 1 + 2 * (k - 2) / (k ** 2 - 1) * tmp
    F = A / B
    df2 = (k ** 2 - 1) / (3 * tmp)
    return {"test": "Welch one-way ANOVA (unequal variances)", "F": F, "df1": k - 1, "df2": df2, "p": f_sf(F, k - 1, df2)}


def kruskal(groups):
    allv = [x for g in groups for x in g]
    N = len(allv)
    r, ties = rankdata(allv)
    H = 0
    pos = 0
    for g in groups:
        rs = sum(r[pos:pos + len(g)])
        H += rs ** 2 / len(g)
        pos += len(g)
    H = 12 / (N * (N + 1)) * H - 3 * (N + 1)
    C = 1 - sum(t ** 3 - t for t in ties) / (N ** 3 - N) if N > 1 else 1
    H = H / C if C > 0 else H
    k = len(groups)
    return {"test": "Kruskal-Wallis H", "H": H, "df": k - 1, "p": chi2_sf(H, k - 1),
            "epsilon_squared": H / ((N ** 2 - 1) / (N + 1)), "eta_squared_H": (H - k + 1) / (N - k)}


def levene(groups, center="median"):
    z = []
    for g in groups:
        c = statistics.median(g) if center == "median" else sum(g) / len(g)
        z.append([abs(x - c) for x in g])
    r = anova_oneway(z)
    return {"test": "Brown-Forsythe/Levene (center=%s)" % center, "W": r["F"], "df1": r["df1"], "df2": r["df2"], "p": r["p"]}


def hedges_g(a, b):
    na, nb = len(a), len(b)
    sp = math.sqrt(((na - 1) * statistics.variance(a) + (nb - 1) * statistics.variance(b)) / (na + nb - 2))
    d = (sum(a) / na - sum(b) / nb) / sp if sp > 0 else float("nan")
    J = 1 - 3 / (4 * (na + nb) - 9)
    g = d * J
    se = math.sqrt((na + nb) / (na * nb) + g * g / (2 * (na + nb)))
    return {"cohens_d": d, "hedges_g": g, "ci95_hedges_g": [g - 1.959964 * se, g + 1.959964 * se],
            "ci_method": "normal approximation (Hedges & Olkin)"}


def p_adjust(ps, method="holm"):
    n = len(ps)
    order = sorted(range(n), key=lambda i: ps[i])
    adj = [0.0] * n
    if method == "holm":
        prev = 0
        for rank, i in enumerate(order):
            v = min(1.0, (n - rank) * ps[i])
            prev = max(prev, v)
            adj[i] = prev
    elif method in ("bh", "fdr"):
        prev = 1.0
        for rank in range(n - 1, -1, -1):
            i = order[rank]
            v = min(1.0, ps[i] * n / (rank + 1))
            prev = min(prev, v)
            adj[i] = prev
    elif method == "bonferroni":
        adj = [min(1.0, p * n) for p in ps]
    return adj


def pearson(x, y):
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    r = sxy / math.sqrt(sxx * syy) if sxx > 0 and syy > 0 else float("nan")
    out = {"method": "Pearson", "r": r, "n": n}
    if n > 3 and abs(r) < 1:
        t = r * math.sqrt((n - 2) / (1 - r * r))
        out["p"] = t_sf2(t, n - 2)
        z = math.atanh(r)
        se = 1 / math.sqrt(n - 3)
        out["ci95_r"] = [math.tanh(z - 1.959964 * se), math.tanh(z + 1.959964 * se)]
        out["ci_method"] = "Fisher z"
    slope = sxy / sxx if sxx > 0 else float("nan")
    out["ols"] = {"slope": slope, "intercept": my - slope * mx, "r_squared": r * r}
    if n > 2 and sxx > 0:
        resid = [b - (out["ols"]["intercept"] + slope * a) for a, b in zip(x, y)]
        s2 = sum(e * e for e in resid) / (n - 2)
        se_b = math.sqrt(s2 / sxx)
        tq = t_ppf(0.975, n - 2)
        out["ols"]["ci95_slope"] = [slope - tq * se_b, slope + tq * se_b]
        out["ols"]["se_slope"] = se_b
    return out


def spearman(x, y):
    rx, _ = rankdata(x)
    ry, _ = rankdata(y)
    o = pearson(rx, ry)
    res = {"method": "Spearman", "rho": o["r"], "n": o["n"], "p": o.get("p")}
    if o.get("ci95_r"):
        n = len(x)
        z = math.atanh(o["r"]) if abs(o["r"]) < 1 else 0
        se = math.sqrt((1 + o["r"] ** 2 / 2) / (n - 3))
        res["ci95_rho"] = [math.tanh(z - 1.959964 * se), math.tanh(z + 1.959964 * se)]
        res["ci_method"] = "Fisher z with Bonett-Wright SE"
    return res


def ols(y, X, names):
    """Multiple OLS via normal equations (pure python). X without intercept."""
    n = len(y)
    Xm = [[1.0] + list(r) for r in X]
    p = len(Xm[0])
    XtX = [[sum(Xm[k][i] * Xm[k][j] for k in range(n)) for j in range(p)] for i in range(p)]
    Xty = [sum(Xm[k][i] * y[k] for k in range(n)) for i in range(p)]
    inv = _inv(XtX)
    beta = [sum(inv[i][j] * Xty[j] for j in range(p)) for i in range(p)]
    fitted = [sum(beta[j] * Xm[k][j] for j in range(p)) for k in range(n)]
    resid = [y[k] - fitted[k] for k in range(n)]
    sse = sum(e * e for e in resid)
    my = sum(y) / n
    sst = sum((v - my) ** 2 for v in y)
    df = n - p
    s2 = sse / df
    tq = t_ppf(0.975, df)
    coefs = []
    for i, nm in enumerate(["intercept"] + list(names)):
        se = math.sqrt(max(inv[i][i] * s2, 0))
        t = beta[i] / se if se > 0 else float("nan")
        coefs.append({"term": nm, "estimate": beta[i], "se": se, "t": t, "p": t_sf2(t, df) if se > 0 else None,
                      "ci95": [beta[i] - tq * se, beta[i] + tq * se]})
    r2 = 1 - sse / sst if sst > 0 else None
    k = p - 1
    F = ((sst - sse) / k) / s2 if k > 0 and s2 > 0 else None
    return {"n": n, "df_resid": df, "coefficients": coefs, "r_squared": r2,
            "adj_r_squared": 1 - (1 - r2) * (n - 1) / df if r2 is not None else None,
            "F": F, "F_p": f_sf(F, k, df) if F else None, "rmse": math.sqrt(sse / n), "residuals": resid, "fitted": fitted}


def _inv(A):
    n = len(A)
    M = [list(map(float, A[i])) + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-14:
            raise ValueError("singular matrix (collinear predictors)")
        M[c], M[piv] = M[piv], M[c]
        pv = M[c][c]
        M[c] = [v / pv for v in M[c]]
        for r in range(n):
            if r != c and M[r][c] != 0:
                f = M[r][c]
                M[r] = [a - f * b for a, b in zip(M[r], M[c])]
    return [row[n:] for row in M]


def chisq_table(table):
    R, C = len(table), len(table[0])
    rs = [sum(r) for r in table]
    cs = [sum(table[i][j] for i in range(R)) for j in range(C)]
    N = sum(rs)
    chi = 0
    exp_min = float("inf")
    for i in range(R):
        for j in range(C):
            e = rs[i] * cs[j] / N
            exp_min = min(exp_min, e)
            if e > 0:
                chi += (table[i][j] - e) ** 2 / e
    df = (R - 1) * (C - 1)
    V = math.sqrt(chi / (N * (min(R, C) - 1))) if min(R, C) > 1 and N else None
    return {"test": "Pearson chi-square test of independence", "chi2": chi, "df": df, "p": chi2_sf(chi, df),
            "cramers_v": V, "min_expected": exp_min, "warning": "expected count < 5: prefer Fisher exact / merge levels" if exp_min < 5 else None}


def bootstrap_ci(fn, samples, B=2000, seed=20261214, alpha=0.05):
    rng = random.Random(seed)
    vals = []
    for _ in range(B):
        res = [[s[rng.randrange(len(s))] for _ in s] for s in samples]
        try:
            v = fn(*res)
            if v is not None and not math.isnan(v):
                vals.append(v)
        except Exception:
            pass
    vals.sort()
    if len(vals) < 20:
        return None
    return [quantile(vals, alpha / 2), quantile(vals, 1 - alpha / 2)]


def fmt(v, nd=3):
    if v is None:
        return "NA"
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if v != 0 and (abs(v) < 10 ** -nd or abs(v) >= 1e6):
            return "%.*e" % (nd - 1, v)
        return "%.*f" % (nd, v)
    return str(v)


def fmt_p(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "NA"
    return "< 0.001" if p < 0.001 else "%.3f" % p
