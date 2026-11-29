# literature-kg-evidence · 文献知识图谱 Skill（阅读15｜文献知识图谱构建）

从一篇或多篇论文（JSON、JATS XML、Markdown 或 PDF）构建**每个节点、每条边都能回到原文**的知识图谱，并实际执行查询：

- **抽得准**：每个实体的名称或别名都必须出现在它所引的原文段落中，脚本逐条检查，防止 Agent 用常识补出原文没有的概念。
- **连得对**：每条边都要有证据，方向和类型受约束，数值和条件必须出现在证据里；证据带推测措辞（may/suggest）或转述他人工作（[12]、previously reported）时，要标为 hypothesis 或 cited，不能当作直接证据。
- **对得齐**：列出跨篇共有的表面形式，每一个都要做出决定：**合并**（写明依据），或**不得合并**（写明原因）。Device、Sample、Result、Condition 这类实例对象**禁止跨篇合并**；一条边也不能拼接两篇论文的证据。
- **查得到、回得去**：查询（邻域、条件筛选、共享节点、路径、文本）由脚本实际执行，结果附证据引文，空结果如实记录；每个节点和每条边都带 `source_id + paragraph_id + 逐字短引`。没有 PDF 页码时绝不编造页码。

## 为什么需要它（基础 Agent 的典型失败）

| 问题 | 基础 Agent 的表现 | 本 Skill 的做法 |
|---|---|---|
| 输入理解 | 把汇总索引、正文 JSON 和出版社 XML 当作三篇论文；把根级 DOI 套到第二篇上；自建"页码 1" | load 按 DOI、标题、文本重叠把文件归并为来源，标出索引文件和同篇的其他格式；元数据按来源归属；位置只用材料自带的段落 ID |
| 跨篇误合并 | 两篇论文的"control device"、钙钛矿薄膜、PCE 数值被合成一个节点或一条边 | 实例类型禁止跨篇合并；跨篇共享必须写 merge_basis；单条边只用一篇论文的证据 |
| 证据不可回查 | 边只写"见论文 2"，或者引文是改写过的 | 证据精确到段落 ID，引文逐字核验，不符时用原句替换并记录 |
| 推测当事实 | "may contribute to…"被写成确定的因果 | 推测措辞和转述被检测出来，要求降级为 hypothesis 或 cited |
| 查询没有执行 | 只列出"可以回答的问题"，或者凭记忆作答 | 查询由脚本在图上实际执行，结果和证据写入报告 |

## 快速开始
```bash
K="python3 /skills/weekly-skill/scripts/kg.py"
$K load                       # 发现并归并全部材料，输出概览和候选实体，写草稿 result.json
$K read --source primary      # 带段落 ID 的正文（--part 2 继续）
# 写 /app/work/kg/graph.json（实体、关系、对齐、查询；格式见 SKILL.md）
$K build                      # 校验 → 执行查询 → 导出 → 生成 result.json
$K query '{"entity": "PCE", "hops": 1}'   # 对已构建的图谱再查询
```
本地使用时加 `--work DIR --out DIR`，load 时加 `--input DIR --case DIR/case.json`。

## 依赖
只需 python3 标准库即可运行（JSON、XML、Markdown 的读入，校验，查询，导出 SVG）。有 Pillow 时额外生成 PNG 预览。输入是 PDF 时用 PyMuPDF / pdfplumber / poppler / tesseract（自动探测）。

## 输出
| 路径 | 内容 |
|---|---|
| `/app/output/result.json` | 全部契约字段（节点、边、查询、对齐、冲突、来源、证据、统计），以及 status、不确定项、修改记录 |
| `/app/output/kg/graph.json` | 完整图谱：来源、节点（含全部 mention）、边（含全部证据）、对齐、查询结果、核验记录 |
| `/app/output/kg/nodes.csv`、`edges.csv` | 表格形式，每行附第一条证据 |
| `/app/output/kg/graph.graphml` | Gephi、Cytoscape 等工具可以直接打开 |
| `/app/output/kg/kg.md`、`queries.md` | 人读报告：来源表、节点表、边表、跨篇对齐、查询结果、核验统计 |
| `/app/output/kg/kg_preview.svg` / `.png` | 预览图：按来源分栏，中间一栏是共享节点，虚线表示非直接证据的边 |

