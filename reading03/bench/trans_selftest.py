#!/usr/bin/env python3
"""Self-test of the translation layer (translate.py).

  python3 make_trans_cases.py out_trans && python3 trans_selftest.py out_trans [--scripts ../scripts]

Part 1: unit tests of the per-segment checks (each rule must fire on a bad pair and stay quiet on a good one).
Part 2: end to end on two synthetic papers -- en_gnn (en->zh) and zh_spe (zh->en): run_case -> init ->
        save (correct translations written by hand) -> build; expect full coverage, no CHECK, status success,
        every contract field filled (English and Chinese field names), contract files copied; then a broken
        batch must be caught and lower the status.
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


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.stdout + p.stderr, p.returncode


# ---------------------------------------------------------------- part 1
UNIT = [
    # (name, src, good translation, bad translation, expected substring of a CHECK/REVIEW on the bad one, level)
    ("number kept", "The model reaches 87.4% accuracy.", "该模型的准确率达到 87.4%。", "该模型的准确率达到 84.7%。", "87.4", "CHECK"),
    ("no invented number", "Accuracy improves markedly.", "准确率显著提高。", "准确率提高了 12%。", "do not occur", "CHECK"),
    ("spelled number ok", "We train for twelve hours on eight GPUs.", "我们在 8 块 GPUs 上训练 12 小时。", "我们在 GPUs 上训练。", None, None),
    ("thousands separator", "The set has 12,500 molecules.", "该数据集包含 12500 个分子。", "该数据集包含 1250 个分子。", "12500", "CHECK"),
    ("citation kept", "This was shown before [3, 5].", "此前已有研究表明这一点 [3, 5]。", "此前已有研究表明这一点 [3]。", "citation", "CHECK"),
    ("identifier kept", "We use 8 NVIDIA P100 GPUs and ResNet-152.", "我们使用 8 块 NVIDIA P100 GPUs 和 ResNet-152。", "我们使用 8 块 NVIDIA GPUs 和残差网络。", "P100", "CHECK"),
    ("negation kept", "The method does not require labels.", "该方法不需要标签。", "该方法需要标签。", "negation", "CHECK"),
    ("bound kept", "It needs at least 30 samples.", "它至少需要 30 个样本。", "它需要 30 个样本。", "bound", "CHECK"),
    ("modal kept", "This may explain the gap.", "这可能解释了这一差距。", "这解释了这一差距。", "modal", "REVIEW"),
    ("approx kept", "Training takes about 3 days.", "训练大约需要 3 天。", "训练需要 3 天。", "approx", "REVIEW"),
    ("only kept", "The benchmark covers only small molecules with at most 30 heavy atoms.",
     "该基准仅涵盖重原子数至多为 30 的小分子。", "该基准涵盖重原子数至多为 30 的小分子。", "only", "REVIEW"),
    ("label Table", "Results are listed in Table 2.", "结果列于表 2。", "结果列于下表。", "2", "CHECK"),
    ("untranslated", "Self-attention relates different positions of a single sequence to compute a representation.",
     "自注意力关联单个序列中的不同位置以计算其表示。",
     "Self-attention relates different positions of a single sequence to compute a representation.", "untranslated", "CHECK"),
    ("omission", "Edge-conditioned message passing improves accuracy at equal cost. Future work will extend the model to 3D "
                 "conformers and to larger molecules. We also plan to study proteins and crystalline materials in detail.",
     "边条件消息传递在相同代价下提高了准确率。未来工作将把该模型扩展到 3D 构象和更大的分子。我们还计划详细研究蛋白质和晶体材料。",
     "提高了准确率。", "shorter", "CHECK"),
    ("ordinal ok", "31st Conference on Neural Information Processing Systems (NIPS 2017).",
     "第 31 届神经信息处理系统大会（NIPS 2017）。", "神经信息处理系统大会（NIPS 2017）。", "31", "CHECK"),
    ("author kept", "Smith et al. [4] proposed this idea.", "Smith 等人 [4] 提出了这一想法。", "史密斯等人 [4] 提出了这一想法。", "Smith", "REVIEW"),
]
UNIT_ZH = [
    ("zh->en number", "容量保持率为 92.3%。", "The capacity retention is 92.3%.", "The capacity retention is 93.2%.", "92.3", "CHECK"),
    ("zh->en chinese numeral", "每个样品测试三次取平均值。", "Each sample was measured three times and averaged.",
     "Each sample was measured and averaged.", None, None),
    ("zh->en bound", "本研究仅在 60 °C 以下进行了测试。", "The tests were carried out only below 60 °C.", "The tests were carried out at 60 °C.", "bound", "CHECK"),
    ("zh->en untranslated", "交联结构在提高离子电导率的同时保持了机械强度，这是本文的主要发现。",
     "The crosslinked structure raises ionic conductivity while keeping mechanical strength; this is the main finding.",
     "交联结构在提高离子电导率的同时保持了机械强度，这是本文的主要发现。", "Chinese", "CHECK"),
]


def unit_tests(T):
    for direction, cases in (("en-zh", UNIT), ("zh-en", UNIT_ZH)):
        for name, src, good, bad, want, level in cases:
            seg = {"id": "u", "src": src, "kind": "paragraph"}
            ck, rv = T.check_segment(seg, good, direction, {})
            check("unit %s: good pair is clean" % name, not ck, "; ".join(ck))
            if want is None:
                continue
            ck, rv = T.check_segment(seg, bad, direction, {})
            pool = ck if level == "CHECK" else ck + rv
            check("unit %s: bad pair caught (%s)" % (name, level), any(want in x for x in pool), "got CHECK %s REVIEW %s" % (ck, rv))
    seg = {"id": "u", "src": "We use multi-head attention.", "kind": "paragraph"}
    g = {"multi-head attention": "多头注意力"}
    check("unit glossary: locked term used", not T.check_segment(seg, "我们使用多头注意力。", "en-zh", g)[0])
    check("unit glossary: violation caught", any("glossary" in x for x in T.check_segment(seg, "我们使用多首注意。", "en-zh", g)[0]))
    seg = {"id": "u", "src": "Model | Accuracy (%) | Params (M)", "kind": "table_header", "cells": 3}
    check("unit table header: cells kept", not T.check_segment(seg, "模型 | 准确率 (%) | 参数量 (M)", "en-zh", {})[0])
    check("unit table header: cell count caught", any("cells" in x for x in T.check_segment(seg, "模型 准确率 (%) | 参数量 (M)", "en-zh", {})[0]))
    # v2 regressions
    check("rich_src: power, footnote mark, subscript", [T.rich_src({"text_rich": x}) for x in ("up to 60 × 10<sup>4</sup> iterations", "loss functions<sup>2</sup> and", "scale d<sub>k</sub>", "R<sup>2</sup> = 0.9")] ==
          ["up to 60 × 10^4 iterations", "loss functions[^2] and", "scale d_k", "R^2 = 0.9"])
    g, _src = T.given_glossary({"glossary": {"self-attention": "自注意力"}, "constraints": {"terminology": [{"term": "BLEU", "translation": "BLEU"}]}}, "", {}, None)
    check("glossary from case.json dict / list of objects", g.get("self-attention") == "自注意力" and g.get("BLEU") == "BLEU", dict(g))
    gp = T.parse_glossary_text("术语：softmax function=softmax 函数，long short-term memory=长短期记忆（LSTM），attention=注意力")
    check("glossary text: mixed-script translations kept whole", gp.get("softmax function") == "softmax 函数" and gp.get("long short-term memory") == "长短期记忆（LSTM）" and gp.get("attention") == "注意力", dict(gp))
    check("term match ignores plural", bool(T.term_rx("attention heads", "en").search("each attention head")))
    check("negation: 不同/未来/非常 are not negations", len(T.NEG_ZH.findall("不同模型在未来非常重要")) == 0 and len(T.NEG_ZH.findall("该方法不适用")) == 1)
    CI = sys.modules.get("pdfdoc.caseio") or __import__("pdfdoc.caseio", fromlist=["caseio"])
    check("flat contract with a 'result' field keeps all fields", CI.contract_fields({"case_id": "string", "status": "string", "result": "string", "glossary": "array"}) == ["case_id", "status", "result", "glossary"])
    pairs = T.parse_glossary_text("任务：按术语表翻译（attention=注意力，token=词元，benchmark=基准）")
    check("unit glossary parsed from task text", dict(pairs) == {"attention": "注意力", "token": "词元", "benchmark": "基准"}, str(dict(pairs)))


# ---------------------------------------------------------------- part 2
EN_ZH = {
    "Message Passing Networks": "用于分子性质预测的消息传递网络",
    "Abstract": "摘要",
    "We study whether": "我们研究带有边条件消息传递的图神经网络（GNN）能否改进分子性质预测。在一个包含 12,500 个分子的基准上，我们的模型达到 87.4% 的准确率，比最强基线高 3.1 个百分点。",
    "1 Introduction": "1 引言",
    "Predicting molecular": "用密度泛函理论（DFT）从结构预测分子性质代价高昂。本文提出一种从分子图中学习的边条件消息传递网络。",
    "Our contributions": "我们的贡献是一种新的边门控函数，以及与五个基线的受控比较。",
    "2 Related Work": "2 相关工作",
    "Earlier descriptors": "扩展连通性指纹（ECFP）等早期描述符编码了子结构，但忽略了几何信息。",
    "3 Method": "3 方法",
    "3.1 Message Passing": "3.1 消息传递",
    "Each layer updates": "每一层用按键类型门控的消息更新节点状态；我们使用 4 层，隐藏维度为 256。",
    "3.2 Training": "3.2 训练",
    "Models are trained": "模型在一块 GPU 上使用 Adam 优化器、学习率 0.001 训练 200 个 epoch。",
    "4 Experiments": "4 实验",
    "4.1 Dataset": "4.1 数据集",
    "The benchmark contains": "该基准包含 12,500 个分子，按 80/10/10 划分为训练集、验证集和测试集。",
    "4.2 Results": "4.2 结果",
    "Table 1 compares": "表 1 在测试集上比较了所有模型。我们的模型达到 87.4% 的准确率，而最佳基线为 84.3%。去掉边门控后准确率降至 85.0%。",
    "Table 1: Test accuracy": "表 1：所有模型的测试准确率",
    "Model | Accuracy": "模型 | 准确率 (%) | 参数量 (M)",
    "Best baseline | Ours": "最佳基线 | 本文方法",
    "5 Discussion": "5 讨论与局限",
    "The benchmark covers only": "该基准仅涵盖重原子数至多为 30 的有机小分子，因此结果可能无法推广到蛋白质或材料。",
    "We did not tune": "我们没有在已发表设置之外调优这些基线。",
    "6 Conclusion": "6 结论",
    "Edge-conditioned message passing": "边条件消息传递在相同代价下提高了准确率。未来工作将把该模型扩展到 3D 构象。",
    "References": "参考文献",
    "A Hyperparameter Search": "A 超参数搜索",
    "We searched hidden sizes": "我们搜索了隐藏维度 128、256 和 512，并在正文中报告最佳设置。",
}
ZH_EN = {
    "交联固态聚合物电解质的离子电导率": "Ionic Conductivity and Cycling Stability of Crosslinked Solid Polymer Electrolytes",
    "摘要": "Abstract: Solid polymer electrolytes (SPE) may replace liquid electrolytes to improve the safety of lithium batteries. "
            "We prepare crosslinked electrolyte membranes based on poly(ethylene oxide) (PEO); the ionic conductivity reaches "
            "0.12 mS/cm at 25 °C, and the capacity retention is 92.3% after 500 cycles.",
    "1 引言": "1 Introduction",
    "固态聚合物电解质（SPE）的室温": "The room-temperature ionic conductivity of solid polymer electrolytes (SPE) is low, which limits their use. "
                              "This study aims to raise the room-temperature ionic conductivity through a crosslinked structure while keeping mechanical strength.",
    "已有工作多采用增塑剂": "Earlier work mostly used plasticizers, but they lower the mechanical strength of the membrane; this is the problem addressed here.",
    "2 实验部分": "2 Experimental",
    "2.1 材料与制备": "2.1 Materials and Preparation",
    "共制备 12 组样品": "In total 12 groups of samples were prepared with crosslinker mass fractions of 0%–15%; each group was dried in vacuum at 60 °C for 24 h.",
    "2.2 表征方法": "2.2 Characterization",
    "离子电导率采用交流阻抗谱": "Ionic conductivity was measured by electrochemical impedance spectroscopy (EIS) over 1 Hz–1 MHz; each sample was measured three times and averaged.",
    "3 结果与讨论": "3 Results and Discussion",
    "交联剂质量分数为 10% 时": "At a crosslinker mass fraction of 10%, the sample shows the highest ionic conductivity at 25 °C, 0.12 mS/cm, about 3 times that of the uncrosslinked sample.",
    "表 1 列出了": "Table 1 lists the ionic conductivity and tensile strength for different crosslinker contents.",
    "表 1: 不同交联剂": "Table 1: Properties of samples with different crosslinker contents",
    "交联剂/% |": "Crosslinker/% | Conductivity/(mS/cm) | Tensile strength/MPa",
    "LiFePO4 半电池": "The LiFePO4 half cell retains 92.3% of its capacity after 500 cycles at 0.5 C.",
    "本研究仅在 60 °C": "This study was tested only below 60 °C; the long-term stability at high temperature has not been evaluated.",
    "4 结论": "4 Conclusion",
    "交联结构在提高离子电导率的同时": "The crosslinked structure raises ionic conductivity while keeping mechanical strength. "
                                 "Future work will study the electrolyte at high temperature and high rate.",
    "参考文献": "References",
}


def write_batch(path, plan, table, mutate=None):
    lines = []
    miss = []
    for s in plan["segments"]:
        key = next((k for k in sorted(table, key=len, reverse=True) if s["src"].startswith(k)), None)
        if key is None:
            miss.append(s["id"])
            continue
        tr = table[key]
        if mutate:
            tr = mutate(s, tr)
        if tr is None:
            continue
        lines.append("### %s\n%s\n" % (s["id"], tr))
    open(path, "w", encoding="utf-8").write("\n".join(lines))
    return miss


def e2e(name, pdf, table, contract, scripts, glossary, broken):
    tmp = tempfile.mkdtemp(prefix="tr_st_")
    inp = os.path.join(tmp, "input")
    os.makedirs(inp)
    shutil.copy(pdf, os.path.join(inp, "paper.pdf"))
    json.dump({"case_id": "st-" + name, "task": "翻译全文，输出双语对照与术语表", "materials": [{"kind": "pdf", "path": os.path.join(inp, "paper.pdf")}],
               "output_contract": contract}, open(os.path.join(inp, "case.json"), "w"), ensure_ascii=False)
    out, work = os.path.join(tmp, "output"), os.path.join(tmp, "work")
    py = sys.executable
    o, rc = run([py, os.path.join(scripts, "run_case.py"), "--case", os.path.join(inp, "case.json"), "--out", out, "--work", work, "--no-previews"])
    check("%s run_case" % name, rc == 0, o[-300:])
    st = ["--state", os.path.join(work, "pdfdoc_state.json")]
    o, rc = run([py, os.path.join(scripts, "translate.py"), "init"] + st)
    check("%s init" % name, rc == 0 and "TRANSLATION PLAN" in o, o[-300:])
    plan = json.load(open(os.path.join(work, "tr", "plan.json"), encoding="utf-8"))
    check("%s direction %s" % (name, "en-zh" if name == "en_gnn" else "zh-en"), plan["direction"] == ("en-zh" if name == "en_gnn" else "zh-en"))
    check("%s references kept in the original" % name, any(k["kind"] == "reference" for k in plan["kept_original"]) and
          not any(s["kind"] == "reference" for s in plan["segments"]))
    json.dump(glossary, open(os.path.join(work, "tr", "glossary.json"), "w", encoding="utf-8"), ensure_ascii=False)
    b1 = os.path.join(work, "tr", "batch-01.md")
    miss = write_batch(b1, plan, table)
    check("%s test table covers every segment" % name, not miss, str(miss))
    o, rc = run([py, os.path.join(scripts, "translate.py"), "save", b1] + st)
    n_ck = len(re.findall(r"^CHECK: ", o, re.M))
    check("%s correct batch: no CHECK on save" % name, n_ck == 0, "\n".join(l for l in o.splitlines() if l.startswith("CHECK"))[:700])
    check("%s save reports completion" % name, "all %d segments are translated" % len(plan["segments"]) in o)
    o, rc = run([py, os.path.join(scripts, "translate.py"), "build"] + st)
    check("%s build: no CHECK" % name, not re.search(r"^CHECK: ", o, re.M), "\n".join(l for l in o.splitlines() if l.startswith("CHECK"))[:700])
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    check("%s status success" % name, res.get("status") == "success", str(res.get("status")))
    empty = [f for f in contract["fields"] if res.get(f) in (None, "", [], {})]
    check("%s contract fields filled" % name, not empty, "empty %s; mapping: %s" % (empty, [l for l in o.splitlines() if l.startswith("contract mapping")]))
    for fn in contract.get("files", []):
        check("%s contract file %s" % (name, fn), os.path.exists(os.path.join(out, fn)))
    al = [json.loads(l) for l in open(os.path.join(out, "translation", "alignment.jsonl"), encoding="utf-8")]
    check("%s alignment: one row per segment with locator" % name, len(al) == len(plan["segments"]) and all(r["page"] and r["bbox"] for r in al))
    tmd = open(os.path.join(out, "translation", "translation.md"), encoding="utf-8").read()
    check("%s translation.md keeps heading structure" % name, re.search(r"^## (1 |1\s)", tmd, re.M) is not None, tmd[:200])
    bil = open(os.path.join(out, "translation", "bilingual.md"), encoding="utf-8").read()
    check("%s bilingual.md lists kept originals" % name, "保留原文的内容" in bil)
    # broken batch: number changed, sentence dropped, negation dropped, glossary violated, one segment untranslated
    def mutate(s, tr):
        if name == "en_gnn":
            if s["src"].startswith("Table 1 compares"):
                return tr.replace("84.3%", "83.4%")
            if s["src"].startswith("We did not tune"):
                return "我们在已发表设置之外调优了这些基线。"
            if s["src"].startswith("We study whether"):
                return tr.replace("图神经网络", "图网络")
            if s["src"].startswith("Each layer"):
                return None
        else:
            if s["src"].startswith("LiFePO4"):
                return tr.replace("92.3%", "93.2%")
            if s["src"].startswith("本研究仅在 60"):
                return "This study was tested at 60 °C; the long-term stability at high temperature was evaluated."
            if s["src"].startswith("离子电导率采用"):
                return tr.replace("electrochemical impedance spectroscopy", "AC impedance")
            if s["src"].startswith("2.2 表征"):
                return None
        return tr
    for f in os.listdir(os.path.join(work, "tr")):
        if f.startswith("batch-"):
            os.remove(os.path.join(work, "tr", f))
    os.remove(os.path.join(work, "tr", "translations.json"))
    write_batch(b1, plan, table, mutate)
    o, rc = run([py, os.path.join(scripts, "translate.py"), "save", b1] + st)
    o2, rc = run([py, os.path.join(scripts, "translate.py"), "build"] + st)
    for label, rx in broken:
        check("%s broken: %s caught" % (name, label), re.search(rx, o + o2, re.M) is not None, rx)
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    check("%s broken: status partial" % name, res.get("status") == "partial", str(res.get("status")))
    shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases")
    ap.add_argument("--scripts", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
    a = ap.parse_args()
    scripts = os.path.abspath(a.scripts)
    sys.path.insert(0, scripts)
    import translate as T  # noqa: E402
    unit_tests(T)
    en = os.path.join(a.cases, "en_gnn.pdf")
    zh = os.path.join(a.cases, "zh_spe.pdf")
    if os.path.exists(en):
        e2e("en_gnn", en, EN_ZH, {"fields": ["case_id", "status", "bilingual_paragraphs", "glossary", "translated_title",
                                             "translated_abstract", "qa_checks", "untranslated_items"],
                                  "files": ["bilingual.md", "glossary.csv"]}, scripts,
            {"graph neural network": "图神经网络", "message passing": "消息传递", "benchmark": "基准", "baseline": "基线",
             "accuracy": "准确率", "GNN": "GNN", "ECFP": "ECFP", "DFT": "DFT"},
            [("changed number", r"CHECK: .*84\.3 missing"), ("dropped negation", r"CHECK: p\d+-b\d+: source has a negation"),
             ("glossary violation", r"CHECK: .*glossary term 'graph neural network'"),
             ("missing segment", r"CHECK: p\d+-b\d+: not translated")])
    else:
        RES.append(("en_gnn e2e", "SKIP", "pdf missing (xelatex?)"))
    if os.path.exists(zh):
        e2e("zh_spe", zh, ZH_EN, {"fields": ["case_id", "status", "双语对照", "术语表", "核验清单", "译文"],
                                  "files": ["translation.md"]}, scripts,
            {"固态聚合物电解质": "solid polymer electrolyte", "离子电导率": "ionic conductivity",
             "交流阻抗谱": "electrochemical impedance spectroscopy", "交联剂": "crosslinker"},
            [("changed number", r"CHECK: .*92\.3 missing"), ("dropped bound", r"CHECK: .*bound qualifier"),
             ("glossary violation", r"CHECK: .*glossary term '交流阻抗谱'"),
             ("missing segment", r"CHECK: p\d+-b\d+: not translated")])
    else:
        RES.append(("zh_spe e2e", "SKIP", "pdf missing (xelatex?)"))
    w = max(len(r[0]) for r in RES)
    for n, s, d in RES:
        print("%-*s %s%s" % (w, n, s, ("  " + d.replace("\n", " | ")) if (s != "PASS" and d) else ""))
    nf = sum(1 for r in RES if r[1] == "FAIL")
    print("\n%d checks: %d pass, %d fail, %d skip" % (len(RES), sum(1 for r in RES if r[1] == "PASS"), nf,
                                                     sum(1 for r in RES if r[1] == "SKIP")))
    return 1 if nf else 0


if __name__ == "__main__":
    sys.exit(main())
