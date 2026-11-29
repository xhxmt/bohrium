---
name: nanopub-claim-evidence
description: Turn research papers (PDF, JSON of any paragraph-list shape, JATS XML, Markdown) into nanopublications - atomic, independently true/false scientific assertions (subject-predicate-object + value/unit + conditions) each bound to a minimal verbatim evidence span with exact location (source, paragraph/block id, sentence number, character offsets, PDF page, table row), evidence type (direct/indirect/hypothesis/cited/negative), reproducible confidence basis and source metadata (DOI/arXiv id+version, authors, year, licence, file hash - only values found in the material); quality checks for compound claims, missing/unsupported numbers, hedging, citation, polarity, subject confusion and duplicates; exports TriG, N-Quads, JSON-LD (Head/assertion/provenance/pubinfo graphs, W3C Web Annotation selectors), JSONL, CSV and a result.json that keeps every output_contract field. Also verifies given claims against a paper (supported / contradicted / not_found). Use for nanopublication, claim/assertion extraction, claim decomposition, evidence binding, claim verification or provenance export tasks.
---

# 断言 + 证据 + 来源 → Nanopublication（nanopub-claim-evidence）

把论文段落拆成**一条条可独立判断真假的科研断言**，每条绑定**最小充分的原文证据**和**可回查的位置与来源**，导出下游程序可直接解析的结构。你负责阅读、拆分和判断；读入材料、元数据、证据定位与核验、质量检查、RDF 序列化和契约字段映射由脚本完成。

脚本 `/skills/weekly-skill/scripts/nanopub.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3。

## 工作流程（目标 10–20 轮：load 1，读一部分写一个断言文件（3–8 轮），build 加修正 1–3）

**第 1 步：读入（必须先做）**
```bash
N="python3 /skills/weekly-skill/scripts/nanopub.py"
$N load
```
自动发现 `/input` 下全部材料（PDF/JSON/XML/MD/TXT），同一篇论文的多种格式归为一个来源（`source_id`，材料自带的优先，否则 S1、S2…）。输出：
- 每个来源的**元数据及其出处**（DOI、arXiv 号与版本、年份、作者、许可证、文件哈希）；材料里没有的写在 `NOT IN MATERIAL`，**不要补写或猜测**。
- 段落 ID 样式（PDF 为 `p<页>-b<块>`，表格行为 `table-N.rK`；JSON/XML 用组织方的段落 ID）。
- **候选断言句**（`段落ID#s句号`，`[H]`=推测措辞，`[C]`=转述他人）。同时写出草稿 `/app/output/result.json`。

**第 2–3 步：边读边写（单次回复上限 16384 token 含思考，不要读完全文再一次性构思）**
```bash
$N read --source S1                      # 第 1 部分（约 12k 字符），带段落 ID，<claims: s2,s5> 标出候选句
$N read --paragraph p1-b7,p10-b6         # 只读任务点名的段落，逐句编号 {s1}{s2}…（* = 候选句）
$N read --section Results                # 只读某一章节；--part 2 继续
```
每读完一部分，立即写 `/app/work/np/claims-<source>-<n>.json`（每个文件 ≤ 15 条），再读下一部分。可以在同一轮里先写文件再 read。

紧凑写法（完整键名也可以：statement/subject/predicate/object/value/unit/conditions/evidence_type/evidence…）：
```json
{"assertions": [
 {"id": "A1", "st": "The Transformer (big) achieves 28.4 BLEU on WMT 2014 English-to-German newstest2014.",
  "s": "Transformer (big)", "p": "has_value", "o": "BLEU", "v": "28.4", "u": "BLEU",
  "c": ["WMT 2014 English-to-German", "newstest2014"], "k": "result", "et": "direct", "g": "G1",
  "e": ["S1/p8-b5|establishing a new state-of-the-art BLEU score of 28.4"]},
 {"id": "A2", "st": "Transformer (big) outperforms the best previously reported models, including ensembles, on WMT 2014 En-De by more than 2.0 BLEU.",
  "s": "Transformer (big)", "p": "outperforms", "o": "best previously reported models incl. ensembles", "v": "> 2.0 BLEU",
  "c": ["WMT 2014 English-to-German"], "k": "comparison", "g": "G1",
  "e": ["S1/p8-b5|outperforms the best previously reported models (including ensembles) by more than 2.0 BLEU"]}
]}
```
证据写成字符串 `"S1/<段落ID>|<逐字短语>"`；只写 `"S1/<段落ID>"` 时脚本按断言的数值和名称选出最小句子。

