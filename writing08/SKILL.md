---
name: intro-related-work-grounded
description: Write the Introduction and Related Work of a paper (background, related work grouped by problem/method, research gap, contributions) grounded in evidence - every statement about a cited work is anchored to a sentence from that work's evidence card (abstract, full text, reading notes), every number about others must occur in the cited evidence, every contribution and number about the paper itself must come from its own materials (method notes, results tables, drafts), and only works from the given library can be cited. Builds evidence cards from BibTeX/RIS/EndNote/CNKI/CSL-JSON or JSON paper lists plus PDFs and notes; flags claims without evidence, numbers not in the source, a gap not derived from cited limitations, paper-by-paper listing, boilerplate background, missing parts; renders citations in GB/T 7714, APA, IEEE or Vancouver; exports the section (Markdown, Word, optional LaTeX + .bib), reference list, sentence-level evidence map, related-work comparison matrix, contribution map and result.json. Use for introduction, related work, literature review sections, research gap and contribution statements, and for checking citations and contributions of an existing draft. 中文触发：写引言、整理/改写相关工作、文献综述段落、研究空白、贡献表述、给草稿补引用、核对引用与贡献。
---

# 引言与相关工作：立得住、分得清、说得实、对得上（intro-related-work-grounded）

材料（相关文献库 + 全文/笔记 + 本文的方法与结果）→ 引言（背景、相关工作、研究空白、贡献）+ 参考文献 + 逐句证据映射 + 相关工作比较矩阵 + 贡献对照。**你负责组织论证和写作**；建证据卡、核对每个关于他人工作的论断和数字、核对贡献与本文结果、格式化引用由脚本完成。

脚本 `/skills/weekly-skill/scripts/introkit.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3。

## 工作流程（第 15 轮前完成第一次 build 留下可交付稿；之后用剩余轮次按下方“成稿质量”逐项改，通常 20–35 轮）

**第 1 步：读入（只做一次；重新 load 会改变证据编号）**
先完整阅读 `/input/case.json`（任务、约束、受众与格式、`output_contract` 的全部字段和文件）。`/input/task.md` 通常是面向参赛者的总题面；如果它写的是本案例的具体要求（受众、期刊、字数、语言等），load 会把它并入任务一起打印，照做。load 也会打印契约字段、目标语言和引用格式。
```bash
K="python3 /skills/weekly-skill/scripts/introkit.py"
$K load
```
自动区分**相关文献**（.bib/.ris/.enw/CSL-JSON、文件名含 related/references/papers/文献 的 JSON 或文本、PDF 全文、文件名含 notes/summary/笔记 的阅读笔记）和**本文材料**（方法说明、结果表、草稿等其余文件）。每篇相关文献生成一张**证据卡**：摘要逐句（`key#a1`）、JSON 中的其他字段（如 findings/limitations → `key#fin1`、`key#lim1`）、全文中的方法/结果/局限句（`key#f3`）、笔记（`key#n2`），每句标注类型（method / result / limitation / context）。本文材料逐句编号（`O1#s3`）。只有标题、没有任何证据的文献会被标出。

**第 2 步：看证据**
```bash
$K read --cards                 # 全部证据卡；文献多于 10 篇时按主题分批：--cards key1,key2,key3
$K read --own                   # 本文材料的句子
$K read --find "sliding window" # 在证据中检索
```

**第 3 步：先写 `/app/work/intro/plan.json`（必需，见下方模板）**：定引用格式、相关工作分组与比较维度、比较矩阵、不引用的文献及理由、契约字段映射。先定分组再写正文，矩阵和正文才对得上。

