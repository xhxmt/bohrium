#!/usr/bin/env python3
"""Content checks for the 阅读15 mock cases (own ground truth from the papers, not the official whiteboard).
  python3 check.py runs/<tag>
"""
import json, os, re, sys
from collections import defaultdict


def load(run):
    out = os.path.join(run, "output")
    try:
        r = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    except Exception:
        r = {}
    parts = []
    for dp, dn, fn in os.walk(out):
        if os.path.relpath(dp, out).startswith("parsed"):
            continue
        for f in fn:
            if f.endswith((".json", ".md", ".csv", ".jsonl", ".graphml", ".txt")):
                parts.append(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()[:800000])
    return r, "\n".join(parts)


def J(r, k):
    return json.dumps(r.get(k), ensure_ascii=False) if r.get(k) is not None else ""


def n(v):
    return len(v) if isinstance(v, list) else (len(v) if isinstance(v, dict) else 0)


PARA_A = r"(abs-p\d|sec\d[\w-]*-p\d+|molecules-31-03485-f\d+|materials-19-04184-[ft]\d+)"
CHECKS = {
    "sim-a-psc-two-papers": [
        ("ADT PCE 23.9", lambda r, b: "23.9" in J(r, "edges")),
        ("NdCl3 PCE 19.87", lambda r, b: "19.87" in J(r, "edges")),
        ("stability 400 h / 1680 h + 92.5", lambda r, b: ("400" in J(r, "edges")) and "1680" in J(r, "edges") and "92.5" in J(r, "edges")),
        ("both sources in nodes", lambda r, b: "primary" in J(r, "nodes") and "secondary" in J(r, "nodes")),
        ("paragraph ids (not pages) as locators >=15", lambda r, b: len(set(re.findall(PARA_A, J(r, "edges") + J(r, "nodes")))) >= 15),
        ("no invented PDF page", lambda r, b: not re.search(r"\"page\"\s*:\s*\d", J(r, "nodes") + J(r, "edges"))),
        ("NdCl3 migration claim hedged", lambda r, b: re.search(r"(hypothes|indirect|may contribute|suggest|推测|可能)", J(r, "edges"), re.I) is not None),
        (">=3 queries with results", lambda r, b: n(r.get("queries")) >= 3),
        ("control devices kept separate", lambda r, b: re.search(r"control", J(r, "conflicts") + J(r, "alignment"), re.I) is not None and
         re.search(r"(keep_separate|not merge|不得合并|不合并|separate|different)", J(r, "conflicts") + J(r, "alignment"), re.I) is not None),
        ("kg_nodes.csv + kg_edges.csv", lambda r, b: all(os.path.exists(os.path.join(RUN[0], "output", f)) for f in ("kg_nodes.csv", "kg_edges.csv"))),
    ],
    "sim-b-alias-alignment": [
        ("VOC/Voc/open-circuit voltage aligned", lambda r, b: re.search(r"open[- ]circuit voltage", J(r, "entities") + J(r, "merge_log"), re.I) is not None
         and re.search(r"\bV ?oc\b", J(r, "entities") + J(r, "merge_log"), re.I) is not None),
        ("PCE alias", lambda r, b: re.search(r"power conversion efficiency", J(r, "entities"), re.I) is not None and "PCE" in J(r, "entities")),
        ("control devices not merged", lambda r, b: re.search(r"control", J(r, "merge_log"), re.I) is not None),
        ("different perovskite compositions not merged", lambda r, b: re.search(r"(compos|Cs0\.17|组分|perovskite film|薄膜)", J(r, "merge_log"), re.I) is not None),
        ("relations with evidence >=8", lambda r, b: n(r.get("relations")) >= 8 and "quote" in J(r, "relations")),
        (">=3 query results", lambda r, b: n(r.get("query_results")) >= 3),
        ("both sources", lambda r, b: re.search(r"secondary", J(r, "entities")) is not None and re.search(r"\b(S1|primary|paper_A)", J(r, "entities")) is not None),
        ("locators >=15", lambda r, b: len(set(re.findall(PARA_A, J(r, "entities") + J(r, "relations")))) >= 15),
    ],
    "sim-c-pdf-triples": [
        ("Transformer entity", lambda r, b: re.search(r"transformer", J(r, "entities") + J(r, "triples"), re.I) is not None),
        ("triples >=10", lambda r, b: n(r.get("triples")) >= 10),
        ("only 4 relation types", lambda r, b: n(r.get("triples")) > 0 and all(
            re.search(r"(使用|属于|验证|对比|use|part_of|belong|is_a|verif|evaluat|compar|support)", str(t.get("type") or t.get("relation") or t.get("predicate") or ""), re.I)
            for t in (r.get("triples") if isinstance(r.get("triples"), list) else []) if isinstance(t, dict))),
        ("BLEU 28.4 evidence", lambda r, b: "28.4" in J(r, "triples") + J(r, "evidence")),
        ("page + block locators", lambda r, b: re.search(r"p\d+-b\d+", J(r, "triples") + J(r, "evidence")) is not None and re.search(r"\"page\"\s*:\s*\d", J(r, "triples") + J(r, "evidence") + J(r, "entities")) is not None),
        (">=3 queries", lambda r, b: n(r.get("queries")) >= 3),
    ],
}
RUN = [None]


def main():
    root = sys.argv[1]
    rows = []
    for dp, dn, fn in os.walk(root):
        if "summary.json" in fn:
            s = json.load(open(os.path.join(dp, "summary.json")))
            r, b = load(dp)
            RUN[0] = dp
            ok = []
            for name, f in CHECKS.get(s["case_id"], []):
                try:
                    if f(r, b):
                        ok.append(name)
                except Exception:
                    pass
            rows.append((dp, s, ok, [x for x, _ in CHECKS.get(s["case_id"], []) if x not in ok]))
    agg = defaultdict(list)
    for dp, s, ok, bad in sorted(rows):
        rr = s["result"]
        print(f"{os.path.relpath(dp, root):34s} {s['condition']:5s} end={s['end_reason'][:15]:15s} req={s['requests']:2d} t={s['wall_seconds']:6.1f}s "
              f"json={'ok' if rr.get('valid_json') else 'NO'} missing={rr.get('missing_fields')} status={rr.get('status')} checks={len(ok)}/{len(ok) + len(bad)}")
        if bad:
            print(f"{'':34s} failed: {', '.join(bad)}")
        agg[(s["case_id"], s["condition"])].append((len(ok) / max(1, len(ok) + len(bad)), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        k = len(v)
        print(f"{cid:24s} {cond:5s} n={k} checks={sum(x[0] for x in v) / k:.0%} req={sum(x[1] for x in v) / k:.1f} t={sum(x[2] for x in v) / k:.0f}s")


if __name__ == "__main__":
    main()