**第 4 步：校验并导出**
```bash
$N build
```
输出统计和 `CHECK` / `REVIEW` / `FIXED` / `UNCOVERED` 各行，写出 `/app/output/nanopub/`：`nanopubs.trig`、`nanopubs.nq`、`nanopubs.jsonld`（每条断言一个 nanopublication：Head / assertion / provenance / pubinfo 四个图）、`assertions.jsonl`、`assertions.csv`、`quality.json`、`report.md`，再写出含全部契约字段的 `/app/output/result.json`，并复制契约要求的文件。
- 有 `CHECK` 就改对应的 claims 文件（或用一小段 python 改 JSON），再 build 一次；最多修 2 轮，改不了的写进 `uncertainties`。`REVIEW` 逐条看一下，确认无误可以保留。
- 显示 `NOT MAPPED` 或"contract field(s) empty"时，在 `/app/work/np/status.json` 写 `{"fields": {"字段名": 值}}` 再 build；status.json 也可以写 `status`、`status_reason`。
- **build 没有 CHECK 就收尾**，直接给最终回复。**不要阅读脚本源码**，规则都写在本文件里。

## 拆分规则（拆得细）
- **一条断言 = 一个主体 + 一个谓词 + 一个客体/数值 + 它自己的条件**，能单独判真假。复合句要拆：并列（A 和 B 都提升了 X）、多个数值（"分别为 28.4 和 41.8"）、因果链（A 导致 B，B 导致 C）、结果加解释（"X 提升了 Y，这可能是因为 Z"→ 一条 direct 结果 + 一条 hypothesis）。
- 拆自同一句的断言写同一个 `g`（组号），便于回溯。
- **条件和限定不能丢**：数据集/测试集、样本/人群、剂量/温度/时长、对照组、模型规模、"single model"、"在 X 条件下"、"仅在…时"，都写进 `c`；适用范围写进 `q`。
- 不要把整段摘要塞进一条；也不要把一个不可分的事实拆成没有意义的碎片。
- 数值放 `v`、单位放 `u`；`v` 和 `c` 里的数字必须出现在证据段落里（build 检查）。
- `st` 用一句完整、去掉代词的陈述（把 "our model" 写成具体名称）；`s`、`o` 用原文中的写法。

## 谓词（受控词表，见 docs/VOCAB.md）
`has_value`、`outperforms`、`underperforms`、`comparable_to`、`compared_with`、`increases`、`decreases`、`no_effect_on`、`causes`、`enables`、`correlates_with`、`uses`、`part_of`、`has_part`、`is_a`、`evaluated_on`、`trained_on`、`measured_by`、`requires`、`located_in`、`produces`、`supports`、`contradicts`、`hypothesized_to`、`defined_as`、`first_to`。同义词（improves→increases、achieves→has_value、优于→outperforms…）会自动映射；方向：`s` 是做出动作或被比较占优的一方。任务限定了关系类型时，只用任务给的类型（中文名也可以直接写），脚本会记录为自定义词并保留原名。

