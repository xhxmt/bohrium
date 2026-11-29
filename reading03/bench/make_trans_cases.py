#!/usr/bin/env python3
"""Two synthetic papers with exact ground truth for the translation layer (xelatex).

  python3 make_trans_cases.py OUTDIR

  zh_spe   Chinese two-column materials paper (ctexart): abstract without a numbered heading,
           1 引言 / 2 实验部分 (2.1, 2.2) / 3 结果与讨论 (table) / 4 结论 / 参考文献;
           acronyms in "中文全称（ABBR）" form; an author-stated limitation and a future-work line.
  en_gnn   English two-column paper: Abstract, 1 Introduction ... 6 Conclusion, References,
           then an appendix after the references (must not count as a section to cover);
           "long form (ABBR)" acronyms, a results table, numbers with thousands separators.
The ground truth (<case>.gt.json) is written from the same Python data as the LaTeX.
"""
import json
import os
import subprocess
import sys

ZH = {
    "title": "交联固态聚合物电解质的离子电导率与循环稳定性",
    "abstract": ("固态聚合物电解质（SPE）有望替代液态电解质以提高锂电池安全性。本文以聚环氧乙烷（PEO）为基体制备交联电解质膜，"
                 "在 25 °C 下离子电导率达到 0.12 mS/cm，循环 500 次后容量保持率为 92.3%。"),
    "sections": [
        ("引言", None, ["固态聚合物电解质（SPE）的室温离子电导率偏低，限制了其应用。本研究旨在通过交联结构提高室温离子电导率并保持机械强度。",
                        "已有工作多采用增塑剂，但会降低膜的机械强度，这是本文要解决的问题。"]),
        ("实验部分", [("材料与制备", ["共制备 12 组样品，交联剂质量分数为 0%–15%，每组样品在 60 °C 真空干燥 24 h。"]),
                      ("表征方法", ["离子电导率采用交流阻抗谱（EIS）测定，频率范围为 1 Hz–1 MHz，每个样品测试三次取平均值。"])], []),
        ("结果与讨论", None, ["交联剂质量分数为 10% 时，样品在 25 °C 下离子电导率最高，为 0.12 mS/cm，比未交联样品提高约 3 倍。",
                              "表 1 列出了不同交联剂含量下的离子电导率与拉伸强度。",
                              "LiFePO4 半电池在 0.5 C 下循环 500 次后容量保持率为 92.3%。",
                              "本研究仅在 60 °C 以下进行了测试，高温下的长期稳定性尚未评估。"]),
        ("结论", None, ["交联结构在提高离子电导率的同时保持了机械强度。未来工作将研究该电解质在高温和高倍率下的性能。"]),
    ],
    "table": {"caption": "不同交联剂含量样品的性能", "header": ["交联剂/%", "电导率/(mS/cm)", "拉伸强度/MPa"],
              "rows": [["0", "0.04", "1.8"], ["5", "0.08", "2.6"], ["10", "0.12", "3.1"], ["15", "0.09", "3.5"]]},
    "refs": ["张三, 李四. 聚合物电解质研究进展[J]. 化学学报, 2020, 78(1): 1-10.",
             "Wang X, et al. Crosslinked PEO electrolytes[J]. J. Power Sources, 2021, 480: 228-235."],
}

EN = {
    "title": "Message Passing Networks for Molecular Property Prediction",
    "abstract": ("We study whether a graph neural network (GNN) with edge-conditioned message passing improves molecular "
                 "property prediction. On a benchmark of 12,500 molecules our model reaches an accuracy of 87.4%, "
                 "3.1 points above the strongest baseline."),
    "sections": [
        ("Introduction", None, ["Predicting molecular properties from structure is costly with density functional theory (DFT). "
                                "In this work we propose an edge-conditioned message passing network that learns from molecular graphs.",
                                "Our contributions are a new edge gating function and a controlled comparison with five baselines."]),
        ("Related Work", None, ["Earlier descriptors such as extended-connectivity fingerprints (ECFP) encode substructures but ignore geometry."]),
        ("Method", [("Message Passing", ["Each layer updates node states with messages gated by bond type; we use 4 layers and a hidden size of 256."]),
                    ("Training", ["Models are trained for 200 epochs with the Adam optimizer and a learning rate of 0.001 on one GPU."])], []),
        ("Experiments", [("Dataset", ["The benchmark contains 12,500 molecules split 80/10/10 into training, validation and test sets."]),
                         ("Results", ["Table 1 compares all models on the test split.",
                                      "Our model reaches an accuracy of 87.4%, compared with 84.3% for the best baseline.",
                                      "Removing the edge gate lowers accuracy to 85.0%."])], []),
        ("Discussion and Limitations", None, ["The benchmark covers only small organic molecules with at most 30 heavy atoms, "
                                              "so the results may not transfer to proteins or materials.",
                                              "We did not tune the baselines beyond their published settings."]),
        ("Conclusion", None, ["Edge-conditioned message passing improves accuracy at equal cost. "
                              "Future work will extend the model to 3D conformers."]),
    ],
    "table": {"caption": "Test accuracy of all models", "header": ["Model", "Accuracy (%)", "Params (M)"],
              "rows": [["ECFP + MLP", "79.2", "1.1"], ["GCN", "82.6", "0.9"], ["Best baseline", "84.3", "1.4"],
                       ["Ours", "87.4", "1.2"]]},
    "refs": ["D. Smith and J. Doe. Graph networks for chemistry. In Proc. ICML, 2019.",
             "A. Lee. Molecular fingerprints revisited. J. Chem. Inf. Model., 60(2):100-110, 2020."],
    "appendix": ("Hyperparameter Search", ["We searched hidden sizes 128, 256 and 512 and report the best setting in the main text."]),
}


