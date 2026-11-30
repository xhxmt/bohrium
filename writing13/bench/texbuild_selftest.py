#!/usr/bin/env python3
"""Self-test for texbuild.py: column-spec parsing, log parsing, error localisation, lint, end-to-end build (needs TeX).

  python3 bench/texbuild_selftest.py [--keep DIR]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import texbuild as T  # noqa: E402

TB = os.path.join(SCRIPTS, "texbuild.py")
RES = []


def t(name, cond, info=""):
    RES.append(bool(cond))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name, ("  -- " + str(info)[:240]) if not cond and info else ""))


def run(base, *args):
    p = subprocess.run([sys.executable, "-B", TB, "--work", os.path.join(base, "work"), "--out", os.path.join(base, "out")] + list(args), capture_output=True, text=True)
    return p.stdout + p.stderr


MAIN = r"""\documentclass{article}
\usepackage{amsmth}
\usepackage{booktabs}
\begin{document}
\input{sec/a}
\begin{table}[h]
\label{tab:x}
\caption{X.}
\begin{tabular}{l*{2}{c}}
\toprule
A & B & C \\
1 & 2 & 3 & 4 \\
\bottomrule
\end{tabular}
\end{table}
See Table~\ref{tab:x}, Fig.~\ref{fig:none} and \cite{k1,k2}. $$ x^2 $$
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""
SEC = "\\section{A}\nWe \\texbf{bold} this \\cite{k1}.\n"
BIB = "@article{k1, title={T}, author={A, B}, journal={J}, year={2020}}\n@article{k3, title={U}, author={C, D}, journal={J}, year={2019}}\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep")
    a = ap.parse_args()
    root = a.keep or tempfile.mkdtemp(prefix="ttest-")
    if a.keep and os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root, exist_ok=True)

    t("count_columns", [T.count_columns(x) for x in ("lcc", "l*{9}{c}", "@{}lp{3cm}>{\\raggedright}X@{}", "|l|c|r|", "lS[table-format=2.1]c", "*{3}{p{1cm}}")] == [3, 10, 3, 3, 3, 3])
    log = ("./sec/a.tex:2: Undefined control sequence.\nl.2 We \\texbf\n               {bold} this\n"
           "! LaTeX Error: File `amsmth.sty' not found.\n\nType X to quit\nl.3 \\usepackage\n"
           "LaTeX Warning: Citation `k2' on page 1 undefined on input line 17.\nLaTeX Warning: Label `a' multiply defined.\n"
           "Overfull \\hbox (12.5pt too wide) in paragraph at lines 10--12\n")
    errs, warns = T.parse_log(log, ".")
    t("parse_log: file:line + class + token", errs[0]["file"] == "sec/a.tex" and errs[0]["line"] == 2 and errs[0]["class"] == "undefined_command" and errs[0]["token"] == "\\texbf", errs[:1])
    t("parse_log: missing file class", errs[1]["class"] == "missing_file", errs[1:2])
    wc = {w["class"] for w in warns}
    t("parse_log: warnings (citation, duplicate label, overfull with lines)", {"undefined_citation", "duplicate_label", "overfull_hbox"} <= wc and any(w.get("lines") == "10-12" for w in warns), warns)

    d = os.path.join(root, "p", "in")
    os.makedirs(os.path.join(d, "sec"))
    open(os.path.join(d, "main.tex"), "w").write(MAIN)
    open(os.path.join(d, "sec", "a.tex"), "w").write(SEC)
    open(os.path.join(d, "refs.bib"), "w").write(BIB)
    json.dump({"case_id": "st", "task": "fix", "output_contract": {"fields": ["case_id", "status", "fixed_source", "pdf", "build_log", "fixes", "uncertainties"], "files": ["main.pdf"]}},
              open(os.path.join(d, "case.json"), "w"))
    base = os.path.join(root, "p")
    out = run(base, "scan", "--input", d, "--case", os.path.join(d, "case.json"), "--task-md", "/x")
    t("scan: main, include tree, engine, bibtool", "MAIN main.tex" in out and "sec/a.tex" in out and "engine pdflatex" in out and "bibtex refs.bib" in out, out[:600])
    have_tex = bool(shutil.which("pdflatex"))
    if have_tex:
        t("scan: uninstalled package detected", "NOT INSTALLED amsmth.sty" in out, out)
    lint = run(base, "lint")
    for key, name in (("\\label before \\caption", "lint: label before caption"), ("row has 4 cells but the column spec 'l*{2}{c}' has 3", "lint: row/column mismatch with *{n}"),
                      ("\\ref{fig:none} has no \\label", "lint: dangling ref"), ("\\cite{k2}: no entry", "lint: missing bib key"), ("$$", "lint: $$"), ("[h]", "lint: [h] float"),
                      ("unused bib entries: k3", "lint: unused bib entry")):
        t(name, key in lint, lint)
    if not have_tex:
        print("no TeX engine: end-to-end tests skipped")
    else:
        b = run(base, "build")
        t("build: missing package located at main.tex:2 with did-you-mean", "ERROR main.tex:2 [missing_file]" in b and "did you mean 'amsmath'" in b, b[:900])
        src = os.path.join(base, "work", "tex", "src")
        s = open(os.path.join(src, "main.tex")).read().replace("{amsmth}", "{amsmath}")
        open(os.path.join(src, "main.tex"), "w").write(s)
        b = run(base, "build")
        t("build: next root cause in the sub-file with did-you-mean", "sec/a.tex:2 [undefined_command]" in b and "did you mean '\\textbf'" in b, b[:900])
        t("build: later errors marked as possible cascades", "may be a cascade" in b, b)
        open(os.path.join(src, "sec", "a.tex"), "w").write(SEC.replace("\\texbf", "\\textbf"))
        s = s.replace("\\label{tab:x}\n\\caption{X.}", "\\caption{X.}\n\\label{tab:x}").replace("1 & 2 & 3 & 4 \\\\", "1 & 2 & 3 \\\\").replace("Fig.~\\ref{fig:none} and ", "") \
             .replace("\\cite{k1,k2}", "\\cite{k1}").replace("$$ x^2 $$", "\\[ x^2 \\]").replace("[h]", "[tbp]")
        open(os.path.join(src, "main.tex"), "w").write(s)
        json.dump({"fixes": [{"fix": "amsmath"}, {"fix": "textbf"}], "uncertainties": ["k2 missing: citation removed"]}, open(os.path.join(base, "work", "tex", "plan.json"), "w"))
        f = run(base, "final")
        res = json.load(open(os.path.join(base, "out", "result.json")))
        t("final: success, PDF, converged passes", res["status"] == "success" and os.path.exists(os.path.join(base, "out", "main.pdf")) and "OK after" in f, f[-800:])
        t("final: project delivered with sub-file + bib", os.path.exists(os.path.join(base, "out", "project", "sec", "a.tex")) and os.path.exists(os.path.join(base, "out", "project", "refs.bib")))
        rec = json.load(open(os.path.join(base, "out", "build_record.json")))
        t("final: build record (commands, passes, versions, hashes, reproduce)", rec["passes"] >= 2 and any("bibtex" in c for c in rec["commands"]) and rec["package_versions"] and rec["input_sha256_16"] and rec["reproduce"], rec.get("commands"))
        diff = open(os.path.join(base, "out", "changes.diff")).read()
        t("final: diff vs original", "-\\usepackage{amsmth}" in diff and "+\\usepackage{amsmath}" in diff)
        t("final: contract fields mapped", all(res.get(k) for k in ("fixed_source", "pdf", "build_log", "fixes", "uncertainties")), {k: bool(res.get(k)) for k in res})
    # v3 regressions
    t("count_columns: custom / dcolumn / P{} column types", [T.count_columns(x) for x in ("l*{5}{Y}", "lD{.}{.}{2.2}P{2cm}c")] == [6, 4])
    g = os.path.join(root, "g")
    os.makedirs(os.path.join(g, "figs"))
    open(os.path.join(g, "figs", "curve.pdf"), "w").write("x")
    open(os.path.join(g, "main.tex"), "w").write("\\documentclass{article}\\usepackage{graphicx}\\usepackage[backend=bibtex]{biblatex}\\graphicspath{{figs/}{imgs/}}\n"
                                               "\\begin{document}NCCL backend=nccl here. \\includegraphics{curve}\\end{document}\n")
    f = T.project_facts(os.path.join(g, "main.tex"), g)
    t("graphicspath honoured; biblatex backend only from its options", f["missing_graphics"] == [] and f["bibtool"] == "bibtex", (f["missing_graphics"], f["bibtool"]))
    sys.path.insert(0, os.path.join(SCRIPTS))
    from tlib import caseio as CI  # noqa: E402
    t("flat contract with a 'result' field keeps all fields", CI.contract_fields({"case_id": "string", "status": "string", "result": "summary", "sources": "array"}) == ["case_id", "status", "result", "sources"])
    # no main .tex: write it from a Markdown draft
    d2 = os.path.join(root, "n", "in")
    os.makedirs(d2)
    open(os.path.join(d2, "draft.md"), "w").write("# Title\n\nWe reach 41.3 points.\n")
    json.dump({"case_id": "nm", "task": "Write draft.md as a LaTeX article and compile it.",
               "output_contract": {"case_id": "string", "status": "string", "result": "summary", "sources": "array", "artifacts": "object", "files": ["sources.md"]}},
              open(os.path.join(d2, "case.json"), "w"))
    b2 = os.path.join(root, "n")
    out = run(b2, "scan", "--input", d2, "--case", os.path.join(d2, "case.json"), "--task-md", "/x")
    r0 = json.load(open(os.path.join(b2, "out", "result.json")))
    t("scan without a main .tex: partial, materials listed, no crash", "NO MAIN DOCUMENT" in out and "draft.md" in out and r0["status"] == "partial", out[-600:])
    if have_tex:
        src2 = os.path.join(b2, "work", "tex", "src")
        open(os.path.join(src2, "main.tex"), "w").write("\\documentclass{article}\n\\begin{document}\n\\section{Title}\nWe reach 41.3 points.\n"
                                                       "\\begin{figure}[tbp]\\centering\n\\begin{minipage}{.4\\linewidth}\\rule{1cm}{1cm}\\label{fig:a}\\end{minipage}\n\\caption{C.}\\label{fig:m}\n\\end{figure}\n"
                                                       "\\end{document}\n")
        os.makedirs(os.path.join(b2, "out"), exist_ok=True)
        open(os.path.join(b2, "out", "sources.md"), "w").write("# Sources\n41.3 <- draft.md line 3\n")
        json.dump({"sources": [{"item": "41.3", "origin": "draft.md:3", "used_at": "main.tex:4"}]}, open(os.path.join(b2, "work", "tex", "plan.json"), "w"))
        f2 = run(b2, "final")
        r2 = json.load(open(os.path.join(b2, "out", "result.json")))
        t("final finds the new main file and compiles", os.path.exists(os.path.join(b2, "out", "main.pdf")) and "Traceback" not in f2, f2[-800:])
        t("contract: sources from plan.json, artifacts = outputs map, all fields kept", isinstance(r2.get("sources"), list) and isinstance(r2.get("artifacts"), dict) and "result" in r2, {k: type(v).__name__ for k, v in r2.items()})
        t("contract file written by the agent is not overwritten", open(os.path.join(b2, "out", "sources.md")).read().startswith("# Sources"))
    print("\n%d/%d passed (%s)" % (sum(RES), len(RES), root))
    return 0 if all(RES) else 1


if __name__ == "__main__":
    sys.exit(main())
