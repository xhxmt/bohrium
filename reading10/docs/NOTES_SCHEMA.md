# 笔记字段字典与锚点格式（notes.py 1.0）

## 1. 输入：`/app/work/notes.json`（Agent 撰写）

可拆成多个文件：`notes.json`、`notes-2.json`、`notes.part3.json`……build 按文件名顺序合并，列表拼接、对象合并。

| 键 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `status` | `success \| partial \| cannot_determine \| refused \| failed` | 否 | 有未解决的 CHECK 时，build 自动降为 `partial` |
| `status_reason` | string | 否 | 一句话 |
| `summary` | `{text, anchors}` 或 string | 否 | 一句话概括（问题→方法→关键结果） |
| `card` | object | **是** | 论文卡片，见第 2 节 |
| `sections` | list | **是** | 章节笔记，见第 3 节；也接受 `{section_id: {...}}` 形式 |
| `knowledge` | list | 建议 | 知识点，见第 4 节 |
| `not_reported` / `uncertainties` / `conflicts` | list | 否 | 原文未报告、无法确认、材料冲突 |
| `fields` | object | 否 | 直接给契约字段的值（优先于自动映射） |
| `papers` | list | 多篇时 | 每项是一篇论文的 `{file, summary, card, sections, knowledge}` |

**条目（item）**：`{"text": "...", "anchors": [...], 其他可选键}`；也可以直接写字符串（这时没有锚点，会报 CHECK）。
`text` 写成 `not reported`、`未报告` 等，表示原文没有这一项（应附 `why`），这种条目不要求锚点。

**锚点（anchor）**：下面三种写法等价，build 都会补全为同一结构：
- `"p3-b12"`：块 id，即 `parsed/document.md` 中 `<!-- p3-b12 3 [x0,y0,x1,y1] paragraph -->` 的 id
- `"table-2"` / `"figure-1"` / `"eq-3"` / `"ref-12"`：对象 id
- `{"block": "p3-b12", "quote": "逐字关键短语"}`：quote 少于 80 字符时，build 核验后扩展成所在的整句

## 2. 论文卡片 `card`

| 字段 | 中文 | 必填 | 写法要求 |
|---|---|---|---|
| `research_question` | 研究问题 | 是 | 论文要回答的问题或要解决的缺口 |
| `contributions` | 贡献 | 否 | 作者声明的贡献 |
| `data` | 数据/材料 | 是 | 来源、规模、划分；数值照抄原文 |
| `methods` | 方法与条件 | 是 | 做法，以及让结论成立的关键条件和参数 |
| `key_findings` | 主要发现 | 是 | 数值 + 对比对象 + 条件 |
| `conclusion` | 结论 | 是 | 作者的结论 |
| `limitations` | 局限 | 是 | 每项加 `source: author`（作者自述）或 `source: inferred`（据原文推断） |
| `future_work` | 后续方向 | 否 | 作者提出的后续方向，或可延伸的方向 |

也接受这些别名：`question/problem/objective → research_question`、`dataset/materials → data`、`method → methods`、`findings/results → key_findings`、`limitation → limitations`、`future → future_work`。

## 3. 章节笔记 `sections`

```json
{"section": "sec-4", "purpose": "本节在论证中的作用", "points": [item, ...], "link_to_next": "承接"}
```
- `section` 填 brief 章节树中的 id；也可以填章节编号（`"3"`、`"3.2"`）或标题，build 会自动换算成 id。
- 覆盖规则：brief 中标 `*` 的顶层章节都必须有笔记，写在该节或其任一子节下都算覆盖。参考文献、致谢、附录（包括参考文献之后的顶层章节）不要求覆盖。
- 顺序：build 会按原文章节顺序重新排列，并在 FIXED 行中说明。

## 4. 知识点 `knowledge`

```json
{"term": "residual learning", "type": "concept|method|dataset|metric|variable|result|material|instrument|acronym",
 "definition": "原文给出的定义或说明", "aliases": ["残差学习", "ResNet"], "anchors": ["p2-b5"]}
```
去重：如果某条的 `term` 或任一 `aliases`（忽略大小写、空格、连字符）与另一条相同，就报 CHECK，要求合并。

## 5. build 的检查

| 类别 | 规则 | 结果 |
|---|---|---|
| 锚点存在 | 块或对象 id 必须存在于 `document.json` | 不存在则 CHECK |
| 引文 | 给了 quote 的，用 `verify_quote` 核验（精确匹配 / 忽略空白标点 / 按省略号分段）；未通过的换成所引块中最接近的原句，并记录原 quote | FIXED |
| 自动引文 | 没给 quote 的，按词和数值重叠选句；表格锚点选数值匹配的行；完全没有重叠时取首句，并提示核对 | 记录在 `quote_check.how` |
| 数值 | 条目文字中的每个数（不含个位整数，以及"Table 3""(2)"这类编号）必须出现在所引对象的原文里 | 不在则 CHECK，并指出该数实际出现的块 |
| 章节对应 | 一条章节要点的所有锚点都落在别的章节 | REVIEW |
| 覆盖 | 每个 `*` 顶层章节都要有笔记 | 缺则 CHECK |
| 卡片 | 第 2 节中的必填字段都要有值，或明确写 not reported | 缺则 CHECK |
| 去重 | 见第 4 节 | CHECK |

## 6. 输出 `/app/output/notes/`

- `notes.md`：人读版，包括卡片表、逐节笔记、知识点表、未报告项、不确定项和核验统计；契约要求时根目录另存一份。
- `notes.json`：完整结构。每个锚点都补全为 `{block, page, bbox, section, section_title, quote, quote_check{verified, match, how}, key_phrase?, quote_agent?}`，另含 `stats`、`checks_open`、`auto_fixes`。
- `notes.jsonl`：每行一条可检索记录 `{id, paper, kind(card|section_point|knowledge|summary), field, section, section_title, text, anchors[], pages[]}`。
- `knowledge.csv`：`paper, term, type, definition, aliases, pages, blocks, quote`。

## 7. 契约字段映射（写入 `/app/work/answers.json` 的 `fields`，再由 finalize 生成 result.json）

按字段名的英文词或中文词映射：
`card/卡片 → card`；`section/章节 → sections`；`knowledge/key_points/concept/term/知识点/术语 → knowledge`；
`research_question/问题/目的 → card.research_question`；`data/dataset/材料 → card.data`；`method → card.methods`；
`finding/result/结果/发现 → card.key_findings`；`limitation/局限 → card.limitations`；`future/extension/展望/延伸 → card.future_work`；
`conclusion → card.conclusion`；`summary/总结 → summary`；`evidence/sources/anchors/来源/锚点 → 去重后的全部锚点`；
`notes/笔记 → 完整笔记`；`keywords → 知识点术语`；`not_reported / uncertainties / conflicts → 对应列表`。
映射不上的字段会显示 `NOT MAPPED`，由 Agent 在 `fields` 中给出。`case_id`、`status` 由 finalize 填写。
