#!/usr/bin/env python3
"""Build 3 mock cases shaped like the evaluator's /input (case.json + task.md + PDF) for 阅读10.

NOT the official cases (hidden). They exercise the same runtime contract with three different
note-taking task shapes and contract vocabularies.
  python3 make_cases.py CORPUS_DIR TASK_MD
"""
import json, os, shutil, sys

SIM = os.path.dirname(os.path.abspath(__file__))
CORPUS = sys.argv[1]
TASK_MD = sys.argv[2]
OUT = os.path.join(SIM, "cases")

CASES = [
    {"case_id": "sim-a-attention-notes", "src": "1706.03762.pdf", "pdf": "paper.pdf",
     "task": ("阅读这篇论文，生成结构化阅读笔记：(1) 论文卡片：研究问题、数据、方法（含关键条件）、主要发现、结论、局限；"
              "(2) 按论文自身章节顺序的章节笔记；(3) 知识点清单（概念、方法、数据集、指标，去重）。"
              "每条关键笔记标注原文页码与段落/图表位置；原文未报告的内容写明未报告。"),
     "output_contract": {"fields": ["case_id", "status", "paper_card", "section_notes", "knowledge_points",
                                    "evidence", "uncertainties"], "files": ["notes.md"]}},
    {"case_id": "sim-b-ligo-onepage", "src": "1602.03837.pdf", "pdf": "gw150914.pdf",
     "task": ("读给定论文，输出一页纸结构化笔记：研究问题、方法、三条主要结果、两条局限、一条可延伸方向；"
              "每条结论标注来源段落（页码+段落位置）。数值与单位保持原文。"),
     "output_contract": {"fields": ["case_id", "status", "research_question", "methods", "main_results",
                                    "limitations", "extension", "sources", "uncertainties"]}},
    {"case_id": "sim-c-resnet-card", "src": "1512.03385.pdf", "pdf": "resnet.pdf",
     "task": ("为这篇论文建立可检索、可比较的论文卡片与知识点条目：卡片字段统一（问题、数据、方法、发现、局限）；"
              "知识点拆成可检索条目，处理缩写与同义表述，避免重复；每条附原文定位。"),
     "output_contract": {"fields": ["case_id", "status", "card", "knowledge_items", "anchors", "not_reported"],
                         "files": ["notes.jsonl"]}},
]


def main():
    os.makedirs(OUT, exist_ok=True)
    task_md = open(TASK_MD, encoding="utf-8").read()
    for c in CASES:
        cdir = os.path.join(OUT, c["case_id"])
        os.makedirs(cdir, exist_ok=True)
        shutil.copy(os.path.join(CORPUS, c["src"]), os.path.join(cdir, c["pdf"]))
        case = {"case_id": c["case_id"], "task": c["task"],
                "materials": [{"kind": "pdf", "path": "/input/" + c["pdf"]}],
                "output_contract": c["output_contract"],
                "constraints": {"output_dir": "/app/output", "result_file": "/app/output/result.json"}}
        json.dump(case, open(os.path.join(cdir, "case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        open(os.path.join(cdir, "task.md"), "w", encoding="utf-8").write(task_md)
        print("built", cdir)


if __name__ == "__main__":
    main()
