---
name: intro-related-work-grounded
description: Write the Introduction and Related Work of a paper (background, related work grouped by problem/method, research gap, contributions) grounded in evidence - every statement about a cited work is anchored to a sentence from that work's evidence card (abstract, full text, reading notes), every number about others must occur in the cited evidence, every contribution and number about the paper itself must come from its own materials (method notes, results tables, drafts), and only works from the given library can be cited. Builds evidence cards from BibTeX/RIS/EndNote/CNKI/CSL-JSON or JSON paper lists plus PDFs and notes; flags claims without evidence, numbers not in the source, a gap not derived from cited limitations, paper-by-paper listing, boilerplate background, missing parts; renders citations in GB/T 7714, APA, IEEE or Vancouver; exports the section (Markdown, Word, optional LaTeX + .bib), reference list, sentence-level evidence map, related-work comparison matrix, contribution map and result.json. Use for introduction, related work, literature review sections, research gap and contribution statements.
---

# 引言与相关工作：立得住、分得清、说得实、对得上（intro-related-work-grounded）

材料（相关文献库 + 全文/笔记 + 本文的方法与结果）→ 引言（背景、相关工作、研究空白、贡献）+ 参考文献 + 逐句证据映射 + 相关工作比较矩阵 + 贡献对照。**你负责组织论证和写作**；建证据卡、核对每个关于他人工作的论断和数字、核对贡献与本文结果、格式化引用由脚本完成。

脚本 `/skills/weekly-skill/scripts/introkit.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3。

## 工作流程（目标 8–14 轮）

**第 1 步：读入（只做一次；重新 load 会改变证据编号）**
先完整阅读 `/input/case.json`（任务、约束、受众与格式、`output_contract` 的全部字段和文件）；`/input/task.md` 是面向参赛者的总题面，不是本案例的任务。load 也会打印完整的案例任务和契约字段。
```bash
K="python3 /skills/weekly-skill/scripts/introkit.py"
$K load
```
自动区分**相关文献**（.bib/.ris/.enw/CSL-JSON、文件名含 related/references/papers/文献 的 JSON 或文本、PDF 全文、文件名含 notes/summary/笔记 的阅读笔记）和**本文材料**（方法说明、结果表、草稿等其余文件）。每篇相关文献生成一张**证据卡**：摘要逐句（`key#a1`）、JSON 中的其他字段（如 findings/limitations → `key#fin1`、`key#lim1`）、全文中的方法/结果/局限句（`key#f3`）、笔记（`key#n2`），每句标注类型（method / result / limitation / context）。本文材料逐句编号（`O1#s3`）。只有标题、没有任何证据的文献会被标出。

**第 2 步：看证据**
```bash
$K read --cards                 # 全部证据卡（--cards key1,key2 只看几篇）
$K read --own                   # 本文材料的句子
$K read --find "sliding window" # 在证据中检索
```

**第 3 步：写 `/app/work/intro/intro.md`**（四个部分用标题分开：背景/Introduction、相关工作/Related Work、研究空白/Research Gap、贡献/Contributions；也可分成 intro-1.md、intro-2.md）
- 引用写 `[@key]` 或 `[@k1; @k2]`（LaTeX 稿可写 `\cite{k1,k2}`），**只能引用证据卡中的文献**；build 按目标格式编号或生成著者-年份。
- **每个关于他人工作的论断后面写证据编号** `{{key#a2}}`（可写多个）；你自己的评价或综合判断写 `{{JUDGE}}`。证据编号不会出现在成稿中。
- 关于他人工作的数字必须出现在该文献的证据里；关于本文的数字和贡献写本文证据 `{{O2#s3}}`，数字必须出现在本文材料里。
- 相关工作按**问题、方法路线或技术选择分组**，在同一维度上比较（每组至少两篇，指出取舍和适用条件），不要逐篇罗列摘要；分组写进 plan.json 的 `groups`。
- 研究空白必须由已引工作的**局限**推出：在空白句后引用这些工作并给出类型为 limitation 的证据编号。
- 贡献逐条写，每条对应本文的方法或结果证据，不夸大适用范围（结果只在哪个数据集/条件下成立就写哪个）。
- 背景写具体的研究问题和技术约束，不写"近年来受到广泛关注""具有重要意义"之类的空话。

**第 4 步（建议）：`/app/work/intro/plan.json`**
```json
{"style": "ieee",
 "groups": [{"name": "Fixed sparse patterns", "dimension": "attention pattern", "works": ["beltagy2020longformer", "zaheer2020bigbird"], "basis": "pattern fixed before seeing the input"}],
 "matrix": {"dimensions": ["pattern", "complexity", "limitation"], "rows": {"beltagy2020longformer": {"pattern": "window + global", "complexity": "linear", "limitation": "global tokens per task"}}},
 "not_cited": {"key": "reason"}, "latex": false, "output_name": "introduction", "fields": {"契约字段": "值"}, "uncertainties": ["..."]}
```
`style`：`gbt7714-numeric`、`gbt7714-authoryear`、`apa7`、`ieee`、`vancouver`（任务没说时中文用 GB/T 顺序编码，英文用 IEEE）。

**第 5 步：生成并检查**
```bash
$K build
```
- `CHECK`（必须修）：引用了文献库之外的 key、未知证据编号、**关于他人工作的数字不在其证据中**、**本文的数字不在本文材料中**、没有 intro.md。
- `REVIEW`（逐条处理）：论断没有证据编号、证据编号属于没有被引用的文献、研究空白没有对应已引工作的局限、贡献没有本文证据、相关工作逐篇罗列、没有分组、分组内不足两篇或分组中的文献未在正文引用、空话式背景、缺少某个部分、文献库中有未引用的工作（引用或在 `not_cited` 说明）、参考文献缺必需字段。
- **build 没有 CHECK 就收尾**（最多修 2 轮）；不要阅读脚本源码。

## 输出（`/app/output/`）
`introduction.md` / `.docx`（任务提到 LaTeX 时另有 `.tex` 与 `references.bib`）、`references_<style>.txt`、`evidence_map.jsonl`（每句：所在部分、引用、证据原句与来源、问题）、`related_work_matrix.csv`（文献 × 比较维度 + 用到的证据）、`contribution_map.json`（贡献 → 本文证据）、`quality.json`、`result.json`（全部 output_contract 字段；字段名对不上时用 plan.json 的 `"fields"`）。

## 异常
没有相关文献库：只能写不含引用的背景与贡献，status 为 partial。文献只有题名：可以引用，但不要转述其具体结论，在 uncertainties 中说明。全文无文本层：只用摘要。本文结果缺失：贡献中不写数字，在正文写"[待作者补充：…]"并列入 uncertainties。预算：64 次调用、900 秒、单次 16384 token（含思考）；按部分分文件写，用到约 35 轮还没 build 时先 build 交付 partial。

## 最终回复
3–6 行：status，四个部分与分组，引用文献数与有证据的论断数，研究空白依据，贡献与本文证据，待确认项，输出位置。

更多：`README.md`、`docs/RULES.md`、`examples/`（示意，不是正式案例结果）。
