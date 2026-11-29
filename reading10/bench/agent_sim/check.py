#!/usr/bin/env python3
"""Content checks for the 阅读10 mock cases (our own ground truth, not the official whiteboard).

  python3 check.py runs/<tag>
Text checks read result.json plus any .md/.json/.jsonl/.csv the agent wrote under /app/output
(excluding the parser's parsed/ folder), so base and skill runs are judged on the same material.
"""
import json, os, re, sys
from collections import defaultdict


def norm(s):
    return re.sub(r"\s+", " ", s.replace("×", "x").replace("−", "-").replace(" ", " ")).lower()


def load(run):
    out = os.path.join(run, "output")
    parts, res = [], {}
    p = os.path.join(out, "result.json")
    if os.path.exists(p):
        txt = open(p, encoding="utf-8", errors="replace").read()
        parts.append(txt)
        try:
            res = json.loads(txt)
        except Exception:
            res = {}
    for dp, dn, fn in os.walk(out):
        if "/parsed" in dp.replace(out, "", 1) or dp.replace(out, "", 1).startswith("/parsed"):
            continue
        for f in fn:
            if f != "result.json" and f.endswith((".md", ".json", ".jsonl", ".csv")) and f not in ("result_details.json",):
                parts.append(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()[:400000])
    return norm("\n".join(parts)), res


def has(b, *pats):
    return all(re.search(p, b) for p in pats)


def field(res, name):
    v = res.get(name)
    return json.dumps(v, ensure_ascii=False).lower() if v is not None else ""


def n_items(v):
    if isinstance(v, list):
        return len(v)
    if isinstance(v, dict):
        for k in ("items", "points", "value"):
            if isinstance(v.get(k), list):
                return len(v[k])
        return len(v)
    return 1 if v else 0


def locs(s):
    return len(re.findall(r"\"page\"\s*:\s*\d|p\d+-b\d+|page \d+|第 ?\d+ ?页|p\.? ?\d+", s))


def sec_cov(res, field_name, titles):
    s = field(res, field_name)
    return sum(1 for t in titles if re.search(t, s))


A_SECS = [r"introduction", r"background", r"model architecture", r"why self-attention", r"training", r"results",
          r"conclusion"]


def terms_unique(v):
    if not isinstance(v, list):
        return False
    ts = [re.sub(r"[\s\-_]+", " ", str((x.get("term") or x.get("name") or "") if isinstance(x, dict) else x).lower()).strip()
          for x in v]
    ts = [t for t in ts if t]
    return len(ts) == len(set(ts)) and len(ts) > 0


CHECKS = {
    "sim-a-attention-notes": [
        ("title", lambda b, r, d: has(b, r"attention is all you need")),
        ("data WMT14 4.5M + 36M", lambda b, r, d: has(b, r"wmt ?2014", r"4\.5 ?million", r"36 ?m")),
        ("BLEU 28.4 / 41.8", lambda b, r, d: has(b, r"28\.4", r"41\.8")),
        ("8 P100 + 3.5 days/12 h", lambda b, r, d: has(b, r"p100", r"3\.5 ?days|12 ?hours|3\.5 ?天|12 ?小时")),
        ("section notes >=6/7 sections", lambda b, r, d: sec_cov(r, "section_notes", A_SECS) >= 6),
        ("card has limitations", lambda b, r, d: re.search(r"limitation|局限", field(r, "paper_card")) is not None),
        ("knowledge >=8", lambda b, r, d: n_items(r.get("knowledge_points")) >= 8),
        ("locators >=20", lambda b, r, d: locs(field(r, "section_notes") + field(r, "paper_card")) >= 20),
        ("notes.md", lambda b, r, d: os.path.exists(os.path.join(d, "output", "notes.md"))),
    ],
    "sim-b-ligo-onepage": [
        ("GW150914", lambda b, r, d: has(b, r"gw150914")),
        ("masses 36 / 29", lambda b, r, d: has(b, r"\b36\b", r"\b29\b")),
        ("410 Mpc", lambda b, r, d: has(b, r"410(\s?\+\s?160)?[^a-z]{0,14}mpc")),
        ("significance 5.1σ or 203000 yr", lambda b, r, d: has(b, r"5\.1 ?σ|5\.1 ?sigma|203 ?,?000")),
        ("SNR 24", lambda b, r, d: has(b, r"(snr|signal-to-noise|信噪比)[^0-9]{0,30}24")),
        ("exactly 3 main results", lambda b, r, d: n_items(r.get("main_results")) == 3),
        ("exactly 2 limitations", lambda b, r, d: n_items(r.get("limitations")) == 2),
        ("extension present", lambda b, r, d: bool(r.get("extension"))),
        ("result locators >=3", lambda b, r, d: locs(field(r, "main_results")) >= 3),
    ],
    "sim-c-resnet-card": [
        ("3.57% top-5", lambda b, r, d: has(b, r"3\.57")),
        ("152 layers", lambda b, r, d: has(b, r"152")),
        ("CIFAR 110-layer 6.43", lambda b, r, d: has(b, r"6\.43")),
        ("1202-layer overfitting", lambda b, r, d: has(b, r"1202")),
        ("COCO 28% relative", lambda b, r, d: has(b, r"28 ?%")),
        ("knowledge >=8", lambda b, r, d: n_items(r.get("knowledge_items")) >= 8),
        ("knowledge residual/shortcut/bottleneck", lambda b, r, d: all(re.search(p, field(r, "knowledge_items"))
                                                                        for p in (r"residual", r"shortcut", r"bottleneck"))),
        ("knowledge terms unique", lambda b, r, d: terms_unique(r.get("knowledge_items"))),
        ("anchors locators >=10", lambda b, r, d: locs(field(r, "anchors") + field(r, "card") + field(r, "knowledge_items")) >= 10),
        ("notes.jsonl", lambda b, r, d: os.path.exists(os.path.join(d, "output", "notes.jsonl"))),
    ],
}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "runs"
    rows = []
    for dp, dn, fn in os.walk(root):
        if "summary.json" in fn:
            s = json.load(open(os.path.join(dp, "summary.json")))
            b, r = load(dp)
            checks = CHECKS.get(s["case_id"], [])
            ok = []
            for n, f in checks:
                try:
                    if b and f(b, r, dp):
                        ok.append(n)
                except Exception:
                    pass
            rows.append((dp, s, ok, [n for n, _ in checks if n not in ok]))
    agg = defaultdict(list)
    for dp, s, ok, bad in sorted(rows):
        rr = s["result"]
        print(f"{os.path.relpath(dp, root):40s} {s['condition']:5s} end={s['end_reason']:15s} req={s['requests']:2d} "
              f"t={s['wall_seconds']:6.1f}s first={s['first_result_json_at']} json={'ok' if rr.get('valid_json') else 'NO'} "
              f"missing={rr.get('missing_fields')} status={rr.get('status')} checks={len(ok)}/{len(ok) + len(bad)}")
        if bad:
            print(f"{'':40s} failed: {', '.join(bad)}")
        agg[(s["case_id"], s["condition"])].append((len(ok) / max(1, len(ok) + len(bad)), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        n = len(v)
        print(f"{cid:26s} {cond:5s} n={n} checks={sum(x[0] for x in v) / n:.0%} req={sum(x[1] for x in v) / n:.1f} "
              f"t={sum(x[2] for x in v) / n:.0f}s")


if __name__ == "__main__":
    main()
