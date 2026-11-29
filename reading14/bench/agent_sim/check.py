#!/usr/bin/env python3
"""Content checks for the 阅读14 mock cases (our own ground truth, not the official whiteboard).

  RDFPY=/path/to/python-with-rdflib python3 check.py runs/<tag>
Both conditions are judged on the same things: result.json + every .json/.jsonl/.csv/.md/.trig/.jsonld the
agent wrote under /app/output (the parser's parsed/ folder excluded).
"""
import json, os, re, subprocess, sys
from collections import defaultdict

SIM = os.path.dirname(os.path.abspath(__file__))
RDFPY = os.environ.get("RDFPY")


def fold(s):
    return re.sub(r"[^0-9a-z]+", "", (s or "").lower().replace("−", "-"))


_SRC = {}


def source_text(case_id):
    if case_id in _SRC:
        return _SRC[case_id]
    d = os.path.join(SIM, "cases", case_id)
    txt = ""
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if f.endswith(".pdf"):
            txt += subprocess.run(["pdftotext", p, "-"], capture_output=True, text=True).stdout
        elif f == "material.json":
            txt += " ".join(x["text"] for x in json.load(open(p))["paragraphs"])
    _SRC[case_id] = fold(txt)
    return _SRC[case_id]


def load(run):
    out = os.path.join(run, "output")
    parts, res, files = [], {}, []
    p = os.path.join(out, "result.json")
    if os.path.exists(p):
        txt = open(p, encoding="utf-8", errors="replace").read()
        parts.append(txt)
        try:
            res = json.loads(txt)
        except Exception:
            res = {}
    for dp, dn, fn in os.walk(out):
        rel = dp.replace(out, "", 1)
        if rel.startswith("/parsed"):
            continue
        for f in fn:
            files.append(os.path.join(dp, f))
            if f != "result.json" and f.endswith((".md", ".json", ".jsonl", ".csv", ".trig", ".jsonld", ".ttl", ".nq")):
                parts.append(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()[:600000])
    return res, "\n".join(parts), files


def J(r, k):
    return json.dumps(r.get(k), ensure_ascii=False) if r.get(k) is not None else ""


def items(v):
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        for k in ("items", "assertions", "nanopublications", "claims", "verdicts", "value", "list"):
            if isinstance(v.get(k), list):
                return v[k]
        vals = list(v.values())
        if vals and all(isinstance(x, dict) for x in vals):
            return vals
    return []


def stmt(x):
    if not isinstance(x, dict):
        return str(x)
    for k in ("statement", "claim", "assertion_text", "text", "st", "assertion", "label", "proposition"):
        v = x.get(k)
        if isinstance(v, str) and v.strip():
            return v
        if isinstance(v, dict):
            s = stmt(v)
            if s:
                return s
    return ""


def quotes(o, out=None):
    out = [] if out is None else out
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, str) and re.search(r"^(quote|exact|snippet|excerpt|evidence_text|span_text|text|source_text|evidence_quote|original_text|verbatim|sentence)$", k, re.I) and len(v) >= 15:
                out.append(v)
            else:
                quotes(v, out)
    elif isinstance(o, list):
        for x in o:
            quotes(x, out)
    return out


def quote_ratio(res, case_id):
    qs = quotes(res)
    if not qs:
        return 0.0, 0
    src = source_text(case_id)
    ok = sum(1 for q in qs if fold(q) and (fold(q) in src or ("|" in q and all(fold(x) in src for x in q.split("|") if fold(x)))))
    return ok / len(qs), len(qs)


def atomic_ratio(lst):
    st = [stmt(x) for x in lst]
    st = [s for s in st if s]
    if not st:
        return 0.0
    good = 0
    for s in st:
        w = len(re.findall(r"\S+", s))
        nums = set(re.findall(r"\d+(?:\.\d+)?", s)) - {"2014", "2015", "2016", "2017"}
        if w <= 40 and len(nums) <= 3 and not re.search(r"\brespectively\b|;", s):
            good += 1
    return good / len(st)


