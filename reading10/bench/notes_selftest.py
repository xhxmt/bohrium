#!/usr/bin/env python3
"""Self-test of the notes layer (notes.py) against make_notes_cases.py ground truth.

  python3 make_notes_cases.py out_notes && python3 notes_selftest.py out_notes [--scripts ../scripts]

For each synthetic paper: run_case.py -> notes.py brief -> build with correct notes (expect no CHECK,
status success, every contract field filled, contract files copied) -> build with deliberately wrong
notes (expect each error to be caught). Prints PASS / FAIL lines; exit code 1 on any failure.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

RES = []


def check(name, ok, detail=""):
    RES.append((name, "PASS" if ok else "FAIL", detail))


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    return p.stdout + p.stderr, p.returncode


def find_block(doc, snippet):
    sn = re.sub(r"\s+", "", snippet)
    for b in doc["blocks"]:
        if sn in re.sub(r"\s+", "", b.get("text", "")):
            return b["id"]
    return None


def section_id(doc, title):
    for s in doc["sections"]:
        if s["title"].strip().lower() == title.lower():
            return s["id"]
    return None


def good_notes(doc, gt, zh):
    B = lambda s: find_block(doc, s)  # noqa: E731
    if zh:
        card = {
            "research_question": {"text": "如何通过交联结构提高 SPE 的室温离子电导率并保持机械强度", "anchors": [B("本研究旨在通过交联结构")]},
            "data": [{"text": "共制备 12 组样品，交联剂质量分数 0%–15%", "anchors": [B("共制备 12 组样品")]}],
            "methods": [{"text": "交流阻抗谱（EIS）测离子电导率，频率 1 Hz–1 MHz，每样品测三次取平均", "anchors": [B("交流阻抗谱")]}],
            "key_findings": [{"text": "交联剂 10% 时 25 °C 离子电导率最高，为 0.12 mS/cm", "anchors": [B("交联剂质量分数为 10%"), "table-1"]},
                             {"text": "0.5 C 循环 500 次后容量保持率 92.3%", "anchors": [B("容量保持率为 92.3%。")]}],
            "conclusion": {"text": "交联结构提高离子电导率的同时保持机械强度", "anchors": [B("交联结构在提高离子电导率")]},
            "limitations": [{"text": "仅在 60 °C 以下测试，高温长期稳定性未评估", "source": "author", "anchors": [B("高温下的长期稳定性尚未评估")]}],
            "future_work": [{"text": "研究高温和高倍率下的性能", "anchors": [B("未来工作将研究")]}],
        }
        secs = [{"section": section_id(doc, t), "points": [{"text": t + " 要点", "anchors": [b]}]}
                for t, b in (("引言", B("本研究旨在")), ("实验部分", B("共制备 12 组样品")),
                             ("结果与讨论", B("交联剂质量分数为 10%")), ("结论", B("交联结构在提高")))]
        kn = [{"term": "固态聚合物电解质", "aliases": ["SPE"], "type": "material", "definition": "替代液态电解质", "anchors": [B("固态聚合物电解质（SPE）有望")]},
              {"term": "聚环氧乙烷", "aliases": ["PEO"], "type": "material", "definition": "电解质基体", "anchors": [B("聚环氧乙烷（PEO）")]},
              {"term": "交流阻抗谱", "aliases": ["EIS"], "type": "method", "definition": "测离子电导率", "anchors": [B("交流阻抗谱")]}]
    else:
        card = {
            "research_question": {"text": "Does edge-conditioned message passing improve molecular property prediction?",
                                  "anchors": [{"block": B("We study whether"), "quote": "edge-conditioned message passing improves"}]},
            "data": [{"text": "12,500 molecules split 80/10/10", "anchors": [B("split 80/10/10")]}],
            "methods": [{"text": "4 layers, hidden size 256; 200 epochs with Adam, learning rate 0.001", "anchors": [B("we use 4 layers"), B("200 epochs")]}],
            "key_findings": [{"text": "accuracy 87.4% vs 84.3% for the best baseline", "anchors": [B("compared with 84.3%"), "table-1"]},
                             {"text": "without the edge gate accuracy drops to 85.0%", "anchors": [B("Removing the edge gate")]}],
            "conclusion": {"text": "edge-conditioned message passing improves accuracy at equal cost", "anchors": [B("improves accuracy at equal cost")]},
            "limitations": [{"text": "only small organic molecules with at most 30 heavy atoms", "source": "author", "anchors": [B("at most 30 heavy atoms")]},
                            {"text": "baselines were not tuned", "source": "author", "anchors": [B("did not tune the baselines")]}],
            "future_work": [{"text": "extend to 3D conformers", "anchors": [B("Future work will extend")]}],
        }
        secs = [{"section": section_id(doc, t), "points": [{"text": t + " point", "anchors": [b]}]}
                for t, b in (("Introduction", B("In this work we propose")),
                             ("Related Work", B("Earlier descriptors")), ("Method", B("we use 4 layers")),
                             ("Experiments", B("split 80/10/10")), ("Discussion and Limitations", B("at most 30 heavy atoms")),
                             ("Conclusion", B("Future work will extend")))]
        kn = [{"term": "graph neural network", "aliases": ["GNN"], "type": "method", "definition": "network on graphs", "anchors": [B("graph neural network (GNN)")]},
              {"term": "density functional theory", "aliases": ["DFT"], "type": "method", "definition": "costly reference", "anchors": [B("density functional theory (DFT)")]},
              {"term": "extended-connectivity fingerprints", "aliases": ["ECFP"], "type": "concept", "definition": "substructure descriptors", "anchors": [B("(ECFP)")]}]
    return {"status": "success", "summary": {"text": "summary", "anchors": [card["key_findings"][0]["anchors"][0]]},
            "card": card, "sections": secs, "knowledge": kn}


def setup(tmp, pdf, contract, scripts):
    inp = os.path.join(tmp, "input")
    os.makedirs(inp, exist_ok=True)
    shutil.copy(pdf, os.path.join(inp, "paper.pdf"))
    case = {"case_id": "selftest-" + os.path.basename(pdf), "task": "生成结构化笔记",
            "materials": [{"kind": "pdf", "path": os.path.join(inp, "paper.pdf")}], "output_contract": contract}
    json.dump(case, open(os.path.join(inp, "case.json"), "w"), ensure_ascii=False)
    out, work = os.path.join(tmp, "output"), os.path.join(tmp, "work")
    o, rc = run([sys.executable, os.path.join(scripts, "run_case.py"), "--case", os.path.join(inp, "case.json"),
                 "--out", out, "--work", work, "--no-previews"])
    return out, work, o, rc


def build(scripts, work, notes, extra=()):
    for f in os.listdir(work):
        if f.startswith("notes") and f.endswith(".json") and "skeleton" not in f:
            os.remove(os.path.join(work, f))
    if os.path.exists(os.path.join(work, "answers.json")):
        os.remove(os.path.join(work, "answers.json"))
    json.dump(notes, open(os.path.join(work, "notes.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return run([sys.executable, os.path.join(scripts, "notes.py"), "build", "--state", os.path.join(work, "pdfdoc_state.json")] + list(extra))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases")
    ap.add_argument("--scripts", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
    a = ap.parse_args()
    scripts = os.path.abspath(a.scripts)
    for name, zh in (("zh_spe", True), ("en_gnn", False)):
        pdf = os.path.join(a.cases, name + ".pdf")
        if not os.path.exists(pdf):
            RES.append((name, "SKIP", "pdf missing (xelatex?)"))
            continue
        gt = json.load(open(os.path.join(a.cases, name + ".gt.json"), encoding="utf-8"))
        contract = ({"fields": ["case_id", "status", "研究问题", "主要结果", "局限", "知识点", "章节笔记", "来源", "不确定项"],
                     "files": ["notes.md"]} if zh else
                    {"fields": ["case_id", "status", "paper_card", "section_summaries", "key_concepts", "evidence",
                                "future_directions", "reading_time"], "files": ["structured_notes.md", "notes.jsonl"]})
        tmp = tempfile.mkdtemp(prefix="notes_st_")
        out, work, o, rc = setup(tmp, pdf, contract, scripts)
        check("%s run_case" % name, rc == 0, o[-300:] if rc else "")
        if rc:
            continue
        doc = json.load(open(os.path.join(out, "parsed", "document.json"), encoding="utf-8"))
        o, rc = run([sys.executable, os.path.join(scripts, "notes.py"), "brief", "--state", os.path.join(work, "pdfdoc_state.json")])
        check("%s brief runs" % name, rc == 0 and "SECTION TREE" in o, o[-300:])
        sk = json.load(open(os.path.join(work, "notes_skeleton.json"), encoding="utf-8"))
        must = {s["title"] for s in sk["sections"] if s["must_cover"]}
        want = set(gt["must_cover_titles"])
        check("%s must-cover sections" % name, must == want, "got %s want %s" % (sorted(must), sorted(want)))
        if gt.get("appendix_title"):
            ap_ = [s for s in sk["sections"] if s["title"] == gt["appendix_title"]]
            check("%s appendix after references not required" % name, bool(ap_) and not ap_[0]["must_cover"] and ap_[0]["role"] == "appendix")
        abbrs = {x["abbr"] for x in sk["acronyms"]}
        check("%s acronyms %s" % (name, gt["acronyms"]), set(gt["acronyms"]) <= abbrs, "got %s" % sorted(abbrs))
        lim_b = find_block(doc, gt["limitation_snippet"])
        check("%s limitation candidate in top 3" % name, lim_b in [c["block"] for c in sk["card_candidates"]["limitations"][:3]],
              "want %s got %s" % (lim_b, [c["block"] for c in sk["card_candidates"]["limitations"][:3]]))
        fut_b = find_block(doc, gt["future_snippet"])
        check("%s future-work candidate in top 3" % name, fut_b in [c["block"] for c in sk["card_candidates"]["future_work"][:3]])
        # ---- correct notes
        good = good_notes(doc, gt, zh)
        if not zh:
            o, rc = build(scripts, work, good)
            check("%s NOT MAPPED reported for reading_time" % name, "reading_time <- NOT MAPPED" in o)
            good["fields"] = {"reading_time": "not reported (the paper does not state a reading time)"}
        o, rc = build(scripts, work, good)
        n_check = len(re.findall(r"^CHECK: ", o, re.M))
        check("%s good notes: no CHECK" % name, n_check == 0, "\n".join(l for l in o.splitlines() if l.startswith("CHECK"))[:800])
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
        check("%s good notes: status success" % name, res.get("status") == "success", str(res.get("status")))
        empty = [f for f in contract["fields"] if res.get(f) in (None, "", [], {})]
        check("%s contract fields all filled" % name, empty == [], "empty: %s" % empty)
        for fn in contract["files"]:
            check("%s contract file %s" % (name, fn), os.path.exists(os.path.join(out, fn)))
        nj = json.load(open(os.path.join(out, "notes", "notes.json"), encoding="utf-8"))
        anchors = [an for r in [nj["papers"][0]] for f in r["card"].values() for it in f for an in it["anchors"]]
        check("%s every anchor resolved+verified" % name, anchors and all(an.get("resolved") and an["quote_check"]["verified"] for an in anchors))
        tab = [an for an in anchors if an["block"] == "table-1"]
        num = gt["numbers"]["conductivity" if zh else "accuracy"]
        other = gt["numbers"]["baseline"] if not zh else num
        check("%s table anchor quotes the matching row(s)" % name, bool(tab) and num in tab[0]["quote"] and other in tab[0]["quote"] and "|" in tab[0]["quote"],
              tab[0]["quote"] if tab else "no table anchor")
        if not zh:
            rq = nj["papers"][0]["card"]["research_question"][0]["anchors"][0]
            check("%s key phrase expanded to sentence" % name, rq.get("key_phrase") and rq["quote"].startswith("We study whether"), rq.get("quote", "")[:80])
        lines = open(os.path.join(out, "notes", "notes.jsonl"), encoding="utf-8").read().splitlines()
        check("%s notes.jsonl records" % name, len(lines) >= 12 and all(json.loads(l).get("anchors") is not None for l in lines))
        # ---- wrong notes: each error must be caught
        bad = json.loads(json.dumps(good))
        bad["card"]["key_findings"][0]["text"] = bad["card"]["key_findings"][0]["text"].replace(num, num + "9")
        bad["card"]["data"][0]["text"] += ("，约 1.25 万个分子" if zh else " (about 1.25 万 molecules)")
        bad["sections"] = bad["sections"][:-1]
        bad["knowledge"].append(dict(bad["knowledge"][0], term=bad["knowledge"][0]["aliases"][0], aliases=[]))
        bad["card"].pop("conclusion")
        bad["card"]["methods"][0]["anchors"] = ["p99-b1"]
        bad["card"]["limitations"][0]["anchors"] = [{"block": lim_b, "quote": "this quote is not in the paper at all"}]
        bad["sections"] = list(reversed(bad["sections"]))
        o, rc = build(scripts, work, bad)
        ok = lambda rx: re.search(rx, o, re.M) is not None  # noqa: E731
        check("%s bad: wrong number caught" % name, ok(r"CHECK: card\.key_findings\[0\]: number %s9" % re.escape(num)))
        check("%s bad: unknown number caught" % name, ok(r"CHECK: card\.data\[0\]: number 1\.25 does not occur"))
        last_title = (gt["must_cover_titles"])[-1]
        check("%s bad: missing section caught" % name, ok(r"CHECK: section sec-\d+ \(\d* ?%s" % re.escape(last_title)))
        check("%s bad: duplicate knowledge caught" % name, ok(r"CHECK: knowledge\[3\] .* duplicates knowledge\[0\]"))
        check("%s bad: missing card field caught" % name, ok(r"CHECK: card\.conclusion missing"))
        check("%s bad: unknown anchor caught" % name, ok(r"CHECK: card\.methods\[0\]: anchor p99-b1 not found"))
        check("%s bad: fake quote replaced" % name, ok(r"FIXED: card\.limitations\[0\]: quote not found verbatim"))
        check("%s bad: sections re-ordered" % name, ok(r"FIXED: section notes re-ordered"))
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
        check("%s bad: status lowered to partial" % name, res.get("status") == "partial", str(res.get("status")))
        shutil.rmtree(tmp, ignore_errors=True)
    w = max(len(r[0]) for r in RES)
    for n, s, d in RES:
        print("%-*s %s%s" % (w, n, s, ("  " + d.replace("\n", " | ")) if (s != "PASS" and d) else ""))
    nf = sum(1 for r in RES if r[1] == "FAIL")
    print("\n%d checks: %d pass, %d fail, %d skip" % (len(RES), sum(1 for r in RES if r[1] == "PASS"), nf,
                                                     sum(1 for r in RES if r[1] == "SKIP")))
    return 1 if nf else 0


if __name__ == "__main__":
    sys.exit(main())
