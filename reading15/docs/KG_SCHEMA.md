# 输入识别、图谱格式、校验规则与输出（kg.py 1.0）

## 1. 输入识别（`kg.py load`）

| 输入 | 识别方式 | 段落 ID |
|---|---|---|
| JSON（结构不限） | 遍历整个 JSON，找出元素为对象、且至少 2 个元素带长文本的列表，以此作为段落列表；文本键：text/content/body/paragraph…；ID 键：paragraph_id/para_id/pid/id/anchor/jats_id…；章节键：section/heading/section_title…；来源键：source_id/paper_id/doc_id… | 材料自带的 ID；没有时为 `文件名#序号`（标为合成） |
| manifest（JSON） | 由带 DOI 或标题、但没有正文的记录组成的列表 | — |
| 汇总索引（JSON） | 段落带多个不同来源提示（source_id 或 DOI），按来源拆分，角色记为 `index` | 同上 |
| JATS XML | `article-meta` 中的 DOI、标题、作者、许可证；`body/sec/p`、表题和图题 | `<p id>`；没有时为 `sec-id-pN`（标为合成） |
| Markdown / TXT | `#` 标题形成章节路径；空行分段；`[id]`、`{#id}`、`【id】` 前缀作为 ID；开头的 doi/title 元数据行跳过 | 前缀 ID，或 `L行号`（标为合成） |
| PDF | 版面解析（阅读顺序、章节、表格、OCR），解析结果另存到 `/app/output/parsed/<文件名>/` | 块 id `p3-b12`，同时记录页码和 bbox |

**归并为来源**：先看 source_id，再看 DOI，再看标题（DOI 不冲突时），最后看文本重叠（40 字符分片的重叠率 ≥ 0.5）。同一来源有多份文件时，选**正文文件**作为主文件：优先非索引文件、ID 非合成、段落最多的那份；其余文件标为 `same paper, other format` 或 `index`。只出现在其他格式里的段落也会保留，并加标记。manifest 中的元数据按 DOI 对应到各自的来源，**根级 DOI 或标题不会套到另一篇上**。只有一篇论文的多种格式时，会提示"不存在跨篇证据"。

## 2. graph.json

```json
{"entities": [{"id", "name", "type", "aliases": [], "scope": "concept|instance", "merge_basis": "…",
               "mentions": [{"source", "paragraph", "quote"}], "…其他属性": "…"}],
 "relations": [{"id", "head", "type", "tail", "value", "conditions", "strength", "attribution", "cross_paper": false,
                "evidence": [{"source", "paragraph", "quote"}]}],
 "alignment": [{"entities": ["id1", "id2"], "decision": "merge|keep_separate|undetermined", "basis|why": "…", "canonical": "…"}],
 "queries": [{"id", "question", "query": {…}}],
 "not_reported": [], "uncertainties": [], "conflicts": [], "fields": {"契约字段": "值"}}
```
可以拆成 `graph.json` 和 `graph-2.json` 等多个文件，build 时会合并：列表拼接，对象合并。
- 实体类型：Material、Compound、Device、Sample、Method、Technique、Process、Task、Metric、Property、Result、Claim、Dataset、Model、Organism、Disease、Gene、Protein、Condition、Instrument、Software、Researcher、Organization、Concept、Paper（不在列表中的类型报 REVIEW）。**实例类型**为 Device、Sample、Result、Claim、Condition、Experiment、Measurement、Film，以及 `scope: instance`。
- 关系类型：uses、part_of、is_a、composed_of、modifies、treats、passivates、improves、reduces、increases、suppresses、causes、enables、measured_by、characterized_by、has_value、evaluated_on、compared_with、outperforms、underperforms、supports、contradicts、associated_with、produces、located_in、authored_by、cites、hypothesized_to（不在列表中的类型报 REVIEW；任务限定了类型时按任务来）。
- 证据强度：`direct` 作者自己的结果；`indirect` 推断得出；`hypothesis` 原文用了 may、suggest 等措辞；`cited` 转述他人工作；`negative` 明确否定。

## 3. 校验规则（`kg.py build`）

| 规则 | 级别 |
|---|---|
| 证据来源和段落必须存在（段落 ID 写错时，如果 quote 只能在一个段落里找到，就自动重新定位） | CHECK / FIXED |
| quote 必须逐字出现在段落中（忽略空白、标点和上下标）；不符时用该段的原句替换并记录；不给 quote 时按名称自动选句 | FIXED |
| 实体的名称或别名必须出现在它所引的段落里（防止常识补全） | CHECK |
| 实体没有任何 mention | CHECK |
| 实例类型的实体出现在两篇论文中（不同论文的器件、样品、结果被合并） | CHECK |
| 跨篇共享的实体没有 `merge_basis` | CHECK |
| 同一来源内表面形式相同的两个实体（重复节点） | CHECK |
| 跨来源表面形式相同、但没有对齐决定 | CHECK |
| 关系的头或尾不是已有实体（按名称能唯一对应时自动修正） | CHECK / FIXED |
| 一条边的证据来自两篇论文（不是显式的 `cross_paper` 比较） | CHECK |
| 头或尾实体在证据所属的论文里没有 mention | CHECK |
| `value` / `conditions` 中的数字不在证据段落里 | CHECK |
| 没有任何证据段落同时提到头和尾 | REVIEW |
| 证据带推测措辞，却标为 `direct` | REVIEW |
| 证据带引用标记或"previously reported"之类的转述，却标为 `direct` 且没有写 attribution | REVIEW |
| 重复边 | REVIEW |
| 查询少于 3 个 | CHECK；查询结果为空时报 REVIEW，并如实记录"无结果" |
| 有多篇论文时，某篇没有节点或边 | CHECK |
| 契约字段为空，或映射不上 | 提示用 status.json 的 `fields` 补充 |

## 4. 查询语言

| 形式 | 含义 |
|---|---|
| `{"entity": X, "hops": 1-2, "direction": "out\|in\|both", "relation": [...], "source": S}` | 邻域子图（X 可以是 id、名称或别名） |
| `{"relation": [...], "head_type": T, "tail_type": T, "source": S}` | 按条件筛选边 |
| `{"type": T, "source": S, "with_relations": true}` | 按类型筛选节点 |
| `{"shared": true}` | 跨篇共享的节点 |
| `{"path": [A, B]}` | 两个实体之间的最短路径（按无向图计算） |
| `{"text": "regex"}` | 在名称、别名和证据引文中做正则搜索 |

每个查询的结果包括节点、边、不确定的边（hypothesis、indirect、cited），以及是否为空；每条结果边都附带一条证据引文。

## 5. 输出

`/app/output/kg/`：
- `graph.json`：来源、节点、边、对齐、查询、统计、核验结果；
- `nodes.csv`、`edges.csv`；
- `graph.graphml`：Gephi、Cytoscape 等工具可以直接打开；
- `kg.md`：人读报告；
- `queries.md`；
- `kg_preview.svg` 和 `kg_preview.png`：按来源分栏的节点关系图，中间一栏是跨篇共享节点，虚线表示非 direct 的边。

`/app/output/result.json`：契约字段按名称映射，英文词和中文词都能识别。节点、实体 → nodes；边、关系、三元组 → edges；查询 → queries；对齐、合并、别名 → alignment；冲突、不得合并 → conflicts；来源、语料 → sources；证据 → evidence；图谱、文件 → 文件路径；统计 → stats。契约声明了 additionalProperties: false 时，附加信息写入 `result_details.json`。