输入识别、类型定义、校验规则表、查询语言和契约映射见 `docs/KG_SCHEMA.md`。

## 方法
1. **多格式语料加载**：JSON 结构未知时，遍历整个 JSON，找出最像段落列表的数组，再按键名族识别文本、ID、章节和来源字段；JATS XML 读取 article-meta 和 `sec/p`、图题、表题；Markdown 读取标题路径和 `[id]` 前缀；PDF 交给版面解析器。所有文件按 source_id、DOI、标题和文本分片重叠归并为来源，区分主文件、汇总索引和其他格式；只有一篇论文的多种格式时，提示没有跨篇证据。
2. **候选实体**：缩写定义（全称各词首字母覆盖缩写字母，或缩写字母按顺序出现在全称中）、化学式和组分、缩写词；并列出跨篇共有的表面形式，供 Agent 做对齐决定。
3. **证据绑定与校验**：段落重定位、逐字核验引文、自动选句、实体名称落地检查、头尾实体共现、数值核对、推测和转引检测、实例跨篇合并检测、重复节点、单篇证据约束。
4. **查询引擎**：邻域（多跳、方向、关系类型、来源）、按条件筛选边、按类型筛选节点、共享节点、最短路径、正则搜索；结果给出不确定的边。
5. **导出**：JSON、CSV、GraphML、Markdown、SVG/PNG；契约字段按英文词或中文词映射。

## 本地对照评测（可复现，不是平台成绩）

### 0. Agent 端到端对照：基础 Agent vs 加载本 Skill（`bench/agent_sim/`）
按题面复现运行约定：预算 64 次请求 / 900 s / 单次 16384 token（含思考），容器断网，模型 deepseek-v4.1-flash。语料是两篇 CC BY 4.0 开放获取的钙钛矿论文（JATS → JSON）。3 个案例分别是：
- sim-a：按题面"输入修订"的形态构造（manifest + 汇总索引 + primary/secondary JSON + 出版社 XML）；
- sim-b：Markdown + JSON 输入的别名对齐；
- sim-c：单篇 PDF，四类关系的三元组。

检查项是我们从原文核对出的关键数值、两篇覆盖、段落 ID 定位、推测性结论的标注、查询，以及对照器件不得合并。不是平台白板。

| 案例 | base 检查 | skill 检查 | base / skill 平均请求 | base / skill 平均用时 |
|---|---|---|---|---|
| sim-a 两篇 JSON 语料 | 12/20 | **20/20** | 56.5 / 41.0 | 813 s / 380 s |
| sim-b 别名对齐 | 16/16 | 16/16 | 62.0 / 30.0 | 803 s / 309 s |
| sim-c PDF 三元组 | 5/12 | **12/12** | 56.0 / 27.0 | 783 s / 251 s |
| **合计** | **33/48** | **48/48** | 58.2 / 32.7 | 800 s / 313 s |

- base 的 6 次里有 3 次触到预算上限（2 次用满 64 次请求、1 次超过 900 s），其中 2 次连 result.json 都没有写出；skill 的 6 次都没有触到上限。
- **研发过程中发现并修复的问题**：初版 skill 有 3/6 次运行失败，agent 读完全文后想一次构思整张图谱，单次回复的 16384 token 全部耗在思考上。修复办法是改成边读边写小分片（每次 read 约 12k 字符 → 一个分片），并支持紧凑写法和分片自动合并，之后 6/6 运行成功。两轮的完整数据和 trace 分析见 `bench/agent_sim/RESULTS.md`。
- 复现命令：`DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=... bench/agent_sim/run_matrix.sh deepseek-v4.1-flash 2 6 skill base`（模拟语料需先下载 JATS XML，见 `make_cases.py`）。


