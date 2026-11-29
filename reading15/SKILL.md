---
name: literature-kg-evidence
description: Build an evidence-bound knowledge graph from one or more research papers given as JSON (any paragraph-list shape), JATS XML, Markdown or PDF - entities (materials, compounds, methods, devices, metrics, results, datasets, ...) and typed directed relations where every node and edge carries source_id + paragraph_id (organiser paragraph ids; page+block for PDFs) + a verbatim quote and an evidence strength; cross-paper alignment with merge basis and explicit keep-separate decisions (same generic term != same sample/device/condition); at least 3 executed queries with result subgraphs and evidence; exports graph.json, nodes/edges CSV, GraphML, an SVG/PNG preview and a result.json that keeps every output_contract field. Use for knowledge-graph construction, entity/relation/triple extraction, entity alignment or graph queries over papers.
---

# 文献知识图谱（literature-kg-evidence）

从一篇或多篇论文构建**每个节点、每条边都能回到原文**的知识图谱，并实际执行查询。你负责阅读并决定实体、关系和对齐；读入材料、绑定证据、逐条校验、执行查询、导出文件和映射契约字段由脚本完成。

脚本 `/skills/weekly-skill/scripts/kg.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3。

## 工作流程（目标 12–25 轮：load 1，每读一部分就写一个分片（4–8 轮），对齐与查询 1，build 加修正 1–3）

**第 1 步：读入全部材料（必须先做）**
```bash
K="python3 /skills/weekly-skill/scripts/kg.py"
$K load
```
自动发现 `/input` 下的全部材料（case.json 里列出的，以及其他 JSON/XML/MD/TXT/PDF 文件），识别 manifest、各论文正文、汇总索引，以及**同一篇论文的其他格式**，再按 DOI、标题或文本重叠归并为来源（`source_id`）。输出内容有：各来源的 DOI、标题、作者数、许可证、段落数、文件角色、段落 ID 样式、章节，每篇的候选实体（缩写定义、化学式、缩写词），以及**跨篇共有的表面形式**（这些需要你做对齐决定）。同时立即写出草稿 `/app/output/result.json`。
- `source_id` 优先用材料自带的（例如 `primary` / `secondary`），没有时为 S1、S2…。**根级 DOI、标题、作者只属于它所在的那篇**，脚本按文件归属，不会套到另一篇上。
- 段落位置用材料自带的段落 ID（例如 JATS 段落 ID）。材料没有 ID 时，脚本生成 `文件#序号` 或 `L行号`，并在结果中注明。**没有 PDF 页码时不要编造页码。**
- 同一篇论文的多种格式（JSON + XML + MD）只算**一个来源**，不能当作跨篇证据。

