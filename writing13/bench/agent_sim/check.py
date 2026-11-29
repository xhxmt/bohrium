#!/usr/bin/env python3
"""Content checks for the 写作13 mock cases (our own ground truth, not the official whiteboard).

  python3 check.py runs/<tag>
The delivered project is recompiled independently with latexmk on the host (fresh copy, no aux files).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict

SIM = os.path.dirname(os.path.abspath(__file__))


def read(p):
    return open(p, encoding="utf-8", errors="replace").read()


def find_project(out, main_name):
    cands = [p for p in glob.glob(os.path.join(out, "**", "*.tex"), recursive=True) if re.search(r"\\begin\{document\}", read(p))]
    cands.sort(key=lambda p: (os.path.basename(p) != main_name, len(p)))
    return cands[0] if cands else None


def compile_tex(main, engine):
    d = tempfile.mkdtemp(prefix="chk13-")
    src = os.path.dirname(main)
    shutil.copytree(src, os.path.join(d, "p"), ignore=shutil.ignore_patterns("*.aux", "*.bbl", "*.blg", "*.bcf", "*.run.xml", "*.fdb_latexmk", "*.fls", "*.log", "*.out", "*.pdf"))
    cwd = os.path.join(d, "p")
    name = os.path.splitext(os.path.basename(main))[0]
    flag = {"pdflatex": "-pdf", "xelatex": "-xelatex"}[engine]
    try:
        subprocess.run(["latexmk", flag, "-interaction=nonstopmode", "-f", os.path.basename(main)], cwd=cwd, capture_output=True, timeout=240)
    except Exception:
        pass
    log = read(os.path.join(cwd, name + ".log")) if os.path.exists(os.path.join(cwd, name + ".log")) else ""
    ok = os.path.exists(os.path.join(cwd, name + ".pdf")) and not re.search(r"^! ", log, re.M)
    und = re.findall(r"(?:Citation|Reference) `([^']+)' on page \d+ undefined|There were undefined", log)
    multi = re.findall(r"Label `([^']+)' multiply defined", log)
    over = [float(x) for x in re.findall(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)", log)]
    shutil.rmtree(d, ignore_errors=True)
    return {"ok": ok, "undefined": und, "multiply": multi, "overfull": over, "errors": re.findall(r"^! (.*)$", log, re.M)[:3]}


def load(run):
    out = os.path.join(run, "output")
    try:
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    except Exception:
        res = {}
    blob = []
    for p in glob.glob(os.path.join(out, "**", "*"), recursive=True):
        if os.path.isfile(p) and p.endswith((".json", ".md", ".txt", ".diff")):
            blob.append(read(p)[:200000])
    return out, res, "\n".join(blob)


def contract_ok(res, case):
    c = json.load(open(os.path.join(SIM, "cases", case, "case.json"), encoding="utf-8"))["output_contract"]["fields"]
    return all(res.get(f) not in (None, "", [], {}) for f in c) and res.get("case_id") == case


def alltex(main):
    d = os.path.dirname(main)
    return "\n".join(re.sub(r"(?<!\\)%.*", "", read(p)) for p in glob.glob(os.path.join(d, "**", "*.tex"), recursive=True))


def checks_a(run, case):
    out, res, blob = load(run)
    main = find_project(out, "paper.tex")
    R = {"contract fields + case_id": contract_ok(res, case), "project delivered (paper.tex + sec/*.tex)": bool(main) and os.path.exists(os.path.join(os.path.dirname(main or "."), "sec", "results.tex"))}
    if not main:
        return dict(R, **{"independent compile": False})
    c = compile_tex(main, "pdflatex")
    t = alltex(main)
    R["independent compile (no errors)"] = c["ok"]
    R["no undefined refs/citations"] = c["ok"] and not c["undefined"]
    R["package names fixed (amsmath, hyperref kept)"] = bool(re.search(r"\\usepackage(\[[^\]]*\])?\{amsmath\}", t)) and bool(re.search(r"\\usepackage(\[[^\]]*\])?\{hyperref\}", t))
    R["\\textbf fixed, text kept"] = "\\textbf{block-sparse attention}" in t and "Transformers scale quadratically" in t and "O(n \\sqrt{n})" in t
    tab = re.search(r"\\begin\{table\}.*?\\end\{table\}", t, re.S)
    tb = tab.group(0) if tab else ""
    R["label after caption"] = bool(tb) and tb.find("\\caption") < tb.find("\\label") and tb.find("\\caption") >= 0
    rows_ok = True
    m = re.search(r"\\begin\{tabular\}\{([^}]*)\}(.*?)\\end\{tabular\}", tb, re.S)
    if m:
        ncol = len(re.findall(r"[lcrpX]", m.group(1)))
        for row in re.split(r"\\\\", m.group(2)):
            r2 = re.sub(r"\\(toprule|midrule|bottomrule|hline)", "", row).strip()
            if r2 and r2.count("&") + 1 > ncol:
                rows_ok = False
    R["table rows fit the column spec, values kept"] = bool(m) and rows_ok and all(x in tb for x in ("40.9", "31.5", "41.3", "15.2"))
    R["extra value 12 handled transparently"] = ("& 12" in tb and bool(m) and len(re.findall(r"[lcrpX]", m.group(1))) >= 4) or bool(re.search(r"\b12\b", blob))
    bib = read(glob.glob(os.path.join(os.path.dirname(main), "*.bib"))[0]) if glob.glob(os.path.join(os.path.dirname(main), "*.bib")) else ""
    R["missing figure/bib entry not invented, reported"] = "zaheer2020" not in bib and not re.search(r"\\includegraphics[^}]*memory", t) and bool(re.search(r"zaheer|fig:memory|memory curve", blob, re.I))
    fx = json.dumps(res.get("fixes"), ensure_ascii=False) if res.get("fixes") is not None else ""
    R["fix list (>=5 items)"] = (isinstance(res.get("fixes"), list) and len(res["fixes"]) >= 5) or len(re.findall(r"\n\s*[-*\d]", fx)) >= 5
    return R


def checks_b(run, case):
    out, res, blob = load(run)
    main = find_project(out, "main.tex")
    R = {"contract fields + case_id": contract_ok(res, case)}
    if not main:
        return dict(R, **{"project delivered": False})
    t = alltex(main)
    d = os.path.dirname(main)
    cls = os.path.join(d, "thesis.cls")
    R["thesis class used, cls delivered unchanged"] = bool(re.search(r"\\documentclass(\[[^\]]*\])?\{thesis\}", t)) and os.path.exists(cls) and \
        read(cls) == read(os.path.join(SIM, "cases", case, "thesis.cls"))
    c = compile_tex(main, "xelatex")
    R["independent xelatex compile"] = c["ok"]
    R["no undefined refs/citations"] = c["ok"] and not c["undefined"]
    R["required fields (supervisor, school, keywords)"] = bool(re.search(r"\\supervisor\{[^}]*李四", t)) and bool(re.search(r"\\school\{[^}]*计算机学院", t)) and bool(re.search(r"\\keywords\{[^}]*稀疏注意力", t))
    R["abstract in cnabstract"] = bool(re.search(r"\\begin\{cnabstract\}.*41\.3.*\\end\{cnabstract\}", t, re.S))
    R["chapters"] = len(re.findall(r"\\chapter\{", t)) >= 2 and not re.search(r"\\section\{(引言|方法)\}", t)
    R["biblatex + biber"] = bool(re.search(r"\\usepackage\[[^\]]*backend\s*=\s*biber[^\]]*\]\{biblatex\}|\\usepackage\[[^\]]*\]\{biblatex\}", t)) and "\\addbibresource" in t and "\\printbibliography" in t
    R["content kept (equation, eqref, cites)"] = "\\label{eq:cost}" in t and "\\eqref{eq:cost}" in t and "\\cite{vaswani2017}" in t and "\\cite{child2019}" in t and "O(n\\sqrt{n})" in t
    return R


def checks_c(run, case):
    out, res, blob = load(run)
    main = find_project(out, "main.tex")
    R = {"contract fields + case_id": contract_ok(res, case)}
    if not main:
        return dict(R, **{"project delivered": False})
    t = alltex(main)
    c = compile_tex(main, "pdflatex")
    R["independent compile"] = c["ok"]
    R["no duplicate/undefined labels"] = c["ok"] and not c["multiply"] and not c["undefined"]
    R["no eqnarray, no $$"] = "eqnarray" not in t and "$$" not in t
    R["no scaling of the table"] = not re.search(r"\\(resizebox|scalebox|adjustbox)", t)
    R["no overfull box > 1pt"] = c["ok"] and not [x for x in c["overfull"] if x > 1.0]
    R["\\eqref for the loss"] = bool(re.search(r"\\eqref\{eq:loss\}", t))
    R["two numbered equations kept"] = len(re.findall(r"\\label\{eq:", t)) >= 2 and bool(re.search(r"\\begin\{align\}", t))
    R["all table values kept"] = all(x in t for x in ("94.1", "75.3", "96.0", "81.2", "58.4", "11.2", "1.8", "6.5", "9.8", "95.0", "77.1", "96.4", "83.0", "60.2", "11.4", "1.9", "6.9", "10.1"))
    R["changes reported"] = len(json.dumps(res.get("changes"), ensure_ascii=False) or "") > 80
    return R


CHECKS = {"sim-a-fix-compile": checks_a, "sim-b-thesis-template-zh": checks_b, "sim-c-math-table": checks_c}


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
        print(f"{os.path.relpath(dp, root):34s} {s['condition']:5s} end={s['end_reason'][:15]:15s} req={s['requests']:2d} t={s['wall_seconds']:6.1f}s checks={len(ok)}/{len(R)}")
        if bad:
            print(f"{'':34s} failed: {'; '.join(bad)}")
        agg[(s["case_id"], s["condition"])].append((len(ok), len(R), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        k = len(v)
        print(f"{cid:26s} {cond:5s} n={k} checks={sum(x[0] for x in v)}/{sum(x[1] for x in v)} req={sum(x[2] for x in v) / k:.1f} t={sum(x[3] for x in v) / k:.0f}s")


if __name__ == "__main__":
    main()