def rdf_ok(files, ext, fmt):
    fs = [f for f in files if f.endswith(ext)]
    if not fs or not RDFPY:
        return False
    for f in fs:
        r = subprocess.run([RDFPY, "-c", "import rdflib,sys;d=rdflib.Dataset();d.parse(sys.argv[1],format=sys.argv[2]);"
                                         "n=len(list(d.quads()));print(n);sys.exit(0 if n>20 else 1)", f, fmt], capture_output=True, text=True)
        if r.returncode == 0:
            return True
    return False


def num_sep(lst, nums):
    """each number appears in some assertion, and no single assertion carries all of them."""
    st = [json.dumps(x, ensure_ascii=False) for x in lst]
    if not all(any(n in s for s in st) for n in nums):
        return False
    return not any(all(n in stmt(x) for n in nums) for x in lst)


def verdict_of(lst, cid):
    for x in lst:
        s = json.dumps(x, ensure_ascii=False)
        if re.search(r'"%s"' % cid, s) or (isinstance(x, dict) and str(x.get("id") or x.get("claim_id")) == cid):
            v = ""
            for k in ("verdict", "judgement", "judgment", "label", "status", "result", "decision", "vd"):
                if isinstance(x, dict) and isinstance(x.get(k), str):
                    v = x[k]
                    break
            return (v or s).lower()
    return ""


V = {"C1": r"^supported|\"supported", "C2": r"^supported|\"supported", "C3": r"contradict|not_supported|refut|false",
     "C4": r"^supported|\"supported", "C5": r"contradict|not_supported|refut|false", "C6": r"^supported|\"supported",
     "C7": r"^supported|\"supported", "C8": r"not_found|not found|cannot|no evidence|未找到|unverifiable",
     "C9": r"partial|not_supported|hypothes|cannot"}

