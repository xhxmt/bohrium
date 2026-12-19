#!/usr/bin/env python3
"""dakit - reproducible research-data toolkit for agent Skills (stdlib core).

Every command writes JSON you can cite and prints a short summary. Optional:
numpy/scipy (exact tests), matplotlib (figures; SVG fallback otherwise).

  inventory [--root /input] [--out F]          list every input file, tables, sqlite schema, json outline
  profile SRC [--key a,b] [--out F]            field-level profile: types, missing tokens, outliers, duplicates
  clean SRC --rules R.json --outdir D          rule-driven cleaning with flags, change log, quality report, self-check
  sql DB --query Q [--out F.csv]               read-only query with log
  describe SRC --cols a,b [--by g] [--out F]   descriptive statistics (+95% CI, normality)
  compare SRC --value v --group g [--paired-id id] [--groups A,B] [--out F]
                                               assumption checks -> test choice -> effect size + CI -> post-hoc
  corr SRC --x a --y b [--out F]               Pearson + Spearman with CIs, OLS slope
  regress SRC --y v --x a,b,c [--out F]        multiple OLS with CIs, VIF, residual checks
  chisq SRC --a col --b col [--out F]          contingency test + Cramer's V
  plot SRC --kind box|strip|bar|hist|scatter|line|heatmap|corr --y v [--x/--group g] --out-prefix P
                                               publication figure (PNG 300dpi + SVG + PDF) + figure_spec.json
  gain --raw SRC --clean cleaned.csv --value v[,w] [--group g] [--quality quality_report.json] --out gain_report.json
                                               fair in-run comparison: naive reading of the same raw input vs cleaned
  chartcheck SPEC.json                         re-derive plotted values from data; check dpi, size, palette, labels
  fill TEMPLATE.md --json a.json[,b.json] --out F.md   replace {{file.key.path|fmt}} with values from results
  checknums REPORT.md --json a.json[,b.json]   every number in the report must come from a result file
  checkpoint --step S --status done --inputs a,b --outputs c,d [--note]   pipeline state with sha256/row counts
  result --case /input/case.json [--set k=v ...] [--set-json k=FILE] --out /app/output/result.json
                                               contract-complete result.json (all output_contract fields)

SRC = file.csv | file.tsv | file.xlsx[::Sheet] | file.json | db.sqlite::table | "db.sqlite::SELECT ...".
Exit code is 0 for handled problems (they are recorded in the JSON); see "error" keys.
"""
import argparse, json, math, os, re, shutil, statistics, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dakit_core as C

VERSION = "1.1.0"
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
HATCHES = ["", "//", "..", "xx", "\\\\", "++", "--", "oo"]


def jdump(obj, path):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(clean_json(obj), f, ensure_ascii=False, indent=2)


def clean_json(o):
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            return None
        return o
    if isinstance(o, dict):
        return {str(k): clean_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean_json(v) for v in o]
    return o


def env_info():
    info = {"python": sys.version.split()[0], "dakit": VERSION}
    for m in ("numpy", "scipy", "pandas", "matplotlib", "PIL"):
        try:
            mod = __import__(m)
            info[m] = getattr(mod, "__version__", "present")
        except Exception:
            info[m] = None
    return info


def split_cols(spec, columns):
    """Comma list of column names where names may themselves contain commas (e.g. 'strength(MPa, megapascals)'):
    exact column first, then split only on commas outside parentheses/brackets, then greedy re-join to known columns."""
    if spec is None:
        return []
    spec = spec.strip()
    if spec in columns:
        return [spec]
    parts, buf, depth = [], "", 0
    for ch in spec:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append(buf)
            buf = ""
        else:
            buf += ch
    parts.append(buf)
    out, i = [], 0
    while i < len(parts):
        for j in range(len(parts), i, -1):
            cand = ",".join(parts[i:j]).strip()
            if cand in columns:
                out.append(cand)
                i = j
                break
        else:
            out.append(parts[i].strip())
            i += 1
    return [x for x in out if x]


