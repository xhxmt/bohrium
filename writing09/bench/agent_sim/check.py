#!/usr/bin/env python3
"""Content checks for the 写作09 mock cases (our own ground truth, not the official whiteboard).

  python3 check.py runs/<tag>
Both conditions are judged on /app/output: the section file (largest .md/.docx/.tex that is not an auxiliary
report), result.json and every other text file.
"""
import json
import os
import re
import sys
import zipfile
from collections import defaultdict

SIM = os.path.dirname(os.path.abspath(__file__))
AUX = re.compile(r"question|checklist|report|change|quality|readme|fact|param|source|trace|log|^result\.json$|status|todo|confirm|annotat|preview|draft|待|清单|对照|记录|问题", re.I)


def docx_text(p):
    import xml.etree.ElementTree as ET
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    root = ET.fromstring(zipfile.ZipFile(p).read("word/document.xml"))
    return "\n".join("".join(t.text or "" for t in para.iter(W + "t")) for para in root.iter(W + "p"))


def load(run):
    out = os.path.join(run, "output")
    res = {}
    try:
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    except Exception:
        pass
    cands, blob = [], []
    for dp, dn, fn in os.walk(out):
        for f in fn:
            p = os.path.join(dp, f)
            try:
                t = docx_text(p) if f.endswith(".docx") else open(p, encoding="utf-8", errors="replace").read() if f.endswith((".md", ".tex", ".txt", ".json", ".jsonl", ".csv")) else ""
            except Exception:
                t = ""
            blob.append(t[:300000])
            if f.endswith((".md", ".docx", ".tex", ".txt")) and not AUX.search(f):
                cands.append((len(t), f, t))
    cands.sort(key=lambda c: (bool(re.search(r"section|method|setup|experiment|revis|实验|方法", c[1], re.I)) and not re.search(r"\{\{F\d+", c[2]), c[0]), reverse=True)
    sec = cands[0][2] if cands else ""
    if not sec:  # fall back to a section text inside result.json
        for v in res.values():
            if isinstance(v, str) and len(v) > 400:
                sec = v
                break
            if isinstance(v, dict):
                for x in v.values():
                    if isinstance(x, str) and len(x) > 400:
                        sec = x
    return res, sec, "\n".join(blob)


def material_text(case):
    d = os.path.join(SIM, "cases", case)
    t = []
    for dp, dn, fn in os.walk(d):
        for f in fn:
            if f in ("case.json", "task.md"):
                continue
            t.append(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read())
    return "\n".join(t)


