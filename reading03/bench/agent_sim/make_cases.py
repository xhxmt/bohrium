#!/usr/bin/env python3
"""Build 3 mock cases shaped like the evaluator's /input for 阅读03 (NOT the official cases).
  python3 make_cases.py CORPUS_DIR ZH_PDF TASK_MD
"""
import json, os, shutil, sys

SIM = os.path.dirname(os.path.abspath(__file__))
CORPUS, ZH_PDF, TASK_MD = sys.argv[1], sys.argv[2], sys.argv[3]
OUT = os.path.join(SIM, "cases")
CASES = [
    {"case_id": "sim-a-attention-en2zh", "src": os.path.join(CORPUS, "1706.03762.pdf"), "pdf": "paper.pdf",
     "task": ("将论文的摘要与第 1–3 节（含图表题注）译成中文，输出段落级双语对照，每段可指回原文段落；"
              "术语按术语表统一（self-attention=自注意力，multi-head attention=多头注意力，encoder=编码器，decoder=解码器），"
              "数字、单位、公式编号与文献引用标记保持原样；译不准之处明确标注。"),
     "output_contract": {"fields": ["case_id", "status", "bilingual_paragraphs", "glossary", "translation_notes",
                                    "qa_checks", "uncertainties"], "files": ["bilingual.md"]}},
    {"case_id": "sim-b-spe-zh2en", "src": ZH_PDF, "pdf": "spe_paper.pdf",
     "task": ("把这篇中文论文全文（不含参考文献）译成英文学术英语，保持段落与原文一一对应，图表题注与表头一并翻译；"
              "数值与单位原样保留，给出术语表与需要人工确认的清单。"),
     "output_contract": {"fields": ["case_id", "status", "translated_title", "translated_abstract", "aligned_segments",
                                    "terminology", "verification", "untranslated"]}},
    {"case_id": "sim-c-resnet-long", "src": os.path.join(CORPUS, "1512.03385.pdf"), "pdf": "resnet.pdf",
     "task": ("长文分段翻译：把论文的摘要和第 1–3 节完整译成中文（跨栏、跨页段落不得漏译或重复），"
              "保留段号对应关系；输出中文译文全文与双语对照，并列出术语表。"),
     "output_contract": {"fields": ["case_id", "status", "translation_zh", "bilingual", "glossary", "notes"],
                         "files": ["translation_zh.md"]}},
]


def main():
    os.makedirs(OUT, exist_ok=True)
    task_md = open(TASK_MD, encoding="utf-8").read()
    for c in CASES:
        d = os.path.join(OUT, c["case_id"])
        os.makedirs(d, exist_ok=True)
        shutil.copy(c["src"], os.path.join(d, c["pdf"]))
        json.dump({"case_id": c["case_id"], "task": c["task"], "materials": [{"kind": "pdf", "path": "/input/" + c["pdf"]}],
                   "output_contract": c["output_contract"],
                   "constraints": {"output_dir": "/app/output", "result_file": "/app/output/result.json"}},
                  open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        open(os.path.join(d, "task.md"), "w", encoding="utf-8").write(task_md)
        print("built", d)


if __name__ == "__main__":
    main()