**第 4 步：写 `/app/work/intro/intro.md`**（一个文件；超过 3000 字才分成 intro-1.md、intro-2.md）
- **结构跟着任务走**：写完整引言时用论文里的标题区分四个部分（如 `## 1 研究背景`、`## 2 相关工作`、`## 3 研究空白与本文工作`、`## 4 主要贡献`，英文 `## 1 Introduction` / `## 2 Related Work` / `## 3 Research Gap` / `## 4 Contributions`；顶上可以有一个 `# 引言` 总标题）；任务只要相关工作或只改写草稿时，只写要求的部分，不补其他部分。
- 引用写 `[@key]` 或 `[@k1; @k2]`（LaTeX 稿可写 `\cite{k1,k2}`），**只能引用证据卡中的文献**；build 按目标格式编号或生成著者-年份。同一句里同一篇文献只引一次（放在句末）。
- **每个关于他人工作的论断后面写证据编号** `{{key#a2}}`（可写多个）；你自己的评价或综合判断写 `{{JUDGE}}`。证据编号不会出现在成稿中。完整写法示例：
  `Longformer 以滑动窗口加少量全局 token 实现线性复杂度[@beltagy2020longformer]{{beltagy2020longformer#a2}}，但全局 token 需按任务指定[@beltagy2020longformer]{{beltagy2020longformer#lim1}}。` 这里第二个 `[@…]` 可省略，证据编号不能省略。
- **引用覆盖**：文献库里与本文主题相关的工作都要引用（关键工作、代表性工作、近期进展），`not_cited` 只用于明显与主题无关的文献。**只有题名、没有摘要或笔记的文献**也要引用：放进最接近的分组，用"另见/此外还有"并列引用，只写题名中明确的信息，不转述方法细节、结论或数字，句末写 `{{JUDGE}}`；在 plan.json `uncertainties` 中说明"仅有题名，待作者核对原文"。
- **写成可以直接放进论文的文字**：背景只交代领域脉络、具体问题和技术约束，单篇文献的细节放在相关工作里比较；研究空白从相关工作的局限收束，不要把前文逐句再说一遍；不要写"可以得到三个缺口而不是笼统判断""下面将论证"之类的元话语；适用范围用一句话放在贡献之后，不单独列成一条贡献。
- 关于他人工作的数字必须出现在该文献的证据里；关于本文的数字和贡献写本文证据 `{{O2#s3}}`，数字必须出现在本文材料里。
- 相关工作按**问题、方法路线或技术选择分组**，在同一维度上比较（每组至少两篇，指出取舍和适用条件），不要逐篇罗列摘要；分组写进 plan.json 的 `groups`。
- 研究空白必须由已引工作的**局限**推出：在空白句后引用这些工作并给出类型为 limitation 的证据编号。
- 贡献逐条写，每条对应本文的方法或结果证据，不夸大适用范围（结果只在哪个数据集/条件下成立就写哪个）。
- 背景写具体的研究问题和技术约束，不写"近年来受到广泛关注""具有重要意义"之类的空话。

**成稿质量（评审逐条看，第一次 build 后按此改）**
- **研究背景**（2–3 段）：领域脉络 → 本文要解决的具体问题 → 现有做法受到的技术约束 → 为什么现在值得做；每个事实性论断有引用。
- **相关工作**：每组至少一段——先说组内共同思路，再在**同一组维度**上比较各工作的做法、结论、适用条件和局限（"A 用…，代价是…；B 改为…，但…"），最后一句点出这一组整体留下的问题；分组之后写一段跨组比较。在相关工作末尾单独一行写 `{{MATRIX}}`，build 会用 plan.json 的 `matrix` 生成"表 1 相关工作比较"（带编号引用，包含"本文"一行）放在这里；矩阵每行写 `name`（方法名，如 Longformer）和每个维度的值，值只来自证据卡，没有就留空（表中显示"未报告"）。本文材料里已有"表 1"时，在 `matrix` 中写 `"caption": "**表 A** …"` 换一个编号，避免与本文的表冲突。
- **研究空白**：逐条写（可用"第一……；第二……"），每条说明哪些已引工作共同受限于什么（引用 + limitation 证据编号）、因此什么问题仍未解决、本文用什么方法填补（只用一句话点明，方法细节和数字留给贡献）；不重复相关工作里的原句。
- **贡献**：3–4 条，每条 = 本文做了什么 + 在正文何处可核对（本文材料中的方法章节、图表编号、实验与数据集，如"（表 2）"）+ 对应哪条空白；结果数字写明数据集/条件。贡献不要逐句重复研究空白。
- **篇幅**：任务没有规定时，完整引言一般为中文 1500–2800 字或英文 900–1600 词；材料少时宁短勿编。
- **通读收尾**：背景提出的问题 → 相关工作的局限 → 空白 → 贡献要一环扣一环；删掉跨部分重复的句子和元话语。

