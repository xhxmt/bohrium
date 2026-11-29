# 分段、术语表、核验规则与输出格式（translate.py 1.0）

## 1. 段落（segment）与段号

| 段号 | 内容 | 说明 |
|---|---|---|
| `p3-b12` | 正文段落、摘要、标题、各级章节标题、列表项、脚注 | 即原文块 id，对应 `parsed/document.md` 中的 `<!-- p3-b12 3 [x0,y0,x1,y1] paragraph -->`；跨栏、跨页续接的段落合并成一段，用链首块 id 作段号，`blocks` 列出全部块 |
| `table-2.caption` / `figure-1.caption` | 表题、图题 | 对象 id 加 `.caption` |
| `table-2.header` | 表头 | 单元格之间用 ` | ` 分隔，译文的单元格数必须一致 |
| 多文档 | `文件名:p3-b12` | 多份 PDF 时加文件名前缀 |

保留原文、不切成段落的内容（记录在 `plan.json` 的 `kept_original` 中，`bilingual.md` 末尾也会列出）：行间公式（`translation.md` 中原样插回）、参考文献列表（`--include-refs` 时翻译）、作者与单位（`--include-front` 时翻译）。
范围：`init --sections Abstract,1,3.2`（编号、标题或 sec-id；包含子节）或 `--pages 3-5`。

## 2. 术语表

来源及优先级：case 给定 > Agent 撰写。
- **case 给定**：case.json 中名称含 glossary/terminology/术语 的字段；任务文字中的 `term=译名` 或 `term→译名`（任务文字里的冒号不算分隔符）；/input 下文件名含 glossary/term/术语/词表的 csv/tsv/json/txt。
- **Agent 撰写**：`/app/work/tr/glossary.json`，写成 `{"source term": "译名"}`，或 `[{"term":..., "translation":...}]`。多个可接受的译名用 `/` 分隔；写成与原文相同表示保留原文（缩写、模型名）。

匹配：英文按词边界匹配，忽略大小写（全大写的缩写区分大小写），兼容复数和连字符；中文按子串匹配。原文段落中出现了某个术语，译文就必须包含锁定的译名，否则报 CHECK。`glossary.csv` 给出每个术语出现的段数、按锁定译名翻译的段数，以及是否全文一致。

## 3. 批次文件

`/app/work/tr/batch-NN.md`：
```
### p3-b12
译文（可多行）
> note: 译法依据 / 不确定之处
```
也接受 JSON：`{"p3-b12": "译文", "p3-b13": {"t": "译文", "note": "..."}}`。后保存的会覆盖先保存的，所以修正时只需把改好的条目写进下一个批次。整段写成 `[未译] 原因` 表示有意不译，会列入 untranslated 和核验清单。

## 4. 逐段核验规则

| 规则 | 级别 | 说明 |
|---|---|---|
| 空译文 / 未翻译 | CHECK | 目标为中文而译文汉字占比 < 15%（中译英时为汉字占比 > 20%） |
| 漏译 | CHECK / REVIEW | 段落类长度比低于下限（英译中约 0.18）报 CHECK；超过上限，或句子数不到原文一半，报 REVIEW |
| 数字 | CHECK | 原文每个数字都要出现在译文中（兼容千分位、薄空格、英文数词 twelve、中文数字三/十二）；译文里也不能出现原文没有的数字 |
| 引用标记 | CHECK | `[12]`、`[3, 5]`、`[1–4]` 原样保留（忽略空格，统一破折号） |
| 名称与编号 | CHECK / REVIEW | 带数字的标识符（P100、ResNet-152、LiFePO4、newstest2014）必须保留，否则 CHECK；全大写缩写和驼峰名称 REVIEW（术语表中有译名的除外）；序数（31st）按数字检查 |
| 作者名 | REVIEW | "X et al."，以及后面跟引用或年份的 "X and Y"，人名要保留拉丁字母 |
| 单位 | REVIEW | mS/cm、°C、GPa、FLOPs、Mpc 等原样保留 |
| 图表公式编号 | REVIEW | Table 2→表 2、Fig. 3→图 3、Eq. (1)→式 (1)、Section 3.2→第 3.2 节 |
| 否定 | CHECK | 原文有 not/no/without/never/fail to/unable/lack…，译文却没有 不/未/无/没/非/缺乏/难以… |
| 数量上下限 | CHECK | at least / at most / up to / more than / less than / within N / < > ≤ ≥ ↔ 至少/至多/多达/超过/少于/以内/以下… |
| 可能性 / 近似 / 唯一性 | REVIEW | may/might/could/likely/suggest ↔ 可能/或许/表明；about/approximately/nearly ↔ 约/大约/近；only/solely ↔ 仅/只 |
| 术语表 | CHECK | 见第 2 节 |
| 表头单元格 | CHECK | ` | ` 分隔后的单元格数与原文一致 |
| 覆盖 | CHECK | 范围内每个段号都要有译文（build 时检查） |
| 重复译文 | REVIEW | 两个段号的译文完全相同，可能对齐错位 |

## 5. 输出 `/app/output/translation/`

- `bilingual.md`：逐段给出 `[段号 · 页码 · 类型]`、原文、`>` 译文（含 ⚠ 未通过的核验项和【译注】）；末尾列出保留原文的内容。
- `translation.md`：纯译文，保留标题层级（`#`/`##`/`###`），表头为 Markdown 表格，公式原样插回，每段后附 `<!-- 段号 -->`。
- `alignment.jsonl`：每行一段 `{id, file, kind, section, section_title, page, pages, bbox, blocks, source, translation, note, checks, review, status}`。
- `glossary.csv`：`term, translation, source(case|agent), segments, rendered_as_locked, consistent, first_segment`。
- `qa_checklist.md`：需要人工确认的清单，包括 CHECK、REVIEW 和译者注。`qa_report.json` 是同样内容的机器可读版本。

## 6. 契约字段映射

按字段名映射，中文词优先，再看英文词：
双语/对照/对齐、`bilingual|parallel|align|segment` → 逐段对照列表；`translation|translated|target|zh|en` → 全文译文（契约类型为 array 时给逐段列表）；`title` / `abstract` → 标题或摘要的译文；`gloss|terminology|术语` → 术语表；`qa|verification|check|核验` → 核验统计与清单；`untranslated|未译` → 未译段落与保留原文的内容；`note|rationale|译注|依据` → 译者注；`caption|图注` → 题注与表头；`evidence|source|来源` → 原文定位；`uncertaint` → 不确定项；`source_language` / `target_language` / `direction` → 语言。
映射不上的字段显示 `NOT MAPPED`，需要在 `/app/work/tr/status.json` 的 `fields` 中给出。`case_id`、`status` 由 finalize 填写。
