#!/usr/bin/env python3
"""Self-test for introkit.py: evidence cards, anchors, number checks, gap/contribution/grouping rules, draft handling.

  python3 bench/intro_selftest.py [--keep DIR]
"""
import argparse
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
IK = os.path.join(HERE, "..", "scripts", "introkit.py")
RES = []


def t(name, cond, info=""):
    RES.append(bool(cond))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name, ("  -- " + str(info)[:300]) if not cond and info else ""))


BIB = """@article{a2020, title={Window Attention}, author={Alpha, Ann and Beta, Bob}, journal={J}, year={2020}, volume={1}, pages={1--9},
 abstract={Window attention scales linearly. It handles 4,096 tokens. The global tokens must be chosen for each task.}}
@article{b2021, title={Hash Attention}, author={Gamma, Gil}, journal={K}, year={2021}, volume={2}, pages={3--4},
 abstract={Hashing reduces cost to O(L log L). Hashing introduces approximation error.}}
@article{c2019, title={Title Only Paper}, author={Delta, Dan}, journal={L}, year={2019}, volume={3}, pages={5--6}}
"""
OWN = "Our method adapts the pattern to the input.\nIt reaches 41.3 ROUGE-L on arXiv.\n"
DRAFT = "## Related Work\nAlpha et al. proposed window attention [@a2020]. Zed et al. showed it fails [@zed2022].\n"


def run(base, *args):
    p = subprocess.run([sys.executable, "-B", IK, "--work", os.path.join(base, "work"), "--out", os.path.join(base, "out")] + list(args), capture_output=True, text=True)
    return p.stdout + p.stderr


def mk(root, name, files, task):
    d = os.path.join(root, name, "in")
    os.makedirs(d)
    for n, c in files.items():
        open(os.path.join(d, n), "w", encoding="utf-8").write(c)
    json.dump({"case_id": name, "task": task, "output_contract": {"fields": ["case_id", "status", "introduction", "references", "evidence_map", "uncertainties"]}},
              open(os.path.join(d, "case.json"), "w"))
    base = os.path.join(root, name)
    return base, run(base, "load", "--input", d, "--case", os.path.join(d, "case.json"), "--task-md", "/x")


