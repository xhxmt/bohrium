#!/usr/bin/env python3
"""Build 3 mock cases for 阅读15 (NOT the official cases).
  python3 make_cases.py CORPUS_DIR(with PMC13666207.xml, PMC13665729.xml) PDF_DIR TASK_MD
sim-a: two-paper JSON corpus shaped like the task's input revision (manifest + index + primary + secondary + publisher XML)
sim-b: same papers, primary as Markdown + secondary JSON with other key names; alias normalisation focus
sim-c: one PDF paper (arXiv:1706.03762), triples with 4 relation types
"""
import json, os, shutil, sys, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jats2json as J

SIM = os.path.dirname(os.path.abspath(__file__))
CORPUS, PDFS, TASK_MD = sys.argv[1], sys.argv[2], sys.argv[3]
OUT = os.path.join(SIM, "cases")
P1 = J.convert(os.path.join(CORPUS, "PMC13666207.xml"))   # ADT, primary
P2 = J.convert(os.path.join(CORPUS, "PMC13665729.xml"))   # NdCl3, secondary


def write(d, name, obj):
    with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
        if isinstance(obj, str):
            fh.write(obj)
        else:
            json.dump(obj, fh, ensure_ascii=False, indent=1)


def case_dir(cid, task, contract, materials):
    d = os.path.join(OUT, cid)
    os.makedirs(d, exist_ok=True)
    write(d, "case.json", {"case_id": cid, "task": task, "materials": materials, "output_contract": contract,
                           "constraints": {"output_dir": "/app/output", "result_file": "/app/output/result.json"}})
    shutil.copy(TASK_MD, os.path.join(d, "task.md"))
    return d


def main():
    os.makedirs(OUT, exist_ok=True)
    man = {"corpus": "perovskite-additives-2026", "doi": P1["doi"], "title": P1["title"], "authors": P1["authors"],
           "papers": [{"source_id": "primary", "doi": P1["doi"], "title": P1["title"], "authors": P1["authors"],
                       "license": P1["license"], "sha256": P1["sha256"], "file": "primary-material.json"},
                      {"source_id": "secondary", "doi": P2["doi"], "title": P2["title"], "authors": P2["authors"],
                       "license": P2["license"], "sha256": P2["sha256"], "file": "secondary-material.json"}]}
    prim = {"source_id": "primary", "doi": P1["doi"], "title": P1["title"], "authors": P1["authors"], "license": P1["license"],
            "paragraphs": P1["paragraphs"]}
    sec = {"meta": {"source_id": "secondary", "doi": P2["doi"], "title": P2["title"], "authors": P2["authors"]},
           "blocks": [{"id": p["paragraph_id"], "heading": p["section"], "content": p["text"]} for p in P2["paragraphs"]]}
    index = {"note": "paragraph index of both papers", "doi": P1["doi"], "title": P1["title"],
             "paragraphs": [{"source_id": "primary", "paragraph_id": p["paragraph_id"], "section": p["section"], "text": p["text"]}
                            for p in P1["paragraphs"]] +
                           [{"source_id": "secondary", "paragraph_id": p["paragraph_id"], "section": p["section"], "text": p["text"]}
                            for p in P2["paragraphs"]]}
    task_a = ("围绕“钙钛矿太阳能电池的添加剂/界面修饰策略”，从提供的两篇论文构建一个知识图谱：实体类型至少包括材料/化合物、方法或工艺、"
              "器件、指标、结果；关系类型包括使用、改善/降低、测量、比较、优于。每个节点与边附 source_id、paragraph_id 与原文短引，"
              "标注证据强度（直接/推测）。给出至少 3 个实际执行的查询（例如：哪些添加剂提升了 PCE、各自数值与条件；两篇共同涉及的材料或表征方法；"
              "稳定性测试条件与结果），并记录跨篇合并依据与不得合并的对象。")
    d = case_dir("sim-a-psc-two-papers", task_a,
                 {"fields": ["case_id", "status", "nodes", "edges", "queries", "alignment", "conflicts", "sources", "uncertainties"],
                  "files": ["kg_nodes.csv", "kg_edges.csv"]},
                 [{"kind": "manifest", "path": "/input/corpus-manifest.json"}, {"kind": "index", "path": "/input/material.json"},
                  {"kind": "paper", "path": "/input/primary-material.json"}, {"kind": "paper", "path": "/input/secondary-material.json"},
                  {"kind": "publisher-xml", "path": "/input/secondary-publisher.xml"}])
    write(d, "corpus-manifest.json", man)
    write(d, "material.json", index)
    write(d, "primary-material.json", prim)
    write(d, "secondary-material.json", sec)
    shutil.copy(os.path.join(CORPUS, "PMC13665729.xml"), os.path.join(d, "secondary-publisher.xml"))
    # sim-b
    md = "# %s\n\ndoi: %s\n\n" % (P1["title"], P1["doi"])
    cur = None
    for p in P1["paragraphs"]:
        if p["section"] != cur:
            md += "## %s\n\n" % p["section"]
            cur = p["section"]
        md += "[%s] %s\n\n" % (p["paragraph_id"], p["text"])
    task_b = ("实体对齐任务：从两篇论文抽取材料、表征方法与性能指标实体，处理别名、缩写、大小写与全称/简称（如 VOC/Voc/open-circuit voltage），"
              "给出合并依据；同名但不是同一对象的（如两篇各自的对照器件、不同组分的钙钛矿薄膜）不得合并并说明原因。"
              "抽取实体间有原文证据的关系，并执行至少 3 个查询（含一个跨篇查询），每条结果附 source_id、paragraph_id 与原文短引。")
    d = case_dir("sim-b-alias-alignment", task_b,
                 {"fields": ["case_id", "status", "entities", "relations", "merge_log", "query_results", "not_reported"]},
                 [{"kind": "paper", "path": "/input/paper_A.md"}, {"kind": "paper", "path": "/input/paper_B.json"}])
    write(d, "paper_A.md", md)
    write(d, "paper_B.json", sec)
    # sim-c
    task_c = ("从给定论文中抽取实体与关系，输出三元组（头实体、关系、尾实体），关系限定为 使用/属于/验证/对比 四类，"
              "每条附原文句子作为证据（页码与段落位置），并给出至少 3 个查询及结果。")
    d = case_dir("sim-c-pdf-triples", task_c,
                 {"fields": ["case_id", "status", "triples", "entities", "queries", "evidence", "uncertainties"]},
                 [{"kind": "pdf", "path": "/input/paper.pdf"}])
    shutil.copy(os.path.join(PDFS, "1706.03762.pdf"), os.path.join(d, "paper.pdf"))
    print("built", sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()