**第 2–3 步：边读边写（关键：不要读完全文再一次性构思整张图）**
单次回复上限是 16384 token，**包含思考**；一次构思整张图谱会把预算全耗在思考上，回复被截断、任务就此失败。所以要**每读一部分就立刻写一个小分片**：
```bash
$K read --source primary            # 第 1 部分，约 12k 字符，带段落 ID
# 立即写 /app/work/kg/graph-primary-1.json：只写这一部分里的实体和关系（各不超过约 15 个）
$K read --source primary --part 2   # 再写 graph-primary-2.json ……直到读完；然后对 secondary 同样处理
```
可以在同一轮里先 write_file 写当前分片，再 read 下一部分。每一轮的思考控制在简短范围内，只处理眼前这一部分。全部读完后，再写 `graph-zz-align.json`，放 alignment、queries、not_reported、conflicts，然后运行 build。
- **紧凑写法**（推荐，可省一半 token）：实体写成 `{"id","n","t","a","m","mb"}`，分别是 name、type、aliases、mentions、merge_basis；关系写成 `{"id","h","r","t","v","c","s","e"}`，分别是 head、type、tail、value、conditions、strength、evidence。证据直接写成字符串 `"primary/abs-p1"`，或者 `"primary/abs-p1|逐字短语"`。完整键名也可以用。
- **跨篇共享的概念**（例如 PCE）：在两篇的分片里使用**同一个 id**，build 会合并两边的 mentions；在任意一处写上 `mb`（merge_basis）即可。实例对象（器件、样品、结果、条件）的 id 要带来源前缀，例如 `S2:control`。
- 关系 id 建议用分片前缀（`P1-3`、`S2-5`），避免重名；万一重名，build 会自动改名。
```json
{"entities": [{"id": "S1:ADT", "n": "1-adamantanethiol", "t": "Compound", "a": ["ADT"], "m": ["primary/abs-p1|1-adamantanethiol (ADT)"]},
              {"id": "S1:dev", "n": "ADT-treated device", "t": "Device", "m": ["primary/sec2dot4-p1"]},
              {"id": "PCE", "n": "power conversion efficiency", "t": "Metric", "a": ["PCE"], "m": ["primary/abs-p1"], "mb": "同一标准光伏指标"}],
 "relations": [{"id": "P1-1", "h": "S1:dev", "r": "has_value", "t": "PCE", "v": "23.9%", "e": ["primary/sec2dot4-p1|PCE) of 23.9%"]}]}
```
读完后写的最后一个分片 `graph-zz-align.json`：
```json
{"alignment": [{"entities": ["S1:control", "S2:control"], "decision": "keep_separate", "why": "各自论文的对照器件，组分与结构不同"},
               {"entities": ["S1:XRD", "S2:XRD"], "decision": "merge", "basis": "同一表征方法（不是同一次测量）"}],
 "queries": [{"id": "Q1", "question": "哪些添加剂提升了哪些器件的 PCE？", "query": {"relation": ["improves", "has_value"]}},
             {"id": "Q2", "question": "两篇共同涉及的概念", "query": {"shared": true}},
             {"id": "Q3", "question": "ADT 的两跳邻域", "query": {"entity": "ADT", "hops": 2}}],
 "not_reported": ["…"], "uncertainties": ["…"], "conflicts": ["…源内或跨源冲突，两边都引用"]}
```
可以随时运行 `$K build` 检查已写好的分片：CHECK 会指出缺失的部分，比如还没写对齐或查询。

**写法规则**（build 会逐条检查）
- **实体**：必须是论文里真实出现的对象，`name` 或 `aliases` 中至少有一个**原文写法**要出现在所引段落里。不要放入常识补全的概念。
  - 类型：Material、Compound、Device、Sample、Method、Technique、Process、Task、Metric、Property、Result、Claim、Dataset、Model、Condition、Instrument、Software、Researcher、Organization、Concept（可以扩展）。
  - id 建议用 `来源前缀:简名`，跨篇合并后的通用概念可以去掉前缀。
- **实例与概念**：Device、Sample、Result、Claim、Condition 是**某一篇论文自己的**器件、样品、结果、条件，**不得跨篇合并**，每篇各建一个节点；两篇各自的对照器件、不同组分的薄膜都属于这种情况。通用概念（指标定义、化合物名、表征方法名）可以跨篇合并，但必须写 `merge_basis`；合并只表示"是同一个概念"，不表示"是同一批样品或同一次测试"。
- **跨篇对齐**：load 输出里列出的共有表面形式（例如 PCE、PCBM、XPS），以及你建的同名实体，都要给出决定。要么建成一个带 `merge_basis` 的共享节点，要么在 `alignment` 里写 `keep_separate` 和 `why`；不确定时写 `undetermined`。不要强行合并每一个别名。
- **关系**：只建立有原文证据的关系。`head` → `tail` 的方向要和原文一致，`type` 从这些里选：uses、part_of、is_a、composed_of、modifies、treats、passivates、improves、reduces、increases、suppresses、causes、enables、measured_by、characterized_by、has_value、evaluated_on、compared_with、outperforms、underperforms、supports、contradicts、associated_with、produces、hypothesized_to（可以扩展）。
  - 每条边**只用一篇论文的证据**，不能把两篇的条件、样本和数值拼成一条边。确实需要做跨篇比较时，用 compared_with，并写 `"cross_paper": true`，同时引用两篇。
  - 数值放在 `value`，适用条件放在 `conditions`，两者里的数字都必须出现在证据段落中。
  - 证据段落最好同时提到头和尾两个实体。只是在同一段里一起出现，不算关系证据。