def esc(t):
    for a, b in (("\\", r"\textbackslash{}"), ("%", r"\%"), ("&", r"\&"), ("#", r"\#"), ("_", r"\_")):
        t = t.replace(a, b)
    return t


def table_tex(t, zh):
    cols = "l" * len(t["header"])
    rows = [" & ".join(esc(c) for c in t["header"]) + r" \\ \hline"] + [" & ".join(esc(c) for c in r) + r" \\" for r in t["rows"]]
    return "\n".join([r"\begin{table}[h]\centering", r"\caption{%s}" % esc(t["caption"]), r"\begin{tabular}{%s}\hline" % cols]
                     + rows + [r"\hline\end{tabular}\end{table}"])


def body_tex(P, zh):
    out = []
    for i, (title, subs, paras) in enumerate(P["sections"]):
        out.append(r"\section{%s}" % esc(title))
        for p in paras:
            out.append(esc(p) + "\n")
            if ("表 1" in p or "Table 1" in p):
                out.append(table_tex(P["table"], zh))
        for st, sp in (subs or []):
            out.append(r"\subsection{%s}" % esc(st))
            for p in sp:
                out.append(esc(p) + "\n")
                if "Table 1" in p:
                    out.append(table_tex(P["table"], zh))
    return out


def zh_tex():
    refs = [r"\begin{thebibliography}{9}"] + [r"\bibitem{r%d} %s" % (i, esc(r)) for i, r in enumerate(ZH["refs"])] + [r"\end{thebibliography}"]
    return "\n".join([r"\documentclass[twocolumn,10pt]{ctexart}", r"\usepackage[a4paper,margin=2cm]{geometry}",
                      r"\title{%s}" % ZH["title"], r"\author{测试作者\\某某大学化学学院}", r"\date{}", r"\begin{document}",
                      r"\twocolumn[\maketitle\begin{center}\begin{minipage}{0.86\textwidth}",
                      r"\textbf{摘要：}" + esc(ZH["abstract"]), r"\end{minipage}\end{center}\vspace{1em}]"]
                     + body_tex(ZH, True) + refs + [r"\end{document}"])


def en_tex():
    refs = [r"\begin{thebibliography}{9}"] + [r"\bibitem{r%d} %s" % (i, esc(r)) for i, r in enumerate(EN["refs"])] + [r"\end{thebibliography}"]
    app = [r"\appendix", r"\section{%s}" % EN["appendix"][0]] + [esc(p) + "\n" for p in EN["appendix"][1]]
    return "\n".join([r"\documentclass[twocolumn,10pt]{article}", r"\usepackage[a4paper,margin=2cm]{geometry}",
                      r"\usepackage{fontspec}", r"\title{%s}" % EN["title"], r"\author{Test Author\\Example University}",
                      r"\date{}", r"\begin{document}", r"\maketitle", r"\begin{abstract}", esc(EN["abstract"]), r"\end{abstract}"]
                     + body_tex(EN, False) + refs + app + [r"\end{document}"])


def xelatex(out, name, src):
    with open(os.path.join(out, name + ".tex"), "w", encoding="utf-8") as fh:
        fh.write(src)
    for _ in range(2):
        subprocess.run(["xelatex", "-interaction=nonstopmode", name + ".tex"], cwd=out,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    return os.path.exists(os.path.join(out, name + ".pdf"))


def gt(P, zh):
    must = [t for t, _s, _p in P["sections"]]
    return {"title": P["title"], "must_cover_titles": must,
            "acronyms": ["SPE", "PEO", "EIS"] if zh else ["GNN", "DFT", "ECFP"],
            "limitation_snippet": "高温下的长期稳定性尚未评估" if zh else "may not transfer to proteins",
            "future_snippet": "未来工作将研究" if zh else "Future work will extend",
            "numbers": {"conductivity": "0.12", "retention": "92.3", "samples": "12"} if zh else
                       {"accuracy": "87.4", "baseline": "84.3", "molecules": "12,500", "epochs": "200"},
            "appendix_title": None if zh else P["appendix"][0], "table": P["table"]}


def main(out):
    os.makedirs(out, exist_ok=True)
    for name, src, P, zh in (("zh_spe", zh_tex(), ZH, True), ("en_gnn", en_tex(), EN, False)):
        ok = xelatex(out, name, src)
        json.dump(gt(P, zh), open(os.path.join(out, name + ".gt.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(name, "ok" if ok else "FAILED (xelatex)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out_trans")
