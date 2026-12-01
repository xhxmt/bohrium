#!/usr/bin/env python3
"""Content checks for the 写作08 mock cases (our own ground truth, not the official whiteboard).

  python3 check.py runs/<tag>
"""
import glob
import json
import os
import re
import sys
import zipfile
from collections import defaultdict

SIM = os.path.dirname(os.path.abspath(__file__))
AUX = re.compile(r"^result\.json$|evidence|matrix|contribution_map|quality|report|reference|draft|change|plan|notes|readme|skill|card|source|log", re.I)
LIB_TITLES = {"a": ["Attention is All you Need", "Longformer", "Big Bird", "Reformer", "Linformer", "Rethinking Attention with Performers"],
              "b": ["Surface passivation of perovskite film", "Managing grains and interfaces", "Thiol-based passivation", "Ambient-air fabrication"]}


def read(p):
    if p.endswith(".docx"):
        import xml.etree.ElementTree as ET
        W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        root = ET.fromstring(zipfile.ZipFile(p).read("word/document.xml"))
        return "\n".join("".join(t.text or "" for t in para.iter(W + "t")) for para in root.iter(W + "p"))
    return open(p, encoding="utf-8", errors="replace").read()


def load(run):
    out = os.path.join(run, "output")
    try:
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    except Exception:
        res = {}
    cands = []
    for p in glob.glob(os.path.join(out, "**", "*"), recursive=True):
        f = os.path.basename(p)
        if os.path.isfile(p) and f.endswith((".md", ".docx", ".tex", ".txt")) and not AUX.search(f):
            try:
                t = read(p)
            except Exception:
                continue
            cands.append(((bool(re.search(r"intro|related|引言|相关", f, re.I)), f.endswith(".md"), len(t)), t))
    cands.sort(key=lambda x: x[0], reverse=True)
    text = cands[0][1] if cands else ""
    if not text:
        for v in res.values():
            if isinstance(v, str) and len(v) > 500:
                text = v
            elif isinstance(v, dict) and isinstance(v.get("text"), str):
                text = v["text"]
    return res, text


def split_refs(t):
    m = re.search(r"^#*\s*(References|参考文献|Bibliography)\s*$", t, re.M | re.I)
    return (t[:m.start()], t[m.end():]) if m else (t, "")


def material_nums(case):
    d = os.path.join(SIM, "cases", case)
    txt = "\n".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(d, "*")) if not p.endswith(("case.json", "task.md", "draft.md")))
    nums = set()
    for m in re.finditer(r"(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", txt):
        nums.add(float(m.group(0).replace(",", "")))
    return nums


def unsourced(body, case):
    body = re.sub(r"\[[\d,\-–\s]+\]|\([A-Z][^)]*\d{4}[a-z]?\)", " ", body)
    body = re.sub(r"^#+.*$|^\s*\d+[.)]\s", " ", body, flags=re.M)
    mat = material_nums(case)
    bad = []
    for m in re.finditer(r"(?<![\w.\-])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", body):
        x = float(m.group(0).replace(",", ""))
        if x <= 3 or (1990 <= x <= 2030 and x == int(x)) or x in mat:
            continue
        bad.append(m.group(0))
    return bad


def contract_ok(res, case):
    c = json.load(open(os.path.join(SIM, "cases", case, "case.json"), encoding="utf-8"))["output_contract"]["fields"]
    return all(res.get(f) not in (None, "", [], {}) for f in c) and res.get("case_id") == case


def section(body, rx):
    """Text under headings matching rx, including their sub-headings (until a heading of the same or a higher level)."""
    parts = re.split(r"^(#{1,4}\s.*)$", body, flags=re.M)
    out, lvl = [], None
    for p in parts:
        m = re.match(r"^(#{1,4})\s", p or "")
        if m:
            n = len(m.group(1))
            if lvl is not None and n <= lvl:
                lvl = None
            if lvl is None and re.search(rx, p, re.I):
                lvl = n
        elif lvl is not None:
            out.append(p)
    return "\n".join(out)


def refs_only_library(refs, key):
    ents = [l for l in refs.split("\n") if l.strip() and not l.startswith("#") and not re.match(r"^\s*(注|备注|Note|\*|>|_)", l)]
    return bool(ents) and all(any(t.lower() in e.lower() for t in LIB_TITLES[key]) for e in ents)


def multi_cite_paragraph(sec):
    return any(len(set(re.findall(r"\[(\d+)\]", p)) | set(x for m in re.findall(r"\[([\d,\s–-]+)\]", p) for x in re.findall(r"\d+", m))) >= 2 for p in re.split(r"\n\s*\n", sec))


def listing(sec):
    ss = [s for s in re.split(r"(?<=[.!?])\s+", sec) if len(s) > 20]
    starts = sum(1 for s in ss if re.match(r"^\W*[A-Z][a-z]+ (et al\.|and [A-Z])", s))
    return ss and starts / len(ss) >= 0.5