def write(base, intro, plan=None):
    os.makedirs(os.path.join(base, "work", "intro"), exist_ok=True)
    open(os.path.join(base, "work", "intro", "intro.md"), "w").write(intro)
    json.dump(plan or {}, open(os.path.join(base, "work", "intro", "plan.json"), "w"))
    return run(base, "build")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep")
    a = ap.parse_args()
    root = a.keep or tempfile.mkdtemp(prefix="itest-")
    if a.keep and os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root, exist_ok=True)
    base, out = mk(root, "x", {"related.bib": BIB, "method.md": OWN}, "Write the Introduction (background, related work, gap, contributions). IEEE.")
    st = json.load(open(os.path.join(base, "work", "intro", "state.json")))
    ev = st["cards"]["a2020"]["ev"]
    t("cards: abstract sentences with ids and kinds", ev["a2020#a3"]["kind"] == "limitation" and len(ev) == 3, ev)
    t("cards: title-only work flagged", "title only" in out)
    t("own facts numbered", any("41.3" in v["text"] for v in st["own"].values()))
    good = ("## Introduction\n\nLong inputs are costly for attention [@a2020] {{a2020#a1}}.\n\n## Related Work\n\n"
            "Window attention scales linearly and handles 4,096 tokens [@a2020] {{a2020#a1}} {{a2020#a2}}, while hashing reaches O(L log L) [@b2021] {{b2021#a1}}; "
            "they trade task-specific tuning against approximation error [@a2020; @b2021] {{a2020#a3}} {{b2021#a2}}.\n\n## Research Gap\n\n"
            "Global tokens must be chosen per task and hashing is approximate [@a2020; @b2021] {{a2020#a3}} {{b2021#a2}}.\n\n## Contributions\n\n"
            "- We adapt the pattern to the input {{O1#s1}}.\n- We reach 41.3 ROUGE-L on arXiv {{O1#s2}}.\n")
    b = write(base, good, {"groups": [{"name": "efficient attention", "dimension": "approach", "works": ["a2020", "b2021"]}], "not_cited": {"c2019": "title only"}})
    res = json.load(open(os.path.join(base, "out", "result.json")))
    t("clean build: success", res["status"] == "success" and "CHECK" not in b, b[-700:])
    md = open(os.path.join(base, "out", "introduction.md")).read()
    t("citations rendered IEEE, anchors removed", "[1]" in md and "[1], [2]" in md and "{{" not in md and "## References" in md, md[:500])
    em = [json.loads(x) for x in open(os.path.join(base, "out", "evidence_map.jsonl"))]
    t("evidence map: quotes attached", any(e["evidence"] and e["evidence"][0]["quote"].startswith("Window attention") for e in em))
    bad = good.replace("4,096 tokens", "16,384 tokens").replace("[@b2021] {{b2021#a1}}", "[@b2021]").replace("[@a2020; @b2021] {{a2020#a3}} {{b2021#a2}}.\n\n## Contributions", "[@a2020; @zz2000].\n\n## Contributions") \
        .replace("41.3", "45.0").replace("Long inputs are costly", "Attention has attracted much attention in recent years")
    b = write(base, bad, {})
    for key, name in (("CHECK number 16,384", "number not in cited evidence"), ("CHECK unknown citation key 'zz2000'", "unknown key"),
                      ("CHECK number 45.0 is not in the paper's own materials", "own number check"), ("has no evidence anchor", "claim without evidence"),
                      ("boilerplate", "boilerplate background"), ("no grouping given", "grouping required"), ("not cited", "uncited library work"),
                      ("gap is not tied to a limitation", "gap without limitation evidence")):
        t(name, key in b, b[-1500:])
    base2, out2 = mk(root, "d", {"related.bib": BIB, "method.md": OWN, "related_work_draft.md": DRAFT}, "Rewrite the related work draft. IEEE.")
    st2 = json.load(open(os.path.join(base2, "work", "intro", "state.json")))
    t("draft not parsed as library", set(st2["cards"]) == {"a2020", "b2021", "c2019"}, list(st2["cards"]))
    b = write(base2, "## Related Work\n\nWindow attention scales linearly [@a2020] {{a2020#a1}}, hashing is approximate [@b2021] {{b2021#a2}}.\n\n## Gap\n\nBoth need tuning or approximation [@a2020; @b2021] {{a2020#a3}} {{b2021#a2}}.\n",
              {"groups": [{"name": "g", "works": ["a2020", "b2021"]}]})
    d = json.load(open(os.path.join(base2, "out", "changes_vs_draft.json")))
    t("draft diff: removed citation not in library", "zed2022" in d[0]["draft_citations_not_in_library"] and "zed2022" in d[0]["citations_removed"], d)
    t("related-work-only task: no background/contribution part required", "part 'background' missing" not in b, b[-500:])
    # anchors: combined ids and anchors after the full stop
    b = write(base, good.replace("{{a2020#a1}} {{a2020#a2}}", "{{a2020#a1; a2020#a2}}").replace("[@b2021] {{b2021#a1}};", "[@b2021]. {{b2021#a1}}"),
              {"groups": [{"name": "efficient attention", "dimension": "approach", "works": ["a2020", "b2021"]}], "not_cited": {"c2019": "title only"}})
    md = open(os.path.join(base, "out", "introduction.md")).read()
    t("combined / trailing anchors accepted, none leaked", "{{" not in md and "no evidence anchor" not in b, b[-600:])
    t("verification.md written", os.path.exists(os.path.join(base, "out", "verification.md")))
    # Chinese JSON fields, English case task with Chinese task.md
    lib = json.dumps([{"key": "w1", "title": "钝化研究", "authors": ["王, 磊"], "year": 2022, "主要结论": "效率达到 21.1%。", "局限性": "湿度超过 40% 时效率下降。"}], ensure_ascii=False)
    base3, out3 = mk(root, "zh", {"related_works.json": lib, "要点.md": "本文效率 23.9%。"}, "Write an English introduction.")
    st3 = json.load(open(os.path.join(base3, "work", "intro", "state.json")))
    ids = list(st3["cards"]["w1"]["ev"])
    t("Chinese JSON fields get distinct evidence ids", "w1#fin1" in ids and "w1#lim1" in ids, ids)
    t("language from case.json, not task.md", st3["lang"] == "en")
    # v3: a single '# 引言' title over '## n ...' parts; contract files; target language; figure numbers; empty library; preview
    zgood = good.replace("## Introduction", "# Introduction\n\n## 1 Background").replace("## Related Work", "## 2 Related Work").replace("## Research Gap", "## 3 Research Gap").replace("## Contributions", "## 4 Contributions")
    b = write(base, zgood, {"groups": [{"name": "efficient attention", "dimension": "approach", "works": ["a2020", "b2021"]}], "not_cited": {"c2019": "title only"}})
    em = [json.loads(x) for x in open(os.path.join(base, "out", "evidence_map.jsonl"))]
    t("gap part found under a single H1 title", any(e["section"] == "gap" for e in em) and "part 'gap' missing" not in b, b[-600:])
    t("rendered PDF + PNG preview", os.path.exists(os.path.join(base, "out", "introduction.pdf")) and any(f.startswith("introduction_preview") for f in os.listdir(os.path.join(base, "out"))), os.listdir(os.path.join(base, "out")))
    b = write(base, good.replace("- We reach 41.3 ROUGE-L on arXiv {{O1#s2}}.", "- Table 3 shows 41.3 ROUGE-L on arXiv {{O1#s2}}, compared with Window Attention [@a2020] {{a2020#a1}}."),
              {"groups": [{"name": "efficient attention", "dimension": "approach", "works": ["a2020", "b2021"]}], "not_cited": {"c2019": "title only"}})
    t("table number and own number in a contribution are not CHECKed", "CHECK" not in b, b[-800:])
    d4 = os.path.join(root, "k", "in")
    os.makedirs(d4)
    open(os.path.join(d4, "related.bib"), "w").write(BIB)
    open(os.path.join(d4, "method.md"), "w").write(OWN)
    json.dump({"case_id": "k", "task": "请用英文撰写论文引言，包括研究背景、相关工作、研究空白和贡献。" + "材料见输入目录。" * 3,
               "output_contract": {"fields": ["case_id", "status", "introduction"], "files": ["contribution_map.json", "evidence_map.jsonl"]}},
              open(os.path.join(d4, "case.json"), "w"), ensure_ascii=False)
    base4 = os.path.join(root, "k")
    run(base4, "load", "--input", d4, "--case", os.path.join(d4, "case.json"), "--task-md", "/x")
    st4 = json.load(open(os.path.join(base4, "work", "intro", "state.json")))
    t("explicit 'write in English' in a Chinese task -> en / IEEE", st4["lang"] == "en" and st4["style"] == "ieee", (st4["lang"], st4["style"]))
    write(base4, good, {"groups": [{"name": "efficient attention", "dimension": "approach", "works": ["a2020", "b2021"]}], "not_cited": {"c2019": "title only"}})
    cm = json.load(open(os.path.join(base4, "out", "contribution_map.json")))
    t("contract file contribution_map.json not overwritten by the evidence map", not (isinstance(cm, list) and cm and "sentence" in cm[0]), str(cm)[:200])
    base5, _ = mk(root, "e", {"method.md": OWN}, "Write the Introduction with related work and citations. IEEE.")
    write(base5, "## Introduction\n\nLong inputs are costly {{JUDGE}}.\n\n## Contributions\n\n- We reach 41.3 ROUGE-L {{O1#s2}}.\n")
    r5 = json.load(open(os.path.join(base5, "out", "result.json")))
    t("empty library -> partial", r5["status"] == "partial", r5["status"])
    # v4: {{MATRIX}} -> comparison table in the text; an anchor opening a paragraph does not steal the previous full stop
    mgood = good.replace("## Research Gap", "{{MATRIX}}\n\n## Research Gap")
    mplan = {"groups": [{"name": "efficient attention", "dimension": "approach", "works": ["a2020", "b2021"]}], "not_cited": {"c2019": "title only"},
             "matrix": {"dimensions": ["mechanism", "limitation"], "rows": {"a2020": {"name": "WinAttn", "mechanism": "window", "limitation": "tuning"},
                                                                          "b2021": {"mechanism": "hashing"}, "this work": {"mechanism": "adaptive blocks"}}}}
    b = write(base, mgood, mplan)
    md = open(os.path.join(base, "out", "introduction.md")).read()
    em = [json.loads(x) for x in open(os.path.join(base, "out", "evidence_map.jsonl"))]
    t("{{MATRIX}} -> captioned table with numbered citations, own row, 'not reported' cells", "Table 1." in md and re.search(r"\| WinAttn \[\d\] \| efficient attention \| window \| tuning \|", md) and "| This work |" in md
      and "not reported" in md and "{{" not in md and not any("MATRIX" in e["sentence"] for e in em), md[md.find("Table 1"):][:900])
    b = write(base, good, mplan)
    t("matrix in plan but no table in text -> REVIEW", "no comparison table in the text" in b, b[-600:])
    t("anchor at paragraph start keeps previous full stop", "x.\n\n{{a#1}} y" == __import__("importlib").import_module("introkit").normalize_anchors("x.\n\n{{a#1}} y")
      if os.path.dirname(IK) in sys.path or sys.path.insert(0, os.path.dirname(IK)) is None else False)
    # a pointer string in plan.json "fields" does not replace a contract field the build fills
    write(base, good, {"groups": [{"name": "efficient attention", "dimension": "approach", "works": ["a2020", "b2021"]}], "not_cited": {"c2019": "title only"},
                       "fields": {"evidence_map": "见 evidence_map.jsonl", "uncertainties": ["kept"]}})
    r4 = json.load(open(os.path.join(base, "out", "result.json")))
    t("pointer string in plan fields does not replace build content", isinstance(r4.get("evidence_map"), list) and r4.get("uncertainties") == ["kept"], str(r4.get("evidence_map"))[:200])
    # PDF-only related work is not taken as own material
    have_pdf = shutil.which("pdftotext") is not None
    print("\n%d/%d passed (%s)" % (sum(RES), len(RES), root))
    return 0 if all(RES) else 1


if __name__ == "__main__":
    sys.exit(main())
