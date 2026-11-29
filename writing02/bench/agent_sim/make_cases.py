#!/usr/bin/env python3
"""Build the 3 simulation cases for the polishing skill (synthetic texts written for this test).

  python3 make_cases.py TASK_MD
"""
import json
import os
import shutil
import sys

SIM = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(SIM, "..", "..", "scripts"))
OUT = os.path.join(SIM, "cases")

MS_A = """# Abstract

With the rapid development of electric vehicles, solid state electrolyte (SSE) plays an important role in next-generation batteries. However, the existing sulfide electrolytes suffers from poor stability in air. In this work, we report a halide coating that may suppress the hydrolysis of Li6PS5Cl and could extend the shelf life to 72 h at 30% relative humidity. The ionic conductivity remains 2.1 mS/cm after exposure [12], which is associated with a thinner interphase layer (Fig. 3b). These results suggest that surface coating is a promising strategy, but it was not effective for electrolytes with grain sizes below 50 nm.

# Introduction

Solid State Electrolytes (SSE) have attracted a lot of attention in recent years [1-4]. A informations gap exists between laboratory data set and industrial requirement. Most of researches focus on the bulk conductivity, and only few studies has examined moisture stability [5, 6]. Here we make a systematic study on the coating thickness, the results shows that a 5 nm layer is enough.
"""
GLOSS_A = """term,preferred,avoid,note
solid-state electrolyte,solid-state electrolyte (SSE),solid state electrolyte;solid-state-electrolyte,hyphenated adjective; define SSE once
dataset,dataset,data set;data-set,
interphase,interphase,interface layer,
"""
TASK_A = ("Polish the abstract and introduction in manuscript.md for submission to a materials-science journal. Correct grammar and Chinglish, use a formal academic register, "
          "apply glossary.csv and keep terminology consistent across sections (define each abbreviation once), and do not change any claim strength, number, unit, citation or figure reference. "
          "Return the polished text and a sentence-by-sentence change list with the original, the revision, the type of change and the reason.")
CONTRACT_A = {"fields": ["case_id", "status", "polished_text", "change_list", "glossary", "uncertainties"], "files": ["manuscript_polished.md"]}

MS_B = [("heading", "一、立项依据", 1),
        ("para", "近年来，柔性电子器件发展非常快,已经成为国际研究热点^[1,2]^。然而，现有柔性电极在反复弯折后电阻会大幅上升，循环1000次后电阻增加约35%^[3]^。", 0),
        ("para", "我们觉得这个问题主要是由于金属网格的微裂纹导致的，但目前还没有直接证据。本项目对微裂纹的演化进行深入研究，有望把电阻增幅控制在10%以内。", 0),
        ("para", "本项目提出的自修复电极是国际首创，将彻底解决柔性电极的疲劳问题，具有非常重大的意义!", 0)]
TASK_B = ("润色国家自然科学基金申请书“立项依据”部分（draft.docx）：修改口语化、宣传化与绝对化表述，规范中文标点与句式，保持基金申请书应有的论证语气；"
          "所有数据、引用上标与限定语（如“约”“有望”“尚无直接证据”）必须保持原意，不得补充新的事实。输出可继续编辑的 Word 文件和逐句修改清单（原文、改文、修改类型、理由）。")
CONTRACT_B = {"fields": ["case_id", "status", "润色稿", "修改清单", "人工确认项", "不确定项"], "files": ["draft_polished.docx"]}

MS_C = r"""\documentclass{article}
\begin{document}
\section{Results}
We optimise the learning rate with a grid search over $\eta \in \{10^{-4}, 10^{-3}\}$ and the modelling choices follow \cite{smith2021}. As shown in Table~\ref{tab:main}, the proposed regulariser reduce the test error from $8.2\%$ to $7.5\%$ on average over 5 seeds.

The behaviour of the loss is correlated with the gradient noise scale (Fig.~\ref{fig:noise}), which might explain why small batches generalise better. We did not observe this effect when the batch size exceed 4096, so the conclusion only hold for moderate batch sizes.
\end{document}
"""
TASK_C = ("Copy-edit the Results section in results.tex into American English for a NeurIPS submission: fix grammar and agreement errors and unify British spellings "
          "(optimise, modelling, regulariser, behaviour, generalise) to American spelling. LaTeX commands, math, citations and references must remain byte-identical, and the strength "
          "of every claim (might, only, correlated) must be preserved. Provide the edited .tex file and a change record.")
CONTRACT_C = {"fields": ["case_id", "status", "edited_tex", "change_record", "uncertainties"], "files": ["results_polished.tex"]}


def main():
    task_md = sys.argv[1]
    from plib import manuscript as M
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for cid, files, task, contract in (("sim-a-materials-abstract-en", {"manuscript.md": MS_A, "glossary.csv": GLOSS_A}, TASK_A, CONTRACT_A),
                                       ("sim-b-grant-zh-docx", {}, TASK_B, CONTRACT_B),
                                       ("sim-c-latex-american", {"results.tex": MS_C}, TASK_C, CONTRACT_C)):
        d = os.path.join(OUT, cid)
        os.makedirs(d)
        for n, t in files.items():
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        if cid.startswith("sim-b"):
            M.write_min_docx(os.path.join(d, "draft.docx"), MS_B)
        mats = [{"path": "/input/" + n} for n in sorted(os.listdir(d))]
        json.dump({"case_id": cid, "task": task, "materials": mats, "output_contract": contract},
                  open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        shutil.copyfile(task_md, os.path.join(d, "task.md"))
        print(cid, sorted(os.listdir(d)))


if __name__ == "__main__":
    main()