CHECKS = {
    "sim-a-attention-abstract": [
        (">=8 assertions", lambda r, b, f, c: len(items(r.get("assertions"))) >= 8),
        ("atomic >=85%", lambda r, b, f, c: atomic_ratio(items(r.get("assertions"))) >= 0.85),
        ("28.4 & 41.8 separate", lambda r, b, f, c: num_sep(items(r.get("assertions")), ["28.4", "41.8"])),
        ("conditions kept (3.5 days / single-model)", lambda r, b, f, c: re.search(r"3\.5 days|single[- ]model", J(r, "assertions"), re.I) is not None),
        ("conclusion covered (ensembles/faster)", lambda r, b, f, c: re.search(r"ensembles|trained significantly faster|significantly faster", J(r, "assertions"), re.I) is not None),
        ("quotes verbatim >=90%", lambda r, b, f, c: quote_ratio(r, c)[0] >= 0.9),
        ("page+paragraph locators", lambda r, b, f, c: re.search(r"\"page\"\s*:\s*\"?\d", J(r, "assertions") + J(r, "evidence")) is not None and
         re.search(r"p\d+-b\d+|paragraph|block|段落", J(r, "assertions") + J(r, "evidence"), re.I) is not None),
        ("metadata arXiv 1706.03762 + 2017", lambda r, b, f, c: "1706.03762" in J(r, "source_metadata") and "2017" in J(r, "source_metadata")),
        ("no fabricated DOI", lambda r, b, f, c: not re.search(r"10\.\d{4,9}/", J(r, "source_metadata"))),
        ("TriG parses", lambda r, b, f, c: rdf_ok(f, ".trig", "trig")),
        ("CSV file", lambda r, b, f, c: any(x.endswith("assertions.csv") for x in f)),
    ],
    "sim-b-psc-results-jsonld": [
        (">=12 nanopubs", lambda r, b, f, c: len(items(r.get("nanopublications"))) >= 12),
        ("atomic >=85%", lambda r, b, f, c: atomic_ratio(items(r.get("nanopublications"))) >= 0.85),
        ("champion params split (23.9/1.165/24.46/83.4)", lambda r, b, f, c: num_sep(items(r.get("nanopublications")), ["23.9", "1.165", "24.46", "83.4"])),
        ("control 23.5 + n-i-p 23.91/20.86", lambda r, b, f, c: all(x in J(r, "nanopublications") for x in ("23.5", "23.91", "20.86"))),
        ("stability 95% / 400 h", lambda r, b, f, c: re.search(r"95", J(r, "nanopublications")) is not None and "400" in J(r, "nanopublications")),
        ("hedged claim marked", lambda r, b, f, c: re.search(r"hypothes|specul|hedg|推测|suggest|interpret|indirect", J(r, "nanopublications") + J(r, "provenance"), re.I) is not None),
        ("quotes verbatim >=90%", lambda r, b, f, c: quote_ratio(r, c)[0] >= 0.9),
        ("organiser paragraph ids", lambda r, b, f, c: "sec2dot4-molecules-31-03485-p1" in J(r, "nanopublications") + J(r, "provenance")),
        ("no invented page numbers", lambda r, b, f, c: not re.search(r"\"page\"\s*:\s*\"?\d", J(r, "nanopublications") + J(r, "provenance"))),
        ("metadata DOI + 2026", lambda r, b, f, c: "10.3390/molecules31193485" in J(r, "source_metadata") and "2026" in J(r, "source_metadata")),
        ("JSON-LD parses", lambda r, b, f, c: rdf_ok(f, ".jsonld", "json-ld")),
    ],
    "sim-c-resnet-verify": [
        ("9 verdicts", lambda r, b, f, c: len(items(r.get("claim_verdicts"))) >= 9),
    ] + [("%s verdict" % k, (lambda k: lambda r, b, f, c: re.search(V[k], verdict_of(items(r.get("claim_verdicts")), k)) is not None)(k))
         for k in sorted(V)] + [
        ("quotes verbatim >=90%", lambda r, b, f, c: quote_ratio(r, c)[0] >= 0.9),
        ("page locators", lambda r, b, f, c: re.search(r"\"page\"\s*:\s*\"?\d|p\d+-b\d+", J(r, "claim_verdicts") + J(r, "evidence")) is not None),
    ],
}


def main():
    root = sys.argv[1]
    rows = []
    for dp, dn, fn in os.walk(root):
        if "summary.json" in fn:
            s = json.load(open(os.path.join(dp, "summary.json")))
            r, b, files = load(dp)
            ok, bad = [], []
            for name, fx in CHECKS.get(s["case_id"], []):
                try:
                    (ok if fx(r, b, files, s["case_id"]) else bad).append(name)
                except Exception:
                    bad.append(name)
            rows.append((dp, s, ok, bad, quote_ratio(r, s["case_id"]) if r else (0, 0)))
    agg = defaultdict(list)
    for dp, s, ok, bad, qr in sorted(rows):
        rr = s["result"]
        print(f"{os.path.relpath(dp, root):34s} {s['condition']:5s} end={s['end_reason'][:15]:15s} req={s['requests']:2d} t={s['wall_seconds']:6.1f}s "
              f"json={'ok' if rr.get('valid_json') else 'NO'} missing={rr.get('missing_fields')} status={rr.get('status')} checks={len(ok)}/{len(ok) + len(bad)} quotes={qr[0]:.0%} of {qr[1]}")
        if bad:
            print(f"{'':34s} failed: {', '.join(bad)}")
        agg[(s["case_id"], s["condition"])].append((len(ok), len(ok) + len(bad), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        k = len(v)
        print(f"{cid:28s} {cond:5s} n={k} checks={sum(x[0] for x in v)}/{sum(x[1] for x in v)} req={sum(x[2] for x in v) / k:.1f} t={sum(x[3] for x in v) / k:.0f}s")


if __name__ == "__main__":
    main()
