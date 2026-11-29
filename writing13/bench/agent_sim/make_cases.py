#!/usr/bin/env python3
"""Build the 3 simulation cases for the LaTeX skill (synthetic projects written for this test).

  python3 make_cases.py TASK_MD
"""
import json
import os
import shutil
import sys

SIM = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(SIM, "cases")

A = {
"paper.tex": r"""\documentclass[11pt]{article}
\usepackage{amsmth}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{hyperef}
\title{Sparse Attention for Long Documents}
\author{A. Author}
\begin{document}
\maketitle
\input{sec/intro}
\input{sec/results}
\bibliographystyle{plain}
\bibliography{references}
\end{document}
""",
"sec/intro.tex": r"""\section{Introduction}
\label{sec:intro}
Transformers scale quadratically with sequence length \cite{vaswani2017}. Sparse patterns reduce the cost to $O(n \sqrt{n})$ \cite{child2019}.
We call the layer \texbf{block-sparse attention} and analyse it in Section~\ref{sec:results}.
""",
"sec/results.tex": r"""\section{Results}
\label{sec:results}
Table~\ref{tab:main} compares the models; our model reaches 41.3 ROUGE-L with 2× less memory.
\begin{table}[h]
\centering
\label{tab:main}
\caption{ROUGE-L and memory on arXiv summarisation.}
\begin{tabular}{lcc}
\toprule
Model & ROUGE-L & Memory (GB) \\
\midrule
Dense & 40.9 & 31.5 & 12 \\
Ours & 41.3 & 15.2 \\
\bottomrule
\end{tabular}
\end{table}
The memory curve is shown in Figure~\ref{fig:memory} \cite{zaheer2020}.
""",
"references.bib": r"""@inproceedings{vaswani2017, title={Attention is All you Need}, author={Vaswani, Ashish and others}, booktitle={NeurIPS}, year={2017}}
@article{child2019, title={Generating Long Sequences with Sparse Transformers}, author={Child, Rewon and Gray, Scott and Radford, Alec and Sutskever, Ilya}, journal={arXiv preprint arXiv:1904.10509}, year={2019}}
""",
}
TASK_A = ("The project paper.tex does not compile. Make it compile with pdflatex + BibTeX with no errors and no undefined references or citations, fix the "
          "table and cross-references, and keep the scientific content (text, numbers, equations) unchanged; anything that cannot be fixed from the given "
          "files (e.g. a missing figure or bibliography entry) must be reported, not invented. Deliver the fixed sources, the PDF, the build log and a list of fixes.")
CONTRACT_A = {"fields": ["case_id", "status", "fixed_sources", "pdf", "build_log", "fixes", "uncertainties"], "files": ["paper.pdf"]}

