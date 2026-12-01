#!/usr/bin/env python3
"""Rule self-test for cite.py: parsers, dedup rules, markers, styles, and end-to-end builds (md / docx / tex).

  python3 bench/cite_selftest.py [--keep DIR]
Every test builds its own small input; nothing here is an official case.
"""
import argparse
import json
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
from citelib import bibio as B  # noqa: E402
from citelib import dedup as D  # noqa: E402
from citelib import manuscript as M  # noqa: E402
from citelib import styles as S  # noqa: E402
from citelib import caseio as C  # noqa: E402

CITE = os.path.join(SCRIPTS, "cite.py")
RESULTS = []


def t(name, cond, info=""):
    RESULTS.append((name, bool(cond), info))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name, ("  -- " + str(info)[:200]) if not cond and info else ""))


BIB = r"""@string{nips = "Advances in Neural Information Processing Systems"}
@inproceedings{he2016deep, title={Deep Residual Learning for Image Recognition},
  author={He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian}, booktitle={CVPR}, pages={770--778}, year={2016}, doi={10.1109/CVPR.2016.90},
  abstract={Residual learning eases the training of very deep networks, up to 152 layers on ImageNet.}}
@article{he2015deep, title={Deep Residual Learning for Image Recognition}, author={He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  journal={arXiv preprint arXiv:1512.03385}, year={2015}, eprint={1512.03385}, archivePrefix={arXiv}}
@inproceedings{he2016identity, title={Identity Mappings in Deep Residual Networks}, author={He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  booktitle={ECCV}, pages={630--645}, year={2016}}
@inproceedings{vaswani2017, title={Attention is All you Need}, author={Vaswani, Ashish and Shazeer, Noam and Parmar, Niki and Kaiser, {\L}ukasz},
  booktitle=nips, volume={30}, pages={5998--6008}, year={2017}, abstract={The Transformer relies solely on attention, dispensing with recurrence.}}
@article{hochreiter1997, title={Long Short-Term Memory}, author={Hochreiter, Sepp and Schmidhuber, J{\"u}rgen}, journal={Neural Computation},
  volume={9}, number={8}, pages={1735--1780}, year={1997}, doi={10.1162/neco.1997.9.8.1735}, abstract={Gate units keep a constant error flow.}}
@article{lecun2015, title={Deep learning}, author={LeCun, Yann and Bengio, Yoshua and Hinton, Geoffrey}, journal={Nature}, volume={521}, number={7553},
  pages={436--444}, year={2015}, doi={10.1038/nature14539}}
"""
RIS = """TY  - JOUR
TI  - Long short-term memory
AU  - Hochreiter, S.
AU  - Schmidhuber, J.
T2  - Neural Computation
PY  - 1997
SP  - 1735
EP  - 1780
DO  - 10.1162/NECO.1997.9.8.1735
ER  -

TY  - JOUR
TI  - Seventy Years beyond Neural Networks: Retrospect and Prospect
AU  - Jiao, Licheng
AU  - Yang, Shuyuan
T2  - Chinese Journal of Computers
PY  - 2016
VL  - 39
IS  - 8
SP  - 1697
EP  - 1716
ER  -
"""
CNKI = """SrcDatabase-来源库: 期刊
Title-题名: 神经网络七十年:回顾与展望
英文篇名: Seventy Years beyond Neural Networks: Retrospect and Prospect
Author-作者: 焦李成;杨淑媛;刘芳;
Source-刊名: 计算机学报
Year-年: 2016
Volume-卷: 39
Period-期: 08
PageCount-页码: 1697-1716

SrcDatabase-来源库: 图书
Title-题名: 机器学习
Author-作者: 周志华;
Source-刊名: 清华大学出版社
Year-年: 2016
"""
ENW = """%0 Journal Article
%T Deep learning
%A LeCun, Yann
%A Bengio, Yoshua
%J Nature
%D 2015
%V 521
%P 436-444
%R 10.1038/nature14539
"""
CSL = json.dumps([{"id": "brown2020", "type": "paper-conference", "title": "Language Models are Few-Shot Learners",
                   "author": [{"family": "Brown", "given": "Tom"}, {"family": "Mann", "given": "Benjamin"}],
                   "issued": {"date-parts": [[2020]]}, "container-title": "NeurIPS", "page": "1877-1901"}])
