---
name: paper-structured-notes
description: Turn a scientific paper PDF (English or Chinese, two-column, scanned) into section-aligned, field-structured, anchored reading notes - a paper card (research question, data, methods with conditions, key findings with numbers, conclusion, limitations, future work), one note per section in the paper's own order, and deduplicated knowledge points (terms, methods, datasets, metrics, variables) - where every note item points back to page + block (+ verbatim quote) and every number is checked against its source. Outputs notes.md / notes.jsonl / knowledge.csv and a result.json that keeps every output_contract field. Use for any task that asks to summarise, take notes on, build a paper card / outline / knowledge list from, or structure a research paper with evidence.
---

# 论文结构化笔记（paper-structured-notes）

把一篇论文变成**与原文章节对齐、字段齐全、每条可回到原文**的笔记：论文卡片 + 逐节笔记 + 知识点。版面解析（阅读顺序、章节树、表格、公式、OCR）由脚本完成；你负责读懂并写笔记；锚点定位、逐字引文、数值核对、章节覆盖、去重和契约字段映射由脚本完成并报告问题。

脚本目录 `/skills/weekly-skill/scripts/`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录）。只需 python3；有 PyMuPDF / pdfplumber / poppler / tesseract 时自动使用。

## 工作流程（目标 8–15 轮：解析 1 轮、通读 2–4 轮、写笔记 1–2 轮、build 加修正 1–3 轮；不要整篇 cat，不要自己重新解析 PDF）

**第 1 步：解析并写草稿（必须先做）**
```bash
python3 /skills/weekly-skill/scripts/run_case.py
```
打印任务原文、output_contract（另存 `/app/work/contract.json`）、解析摘要，并立即写出草稿 `/app/output/result.json`（status=partial）。题目限定页码时加 `--pages 3-7`；扫描件自动 OCR。多份材料会全部解析。

**第 2 步：按原文章节顺序通读**
```bash
python3 /skills/weekly-skill/scripts/notes.py brief            # 第 1 部分；按提示继续 --part 2、--part 3
```
输出包括：章节树（`*` 表示必须有章节笔记），每个段落的块 id 和全文（论文过长时只给关键句，用 `--section sec-7` 看某节全文），表/图/公式清单，各卡片字段的候选证据，以及缩写定义。**所有部分都要读完**再写笔记。需要表格数值时运行 `python3 /skills/weekly-skill/scripts/query.py table 2`，可以和其他命令用 `;` 合并成一次调用。多份 PDF 时用 `--doc 文件名` 逐份读。

**第 3 步：写 `/app/work/notes.json`**（结构见下；内容多时分两个文件写：`notes.json` 放 summary+card+knowledge，`notes-2.json` 放 sections；build 会自动合并）

**第 4 步：校验、渲染、收尾**
```bash
python3 /skills/weekly-skill/scripts/notes.py build
```
build 会解析每个锚点（页码、bbox、所属章节），核验你给的引文，没给引文时从所引块里逐字选一句；然后检查笔记中的每个数值是否出现在所引原文、`*` 章节是否都有笔记、卡片字段是否齐全、知识点是否重复。最后写出 `/app/output/notes/`（`notes.md`、`notes.json`、`notes.jsonl`、`knowledge.csv`，根目录另存 `notes.md`），把笔记映射到契约字段（写入 `/app/work/answers.json`），并运行 `finalize.py` 生成 `/app/output/result.json`。
- 输出 `CHECK:` 时，只修改 notes.json 中对应的条目（可以用一小段 python 改 JSON），再运行一次 build。最多修 2 轮；改不了的写进 `uncertainties`。`FIXED:` 是脚本已经自动修好的，不用处理。
- 出现 `NOT MAPPED` 的契约字段，在 notes.json 的 `"fields": {"字段名": 值}` 里按契约要求的结构给出。
- **build 没有 CHECK 就收尾**：直接给出最终回复。不要再渲染 PDF/PNG、另写 README 或验证报告，也不要手改 result.json/answers.json（它们由 build 和 finalize 生成，手改会在下次 build 时被覆盖）。如果想抽查，读一次 `/app/output/notes/notes.md` 就够了。
- **不要阅读脚本源码**（notes.py、caseio.py 等）：需要的规则都在本文件里，CHECK 行也会写明该怎么改。

**契约字段如何填写**：build 按字段名自动映射，英文词和中文词都能识别。`*card*`/卡片 → 整张卡片；`*section*`/章节 → 章节笔记；`knowledge`/`key_points`/`concept`/`term`/知识点/术语 → 知识点；`research_question`/问题/目的、`data`/`dataset`/材料、`method`、`finding`/`result`/结果、`conclusion`、`limitation`/局限、`future`/`extension`/延伸/展望 → 卡片中的同名字段（是列表）；`summary`/总结 → 一句话概括；`evidence`/`sources`/`anchors`/来源 → 全部锚点（去重，含页码、bbox、引文）；`notes`/笔记 → 完整笔记；`not_reported`/`uncertainties` → 对应列表。契约规定了条目数量时（例如"三条主要结果、两条局限"），对应卡片字段就**正好写这么多条**。