B = {
"thesis.cls": r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{thesis}[2026/09/01 v1.2 Example university thesis template]
\LoadClass[12pt,a4paper]{ctexrep}
\RequirePackage{geometry}
\geometry{margin=2.5cm}
\newcommand\supervisor[1]{\def\@supervisor{#1}}
\newcommand\school[1]{\def\@school{#1}}
\newcommand\keywords[1]{\def\@keywords{#1}}
\def\@supervisor{\ClassError{thesis}{\string\supervisor\space is required}{}}
\def\@school{\ClassError{thesis}{\string\school\space is required}{}}
\renewcommand\maketitle{\begin{titlepage}\centering{\Large\@title\par}\vspace{1cm}\@author\par 导师：\@supervisor\par \@school\par\end{titlepage}}
\newenvironment{cnabstract}{\chapter*{摘\quad 要}}{\par\noindent\textbf{关键词：}\@keywords}
\endinput
""",
"draft.tex": r"""\documentclass{article}
\usepackage[UTF8]{ctex}
\usepackage{amsmath}
\title{基于稀疏注意力的长文档摘要研究}
\author{张三}
\begin{document}
\maketitle
\begin{abstract}
本文研究长文档摘要中的稀疏注意力机制，在 arXiv 数据集上 ROUGE-L 达到 41.3，显存占用降低约一半。
\end{abstract}
\section{引言}
Transformer 的计算量随序列长度平方增长\cite{vaswani2017}。
\section{方法}
块稀疏注意力的复杂度为
\begin{equation}
  C = O(n\sqrt{n}).
  \label{eq:cost}
\end{equation}
式~\eqref{eq:cost} 表明其在长序列上更高效\cite{child2019}。
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
""",
"refs.bib": r"""@inproceedings{vaswani2017, title={Attention is All you Need}, author={Vaswani, Ashish and others}, booktitle={NeurIPS}, year={2017}}
@article{child2019, title={Generating Long Sequences with Sparse Transformers}, author={Child, Rewon and others}, journal={arXiv preprint arXiv:1904.10509}, year={2019}}
""",
"template_requirements.md": """# 学位论文模板要求（thesis.cls v1.2）
- 使用 `\\documentclass{thesis}`（基于 ctexrep，需 XeLaTeX 编译）。
- 必填：`\\title`、`\\author`、`\\supervisor`（导师：李四 教授）、`\\school`（计算机学院）。
- 中文摘要放在 `cnabstract` 环境中，并给出 `\\keywords{稀疏注意力；长文档摘要；Transformer}`。
- 各章使用 `\\chapter`；参考文献用 biblatex（`style=gb7714-2015` 若可用，否则 `style=numeric`），backend=biber。
""",
}
TASK_B = ("把论文草稿 draft.tex 迁移到学校模板 thesis.cls（要求见 template_requirements.md）：使用模板文档类、补齐必填项、摘要与关键词放入模板环境、"
          "章节层级改为 \\chapter，参考文献改用 biblatex + biber；用 XeLaTeX 编译通过且无未定义引用。正文内容、公式与编号、引用不得改变。交付源码、PDF 与编译记录。")
CONTRACT_B = {"fields": ["case_id", "status", "源码", "PDF", "编译记录", "修改说明", "不确定项"], "files": ["main.pdf"]}

C = {
"main.tex": r"""\documentclass{article}
\usepackage{amsmath}
\usepackage{booktabs}
\usepackage{graphicx}
\begin{document}
\section{Model}
The loss combines two terms:
\begin{eqnarray}
\mathcal{L} &=& \mathcal{L}_{\mathrm{task}} + \lambda \mathcal{L}_{\mathrm{reg}} \label{eq:loss} \\
\mathcal{L}_{\mathrm{reg}} &=& \sum_{i=1}^{N} \|w_i\|_2^2 \label{eq:reg}
\end{eqnarray}
The gradient is
$$ \nabla \mathcal{L} = \nabla \mathcal{L}_{\mathrm{task}} + 2\lambda w . $$
As (\ref{eq:loss}) shows, $\lambda$ trades off the two terms; we set $\lambda = 0.01$.
\section{Results}
\label{eq:loss}
\begin{table}[htbp]
\centering
\caption{Results on the five benchmarks (accuracy, \%).}
\label{tab:res}
\resizebox{\textwidth}{!}{%
\begin{tabular}{lccccccccc}
\toprule
Method & CIFAR-10 accuracy & CIFAR-100 accuracy & SVHN accuracy & STL-10 accuracy & Tiny-ImageNet accuracy & Params (M) & FLOPs (G) & Train time (h) & Memory (GB) \\
\midrule
Baseline & 94.1 & 75.3 & 96.0 & 81.2 & 58.4 & 11.2 & 1.8 & 6.5 & 9.8 \\
Ours & 95.0 & 77.1 & 96.4 & 83.0 & 60.2 & 11.4 & 1.9 & 6.9 & 10.1 \\
\bottomrule
\end{tabular}}
\end{table}
Table~\ref{tab:res} shows consistent gains.
\end{document}
""",
}
TASK_C = ("Clean up main.tex for camera-ready: replace eqnarray with amsmath alignment, replace $$...$$ with proper display math, refer to equations with \\eqref, "
          "fix the duplicate label, and make the wide results table fit the text width WITHOUT scaling it (no \\resizebox/\\scalebox) and without overfull boxes, "
          "keeping every value and both equation numbers. It must compile with pdflatex without warnings about undefined or multiply defined labels.")
CONTRACT_C = {"fields": ["case_id", "status", "tex_source", "pdf", "compile_record", "changes", "uncertainties"], "files": ["main.pdf"]}


def main():
    task_md = sys.argv[1]
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for cid, files, task, contract in (("sim-a-fix-compile", A, TASK_A, CONTRACT_A), ("sim-b-thesis-template-zh", B, TASK_B, CONTRACT_B),
                                       ("sim-c-math-table", C, TASK_C, CONTRACT_C)):
        d = os.path.join(OUT, cid)
        for n, t in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        json.dump({"case_id": cid, "task": task, "materials": [{"path": "/input/" + n} for n in sorted(files)], "output_contract": contract},
                  open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        shutil.copyfile(task_md, os.path.join(d, "task.md"))
        print(cid, sorted(files))


if __name__ == "__main__":
    main()