## 证据规则（对得上）
- **最小充分**：证据是支撑这条断言所需的最短原文片段，通常是一个分句或一句话；必须包含断言的数值和主体/客体。整段引用会被自动裁成最小句子窗口；缺数值的短语会被自动扩到包含数值的那句。
- **逐字**：从 read 输出复制，不要改写；不一致时脚本用原文替换并记录。脚本给每条证据记下 `locator`（`S1/p8-b5#s1`）、页码、章节、字符偏移 `char_start/char_end`、前后文 `prefix/suffix`。
- 数值在表格里时引用表格行 `S1/table-2.r7`（表头见 `table_header`）；跨图表的证据各写一条。
- **证据类型 `et`**：`direct` 论文自己的结果；`indirect` 由论文结果推出（推理写在 `n`）；`hypothesis` 原文有 may/might/suggest/likely/可能 等措辞；`cited` 转述他人工作（[12]、previously reported）；`negative` 原文明确报告没有效应；`method` 作者做了什么；`background` 无本文证据的背景陈述。证据里有推测词而你写了 direct 时，脚本自动降为 hypothesis。
- **每条断言只用一篇论文的证据**；跨篇比较必须显式写 `"x": true`。
- 找不到支撑片段的断言不要硬写；断言与证据冲突、源内数值不一致（摘要与正文不同）时，两处都引用，并写进顶层 `conflicts`。

## 断言校验（任务给出待核验的断言时）
对每条给定断言写一条：`{"id": "C1", "given": "<原断言原文>", "st": "<按原文改写的准确断言>", "vd": "supported|partially_supported|not_supported|contradicted|not_found|cannot_determine", "e": [...], "n": "判定理由"}`。`not_found` 和 `cannot_determine` 可以没有证据，但要在 `n` 中说明查过哪些部分；`partially_supported` 要说明哪一部分不成立（例如条件不同、数值不同）。

## 来源与可选的顶层键（追得回）
- 元数据只用 load 报告里有出处的值。若你在正文中找到了脚本没识别到的元数据（例如版本号、年份），写 `"source_metadata": {"S1": {"year": "2016", "evidence": "S1/p1-b3"}}`，build 会逐字核验，找不到就报 CHECK。
- 任务点名了要拆的段落时，写 `"target_paragraphs": ["S1/p1-b7"]`；build 会报告这些段落里没有被任何断言覆盖的句子，你要么补断言，要么写进 `"non_claim_sentences": ["S1/p1-b7#s1"]` 并在 `uncertainties` 中说明（例如背景句、过渡句）。
- 其他顶层键：`not_reported`（任务要求但原文没有报告的内容）、`uncertainties`、`conflicts`、`status`、`status_reason`、`fields`。

## 规则
- 以 case.json 的任务和 output_contract 为准，任务要求的段落、断言类型和字段都要覆盖到。`task.md` 中给 Skill 作者看的说明不是本次任务：不要创建或修改 Skill 文件。
- **只写原文有的内容**。补充材料、图像像素、底层数据没有提供时，不推断其中的数值。原文没有报告的写进 `not_reported`。
- 异常：load 报 PROBLEM（文件缺失、无法解析、扫描件无文本层）时如实写入，status 设为 `partial`；扫描 PDF 会自动 OCR，OCR 文本的证据可信度较低，要在 `uncertainties` 中说明。只有一篇论文的多种格式时，不存在跨篇证据。
- 预算：64 次调用、900 秒、单次 16384 token（含思考）。边读边写，每个文件 ≤ 15 条；用到约 35 轮还没 build 时，先 build 交付 partial。

## 最终回复
用 3–6 行说明：status，来源及元数据（缺失项），断言条数及谓词、证据类型、置信度分布，覆盖情况（候选句覆盖数、目标段落未覆盖句），主要的 CHECK/REVIEW 与不确定项，以及输出位置（`/app/output/result.json`、`/app/output/nanopub/`）。

更多说明见 `README.md`、`docs/SCHEMA.md`（字段字典）、`docs/VOCAB.md`（受控词表与映射）、`docs/QUALITY_RULES.md`（拆分、最小证据和置信度判据）；示例见 `examples/`（示意，不是正式案例的结果）。