- **证据强度** `strength`：`direct` 表示作者自己的结果；`hypothesis` 表示原文用了 may、suggest、indicate、可能这类措辞；`indirect` 表示推断得出；`cited` 表示原文是在转述他人工作（句子里有 [12] 或 previously reported）；`negative` 表示原文明确说没有这种效应。
- **证据** `{"source", "paragraph", "quote"}`：quote 是原文中的一个短语（5–25 个词），从 read 的输出里复制。不给 quote 时，脚本会按实体名从段落中逐字选一句。
- **查询**（至少 3 个，build 会实际执行并记录结果、证据和不确定的边）：
  - `{"entity": "ADT", "hops": 1|2, "direction": "out|in|both", "relation": [...]}`：某个实体的邻域
  - `{"relation": ["improves"], "head_type": "Compound", "tail_type": "Device", "source": "primary"}`：按条件筛选边
  - `{"type": "Metric", "source": "secondary", "with_relations": true}`：按类型筛选节点
  - `{"shared": true}`：跨篇共有的节点
  - `{"path": ["NdCl3", "PCE"]}`：两个实体之间的最短路径
  - `{"text": "stabil"}`：按名称或引文做正则搜索
  
  任务里给了查询问题，就逐题写成查询。查询结果为空时如实保留，不要编造结果。

**第 4 步：校验并导出**
```bash
$K build
```
输出统计和 `CHECK` / `REVIEW` / `FIXED` / `QUERY` 各行，写出 `/app/output/kg/`（`graph.json`、`nodes.csv`、`edges.csv`、`graph.graphml`、`kg.md`、`queries.md`、`kg_preview.svg` 和 `.png`），然后写出包含全部契约字段的 `/app/output/result.json`，并复制契约要求的文件。
- 有 `CHECK` 时，改 graph.json，或者用一小段 python 修改 JSON，然后再 build 一次。最多修 2 轮，改不了的写进 `uncertainties`。`REVIEW` 确认无误可以保留。
- 显示 `NOT MAPPED` 或"contract field(s) empty"时，在 `/app/work/kg/status.json` 写 `{"fields": {"字段名": 值}}` 再 build。status.json 也可以写 `status` 和 `status_reason`。
- **build 没有 CHECK 就收尾**，直接给最终回复。**不要阅读脚本源码**，规则都在本文件里。

## 规则
- 以 case.json 的任务和 output_contract 为准。任务要求的实体类型、关系类型和查询要覆盖到；限定了关系类型时（例如只允许"使用/属于/验证/对比"），`type` 就只用这几种，中文类型名也可以直接用。`task.md` 中给 Skill 作者看的说明不是本次任务：不要创建或修改 Skill 文件。
- **只写原文有的内容**。补充材料、图像、底层数据都没有提供，所以不推断其中的数值。原文没有报告的写进 `not_reported`；同一篇论文内部数值不一致（例如摘要与正文）时，两处都引用并写进 `conflicts`。
- 增量更新：已经有图谱输入时（例如 /input 下的旧版 graph.json），保留原有节点和边的 id，新增的部分用新 id，合并和冲突都写进 `alignment`。
- 异常：材料缺失或 load 报 PROBLEM 时，如实写入结果，并把 status 设为 `partial`；PDF 无法解析时 load 会报告原因；只有一篇论文的多种格式时，不存在跨篇证据，要在结果里说明。
- 预算：64 次调用、900 秒、单次 16384 token（含思考）。边读边写小分片，绝不一次写出整张图；用到约 35 轮还没 build 时，先 build 交付 partial。

## 最终回复
用 3–6 行说明：status，来源数，节点和边的数量及类型分布，跨篇合并和不得合并的数量，查询结果概要（含空结果），主要的不确定项，以及输出位置（`/app/output/result.json`、`/app/output/kg/kg.md`）。

更多说明见 `README.md`、`docs/KG_SCHEMA.md`；示例见 `examples/`（示意，不是正式案例的结果）。
