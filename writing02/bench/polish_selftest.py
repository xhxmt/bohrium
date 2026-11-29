#!/usr/bin/env python3
"""Rule self-test for polish.py: hints, invariants, terminology, abbreviations, spelling, md/docx/tex end to end.

  python3 bench/polish_selftest.py [--keep DIR]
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
from plib import manuscript as M  # noqa: E402
from plib import rules as R  # noqa: E402

PL = os.path.join(SCRIPTS, "polish.py")
RES = []


def t(name, cond, info=""):
    RES.append(bool(cond))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name, ("  -- " + str(info)[:240]) if not cond and info else ""))


def inv(o, r):
    ck, rv = R.invariants(o, r)
    return " | ".join(ck), " | ".join(rv)


def run(base, *args):
    p = subprocess.run([sys.executable, "-B", PL, "--work", os.path.join(base, "work"), "--out", os.path.join(base, "out")] + list(args), capture_output=True, text=True)
    return p.stdout + p.stderr


def case(root, name, files, task, contract):
    d = os.path.join(root, name, "in")
    os.makedirs(d)
    for n, c in files.items():
        if isinstance(c, bytes):
            open(os.path.join(d, n), "wb").write(c)
        else:
            open(os.path.join(d, n), "w", encoding="utf-8").write(c)
    json.dump({"case_id": name, "task": task, "output_contract": contract}, open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False)
    base = os.path.join(root, name)
    out = run(base, "load", "--input", d, "--case", os.path.join(d, "case.json"), "--task-md", "/nonexistent")
    return base, out


def edits(base, text):
    os.makedirs(os.path.join(base, "work", "polish"), exist_ok=True)
    open(os.path.join(base, "work", "polish", "edits-1.md"), "w", encoding="utf-8").write(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep")
    a = ap.parse_args()
    root = a.keep or tempfile.mkdtemp(prefix="ptest-")
    if a.keep and os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root, exist_ok=True)

    # hints
    h = {x["match"].lower() for x in R.hints("A informations gap exists and the results shows a lot of things. We do a experiment.")}
    t("hints: article, uncountable, agreement, colloquial", {"a informations", "informations", "the results shows", "a lot of", "a experiment"} <= h, h)
    t("hints: Chinglish opening", any("rapid development" in x["match"] for x in R.hints("With the rapid development of AI, X plays an important role in Y.")))
    t("hints: no false article flag for 'a one-step' / 'an hour'", not R.hints("We use a one-step method for an hour."))
    t("hints: LaTeX masked (no punctuation flag for \\ref{tab:main})", not R.hints(r"As shown in Table~\ref{tab:main}, the error drops."))
    zh = {x["why"] for x in R.hints("我们觉得这个方法非常好,本项目对数据进行分析，是国际首创！")}
    t("hints zh: colloquial, absolute, half-width, 进行+动词", len(zh) >= 4, zh)
    sp = [x["why"] for x in R.hints("We optimise the regulariser and its behaviour.", "us")]
    t("spelling US: optimize / regularizer / behavior", any("optimize" in x for x in sp) and any("regularizer" in x for x in sp) and any("behavior" in x for x in sp), sp)

    # invariants
    ck, rv = inv("The error drops by 12.5% [3] (Fig. 2).", "The error drops by 12% [3] (Figure 2).")
    t("number change -> CHECK; Fig./Figure equivalent", "number" in ck and "label" not in ck, (ck, rv))
    ck, rv = inv("See [1-4] and $x^2$.", "See [1, 2] and $x^3$.")
    t("citation + math change -> CHECK", "citation" in ck and "math" in ck, ck)
    ck, rv = inv("The coating may suppress hydrolysis.", "The coating suppresses hydrolysis.")
    t("hedge removed -> CHECK", "hedge removed" in ck, ck)
    ck, rv = inv("It was not effective for small grains.", "It was effective for small grains.")
    t("negation lost -> CHECK", "negation lost" in ck, ck)
    ck, rv = inv("Conductivity is associated with thinner layers.", "Conductivity leads to thinner layers.")
    t("correlation -> causation CHECK", "causation" in ck, ck)
    ck, rv = inv("Only few studies examined it.", "Only a few studies examined it.")
    t("few -> a few REVIEW", "quantifier" in rv, rv)
    ck, rv = inv("The method improves accuracy.", "The method significantly improves accuracy.")
    t("added intensifier REVIEW", "stronger wording" in rv, rv)
    ck, rv = inv("电阻增加约35%^[3]^，但尚无直接证据。", "电阻增加35%^[3]^，且已有直接证据。")
    t("zh: negation + approx qualifier", "negation lost" in ck and "quantifier" in rv, (ck, rv))
    ck, rv = inv("这种方法非常有效。", "这种方法很有效。")
    t("zh: 非常 is not a negation", "negation" not in ck + rv, (ck, rv))
    t("edit ratio", R.edit_ratio("a b c d", "a b c d") == 0 and R.edit_ratio("a b c d", "w x y z") > 0.9)

    # terms / abbreviations
    sents = [("s1", "We use pretraining on the data set."), ("s2", "Pre-training helps; the dataset is small."), ("s3", "Graph neural networks (GNN) work. GNN is used.")]
    v = R.term_variants(sents)
    keys = {x["key"] for x in v}
    t("term variants: pretraining/pre-training, data set/dataset", "pretraining" in keys and "dataset" in keys, v)
    ab = R.abbreviations(sents + [("s4", "Graph neural networks (GNN) again.")])
    t("abbreviation defined twice", len(ab["GNN"]["defined_at"]) == 2, ab)

    # end to end: markdown
    md = ("# Abstract\n\nWith the rapid development of AI, the existing methods needs a lot of data. We propose a pretraining method that may improve accuracy by 5% [2].\n\n"
          "# Intro\n\nOur pre-training results shows a gap.\n")
    base, out = case(root, "md", {"paper.md": md, "glossary.csv": "term,preferred,avoid\npre-training,pre-training,pretraining\n"},
                     "Polish for a journal", {"fields": ["case_id", "status", "polished_text", "change_list", "glossary", "uncertainties"], "files": ["paper_polished.md"]})
    t("load: glossary avoid-form located", "GLOSSARY avoid-form of 'pre-training'" in out, out[-800:])
    edits(base, "### P2#s1\nAs artificial intelligence advances, existing methods need large amounts of data.\n> type: chinglish, grammar; reason: formulaic opening; agreement\n\n"
                "### P2#s2\nWe propose a pre-training method that improves accuracy by 5% [2].\n> type: terminology; reason: glossary\n")
    b = run(base, "build")
    t("build: hedge removal caught", "CHECK P2#s2: hedge removed" in b, b[-600:])
    t("build: unedited flagged sentence reported", "REVIEW P4#s1 unchanged but flagged" in b, b[-600:])
    edits(base, "### P2#s1\nAs artificial intelligence advances, existing methods need large amounts of data.\n> type: chinglish, grammar; reason: formulaic opening; agreement\n\n"
                "### P2#s2\nWe propose a pre-training method that may improve accuracy by 5% [2].\n> type: terminology; reason: glossary\n\n"
                "### P4#s1\nOur pre-training results show a gap.\n> type: grammar; reason: agreement\n")
    b = run(base, "build")
    res = json.load(open(os.path.join(base, "out", "result.json")))
    pol = open(os.path.join(base, "out", "paper_polished.md")).read()
    t("build: clean -> success, contract fields filled", res["status"] == "success" and all(res.get(f) for f in ("polished_text", "change_list", "glossary", "uncertainties")), b[-500:])
    t("build: text written back, other text untouched", "may improve accuracy by 5% [2]" in pol and "# Intro" in pol and "results show" in pol, pol)
    t("build: change list has type + reason", "| chinglish, grammar |" in open(os.path.join(base, "out", "changes.md")).read())

    # docx in place (superscript citation kept)
    dpath = os.path.join(root, "d.docx")
    M.write_min_docx(dpath, [("heading", "一、意义", 1), ("para", "效率提升非常快,已超过26%^[1]^。", 0)])
    base, out = case(root, "docx", {"申请书.docx": open(dpath, "rb").read()}, "润色基金申请书", {"fields": ["case_id", "status", "润色稿", "修改清单"]})
    edits(base, "### P2#s1\n效率提升迅速，已超过26%^[1]^。\n> type: 语气, 标点; reason: 口语；全角逗号\n")
    b = run(base, "build")
    d = M.Docx(os.path.join(base, "out", "申请书_polished.docx"))
    txt = [x["text"] for x in d.blocks()]
    t("docx: edited in place, superscript citation kept", txt[1] == "效率提升迅速，已超过26%^[1]^。", txt)

    # tex: commands untouched
    tex = "\\documentclass{article}\n\\begin{document}\nWe optimise $x$ as in \\cite{a} (Table~\\ref{t}).\n\\end{document}\n"
    base, out = case(root, "tex", {"r.tex": tex}, "American English", {"fields": ["case_id", "status", "edited_tex"]})
    t("tex: spelling target detected", "SPELLING target: American" in out, out[:400])
    edits(base, "### P1#s1\nWe optimize $x$ as in \\cite{a} (Table~\\ref{t}).\n> type: spelling; reason: American spelling\n")
    b = run(base, "build")
    o = open(os.path.join(base, "out", "r_polished.tex")).read()
    t("tex: output keeps preamble and commands", o.startswith("\\documentclass{article}") and "\\cite{a} (Table~\\ref{t})" in o and "optimize" in o, o)

    print("\n%d/%d passed (%s)" % (sum(RES), len(RES), root))
    return 0 if all(RES) else 1


if __name__ == "__main__":
    sys.exit(main())
