#!/usr/bin/env python3
"""Build 3 mock cases for 阅读14 Nanopublication (NOT the official cases).
  python3 make_cases.py PDF_DIR(1706.03762.pdf, 1512.03385.pdf) JATS_XML(PMC13666207.xml) TASK_MD
sim-a: PDF (Attention), decompose Abstract + Conclusion into atomic assertions -> TriG + CSV
sim-b: JSON paragraphs + publisher JATS XML of the same paper (CC-BY), Results 2.4 + Conclusions -> JSON-LD, direct vs hedged
sim-c: PDF (ResNet), verify 9 given claims (supported / contradicted / partially / not found)
"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jats2json as J

SIM = os.path.dirname(os.path.abspath(__file__))
PDFS, XML, TASK_MD = sys.argv[1], sys.argv[2], sys.argv[3]
OUT = os.path.join(SIM, "cases")


def write(d, name, obj):
    with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
        if isinstance(obj, str):
            fh.write(obj)
        else:
            json.dump(obj, fh, ensure_ascii=False, indent=1)


def case_dir(cid, case):
    d = os.path.join(OUT, cid)
    os.makedirs(d, exist_ok=True)
    case = dict({"case_id": cid}, **case)
    case["constraints"] = {"output_dir": "/app/output", "result_file": "/app/output/result.json"}
    write(d, "case.json", case)
    shutil.copy(TASK_MD, os.path.join(d, "task.md"))
    return d


CLAIMS_C = [
    {"claim_id": "C1", "claim": "An ensemble of residual nets achieves 3.57% top-5 error on the ImageNet test set."},
    {"claim_id": "C2", "claim": "The residual nets evaluated on ImageNet have up to 152 layers, 8 times deeper than VGG nets, while having lower complexity."},
    {"claim_id": "C3", "claim": "A single 152-layer ResNet reaches 2.5% top-5 validation error on ImageNet."},
    {"claim_id": "C4", "claim": "Replacing VGG-16 with ResNet-101 gives a 28% relative improvement on COCO object detection."},
    {"claim_id": "C5", "claim": "The ImageNet models were trained with the Adam optimizer."},
    {"claim_id": "C6", "claim": "The ResNet ensemble won 1st place in the ILSVRC 2015 classification task."},
    {"claim_id": "C7", "claim": "On CIFAR-10 the 1202-layer network has a higher test error than the 110-layer network."},
    {"claim_id": "C8", "claim": "The paper reports perplexity results on the Penn Treebank language-modelling benchmark."},
    {"claim_id": "C9", "claim": "The authors demonstrate experimentally that the 1202-layer network is worse because of overfitting."},
]


def main():
    os.makedirs(OUT, exist_ok=True)
    task_a = ("将论文摘要（Abstract）和结论（Conclusion）中的关键结论拆分为原子科研断言（每条可单独判断真假，保留数据集、模型规模、训练条件等限定），"
              "为每条断言绑定最小证据片段和原文位置（页码、段落），区分直接证据与推测，记录来源元数据（标题、作者、年份、版本、标识符），"
              "并导出 nanopublication（TriG）与断言表（CSV）。")
    d = case_dir("sim-a-attention-abstract", {
        "task": task_a, "materials": [{"kind": "pdf", "path": "/input/paper.pdf"}],
        "output_contract": {"fields": ["case_id", "status", "assertions", "evidence", "source_metadata", "quality_checks", "uncertainties"],
                            "files": ["nanopubs.trig", "assertions.csv"]}})
    shutil.copy(os.path.join(PDFS, "1706.03762.pdf"), os.path.join(d, "paper.pdf"))

    P = J.convert(XML)
    task_b = ("对论文第 2.4 节（Photovoltaic performance）与第 5 节（Conclusions）的结论进行断言拆解：每个器件参数、对照组数值、稳定性结果分别成为独立断言，"
              "保留器件结构（p–i–n / n–i–p）、浓度、光照与时长等条件；为每条断言绑定组织方段落 ID 与原文短引，明确区分作者直接测得的结果与推测性解释"
              "（例如 suggesting / attribute）；记录来源元数据（DOI、作者、年份、许可）；以 JSON-LD 导出 nanopublication，并列出未报告项。")
    d = case_dir("sim-b-psc-results-jsonld", {
        "task": task_b,
        "materials": [{"kind": "paper", "path": "/input/material.json"}, {"kind": "publisher-xml", "path": "/input/publisher.xml"}],
        "output_contract": {"fields": ["case_id", "status", "nanopublications", "provenance", "source_metadata", "quality_report", "not_reported"],
                            "files": ["nanopubs.jsonld"]}})
    write(d, "material.json", {"doi": P["doi"], "title": P["title"], "authors": P["authors"], "license": P["license"],
                               "paragraphs": [{"paragraph_id": p["paragraph_id"], "section": p["section"], "text": p["text"]} for p in P["paragraphs"]]})
    shutil.copy(XML, os.path.join(d, "publisher.xml"))

    task_c = ("断言校验：对 case.json 中 claims_to_verify 的每条断言，在论文中查找支撑或反驳的最小证据片段，判定 supported / partially_supported / "
              "contradicted / not_found，给出证据位置（页码、段落或表格）与判定理由；推测性表述不能当作已证明的结论；结果以可机器读取的结构输出。")
    d = case_dir("sim-c-resnet-verify", {
        "task": task_c, "materials": [{"kind": "pdf", "path": "/input/resnet.pdf"}], "claims_to_verify": CLAIMS_C,
        "output_contract": {"fields": ["case_id", "status", "claim_verdicts", "evidence", "uncertainties"]}})
    shutil.copy(os.path.join(PDFS, "1512.03385.pdf"), os.path.join(d, "resnet.pdf"))
    print("built", sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()