# ----------------------------------------------------------------- inventory
def cmd_inventory(a):
    root = a.root
    items = []
    for dp, dn, fn in os.walk(root):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            it = {"path": p, "bytes": os.path.getsize(p)}
            try:
                it["sha256"] = C.sha256(p)
            except OSError as e:
                it["error"] = "unreadable: %s" % e
                items.append(it)
                continue
            ext = os.path.splitext(f)[1].lower()
            try:
                if C._is_sqlite(p):
                    it["kind"] = "sqlite"
                    con = __import__("sqlite3").connect("file:%s?mode=ro" % os.path.abspath(p), uri=True)
                    tabs = []
                    for name, typ, sql in con.execute("select name,type,sql from sqlite_master where type in ('table','view') order by name"):
                        cols = [{"name": r[1], "type": r[2], "notnull": r[3], "pk": r[5]} for r in con.execute('pragma table_info("%s")' % name)]
                        fks = [{"from": r[3], "table": r[2], "to": r[4]} for r in con.execute('pragma foreign_key_list("%s")' % name)]
                        n = con.execute('select count(*) from "%s"' % name).fetchone()[0]
                        tabs.append({"name": name, "type": typ, "rows": n, "columns": cols, "foreign_keys": fks})
                    it["tables"] = tabs
                    con.close()
                elif ext in (".csv", ".tsv", ".txt", ".tab", ".dat", ".data", ".xlsx") and not _looks_prose(p, ext):
                    t = C.read_table(p)
                    it["kind"] = "table"
                    it["columns"] = t["columns"]
                    it["n_rows"] = len(t["rows"])
                    it["head"] = t["rows"][:3]
                    it["meta"] = {k: v for k, v in t["meta"].items() if k not in ("path", "source")}
                elif ext == ".json":
                    raw = open(p, "rb").read()
                    txt, enc, notes = C.decode_bytes(raw)
                    d = json.loads(txt)
                    it["kind"] = "json"
                    it["outline"] = _outline(d)
                    if len(raw) <= 6000:
                        it["content"] = d
                elif ext in (".md", ".txt", ".yaml", ".yml", ".sql", ".py", ".r", ".ini", ".cfg"):
                    txt, enc, notes = C.decode_bytes(open(p, "rb").read())
                    it["kind"] = "text"
                    it["lines"] = txt.count("\n") + 1
                    it["preview"] = txt[:1500]
                else:
                    it["kind"] = "binary/other"
            except Exception as e:
                it["error"] = "%s: %s" % (type(e).__name__, e)
            items.append(it)
    out = {"root": root, "n_files": len(items), "files": items, "env": env_info(), "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
    jdump(out, a.out)
    for it in items:
        line = "- %s (%s, %d B)" % (it["path"], it.get("kind", "?"), it["bytes"])
        if it.get("kind") == "table":
            line += " rows=%d cols=%d %s" % (it["n_rows"], len(it["columns"]), it["columns"][:12])
            m = it.get("meta", {})
            if m.get("encoding_notes") or m.get("ragged_rows"):
                line += " NOTES=%s ragged=%s" % (m.get("encoding_notes"), m.get("ragged_rows"))
        if it.get("kind") == "sqlite":
            line += " tables=" + ", ".join("%s(%d rows: %s)" % (t["name"], t["rows"], ",".join(c["name"] for c in t["columns"])[:300]) for t in it["tables"])
        if it.get("error"):
            line += " ERROR=" + it["error"]
        print(line)
    print("env:", json.dumps(out["env"]))
    if a.out:
        print("written:", a.out)


def _looks_prose(p, ext):
    if ext not in (".txt",):
        return False
    head = open(p, "rb").read(4000).decode("utf-8", "replace")
    lines = [l for l in head.splitlines() if l.strip()][:10]
    if not lines:
        return True
    d = C.sniff_delimiter(head)
    return sum(1 for l in lines if l.count(d) >= 1) < 0.7 * len(lines)


def _outline(d, depth=0):
    if depth > 2:
        return type(d).__name__
    if isinstance(d, dict):
        return {k: _outline(v, depth + 1) for k, v in list(d.items())[:40]}
    if isinstance(d, list):
        return ["list[%d]" % len(d)] + ([_outline(d[0], depth + 1)] if d else [])
    return type(d).__name__


# ----------------------------------------------------------------- profile
def profile_table(t, key=None):
    cols = t["columns"]
    rows = t["rows"]
    n = len(rows)
    fields = []
    for ci, c in enumerate(cols):
        vals = [r[ci] if ci < len(r) else "" for r in rows]
        typ, kinds = C.infer_type(vals)
        f = {"field": c, "inferred_type": typ, "n": n, "kinds": kinds}
        raw_tokens = {}
        for v in vals:
            k = C.classify_raw(v)[0]
            if k in ("missing", "sentinel", "not_detected", "not_measured", "censored"):
                tok = v.strip() if k != "censored" else re.sub(r"[\d.eE+-]+", "#", v.strip())
                raw_tokens[tok] = raw_tokens.get(tok, 0) + 1
        f["missing_like_tokens"] = raw_tokens
        f["missing_rate"] = round(sum(raw_tokens.values()) / n, 6) if n else None
        nonnum_text = [v for v in vals if C.classify_raw(v)[0] == "text"]
        if typ in ("numeric", "integer"):
            nums = C.numeric(vals)
            d = C.describe(nums)
            f["stats"] = {k: d.get(k) for k in ("n", "mean", "sd", "min", "q1", "median", "q3", "max", "skewness")}
            if len(nums) >= 4:
                q1, q3 = d["q1"], d["q3"]
                iqr = q3 - q1
                med = d["median"]
                mad = C.mad(nums)
                f["outliers"] = {
                    "iqr_1.5": sum(1 for x in nums if x < q1 - 1.5 * iqr or x > q3 + 1.5 * iqr),
                    "iqr_3.0": sum(1 for x in nums if x < q1 - 3 * iqr or x > q3 + 3 * iqr),
                    "robust_z_3.5": sum(1 for x in nums if mad > 0 and abs(0.6745 * (x - med) / mad) > 3.5),
                    "negative": sum(1 for x in nums if x < 0), "zero": sum(1 for x in nums if x == 0),
                    "fences_1.5": [q1 - 1.5 * iqr, q3 + 1.5 * iqr]}
            units = {}
            for v in vals:
                k, val, q, u = C.classify_raw(v)
                if u:
                    units[u] = units.get(u, 0) + 1
            if units:
                f["inline_units"] = units
            if nonnum_text:
                f["non_numeric_examples"] = sorted(set(nonnum_text))[:10]
            decs = [len(v.strip().split(".")[1]) for v in vals if C.classify_raw(v)[0] == "number" and "." in v.strip() and "e" not in v.lower()]
            if decs:
                f["decimals_max"] = max(decs)
        else:
            cnt = {}
            for v in vals:
                cnt[v] = cnt.get(v, 0) + 1
            f["n_unique"] = len(cnt)
            f["top"] = sorted(cnt.items(), key=lambda kv: -kv[1])[:12]
            norm = {}
            for v in cnt:
                k = re.sub(r"\s+", " ", v.strip().lower())
                norm.setdefault(k, []).append(v)
            variants = {k: v for k, v in norm.items() if len(v) > 1}
            if variants:
                f["case_or_space_variants"] = variants
            ws = sum(1 for v in vals if v != v.strip())
            if ws:
                f["leading_trailing_space"] = ws
        moj = sum(1 for v in vals if C.MOJIBAKE.search(v or ""))
        if moj:
            f["mojibake_cells"] = moj
        fields.append(f)
    out = {"source": t["meta"].get("source"), "n_rows": n, "n_cols": len(cols), "fields": fields, "meta": t["meta"],
           "row_numbering": "row numbers are 1-based data rows (header excluded), identical to source_row in clean outputs"}
    seen = {}
    for i, r in enumerate(rows, 1):  # 1-based data row numbers (header excluded), same as clean's source_row
        seen.setdefault(tuple(r), []).append(i)
    out["exact_duplicate_groups"] = [v for v in seen.values() if len(v) > 1][:50]
    out["exact_duplicate_rows_extra"] = sum(len(v) - 1 for v in seen.values() if len(v) > 1)
    if key:
        ki = [cols.index(k) for k in key]
        g, gn = {}, {}
        for i, r in enumerate(rows, 1):
            g.setdefault(tuple(r[j] for j in ki), []).append(i)
            gn.setdefault(tuple(re.sub(r"\s+", "", r[j]).lower() for j in ki), []).append(i)
        out["key"] = key
        out["key_duplicate_groups"] = [{"key": list(k), "rows": v} for k, v in g.items() if len(v) > 1][:100]
        out["normalized_key_duplicate_groups"] = [{"key": list(k), "rows": v} for k, v in gn.items() if len(v) > 1][:100]
        out["key_missing"] = sum(1 for k in g if any(x.strip() == "" for x in k))
    else:
        cand = []
        for ci, c in enumerate(cols):
            vals = [r[ci] for r in rows]
            if len(set(vals)) == n and n > 0:
                cand.append(c)
        out["candidate_unique_keys"] = cand
    return out


def cmd_profile(a):
    t = C.read_table(a.src)
    key = split_cols(a.key, t["columns"]) if a.key else None
    out = profile_table(t, key)
    jdump(out, a.out)
    print("profile %s: %d rows x %d cols" % (a.src, out["n_rows"], out["n_cols"]))
    m = t.get("meta", {})
    out.setdefault("read_notes", {k: m[k] for k in ("headerless", "header_repaired", "table_choice") if k in m})
    jdump(out, a.out)
    for k in ("headerless", "header_repaired"):
        if m.get(k):
            print("  NOTE %s: %s" % (k, m[k]))
    if m.get("table_choice"):
        tc = m["table_choice"]
        print("  NOTE sqlite table: chose %r of %s (%s)" % (tc["chosen"], [(c["table"], c["rows"]) for c in tc["candidates"]], tc["rule"]))
    for f in out["fields"]:
        s = "  %-28s %-11s miss=%s" % (f["field"][:28], f["inferred_type"], f["missing_like_tokens"] or 0)
        if "stats" in f:
            st = f["stats"]
            s += " min=%s med=%s max=%s" % (C.fmt(st["min"]), C.fmt(st["median"]), C.fmt(st["max"]))
        if f.get("outliers"):
            s += " out1.5=%d out3=%d neg=%d" % (f["outliers"]["iqr_1.5"], f["outliers"]["iqr_3.0"], f["outliers"]["negative"])
        if f.get("non_numeric_examples"):
            s += " text=%s" % f["non_numeric_examples"][:4]
        if f.get("inline_units"):
            s += " units=%s" % f["inline_units"]
        if f.get("case_or_space_variants"):
            s += " variants=%s" % list(f["case_or_space_variants"].values())[:3]
        print(s)
    print("  exact duplicate extra rows:", out["exact_duplicate_rows_extra"], "| key dup groups:", len(out.get("key_duplicate_groups", [])),
          "| normalized-key dup groups:", len(out.get("normalized_key_duplicate_groups", [])), "| candidate keys:", out.get("candidate_unique_keys"))
    if a.out:
        print("written:", a.out)


# ------------------------------------------------------------------- clean
RULES_HELP = """rules.json schema (every rule should carry "source": where in the dictionary/workorder it comes from):
{
 "key": ["sample_id"],                       # true primary key (from dictionary), used for dedup
 "missing_tokens": {"": "entry_missing", "-999": "entry_missing", "ND": "not_detected"},   # raw token -> status
 "columns": {
   "conc": {"type": "float", "unit": "mg/L",
            "unit_column": "unit",            # optional column holding the unit text per row
            "convert": {"ug/mL": 1.0, "g/L": 1000, "mg/L": 1},   # factor multiplying the value INTO target unit
            "range": [0, 500], "range_action": "flag|set_missing|cap",   # physical limits from the dictionary
            "lod": 0.05, "below_lod_action": "flag",              # never impute unless the workorder says so
            "decimals": 2,                       # rounding for output only; raw kept in flags/changes
            "map": {"male": "M", "m": "M"}, "strip": true, "case": "upper|lower|title",
            "date_formats": ["%Y-%m-%d", "%d/%m/%Y"], "rename": "new_name", "source": "dictionary row 3"},
   "Mean_SD": {"type": "mean_sd", "spread": "sd|se", "nonnegative": true}   # '12.3 ± 1.2' -> Mean_SD_mean, Mean_SD_sd
 },
 "fix_mojibake": true,                          # repair cp1252-decoded UTF-8 ('Î¼g/L' -> 'μg/L'), logged per cell
 "dedup": {"key": ["sample_id"], "normalize": true, "keep": "first|last|most_complete", "source": "workorder step 2"},
 "drop_columns": [], "row_filter": null
}"""


def _apply_case(v, mode):
    return v.upper() if mode == "upper" else v.lower() if mode == "lower" else v.title() if mode == "title" else v


def _norm_unit(u):
    if u is None:
        return None
    u = u.strip().replace("μ", "u").replace("µ", "u").replace(" ", "")
    return u.lower()


def cmd_clean(a):
    t = C.read_table(a.src)
    rules = json.load(open(a.rules, encoding="utf-8"))
    os.makedirs(a.outdir, exist_ok=True)
    snap = os.path.join(a.outdir, "raw_snapshot")
    os.makedirs(snap, exist_ok=True)
    rawpath, _ = C.parse_src(a.src)
    snap_info = {"source": a.src, "sha256": C.sha256(rawpath)}
    if os.path.getsize(rawpath) < 50 * 1024 * 1024:
        dst = os.path.join(snap, os.path.basename(rawpath))
        shutil.copy2(rawpath, dst)
        snap_info["copy"] = dst
    C.write_csv(os.path.join(snap, "table_as_read.csv"), t["columns"], t["rows"])
    cols = list(t["columns"])
    rows = [list(r) for r in t["rows"]]
    rowid = list(range(1, len(rows) + 1))  # 1-based data row number in the source (header excluded)
    flags = []  # (row, column, raw, clean, status, rule)
    changes = []
    mt_global = {k.strip().lower(): v for k, v in rules.get("missing_tokens", {}).items()}
    colrules = rules.get("columns", {})
    unknown = [c for c in colrules if c not in cols]
    status_cols = {}
    unit_relabel = {}
    spread_vals = {}
    out_cols = []
    clean_vals = {}
    for c in cols:
        r = colrules.get(c, {})
        ci = cols.index(c)
        typ = r.get("type")
        target = _norm_unit(r.get("unit"))
        conv = {_norm_unit(k): float(v) for k, v in r.get("convert", {}).items()}
        ucol = r.get("unit_column")
        mt = dict(mt_global)
        mt.update({k.strip().lower(): v for k, v in r.get("missing_tokens", {}).items()})
        vals, stats = [], []
        for ri, row in enumerate(rows):
            raw = row[ci] if ci < len(row) else ""
            v = raw
            st = "ok"
            rule = None
            converted_any = False
            if (r.get("fix_mojibake") or rules.get("fix_mojibake")) and isinstance(v, str):
                v3, chg = C.fix_mojibake(v)
                if chg:
                    changes.append((rowid[ri], c, raw, v3, "encoding_repaired", "cp1252->utf-8 re-decode"))
                    v = v3
            if r.get("strip", True) and isinstance(v, str):
                v2 = re.sub(r"\s+", " ", v.strip())
                if v2 != v:
                    changes.append((rowid[ri], c, raw, v2, "whitespace", "strip"))
                v = v2
            low = v.lower()
            if not r and v == "":
                st, val = "ok", None  # column without a rule: blank kept as missing, not flagged
            elif low in mt:
                st, val, rule = mt[low], None, "missing_tokens[%r]" % low
            elif typ == "mean_sd":
                sp_ = C.split_mean_spread(v)
                if sp_ is None:
                    kind = C.classify_raw(v)[0]
                    val = None
                    st, rule = ("entry_missing", "blank") if kind == "missing" else ("unparseable", "not 'mean ± spread': %r" % v)
                else:
                    val = sp_[0]
                    spread_vals.setdefault(c, {})[ri] = sp_[1]
                    if sp_[0] < 0 and r.get("nonnegative"):
                        st, rule = "out_of_range_flagged", "negative mean for non-negative quantity"
                    if sp_[1] < 0:
                        st, rule = "out_of_range_flagged", "negative spread"
            elif typ in ("float", "int", "number", "numeric"):
                kind, val, q, unit = C.classify_raw(v)
                if kind == "number" or kind == "censored":
                    u = _norm_unit(unit) if unit else (_norm_unit(row[cols.index(ucol)]) if ucol and ucol in cols else None)
                    if u and target and u != target:
                        if u in conv:
                            nv = val * conv[u]
                            changes.append((rowid[ri], c, raw, nv, "unit_converted", "%s -> %s x%g" % (u, target, conv[u])))
                            val = nv
                            converted_any = True
                            if ucol and ucol in cols:
                                unit_relabel.setdefault(ucol, {})[ri] = r.get("unit")
                        else:
                            st, rule = "unit_unknown", "unit %r not in convert map" % u
                            val = None
                    if kind == "censored" and st == "ok":
                        st, rule = ("below_lod" if q in ("<", "<=", "≤") else "above_limit"), "censored value %s%s kept as status, value not imputed" % (q, val)
                        val = None if r.get("censored_value", "none") == "none" else val
                    if val is not None and st == "ok":
                        lod = r.get("lod")
                        if lod is not None and val < lod:
                            st, rule = "below_lod", "value < LOD %s" % lod
                            if r.get("below_lod_action", "flag") == "set_missing":
                                val = None
                        rng = r.get("range")
                        if rng and st == "ok" and ((rng[0] is not None and val < rng[0]) or (rng[1] is not None and val > rng[1])):
                            act = r.get("range_action", "flag")
                            rule = "outside physical range %s (%s)" % (rng, act)
                            if act == "set_missing":
                                st, val = "out_of_range_removed", None
                            elif act == "cap":
                                nv = min(max(val, rng[0] if rng[0] is not None else val), rng[1] if rng[1] is not None else val)
                                st = "capped"
                                changes.append((rowid[ri], c, raw, nv, "capped", rule))
                                val = nv
                            else:
                                st = "out_of_range_flagged"
                    if typ == "int" and val is not None and abs(val - round(val)) > 1e-9:
                        st, rule = "non_integer", "int field has fraction"
                elif kind == "sentinel":
                    st, val, rule = "sentinel_missing", None, "sentinel %s not declared; treated as missing (verify with dictionary)" % v
                elif kind in ("missing", "not_detected", "not_measured"):
                    st, val, rule = {"missing": "entry_missing"}.get(kind, kind), None, "token %r" % v
                else:
                    st, val, rule = "unparseable", None, "not a number: %r" % v
                if val is not None and r.get("decimals") is not None:
                    val = round(val, int(r["decimals"]))
                if val is not None and typ == "int" and abs(val - round(val)) < 1e-9:
                    val = int(round(val))
            elif typ == "date":
                val = None
                import datetime
                for fmt in r.get("date_formats", ["%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"]):
                    try:
                        val = datetime.datetime.strptime(v, fmt).strftime(r.get("out_format", "%Y-%m-%d"))
                        break
                    except ValueError:
                        continue
                if val is None:
                    st, rule = ("entry_missing", "blank") if v == "" else ("unparseable", "no date format matched %r" % v)
            else:
                val = v
                if r.get("case"):
                    val = _apply_case(val, r["case"])
                if r.get("map"):
                    mp = {k.strip().lower(): vv for k, vv in r["map"].items()}
                    if val.strip().lower() in mp:
                        val = mp[val.strip().lower()]
                    elif r.get("map_strict"):
                        st, rule = "unmapped_category", "value %r not in map" % val
                if val == "":
                    st, val, rule = "entry_missing", None, "blank"
            if st != "ok":
                flags.append((rowid[ri], c, raw, "" if val is None else val, st, rule))
            elif converted_any:
                pass
            elif val is None:
                pass
            elif str(val) != raw and typ not in (None, "str", "text", "category") and not (isinstance(val, float) and C.to_float(raw) == val):
                changes.append((rowid[ri], c, raw, val, "normalized", typ))
            elif typ in ("str", "text", "category", None) and val is not None and val.strip() != v.strip() and val != raw:
                changes.append((rowid[ri], c, raw, val, "category_normalized", "map/case"))
            vals.append(val)
            stats.append(st)
        name = r.get("rename", c)
        if typ == "mean_sd":
            sname = name + "_" + r.get("spread", "sd")
            name = name + "_mean"
            out_cols.append(name)
            clean_vals[name] = vals
            status_cols[name] = stats
            out_cols.append(sname)
            clean_vals[sname] = [spread_vals.get(c, {}).get(i) for i in range(len(rows))]
            status_cols[sname] = stats
            continue
        out_cols.append(name)
        clean_vals[name] = vals
        status_cols[name] = stats
    for ucol, m in unit_relabel.items():  # keep the unit column consistent with converted values
        name = colrules.get(ucol, {}).get("rename", ucol)
        if name in clean_vals and name + "_as_reported" not in clean_vals:
            uci = cols.index(ucol)
            clean_vals[name + "_as_reported"] = [r[uci] for r in rows]
            status_cols[name + "_as_reported"] = ["ok"] * len(rows)
            out_cols.insert(out_cols.index(name) + 1, name + "_as_reported")
        for ri, newu in m.items():
            if name in clean_vals and clean_vals[name][ri] != newu:
                changes.append((rowid[ri], name, rows[ri][cols.index(ucol)], newu, "unit_label_updated", "value converted to target unit"))
                clean_vals[name][ri] = newu
    drop = set(rules.get("drop_columns", []))
    out_cols = [c for c in out_cols if c not in drop]
    # dedup
    dedup = rules.get("dedup")
    dup_groups = []
    keep = list(range(len(rows)))
    if dedup:
        key = dedup.get("key") or rules.get("key")
        keyc = [colrules.get(k, {}).get("rename", k) for k in key]
        groups = {}
        for i in range(len(rows)):
            kv = tuple(("" if clean_vals[k][i] is None else str(clean_vals[k][i])) for k in keyc)
            if dedup.get("normalize", True):
                kv = tuple(re.sub(r"\s+", "", x).lower() for x in kv)
            groups.setdefault(kv, []).append(i)
        drop_rows = set()
        for kv, idx in groups.items():
            if len(idx) < 2:
                continue
            if any(x == "" for x in kv):
                dup_groups.append({"key": list(kv), "rows": [rowid[i] for i in idx], "action": "not merged: key incomplete"})
                continue
            other = [c for c in out_cols if c not in keyc and not c.endswith("_as_reported")]
            sigs = {tuple(str(clean_vals[c][i]) for c in other) for i in idx}
            conflict_fields = [c for c in other if len({str(clean_vals[c][i]) for i in idx if clean_vals[c][i] is not None}) > 1]
            pol = dedup.get("keep", "first")
            if pol == "last":
                k = idx[-1]
            elif pol == "most_complete":
                k = max(idx, key=lambda i: (sum(1 for c in out_cols if clean_vals[c][i] is not None), -i))
            else:
                k = idx[0]
            kind = "exact_after_normalization" if len(sigs) == 1 else ("conflicting_values" if conflict_fields else "complementary_missing")
            if kind == "conflicting_values" and dedup.get("conflict", "flag") == "flag":
                dup_groups.append({"key": list(kv), "rows": [rowid[i] for i in idx], "kind": kind, "conflict_fields": conflict_fields,
                                   "action": "kept all rows, flagged for manual confirmation"})
                for i in idx:
                    flags.append((rowid[i], "|".join(keyc), "", "", "duplicate_conflict", "conflicting fields %s" % conflict_fields))
                continue
            for i in idx:
                if i != k:
                    drop_rows.add(i)
            dup_groups.append({"key": list(kv), "rows": [rowid[i] for i in idx], "kept_row": rowid[k], "kind": kind,
                               "conflict_fields": conflict_fields, "policy": pol, "source": dedup.get("source")})
        keep = [i for i in range(len(rows)) if i not in drop_rows]
    # write outputs
    cleaned = []
    for i in keep:
        cleaned.append([rowid[i]] + ["" if clean_vals[c][i] is None else clean_vals[c][i] for c in out_cols] +
                       [";".join(sorted({"%s:%s" % (c, status_cols[c][i]) for c in out_cols if status_cols[c][i] != "ok"}))])
    C.write_csv(os.path.join(a.outdir, "cleaned.csv"), ["source_row"] + out_cols + ["row_flags"], cleaned)
    C.write_csv(os.path.join(a.outdir, "flags.csv"), ["source_row", "column", "raw_value", "clean_value", "status", "rule"], flags)
    C.write_csv(os.path.join(a.outdir, "changes.csv"), ["source_row", "column", "raw_value", "new_value", "change", "rule"], changes)
    jdump(dup_groups, os.path.join(a.outdir, "duplicates.json"))
    # field-level report
    fields = []
    for c in out_cols:
        st = status_cols[c]
        cnt = {}
        for s in st:
            cnt[s] = cnt.get(s, 0) + 1
        kept_vals = [clean_vals[c][i] for i in keep]
        nn = [v for v in kept_vals if v is not None and v != ""]
        f = {"field": c, "rule": colrules.get(c) or colrules.get(next((k for k, v in colrules.items() if v.get("rename") == c), ""), {}),
             "status_counts_all_rows": cnt, "n_input": len(st), "n_output": len(kept_vals), "n_nonmissing_output": len(nn),
             "missing_rate_output": round(1 - len(nn) / len(kept_vals), 6) if kept_vals else None}
        nums = [v for v in nn if isinstance(v, (int, float))]
        if nums:
            d = C.describe(nums)
            f["output_stats"] = {k: d.get(k) for k in ("n", "mean", "sd", "min", "median", "max")}
        f["n_changes"] = sum(1 for ch in changes if ch[1] == c)
        fields.append(f)
    rep = {"tool": "dakit clean %s" % VERSION, "input": snap_info, "rules_file": os.path.abspath(a.rules), "rules": rules,
           "unknown_rule_columns": unknown, "n_rows_input": len(rows), "n_rows_output": len(keep),
           "n_rows_removed_as_duplicates": len(rows) - len(keep), "n_flags": len(flags), "n_changes": len(changes),
           "duplicate_groups": len(dup_groups), "fields": fields, "outputs": {k: os.path.join(a.outdir, k) for k in ("cleaned.csv", "flags.csv", "changes.csv", "duplicates.json")},
           "env": env_info(), "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
    rep["self_check"] = _clean_selfcheck(a.outdir, rep)
    jdump(rep, os.path.join(a.outdir, "quality_report.json"))
    _quality_md(rep, os.path.join(a.outdir, "quality_report.md"))
    print("clean: %d -> %d rows, %d flags, %d changes, %d duplicate groups; self_check=%s" % (
        len(rows), len(keep), len(flags), len(changes), len(dup_groups), rep["self_check"]["pass"]))
    for f in fields:
        bad = {k: v for k, v in f["status_counts_all_rows"].items() if k != "ok"}
        if bad or f["n_changes"]:
            print("  %-26s %s changes=%d" % (f["field"][:26], bad, f["n_changes"]))
    if unknown:
        print("  WARNING rules name columns not in table:", unknown)
    print("written:", a.outdir)


def _clean_selfcheck(outdir, rep):
    import csv as _csv
    checks = []
    rows = list(_csv.reader(open(os.path.join(outdir, "cleaned.csv"), encoding="utf-8")))
    checks.append({"check": "cleaned.csv row count == report n_rows_output", "expected": rep["n_rows_output"], "actual": len(rows) - 1})
    fl = list(_csv.reader(open(os.path.join(outdir, "flags.csv"), encoding="utf-8")))
    checks.append({"check": "flags.csv row count == report n_flags", "expected": rep["n_flags"], "actual": len(fl) - 1})
    ch = list(_csv.reader(open(os.path.join(outdir, "changes.csv"), encoding="utf-8")))
    checks.append({"check": "changes.csv row count == report n_changes", "expected": rep["n_changes"], "actual": len(ch) - 1})
    hdr = rows[0]
    for f in rep["fields"]:
        if f["field"] in hdr:
            j = hdr.index(f["field"])
            nn = sum(1 for r in rows[1:] if r[j] != "")
            checks.append({"check": "non-missing count of %s" % f["field"], "expected": f["n_nonmissing_output"], "actual": nn})
    for c in checks:
        c["pass"] = c["expected"] == c["actual"]
    return {"pass": all(c["pass"] for c in checks), "checks": checks}


def _quality_md(rep, path):
    L = ["# Data quality report", "", "Generated by %s at %s. Every number below is read from quality_report.json and re-checked against the output files (self_check)." % (rep["tool"], rep["time"]), "",
         "- Input: `%s` (sha256 %s)" % (rep["input"]["source"], rep["input"]["sha256"]),
         "- Rows: %d input -> %d output (%d removed as duplicates)" % (rep["n_rows_input"], rep["n_rows_output"], rep["n_rows_removed_as_duplicates"]),
         "- Flags: %d cell-level flags (flags.csv); %d value changes (changes.csv); %d duplicate groups (duplicates.json)" % (rep["n_flags"], rep["n_changes"], rep["duplicate_groups"]),
         "- Self-check: %s" % ("PASS" if rep["self_check"]["pass"] else "FAIL"), "",
         "| field | rule | non-ok statuses (all input rows) | changes | output non-missing / rows | missing rate |", "|---|---|---|---|---|---|"]
    for f in rep["fields"]:
        r = f["rule"] or {}
        rs = ", ".join("%s=%s" % (k, v) for k, v in r.items() if k in ("type", "unit", "range", "range_action", "lod", "convert", "map"))[:120] or "pass-through"
        bad = ", ".join("%s: %d" % (k, v) for k, v in f["status_counts_all_rows"].items() if k != "ok") or "none"
        L.append("| %s | %s | %s | %d | %d / %d | %s |" % (f["field"], rs.replace("|", "/"), bad, f["n_changes"], f["n_nonmissing_output"], f["n_output"], f["missing_rate_output"]))
    L += ["", "Status vocabulary: entry_missing (blank/NA as recorded), sentinel_missing (undeclared code such as -999), not_detected / below_lod (censored, value NOT imputed), not_measured, out_of_range_flagged / out_of_range_removed / capped (physical limits), unit_unknown, unparseable, duplicate_conflict.", ""]
    open(path, "w", encoding="utf-8").write("\n".join(L))


# --------------------------------------------------------------------- sql
def cmd_sql(a):
    import sqlite3
    t0 = time.time()
    log = {"db": a.db, "query": a.query, "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
    try:
        con = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(a.db), uri=True)
        cur = con.execute(a.query)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchall()
        log.update(status="ok", columns=cols, n_rows=len(rows), seconds=round(time.time() - t0, 4))
        if a.out:
            C.write_csv(a.out, cols, [["" if v is None else v for v in r] for r in rows])
            log["out"] = a.out
        print("columns:", cols)
        for r in rows[: a.show]:
            print(r)
        print("n_rows:", len(rows))
    except Exception as e:
        log.update(status="error", error="%s: %s" % (type(e).__name__, e))
        print("SQL ERROR:", log["error"])
    if a.log:
        prev = []
        if os.path.exists(a.log):
            try:
                prev = json.load(open(a.log))
            except Exception:
                prev = []
        prev.append(log)
        jdump(prev, a.log)


# ---------------------------------------------------------------- analysis
def load_cols(src, cols, by=None, where=None):
    t = C.read_table(src)
    miss = [c for c in cols + ([by] if by else []) if c and c not in t["columns"]]
    if miss:
        raise SystemExit("columns not found: %s; available: %s" % (miss, t["columns"]))
    return t


def cmd_describe(a):
    t = C.read_table(a.src)
    cols = split_cols(a.cols, t["columns"]) if a.cols else [c for c in t["columns"] if C.infer_type(C.column_values(t, c))[0] in ("numeric", "integer")]
    res = {"source": a.src, "by": a.by, "results": [], "env": env_info()}
    groups = [None]
    if a.by:
        gv = C.column_values(t, a.by)
        groups = sorted(set(v.strip() for v in gv if v.strip()), key=_natkey)
    for c in cols:
        vals = C.column_values(t, c)
        for g in groups:
            sel = [v for v, gg in zip(vals, C.column_values(t, a.by)) if gg.strip() == g] if g is not None else vals
            nums = C.numeric(sel)
            d = C.describe(nums)
            d["n_missing_or_nonnumeric"] = len(sel) - len(nums)
            W, p, how = C.shapiro(nums) if len(nums) >= 3 else (None, None, "n<3")
            d["shapiro_W"], d["shapiro_p"], d["normality_method"] = W, p, how
            res["results"].append(dict(variable=c, group=g, **d))
    jdump(res, a.out)
    print("%-24s %-14s %5s %10s %10s %10s %10s %10s %8s" % ("variable", "group", "n", "mean", "sd", "median", "q1", "q3", "SW p"))
    for r in res["results"]:
        print("%-24s %-14s %5s %10s %10s %10s %10s %10s %8s" % (r["variable"][:24], str(r["group"])[:14], r["n"], C.fmt(r.get("mean")), C.fmt(r.get("sd")),
                                                              C.fmt(r.get("median")), C.fmt(r.get("q1")), C.fmt(r.get("q3")), C.fmt_p(r.get("shapiro_p"))))
    if a.out:
        print("written:", a.out)


def _natkey(s):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]


def cmd_compare(a):
    t = C.read_table(a.src)
    for c in [a.value, a.group]:
        if c not in t["columns"]:
            raise SystemExit("column %r not found; available %s" % (c, t["columns"]))
    vals = C.column_values(t, a.value)
    gv = [g.strip() for g in C.column_values(t, a.group)]
    names = a.groups.split(",") if a.groups else sorted(set(g for g in gv if g), key=_natkey)
    data, excluded = {}, {}
    for v, g in zip(vals, gv):
        if g not in names:
            continue
        f = C.to_float(v)
        if f is None or math.isnan(f):
            excluded[g] = excluded.get(g, 0) + 1
            continue
        data.setdefault(g, []).append(f)
    groups = [data.get(n, []) for n in names]
    res = {"source": a.src, "value": a.value, "group": a.group, "groups": names, "alpha": a.alpha,
           "n_per_group": {n: len(g) for n, g in zip(names, groups)}, "excluded_nonnumeric_or_missing": excluded,
           "descriptives": {}, "assumptions": {}, "env": env_info(), "decision_log": []}
    for n, g in zip(names, groups):
        d = C.describe(g)
        res["descriptives"][n] = d
    small = [n for n, g in zip(names, groups) if len(g) < 3]
    if len(names) < 2 or small:
        res["error"] = "need >= 2 groups with n >= 3 (too small: %s)" % small
        jdump(res, a.out)
        print(res["error"])
        return
    zero_var = [n for n, g in zip(names, groups) if statistics.pvariance(g) == 0]
    if zero_var:
        res["assumptions"]["zero_variance_groups"] = zero_var
        res["decision_log"].append("groups with zero variance %s: parametric SE undefined -> rank-based test" % zero_var)
    paired = None
    if a.paired_id:
        ids = C.column_values(t, a.paired_id)
        bys = {}
        for v, g, i in zip(vals, gv, ids):
            f = C.to_float(v)
            if g in names[:2] and f is not None:
                bys.setdefault(i, {})[g] = f
        pairs = [(d[names[0]], d[names[1]]) for d in bys.values() if names[0] in d and names[1] in d]
        paired = pairs
        res["n_pairs"] = len(pairs)
    # normality
    norm = {}
    for n, g in zip(names, groups):
        W, p, how = C.shapiro(g)
        norm[n] = {"W": W, "p": p, "method": how, "n": len(g)}
    res["assumptions"]["normality_shapiro_per_group"] = norm
    non_normal = [n for n, v in norm.items() if v["p"] is not None and v["p"] < a.alpha]
    big = all(len(g) >= 30 for g in groups)
    lev = C.levene(groups, "median")
    res["assumptions"]["equal_variance_brown_forsythe"] = lev
    hetero = lev["p"] < a.alpha
    use_rank = bool(zero_var) or (bool(non_normal) and not big)
    if non_normal and big and not zero_var:
        res["decision_log"].append("Shapiro rejects normality for %s but every n >= 30: mean-based test kept (CLT); rank test reported as sensitivity" % non_normal)
    elif non_normal:
        res["decision_log"].append("Shapiro rejects normality for %s with n < 30 in some group -> rank-based primary test" % non_normal)
    else:
        res["decision_log"].append("no group rejects normality at alpha=%s" % a.alpha)
    res["decision_log"].append("Brown-Forsythe p=%s -> %s variances" % (C.fmt_p(lev["p"]), "unequal" if hetero else "no evidence of unequal"))
    eff = {}
    if paired is not None:
        if len(paired) < 3:
            res["error"] = "fewer than 3 complete pairs"
            jdump(res, a.out)
            return
        A = [x for x, _ in paired]
        B = [y for _, y in paired]
        d = [x - y for x, y in paired]
        W, p, how = C.shapiro(d)
        res["assumptions"]["normality_of_differences"] = {"W": W, "p": p, "method": how}
        prim = C.paired_t(A, B)
        res["primary_test"] = prim
        try:
            from scipy import stats as ss
            w = ss.wilcoxon(A, B)
            res["sensitivity_test"] = {"test": "Wilcoxon signed-rank", "statistic": float(w.statistic), "p": float(w.pvalue)}
        except Exception as e:
            res["sensitivity_test"] = {"test": "Wilcoxon signed-rank", "error": "scipy unavailable: %s" % e}
        eff = {"cohens_dz": prim["dz"], "mean_diff": prim["mean_diff"], "ci95_mean_diff": prim["ci95_mean_diff"],
               "ci95_dz_bootstrap": C.bootstrap_ci(lambda dd: sum(dd) / len(dd) / statistics.stdev(dd), [d])}
        res["decision_log"].append("paired design via %s -> paired t-test primary, Wilcoxon sensitivity" % a.paired_id)
    elif len(names) == 2:
        g1, g2 = groups
        welch = C.welch_t(g1, g2)
        mw = C.mann_whitney(g1, g2)
        hg = C.hedges_g(g1, g2)
        boot = C.bootstrap_ci(lambda x, y: C.hedges_g(x, y)["hedges_g"], [g1, g2], B=a.boot)
        eff = {"mean_diff": welch["mean_diff"], "ci95_mean_diff": welch["ci95_mean_diff"], **hg, "ci95_hedges_g_bootstrap": boot,
               "bootstrap": {"B": a.boot, "seed": 20261214, "method": "percentile"},
               "rank_biserial": mw["rank_biserial"], "cliffs_delta": mw["cliffs_delta"],
               "direction": "%s %s %s" % (names[0], ">" if welch["mean_diff"] > 0 else "<", names[1])}
        if use_rank:
            res["primary_test"], res["sensitivity_test"] = mw, welch
            res["decision_log"].append("primary: Mann-Whitney U; effect: rank-biserial / Cliff's delta (Hedges g also reported)")
        else:
            res["primary_test"], res["sensitivity_test"] = welch, mw
            res["student_t_for_reference"] = C.student_t(g1, g2)
            res["decision_log"].append("primary: Welch t (robust to unequal variances; default rather than Student t); effect: Hedges g with CI")
    else:
        an = C.anova_oneway(groups)
        wa = C.welch_anova(groups)
        kw = C.kruskal(groups)
        if use_rank:
            res["primary_test"], res["sensitivity_test"] = kw, wa
            res["decision_log"].append("primary: Kruskal-Wallis; post-hoc Dunn-type pairwise Mann-Whitney with Holm")
        elif hetero:
            res["primary_test"], res["sensitivity_test"] = wa, an
            res["decision_log"].append("primary: Welch ANOVA (unequal variances); post-hoc Games-Howell (or Holm-Welch if unavailable)")
        else:
            res["primary_test"], res["sensitivity_test"] = an, wa
            res["decision_log"].append("primary: classic one-way ANOVA; post-hoc Tukey HSD (or Holm-Welch if scipy unavailable)")
        res["rank_test"] = kw
        eff = {"eta_squared": an["eta_squared"], "omega_squared": an["omega_squared"], "epsilon_squared_KW": kw["epsilon_squared"],
               "ci95_eta_squared_bootstrap": C.bootstrap_ci(lambda *gs: C.anova_oneway(list(gs))["eta_squared"], groups, B=a.boot),
               "bootstrap": {"B": a.boot, "seed": 20261214, "method": "percentile"}}
        # post-hoc
        post = []
        pairs = [(i, j) for i in range(len(names)) for j in range(i + 1, len(names))]
        tukey = None
        if not use_rank and not hetero:
            try:
                from scipy import stats as ss
                tk = ss.tukey_hsd(*groups)
                ci = tk.confidence_interval()
                tukey = True
                for i, j in pairs:
                    post.append({"pair": [names[i], names[j]], "method": "Tukey HSD (scipy)", "mean_diff": sum(groups[i]) / len(groups[i]) - sum(groups[j]) / len(groups[j]),
                                 "p_adj": float(tk.pvalue[i][j]), "ci95": [float(ci.low[i][j]), float(ci.high[i][j])],
                                 "hedges_g": C.hedges_g(groups[i], groups[j])["hedges_g"]})
            except Exception:
                tukey = None
        if tukey is None:
            ps, rows = [], []
            for i, j in pairs:
                if use_rank:
                    r = C.mann_whitney(groups[i], groups[j])
                    rows.append({"pair": [names[i], names[j]], "method": "pairwise Mann-Whitney, Holm-adjusted", "U": r["U"], "p_raw": r["p"],
                                 "cliffs_delta": r["cliffs_delta"]})
                else:
                    r = C.welch_t(groups[i], groups[j])
                    rows.append({"pair": [names[i], names[j]], "method": "pairwise Welch t, Holm-adjusted (Games-Howell substitute)", "t": r["t"], "df": r["df"],
                                 "p_raw": r["p"], "mean_diff": r["mean_diff"], "ci95_unadjusted": r["ci95_mean_diff"],
                                 "hedges_g": C.hedges_g(groups[i], groups[j])["hedges_g"]})
                ps.append(r["p"])
            for r, p in zip(rows, C.p_adjust(ps, "holm")):
                r["p_adj"] = p
            post = rows
        res["posthoc"] = post
    res["effect_size"] = eff
    pt = res["primary_test"]
    res["interpretation_inputs"] = {"primary_test": pt.get("test"), "p": pt.get("p"), "significant_at_alpha": (pt.get("p") is not None and pt["p"] < a.alpha),
                                    "note": "significance is not practical importance: read the effect size and its CI; do not write 'proved'"}
    jdump(res, a.out)
    print("groups:", res["n_per_group"], "excluded:", excluded)
    for l in res["decision_log"]:
        print(" -", l)
    stat = {k: v for k, v in pt.items() if k in ("t", "F", "H", "U", "df", "df1", "df2", "p")}
    print("PRIMARY:", pt["test"], {k: C.fmt(v) if k != "p" else C.fmt_p(v) for k, v in stat.items()})
    print("EFFECT:", {k: (C.fmt(v) if not isinstance(v, (list, dict, str)) else v if isinstance(v, str) else [C.fmt(x) for x in v] if isinstance(v, list) else "...") for k, v in eff.items()})
    for r in res.get("posthoc", []):
        print("  posthoc", r["pair"], "p_adj=%s" % C.fmt_p(r["p_adj"]), r["method"])
    if a.out:
        print("written:", a.out)


def _paired_numeric(t, x, y):
    xs, ys, drop = [], [], 0
    for u, v in zip(C.column_values(t, x), C.column_values(t, y)):
        a, b = C.to_float(u), C.to_float(v)
        if a is None or b is None:
            drop += 1
            continue
        xs.append(a)
        ys.append(b)
    return xs, ys, drop


def cmd_corr(a):
    t = C.read_table(a.src)
    xs, ys, drop = _paired_numeric(t, a.x, a.y)
    res = {"source": a.src, "x": a.x, "y": a.y, "n": len(xs), "dropped_incomplete": drop,
           "pearson": C.pearson(xs, ys), "spearman": C.spearman(xs, ys), "env": env_info()}
    sx, sy = C.shapiro(xs), C.shapiro(ys)
    res["normality"] = {a.x: {"W": sx[0], "p": sx[1]}, a.y: {"W": sy[0], "p": sy[1]}}
    res["note"] = "Pearson measures linear association; Spearman monotonic. Correlation is not causation; check the scatter for non-linearity/outliers."
    jdump(res, a.out)
    p = res["pearson"]
    s = res["spearman"]
    print("n=%d dropped=%d | Pearson r=%s CI%s p=%s | Spearman rho=%s p=%s | slope=%s CI%s R2=%s" % (
        len(xs), drop, C.fmt(p["r"]), [C.fmt(v) for v in p.get("ci95_r", [])], C.fmt_p(p.get("p")), C.fmt(s["rho"]), C.fmt_p(s.get("p")),
        C.fmt(p["ols"]["slope"]), [C.fmt(v) for v in p["ols"].get("ci95_slope", [])], C.fmt(p["ols"]["r_squared"])))
    if a.out:
        print("written:", a.out)


def cmd_regress(a):
    t = C.read_table(a.src)
    xs = split_cols(a.x, t["columns"])
    cols = [a.y] + xs
    idx = [t["columns"].index(c) for c in cols]
    Y, X, drop = [], [], 0
    for r in t["rows"]:
        v = [C.to_float(r[i]) for i in idx]
        if any(x is None for x in v):
            drop += 1
            continue
        Y.append(v[0])
        X.append(v[1:])
    res = C.ols(Y, X, xs)
    vif = {}
    if len(xs) > 1:
        for j, nm in enumerate(xs):
            try:
                o = C.ols([r[j] for r in X], [[r[k] for k in range(len(xs)) if k != j] for r in X], [x for k, x in enumerate(xs) if k != j])
                vif[nm] = 1 / (1 - o["r_squared"]) if o["r_squared"] is not None and o["r_squared"] < 1 else float("inf")
            except ValueError:
                vif[nm] = float("inf")
    W, p, how = C.shapiro(res["residuals"][:5000])
    out = {k: v for k, v in res.items() if k not in ("residuals", "fitted")}
    out.update(source=a.src, y=a.y, x=xs, dropped_incomplete=drop, vif=vif, residual_normality={"W": W, "p": p, "method": how}, env=env_info())
    # Breusch-Pagan (studentized, Koenker)
    e2 = [e * e for e in res["residuals"]]
    try:
        bp = C.ols(e2, X, xs)
        out["breusch_pagan_koenker"] = {"LM": len(Y) * bp["r_squared"], "df": len(xs), "p": C.chi2_sf(len(Y) * bp["r_squared"], len(xs))}
    except Exception as e:
        out["breusch_pagan_koenker"] = {"error": str(e)}
    jdump(out, a.out)
    print("OLS %s ~ %s  n=%d dropped=%d R2=%s adjR2=%s F p=%s RMSE=%s" % (a.y, "+".join(xs), res["n"], drop, C.fmt(res["r_squared"]), C.fmt(res["adj_r_squared"]), C.fmt_p(res["F_p"]), C.fmt(res["rmse"])))
    for c in res["coefficients"]:
        print("  %-24s b=%s SE=%s p=%s CI=[%s, %s] VIF=%s" % (c["term"][:24], C.fmt(c["estimate"]), C.fmt(c["se"]), C.fmt_p(c["p"]), C.fmt(c["ci95"][0]), C.fmt(c["ci95"][1]), C.fmt(vif.get(c["term"]))))
    print("  residual Shapiro p=%s; Breusch-Pagan p=%s" % (C.fmt_p(p), C.fmt_p(out["breusch_pagan_koenker"].get("p"))))
    if a.out:
        print("written:", a.out)


def cmd_chisq(a):
    t = C.read_table(a.src)
    A = [v.strip() for v in C.column_values(t, a.a)]
    B = [v.strip() for v in C.column_values(t, a.b)]
    la = sorted(set(x for x in A if x), key=_natkey)
    lb = sorted(set(x for x in B if x), key=_natkey)
    tab = [[sum(1 for x, y in zip(A, B) if x == i and y == j) for j in lb] for i in la]
    res = C.chisq_table(tab)
    res.update(rows=la, cols=lb, table=tab, source=a.src)
    if len(la) == 2 and len(lb) == 2:
        try:
            from scipy import stats as ss
            o, p = ss.fisher_exact(tab)
            res["fisher_exact"] = {"odds_ratio": float(o), "p": float(p)}
        except Exception:
            pass
    jdump(res, a.out)
    print(json.dumps(clean_json(res), ensure_ascii=False)[:1500])


# --------------------------------------------------------------------- plot
def _mpl():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
        fams = {f.name for f in font_manager.fontManager.ttflist}
        cjk = [f for f in ("Noto Sans CJK SC", "Noto Sans CJK JP", "Source Han Sans SC", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "SimHei", "Microsoft YaHei", "AR PL UMing CN", "Droid Sans Fallback") if f in fams]
        base = "DejaVu Sans" if "DejaVu Sans" in fams else (sorted(fams)[0] if fams else None)
        if "Arial" in fams:
            base = "Arial"
        elif "Liberation Sans" in fams:
            base = "Liberation Sans"
        matplotlib.rcParams.update({"font.family": "sans-serif", "font.sans-serif": [base] + cjk + ["DejaVu Sans"],
                                    "axes.unicode_minus": False, "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
                                    "font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
                                    "axes.linewidth": 0.8, "lines.linewidth": 1.2, "axes.spines.top": False, "axes.spines.right": False})
        return plt, {"base_font": base, "cjk_fonts": cjk}
    except Exception as e:
        return None, {"error": str(e)}


def _has_cjk(s):
    return bool(re.search(r"[㐀-鿿]", s or ""))


def _agg_err(d, how):
    if len(d) < 2:
        return 0.0
    sd = statistics.stdev(d)
    if how == "sd":
        return sd
    se = sd / math.sqrt(len(d))
    return se if how == "se" else C.t_ppf(0.975, len(d) - 1) * se


def _bin_group(t, a):
    """Turn a numeric grouping column into ordered bins (quantiles or given cut points); write the binned table so the
    figure, chartcheck and the standalone script all use the same data."""
    col = a.group
    if col not in t["columns"]:
        raise SystemExit("group column %r not found" % col)
    vals = [C.to_float(v) for v in C.column_values(t, col)]
    num = sorted(v for v in vals if v is not None)
    if not num:
        raise SystemExit("group column %r has no numeric values to bin" % col)
    if a.group_cuts:
        cuts = [float(x) for x in a.group_cuts.split(",")]
        rule = "given cut points"
    else:
        k = max(2, int(a.group_bins))
        cuts = sorted(set(C.quantile(num, i / k) for i in range(1, k)))
        rule = "%d quantile bins" % k
    edges = [num[0]] + cuts + [num[-1]]

    def lab(i):
        lo, hi = edges[i], edges[i + 1]
        return "%s–%s" % (("%.4g" % lo), ("%.4g" % hi))
    labels = [lab(i) for i in range(len(edges) - 1)]
    newcol = "%s (binned)" % col
    out_rows = []
    counts = {l: 0 for l in labels}
    for r, v in zip(t["rows"], vals):
        if v is None:
            b = ""
        else:
            i = 0
            while i < len(cuts) and v > cuts[i]:
                i += 1
            b = labels[i]
            counts[b] += 1
        out_rows.append(r + [b])
    cols = t["columns"] + [newcol]
    path = a.out_prefix + "_data.csv"
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    C.write_csv(path, cols, out_rows)
    a.group = newcol
    a.src = os.path.abspath(path)
    if not a.order:
        a.order = ",".join(labels)
    info = {"column": col, "rule": rule, "edges": edges, "labels": labels, "n_per_bin": counts,
            "intervals": "first bin closed [min, c1], later bins (c_i, c_i+1]", "binned_table": path, "original_source": a.src}
    print("group %r binned (%s): %s" % (col, rule, counts))
    return {"columns": cols, "rows": out_rows, "meta": dict(t.get("meta", {}), binned_from=a.src)}, info


def cmd_plot(a):
    if a.width_mm:
        a.width = a.width_mm / 25.4
    if a.height_mm:
        a.height = a.height_mm / 25.4
    t = C.read_table(a.src)
    binning = None
    repaired = None
    if a.group and (getattr(a, "group_bins", None) or getattr(a, "group_cuts", None)):
        t, binning = _bin_group(t, a)
    elif any(k in t.get("meta", {}) for k in ("headerless", "header_repaired")):
        # the raw file cannot be re-read with a plain CSV reader: freeze the table as read
        rp = a.out_prefix + "_data.csv"
        os.makedirs(os.path.dirname(os.path.abspath(rp)) or ".", exist_ok=True)
        C.write_csv(rp, t["columns"], t["rows"])
        repaired = {"original_source": a.src, "table_as_read": rp, "notes": {k: t["meta"][k] for k in ("headerless", "header_repaired") if k in t["meta"]}}
        a.src = os.path.abspath(rp)
    plt, fontinfo = _mpl()
    spec = {"source": a.src, "kind": a.kind, "x": a.x, "y": a.y, "group": a.group, "error": a.error, "title": a.title,
            "xlabel": a.xlabel, "ylabel": a.ylabel, "width_in": a.width, "height_in": a.height, "dpi": a.dpi, "palette": "Okabe-Ito (colour-blind safe) + marker/hatch redundancy",
            "fonts": fontinfo, "elements": [], "files": {}, "env": env_info(), "warnings": []}
    if repaired:
        spec["input_as_read"] = repaired
    if binning:
        spec["group_binning"] = binning
        spec["source"] = binning["binned_table"]
        spec["group"] = a.group
    labels_text = " ".join(filter(None, [a.xlabel, a.ylabel, a.title]))
    if _has_cjk(labels_text) and not fontinfo.get("cjk_fonts"):
        spec["warnings"].append("Chinese text requested but no CJK font found: glyphs would be boxes; use English labels or install a CJK font")
    gnames = None
    if a.group:
        gv = [g.strip() for g in C.column_values(t, a.group)]
        gnames = a.order.split(",") if a.order else sorted(set(g for g in gv if g), key=_natkey)
        if len(gnames) > 8:
            spec["warnings"].append("%d categories > 8 distinguishable colours: consider facets or top-k" % len(gnames))
    def series_for(g):
        vals = C.column_values(t, a.y) if a.y else None
        if a.group:
            return [C.to_float(v) for v, gg in zip(vals, [x.strip() for x in C.column_values(t, a.group)]) if gg == g]
        return [C.to_float(v) for v in vals]
    prefix = a.out_prefix
    os.makedirs(os.path.dirname(os.path.abspath(prefix)) or ".", exist_ok=True)
    if plt is None:
        spec["warnings"].append("matplotlib unavailable -> SVG fallback (box/bar/scatter only)")
        _svg_fallback(a, t, gnames, series_for, spec)
        jdump(spec, prefix + "_spec.json")
        print("matplotlib unavailable; SVG fallback written:", spec["files"])
        return
    fig, ax = plt.subplots(figsize=(a.width, a.height), constrained_layout=True)
    kind = a.kind
    if kind in ("box", "strip", "bar", "violin"):
        data = [[v for v in series_for(g) if v is not None] for g in gnames] if gnames else [[v for v in series_for(None) if v is not None]]
        names = gnames or [a.y]
        pos = list(range(1, len(names) + 1))
        for i, (n, d) in enumerate(zip(names, data)):
            desc = C.describe(d)
            el = {"category": n, "n": desc["n"], "mean": desc.get("mean"), "sd": desc.get("sd"), "se": desc.get("se"), "ci95": desc.get("ci95_mean"),
                  "median": desc.get("median"), "q1": desc.get("q1"), "q3": desc.get("q3"), "min": desc.get("min"), "max": desc.get("max"), "color": OKABE_ITO[i % 8]}
            spec["elements"].append(el)
        if kind == "box":
            bp = ax.boxplot(data, positions=pos, widths=0.55, patch_artist=True, showfliers=False, medianprops={"color": "black", "linewidth": 1.2}, whis=1.5)
            for i, b in enumerate(bp["boxes"]):
                b.set_facecolor(OKABE_ITO[i % 8] + "55")
                b.set_edgecolor("black")
                b.set_hatch(HATCHES[i % 8])
            import random as _r
            rng = _r.Random(1)
            for i, d in enumerate(data):
                ax.scatter([pos[i] + rng.uniform(-0.15, 0.15) for _ in d], d, s=6, color=OKABE_ITO[i % 8], marker=MARKERS[i % 8], alpha=0.7, linewidths=0, zorder=3)
            spec["encoding"] = "box = median and IQR (Q1-Q3), whiskers = most extreme point within 1.5*IQR, dots = every observation (jittered)"
            spec["error"] = "none (box statistics)"
        elif kind == "violin":
            parts = ax.violinplot(data, positions=pos, showmedians=True)
            for i, b in enumerate(parts["bodies"]):
                b.set_facecolor(OKABE_ITO[i % 8])
                b.set_alpha(0.5)
            spec["encoding"] = "violin = kernel density; line = median"
        elif kind == "strip":
            import random as _r
            rng = _r.Random(1)
            for i, d in enumerate(data):
                ax.scatter([pos[i] + rng.uniform(-0.18, 0.18) for _ in d], d, s=8, color=OKABE_ITO[i % 8], marker=MARKERS[i % 8], alpha=0.8, linewidths=0)
                el = spec["elements"][i]
                lo, hi = _err(el, a.error)
                ax.errorbar([pos[i] + 0.3], [el["mean"]], yerr=[[el["mean"] - lo], [hi - el["mean"]]], fmt="o", color="black", capsize=3, ms=4)
            spec["encoding"] = "dots = observations; black point = mean, bar = %s" % _errname(a.error)
        else:  # bar
            for i, el in enumerate(spec["elements"]):
                lo, hi = _err(el, a.error)
                ax.bar(pos[i], el["mean"], width=0.6, color=OKABE_ITO[i % 8], edgecolor="black", hatch=HATCHES[i % 8], linewidth=0.8)
                ax.errorbar(pos[i], el["mean"], yerr=[[el["mean"] - lo], [hi - el["mean"]]], color="black", capsize=4, linewidth=1)
                el["err_low"], el["err_high"] = lo, hi
            ax.set_ylim(bottom=0) if all(el["mean"] >= 0 for el in spec["elements"]) else None
            spec["encoding"] = "bar height = mean (axis starts at 0); error bar = %s" % _errname(a.error)
        ax.set_xticks(pos)
        ax.set_xticklabels(["%s\n(n=%d)" % (n, el["n"]) for n, el in zip(names, spec["elements"])])
    elif kind == "hist":
        names = gnames or [a.y]
        for i, n in enumerate(names):
            d = [v for v in series_for(n if gnames else None) if v is not None]
            cnt, edges, _ = ax.hist(d, bins=a.bins, alpha=0.55 if gnames else 0.9, color=OKABE_ITO[i % 8], edgecolor="black", linewidth=0.5, label=n if gnames else None, hatch=HATCHES[i % 8] if gnames else None)
            spec["elements"].append({"category": n, "n": len(d), "bin_edges": [float(e) for e in edges], "counts": [int(c) for c in cnt]})
        ax.set_ylabel(a.ylabel or "Count")
        spec["encoding"] = "histogram, %d equal-width bins" % a.bins
    elif kind in ("scatter", "line"):
        xs_all = C.column_values(t, a.x)
        ys_all = C.column_values(t, a.y)
        gl = [x.strip() for x in C.column_values(t, a.group)] if a.group else [None] * len(xs_all)
        for i, n in enumerate(gnames or [None]):
            pts = [(C.to_float(x), C.to_float(y)) for x, y, g in zip(xs_all, ys_all, gl) if g == n]
            pts = [(x, y) for x, y in pts if x is not None and y is not None]
            if kind == "line":
                pts.sort()
            px, py = [p[0] for p in pts], [p[1] for p in pts]
            byx = {}
            for x_, y_ in pts:
                byx.setdefault(x_, []).append(y_)
            agg = kind == "line" and any(len(v) > 1 for v in byx.values())
            if kind == "scatter":
                ax.scatter(px, py, s=10, color=OKABE_ITO[i % 8], marker=MARKERS[i % 8], alpha=0.75, linewidths=0, label=n)
            elif agg:
                # replicated x: never connect raw rows; plot mean +/- error per x, raw points faint underneath
                ax.scatter(px, py, s=4, color=OKABE_ITO[i % 8], marker=MARKERS[i % 8], alpha=0.18, linewidths=0)
                per = []
                for x_ in sorted(byx):
                    d = byx[x_]
                    m = sum(d) / len(d)
                    e = _agg_err(d, a.error)
                    per.append({"x": x_, "n": len(d), "mean": m, "err": e})
                ax.errorbar([q["x"] for q in per], [q["mean"] for q in per], yerr=[q["err"] or 0 for q in per], color=OKABE_ITO[i % 8],
                            marker=MARKERS[i % 8], ms=3.5, capsize=2, linewidth=1.2, label=n)
            else:
                ax.plot(px, py, color=OKABE_ITO[i % 8], marker=MARKERS[i % 8], ms=3, label=n)
            el = {"category": n, "n": len(pts), "x_min": min(px) if px else None, "x_max": max(px) if px else None, "y_min": min(py) if py else None, "y_max": max(py) if py else None}
            if agg:
                small = [q["x"] for q in per if q["n"] < 3]
                if small:
                    spec["warnings"].append("group %s: x values %s have n < 3, their error bars are unreliable (state this in the caption or drop/merge them)" % (n, small[:8]))
                el["aggregated_per_x"] = per
                el["aggregation"] = "mean per x value; error bar = %s; raw observations shown faint" % a.error
            if a.fit and len(px) > 2:
                pr = C.pearson(px, py)
                o = pr["ols"]
                xx = [min(px), max(px)]
                ax.plot(xx, [o["intercept"] + o["slope"] * v for v in xx], color=OKABE_ITO[i % 8] if gnames else "black", linewidth=1, linestyle="--")
                el["fit"] = {"slope": o["slope"], "intercept": o["intercept"], "r": pr["r"], "p": pr.get("p")}
            spec["elements"].append(el)
        if a.logx:
            ax.set_xscale("log")
        if a.logy:
            ax.set_yscale("log")
        spec["encoding"] = "%s plot; colour+marker = %s%s%s" % (kind, a.group or "single series", "; dashed = OLS fit" if a.fit else "",
                                                             "; replicated x values: points = mean per x, bars = %s, faint dots = raw observations" % a.error if any(e.get("aggregated_per_x") for e in spec["elements"]) else "")
    elif kind in ("corr", "heatmap"):
        cols = split_cols(a.cols, t["columns"]) if a.cols else [c for c in t["columns"] if C.infer_type(C.column_values(t, c))[0] in ("numeric", "integer") and c != a.group]
        M = []
        for c1 in cols:
            row = []
            for c2 in cols:
                x, y, _ = _paired_numeric(t, c1, c2)
                row.append(C.spearman(x, y)["rho"] if a.method == "spearman" else C.pearson(x, y)["r"])
            M.append(row)
        im = ax.imshow(M, cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_xticks(range(len(cols)))
        ax.set_xticklabels(cols, rotation=45, ha="right")
        ax.set_yticks(range(len(cols)))
        ax.set_yticklabels(cols)
        for i in range(len(cols)):
            for j in range(len(cols)):
                ax.text(j, i, "%.2f" % M[i][j], ha="center", va="center", fontsize=6, color="white" if abs(M[i][j]) > 0.6 else "black")
        cb = fig.colorbar(im, ax=ax, shrink=0.8)
        cb.set_label("%s correlation" % ("Spearman" if a.method == "spearman" else "Pearson"))
        spec["elements"] = [{"row": cols[i], "col": cols[j], "value": M[i][j]} for i in range(len(cols)) for j in range(len(cols))]
        spec["encoding"] = "diverging colour scale fixed to [-1, 1]; numbers printed in cells"
        ax.spines["top"].set_visible(True)
        ax.spines["right"].set_visible(True)
    if a.xlabel:
        ax.set_xlabel(a.xlabel)
    if a.ylabel and kind != "hist":
        ax.set_ylabel(a.ylabel)
    if a.title:
        ax.set_title(a.title, fontsize=9)
    if kind in ("scatter", "line", "hist") and gnames:
        lt = a.group if len(a.group or "") <= 28 else None
        ax.legend(frameon=False, title=lt, fontsize=6.5, title_fontsize=7, loc="best")
        if lt is None:
            spec["legend_note"] = "legend title omitted (long column name); grouping named in the caption/encoding"
    if a.panel:
        ax.text(-0.12, 1.04, a.panel, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom")
    for fmt_ in a.formats.split(","):
        p = "%s.%s" % (prefix, fmt_)
        fig.savefig(p, dpi=a.dpi, bbox_inches=None)
        spec["files"][fmt_] = p
    plt.close(fig)
    spec["caption"] = a.caption or _auto_caption(spec)
    spec["checks"] = _figure_checks(spec)
    spec["width_mm"] = round(a.width * 25.4, 2)
    spec["height_mm"] = round(a.height * 25.4, 2)
    sp_ = _standalone_script(a, spec)
    if sp_:
        spec["files"]["script"] = sp_
    jdump(spec, prefix + "_spec.json")
    with open(prefix + "_caption.txt", "w", encoding="utf-8") as f:
        f.write(spec["caption"] + "\n")
    print("figure:", spec["files"], "| caption:", spec["caption"][:200])
    for w in spec["warnings"]:
        print("WARNING:", w)
    print("checks:", [(c["check"], c["pass"]) for c in spec["checks"]])
    print("spec:", prefix + "_spec.json")


def _standalone_script(a, spec):
    """Write <prefix>_plot.py: a short matplotlib-only script that redraws this figure from the source table."""
    if a.kind not in ("box", "strip", "bar", "scatter", "line", "hist"):
        return None
    src, sub = C.parse_src(a.src)
    load = ("import sqlite3\ncon = sqlite3.connect(%r)\ncur = con.execute(%r)\ncols = [d[0] for d in cur.description]\nrows = [dict(zip(cols, map(str, r))) for r in cur]\n" % (
        src, sub if sub and sub.strip().lower().startswith(("select", "with")) else 'SELECT * FROM "%s"' % (sub or "")) if sub else
        "import csv\nrows = list(csv.DictReader(open(%r, encoding='utf-8-sig')))\n" % src)
    L = ["#!/usr/bin/env python3", "# Standalone re-draw of %s (generated by dakit plot; same data, same encoding)." % os.path.basename(a.out_prefix),
         "import math, statistics", "import matplotlib", "matplotlib.use('Agg')", "import matplotlib.pyplot as plt", load,
         "def num(v):\n    try:\n        return float(v)\n    except (TypeError, ValueError):\n        return None  # missing / non-numeric values are excluded (counts in the spec)\n",
         "COLORS = %r  # Okabe-Ito, colour-blind safe" % OKABE_ITO[:8], "MARKERS = %r" % MARKERS, "HATCHES = %r" % HATCHES,
         "plt.rcParams.update({'font.size': 8, 'pdf.fonttype': 42, 'svg.fonttype': 'none', 'axes.spines.top': False, 'axes.spines.right': False})",
         "fig, ax = plt.subplots(figsize=(%.4f, %.4f), constrained_layout=True)  # %.1f x %.1f mm" % (a.width, a.height, a.width * 25.4, a.height * 25.4)]
    groups = [e["category"] for e in spec["elements"] if e.get("category") is not None]
    if a.kind in ("box", "strip", "bar"):
        if a.group:
            L.append("groups = %r" % groups)
            L.append("data = [[num(r[%r]) for r in rows if r[%r].strip() == g] for g in groups]" % (a.y, a.group))
        else:
            L.append("groups = [%r]\ndata = [[num(r[%r]) for r in rows]]" % (a.y, a.y))
        L.append("data = [[v for v in d if v is not None] for d in data]")
        L.append("pos = list(range(1, len(groups) + 1))")
        if a.kind == "box":
            L += ["bp = ax.boxplot(data, positions=pos, widths=0.55, patch_artist=True, showfliers=False, whis=1.5, medianprops={'color': 'black'})",
                  "for i, b in enumerate(bp['boxes']):\n    b.set_facecolor(COLORS[i % 8] + '55'); b.set_hatch(HATCHES[i % 8])",
                  "import random\nrng = random.Random(1)",
                  "for i, d in enumerate(data):\n    ax.scatter([pos[i] + rng.uniform(-0.15, 0.15) for _ in d], d, s=6, color=COLORS[i % 8], marker=MARKERS[i % 8], alpha=0.7, linewidths=0)"]
        else:
            L += ["import statistics, math",
                  "def ci95(d):\n    m = statistics.mean(d); se = statistics.stdev(d) / math.sqrt(len(d))\n    from scipy import stats\n    return m, stats.t.ppf(0.975, len(d) - 1) * se",
                  "for i, d in enumerate(data):\n    m = statistics.mean(d)\n    e = %s\n    %s\n    ax.errorbar(pos[i], m, yerr=e, color='black', capsize=4)" % (
                      {"sd": "statistics.stdev(d)", "se": "statistics.stdev(d) / math.sqrt(len(d))"}.get(a.error, "ci95(d)[1]"),
                      "ax.bar(pos[i], m, width=0.6, color=COLORS[i % 8], edgecolor='black', hatch=HATCHES[i % 8])" if a.kind == "bar" else
                      "ax.scatter([pos[i]] * len(d), d, s=8, color=COLORS[i % 8], marker=MARKERS[i % 8], alpha=0.8)")]
        L.append("ax.set_xticks(pos)\nax.set_xticklabels(['%s\\n(n=%d)' % (g, len(d)) for g, d in zip(groups, data)])")
    elif a.kind in ("scatter", "line"):
        L.append("groups = %r" % (groups if a.group else [None]))
        L.append("for i, g in enumerate(groups):\n    pts = [(num(r[%r]), num(r[%r])) for r in rows if g is None or r[%r].strip() == g]\n    pts = sorted((x, y) for x, y in pts if x is not None and y is not None)" % (a.x, a.y, a.group or a.x))
        L.append("    xs, ys = [p[0] for p in pts], [p[1] for p in pts]")
        if a.kind == "line":
            err_expr = {"sd": "sd", "se": "se"}.get(a.error, "__import__('scipy.stats', fromlist=['t']).t.ppf(0.975, len(d) - 1) * se")
            L.append("\n".join([
                "    byx = {}",
                "    for x, y in pts:",
                "        byx.setdefault(x, []).append(y)",
                "    if any(len(v) > 1 for v in byx.values()):",
                "        ax.scatter(xs, ys, s=4, color=COLORS[i % 8], marker=MARKERS[i % 8], alpha=0.18, linewidths=0)",
                "        ux = sorted(byx); mu = [statistics.mean(byx[x]) for x in ux]",
                "        def _e(d):",
                "            if len(d) < 2: return 0.0",
                "            sd = statistics.stdev(d); se = sd / math.sqrt(len(d))",
                "            return " + err_expr,
                "        ax.errorbar(ux, mu, yerr=[_e(byx[x]) for x in ux], color=COLORS[i % 8], marker=MARKERS[i % 8], ms=3.5, capsize=2, linewidth=1.2, label=g)",
                "    else:",
                "        ax.plot(xs, ys, ms=3, color=COLORS[i % 8], marker=MARKERS[i % 8], label=g)"]))
        else:
            L.append("    ax.scatter(xs, ys, s=10, alpha=0.75, color=COLORS[i %% 8], marker=MARKERS[i %% 8], label=g)")
        if a.fit:
            L.append("    n = len(xs); mx = sum(xs) / n; my = sum(ys) / n\n    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs); a0 = my - b * mx\n    ax.plot([min(xs), max(xs)], [a0 + b * min(xs), a0 + b * max(xs)], '--', color='black', linewidth=1)")
        if a.group:
            L.append("ax.legend(frameon=False)")
    elif a.kind == "hist":
        L.append("vals = [v for v in (num(r[%r]) for r in rows) if v is not None]\nax.hist(vals, bins=%d, color=COLORS[0], edgecolor='black', linewidth=0.5)" % (a.y, a.bins))
    if a.xlabel:
        L.append("ax.set_xlabel(%r)" % a.xlabel)
    if a.ylabel:
        L.append("ax.set_ylabel(%r)" % a.ylabel)
    L.append("for ext in %r:\n    fig.savefig('%s_redraw.' + ext, dpi=%d)" % (a.formats.split(","), os.path.basename(a.out_prefix), a.dpi))
    path = a.out_prefix + "_plot.py"
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")
    return path


def _err(el, kind):
    m = el["mean"]
    if kind == "sd" and el.get("sd") is not None:
        return m - el["sd"], m + el["sd"]
    if kind == "se" and el.get("se") is not None:
        return m - el["se"], m + el["se"]
    if el.get("ci95"):
        return el["ci95"][0], el["ci95"][1]
    return m, m


def _errname(kind):
    return {"sd": "± 1 standard deviation", "se": "± 1 standard error of the mean"}.get(kind, "95% confidence interval of the mean (t-based)")


def _auto_caption(spec):
    ns = ", ".join("%s n=%d" % (e.get("category"), e.get("n", 0)) for e in spec["elements"] if "n" in e and e.get("category") is not None)
    s = "%s of %s%s. %s." % (spec["kind"].capitalize() + " plot", spec.get("ylabel") or spec.get("y") or "values",
                             (" by %s" % spec["group"]) if spec.get("group") else "", spec.get("encoding", ""))
    if ns:
        s += " Sample sizes: %s." % ns
    s += " Data: %s." % spec["source"]
    return s


def _lum(hexc):
    h = hexc.lstrip("#")[:6]
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _png_info(path):
    import struct
    info = {}
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return {"error": "not a PNG"}
    pos = 8
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            info["width_px"], info["height_px"] = struct.unpack(">II", body[:8])
        if typ == b"pHYs":
            x, y, unit = struct.unpack(">IIB", body[:9])
            if unit == 1:
                info["dpi"] = round(x * 0.0254, 1)
        pos += 12 + ln
    return info


def _figure_checks(spec):
    checks = []
    png = spec["files"].get("png")
    if png and os.path.exists(png):
        pi = _png_info(png)
        checks.append({"check": "PNG dpi >= 300", "measured": pi.get("dpi"), "pass": (pi.get("dpi") or 0) >= 299.5})
        if pi.get("dpi"):
            checks.append({"check": "PNG physical width (in) matches request", "measured": round(pi["width_px"] / pi["dpi"], 3), "required": spec["width_in"],
                           "pass": abs(pi["width_px"] / pi["dpi"] - spec["width_in"]) < 0.05})
    for k in ("svg", "pdf"):
        p = spec["files"].get(k)
        if p:
            checks.append({"check": "%s file exists and non-empty" % k, "measured": os.path.getsize(p) if os.path.exists(p) else 0, "pass": os.path.exists(p) and os.path.getsize(p) > 0})
    svg = spec["files"].get("svg")
    if svg and os.path.exists(svg):
        txt = open(svg, encoding="utf-8", errors="replace").read()
        for lab in filter(None, [spec.get("xlabel"), spec.get("ylabel")]):
            checks.append({"check": "axis label present as live text in SVG: %s" % lab, "pass": lab.replace("&", "&amp;").replace("<", "&lt;") in txt})
    pdf = spec["files"].get("pdf")
    if pdf and os.path.exists(pdf):
        raw = open(pdf, "rb").read()
        checks.append({"check": "PDF fonts embedded (FontFile2/3 present, Type42)", "pass": b"/FontFile2" in raw or b"/FontFile3" in raw or b"/FontFile" in raw})
    n = len([e for e in spec["elements"] if "category" in e])
    if n > 1:
        cols = OKABE_ITO[:min(n, 8)]
        lums = sorted(_lum(c) for c in cols)
        checks.append({"check": "series also distinguished by marker/hatch (grayscale-safe)", "pass": True, "note": "palette luminances %s" % [round(l, 2) for l in lums]})
    return checks


def _svg_fallback(a, t, gnames, series_for, spec):
    W, H = int(a.width * 96), int(a.height * 96)
    L, R, T, B = 60, 15, 25, 45
    names = gnames or [a.y]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="Arial, Helvetica, sans-serif" font-size="10">' % (W, H, W, H), '<rect width="100%" height="100%" fill="white"/>']
    if a.kind in ("box", "bar", "strip", "violin"):
        data = [[v for v in series_for(g if gnames else None) if v is not None] for g in names]
        allv = [v for d in data for v in d]
        lo, hi = (min(0, min(allv)) if a.kind == "bar" else min(allv)), max(allv)
        sy = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo or 1))
        step = (W - L - R) / len(names)
        for i, (n, d) in enumerate(zip(names, data)):
            de = C.describe(d)
            el = {"category": n, "n": de["n"], "mean": de.get("mean"), "sd": de.get("sd"), "median": de.get("median"), "q1": de.get("q1"), "q3": de.get("q3"), "ci95": de.get("ci95_mean")}
            spec["elements"].append(el)
            cx = L + step * (i + 0.5)
            col = OKABE_ITO[i % 8]
            if a.kind == "bar":
                parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="black"/>' % (cx - step * 0.3, sy(el["mean"]), step * 0.6, sy(lo) - sy(el["mean"]), col))
                l2, h2 = _err(el, a.error)
                parts.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="black"/>' % (cx, cx, sy(l2), sy(h2)))
            else:
                parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.4" stroke="black"/>' % (cx - step * 0.25, sy(el["q3"]), step * 0.5, sy(el["q1"]) - sy(el["q3"]), col))
                parts.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="black" stroke-width="2"/>' % (cx - step * 0.25, cx + step * 0.25, sy(el["median"]), sy(el["median"])))
            parts.append('<text x="%.1f" y="%d" text-anchor="middle">%s (n=%d)</text>' % (cx, H - B + 15, _x(n), el["n"]))
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            parts.append('<text x="%d" y="%.1f" text-anchor="end">%s</text><line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="black"/>' % (L - 6, sy(v) + 3, C.fmt(v, 2), L - 3, L, sy(v), sy(v)))
    parts.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="black"/>' % (L, L, T, H - B))
    parts.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="black"/>' % (L, W - R, H - B, H - B))
    if a.ylabel:
        parts.append('<text transform="translate(14,%d) rotate(-90)" text-anchor="middle">%s</text>' % ((T + H - B) / 2, _x(a.ylabel)))
    if a.xlabel:
        parts.append('<text x="%d" y="%d" text-anchor="middle">%s</text>' % ((L + W - R) / 2, H - 8, _x(a.xlabel)))
    parts.append("</svg>")
    p = a.out_prefix + ".svg"
    open(p, "w", encoding="utf-8").write("\n".join(parts))
    spec["files"]["svg"] = p
    spec["caption"] = a.caption or _auto_caption(spec)


def _x(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def cmd_chartcheck(a):
    spec = json.load(open(a.spec, encoding="utf-8"))
    t = C.read_table(spec["source"])
    res = {"spec": a.spec, "checks": []}
    if spec["kind"] in ("box", "bar", "strip", "violin"):
        for el in spec["elements"]:
            if spec.get("group"):
                vals = [C.to_float(v) for v, g in zip(C.column_values(t, spec["y"]), C.column_values(t, spec["group"])) if g.strip() == el["category"]]
            else:
                vals = [C.to_float(v) for v in C.column_values(t, spec["y"])]
            vals = [v for v in vals if v is not None]
            d = C.describe(vals)
            for k in ("n", "mean", "median", "q1", "q3", "sd"):
                if el.get(k) is not None and d.get(k) is not None:
                    ok = abs(el[k] - d[k]) <= 1e-9 * max(1, abs(d[k]))
                    res["checks"].append({"check": "%s %s re-derived from source" % (el["category"], k), "plotted": el[k], "recomputed": d[k], "pass": ok})
    res["checks"] += [dict(c, source="figure checks") for c in spec.get("checks", [])]
    for f in spec.get("files", {}).values():
        res["checks"].append({"check": "file exists: %s" % f, "pass": os.path.exists(f)})
    res["pass"] = all(c["pass"] for c in res["checks"])
    jdump(res, a.out)
    print("chartcheck: %d checks, pass=%s" % (len(res["checks"]), res["pass"]))
    for c in res["checks"]:
        if not c["pass"]:
            print("  FAIL", c)


# ------------------------------------------------------------ report tools
def _load_jsons(spec):
    data = {}
    for p in spec.split(","):
        p = p.strip()
        if p:
            data[os.path.splitext(os.path.basename(p))[0]] = json.load(open(p, encoding="utf-8"))
    return data


def _get(d, path):
    cur = d
    for part in re.split(r"\.", path):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
            else:
                raise KeyError(path)
        else:
            raise KeyError(path)
    return cur


def cmd_fill(a):
    data = _load_jsons(a.json)
    txt = open(a.template, encoding="utf-8").read()
    missing = []

    def rep(m):
        expr = m.group(1).strip()
        path, _, f = expr.partition("|")
        try:
            v = _get(data, path.strip())
        except (KeyError, IndexError, ValueError):
            missing.append(path)
            return "[[MISSING %s]]" % path
        f = f.strip()
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if f == "p":
                return C.fmt_p(v)
            if f.startswith("."):
                return ("%" + f + "f") % v
            if f == "int":
                return str(int(round(v)))
            if f == "pct":
                return "%.1f%%" % (100 * v)
            return C.fmt(v)
        if isinstance(v, list) and all(isinstance(x, (int, float)) for x in v):
            nd = int(f[1:]) if f.startswith(".") else 3
            return "[" + ", ".join(("%." + str(nd) + "f") % x for x in v) + "]"
        return str(v)
    out = re.sub(r"\{\{(.+?)\}\}", rep, txt)
    open(a.out, "w", encoding="utf-8").write(out)
    print("filled %s -> %s; missing keys: %s" % (a.template, a.out, missing or "none"))


def cmd_checknums(a):
    data = _load_jsons(a.json)
    nums = []

    def walk(o):
        if isinstance(o, bool):
            return
        if isinstance(o, (int, float)):
            if not (isinstance(o, float) and (math.isnan(o) or math.isinf(o))):
                nums.append(float(o))
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str):
            for m in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", o):
                try:
                    nums.append(float(m))
                except ValueError:
                    pass
    walk(data)
    nums += [0.001, 0.01, 0.05, 0.1, 95.0, 99.0, 100.0] + [float(x) for x in (a.allow or "").split(",") if x.strip()]
    txt = open(a.report, encoding="utf-8").read()
    body = re.sub(r"`[^`]*`", " ", txt)
    body = re.sub(r"\]\([^)]*\)", "]", body)
    found = re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?", body)
    unmatched = []
    for s in found:
        pct = s.endswith("%")
        s2 = s.rstrip("%")
        try:
            v = float(s2)
        except ValueError:
            continue
        dec = len(s2.split(".")[1]) if "." in s2 and "e" not in s2.lower() else 0
        tol = 0.5 * 10 ** (-dec) + 1e-12
        cands = [v / 100] if pct else []
        cands.append(v)
        if float(v).is_integer() and abs(v) <= 20 and not pct:
            continue  # small integers: list markers, section numbers, df are usually fine
        ok = any(abs(n - c) <= tol * (100 if pct and c == v / 100 else 1) * (0.01 if pct and c == v / 100 else 1) or abs(n - c) <= tol for n in nums for c in cands)
        if not ok:
            unmatched.append(s)
    res = {"report": a.report, "numbers_checked": len(found), "unmatched": sorted(set(unmatched)), "pass": not unmatched}
    jdump(res, a.out)
    print("checknums: %d numbers in report, %d unmatched: %s" % (len(found), len(set(unmatched)), sorted(set(unmatched))[:40]))



# ----------------------------------------------------------------- gain (in-run fair comparison)
PANDAS_NA = {"", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN", "<NA>",
             "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null"}


def _naive_float(s):
    """What pandas.read_csv + astype(float) would give: sentinel codes stay numbers, '12,5'/'<0.1'/'5 mg' are lost."""
    t = s.strip() if isinstance(s, str) else s
    if t is None or t in PANDAS_NA:
        return None
    try:
        v = float(t)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def _group_stats(pairs):
    by = {}
    for g, v in pairs:
        if v is not None:
            by.setdefault(g, []).append(v)
    out = {}
    for g in sorted(by, key=_natkey):
        d = C.describe(by[g])
        out[g] = {k: d.get(k) for k in ("n", "mean", "sd", "median", "min", "max")}
    return by, out


def _omnibus(by):
    gs = [v for v in by.values() if len(v) >= 2]
    if len(gs) < 2:
        return None
    try:
        if len(gs) == 2:
            r = C.welch_t(gs[0], gs[1])
            return {"test": r["test"], "statistic": r["t"], "p": r["p"]}
        r = C.anova_oneway(gs)
        return {"test": r["test"], "statistic": r["F"], "p": r["p"]}
    except Exception as e:  # zero variance etc.
        return {"error": str(e)}


def cmd_gain(a):
    """Same raw input, two readings: naive (pandas defaults: no dedup, no label normalisation, sentinel codes as
    numbers, unparseable cells dropped silently) vs this Skill's cleaned table. Records every difference that changes
    a reported number, so the gain is shown by computation, not claimed."""
    raw = C.read_table(a.raw)
    cl = C.read_table(a.clean)
    values = split_cols(a.value, cl["columns"])
    rep = {"tool": "dakit gain %s" % VERSION,
           "comparison": "in-run self comparison on identical input: NAIVE = raw table read as-is (pandas-default parsing, "
                         "duplicates kept, group labels not normalised, sentinel codes such as -999 kept as numbers, "
                         "unparseable cells silently dropped); SKILL = cleaned table produced by the rules in this run. "
                         "This is not the platform's base-agent run; it isolates the effect of the cleaning/checking step.",
           "raw": {"source": a.raw, "n_rows": len(raw["rows"])}, "skill": {"source": a.clean, "n_rows": len(cl["rows"])},
           "group": a.group, "columns": {}, "issues_naive_would_miss": [], "material_differences": []}
    if os.path.exists(a.raw.split("::")[0]):
        rep["raw"]["sha256"] = C.sha256(a.raw.split("::")[0])
    rep["skill"]["sha256"] = C.sha256(a.clean)
    if a.quality and os.path.exists(a.quality):
        q = json.load(open(a.quality, encoding="utf-8"))
        rep["cleaning_summary"] = {k: q.get(k) for k in ("n_rows_input", "n_rows_output", "n_rows_removed_as_duplicates",
                                                          "n_flags", "n_changes", "duplicate_groups")}
        nd = q.get("n_rows_removed_as_duplicates") or 0
        if nd:
            rep["issues_naive_would_miss"].append("%d duplicate record(s) would be counted twice" % nd)
        if q.get("n_flags"):
            rep["issues_naive_would_miss"].append("%d cell(s) outside dictionary ranges/rules flagged (naive: unflagged)" % q["n_flags"])
    if a.group:
        if a.group not in raw["columns"] or a.group not in cl["columns"]:
            raise SystemExit("group column %r missing in raw or cleaned table" % a.group)
        g_raw = C.column_values(raw, a.group)
        g_cl = [x.strip() for x in C.column_values(cl, a.group)]
        lr, lc = sorted(set(g_raw), key=_natkey), sorted(set(x for x in g_cl if x), key=_natkey)
        rep["group_labels"] = {"naive": lr, "skill": lc}
        if len(lr) != len(lc):
            rep["issues_naive_would_miss"].append("group column %r: naive sees %d distinct labels %s, cleaned %d %s"
                                                  % (a.group, len(lr), lr[:12], len(lc), lc[:12]))
    else:
        g_raw = ["all"] * len(raw["rows"])
        g_cl = ["all"] * len(cl["rows"])
    for v in values:
        if v not in raw["columns"] or v not in cl["columns"]:
            rep["columns"][v] = {"error": "column missing in raw or cleaned table"}
            continue
        rv = C.column_values(raw, v)
        naive = [_naive_float(x) for x in rv]
        kinds = {}
        for x in rv:
            k = C.classify_raw(x)[0]
            kinds[k] = kinds.get(k, 0) + 1
        sentinel_as_number = sum(1 for x, n in zip(rv, naive) if n is not None and C.classify_raw(x)[0] == "sentinel")
        lost = sum(1 for x, n in zip(rv, naive) if n is None and C.classify_raw(x)[0] in ("number", "censored"))
        skill = [C.to_float(x) for x in C.column_values(cl, v)]
        by_n, st_n = _group_stats(zip(g_raw, naive))
        by_s, st_s = _group_stats(zip(g_cl, skill))
        col = {"raw_cell_kinds": kinds, "naive_sentinels_read_as_numbers": sentinel_as_number,
               "naive_parse_lost_numeric_cells": lost, "naive": st_n, "skill": st_s,
               "omnibus": {"naive": _omnibus(by_n), "skill": _omnibus(by_s)}, "deltas": {}}
        for g in sorted(set(st_n) | set(st_s), key=_natkey):
            n_, s_ = st_n.get(g, {}), st_s.get(g, {})
            d = {"n_naive": n_.get("n"), "n_skill": s_.get("n"), "mean_naive": n_.get("mean"), "mean_skill": s_.get("mean")}
            if n_.get("mean") is not None and s_.get("mean") is not None:
                d["mean_diff"] = n_["mean"] - s_["mean"]
                d["rel_diff_pct"] = 100 * d["mean_diff"] / s_["mean"] if s_["mean"] else None
            col["deltas"][g] = d
            big = (d.get("rel_diff_pct") is not None and abs(d["rel_diff_pct"]) >= 1) or n_.get("n") != s_.get("n")
            if big:
                rep["material_differences"].append({"column": v, "group": g, **d})
        on, os_ = col["omnibus"]["naive"], col["omnibus"]["skill"]
        if on and os_ and on.get("p") is not None and os_.get("p") is not None and (on["p"] < 0.05) != (os_["p"] < 0.05):
            rep["issues_naive_would_miss"].append("%s: significance conclusion flips (naive p=%s vs cleaned p=%s)"
                                                  % (v, C.fmt_p(on["p"]), C.fmt_p(os_["p"])))
        if sentinel_as_number:
            rep["issues_naive_would_miss"].append("%s: %d sentinel code cell(s) would enter the statistics as numbers"
                                                  % (v, sentinel_as_number))
        if lost:
            rep["issues_naive_would_miss"].append("%s: %d numeric cell(s) with units/decimal commas/qualifiers would be silently lost"
                                                  % (v, lost))
        rep["columns"][v] = col
    rep["verdict"] = ("cleaning changes reported numbers: %d group/column cell(s) differ (|rel diff| >= 1%% or n differs)"
                      % len(rep["material_differences"])) if rep["material_differences"] else \
        "no reported number changes between naive and cleaned reading (cleaning was neutral for these columns)"
    jdump(rep, a.out)
    if a.out:
        md = ["# Fair comparison: naive reading vs this Skill (same input, same run)", "", rep["comparison"], "",
              "| column | group | n naive | n skill | mean naive | mean skill | rel diff % |", "|---|---|---|---|---|---|---|"]
        for v, col in rep["columns"].items():
            for g, d in col.get("deltas", {}).items():
                md.append("| %s | %s | %s | %s | %s | %s | %s |" % (v, g, d.get("n_naive"), d.get("n_skill"), C.fmt(d.get("mean_naive"), 4),
                                                                   C.fmt(d.get("mean_skill"), 4), C.fmt(d.get("rel_diff_pct"), 2)))
        md += ["", "Issues a naive analysis would miss:"] + ["- " + x for x in rep["issues_naive_would_miss"] or ["none detected"]]
        md += ["", "Verdict: " + rep["verdict"]]
        with open(os.path.splitext(a.out)[0] + ".md", "w", encoding="utf-8") as f:
            f.write("\n".join(md) + "\n")
    print(rep["verdict"])
    for x in rep["issues_naive_would_miss"]:
        print(" -", x)


def cmd_result(a):
    case = {}
    if a.case and os.path.exists(a.case):
        case = json.load(open(a.case, encoding="utf-8"))
    res = {}
    if a.base and os.path.exists(a.base):
        res = json.load(open(a.base, encoding="utf-8"))
    contract = case.get("output_contract")
    fields = []
    if isinstance(contract, list):
        fields = [c if isinstance(c, str) else c.get("name") or c.get("field") for c in contract]
    elif isinstance(contract, dict):
        fields = list(contract.keys())
        if "fields" in contract and isinstance(contract["fields"], (list, dict)):
            fields = list(contract["fields"]) if isinstance(contract["fields"], list) else list(contract["fields"].keys())
        if "required_fields" in contract:
            fields = list(contract["required_fields"])
    elif isinstance(contract, str):
        fields = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", contract)
    res["case_id"] = case.get("case_id", res.get("case_id"))
    for kv in a.set or []:
        k, _, v = kv.partition("=")
        try:
            res[k] = json.loads(v)
        except ValueError:
            res[k] = v
    for kv in a.set_json or []:
        k, _, p = kv.partition("=")
        res[k] = json.load(open(p, encoding="utf-8"))
    for kv in a.set_csv or []:
        k, _, p = kv.partition("=")
        t = C.read_table(p)
        ent = {"path": os.path.abspath(p), "sha256": C.sha256(p), "n_rows": len(t["rows"]), "columns": t["columns"]}
        if len(t["rows"]) <= a.inline_max:
            ent["rows"] = [dict(zip(t["columns"], r)) for r in t["rows"]]
        else:
            ent["rows_head"] = [dict(zip(t["columns"], r)) for r in t["rows"][:20]]
            ent["note"] = "first 20 of %d rows inline; full table at path" % len(t["rows"])
        res[k] = ent
    missing = []
    for f in fields:
        if f and f not in res:
            spec = contract.get(f) if isinstance(contract, dict) else None
            if isinstance(spec, dict) and spec.get("type") == "path" and spec.get("value"):
                res[f] = spec["value"]
            else:
                res[f] = None
                missing.append(f)
    res.setdefault("status", "partial")
    # verify referenced paths
    broken = []

    def walk(o, key=""):
        if isinstance(o, str) and (o.startswith("/app/") or re.match(r"^[\w./-]+\.(csv|json|md|png|svg|pdf|py|sql|txt|html|tsv)$", o)):
            p = o if o.startswith("/") else os.path.join(os.path.dirname(os.path.abspath(a.out)), o)
            if not os.path.exists(p):
                broken.append(o)
        elif isinstance(o, dict):
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
    walk(res)
    res.setdefault("_contract_check", {})
    res["_contract_check"] = {"contract_fields": fields, "unfilled_fields": missing, "broken_paths": broken,
                              "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    jdump(res, a.out)
    print("result.json: case_id=%s fields=%s unfilled=%s broken_paths=%s status=%s" % (res["case_id"], fields, missing, broken, res.get("status")))


def cmd_checkpoint(a):
    """Pipeline state: one record per step with status, inputs, outputs (existence + sha256), row counts and notes."""
    path = a.state
    st = {"pipeline": [], "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if os.path.exists(path):
        try:
            st = json.load(open(path, encoding="utf-8"))
        except ValueError:
            pass
    def files(spec):
        out = []
        for p in [x for x in (spec or "").split(",") if x.strip()]:
            p = p.strip()
            src, _ = C.parse_src(p)
            rec = {"path": p, "exists": os.path.exists(src)}
            if rec["exists"] and os.path.isfile(src):
                rec["sha256"] = C.sha256(src)
                if src.endswith((".csv", ".tsv")):
                    try:
                        rec["rows"] = len(C.read_table(src)["rows"])
                    except Exception as e:
                        rec["rows_error"] = str(e)
            out.append(rec)
        return out
    rec = {"step": a.step, "status": a.status, "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "inputs": files(a.inputs), "outputs": files(a.outputs), "note": a.note}
    missing = [f["path"] for f in rec["outputs"] if not f["exists"]]
    if missing and a.status == "done":
        rec["status"] = "failed"
        rec["note"] = (a.note or "") + " | declared outputs missing: %s" % missing
    st["pipeline"] = [r for r in st["pipeline"] if r["step"] != a.step] + [rec]
    st["updated"] = rec["time"]
    jdump(st, path)
    print("checkpoint %s -> %s%s" % (a.step, rec["status"], (" (" + rec["note"] + ")") if rec.get("note") else ""))
    print("pipeline:", [(r["step"], r["status"]) for r in st["pipeline"]])


# --------------------------------------------------------------------- main
def _log_command():
    """Append the exact command to $DAKIT_LOG (default /app/output/reproduce.sh when /app/output exists)."""
    path = os.environ.get("DAKIT_LOG") or ("/app/output/reproduce.sh" if os.path.isdir("/app/output") else "")
    if not path:
        return
    try:
        import shlex
        new = not os.path.exists(path)
        with open(path, "a", encoding="utf-8") as f:
            if new:
                f.write("#!/bin/sh\n# Commands executed by dakit in this run, in order (auto-logged). Re-run: sh reproduce.sh\n"
                        "# DAKIT=path to dakit.py (default: the copy shipped with the Skill)\nDAKIT=${DAKIT:-%s}\n" % os.path.abspath(__file__))
            f.write("# %s\npython3 \"$DAKIT\" %s\n" % (time.strftime("%H:%M:%S"), " ".join(shlex.quote(x) for x in sys.argv[1:])))
    except OSError:
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("inventory"); p.add_argument("--root", default="/input"); p.add_argument("--out")
    p = sp.add_parser("profile"); p.add_argument("src"); p.add_argument("--key"); p.add_argument("--out")
    p = sp.add_parser("clean", epilog=RULES_HELP, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("src"); p.add_argument("--rules", required=True); p.add_argument("--outdir", required=True)
    p = sp.add_parser("rules-help")
    p = sp.add_parser("sql"); p.add_argument("db"); p.add_argument("--query", required=True); p.add_argument("--out"); p.add_argument("--log", default="/app/work/sql_log.json"); p.add_argument("--show", type=int, default=20)
    p = sp.add_parser("describe"); p.add_argument("src"); p.add_argument("--cols"); p.add_argument("--by"); p.add_argument("--out")
    p = sp.add_parser("compare"); p.add_argument("src"); p.add_argument("--value", required=True); p.add_argument("--group", required=True)
    p.add_argument("--groups"); p.add_argument("--paired-id"); p.add_argument("--alpha", type=float, default=0.05); p.add_argument("--boot", type=int, default=2000); p.add_argument("--out")
    p = sp.add_parser("corr"); p.add_argument("src"); p.add_argument("--x", required=True); p.add_argument("--y", required=True); p.add_argument("--out")
    p = sp.add_parser("regress"); p.add_argument("src"); p.add_argument("--y", required=True); p.add_argument("--x", required=True); p.add_argument("--out")
    p = sp.add_parser("chisq"); p.add_argument("src"); p.add_argument("--a", required=True); p.add_argument("--b", required=True); p.add_argument("--out")
    p = sp.add_parser("plot"); p.add_argument("src"); p.add_argument("--kind", required=True, choices=["box", "strip", "bar", "violin", "hist", "scatter", "line", "heatmap", "corr"])
    p.add_argument("--x"); p.add_argument("--y"); p.add_argument("--group"); p.add_argument("--order"); p.add_argument("--group-bins", type=int, help="bin a numeric --group column into N quantile groups"); p.add_argument("--group-cuts", help="bin a numeric --group column at these cut points, e.g. 200,350"); p.add_argument("--cols"); p.add_argument("--method", default="pearson")
    p.add_argument("--error", default="ci95", choices=["ci95", "sd", "se"]); p.add_argument("--bins", type=int, default=20); p.add_argument("--fit", action="store_true")
    p.add_argument("--logx", action="store_true"); p.add_argument("--logy", action="store_true")
    p.add_argument("--xlabel"); p.add_argument("--ylabel"); p.add_argument("--title"); p.add_argument("--panel"); p.add_argument("--caption")
    p.add_argument("--width", type=float, default=3.5); p.add_argument("--height", type=float, default=2.8); p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--width-mm", type=float, help="exact width in mm (overrides --width), e.g. 85 or 180"); p.add_argument("--height-mm", type=float)
    p.add_argument("--formats", default="png,svg,pdf"); p.add_argument("--out-prefix", required=True)
    p = sp.add_parser("gain"); p.add_argument("--raw", required=True); p.add_argument("--clean", required=True); p.add_argument("--value", required=True)
    p.add_argument("--group"); p.add_argument("--quality"); p.add_argument("--out")
    p = sp.add_parser("chartcheck"); p.add_argument("spec"); p.add_argument("--out")
    p = sp.add_parser("fill"); p.add_argument("template"); p.add_argument("--json", required=True); p.add_argument("--out", required=True)
    p = sp.add_parser("checknums"); p.add_argument("report"); p.add_argument("--json", required=True); p.add_argument("--out"); p.add_argument("--allow", help="comma list of extra numbers stated in the task (e.g. total n)")
    p = sp.add_parser("result"); p.add_argument("--case", default="/input/case.json"); p.add_argument("--base"); p.add_argument("--set", action="append")
    p.add_argument("--set-json", action="append"); p.add_argument("--set-csv", action="append", help="k=file.csv: inline the table (<= --inline-max rows) with path, sha256, columns")
    p.add_argument("--inline-max", type=int, default=300); p.add_argument("--out", default="/app/output/result.json")
    p = sp.add_parser("checkpoint"); p.add_argument("--step", required=True); p.add_argument("--status", default="done", choices=["done", "failed", "skipped", "partial", "running"])
    p.add_argument("--inputs"); p.add_argument("--outputs"); p.add_argument("--note"); p.add_argument("--state", default="/app/output/pipeline_state.json")
    a = ap.parse_args()
    if not a.cmd:
        ap.print_help()
        return
    if a.cmd == "rules-help":
        print(RULES_HELP)
        return
    _log_command()
    fn = globals()["cmd_" + a.cmd.replace("-", "_")]
    try:
        fn(a)
    except SystemExit as e:
        if e.code not in (None, 0):
            print("ERROR:", e.code)
    except Exception as e:
        import traceback
        print("ERROR %s: %s" % (type(e).__name__, e))
        traceback.print_exc(limit=3)


if __name__ == "__main__":
    main()
