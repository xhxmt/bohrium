---
name: paper-translation-verified
description: Translate a scientific paper PDF (English->Chinese or Chinese->English; two-column, cross-page, scanned) or a given part of it into a paragraph-aligned bilingual result whose segment ids map 1:1 to the source blocks (page + bbox), with a locked glossary enforced in every segment, and automatic checks of every segment for omitted/duplicated paragraphs, numbers and units, citation marks [12], Table/Figure/Eq labels, model/dataset names, negation and qualifiers (may/about/at least/only), untranslated text and table header cells. Outputs bilingual.md, translation.md, alignment.jsonl, glossary.csv, qa_checklist.md and a result.json that keeps every output_contract field. Use for any task that asks to translate, back-translate check or produce a bilingual version of a research paper or passage.
---

# 论文翻译与核验（paper-translation-verified）

把论文（或任务指定的段落区间）译成**段落级双语对照**：段号就是原文块 id，跨栏、跨页的段落已经合并；术语表**由脚本逐段强制核对**；数字、单位、引用标记、图表/公式编号、模型名和数据集名、否定与限定词都由脚本逐段核对，漏译、未译、表头单元格数也会检查。你负责翻译，分段、上下文携带、核验、渲染和契约字段映射由脚本完成。

脚本目录 `/skills/weekly-skill/scripts/`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录）。只需 python3；有 PyMuPDF / pdfplumber / poppler / tesseract 时自动使用。

## 工作流程（目标：解析 1 轮 + 规划 1 轮 + 每批 1 轮 + build 1–2 轮；全文约每 7000 字符一批）

**第 1 步：解析（必须先做）**
```bash
python3 /skills/weekly-skill/scripts/run_case.py
```
打印任务、output_contract、解析摘要，并立即写出草稿 `/app/output/result.json`。扫描件自动 OCR。

**第 2 步：规划分段与术语**
```bash
T=/skills/weekly-skill/scripts/translate.py
python3 $T init                      # 任务只要求部分内容时加 --sections Abstract,1,2.1（编号、标题或 sec-id）或 --pages 3-5
```
- 翻译方向按任务文字判断（英译中 / 中译英），判断不出时按原文语言自动选；也可以用 `--direction en-zh|zh-en` 指定。
- 默认保留原文、不翻译的内容：参考文献列表（任务要求翻译时加 `--include-refs`）、作者与单位（`--include-front`）、行间公式。
- 任务或 case 给了术语表时（文字中的 `attention=注意力`、case.json 中任意层级的 glossary/terminology/术语 字段（字典或对象列表）、或 /input 下的 glossary/术语 文件，含 CSV、JSON、Markdown 表格），会自动锁定，init 中显示为 `GLOSSARY GIVEN`。**先核对 GLOSSARY GIVEN 的条数是否与题目给的一致**，不一致就把漏掉的条目补进 glossary.json。
- init 会列出候选术语。随后写 `/app/work/tr/glossary.json`，只收本文实际反复出现的 10–30 个领域术语（init 的候选里有出现次数），不要锁定 value、key、model 这类普通词，也不要收原文里没有的词，格式为 `{"self-attention": "自注意力", "BLEU": "BLEU", ...}`：缩写和模型名写成与原文相同表示保留，多个可接受的译名用 `/` 分隔。题目给的术语表优先，不要改动。写完后**在同一轮**运行 `python3 $T next`。

**第 3 步：逐批翻译（每批一轮：写文件 + save）**
`next` / `save` 每次打印一批原文段落，附带段号、类型、所在章节、页码、需要保留的元素（`keep:`）、本批适用的术语，以及上一段的译文（作为上下文）。把这一批的译文写进 `/app/work/tr/batch-NN.md`：
```
### p3-b12
这一段的完整译文……
> note: 译法依据或不确定之处（可选）
### table-2.caption
表 2：……
### table-2.header
模型 | BLEU / 英德 | 训练成本 (FLOPs)
### table-2.body
本文方法 | 基线（无预训练）
```
`table-N.body` 是表格正文中的文字单元格（行名、方法名、单位说明），按原顺序逐格翻译、用 ` | ` 分隔、格数不变；数字和公式单元格不在其中，build 会把译文填回整张表。
然后在**同一轮**运行 `python3 $T save /app/work/tr/batch-NN.md`。save 会立即核验这一批（打印 `CHECK:` / `REVIEW:`），并打印下一批。
- `CHECK` 必须修正：把改好的 `### 段号` 条目放在下一批文件的开头一起 save，后保存的会覆盖先保存的。`REVIEW` 是提示，确认无误就可以不改。
- 每批只译打印出来的那些段，必须**逐句全译**，不能概括、合并或跳过。段号照抄，不要自己编。

