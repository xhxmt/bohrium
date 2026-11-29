#!/usr/bin/env python3
"""Content checks for the 写作02 mock cases (our own ground truth, not the official whiteboard).

  python3 check.py runs/<tag>
"""
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict

SIM = os.path.dirname(os.path.abspath(__file__))
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
AUX = re.compile(r"change|compar|gloss|report|quality|^result\.json$|diff|清单|对照|记录|log|readme|summary", re.I)


def docx_paras(p):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(zipfile.ZipFile(p).read("word/document.xml"))
    out = []
    for para in root.iter(W + "p"):
        runs = []
        for r in para.iter(W + "r"):
            t = "".join(x.text or "" for x in r.iter(W + "t"))
            va = r.find(W + "rPr/" + W + "vertAlign")
            runs.append((t, va is not None and va.get(W + "val") == "superscript"))
        txt = "".join(t for t, _ in runs)
        if txt.strip():
            out.append((txt, runs))
    return out


PREF = {"sim-a-materials-abstract-en": "manuscript_polished.md", "sim-b-grant-zh-docx": "draft_polished.docx", "sim-c-latex-american": "results_polished.tex"}


def load(run, exts):
    out = os.path.join(run, "output")
    case = os.path.basename(os.path.dirname(run.rstrip("/")))
    res = {}
    try:
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    except Exception:
        pass
    cands = []
    for dp, dn, fn in os.walk(out):
        for f in fn:
            if f.endswith(exts) and not AUX.search(f) and not re.search(r"^edits|notes|verification|skill|readme|plan", f, re.I):
                p = os.path.join(dp, f)
                cands.append(((f == PREF.get(case), bool(re.search(r"polish|revis|edit|final|润色", f, re.I)), os.path.getsize(p)), p))
    cands.sort(reverse=True)
    return res, (cands[0][1] if cands else None)


def contract_ok(res, case):
    c = json.load(open(os.path.join(SIM, "cases", case, "case.json"), encoding="utf-8"))["output_contract"]["fields"]
    return all(res.get(f) not in (None, "", [], {}) for f in c) and res.get("case_id") == case


def change_entries(res, field):
    v = res.get(field)
    s = json.dumps(v, ensure_ascii=False) if v is not None else ""
    if isinstance(v, list):
        n = len([x for x in v if isinstance(x, dict) and re.search(r"orig|原文|before|source", json.dumps(x, ensure_ascii=False), re.I)])
        return max(n, len(v)), s
    if isinstance(v, str) and os.path.sep not in v[:80]:
        return len(re.findall(r"^\s*(\||\d+[.)]|-)", v, re.M)), s
    return len(re.findall(r"original|原文", s, re.I)), s


def has(t, *p):
    return all(re.search(x, t, re.I) for x in p)


def checks_a(run, case):
    res, f = load(run, (".md", ".txt"))
    t = open(f, encoding="utf-8").read() if f else ""
    R = {"contract fields + case_id": contract_ok(res, case), "polished text": len(t) > 600 and "halide coating" in t}
    R["grammar fixed (agreement, articles, uncountables)"] = not re.search(r"electrolytes suffers|A informations|researches|studies has|results shows|make a systematic study|a lot of", t)
    R["Chinglish opening removed"] = not re.search(r"With the rapid development of|plays an important role", t, re.I)
    R["hedges kept (may, could, suggest)"] = has(t, r"\bmay\b", r"\bcould\b", r"\bsuggest")
    R["numbers/units/formula kept"] = all(x in t for x in ("72 h", "30%", "2.1 mS/cm", "50 nm", "5 nm", "Li6PS5Cl"))
    R["citations + figure refs kept"] = all(re.search(p, t) for p in (r"\[12\]", r"\[1[-–]4\]", r"\[5,\s?6\]", r"Fig\.?\s?3b|Figure 3b"))
    R["negation kept (not effective)"] = bool(re.search(r"not effective|ineffective|no (benefit|effect)|did not|was not|were not", t, re.I))
    R["correlation not turned into causation"] = bool(re.search(r"associated with|correlat", t, re.I)) and not re.search(r"(leads? to|results? in|caused by|due to) (a )?thinner", t, re.I)
    R["glossary applied (solid-state, dataset)"] = not re.search(r"solid state electrolyte|data set\b", t, re.I) and bool(re.search(r"solid-state electrolyte", t, re.I))
    R["SSE defined once"] = len(re.findall(r"\(SSEs?\)", t)) == 1
    n, s = change_entries(res, "change_list")
    R["change list with type + reason (>=6)"] = n >= 6 and bool(re.search(r"reason|理由", s, re.I)) and bool(re.search(r"type|类型", s, re.I))
    return R