**plan.json 模板**
```json
{"style": "ieee",
 "groups": [{"name": "Fixed sparse patterns", "dimension": "attention pattern", "works": ["beltagy2020longformer", "zaheer2020bigbird"], "basis": "pattern fixed before seeing the input"}],
 "matrix": {"dimensions": ["pattern", "complexity", "limitation"], "rows": {"beltagy2020longformer": {"name": "Longformer", "pattern": "window + global", "complexity": "linear", "limitation": "global tokens per task"}, "this work": {"name": "Ours", "pattern": "input-selected blocks", "complexity": "O(n log n) selection"}}},
 "not_cited": {"key": "reason"}, "latex": false, "output_name": "introduction", "fields": {"契约字段": "值"}, "uncertainties": ["..."]}
```
`style`：`gbt7714-numeric`、`gbt7714-authoryear`、`apa7`、`ieee`、`vancouver`（任务没说时中文用 GB/T 顺序编码，英文用 IEEE）。

**第 5 步：生成并检查**（`build` 可以反复运行，每次都会重写全部输出）
```bash
$K build
```
- `CHECK`（必须修）：引用了文献库之外的 key、未知证据编号、**关于他人工作的数字不在其证据中**、**本文的数字不在本文材料中**、没有 intro.md。
- `REVIEW`（逐条处理）：论断没有证据编号、证据编号属于没有被引用的文献、研究空白没有对应已引工作的局限、贡献没有本文证据、相关工作逐篇罗列、没有分组、分组内不足两篇或分组中的文献未在正文引用、空话式背景、缺少某个部分、文献库中有未引用的工作（引用或在 `not_cited` 说明）、参考文献缺必需字段。
- **收尾条件**：没有 CHECK；“成稿质量”各项已逐条对照；能修的 REVIEW 都已修掉（只留真实的材料缺口，如参考文献缺页码）；通读一遍 `/app/output/introduction.md`，删掉跨部分重复和元话语；build 输出没有 `NOT MAPPED` 的契约字段（有就在 plan.json `fields` 里给值；`fields` 只给 NOT MAPPED 的字段，不要用"见某文件"之类的指引覆盖 build 已填好的字段），`introduction.pdf` 和 `_preview-1.png` 已生成。CHECK/REVIEW 一般 1–3 轮修完。
- 不要通读脚本源码；build 报错时只看报错行，用 plan.json 覆盖。

## 输出（`/app/output/`）
`introduction.md` / `.docx` / `.pdf` + `introduction_preview-1.png`（渲染预览；任务提到 LaTeX 时另有 `.tex` 与 `references.bib`）、`verification.md`（逐句核对表、空白与贡献推导）、`references_<style>.txt`、`evidence_map.jsonl`（每句：所在部分、引用、证据原句与来源、问题）、`related_work_matrix.csv`（文献 × 比较维度 + 用到的证据）、`contribution_map.json`（贡献 → 本文证据）、`quality.json`、`result.json`（全部 output_contract 字段；字段名对不上时用 plan.json 的 `"fields"`）。

## 异常
没有相关文献库：只能写不含引用的背景与贡献，build 自动给 partial 并写明文献库为空。文献只有题名：见第 4 步，不转述、不归类，在 uncertainties 中说明。PDF 无文本层且没有摘要：不转述该文献，记为材料缺口。本文结果缺失：贡献中不写数字，在正文写"[待作者补充：…]"并列入 uncertainties。任务要求的期刊格式不在 5 种内置格式中：用最接近的格式并在 uncertainties 中写明。材料之间冲突（如两处数字不同）：不选边，正文写"[待作者确认：…]"并列入 uncertainties。预算：64 次调用、900 秒、单次 16384 token（含思考）；第 15 轮前先 build 一次留下可交付结果，超过 45 轮或 700 秒就停止修改、以当前 build 交付。

## 最终回复
3–6 行：status，四个部分与分组，引用文献数与有证据的论断数，研究空白依据，贡献与本文证据，待确认项，输出位置。

更多：`README.md`、`docs/RULES.md`、`examples/`（示意，不是正式案例结果）。
