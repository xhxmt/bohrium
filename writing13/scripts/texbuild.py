#!/usr/bin/env python3
"""texbuild.py - LaTeX project scan, verified compile loop, error root-cause localisation, lint, reproducible build record.

  texbuild.py scan  [--input /input] [--case /input/case.json]    copy the project to /app/work/tex/src, find main file, deps
  texbuild.py build [--main FILE] [--engine auto|pdflatex|xelatex|lualatex] [--passes N]
                                                                   compile a fresh copy; errors -> file:line + root cause + fix hint
  texbuild.py lint  [--main FILE]                                  static checks (refs, labels, cites, bib, tables, floats, math)
  texbuild.py final [--main FILE]                                  last clean build + diff vs original + build record + result.json

Edit the sources under /app/work/tex/src (not /input). Stdlib only; needs a TeX distribution for build.
"""
from __future__ import annotations

import argparse
import difflib
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from tlib import caseio as C  # noqa: E402

WORK = "/app/work"
OUT = "/app/output"
TEXT_EXT = (".tex", ".bib", ".cls", ".sty", ".bst", ".bbx", ".cbx", ".def", ".cfg", ".clo", ".ltx", ".dtx", ".ins", ".txt", ".md", ".csv", ".dat")
FIG_EXT = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".tif", ".tiff")


def wd():
    return os.path.join(WORK, "tex")


def src_dir():
    return os.path.join(wd(), "src")


