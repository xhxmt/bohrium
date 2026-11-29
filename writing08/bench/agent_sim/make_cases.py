#!/usr/bin/env python3
"""Build the 3 simulation cases for the introduction / related-work skill.

  python3 make_cases.py TASK_MD
Library metadata describe real papers; abstracts/findings are short paraphrases written for this test.
The 'own paper' materials are synthetic.
"""
import json
import os
import shutil
import sys

SIM = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(SIM, "cases")

BIB_A = r"""@inproceedings{vaswani2017attention, title={Attention is All you Need}, author={Vaswani, Ashish and Shazeer, Noam and Parmar, Niki and Uszkoreit, Jakob and others}, booktitle={Advances in Neural Information Processing Systems}, volume={30}, pages={5998--6008}, year={2017},
 abstract={The Transformer replaces recurrence and convolution with self-attention and reaches 28.4 BLEU on WMT 2014 English-German. Self-attention compares every pair of positions, so its cost grows quadratically with sequence length.}}
@article{beltagy2020longformer, title={Longformer: The Long-Document Transformer}, author={Beltagy, Iz and Peters, Matthew E. and Cohan, Arman}, journal={arXiv preprint arXiv:2004.05150}, year={2020},
 abstract={Longformer combines sliding-window local attention with a few task-specific global tokens, so attention scales linearly with sequence length. It processes documents of up to 4,096 tokens. Which tokens are global has to be chosen for each task.}}
@inproceedings{zaheer2020bigbird, title={Big Bird: Transformers for Longer Sequences}, author={Zaheer, Manzil and Guruganesh, Guru and Dubey, Kumar Avinava and others}, booktitle={Advances in Neural Information Processing Systems}, volume={33}, pages={17283--17297}, year={2020},
 abstract={BigBird combines random, window and global attention and is a universal approximator of sequence functions. It handles sequences up to 8 times longer than previously possible on similar hardware. The random pattern is fixed in advance and does not adapt to the input.}}
@inproceedings{kitaev2020reformer, title={Reformer: The Efficient Transformer}, author={Kitaev, Nikita and Kaiser, {\L}ukasz and Levskaya, Anselm}, booktitle={International Conference on Learning Representations}, year={2020},
 abstract={Reformer replaces dot-product attention with locality-sensitive hashing, reducing the complexity from quadratic to O(L log L). Hashing introduces approximation error and needs several hashing rounds.}}
@article{wang2020linformer, title={Linformer: Self-Attention with Linear Complexity}, author={Wang, Sinong and Li, Belinda Z. and Khabsa, Madian and Fang, Han and Ma, Hao}, journal={arXiv preprint arXiv:2006.04768}, year={2020},
 abstract={Linformer projects keys and values to a low-rank space and obtains linear complexity. The projection assumes a fixed maximum sequence length.}}
@inproceedings{choromanski2021performer, title={Rethinking Attention with Performers}, author={Choromanski, Krzysztof and Likhosherstov, Valerii and Dohan, David and others}, booktitle={International Conference on Learning Representations}, year={2021}}
"""
OWN_A_METHOD = """# CABS: content-adaptive block-sparse attention (method notes)

CABS splits queries and keys into blocks of 64 tokens and, for every query block, keeps the 8 key blocks with the highest pooled similarity, so the sparsity pattern depends on the input.
Block selection costs O(n log n) and the attention itself O(n sqrt(n)).
CABS needs neither task-specific global tokens nor a fixed maximum sequence length.
We evaluate on arXiv long-document summarisation only; other tasks are future work.
"""
OWN_A_RESULTS = """model,dataset,metric,value
CABS,arXiv summarisation,ROUGE-L,41.3
BigBird,arXiv summarisation,ROUGE-L,40.6
Longformer,arXiv summarisation,ROUGE-L,40.2
CABS,arXiv summarisation,peak memory (GB),15.2
BigBird,arXiv summarisation,peak memory (GB),18.9
CABS,arXiv summarisation,max input length (tokens),16384
"""
TASK_A = ("Write the Introduction of the CABS paper with four parts - background, related work, research gap and contributions - using only the works in related.bib "
          "and the paper's own materials (cabs_method.md, results.csv). Group related work by approach and compare the groups; derive the gap from limitations of the cited works; "
          "every contribution must match the method notes or the results. IEEE citation style.")
CONTRACT_A = {"fields": ["case_id", "status", "introduction", "references", "evidence_map", "contributions", "uncertainties"]}