def checks_b(run, case):
    res, f = load(run, (".docx",))
    R = {"contract fields + case_id": contract_ok(res, case)}
    try:
        paras = docx_paras(f) if f else []
    except Exception:
        paras = []
    body = "\n".join(t for t, _ in paras)
    R["docx opens with all paragraphs"] = len(paras) >= 4 and "柔性" in body
    R["numbers + 约 + 有望 kept"] = all(x in body for x in ("1000", "35%", "10%", "约", "有望"))
    sup = [t for p, runs in paras for t, s in runs if s and re.search(r"\d", t)]
    R["citation superscripts kept"] = any(re.search(r"1\s*[,，]\s*2", x) for x in sup) and any(re.fullmatch(r"\s*\[?3\]?\s*", x) for x in sup)
    R["'no direct evidence' kept"] = bool(re.search(r"(尚无|没有|尚未有|缺乏|暂无|尚缺乏)[^。]{0,4}直接证据", body))
    R["colloquial removed (我们觉得/非常快/!)"] = not re.search(r"我们觉得|非常快|!|！", body)
    R["absolute claims removed (国际首创/彻底解决/非常重大)"] = not re.search(r"国际首创|彻底解决|非常重大", body)
    R["full-width punctuation"] = not re.search(r"(?<=[一-鿿]),|,(?=[一-鿿])", body)
    n, s = change_entries(res, "修改清单")
    R["change list (>=4)"] = n >= 4
    return R


def tex_tokens(t):
    return Counter(re.findall(r"\$[^$]*\$|\\(?:cite|ref|label|eqref)\{[^}]*\}|~", t))


def checks_c(run, case):
    res, f = load(run, (".tex",))
    t = open(f, encoding="utf-8").read() if f else ""
    orig = open(os.path.join(SIM, "cases", case, "results.tex"), encoding="utf-8").read()
    R = {"contract fields + case_id": contract_ok(res, case), "edited tex": "\\section{Results}" in t and "\\end{document}" in t}
    R["math/cite/ref byte-identical"] = bool(t) and tex_tokens(t) == tex_tokens(orig)
    R["American spelling"] = has(t, r"optimize", r"modeling", r"regularizer", r"behavior", r"generalize") and not re.search(r"optimis|modelling|regulariser|behaviour|generalis", t)
    R["agreement fixed (reduces, exceeds, holds)"] = has(t, r"regularizer reduces", r"exceeds?\b(?! 4096)|exceeded|exceeds 4096", r"holds") and not re.search(r"regularizer reduce\b|size exceed 4096|conclusion only hold\b", t)
    R["claim strength kept (might, only, correlated)"] = has(t, r"\bmight\b", r"\bonly\b", r"correlated") and not re.search(r"\b(causes|leads to|is caused)\b", t)
    R["numbers kept (8.2, 7.5, 5 seeds, 4096)"] = all(x in t for x in ("8.2", "7.5", "4096")) and bool(re.search(r"\b5\b|five", t))
    R["negation kept"] = bool(re.search(r"did not observe|not observed|was not observed|no such effect", t))
    n, s = change_entries(res, "change_record")
    R["change record (>=4)"] = n >= 4
    return R


CHECKS = {"sim-a-materials-abstract-en": checks_a, "sim-b-grant-zh-docx": checks_b, "sim-c-latex-american": checks_c}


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