MS = """# Title

## 1 Introduction

Deep learning has transformed recognition [3]. Residual connections allow very deep networks [1]. Self-attention dispenses with recurrence [2, 5].

Gated recurrent networks were proposed to address vanishing gradients. Seventy years of research were reviewed [9].

## 2 Method

We train our own model and reach 76.1% accuracy.

## References

[1] He K, Zhang X, Ren S, et al. Deep residual learning for image recognition[C]//CVPR. 2016: 770-778.
[2] Vaswani A, Shazeer N, Parmar N, et al. Attention is all you need[C]//NIPS. 2017: 5998-6008.
[3] LeCun Y, Bengio Y, Hinton G. Deep learning[J]. Nature, 2016, 521(7553): 436-444.
[4] Smith J. Quantum residual transformers[J]. Nature AI, 2021, 3: 101-110.
[5] Hochreiter S, Schmidhuber J. Long short-term memory[J]. Neural Computation, 1997, 9(8): 1735-1780.
"""


def run(args, cwd=None):
    r = subprocess.run([sys.executable, CITE] + args, capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


def case_dir(root, name, files, case):
    d = os.path.join(root, name, "in")
    os.makedirs(d)
    for n, txt in files.items():
        if isinstance(txt, bytes):
            open(os.path.join(d, n), "wb").write(txt)
        else:
            open(os.path.join(d, n), "w", encoding="utf-8").write(txt)
    json.dump(case, open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return os.path.join(root, name)


def e2e(root, name, files, case, plan):
    base = case_dir(root, name, files, case)
    C = ["--work", os.path.join(base, "work"), "--out", os.path.join(base, "out")]
    rc, load = run(C + ["load", "--input", os.path.join(base, "in"), "--case", os.path.join(base, "in", "case.json"), "--task-md", "/nonexistent"])
    os.makedirs(os.path.join(base, "work", "cite"), exist_ok=True)
    json.dump(plan, open(os.path.join(base, "work", "cite", "plan.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rc2, build = run(C + ["build"])
    res = json.load(open(os.path.join(base, "out", "result.json"), encoding="utf-8")) if os.path.exists(os.path.join(base, "out", "result.json")) else {}
    return base, load, build, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", default=None)
    a = ap.parse_args()
    root = a.keep or tempfile.mkdtemp(prefix="citest-")
    if a.keep and os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root, exist_ok=True)

    # ---------------- parsers
    bib = B.parse_bib(BIB, "t.bib")
    t("bib: 6 records, @string macro", len(bib) == 6 and bib[3]["container"].startswith("Advances"), [r.get("container") for r in bib])
    t("bib: LaTeX accents decoded", "Kaiser, Łukasz" in bib[3]["authors"] and "Schmidhuber, Jürgen" in bib[4]["authors"], bib[4]["authors"])
    t("bib: arXiv eprint -> preprint", bib[1].get("arxiv") == "1512.03385" and bib[1]["type"] == "preprint", bib[1])
    ris = B.parse_tagged(RIS, "t.ris", "ris")
    t("ris: SP/EP pages + DOI case kept", ris[0]["pages"] == "1735-1780" and ris[0]["doi"] == "10.1162/NECO.1997.9.8.1735", ris[0])
    cn = B.parse_labeled(CNKI, "c.txt")
    t("cnki: 2 records, authors split, issue 08 -> 8", len(cn) == 2 and cn[0]["authors"][:2] == ["焦李成", "杨淑媛"] and cn[0]["issue"] == "8", cn[:1])
    t("cnki: English title kept as title_alt", cn[0].get("title_alt", "").startswith("Seventy"), cn[0])
    t("cnki: book publisher from 刊名", cn[1]["type"] == "book" and cn[1].get("publisher") == "清华大学出版社", cn[1])
    enw = B.parse_tagged(ENW, "e.enw", "enw")
    t("endnote: fields", enw and enw[0]["container"] == "Nature" and enw[0]["doi"] == "10.1038/nature14539", enw)
    csl = B.parse_json(CSL, "c.json")
    t("csl-json: author objects + issued", csl and csl[0]["authors"][0] == "Brown, Tom" and csl[0]["year"] == "2020", csl)
    gb = B.parse_reftext_entry("LeCun Y, Bengio Y, Hinton G. Deep learning[J]. Nature, 2015, 521(7553): 436-444.")
    t("reftext GB/T [J]", gb["type"] == "article" and gb["year"] == "2015" and gb["volume"] == "521" and gb["issue"] == "7553" and gb["pages"] == "436-444", gb)
    gc = B.parse_reftext_entry("Vaswani A, Shazeer N, Parmar N, et al. Attention is all you need[C]//NIPS. 2017: 5998-6008.")
    t("reftext GB/T [C]// year not taken as volume", gc["type"] == "conference" and gc["year"] == "2017" and not gc.get("volume") and gc["pages"] == "5998-6008", gc)
    ga = B.parse_reftext_entry("He K, Zhang X, Ren S, et al. 2016a. Deep residual learning for image recognition[C]//CVPR. 770-778.")
    t("reftext GB/T author-year", ga["year"] == "2016" and ga["title"].startswith("Deep residual"), ga)
    apa = B.parse_reftext_entry("Ioffe, S., & Szegedy, C. (2015). Batch normalization: Accelerating deep network training. ICML, 448-456.")
    t("reftext APA pages-only container", apa["year"] == "2015" and apa["pages"] == "448-456" and apa["authors"][1] == "Szegedy, C.", apa)

    # ---------------- dedup rules
    recs = [dict(r, id=r["key"]) for r in bib] + [dict(r, id="R%d" % i) for i, r in enumerate(ris)] + [dict(r, id="C%d" % i) for i, r in enumerate(cn)]
    groups, log, reviews = D.find_duplicates(recs)
    g_of = {x: tuple(sorted(g)) for g in groups for x in g}
    rules = {(x["a"], x["b"]): x["rule"] for x in log}
    t("D1 same DOI (case-insensitive)", g_of["hochreiter1997"] == g_of["R0"], rules)
    t("D6 preprint + published merged, published canonical", g_of["he2016deep"] == g_of["he2015deep"] and
      D.canonical_of([r for r in recs if r["id"] in ("he2015deep", "he2016deep")])["id"] == "he2016deep")
    t("D5 cross-language CNKI title pair", g_of["C0"] == g_of["R1"], [(k, v) for k, v in rules.items() if "C0" in k])
    t("N1 same author+year, different title kept apart", g_of["he2016deep"] != g_of["he2016identity"])
    a1 = {"id": "x1", "title": "ImageNet classification with deep convolutional neural networks", "authors": ["Krizhevsky, Alex"], "year": "2012"}
    a2 = dict(a1, id="x2", year="2017")
    t("R1 same title, years 2012/2017 -> review, not merged", D.compare(a1, a2)[0] == "review")
    b1 = dict(a1, id="y1", doi="10.1/a")
    b2 = dict(a1, id="y2", doi="10.1/b")
    t("R2 different DOIs never auto-merged", D.compare(b1, b2)[0] in ("review", "distinct"))

    iss = B.parse_bib("@article{p, title={One}, author={X, A}, journal={J}, year={2020}, issn={1234-5678}}\n@article{q, title={Two different}, author={Y, B}, journal={J}, year={2021}, issn={1234-5678}}", "t")
    t("ISSN never merges different papers of one journal", len(D.find_duplicates([dict(r, id=r["key"]) for r in iss])[0]) == 2)
    t("non-numeric year does not crash", D.compare({"id": "a", "title": "T", "authors": ["X, A"], "year": "in press"}, {"id": "b", "title": "T", "authors": ["X, A"], "year": "2020"})[0] in ("merge", "review", "distinct"))

    # ---------------- v3 regressions (review findings)
    raw = [m["raw"] for m in M.find_markers("Area 10 m^2^, 10^5^ mol/L, R^2^ = 0.98, range [0, 1], shape [1, 3, 224, 224]; as shown in [3] and networks^4^.")]
    t("markers: powers, intervals and tensor shapes are not citations", raw == ["[3]", "^4^"], raw)
    raw = [m["raw"] for m in M.find_markers("研究表明深度学习（2015）和国家标准（2015）很重要，张三等（2020）指出，李四（2019）认为。")]
    t("markers: '名词（年份）' is not a narrative citation", raw == ["张三等（2020）", "李四（2019）"], raw)
    bl = [{"kind": "para", "text": x} for x in ("1 引言", "深度学习[1]。", "参考文献", "[1] Author. Title[J]. Journal, 2020, 1: 1-5.", "附录", "表A1 数据。")]
    M.mark_sections(bl)
    t("reference heading typed as a plain paragraph", [b["kind"] for b in bl][2:4] == ["refhead", "ref"], [b["kind"] for b in bl])
    t("style: conversion target wins over the current style", [S.guess_style(x) for x in ("Convert the manuscript currently in IEEE style to APA 7th edition.", "目前采用顺序编码制，请转换为著者-出版年制。", "当前稿件使用 GB/T 7714-2015 顺序编码制，请改为 APA 7 格式。")] == ["apa7", "gbt7714-authoryear", "apa7"])
    t("NoteExpress labels: no substring hits ('Publisher', 'Start Page', 'Secondary Author')", [B._ne_label(x) for x in ("Publisher", "Start Page", "Short Title", "Secondary Author", "Secondary Title")] == ["publisher", None, None, None, "container"])
    t("delatex keeps \\url and \\kappa intact", B.delatex(r"\url{https://e.org/a} \kappa \v{c}") == "https://e.org/a \\kappa č", B.delatex(r"\url{https://e.org/a} \kappa \v{c}"))
    r1 = B.parse_reftext_entry("Ioffe S., Szegedy C. Batch normalization[C]//ICML. 2015: 448-456.")
    r2 = B.parse_reftext_entry("LeCun, Y., Bengio, Y. & Hinton, G. Deep learning. Nature 521, 436–444 (2015).")
    r3 = B.parse_reftext_entry("Author A. Title[J]. Journal, 2020. DOI:10.1038/s41586-020-0001-1.")
    t("reference text: GB/T initials, Nature style, DOI digits are not pages",
      r1["title"] == "Batch normalization" and len(r1["authors"]) == 2 and r2["title"] == "Deep learning" and r2["volume"] == "521" and r2["container"] == "Nature" and not r3.get("pages"),
      (r1.get("title"), r2.get("title"), r3.get("pages")))
    inst = B.parse_bib("@misc{who, author={{World Health Organization}}, title={Report}, year={2020}}\n@inproceedings{v, author={Vaswani, A.}, title={Attention}, booktitle={NeurIPS}, year={2017}, eprint={1706.03762}, archivePrefix={arXiv}}", "x.bib")
    t("institutional author kept whole; conference version with an arXiv id is not a preprint",
      S.format_ref(inst[0], "gbt7714-numeric")[0].startswith("World Health Organization") and not D.is_preprint(inst[1]), S.format_ref(inst[0], "gbt7714-numeric")[0])
    sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
    import cite as K  # noqa: E402
    t("contract: problem-reference fields are not filled with the valid list", [K.field_key(x) for x in ("unverified_references", "fabricated_citations", "revised_manuscript_path", "bibliography_bibtex", "deliverables")] ==
      ["problem_refs", "problem_refs", "manuscript_path", "formats", "outputs"])
    t("flat contract with a 'result' field keeps all fields", C.contract_fields({"case_id": "s", "status": "s", "result": "s", "references": "array"}) == ["case_id", "status", "result", "references"])

    # ---------------- markers / sentences
    mk = M.find_markers("A [1,3-5] b^[2]^ cells<sup>6</sup> d\\cite{k1,k2} e (Smith et al., 2020; Wang, 2019a) f 张三等(2016)g Smith and Lee (2019) h.")
    kinds = [(m["kind"], m.get("nums") or m.get("keys") or [x["first"] + x["year"] + x["suffix"] for x in m.get("ay", [])]) for m in mk]
    t("markers: numeric/range/superscript/sup/tex/author-year/narrative", kinds == [
        ("num", [1, 3, 4, 5]), ("num", [2]), ("num", [6]), ("tex", ["k1", "k2"]), ("ay", ["Smith2020", "Wang2019a"]), ("ay", ["张三2016"]), ("ay", ["Smith2019"])], kinds)
    t("markers: chinese text before [n] detected", [m["nums"] for m in M.find_markers("研究表明[2]。")] == [[2]])
    t("markers: md link and array index not citations", M.find_markers("see [1](http://x) and a\\[2]") == [])
    txt = "Results improved.[3] Next sentence by Smith et al. (2020) follows. Fig. 2 shows it."
    sp = M.split_sentences(txt, M.find_markers(txt))
    t("sentences: trailing marker stays, abbreviations kept", [txt[a:b] for a, b in sp] == ["Results improved.[3]", "Next sentence by Smith et al. (2020) follows.", "Fig. 2 shows it."],
      [txt[a:b] for a, b in sp])

    # ---------------- styles
    r5 = {"type": "article", "authors": ["He, Kaiming", "Zhang, Xiangyu", "Ren, Shaoqing", "Sun, Jian"], "title": "T", "container": "J", "year": "2016",
          "volume": "1", "issue": "2", "pages": "3-4", "doi": "10.1/x"}
    t("GB/T: >3 authors -> et al, DOI", S.format_ref(r5, "gbt7714-numeric")[0] == "HE K, ZHANG X, REN S, et al. T[J]. J, 2016, 1(2): 3-4. DOI:10.1/x.", S.format_ref(r5, "gbt7714-numeric")[0])
    rz = {"type": "book", "authors": ["周志华"], "title": "机器学习", "publisher": "清华大学出版社", "place": "北京", "year": "2016", "lang": "zh"}
    t("GB/T: Chinese book", S.format_ref(rz, "gbt7714-numeric")[0] == "周志华. 机器学习[M]. 北京: 清华大学出版社, 2016.", S.format_ref(rz, "gbt7714-numeric")[0])
    t("APA: & and https DOI", S.format_ref(r5, "apa7")[0].startswith("He, K., Zhang, X., Ren, S., & Sun, J. (2016). T. *J*, *1*(2), 3–4. https://doi.org/10.1/x"), S.format_ref(r5, "apa7")[0])
    t("IEEE: initials first", S.format_ref(r5, "ieee")[0].startswith("K. He, X. Zhang, S. Ren, and J. Sun, “T,” *J*, vol. 1, no. 2, pp. 3–4, 2016"), S.format_ref(r5, "ieee")[0])
    t("missing required fields reported", S.format_ref({"type": "article", "title": "T", "authors": ["A, B"]}, "gbt7714-numeric")[1] == ["container", "year", "volume", "pages"])
    rc = {"type": "conference", "authors": ["He, Kaiming"], "title": "Deep", "container": "CVPR", "year": "2016", "pages": "770-778", "doi": "10.1109/CVPR.2016.90"}
    t("GB/T conference keeps DOI", S.format_ref(rc, "gbt7714-numeric")[0].endswith("DOI:10.1109/CVPR.2016.90."), S.format_ref(rc, "gbt7714-numeric")[0])
    t("APA parenthetical in alphabetical order", S.intext([{"authors": ["Zed, A"], "year": "2020"}, {"authors": ["Alpha, B"], "year": "2019"}], "apa7") == "(Alpha, 2019; Zed, 2020)")
    t("range compression", S.compress([1, 2, 3, 5, 7, 8]) == "1-3,5,7,8")
    t("target style: verb after source style", S.guess_style("将著者-出版年制引用改为 GB/T 7714—2015 顺序编码制") == "gbt7714-numeric" and
      S.guess_style("按 GB/T 7714 著者-出版年制整理") == "gbt7714-authoryear" and S.guess_style("convert to APA 7th") == "apa7")
    t("bibtex export escapes accents", "{\\L}ukasz" in B.to_bibtex([{"key": "k", "type": "article", "authors": ["Kaiser, Łukasz"], "title": "x"}]))

    # ---------------- end-to-end markdown
    files = {"manuscript.md": MS, "library.bib": BIB, "export.ris": RIS, "cnki.txt": CNKI}
    case = {"case_id": "st-md", "task": "convert to GB/T 7714-2015 numeric", "output_contract": {"fields": ["case_id", "status", "revised_manuscript", "reference_list", "citation_map", "change_log", "uncertainties"],
                                                                                                    "files": ["manuscript_revised.md", "references.bib"]}}
    plan = {"style": "gbt7714-numeric",
            "cite": [{"at": "P4#s1", "refs": ["hochreiter1997"], "basis": "gate units"}, {"at": "P4#s2", "refs": ["jiao2016"], "basis": "survey"}],
            "uncite": [{"at": "P3#s3", "refs": ["hochreiter1997"]}, {"at": "P4#s2", "marker": "[9]"}],
            "verify": [{"at": "P3#s3", "ref": "vaswani2017", "verdict": "supports", "basis": "abstract"}]}
    base, load, build, res = e2e(root, "md", files, case, plan)
    out = open(os.path.join(base, "out", "manuscript_revised.md"), encoding="utf-8").read() if os.path.exists(os.path.join(base, "out", "manuscript_revised.md")) else ""
    t("load: dangling [9] reported", "DANGLING [9]" in load, load[-800:])
    t("load: list entry not in library reported", "NOT IN LIBRARY M4" in load)
    t("load: metadata mismatch (year 2016 vs 2015)", re.search(r"MISMATCH M3 vs lecun2015 year", load), load[-1500:])
    t("load: claim sentence without citation flagged", "P4#s1" in load.split("CLAIM SENTENCES")[-1])
    body, _, refs = out.partition("## References")
    t("build: renumbered by first appearance", re.findall(r"\[(\d+)\]", body) == ["1", "2", "3", "4", "5"], re.findall(r"\[[\d,\-]+\]", body))
    t("build: list synced (5 entries, unverifiable [4] dropped)", len(re.findall(r"^\[\d+\]", refs, re.M)) == 5 and "Quantum" not in refs, refs)
    t("build: library metadata wins (LeCun 2015)", "Nature, 2015, 521(7553)" in refs)
    t("build: zh/en merged record cited once", refs.count("1697-1716") == 1)
    t("build: status success, no CHECK", res.get("status") == "success" and "CHECK" not in build, build[-600:])
    t("build: contract fields filled", all(res.get(f) not in (None, [], "") for f in case["output_contract"]["fields"]), [f for f in case["output_contract"]["fields"] if res.get(f) in (None, [], "")])
    qa = json.load(open(os.path.join(base, "out", "quality.json"), encoding="utf-8"))
    t("build: output self-check passed", qa["output_self_check"].get("first_appearance_order_ok") and qa["output_self_check"].get("all_numbers_listed"), qa["output_self_check"])
    cm = [json.loads(x) for x in open(os.path.join(base, "out", "citation_map.jsonl"), encoding="utf-8")]
    t("build: citation map has removed + inserted rows with basis", any(r["change"] == "removed" for r in cm) and any(r["change"] == "inserted" and r["basis"] for r in cm))

    mt = MS.replace("## 2 Method", "| Method | Ref |\n|-|-|\n| ResNet | [1] |\n\n## 2 Method")
    base_t, _l, build_t, _r = e2e(root, "mdtable", dict(files, **{"manuscript.md": mt}), dict(case, case_id="st-table"), plan)
    ot = open(os.path.join(base_t, "out", "manuscript_revised.md"), encoding="utf-8").read()
    t("build: citation inside a Markdown table renumbered with the text", "| ResNet | [2] |" in ot, ot[:900])

    # dangling left open -> CHECK + partial
    # 1.2: report open items match result.json; agent's merge/keep_separate basis recorded; text preview without LibreOffice
    plan3 = dict(plan, evidence_insufficient=[{"at": "P3#s1", "reason": "no record in the library supports this claim"}],
                 uncite=plan["uncite"] + [{"at": "P3#s1", "marker": "[3]"}],
                 keep_separate=[{"ids": ["he2016deep", "he2016identity"], "basis": "two different ECCV/CVPR papers"}],
                 uncertainties=["u1", "u1"])
    base3, _l, build3, res3 = e2e(root, "md3", files, dict(case, case_id="st-md3"), plan3)
    rep3 = open(os.path.join(base3, "out", "report.md"), encoding="utf-8").read()
    oi = rep3.split("## Open items")[1].split("## Citation points")[0]
    t("report: unsupported claim listed in open items, marker-free", "P3#s1" in oi and "Deep learning has transformed recognition" in oi and "[3]" not in oi and "- none" not in oi, oi[:600])
    dr3 = json.load(open(os.path.join(base3, "out", "dedup_report.json"), encoding="utf-8"))
    t("dedup: agent basis kept for keep_separate", any("two different ECCV/CVPR papers" in str(x.get("basis")) for x in dr3["kept_apart_or_review"]), dr3["kept_apart_or_review"])
    t("result: uncertainties de-duplicated", res3.get("uncertainties", []).count("u1") == 1, res3.get("uncertainties"))
    try:
        import fitz  # noqa: F401
        have_fitz = True
    except ImportError:
        have_fitz = False
    if have_fitz and not shutil.which("soffice"):
        t("preview: PDF + PNG without LibreOffice", glob.glob(os.path.join(base3, "out", "*_preview*.png")) and glob.glob(os.path.join(base3, "out", "*.pdf")), os.listdir(os.path.join(base3, "out")))
    base2, _l, build2, res2 = e2e(root, "md2", files, dict(case, case_id="st-md2"), {"style": "gbt7714-numeric"})
    t("build: unresolved dangling -> CHECK + partial", "CHECK dangling" in build2 and res2.get("status") == "partial", build2[-400:])

    # sections: delete + move + heading renumber, author-year output with suffix
    ms3 = "# T\n\n## 一、引言\n\n残差网络很深（He et al., 2016）。恒等映射可训练1001层（He et al., 2016）。\n\n## 二、生成\n\n门控单元（Hochreiter and Schmidhuber, 1997）。\n\n## 三、序列\n\n注意力（Vaswani et al., 2017）。\n\n## 参考文献\n\n"
    plan3 = {"style": "gbt7714-authoryear", "edits": [{"op": "delete_section", "target": "P4"}, {"op": "replace", "at": "P6", "old": "三、", "new": "二、"}],
             "uncite": [{"at": "P3#s2", "refs": ["he2016deep"]}], "cite": [{"at": "P3#s2", "refs": ["he2016identity"], "basis": "identity mappings"}]}
    base3, l3, b3, r3 = e2e(root, "sections", {"稿件.md": ms3, "library.bib": BIB}, {"case_id": "st-sec", "task": "整理", "output_contract": {"fields": ["case_id", "status", "修订稿"]}}, plan3)
    o3 = open(os.path.join(base3, "out", "稿件_revised.md"), encoding="utf-8").read()
    t("sections: deleted section and its citation gone", "门控单元" not in o3 and "HOCHREITER" not in o3, o3)
    t("sections: heading renumbered", "## 二、序列" in o3)
    t("author-year: same label+year -> 2016a/2016b in text and list", "2016a" in o3 and "2016b" in o3 and re.search(r"HE K.*2016a", o3), o3)

    # ---------------- docx in place
    dpath = os.path.join(root, "draft_in.docx")
    M.write_min_docx(dpath, [("heading", "Intro", 1), ("para", "Deep learning works^[2]^. Residual nets are deep^[1]^.", 0),
                             ("heading", "References", 1), ("para", "[1] He K. Deep residual learning for image recognition[C]//CVPR. 2016: 770-778.", 0),
                             ("para", "[2] LeCun Y, Bengio Y, Hinton G. Deep learning[J]. Nature, 2015, 521(7553): 436-444.", 0)])
    base4, l4, b4, r4 = e2e(root, "docx", {"draft.docx": open(dpath, "rb").read(), "library.bib": BIB},
                            {"case_id": "st-docx", "task": "IEEE style", "output_contract": {"fields": ["case_id", "status", "revised_document"]}},
                            {"style": "ieee", "superscript": True})
    od = os.path.join(base4, "out", "draft_revised.docx")
    ok = os.path.exists(od)
    xml = zipfile.ZipFile(od).read("word/document.xml").decode("utf-8") if ok else ""
    d4 = M.Docx(od) if ok else None
    txt4 = [b["text"] for b in d4.blocks()] if d4 else []
    t("docx: renumbered superscripts kept as superscript runs", ok and "Deep learning works^[1]^" in txt4[1] and "deep^[2]^" in txt4[1], txt4[:2])
    t("docx: IEEE list with real italics (no '*')", ok and "*" not in "".join(txt4) and "<w:i" in xml and txt4[3].startswith("[1] Y. LeCun"), txt4[3:])

    # ---------------- tex
    tex = "\\documentclass{article}\n\\begin{document}\nDeep learning \\cite{lecun2015}. Residual \\cite{he2015deep,he2016deep}. Broken \\cite{hochreiter}.\n\n\\bibliographystyle{plain}\n\\bibliography{refs}\n\\end{document}\n"
    base5, l5, b5, r5_ = e2e(root, "tex", {"main.tex": tex, "refs.bib": BIB}, {"case_id": "st-tex", "task": "fix keys", "output_contract": {"fields": ["case_id", "status", "tex"]}},
                             {"remap": {"hochreiter": "hochreiter1997"}})
    o5 = open(os.path.join(base5, "out", "main_revised.tex"), encoding="utf-8").read()
    bib5 = open(os.path.join(base5, "out", "references.bib"), encoding="utf-8").read()
    t("tex: duplicate keys merged, broken key remapped", "\\cite{he2016deep}" in o5 and "\\cite{hochreiter1997}" in o5 and "\\bibliography{references}" in o5, o5)
    t("tex: references.bib has only cited, escaped entries", bib5.count("@") == 3 and "J{\\\"u}rgen" in bib5, bib5[:300])
    if re.search(r"latex", json.dumps(r5_.get("outputs") or {})) or os.path.exists(os.path.join(base5, "out", "main_revised.pdf")):
        t("tex: compiled PDF without undefined citations", os.path.exists(os.path.join(base5, "out", "main_revised.pdf")) and "CHECK LaTeX" not in b5, b5[-400:])

    n_ok = sum(1 for _, ok, _ in RESULTS if ok)
    print("\n%d/%d passed (%s)" % (n_ok, len(RESULTS), root))
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