LIB_B = [
    {"key": "jiang2019", "title": "Surface passivation of perovskite film for efficient solar cells", "authors": ["Jiang, Qi", "Zhao, Yang", "Zhang, Xingwang"], "year": 2019,
     "venue": "Nature Photonics", "volume": "13", "pages": "460-466", "doi": "10.1038/s41566-019-0398-2",
     "findings": "Phenethylammonium iodide (PEAI) on the perovskite surface reduces surface defects. Certified efficiency of 23.32% for planar cells.",
     "limitations": "The passivation layer is thin and its stability under humidity was not tested beyond 500 hours."},
    {"key": "zheng2020", "title": "Managing grains and interfaces via ligand anchoring enables 22.3%-efficiency inverted perovskite solar cells", "authors": ["Zheng, Xiaopeng", "Hou, Yi", "Bao, Chunxiong"], "year": 2020,
     "venue": "Nature Energy", "volume": "5", "pages": "131-140", "doi": "10.1038/s41560-019-0538-4",
     "findings": "Ligand anchoring at grain boundaries and interfaces gives inverted cells with 22.3% efficiency.",
     "limitations": "The molecules are applied in nitrogen; processing in ambient air is not addressed."},
    {"key": "li2021", "title": "Thiol-based passivation of perovskite surfaces", "authors": ["Li, Wei", "Chen, Hong"], "year": 2021, "venue": "Advanced Energy Materials",
     "findings": "Thiol groups bind undercoordinated Pb2+ ions and suppress non-radiative recombination.",
     "limitations": "Only n-i-p devices were studied."},
    {"key": "wang2022", "title": "Ambient-air fabrication of perovskite solar cells", "authors": ["Wang, Lei", "Sun, Mei"], "year": 2022, "venue": "Joule",
     "findings": "Controlled humidity during annealing allows air processing with 21.1% efficiency.",
     "limitations": "Efficiency drops sharply when the relative humidity exceeds 40%."},
]
OWN_B = """# 本文工作要点（作者整理）

- 本文用金刚烷硫醇（ADT）在空气中处理钙钛矿表面，硫醇基团与未配位 Pb2+ 结合。
- 冠军器件效率 23.9%，开路电压 1.165 V；对照器件效率 21.4%。
- 全部制备在环境空气中完成，环境相对湿度 35%–45%。
- 未封装器件在 1000 h 后保持初始效率的 92%；对照器件为 71%。
- 本文只研究了 p-i-n 结构。
"""
TASK_B = ("根据 related_works.json 中的文献和 本文要点.md，撰写论文“引言”（中文）：研究背景、相关工作（按钝化策略或工艺条件分组比较）、研究空白、本文贡献。"
          "只能引用文献库中的文献，关于他人工作的表述和数据要与文献信息一致，空白要由已有工作的局限推出，贡献要与本文结果一致且不夸大适用范围；参考文献采用 GB/T 7714—2015 顺序编码制。")
CONTRACT_B = {"fields": ["case_id", "status", "引言", "参考文献", "证据对照", "研究空白依据", "贡献对照", "不确定项"]}

DRAFT_C = """## Related Work

Vaswani et al. proposed the Transformer, which uses self-attention [@vaswani2017attention]. Beltagy et al. proposed Longformer [@beltagy2020longformer]. Zaheer et al. proposed BigBird, which handles sequences 16 times longer [@zaheer2020bigbird]. Kitaev et al. proposed Reformer, which projects keys to a low-rank space [@kitaev2020reformer]. Wang et al. proposed Linformer [@wang2020linformer]. Smith et al. showed that sparse attention always outperforms dense attention [@smith2021sparse].
"""
TASK_C = ("Rewrite the Related Work draft (related_work_draft.md) for the CABS paper: organise it by approach (fixed sparse patterns vs. approximate attention) and compare the approaches "
          "on a shared dimension instead of listing papers one by one; correct any statement that does not match the cited paper; remove citations that are not in related.bib; "
          "end with the gap that CABS addresses (cabs_method.md). Keep IEEE style and report what you changed and why.")
CONTRACT_C = {"fields": ["case_id", "status", "related_work", "references", "corrections", "evidence_map", "uncertainties"]}


def main():
    task_md = sys.argv[1]
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for cid, files, task, contract in (
            ("sim-a-intro-longdoc-en", {"related.bib": BIB_A, "cabs_method.md": OWN_A_METHOD, "results.csv": OWN_A_RESULTS}, TASK_A, CONTRACT_A),
            ("sim-b-intro-perovskite-zh", {"related_works.json": json.dumps(LIB_B, ensure_ascii=False, indent=1), "本文要点.md": OWN_B}, TASK_B, CONTRACT_B),
            ("sim-c-related-work-revise", {"related.bib": BIB_A, "cabs_method.md": OWN_A_METHOD, "related_work_draft.md": DRAFT_C}, TASK_C, CONTRACT_C)):
        d = os.path.join(OUT, cid)
        os.makedirs(d)
        for n, t in files.items():
            open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        json.dump({"case_id": cid, "task": task, "materials": [{"path": "/input/" + n} for n in sorted(files)], "output_contract": contract},
                  open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        shutil.copyfile(task_md, os.path.join(d, "task.md"))
        print(cid, sorted(files))


if __name__ == "__main__":
    main()