def jdump(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(o, fh, ensure_ascii=False, indent=1)


def jload(p, default=None):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()[:16]


def read(p):
    with open(p, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def strip_comments(t):
    return re.sub(r"(?<!\\)%.*", "", t)


# ============================================================== scan
def find_main(root):
    cands = []
    for p in glob.glob(os.path.join(root, "**", "*.tex"), recursive=True):
        t = strip_comments(read(p))
        if re.search(r"\\documentclass", t) and re.search(r"\\begin\{document\}", t):
            score = (os.path.basename(p).lower() in ("main.tex", "paper.tex", "thesis.tex", "manuscript.tex", "article.tex")) * 2 + (p.count(os.sep) == root.count(os.sep) + 1)
            cands.append((score, -len(p), p))
    cands.sort(reverse=True)
    return [c[2] for c in cands]


def include_tree(main, root):
    seen, order, missing = set(), [], []

    def visit(p):
        if p in seen:
            return
        seen.add(p)
        order.append(p)
        t = strip_comments(read(p))
        for m in re.finditer(r"\\(input|include|subfile|import\{[^}]*\})\s*\{([^}]+)\}", t):
            name = m.group(2).strip()
            base = os.path.dirname(main) if not m.group(1).startswith("import") else os.path.join(os.path.dirname(main), re.search(r"\{([^}]*)\}", m.group(1)).group(1))
            cand = [os.path.join(base, name), os.path.join(base, name + ".tex")]
            hit = next((c for c in cand if os.path.isfile(c)), None)
            if hit:
                visit(os.path.normpath(hit))
            else:
                missing.append({"file": os.path.relpath(p, root), "include": name})
    visit(main)
    return order, missing


def project_facts(main, root):
    files, missing_inc = include_tree(main, root)
    allsrc = "\n".join(strip_comments(read(p)) for p in files)
    cls = re.search(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{([^}]+)\}", allsrc)
    pkgs = []
    for m in re.finditer(r"\\(?:usepackage|RequirePackage)\s*(?:\[([^\]]*)\])?\s*\{([^}]+)\}", allsrc):
        for p in m.group(2).split(","):
            pkgs.append({"name": p.strip(), "options": m.group(1) or ""})
    engine = "xelatex" if re.search(r"\\usepackage(\[[^\]]*\])?\{(fontspec|xeCJK|unicode-math|polyglossia)\}|\\documentclass(\[[^\]]*\])?\{ctex\w*\}|\\usepackage(\[[^\]]*\])?\{ctex\}", allsrc) else \
        ("lualatex" if re.search(r"\\usepackage\{luacode|luatexja", allsrc) else "pdflatex")
    if engine == "pdflatex" and re.search(r"[\u3400-\u9fff]", allsrc) and not re.search(r"\\(?:usepackage|documentclass)\s*(?:\[[^\]]*\])?\s*\{[^}]*(?:CJK|ctex)", allsrc):
        engine = "xelatex"
    biblatex = bool(re.search(r"\\usepackage(\[[^\]]*\])?\{biblatex\}", allsrc))
    backend = re.search(r"\\usepackage\s*\[[^\]]*backend\s*=\s*(\w+)[^\]]*\]\s*\{biblatex\}|\\ExecuteBibliographyOptions\s*\{[^}]*backend\s*=\s*(\w+)", allsrc)
    backend = type("B", (), {"group": lambda self, i, _m=backend: (_m.group(1) or _m.group(2))})() if backend else None
    bibtool = ("biber" if not backend or backend.group(1) == "biber" else backend.group(1)) if biblatex else ("bibtex" if re.search(r"\\bibliography\{", allsrc) else None)
    bibs = []
    for m in re.finditer(r"\\bibliography\{([^}]+)\}|\\addbibresource(?:\[[^\]]*\])?\{([^}]+)\}", allsrc):
        for b in (m.group(1) or m.group(2)).split(","):
            b = b.strip()
            bibs.append(b if b.endswith(".bib") else b + ".bib")
    graphics = []
    for m in re.finditer(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", allsrc):
        graphics.append(m.group(1).strip())
    gdirs = [d.strip() for blk in re.findall(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\}\s*)+)\}", allsrc) for d in re.findall(r"\{([^{}]*)\}", blk)]
    miss_fig = []
    for g in graphics:
        base = os.path.dirname(main)
        cands = [os.path.join(base, d, g) for d in [""] + gdirs]
        if not any(os.path.isfile(c) or any(os.path.isfile(c + e) for e in FIG_EXT) for c in cands):
            miss_fig.append(g)
    miss_bib = [b for b in bibs if not os.path.isfile(os.path.join(os.path.dirname(main), b))]
    local_cls = os.path.isfile(os.path.join(os.path.dirname(main), (cls.group(2) if cls else "") + ".cls"))
    kpse = shutil.which("kpsewhich")
    miss_pkg = []
    if kpse:
        names = [(p["name"], ".sty") for p in pkgs] + ([(cls.group(2), ".cls")] if cls else [])
        for n, ext in names:
            if os.path.isfile(os.path.join(os.path.dirname(main), n + ext)):
                continue
            r = subprocess.run([kpse, n + ext], capture_output=True, text=True)
            if not r.stdout.strip():
                miss_pkg.append(n + ext)
    return OrderedDict([("main", os.path.relpath(main, root)), ("files", [os.path.relpath(p, root) for p in files]), ("missing_includes", missing_inc),
                        ("class", cls.group(2) if cls else None), ("class_options", cls.group(1) if cls else None), ("local_class", local_cls),
                        ("packages", pkgs), ("engine", engine), ("biblatex", biblatex), ("bibtool", bibtool), ("bib_files", bibs),
                        ("missing_bib", miss_bib), ("graphics", graphics), ("missing_graphics", miss_fig), ("missing_packages", miss_pkg)])


def tex_versions():
    out = OrderedDict()
    for exe in ("pdflatex", "xelatex", "lualatex", "latexmk", "bibtex", "biber"):
        p = shutil.which(exe)
        if not p:
            out[exe] = None
            continue
        try:
            r = subprocess.run([p, "--version"], capture_output=True, text=True, timeout=20)
            out[exe] = (r.stdout or r.stderr).strip().splitlines()[0][:120]
        except Exception:
            out[exe] = "present"
    return out


def cmd_scan(a):
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    task = C.case_task(case) if case_path else ""
    _tm = getattr(a, "task_md", None)
    if _tm and os.path.isfile(_tm):  # a case-specific task.md (not the generic topic statement) is part of the task
        _md = read(_tm)
        if _md.strip() and not C.GENERIC_TASK_MD_RE.search(_md):
            task = (task + "\ntask.md:\n" + _md[:8000]).strip()
    if os.path.isdir(src_dir()) and not a.force:
        print("NOTE %s already exists (your edits are kept); use --force to recopy from %s" % (src_dir(), a.input))
    else:
        if os.path.isdir(src_dir()):
            shutil.rmtree(src_dir())
        shutil.copytree(a.input, src_dir(), ignore=shutil.ignore_patterns("case.json", "task.md", "*.aux", "*.log", "*.out", "*.toc", "*.bbl", "*.blg", "*.fls", "*.fdb_latexmk", "*.synctex.gz"))
        orig = os.path.join(wd(), "orig")
        if os.path.isdir(orig):
            shutil.rmtree(orig)
        shutil.copytree(src_dir(), orig)
    mains = find_main(src_dir())
    problems = []
    if not mains:
        # no complete LaTeX document yet: the task is to write one (from a draft, notes, a template .cls ...) or to repair a broken one
        mats = sorted(os.path.relpath(p, src_dir()) for p in glob.glob(os.path.join(src_dir(), "**", "*"), recursive=True) if os.path.isfile(p))
        texs = [m for m in mats if m.endswith(".tex")]
        vers = tex_versions()
        st = {"task": task, "case_path": case_path, "input": a.input, "main": None, "facts": None, "tex": vers, "problems": [],
              "orig_hashes": {os.path.relpath(p, os.path.join(wd(), "orig")): sha(p) for p in glob.glob(os.path.join(wd(), "orig", "**", "*"), recursive=True) if os.path.isfile(p)}}
        jdump(st, os.path.join(wd(), "state.json"))
        print("CASE: %s" % (C.case_id(case, case_path) if case_path else "?"))
        print("TASK:\n" + (task or ""))
        print("OUTPUT CONTRACT:\n" + "\n".join(C.contract_summary(C.find_contract(case)[0] if case else None)))
        print("NO MAIN DOCUMENT: no .tex under %s has both \\documentclass and \\begin{document}." % a.input)
        print("MATERIALS copied to %s: %s" % (src_dir(), ", ".join(mats) or "none"))
        if texs:
            print("  .tex fragments / broken files: %s (a fragment without a preamble must be \\input from a new main file; a broken main file must be repaired)" % ", ".join(texs))
        print("TEX " + "; ".join("%s: %s" % (k, v or "not found") for k, v in vers.items()))
        print("\nNEXT: read the materials (PDF: pdftotext or PyMuPDF; .docx: unzip word/document.xml; .md/.txt: read_file), write the main file in %s "
              "(e.g. main.tex, using the given .cls/template if any), then texbuild.py build --main main.tex, lint, final --main main.tex" % src_dir())
        write_result_min(case, case_path, "partial", "no main .tex in the input; the LaTeX document has to be written from the materials")
        return 0
    main = mains[0]
    facts = project_facts(main, src_dir())
    vers = tex_versions()
    st = {"task": task, "case_path": case_path, "input": a.input, "main": facts["main"], "facts": facts, "tex": vers, "problems": problems,
          "orig_hashes": {os.path.relpath(p, os.path.join(wd(), "orig")): sha(p) for p in glob.glob(os.path.join(wd(), "orig", "**", "*"), recursive=True) if os.path.isfile(p)}}
    jdump(st, os.path.join(wd(), "state.json"))
    print("CASE: %s" % (C.case_id(case, case_path) if case_path else "?"))
    print("TASK (case.json, plus task.md when it is specific to this case):\n" + ((task or "")[:12000]))
    print("OUTPUT CONTRACT:\n" + "\n".join(C.contract_summary(C.find_contract(case)[0] if case else None)))
    print("PROJECT copied to %s (edit there; the original stays in %s/orig)" % (src_dir(), wd()))
    print("MAIN %s%s | class %s[%s]%s | engine %s | bibliography: %s %s" % (
        facts["main"], (" (other candidates: %s)" % ", ".join(os.path.relpath(m, src_dir()) for m in mains[1:])) if len(mains) > 1 else "",
        facts["class"], facts["class_options"] or "", " (local .cls)" if facts["local_class"] else "", facts["engine"], facts["bibtool"] or "none", ", ".join(facts["bib_files"])))
    print("FILES %s" % ", ".join(facts["files"]))
    print("PACKAGES %s" % ", ".join(p["name"] for p in facts["packages"]))
    for k, lab in (("missing_includes", "MISSING INCLUDE"), ("missing_bib", "MISSING BIB"), ("missing_graphics", "MISSING FIGURE"), ("missing_packages", "NOT INSTALLED")):
        for x in facts[k]:
            print("  %s %s" % (lab, x if isinstance(x, str) else "%s (in %s)" % (x["include"], x["file"])))
    print("TEX " + "; ".join("%s: %s" % (k, v or "not found") for k, v in vers.items()))
    if not vers.get("pdflatex") and not vers.get("xelatex"):
        print("PROBLEM no TeX engine in this environment: build cannot run; use lint and report status partial")
    print("\nNEXT: texbuild.py build (compile + diagnose), texbuild.py lint, edit files in %s, repeat; finish with texbuild.py final" % src_dir())
    write_result_min(case, case_path, "partial", "draft from texbuild.py scan")
    return 0


def write_result_min(case, case_path, status, reason):
    _c, fields = C.find_contract(case) if case else (None, [])
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", status), ("status_reason", reason)])
    for f in fields:
        res.setdefault(f, None)
    jdump(res, os.path.join(OUT, "result.json"))


# ============================================================== build + diagnose
ERR_RULES = [
    (r"Undefined control sequence", "undefined_command", "a command is not defined: misspelt, or its package is not loaded (check the token at the end of the l.<n> line)"),
    (r"LaTeX Error: File `([^']+)' not found", "missing_file", "file not found: install the package / add the file, or fix the name/path"),
    (r"LaTeX Error: Unknown option `([^']+)' for package `([^']+)'", "bad_option", "package option not supported by this version"),
    (r"Missing \$ inserted", "missing_dollar", "math-only command or ^/_ used in text mode; wrap in $...$ or escape the character"),
    (r"Extra alignment tab has been changed to \\cr", "extra_tab", "a table row has more & cells than the column specification"),
    (r"Misplaced alignment tab character &", "misplaced_tab", "& outside a tabular/align environment; escape as \\&"),
    (r"Missing \} inserted|Extra \}, or forgotten|Missing \{ inserted|Too many \}'s", "brace", "unbalanced braces"),
    (r"Runaway argument|Paragraph ended before .* was complete|File ended while scanning", "runaway", "an argument is not closed (missing } or blank line inside an argument)"),
    (r"LaTeX Error: \\begin\{(\w+)\} on input line (\d+) ended by \\end\{(\w+)\}", "env_mismatch", "\\begin/\\end mismatch"),
    (r"LaTeX Error: Environment (\S+) undefined", "undefined_env", "environment not defined: load its package or fix the name"),
    (r"LaTeX Error: Command (\S+) already defined", "redefined", "command defined twice (two packages or \\newcommand clash); use \\renewcommand or drop one package"),
    (r"LaTeX Error: Option clash for package (\S+)", "option_clash", "package loaded twice with different options (often by the class); pass options via \\PassOptionsToPackage before \\documentclass"),
    (r"LaTeX Error: Unicode character (.) \(U\+([0-9A-F]+)\)", "unicode", "character not available with pdflatex: use xelatex/lualatex, or an ASCII/LaTeX equivalent"),
    (r"Package inputenc Error: Unicode character", "unicode", "character not available with pdflatex: use xelatex, or replace the character"),
    (r"Package fontspec Error: The font \"([^\"]+)\" cannot be found", "font", "font not installed: use an installed font (fc-list) or ship the font file"),
    (r"Font .* not loadable|Font \\\S+ .* not loadable", "font", "TFM/font not available"),
    (r"LaTeX Error: Something's wrong--perhaps a missing \\item", "missing_item", "list environment without \\item, or \\\\ in the wrong place"),
    (r"LaTeX Error: There's no line here to end", "no_line_end", "\\\\ used at the start of a paragraph or after a vertical command"),
    (r"LaTeX Error: Can be used only in preamble", "preamble_only", "a preamble-only command (\\usepackage…) appears after \\begin{document}"),
    (r"LaTeX Error: Missing \\begin\{document\}", "no_begin_document", "text before \\begin{document} or a broken preamble"),
    (r"Illegal parameter number in definition", "macro_param", "# in a macro definition or text; escape as \\#"),
    (r"Double subscript|Double superscript", "double_script", "x_a_b: use x_{a_b} or braces"),
    (r"Display math should end with \$\$|Bad math environment delimiter", "math_delim", "mismatched math delimiters"),
    (r"Argument of .* has an extra \}", "extra_brace_arg", "fragile command inside a moving argument or unbalanced braces"),
    (r"I can't find file `([^']+)'", "missing_file", "file not found"),
    (r"Emergency stop", "emergency_stop", "fatal error; see the first error above"),
    (r"Fatal error occurred, no output PDF file produced", "no_pdf", "compilation failed"),
    (r"TeX capacity exceeded", "capacity", "infinite recursion (a macro calls itself) or huge input"),
]
WARN_RULES = [
    (r"Citation `([^']+)' on page \d+ undefined|Citation '([^']+)' on page \d+ undefined|citation `([^']+)' undefined", "undefined_citation"),
    (r"Reference `([^']+)' on page \d+ undefined", "undefined_reference"),
    (r"Label `([^']+)' multiply defined", "duplicate_label"),
    (r"There were undefined references", "undefined_refs_summary"),
    (r"Label\(s\) may have changed\. Rerun", "rerun"),
    (r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)", "overfull_hbox"),
    (r"Overfull \\vbox \((\d+(?:\.\d+)?)pt too high\)", "overfull_vbox"),
    (r"Float too large for page by (\d+(?:\.\d+)?)pt", "float_too_large"),
    (r"`h' float specifier changed to `ht'", "float_specifier"),
    (r"Font shape `([^']+)' undefined", "font_shape"),
    (r"Missing character: There is no (.) in font", "missing_glyph"),
    (r"Empty `thebibliography' environment", "empty_bibliography"),
    (r"I didn't find a database entry for \"([^\"]+)\"", "bibtex_missing_entry"),
    (r"Warning--I didn't find a database entry for \"([^\"]+)\"", "bibtex_missing_entry"),
    (r"WARN - I didn't find a database entry for '([^']+)'", "biber_missing_entry"),
    (r"Warning--empty (\w+) in (\S+)", "bibtex_empty_field"),
]


def parse_log(log, root):
    """Errors with file:line from -file-line-error output and the l.<n> context."""
    errs, warns = [], []
    lines = log.splitlines()
    for i, ln in enumerate(lines):
        m = re.match(r"^(\.?/?[^:\s]+\.(?:tex|sty|cls|bbl|ltx|def|cfg)):(\d+): (.*)$", ln) or (re.match(r"^! (.*)$", ln) and (None, None, re.match(r"^! (.*)$", ln).group(1)))
        if not m:
            continue
        if isinstance(m, tuple):
            f, line, msg = m
        else:
            f, line, msg = m.group(1), int(m.group(2)), m.group(3)
        ctx = []
        for j in range(i + 1, min(i + 8, len(lines))):
            ctx.append(lines[j])
            lm = re.match(r"^l\.(\d+) (.*)$", lines[j])
            if lm:
                line = line or int(lm.group(1))
                ctx.append(lines[j + 1] if j + 1 < len(lines) else "")
                break
        full = msg + " " + " ".join(ctx[:2])
        cls, hint = "other", "see the log context"
        for rx, c, h in ERR_RULES:
            mm = re.search(rx, msg) or re.search(rx, full)
            if mm:
                cls, hint = c, h
                if c in ("missing_file", "font", "unicode", "undefined_env", "option_clash", "redefined"):
                    hint += " [%s]" % mm.group(1)
                break
        tok = None
        lm = next((x for x in ctx if re.match(r"^l\.\d+ ", x)), None)
        if lm and cls == "undefined_command":
            tm = re.search(r"(\\[A-Za-z@]+)\s*$", lm)
            tok = tm.group(1) if tm else None
            if tok:
                hint += " [%s]" % tok
        errs.append(OrderedDict([("file", (f or "").lstrip("./") or None), ("line", line), ("message", msg.strip()), ("class", cls), ("hint", hint),
                                 ("token", tok), ("context", [c for c in ctx if c.strip()][:4])]))
    for rx, cls in WARN_RULES:
        for m in re.finditer(rx, log):
            val = next((g for g in m.groups() if g), None) if m.groups() else None
            warns.append({"class": cls, "value": val, "text": m.group(0)[:160]})
    # overfull boxes: attach source lines ("in paragraph at lines 12--14")
    for m in re.finditer(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\) (?:in paragraph|in alignment|detected) at lines? (\d+)(?:--(\d+))?", log):
        for w in warns:
            if w["class"] == "overfull_hbox" and w["value"] == m.group(1) and "lines" not in w:
                w["lines"] = "%s-%s" % (m.group(2), m.group(3) or m.group(2))
                break
    return errs, warns


COMMON_PKGS = ("amsmath amssymb amsthm mathtools graphicx xcolor hyperref booktabs multirow tabularx longtable array siunitx geometry fontenc inputenc "
               "babel natbib biblatex cleveref caption subcaption float algorithm algorithmic algorithm2e algorithmicx algpseudocode listings "
               "enumitem tikz pgfplots xeCJK ctex fontspec url microtype setspace fancyhdr titlesec appendix makecell threeparttable "
               "bm upgreek physics cite lipsum times mathptmx newtxtext newtxmath wrapfig placeins diagbox").split()


def locate_errors(errs, facts):
    """Fill file:line for errors TeX reports without them; mark follow-on errors; suggest package names."""
    import difflib as _dl
    files = [os.path.join(src_dir(), f) for f in facts["files"]]
    real = 0
    for e in errs:
        if e["class"] in ("emergency_stop", "no_pdf"):
            e["consequence"] = True
        else:
            real += 1
            if real > 1:
                e["possibly_cascade"] = True
        if e["class"] == "missing_file":
            m = re.search(r"`([^']+)'", e["message"])
            name = m.group(1) if m else ""
            stem = os.path.splitext(name)[0]
            for p in files:
                for i, ln in enumerate(read(p).splitlines(), 1):
                    if re.search(r"\\(usepackage|RequirePackage|documentclass|input|include|includegraphics|bibliography)\b[^\n]*[{,]\s*%s\s*[},]" % re.escape(stem), ln) or \
                            (stem and re.search(r"\{[^}]*%s[^}]*\}" % re.escape(stem), ln) and "\\" in ln):
                        e["file"], e["line"] = os.path.relpath(p, src_dir()), i
                        break
                if e.get("file"):
                    break
            if name.endswith(".sty"):
                near = _dl.get_close_matches(stem, COMMON_PKGS, n=1, cutoff=0.7)
                if near:
                    e["hint"] += " -- did you mean '%s'?" % near[0]
        if e["class"] == "undefined_command" and e.get("token"):
            cmd = e["token"].lstrip("\\")
            near = _dl.get_close_matches(cmd, ["textbf", "textit", "emph", "section", "subsection", "label", "ref", "cite", "caption", "includegraphics",
                                                "begin", "end", "frac", "sqrt", "mathbf", "mathrm", "left", "right", "item", "footnote", "url", "href",
                                                "textsc", "underline", "centering", "hline", "toprule", "midrule", "bottomrule", "multicolumn", "multirow",
                                                "SI", "si", "qty", "unit", "cref", "eqref", "autoref", "citep", "citet", "mathcal", "mathbb", "operatorname"], n=1, cutoff=0.75)
            if near:
                e["hint"] += " -- did you mean '\\%s'?" % near[0]


def run_engine(cmd, cwd, timeout):
    t0 = time.time()
    try:
        env = dict(os.environ, max_print_line="10000", error_line="254", half_error_line="238")  # no 79-column wrapping of log messages
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace"), round(time.time() - t0, 1)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT after %ss (an infinite loop or interactive prompt)" % timeout, round(time.time() - t0, 1)


def compile_project(main_rel, engine=None, passes=None, tag="build", timeout=180):
    st = jload(os.path.join(wd(), "state.json"), {})
    facts = project_facts(os.path.join(src_dir(), main_rel), src_dir())
    engine = engine if engine and engine != "auto" else facts["engine"]
    exe = shutil.which(engine)
    bdir = os.path.join(wd(), tag)
    if os.path.isdir(bdir):
        shutil.rmtree(bdir)
    shutil.copytree(src_dir(), bdir)
    mdir = os.path.join(bdir, os.path.dirname(main_rel))
    name = os.path.splitext(os.path.basename(main_rel))[0]
    rec = OrderedDict([("engine", engine), ("main", main_rel), ("steps", []), ("passes", 0)])
    if not exe:
        rec["error"] = "engine %s not installed" % engine
        return rec, facts, bdir
    eng = [exe, "-interaction=nonstopmode", "-file-line-error", os.path.basename(main_rel)]  # no halt: collect all errors in one pass
    logs, outs = [], []
    n = 0
    max_p = passes or 4

    def one_pass():
        nonlocal n
        n += 1
        rc, out, dt = run_engine(eng, mdir, timeout)
        rec["steps"].append({"cmd": " ".join([engine] + eng[1:]), "rc": rc, "seconds": dt})
        logp = os.path.join(mdir, name + ".log")
        log = read(logp) if os.path.exists(logp) else out
        logs.append(log)
        outs.append(out)
        return rc, log
    rc, log = one_pass()
    if rc == 0 and facts["bibtool"]:
        tool = shutil.which(facts["bibtool"])
        if tool:
            rcb, outb, dtb = run_engine([tool, name], mdir, 120)
            blg = os.path.join(mdir, name + ".blg")
            rec["steps"].append({"cmd": "%s %s" % (facts["bibtool"], name), "rc": rcb, "seconds": dtb})
            rec["bib_log"] = (read(blg) if os.path.exists(blg) else outb)[-6000:]
            rec["bib_rc"] = rcb
            bib_errs = [ln.strip() for ln in (rec["bib_log"] + "\n" + outb).splitlines()
                        if re.search(r"^ERROR - |error message|I couldn't open|I found no \\(?:bibdata|bibstyle|citation)|Repeated entry|^FATAL", ln.strip())]
            rec["bib_errors"] = list(dict.fromkeys(bib_errs))[:20]
        else:
            rec["bib_log"] = "%s not installed" % facts["bibtool"]
    while rc == 0 and n < max_p:
        rc, log = one_pass()
        if rc != 0:
            break
        if not re.search(r"Rerun to get|Label\(s\) may have changed|Rerun LaTeX|There were undefined references|There were undefined citations|Please rerun|Please \(re\)run", log) and n >= 2:
            break
    rec["passes"] = n
    rec["converged"] = rc == 0 and not re.search(r"Label\(s\) may have changed|Rerun to get", log)
    pdf = os.path.join(mdir, name + ".pdf")
    errs, warns = parse_log(log, bdir)
    rec["pdf"] = pdf if os.path.exists(pdf) and rc == 0 and not errs else None
    if rec.get("bib_log"):
        _e, bw = parse_log(rec["bib_log"], bdir)
        warns += bw
    locate_errors(errs, facts)
    for be in rec.get("bib_errors") or []:
        errs.append(OrderedDict([("file", (name + ".blg")), ("line", None), ("message", be[:300]), ("class", "bibliography_tool"),
                                 ("hint", "%s reported an error: fix the .bib entry / \\bibliography or \\addbibresource file named here" % facts["bibtool"]), ("token", None), ("context", [])]))
    if rc != 0 and not errs:  # e.g. xdvipdfmx:fatal, kpathsea, missing engine binary: only in the console output
        tail = [ln for ln in "\n".join(outs[-1:] + logs[-1:]).splitlines()[-80:] if re.search(r"fatal|error|not found|cannot|can't", ln, re.I)]
        errs.append(OrderedDict([("file", None), ("line", None), ("message", ("; ".join(tail[-3:]) or "engine exited with code %s" % rc)[:300]), ("class", "engine_failed"),
                                 ("hint", "the engine failed without a TeX error in the log: read build.log / the console lines quoted here"), ("token", None), ("context", [])]))
    rec["errors"] = errs
    rec["warnings"] = warns
    rec["log_tail"] = log[-3000:]
    rec["rc"] = rc
    if rec["pdf"]:
        try:
            r = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, timeout=20)
            m = re.search(r"Pages:\s+(\d+)", r.stdout)
            rec["pages"] = int(m.group(1)) if m else None
        except Exception:
            rec["pages"] = None
    return rec, facts, bdir