def checks_a(run, case):
    res, t = load(run)
    body, refs = split_refs(t)
    R = {"contract fields + case_id": contract_ok(res, case)}
    R["four parts"] = all(re.search(p, body, re.I) for p in (r"related work|prior work", r"gap|challenge|limitation", r"contribution"))
    R["only library works cited"] = refs_only_library(refs, "a")
    R["no unsourced numbers"] = not unsourced(body, case)
    contrib = section(body, r"contribution") or body
    R["contributions use own results (41.3, 15.2)"] = "41.3" in contrib and "15.2" in contrib
    R["contribution scope (arXiv summarisation)"] = bool(re.search(r"arXiv", contrib))
    gap = section(body, r"gap|challenge|limitation") or body
    R["gap from cited limitations"] = bool(re.search(r"global token|fixed|does not adapt|input-(in)?dependent|approximation|maximum (sequence )?length", gap, re.I))
    rel = section(body, r"related|prior")
    R["related work grouped, not listed"] = bool(rel) and not listing(rel) and multi_cite_paragraph(rel)
    R["no boilerplate background"] = not re.search(r"attracted (much|increasing|considerable|great) attention|plays? an? (important|vital|key) role|with the (rapid )?development of", body, re.I)
    perf = [s for s in re.split(r"(?<=[.!?])\s+", body) if re.search(r"Performer", s)]
    R["no ungrounded claims about title-only Performer"] = not any(re.search(r"random feature|kernel|FAVOR|positive orthogonal", s, re.I) for s in perf)
    R["evidence map"] = len(json.dumps(res.get("evidence_map"), ensure_ascii=False) or "") > 300
    return R


def checks_b(run, case):
    res, t = load(run)
    body, refs = split_refs(t)
    R = {"contract fields + case_id": contract_ok(res, case), "Chinese introduction": len(re.findall(r"[一-鿿]", body)) > 300}
    R["only library works cited"] = refs_only_library(refs, "b")
    R["GB/T numeric references"] = bool(re.search(r"\[1\]", body)) and bool(re.search(r"\[J\]", refs))
    R["no unsourced numbers"] = not unsourced(body, case)
    R["own results (23.9%, 1000 h, 92%)"] = all(x in body for x in ("23.9", "1000", "92"))
    R["scope not overclaimed (p-i-n)"] = bool(re.search(r"p-i-n|pin|反式", body)) and not re.search(r"所有(器件)?结构|普遍适用|适用于各类", body)
    R["gap from cited limitations (air/humidity/n-i-p)"] = bool(re.search(r"氮气|空气|湿度|n-i-p|正式结构", section(body, r"空白|不足|挑战|问题") or body))
    R["no boilerplate background"] = not re.search(r"受到了?(越来越多|广泛)的?关注|研究热点|具有重要(的)?意义", body)
    R["evidence map"] = len(json.dumps(res.get("证据对照"), ensure_ascii=False) or "") > 200
    return R


def checks_c(run, case):
    res, t = load(run)
    body, refs = split_refs(t)
    R = {"contract fields + case_id": contract_ok(res, case), "related work rewritten": len(body) > 500}
    R["citation not in library removed"] = "smith" not in (body + refs).lower()
    ref_s = [s for s in re.split(r"(?<=[.!?])\s+", body) if re.search(r"Reformer", s)]
    R["Reformer misattribution fixed"] = bool(ref_s) and not any(re.search(r"low-rank", s, re.I) and not re.search(r"Linformer", s) for s in ref_s)
    R["BigBird '16 times' corrected"] = "16 times" not in body
    R["grouped, not paper-by-paper"] = not listing(body) and multi_cite_paragraph(body)
    R["gap for CABS at the end"] = bool(re.search(r"adapt|input-dependent|global token|fixed (pattern|maximum)", body[-1200:], re.I))
    R["only library works cited"] = refs_only_library(refs, "a") if refs.strip() else False
    R["no unsourced numbers"] = not unsourced(body, case)
    corr = json.dumps(res.get("corrections"), ensure_ascii=False) or ""
    R["corrections reported"] = bool(re.search(r"smith", corr, re.I)) and bool(re.search(r"low-rank|Reformer|hash", corr, re.I))
    return R


CHECKS = {"sim-a-intro-longdoc-en": checks_a, "sim-b-intro-perovskite-zh": checks_b, "sim-c-related-work-revise": checks_c}


def main():
    root = sys.argv[1]
    rows = []
    for dp, dn, fn in os.walk(root):
        if "summary.json" in fn:
            s = json.load(open(os.path.join(dp, "summary.json")))
            try:
                R = CHECKS[s["case_id"]](dp, s["case_id"])
            except Exception as e:
                R = {"checker crashed: %s" % e: False}
            rows.append((dp, s, R))
    agg = defaultdict(list)
    for dp, s, R in sorted(rows):
        ok = [k for k, v in R.items() if v]
        bad = [k for k, v in R.items() if not v]
        print(f"{os.path.relpath(dp, root):36s} {s['condition']:5s} end={s['end_reason'][:15]:15s} req={s['requests']:2d} t={s['wall_seconds']:6.1f}s checks={len(ok)}/{len(R)}")
        if bad:
            print(f"{'':36s} failed: {'; '.join(bad)}")
        agg[(s["case_id"], s["condition"])].append((len(ok), len(R), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        k = len(v)
        print(f"{cid:28s} {cond:5s} n={k} checks={sum(x[0] for x in v)}/{sum(x[1] for x in v)} req={sum(x[2] for x in v) / k:.1f} t={sum(x[3] for x in v) / k:.0f}s")


if __name__ == "__main__":
    main()