### 图谱层自检（`bench/kg_selftest.py`，不需要网络或 LaTeX）：54/54 PASS
在测试中生成两篇小论文的语料，有两套输入组合：manifest + 汇总索引 + 两篇主文件（JSON 键名不同）+ 第二篇的出版社 JATS XML；以及 Markdown + JSON。检查内容：
- 加载器：识别出 2 个来源；source_id 正确；XML 被识别为"同一篇的另一种格式"；索引文件被识别；第二篇的元数据不被根级覆盖；保留组织方的段落 ID；从 Markdown 的 `[id]` 前缀取 ID；`read` 跳过基金等尾部内容。
- 正确图谱：0 个 CHECK，status=success；英文和中文契约字段都填满；契约文件（含 GraphML）已复制；4 个查询的结果完全符合预期（含空结果）；所有证据核验通过；没有编造页码；导出齐全。
- 分片写法：同一份图谱改用紧凑键名、拆成两个分片来写（共享实体在两片中各定义一次，关系 id 冲突），合并后结果完全一致。
- 错误图谱，10 类错误全部被抓到：编造的实体、实例跨篇合并、共享节点缺 merge_basis、数值错误、推测证据标为 direct、跨篇拼接的边、不存在的段落、伪造的引文、头尾实体不在证据来源中、查询不足 3 个；status 自动降为 partial。
```bash
python3 bench/kg_selftest.py
```
### 解析层自检（PDF 输入时使用；`bench/make_hard_cases.py` + `bench/selftest.py`）：31/31 PASS

## 异常处理
- 材料缺失（manifest 列出了但找不到文件）、无法解析的文件、不支持的类型：load 输出 PROBLEM，并写入结果。
- 只有一篇论文的多种格式：提示没有跨篇证据，查询和对齐都按单篇处理。
- 同名但不同的实体：必须写 keep_separate；无法判断时写 undetermined。
- 证据冲突（同一篇内部或两篇之间）：两边都引用，写入 conflicts。
- 查询无结果：如实记录 no_result。
- 预算：load 立即写出草稿 result.json；build 每次都写出完整产物。

## 自查方法
build 打印统计行（节点和边的类型分布、共享节点、对齐、查询、证据核验数）和 CHECK / REVIEW / FIXED / QUERY 各行；`kg.md` 末尾有"核验"一节；`kg.py query` 可以对已构建的图谱随时追加查询。

## 局限
- 校验是规则式的：能保证"名称确实出现在原文、引文逐字、数值在证据中、不跨篇拼接"，不保证关系类型选得最恰当，也不保证抽取完整；完整性取决于 Agent 的阅读。
- 头尾实体共现检测按字符串匹配，代词和指代需要人工判断（只报 REVIEW）。
- 推测和转引的检测依赖词表和引用格式，可能漏报或误报。
- 不读取图像像素、补充材料和底层数据；行内公式按线性化文本处理。

## 复用
- `kg.py` 与学科无关；实体和关系类型可以扩展（未知类型只报 REVIEW）。
- `graph.json` 和 `graph.graphml` 可以作为增量更新的基础：保留原有 id，新增和合并的记录写在 alignment 中。
- 示例（示意，不是正式案例结果，取自 sim-a 的 skill 运行）：`examples/case.example.json`（输入）、`graph-part.example.json`（Agent 写的第一个分片）、`graph-align.example.json`（对齐与查询分片）、`kg.example.md`（图谱报告节选：来源、节点、边、跨篇对齐、查询）、`queries.example.md`、`kg_preview.example.svg`。

## 维护信息
版本 kg.py 1.0（2026-11）；PDF 解析层基于 scientific-pdf-parser v1.3（含阅读10、阅读15 的修复）。仓库：见 `GITHUB_URL.txt`。