def print_build(rec, facts):
    print("BUILD %s with %s: %s after %d pass(es)%s" % (rec["main"], rec["engine"], "OK" if rec.get("pdf") else "FAILED", rec["passes"],
                                                        (" | %s pages" % rec.get("pages")) if rec.get("pages") else ""))
    for s in rec["steps"]:
        print("  $ %s -> rc=%s (%ss)" % (s["cmd"], s["rc"], s["seconds"]))
    if rec.get("error"):
        print("PROBLEM " + rec["error"])
    seen = set()
    for e in rec.get("errors", []):
        k = (e["file"], e["line"], e["class"])
        if k in seen:
            continue
        seen.add(k)
        if e.get("consequence"):
            print("  (follow-on: %s)" % e["message"][:80])
            continue
        print("ERROR%s %s:%s [%s] %s\n      -> %s%s" % (" (may be a cascade of the first)" if e.get("possibly_cascade") else "", e["file"] or "?", e["line"] or "?", e["class"], e["message"][:140], e["hint"],
                                                    ("\n      context: " + " | ".join(x.strip()[:80] for x in e["context"][:2])) if e["context"] else ""))
        if e["file"] and e["line"]:
            p = os.path.join(src_dir(), e["file"])
            if os.path.isfile(p):
                L = read(p).splitlines()
                k0 = int(e["line"])
                for j in range(max(1, k0 - 1), min(len(L), k0 + 1) + 1):
                    print("      %s%5d| %s" % (">" if j == k0 else " ", j, L[j - 1][:160]))
    wc = Counter(w["class"] for w in rec.get("warnings", []))
    if wc:
        print("WARNINGS %s" % dict(wc))
    shown = set()
    for w in rec.get("warnings", []):
        if (w["class"], w["value"]) in shown:
            continue
        shown.add((w["class"], w["value"]))
        if w["class"] in ("undefined_citation", "undefined_reference", "duplicate_label", "bibtex_missing_entry", "biber_missing_entry", "float_too_large",
                          "missing_glyph", "font_shape") or (w["class"] == "overfull_hbox" and float(w["value"] or 0) > 5):
            print("  WARN %s %s%s" % (w["class"], w["value"] or "", (" (source lines %s)" % w["lines"]) if w.get("lines") else ""))
    real = [e for e in rec.get("errors", []) if not e.get("consequence")]
    if real:
        first = real[0]
        print("\nFIRST ERROR is usually the root cause: fix %s:%s (%s) first, then rebuild." % (first["file"], first["line"], first["class"]))