## notes.json 结构
```json
{
 "status": "success | partial | cannot_determine | failed",
 "status_reason": "一句话",
 "summary": {"text": "一句话概括：问题→方法→最关键结果（含数值与条件）", "anchors": ["p1-b8"]},
 "card": {
  "research_question": {"text": "...", "anchors": ["p2-b4"]},
  "contributions": [{"text": "...", "anchors": ["p2-b5"]}],
  "data":          [{"text": "数据/材料/样本：来源、规模、划分（数值照原文）", "anchors": ["p7-b6"]}],
  "methods":       [{"text": "方法 + 让结论成立的关键条件/参数", "anchors": [{"block": "p3-b3", "quote": "stack of N = 6 identical layers"}]}],
  "key_findings":  [{"text": "结果：数值、对比对象、条件", "anchors": ["table-2", "p8-b5"]}],
  "conclusion":    {"text": "...", "anchors": ["p10-b5"]},
  "limitations":   [{"text": "...", "source": "author | inferred", "anchors": ["p7-b0"]}],
  "future_work":   [{"text": "...", "anchors": ["p10-b7"]}]
 },
 "sections": [
  {"section": "sec-2", "purpose": "本节在全文论证中的作用", "points": [
     {"text": "一条要点 = 一个可核对的论断", "anchors": [{"block": "p2-b2", "quote": "precludes parallelization"}]}],
   "link_to_next": "与下一节的承接（可选）"}
 ],
 "knowledge": [
  {"term": "Scaled Dot-Product Attention", "type": "method", "definition": "按论文给出的定义", "aliases": ["缩放点积注意力"], "anchors": ["p4-b4"]}
 ],
 "not_reported": ["原文未报告的项（如：未报告随机种子）"],
 "uncertainties": ["无法确认之处及原因"],
 "fields": {"<build 报 NOT MAPPED 的契约字段>": "按契约结构给值"}
}
```
- **anchors**：用 brief 里的块 id（`p3-b12`），也可以用对象 id（`table-2`、`figure-1`、`eq-3`）。笔记语言与原文不同时，给一个 3–12 个词的逐字 `quote` 关键短语（从 brief 里复制），build 会把它扩展成整句并核验；不给 quote 时，build 自动选句。
- **sections**：每个 `*` 章节都要有一项，顺序与原文一致；重要的子节（如 3.2、5.1）可以单独成项。每项 2–5 条要点，写本节的目的、做法、结果和结论，不要写成通篇摘要。`section` 用 brief 中的 id（`sec-4`）。
- **card**：`research_question`、`data`、`methods`、`key_findings`、`conclusion`、`limitations` 必填。原文确实没有的字段写 `{"text": "not reported", "why": "全文未提及…"}`，不要编造。局限要注明来源：`author` 表示作者自述，`inferred` 表示你根据原文推断（推断项也要给锚点）。
- **knowledge**：8–20 条，覆盖论文中的核心概念、方法、数据集、指标、变量和材料。同一概念只写一条，同义词和缩写放进 `aliases`；定义取自原文。
- 数值、单位、符号与原文完全一致（例如 `4.5 million` 不要改写成"450 万"；需要时写成"4.5 million（约 450 万）"）。build 会把条目文字里的每个数（个位整数和"Table 3""(2)"这类编号除外）与该条锚点的原文逐个核对；数值来自表格时，锚点里要包含表格 id（`table-2`）。

## 规则
- **完成的是本案例的任务**：以 `case.json` 的任务说明和 output_contract 为准。任务要求特定形式（例如"一页纸笔记""三条主要结果、两条局限"、对比表、汇报提纲、指定字段名）时，按要求的数量和结构写，放进 card/sections 或 `fields`。`task.md` 中给 Skill 作者看的说明（编写 SKILL.md、提交到 /app/submission）不是本次任务：不要创建或修改 Skill 文件。
- **只写原文中有的内容**。无法判断的写 `uncertainties`，原文没有的写 `not_reported`，材料之间冲突时两边都引用并写 `conflicts`。笔记中不要出现原文没有的数值。
- 笔记语言：任务是中文就写中文，术语首次出现时附原文（如"自注意力（self-attention）"）。
- 多篇论文时用 `{"papers": [{"file": "a.pdf", "summary": …, "card": …, "sections": …, "knowledge": …}, …], "fields": {…对比/汇总…}}`，锚点会在对应文件里解析。
- 扫描件或低置信度 OCR：brief 和 `/app/output/parsed/parse_report.md` 会标出 OCR 页和置信度。锚点照常使用，在 `uncertainties` 中写明"OCR 文本，未与图像逐字核对"。局部复核用 `query.py ocr PAGE --bbox x0,y0,x1,y1`，不要直接调用 tesseract（会多线程卡住）。
- 异常：加密或损坏的 PDF 会在 run_case 中显示 FAILED，此时 status=`failed`，写明需要人工提供可读文件。无文字层且没有 OCR 时，status=`partial`，列出需要 OCR 的页。脚本崩溃时用 `parse_pdf.py PDF --out /app/output/parsed --backend poppler` 重试。
- 预算：64 次调用、900 秒、单次回复 16384 token。不要在一次回复里写超长 JSON，拆成 `notes.json` + `notes-2.json` 两次写。用到约 30 轮还没 build 时，立即写出已有笔记并 build，partial 也比没有好。

## 交付前自检
build 输出中 `CHECK` 为 0，或者剩余项已写入 uncertainties；`/app/output/result.json` 的 status 与实际完成度一致（全部完成才写 success）；契约要求的文件都在 `/app/output/` 下。

## 最终回复
用 3–6 行说明：status，输出位置（`/app/output/result.json`、`/app/output/notes/notes.md`），覆盖了多少章节、锚点和数值核验结果，以及主要的不确定项。

更多说明见 `README.md`、`docs/NOTES_SCHEMA.md`；示例见 `examples/`（示意，不是正式案例的结果）。