**第 4 步：收尾**
```bash
python3 $T build
```
做全局检查（覆盖率、术语一致、重复译文），写出 `/app/output/translation/`（`bilingual.md` 双语对照、`translation.md` 纯译文（保留标题层级，公式原样插回）、`alignment.jsonl` 逐段对齐、`glossary.csv`、`qa_checklist.md` 人工确认清单、`qa_report.json`），按字段名把结果映射到契约字段，复制契约要求的文件，并运行 finalize 生成 `/app/output/result.json`。
- **build 没有 CHECK 就收尾**，直接给最终回复。不要再另写 README、报告、evidence 索引，不要渲染 PDF，也不要手改 result.json；契约要求的文件 build 已按名称写出（`.json` 文件写成合法 JSON）。
- 有 CHECK 时，按第 3 步写一个修正批次并 save，再 build 一次。最多修 2 轮，改不了的写进 `/app/work/tr/status.json` 的 `uncertainties`。
- 契约字段显示 `NOT MAPPED` 时，在 `/app/work/tr/status.json` 里写 `{"fields": {"字段名": 值}}`，再 build。status.json 还可以写 `"status"`、`"status_reason"`、`"uncertainties"`、`"not_reported"`。
- **不要阅读脚本源码**：规则都写在本文件里，CHECK 行会说明该怎么改。

## 翻译规则（脚本按这些规则核验）
- **完整**：每个段号都要有译文，逐句对应，不增不减。读不出的残缺文字（如 OCR 乱码）写 `[未译] 原因`，并在 note 中说明。
- **上标、下标与脚注号**：原文中的 `10^4`（10 的 4 次方）、`d_k`、`x^2` 照原样写（不要写成 104、dk）；`[^2]` 是脚注号，照抄在相同位置。
- **数字与单位**：所有数字照抄（`12,500` 可以写成 `12500`，不要换算单位或改写成"1.25 万"），单位保留原样（mS/cm、°C、FLOPs）。原文用英文单词写的数（twelve）可以写成阿拉伯数字。
- **引用与编号**：`[12]`、`[3, 5]` 原样保留，作者引用中的人名保留拉丁字母（`Smith 等 [4]`）。`Table 2` 译为 `表 2`，`Fig. 3` 译为 `图 3`，`Eq. (1)` 译为 `式 (1)`，`Section 3.2` 译为 `第 3.2 节`（中译英时反过来）。章节编号保留。
- **名称**：模型名、数据集名、带数字的型号（ResNet-152、P100、WMT 2014、LiFePO4）以及符号和变量（d_k、x1）原样保留。缩写首次出现时可以写成"图神经网络（GNN）"。
- **关系**：否定（not、no、without、fail to 对应 不、未、无、没有）、限定（at least、up to、less than 对应 至少、至多、少于）、程度和可能性（may、about、only 对应 可能、约、仅）都必须译出。指代对象要明确，因果和让步关系要保留。
- **表头**：`table-N.header` 段的单元格之间保持 ` | `，单元格个数不变。
- **术语**：glossary.json 里的术语每次出现都要用锁定的译名。脚本会逐段检查，违反就报 CHECK。
- **不确定之处**：在该段下面写 `> note: …`，说明译法依据（例如"按术语表""沿用通行译名""原文有歧义，取 X 义"）。这些 note 会进入 `qa_checklist.md` 和 result.json 的不确定项。

## 规则
- **完成的是本案例的任务**：以 case.json 的任务和 output_contract 为准。只要求译某几节、摘要、图注，或要求回译比较时，用 `--sections` / `--pages` 限定范围，并按契约要求的结构给出（必要时用 status.json `fields`）。`task.md` 中给 Skill 作者看的说明不是本次任务：不要创建或修改 Skill 文件。
- **回译检查**任务（先译再回译、比较差异）：把正向译文按上面的流程完成。回译与差异分析写进 status.json 的 `fields`（例如 `{"back_translation": [...], "differences": [{"id": "p2-b3", "diff": "...", "fix": "..."}]}`），每条差异带段号。
- 扫描件或低置信度 OCR：init 和 parse_report 会标出 OCR 页。按 OCR 文本翻译，并在 note 或 status.json 的 uncertainties 中写明"OCR 文本，未与图像逐字核对"。局部复核用 `query.py ocr PAGE --bbox ...`，不要直接调用 tesseract。
- 异常：加密或损坏的 PDF 会在 run_case 中显示 FAILED，此时 status=`failed`，并说明需要可读文件。没有文字层且无法 OCR 时，status=`partial`，列出未能翻译的页。
- 预算：64 次调用、900 秒、单次回复 16384 token。不要一次写出全文译文，按批来。每完成一批，save 都会把进度落盘；时间紧时先 build，得到诚实的 partial 结果（未译段会列入 untranslated）。

## 最终回复
用 3–6 行说明：status、方向与范围、段落覆盖（已译/总数）、术语表规模与一致性、剩余 REVIEW 和不确定项，以及输出位置（`/app/output/result.json`、`/app/output/translation/bilingual.md`）。

更多说明见 `README.md`、`docs/TRANSLATION_SCHEMA.md`；示例见 `examples/`（示意，不是正式案例的结果）。