def resolve_main(a, st):
    """--main, else the main file found by scan, else a main file the agent has since created in the work copy."""
    if a.main:
        return a.main
    if st.get("main") and os.path.isfile(os.path.join(src_dir(), st["main"])):
        return st["main"]
    found = find_main(src_dir())
    if found:
        return os.path.relpath(found[0], src_dir())
    print("NO MAIN .tex yet in %s: write one (\\documentclass ... \\begin{document} ... \\end{document}) and pass --main FILE" % src_dir())
    return None


def cmd_build(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run texbuild.py scan first")
        return 1
    main = resolve_main(a, st)
    if not main:
        return 1
    rec, facts, _b = compile_project(main, a.engine, a.passes)
    hist = jload(os.path.join(wd(), "history.json"), []) or []
    hist.append({"time": time.strftime("%H:%M:%S"), "ok": bool(rec.get("pdf")), "errors": len(rec.get("errors") or []),
                 "first_error": (rec["errors"][0]["class"] + " " + str(rec["errors"][0]["file"]) + ":" + str(rec["errors"][0]["line"])) if rec.get("errors") else None,
                 "warnings": dict(Counter(w["class"] for w in rec.get("warnings", [])))})
    jdump(hist, os.path.join(wd(), "history.json"))
    jdump(rec, os.path.join(wd(), "last_build.json"))
    print_build(rec, facts)
    return 0


# ============================================================== lint
def brace_group(t, pos):
    """('content', end) for a {...} group starting at t[pos] (after whitespace)."""
    while pos < len(t) and t[pos].isspace():
        pos += 1
    if pos >= len(t) or t[pos] != "{":
        return "", pos
    d, k = 0, pos
    while k < len(t):
        if t[k] == "{" and (k == 0 or t[k - 1] != "\\"):
            d += 1
        elif t[k] == "}" and t[k - 1] != "\\":
            d -= 1
            if d == 0:
                return t[pos + 1:k], k + 1
        k += 1
    return t[pos + 1:], len(t)


def count_columns(spec):
    """Number of columns in a tabular spec: expands *{n}{..}, skips @{} !{} >{} <{} and | ."""
    n, i = 0, 0
    while i < len(spec):
        c = spec[i]
        if c == "*":
            num, j = brace_group(spec, i + 1)
            inner, j = brace_group(spec, j)
            try:
                n += int(num) * count_columns(inner)
            except ValueError:
                pass
            i = j
            continue
        if c in "@!><":
            _g, i = brace_group(spec, i + 1)
            continue
        if c in "pmbw":
            _g, i = brace_group(spec, i + 1)
            if c == "w":
                _g, i = brace_group(spec, i)
            n += 1
            continue
        if c == "[":
            j = spec.find("]", i)
            i = j + 1 if j > 0 else len(spec)
            continue
        if c in "lcrXSLCRJ":
            n += 1
        elif c == "{":
            _g, i = brace_group(spec, i)
            continue
        elif c.isalpha():  # \newcolumntype letters, dcolumn D{.}{.}{2}, P{2cm}, W{c}{2cm} ...: one column, skip its arguments
            n += 1
            i += 1
            while i < len(spec) and spec[i] == "{":
                _g, i = brace_group(spec, i)
            continue
        i += 1
    return n


def lint_project(main_rel):
    root = src_dir()
    facts = project_facts(os.path.join(root, main_rel), root)
    files = [os.path.join(root, f) for f in facts["files"]]
    issues = []
    labels, refs, cites = {}, [], []
    for p in files:
        rel = os.path.relpath(p, root)
        raw = read(p)
        lines = raw.splitlines()
        in_float = None
        for i, ln in enumerate(lines, 1):
            s = strip_comments(ln)
            for m in re.finditer(r"\\label\{([^}]+)\}", s):
                labels.setdefault(m.group(1), []).append("%s:%d" % (rel, i))
            for m in re.finditer(r"\\(?:ref|eqref|autoref|cref|Cref|pageref|nameref)\{([^}]+)\}", s):
                for k in m.group(1).split(","):
                    refs.append((k.strip(), "%s:%d" % (rel, i)))
            for m in re.finditer(r"\\(?:cite|citep|citet|parencite|textcite|autocite|footcite|citeauthor|citeyear|nocite)\*?(?:\[[^\]]*\]){0,2}\{([^}]+)\}", s):
                for k in m.group(1).split(","):
                    cites.append((k.strip(), "%s:%d" % (rel, i)))
            if re.search(r"(?<!\\)\$\$", s):
                issues.append(("REVIEW", rel, i, "math", "$$...$$ is plain TeX; use \\[...\\] or equation/equation*"))
            if re.search(r"\\begin\{eqnarray\*?\}", s):
                issues.append(("REVIEW", rel, i, "math", "eqnarray has inconsistent spacing; use align (amsmath)"))
            if re.search(r"\\resizebox\{[^}]*\\(textwidth|linewidth|columnwidth)", s) or re.search(r"\\scalebox\{0?\.\d+\}", s):
                issues.append(("REVIEW", rel, i, "table", "scaling a table/figure to fit hides overflow and shrinks the font; adjust columns (tabularx, p{}, smaller \\tabcolsep) instead"))
            m = re.search(r"\\begin\{(figure|table)\*?\}", s)
            if m:
                in_float = {"kind": m.group(1), "start": i, "caption": None, "label": None}
            if in_float:
                if "\\caption" in s and in_float["caption"] is None:
                    in_float["caption"] = i
                if re.search(r"\\begin\{sub(?:figure|table)\}", s):
                    in_float["sub"] = True
                sub_line = in_float.get("sub") or re.search(r"\\(?:subcaptionbox|subfloat|subcaption)\b|\\end\{sub(?:figure|table)\}", s)
                if re.search(r"\\end\{sub(?:figure|table)\}", s):
                    in_float["sub"] = False
                if "\\label" in s and in_float["label"] is None and not sub_line:
                    in_float["label"] = i
                if re.search(r"\\end\{(figure|table)\*?\}", s):
                    if in_float["label"] and in_float["caption"] and in_float["label"] < in_float["caption"]:
                        issues.append(("CHECK", rel, in_float["label"], "float", "\\label before \\caption in a %s: references will point to the section number" % in_float["kind"]))
                    if in_float["label"] and not in_float["caption"]:
                        issues.append(("CHECK", rel, in_float["label"], "float", "%s has a \\label but no \\caption: \\ref gives the section number" % in_float["kind"]))
                    in_float = None
            if re.search(r"\\begin\{(figure|table)\}\[h\]", s):
                issues.append(("REVIEW", rel, i, "float", "[h] alone is often overridden; use [htbp] or [tbp]"))
            if re.search(r"(?<![\\$\w])(\d+(?:\.\d+)?)\s?(mm|cm|nm|μm|kg|mg|ms|Hz|kHz|MHz|GHz|eV|K|°C|%)(?=[\s,.;)])", s) and re.search(r"\$[^$]*\d+\s*(mm|cm|nm|kg|ms|Hz|eV)[^$]*\$", s):
                issues.append(("REVIEW", rel, i, "units", "unit typeset inside math (italic); use \\,\\mathrm{} or siunitx \\SI/\\qty"))
            if re.search(r"(?<!\\)\b(et al)\. (?=[a-z])", s):
                issues.append(("REVIEW", rel, i, "spacing", "'et al. ' followed by lower-case: use 'et al.\\ ' to avoid sentence spacing"))
            if re.search(r"\s\\cite|\s\\ref\{", s) and not re.search(r"~\\(cite|ref)", s) and re.search(r"(Fig\.|Table|Eq\.|Section|Figure)\s\\ref", s):
                issues.append(("REVIEW", rel, i, "spacing", "use a non-breaking space: Figure~\\ref{...}"))
        # tabular column count
        body_src = strip_comments(raw)
        for m in re.finditer(r"\\begin\{(tabular\*?|tabularx|tabulary|longtable|array)\}", body_src):
            env = m.group(1)
            pos = m.end()
            args = []
            for _k in range(2 if env in ("tabular*", "tabularx", "tabulary") else 1):
                while pos < len(body_src) and body_src[pos] in " \n[":
                    if body_src[pos] == "[":
                        pos = body_src.find("]", pos) + 1
                    else:
                        pos += 1
                g, pos = brace_group(body_src, pos)
                args.append(g)
            spec = args[-1] if args else ""
            ncol = count_columns(spec)
            endm = body_src.find("\\end{%s}" % env, pos)
            body = body_src[pos:endm if endm > 0 else len(body_src)]
            line0 = body_src[:pos].count("\n") + 1
            flat = body
            for _ in range(4):  # nested environments (inner tabular, pmatrix, cases) and \makecell{a \\ b} are one cell
                flat2 = re.sub(r"\\begin\{([A-Za-z*]+)\}(?:(?!\\begin\{).)*?\\end\{\1\}", "X", flat, flags=re.S)
                flat2 = re.sub(r"\\(?:makecell|shortstack|thead|specialcell)(?:\[[^\]]*\])?\{[^{}]*\}", "X", flat2)
                if flat2 == flat:
                    break
                flat = flat2
            for row in re.split(r"\\\\(?:\[[^\]]*\])?", flat):
                r2 = re.sub(r"\\(hline|toprule|midrule|bottomrule|cline\{[^}]*\}|cmidrule(\([^)]*\))?\{[^}]*\}|addlinespace(\[[^\]]*\])?)", "", row).strip()
                if not r2 or not ncol:
                    continue
                cells = 1 + len(re.findall(r"(?<!\\)&", r2))
                span = sum(int(x) - 1 for x in re.findall(r"\\multicolumn\{(\d+)\}", r2))
                if cells + span > ncol:
                    off = body.find(r2[:20]) if r2[:20] in body else body.find(row)
                    issues.append(("CHECK", rel, line0 + body[:max(0, off)].count("\n"), "table",
                                   "row has %d cells but the column spec '%s' has %d columns" % (cells + span, spec[:30], ncol)))
    for k, locs in labels.items():
        if len(locs) > 1:
            issues.append(("CHECK", locs[1].split(":")[0], int(locs[1].split(":")[1]), "label", "label '%s' defined %d times (%s)" % (k, len(locs), ", ".join(locs))))
    for k, loc in refs:
        if k not in labels:
            issues.append(("CHECK", loc.split(":")[0], int(loc.split(":")[1]), "ref", "\\ref{%s} has no \\label" % k))
    bibkeys = set()
    for b in facts["bib_files"]:
        p = os.path.join(os.path.dirname(os.path.join(root, main_rel)), b)
        if os.path.isfile(p):
            bibkeys |= set(re.findall(r"@\s*\w+\s*\{\s*([^,\s]+)\s*,", read(p)))
    bibitems = set()
    for p in files:
        bibitems |= set(re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", read(p)))
    known = bibkeys | bibitems
    if facts["bib_files"] or bibitems:
        for k, loc in cites:
            if k not in known and k != "*":
                issues.append(("CHECK", loc.split(":")[0], int(loc.split(":")[1]), "cite", "\\cite{%s}: no entry in %s" % (k, ", ".join(facts["bib_files"]) or "thebibliography")))
    elif cites:
        issues.append(("CHECK", facts["main"], 1, "cite", "%d \\cite commands but no bibliography (\\bibliography / \\addbibresource / thebibliography)" % len(cites)))
    used = {k for k, _ in cites}
    unused = sorted(k for k in bibkeys if k not in used) if not any(k == "*" for k, _ in cites) else []
    for x in facts["missing_includes"]:
        issues.append(("CHECK", x["file"], 1, "file", "\\input/\\include '%s' not found" % x["include"]))
    for g in facts["missing_graphics"]:
        issues.append(("CHECK", facts["main"], 1, "figure", "graphic '%s' not found" % g))
    for b in facts["missing_bib"]:
        issues.append(("CHECK", facts["main"], 1, "bib", "bibliography file '%s' not found" % b))
    for pkg in facts["missing_packages"]:
        issues.append(("CHECK", facts["main"], 1, "package", "%s is not installed in this TeX distribution" % pkg))
    return issues, {"labels": len(labels), "refs": len(refs), "cites": len(cites), "bib_entries": len(bibkeys), "unused_bib_entries": unused}


def cmd_lint(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run texbuild.py scan first")
        return 1
    main = resolve_main(a, st)
    if not main:
        return 1
    issues, stats = lint_project(main)
    for lvl, f, ln, cat, msg in sorted(issues, key=lambda x: (x[0] != "CHECK", x[1], x[2])):
        print("%s %s:%s [%s] %s" % (lvl, f, ln, cat, msg))
    print("labels %d, refs %d, cites %d, bib entries %d, unused bib entries: %s" % (stats["labels"], stats["refs"], stats["cites"], stats["bib_entries"],
                                                                                   ", ".join(stats["unused_bib_entries"][:15]) or "none"))
    jdump({"issues": issues, "stats": stats}, os.path.join(wd(), "last_lint.json"))
    return 0


# ============================================================== final
def cmd_final(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run texbuild.py scan first")
        return 1
    case_path = st.get("case_path")
    case = C.load_case(case_path)[0] if case_path else {}
    plan = jload(os.path.join(wd(), "plan.json"), {}) or {}
    main = resolve_main(a, st)
    if not main:
        return 1
    rec, facts, bdir = compile_project(main, a.engine, a.passes, tag="final")
    st["facts"], st["main"] = facts, main  # files / main as they are now (the agent may have renamed or added files)
    issues, stats = lint_project(main)
    os.makedirs(OUT, exist_ok=True)
    # deliver the edited sources
    proj = os.path.join(OUT, plan.get("output_dir") or "project")
    if os.path.isdir(proj):
        shutil.rmtree(proj)
    shutil.copytree(src_dir(), proj, ignore=shutil.ignore_patterns("*.aux", "*.log", "*.out", "*.toc", "*.bbl", "*.blg", "*.fls", "*.fdb_latexmk", "*.synctex.gz", "*.pdf"))
    if rec.get("pdf"):
        shutil.copyfile(rec["pdf"], os.path.join(OUT, os.path.splitext(os.path.basename(main))[0] + ".pdf"))
        # keep figure PDFs that belong to the project
        for p in glob.glob(os.path.join(src_dir(), "**", "*.pdf"), recursive=True):
            dst = os.path.join(proj, os.path.relpath(p, src_dir()))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(p, dst)
    logp = os.path.join(bdir, os.path.dirname(main), os.path.splitext(os.path.basename(main))[0] + ".log")
    if os.path.exists(logp):
        shutil.copyfile(logp, os.path.join(OUT, "build.log"))
    # diff vs original
    orig = os.path.join(wd(), "orig")
    diffs, changed = [], []
    for p in sorted(glob.glob(os.path.join(src_dir(), "**", "*"), recursive=True)):
        if not os.path.isfile(p) or not p.endswith(TEXT_EXT):
            continue
        rel = os.path.relpath(p, src_dir())
        o = os.path.join(orig, rel)
        new = read(p).splitlines(keepends=True)
        old = read(o).splitlines(keepends=True) if os.path.exists(o) else []
        if new != old:
            d = list(difflib.unified_diff(old, new, "a/" + rel, "b/" + rel, n=2))
            diffs += d
            changed.append({"file": rel, "status": "modified" if old else "added", "lines_added": sum(1 for x in d if x.startswith("+") and not x.startswith("+++")),
                            "lines_removed": sum(1 for x in d if x.startswith("-") and not x.startswith("---"))})
    for p in sorted(glob.glob(os.path.join(orig, "**", "*"), recursive=True)):
        rel = os.path.relpath(p, orig)
        if os.path.isfile(p) and not os.path.exists(os.path.join(src_dir(), rel)):
            changed.append({"file": rel, "status": "deleted"})
    with open(os.path.join(OUT, "changes.diff"), "w", encoding="utf-8") as fh:
        fh.writelines(diffs)
    hist = jload(os.path.join(wd(), "history.json"), []) or []
    ok = bool(rec.get("pdf"))
    und = [w for w in rec.get("warnings", []) if w["class"] in ("undefined_citation", "undefined_reference", "bibtex_missing_entry", "biber_missing_entry")]
    dup = [w for w in rec.get("warnings", []) if w["class"] == "duplicate_label"]
    over = [w for w in rec.get("warnings", []) if w["class"] in ("overfull_hbox",) and float(w["value"] or 0) > 5]
    lint_checks = [i for i in issues if i[0] == "CHECK"]
    record = OrderedDict([
        ("main", main), ("engine", rec["engine"]), ("bibliography_tool", facts["bibtool"]), ("class", facts["class"]), ("class_options", facts["class_options"]),
        ("packages", [p["name"] for p in facts["packages"]]), ("package_versions", package_versions(logp) if os.path.exists(logp) else {}),
        ("tex_distribution", st.get("tex")), ("commands", [s["cmd"] for s in rec["steps"]]), ("passes", rec["passes"]), ("converged", rec.get("converged")),
        ("result", "PDF produced" if ok else "FAILED"), ("pages", rec.get("pages")),
        ("reproduce", "latexmk -%s -interaction=nonstopmode -file-line-error %s" % ({"pdflatex": "pdf", "xelatex": "xelatex", "lualatex": "lualatex"}.get(rec["engine"], "pdf"), os.path.basename(main))),
        ("input_sha256_16", {k: v for k, v in st.get("orig_hashes", {}).items()}),
        ("output_sha256_16", {os.path.relpath(p, OUT): sha(p) for p in glob.glob(os.path.join(OUT, "*.pdf"))}),
        ("attempt_history", hist)])
    jdump(record, os.path.join(OUT, "build_record.json"))
    with open(os.path.join(OUT, "build_report.md"), "w", encoding="utf-8") as fh:
        fh.write("# Build report\n\n- main: `%s`, class `%s`, engine `%s`, bibliography `%s`\n- result: **%s** after %d pass(es)%s\n- reproduce: `%s`\n\n" % (
            main, facts["class"], rec["engine"], facts["bibtool"] or "none", record["result"], rec["passes"], (", %s pages" % rec.get("pages")) if rec.get("pages") else "", record["reproduce"]))
        fh.write("## Remaining errors\n\n" + ("".join("- %s:%s [%s] %s -> %s\n" % (e["file"], e["line"], e["class"], e["message"][:120], e["hint"]) for e in rec.get("errors", [])) or "- none\n"))
        fh.write("\n## Warnings\n\n" + ("".join("- %s %s\n" % (w["class"], w["value"] or "") for w in rec.get("warnings", []) if w["class"] not in ("rerun",)) or "- none\n"))
        fh.write("\n## Lint\n\n" + ("".join("- %s %s:%s [%s] %s\n" % i for i in issues) or "- none\n"))
        fh.write("\n## Changed files\n\n" + ("".join("- %s (%s, +%s/-%s)\n" % (c["file"], c["status"], c.get("lines_added", "-"), c.get("lines_removed", "-")) for c in changed) or "- none\n"))
        fh.write("\n## Fix log (attempts)\n\n" + "".join("- %s: %s, %d error(s)%s\n" % (h["time"], "OK" if h["ok"] else "failed", h["errors"], (" first: " + h["first_error"]) if h["first_error"] else "") for h in hist))
    checks = []
    if not ok:
        checks.append("final build failed: %s" % ("; ".join("%s:%s %s" % (e["file"], e["line"], e["class"]) for e in rec.get("errors", [])[:3]) or rec.get("error") or "see build.log"))
    for w in und:
        checks.append("unresolved %s %s" % (w["class"], w["value"]))
    for w in dup:
        checks.append("duplicate label %s" % w["value"])
    for i in lint_checks:
        checks.append("%s:%s %s" % (i[1], i[2], i[4]))
    status = plan.get("status")
    auto = "success" if ok and not checks else "partial" if ok or checks else "failed"
    if status not in ("success", "partial", "failed", "cannot_determine") or (status == "success" and checks):
        status = auto
    reason = plan.get("status_reason") or ("compiles with %s in %d passes, no undefined references/citations" % (rec["engine"], rec["passes"]) if status == "success" else "; ".join(checks[:3]) or "see build_report.md")
    write_result(st, case, case_path, plan, status, reason, rec, record, changed, issues, checks, over, proj, main)
    print_build(rec, facts)
    print("lint: %d CHECK, %d REVIEW" % (len(lint_checks), sum(1 for i in issues if i[0] == "REVIEW")))
    for c in checks:
        print("CHECK " + c)
    print("changed files: %s" % (", ".join("%s(%s)" % (c["file"], c["status"]) for c in changed) or "none"))
    print("outputs: %s/, %s, build.log, build_record.json, build_report.md, changes.diff" % (os.path.relpath(proj, OUT), "%s.pdf" % os.path.splitext(os.path.basename(main))[0] if ok else "(no pdf)"))
    print("result.json -> %s | status=%s (%s)" % (os.path.join(OUT, "result.json"), status, reason))
    return 0


def package_versions(logp):
    out = {}
    for m in re.finditer(r"^(?:Package|Document Class): (\S+) (\d{4}[/-]\d{2}[/-]\d{2})\s*(v?[\d.]+\w*)?", read(logp), re.M):
        out[m.group(1)] = (m.group(2) + " " + (m.group(3) or "")).strip()
    return out


FIELD_MAP = [
    (r"^sources$|provenance|evidence|(?<![a-z])facts?(?![a-z])|^fact_|_facts?$|source_map|mapping|来源|出处|依据|事实", "sources"),
    (r"^(?:artifacts?|outputs?|deliverables?|files)$|产物|交付", "outputs"),
    (r"tex|source(?!s)|project|code|源码|源文件|工程|manuscript|稿件|latex", "source"),
    (r"pdf|compiled|render|预览", "pdf"),
    (r"change|diff|修改|改动|版本", "changes"),
    (r"compile|build|编译|log|日志|record|记录|reproduc|复现|command|命令", "build"),
    (r"error|fix|diagnos|报错|错误|修复|issue|problem|问题", "fixes"),
    (r"check|verif|lint|核对|检查|quality|warning|警告", "checks"),
    (r"uncertain|不确定|limit|risk|manual|人工|确认", "uncertainties"),
    (r"summary|stat|概要|统计", "summary"),
]


def field_key(f):
    return C.best_key(f, FIELD_MAP)


def write_result(st, case, case_path, plan, status, reason, rec, record, changed, issues, checks, over, proj, main):
    contract, fields = C.find_contract(case) if case else (None, [])
    specs = C.contract_specs(contract) if contract else {}
    user = dict(plan.get("fields") or {})
    pdfname = os.path.splitext(os.path.basename(main))[0] + ".pdf"
    fixes = list(plan.get("fixes") or [])
    uncert = list(plan.get("uncertainties") or []) + ["open: " + c for c in checks] + st.get("problems", [])
    uncert += ["overfull box %spt (source lines %s)" % (w["value"], w.get("lines", "?")) for w in over]
    if not rec.get("pdf") and not shutil.which(rec["engine"] or "pdflatex"):
        uncert.append("no TeX engine available in this environment: the build could not be verified")
    vals = {"source": OrderedDict([("project_dir", os.path.relpath(proj, OUT)), ("main", main), ("files", st["facts"]["files"])]),
            "pdf": pdfname if rec.get("pdf") else None, "build": record,
            "sources": plan.get("sources") or None,
            "outputs": OrderedDict([("project", os.path.relpath(proj, OUT)), ("pdf", pdfname if rec.get("pdf") else None), ("log", "build.log"),
                                    ("record", "build_record.json"), ("report", "build_report.md"), ("diff", "changes.diff")]), "fixes": fixes or [OrderedDict([("file", c["file"]), ("status", c["status"])]) for c in changed],
            "changes": OrderedDict([("diff", "changes.diff"), ("files", changed)]),
            "checks": OrderedDict([("errors", rec.get("errors")), ("warnings", rec.get("warnings")), ("lint", [OrderedDict(zip(("level", "file", "line", "category", "message"), i)) for i in issues])]),
            "uncertainties": uncert or ["none: final build clean, no lint CHECK"],
            "summary": OrderedDict([("compiled", bool(rec.get("pdf"))), ("engine", rec["engine"]), ("passes", rec["passes"]), ("pages", rec.get("pages")),
                                    ("changed_files", len(changed)), ("open_checks", len(checks))])}
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", status), ("status_reason", reason)])
    for f in fields:
        if f in ("case_id", "status", "status_reason"):
            continue
        if f in user:
            res[f] = user[f]
            continue
        k = field_key(f)
        v = vals.get(k) if k else None
        if v is None:
            res[f] = None
            print("contract: %s <- NOT MAPPED (give it in plan.json \"fields\")" % f)
            continue
        exp = (specs.get(f) or {}).get("type")
        if exp and not C.type_ok(v, exp):
            v = C.coerce(v, exp)
        res[f] = v
    for f, v in user.items():
        res.setdefault(f, v)
    for _pdf in glob.glob(os.path.join(OUT, "*.pdf")):
        if not glob.glob(os.path.splitext(_pdf)[0] + "_preview*.png"):
            C.png_preview(_pdf, OUT)
    _unc = [v for k, v in res.items() if re.search(r"uncertain|不确定", str(k))]
    _unc = _unc[0] if _unc and isinstance(_unc[0], list) else (locals().get("uncert") or [])
    _limits = C.split_uncertainties(_unc)

    extra = OrderedDict([("all_outputs", C.list_outputs(OUT)), ("limits", _limits), ("outputs", {"project": os.path.relpath(proj, OUT), "pdf": pdfname if rec.get("pdf") else None, "log": "build.log",
                                      "record": "build_record.json", "report": "build_report.md", "diff": "changes.diff"}),
                         ("summary", vals["summary"]), ("build_record", record), ("uncertainties", vals["uncertainties"]),
                         ("change_records", changed), ("fixes", fixes)])
    if C.strict_schema(contract) if contract else False:
        jdump(extra, os.path.join(OUT, "result_details.json"))
    else:
        for k, v in extra.items():
            res.setdefault(k, v)
    jdump(res, os.path.join(OUT, "result.json"))
    copied = jload(os.path.join(wd(), "contract_copied.json"), []) or []
    for fn in C.contract_files(contract) if contract else []:
        ext = os.path.splitext(fn)[1].lower()
        src = None
        if ext == ".pdf" and rec.get("pdf"):
            src = os.path.join(OUT, pdfname)
        elif ext in (".tex", ".bib", ".cls", ".sty"):
            cand = [p for p in glob.glob(os.path.join(proj, "**", "*" + ext), recursive=True) if os.path.basename(p) == os.path.basename(fn)]
            src = cand[0] if cand else (os.path.join(proj, main) if ext == ".tex" else None)
        elif ext == ".log":
            src = os.path.join(OUT, "build.log")
        elif ext == ".md":
            src = os.path.join(OUT, "build_report.md")
        elif ext in (".diff", ".patch"):
            src = os.path.join(OUT, "changes.diff")
        elif ext == ".json":
            src = os.path.join(OUT, "build_record.json")
        dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
        if os.path.exists(dst) and fn not in copied and ext not in (".pdf", ".log", ".diff", ".patch") and os.path.basename(dst) not in ("build_report.md", "build_record.json"):
            print("contract file: %s (kept: written by you, not overwritten)" % fn)
            continue
        if src and os.path.exists(src) and os.path.abspath(src) != os.path.abspath(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            copied.append(fn)
            jdump(sorted(set(copied)), os.path.join(wd(), "contract_copied.json"))
            print("contract file: %s" % fn)
        elif not src:
            print("contract file %s: NOT PRODUCED" % fn)


def main(argv=None):
    global WORK, OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("scan")
    p.add_argument("--input", default="/input")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--task-md", default="/input/task.md")
    p.add_argument("--force", action="store_true")
    for name in ("build", "final"):
        p = sub.add_parser(name)
        p.add_argument("--main", default=None)
        p.add_argument("--engine", default="auto")
        p.add_argument("--passes", type=int, default=None)
    p = sub.add_parser("lint")
    p.add_argument("--main", default=None)
    a = ap.parse_args(argv)
    WORK, OUT = a.work, a.out
    fn = {"scan": cmd_scan, "build": cmd_build, "lint": cmd_lint, "final": cmd_final}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 1
    return fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