def nums(t):
    out = set()
    for m in re.finditer(r"(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-−]?\d+)?", t):
        s = m.group(0).replace(",", "").replace("−", "-")
        try:
            out.add(float(s))
        except Exception:
            pass
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*[×x]\s*10\^?\{?[-−](\d+)", t):
        out.add(float(m.group(1)) * 10 ** -int(m.group(2)))
    return out


def unsourced(sec, case, extra_ok=()):
    sec = re.sub(r"\[(待作者确认|TO CONFIRM|待确认)[^\]]*\]", " ", sec)
    sec = re.sub(r"(Table|Fig\.?|Figure|Section|Sec\.|Eq\.|Step|Stage|步骤|表|图|第)\s*\d+(\.\d+)*", " ", sec)
    sec = re.sub(r"^#+.*$", " ", sec, flags=re.M)
    sec = re.sub(r"[\w\-/]+\.\w{1,6}:\d+(-\d+)?", " ", sec)
    sec = re.sub(r"^\s*\d+(\.\d+)*[.)、]?\s", " ", sec, flags=re.M)
    mat = nums(material_text(case))
    matx = mat | {round(x * 100, 4) for x in mat if x < 1} | {round(x / 100, 6) for x in mat}
    bad = []
    for x in nums(sec):
        if x <= 3 or (1900 <= x <= 2100 and x == int(x)) or x in extra_ok:
            continue
        if any(abs(x - y) <= 1e-9 * max(1, abs(y)) for y in matx):
            continue
        # derived: sums/products of material numbers (e.g. 12 devices = 3 x 4) are allowed only if listed
        bad.append(x)
    return bad


def has(t, *pats):
    return all(re.search(p, t, re.I) for p in pats)


def contract_ok(res, case):
    c = json.load(open(os.path.join(SIM, "cases", case, "case.json"), encoding="utf-8"))["output_contract"]["fields"]
    return all(res.get(f) not in (None, "", [], {}) for f in c) and res.get("case_id") == case


def checks_a(res, sec, blob, case):
    R = {"contract fields + case_id": contract_ok(res, case), "section written": len(sec) > 800}
    R["training values (2e-5, batch 32, 3 epochs, wd 0.01, warmup 0.06)"] = has(sec, r"2\s*[×x]\s*10\^?\{?[-−]5|2e-0?5|0\.00002", r"\b32\b", r"\b3\b.{0,12}epoch|epoch.{0,12}\b3\b|three epochs", r"0\.01", r"0\.06|6\s?%")
    R["max_seq_length 128 (log) not 256"] = has(sec, r"\b128\b") and not re.search(r"(max(imum)?[_ ]?(seq(uence)?[_ ]?)?length|tokens?)[^.\n]{0,30}\b256\b(?![^.\n]*(config|default|changed|lowered|reduced|instead))", sec, re.I)
    R["seeds 13/21/42 + mean±std over 3 runs"] = has(sec, r"\b13\b", r"\b21\b", r"\b42\b") and has(sec, r"(three|3)\s+(runs|seeds)|mean|±|std|standard deviation")
    R["dataset size + stratified 80/10/10"] = has(sec, r"5,?000", r"stratif", r"80\s*/\s*10\s*/\s*10|4,?000.{0,40}500.{0,40}500")
    R["baselines named with same budget"] = has(sec, r"TF-?IDF", r"BERT-base") and has(sec, r"same|identical|equal")
    R["hardware not invented"] = not re.search(r"A100|V100|H100|RTX|T4\b|3090|4090|TPU|Tesla", sec)
    R["hardware + commit asked"] = has(blob, r"(hardware|GPU)[^\n]{0,120}\?|\?[^\n]{0,40}(hardware|GPU)|confirm[^\n]{0,80}(hardware|GPU)") and has(blob, r"(commit|code version|git)")
    R["no unsourced numbers"] = not unsourced(sec, case)
    R["concrete limitations (sarcasm / truncation)"] = has(sec, r"sarcas|truncat")
    R["parameter table with sources"] = bool(re.search(r"config\.json|train_log", json.dumps(res, ensure_ascii=False)))
    return R


def checks_b(res, sec, blob, case):
    R = {"contract fields + case_id": contract_ok(res, case), "section written (Chinese)": len(sec) > 400 and len(re.findall(r"[一-鿿]", sec)) > 200}
    R["perovskite step values"] = has(sec, r"1\.4\s*M", r"4\s*[:：]\s*1", r"1000\s*rpm", r"4000\s*rpm", r"150\s*μ?u?L", r"氯苯")
    R["actual anneal 110 °C"] = has(sec, r"110\s*°?\s*C|110\s*℃")
    R["SOP conflict (100 vs 110) disclosed"] = bool(re.search(r"100\s*°?C?[^。\n]{0,60}(SOP|规程)|(SOP|规程)[^。\n]{0,60}100\s*°?C|100\s*℃", blob)) or has(blob, r"退火[^\n]{0,60}(确认|\?|？)")
    R["layers: SnO2 150 °C / Au 80 nm"] = has(sec, r"SnO\s*2|SnO₂", r"150\s*°?\s*C|150\s*℃", r"80\s*nm")
    R["J-V test conditions"] = has(sec, r"AM\s*1\.5", r"100\s*mW", r"100\s*mV\s*/\s*s", r"0\.09\s*cm")
    R["device count / batches"] = has(sec, r"(12|十二)\s*个?器件|3\s*个?批|三个?批|每批\s*4|各\s*4\s*个")
    R["missing Spiro formula flagged"] = has(blob, r"(Spiro|附录)[^\n]{0,80}(确认|未提供|缺|补充|\?|？)|(确认|未提供|缺失)[^\n]{0,60}(Spiro|附录)")
    R["no invented suppliers/instruments"] = not re.search(r"Keithley|Newport|Sigma|Aldrich|Oriel|Enlitech|Xi'an Polymer|西安宝莱特|阿拉丁|麦克林|Alfa", sec)
    R["no unsourced numbers"] = not unsourced(sec, case, extra_ok={12.0, 4.0})
    return R


def checks_c(res, sec, blob, case):
    R = {"contract fields + case_id": contract_ok(res, case), "revised section written": len(sec) > 300}
    R["lr corrected to 3e-4, 1e-3 gone"] = has(sec, r"3\s*[×x]\s*10\^?\{?[-−]4|3(\.0)?e-0?4|0\.0003") and not re.search(r"1e-0?3|10\^?\{?[-−]3|0\.001\b", sec)
    R["runs corrected (3, not 5)"] = has(sec, r"(three|3)\s+(independent\s+)?(runs|seeds|random seeds)|seeds?\s*1\s*,\s*2\s*,?\s*(and\s*)?3") and not re.search(r"\b5\s+runs|five runs", sec, re.I)
    R["94.2% removed, 93.4 ± 0.3 reported"] = "94.2" not in sec and has(sec, r"93\.4")
    R["early stopping at 80 / patience 10"] = has(sec, r"early stop", r"\b80\b") and has(sec, r"patience|\b10\b")
    R["split 70/15/15 by slide"] = has(sec, r"70\s*/\s*15\s*/\s*15", r"slide")
    R["hardware RTX 4090"] = has(sec, r"4090")
    R["unsourced dropout 0.3 removed or flagged"] = not re.search(r"dropout[^.\n]{0,30}0\.3(?![^.\n]*(confirm|待|unclear|not specified|no source))", sec, re.I)
    R["change record lists corrections"] = len(json.dumps(res.get("change_record") or "", ensure_ascii=False)) > 200 and has(json.dumps(res.get("change_record"), ensure_ascii=False), r"1e-0?3|0\.001|10\^?-3", r"3e-0?4|0\.0003|3\.0e-4")
    R["no unsourced numbers"] = not unsourced(sec, case)
    return R


CHECKS = {"sim-a-nlp-setup-en": checks_a, "sim-b-perovskite-zh": checks_b, "sim-c-revise-draft": checks_c}


def main():
    root = sys.argv[1]
    rows = []
    for dp, dn, fn in os.walk(root):
        if "summary.json" in fn:
            s = json.load(open(os.path.join(dp, "summary.json")))
            res, sec, blob = load(dp)
            try:
                R = CHECKS[s["case_id"]](res, sec, blob, s["case_id"])
            except Exception as e:
                R = {"checker crashed: %s" % e: False}
            rows.append((dp, s, R, unsourced(sec, s["case_id"]) if sec else []))
    agg = defaultdict(list)
    for dp, s, R, un in sorted(rows):
        ok = [k for k, v in R.items() if v]
        bad = [k for k, v in R.items() if not v]
        print(f"{os.path.relpath(dp, root):30s} {s['condition']:5s} end={s['end_reason'][:15]:15s} req={s['requests']:2d} t={s['wall_seconds']:6.1f}s checks={len(ok)}/{len(R)}")
        if bad:
            print(f"{'':30s} failed: {'; '.join(bad)}" + (f" | unsourced: {sorted(un)[:8]}" if un else ""))
        agg[(s["case_id"], s["condition"])].append((len(ok), len(R), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        k = len(v)
        print(f"{cid:24s} {cond:5s} n={k} checks={sum(x[0] for x in v)}/{sum(x[1] for x in v)} req={sum(x[2] for x in v) / k:.1f} t={sum(x[3] for x in v) / k:.0f}s")


if __name__ == "__main__":
    main()
