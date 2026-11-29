# paper-structured-notes · 论文结构化笔记 Skill（阅读10｜文献总结与结构化笔记）

把一篇论文 PDF 变成**与原文章节对齐、字段齐全、每条可回链原文**的笔记：

- **论文卡片**：研究问题、贡献、数据/材料、方法与条件、主要发现（带数值、对比对象和条件）、结论、局限（标明作者自述还是推断）、后续方向。字段统一，便于多篇论文并排比较。
- **章节笔记**：以论文自己的章节树为骨架，顺序与原文一致，记录每节在论证中的作用、2–5 条要点，以及与下一节的承接。
- **知识点**：概念、方法、数据集、指标、变量、材料，处理了同义词和缩写，并去重。
- **来源回链**：每条笔记都带锚点 `页码 · 块id · bbox · 逐字引文`。笔记里的每个数值都由脚本与所引原文逐一核对。

输出 `notes.md`（人读）、`notes.jsonl`（每行一条可检索记录）、`knowledge.csv`，以及保留全部 output_contract 字段的 `result.json`。

## 为什么需要它（基础 Agent 的典型失败）

基础 Agent 直接读 PDF 写笔记时，常见下面几类问题，本 Skill 分别用脚本兜住：

| 问题 | 表现 | 本 Skill 的做法 |
|---|---|---|
| 对不上 | 套用"背景/方法/结果/结论"的通用摘要模板，跳过或合并原文章节；双栏 PDF 用 `pdftotext` 读成串栏文本 | 版面解析还原阅读顺序和章节树，brief 按原文章节输出；build 检查每个顶层章节都有笔记，并按原文顺序重排 |
| 留不住 | 漏掉数据规模、训练条件、显著性这类让结论成立的前提，局限一笔带过 | 卡片的必填字段由脚本检查；brief 给出每个字段的候选证据段落（含"局限""未来工作"类句子） |
| 找不回 | 只写"见第 3 节"，或者给出的引文是改写过的 | 锚点精确到块 id 和 bbox；引文逐字核验，不对就换成所引块中最接近的原句；中文笔记只需给一个英文关键短语，脚本自动扩展成整句 |
| 数值错 | 单位换算（4.5 million 写成 450 万）、抄错表格数字、把摘要和正文里不一致的数值混用 | 笔记中的每个数都与锚点原文比对，不在就报 CHECK，并指出它实际出现在哪个块 |
| 用不上 | 一段 Markdown，无法检索、比较或增量更新 | 字段固定的 JSON/JSONL/CSV，知识点去重并带别名，契约字段按名称自动映射 |

## 快速开始

```bash
S=/skills/weekly-skill/scripts
python3 $S/run_case.py                 # 读 /input/case.json，解析 PDF，写草稿 result.json
python3 $S/notes.py brief              # 按原文章节通读（带块 id），--part 2 继续
# Agent 按 SKILL.md 写 /app/work/notes.json（可拆成 notes.json + notes-2.json）
python3 $S/notes.py build              # 锚点解析/引文核验/数值核对/覆盖检查 → notes.md/jsonl/csv → finalize → result.json
```
本地使用（不在评测容器里）时：`run_case.py --case 路径/case.json --out out --work work`，之后的命令加 `--state work/pdfdoc_state.json`。

## 依赖（全部可选，自动探测）
python3 标准库即可运行。有 PyMuPDF（推荐）、pdfplumber、poppler-utils（pdftotext、pdftoppm）、tesseract（含 chi_sim）、Pillow 时自动使用：PyMuPDF/pdfplumber 提供文字层与版面，tesseract 负责扫描件 OCR，Pillow 生成预览图和裁剪图。

## 输出

| 路径 | 内容 |
|---|---|
| `/app/output/result.json` | 全部契约字段与 case_id、status、status_reason、证据、不确定项、修改记录 |
| `/app/output/notes/notes.md`（根目录另存 `notes.md`） | 卡片表 + 逐节笔记 + 知识点表 + 未报告/不确定/冲突 + 核验统计 |
| `/app/output/notes/notes.json` | 完整结构，每个锚点补全为 `{block, page, bbox, section, quote, quote_check}` |
| `/app/output/notes/notes.jsonl` | 每行一条：`{id, paper, kind, field, section, section_title, text, anchors, pages}` |
| `/app/output/notes/knowledge.csv` | `term, type, definition, aliases, pages, blocks, quote` |
| `/app/output/parsed/` | 版面解析：`document.md`（带 `<!-- 块id 页 [bbox] 类型 -->` 锚点）、`document.json`、`parse_report.md`、表格 CSV/HTML、截图 |

字段字典、锚点格式、检查规则和契约映射见 `docs/NOTES_SCHEMA.md`；解析层的字段见 `docs/OUTPUT_SCHEMA.md`。

## 方法

1. **版面解析**（`scripts/pdfdoc/`，沿用并改进自本作者的阅读01 Skill）：处理阅读顺序（双栏/多栏/跨栏/跨页续接）、章节树（数字、罗马数字、中文编号）、表格单元格（跨行跨列、续表、图片表格 OCR）、公式编号、脚注、参考文献；去除页眉页脚。扫描件按页选择 OCR 语言。本题新增：拒绝"表 1 列出了…"这类中文正文中的引用被误识别为表题（以前会导致真正的表被当作续表）；契约文件名支持 `.jsonl/.bib/.ris`。
2. **brief**（`notes.py brief`）：按原文章节树输出全文（每段带块 id），每部分约 22k 字符；全文超过 3 部分时降为每段的首句、含数值或线索词的句子和末句。为每个卡片字段给出候选段落，规则是线索词正则加章节角色先验（例如局限优先取 Limitations/Discussion 节）。提取"全称 (ABBR)"和"中文全称（ABBR）"形式的缩写定义。参考文献之后的顶层章节视为附录，不要求覆盖。
3. **build**（`notes.py build`）：
   - 解析锚点：块 id 或对象 id 换算成页码、bbox 和所属章节；
   - 引文：逐字核验（精确匹配 / 忽略空白标点 / 按省略号分段），短关键短语扩展为整句；没给引文时按词和数值重叠选句，表格选数值匹配的行；
   - 数值核对：识别千分位、薄空格分隔、英文数词（twelve）和中文数字（三次）的等价写法；
   - 覆盖检查、卡片必填项、知识点去重（含别名）；
   - 渲染输出，按名称映射契约字段（英文词或中文词，例如 `main_results`、`研究问题`、`来源`），复制契约要求的文件，调用 finalize 生成 result.json。

## 本地对照评测（可复现，不是平台成绩）

### 0. Agent 端到端对照：基础 Agent vs 加载本 Skill（`bench/agent_sim/`）

`bench/agent_sim/` 按题面复现运行约定：Skill 只读挂载，输入为 `/input/case.json` + `task.md`，预算 64 次请求 / 900 s / 16384 token，容器断网。3 个模拟案例使用 arXiv 公开论文，题型和契约字段名各不相同：sim-a 完整笔记、sim-b 一页纸笔记（要求三条主要结果、两条局限、一条延伸）、sim-c 卡片加可检索知识点。检查项是我们从原文核对出的关键数值、条目数量、章节覆盖和锚点数量，不是平台白板。

**对照（2026-11-29，deepseek-v4.1-flash，同一案例、同一预算，每种条件 2 次）**

| 案例 | 条件 | 内容检查 | 平均请求数 | 平均用时 | 首次写出 result.json | 用满 64 次请求 |
|---|---|---|---|---|---|---|
| sim-a 完整笔记 | base | 94% | 59.0 | 653 s | 约 430 s | 1/2 |
| | **skill** | **100%** | **18.5** | **182 s** | **约 12 s** | 0/2 |
| sim-b 一页纸笔记 | base | 94% | 64.0 | 886 s | 190–612 s | 2/2 |
| | **skill** | **100%** | **33.5** | **328 s** | **约 15 s** | 0/2 |
| sim-c 卡片加知识点 | base | 100% | 61.5 | 763 s | 530–650 s | 1/2 |
| | **skill** | **100%** | **34.0** | **338 s** | **约 11 s** | 0/2 |

结论：
- **质量**：base 漏掉的检查项都是锚点数量不够，也就是笔记没有指回原文段落；skill 的每条笔记都带核验过的锚点（每次运行 100–200 个）。
- **效率**：skill 平均请求数减少 45%–69%，用时缩短 56%–72%，6 次运行都没有用满预算；base 的 6 次里有 4 次用满了 64 次请求，sim-b 的两次接近 900 s 上限。
- **稳健性**：skill 约 12 s 就写出合规的草稿 result.json，base 要 190–650 s，中途被打断时 base 手里没有可交付的结果。

逐次明细、trace 分析和早期版本的数据见 `bench/agent_sim/RESULTS.md`。复现命令：`DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=... bench/agent_sim/run_matrix.sh deepseek-v4.1-flash 2 6 skill base`。

### 1. 笔记层自检（`bench/make_notes_cases.py` + `bench/notes_selftest.py`）
用 xelatex 生成两篇标准答案已知的论文：中文双栏材料学论文（摘要无编号，含"中文全称（ABBR）"缩写、表格和作者自述的局限），以及英文双栏 GNN 论文（References 之后有附录）。检查内容：
- brief 的必须覆盖章节、缩写和局限/后续方向候选；
- 正确笔记：0 个 CHECK、status=success、契约字段全部填写（含中文字段名）、契约文件已复制、所有锚点已核验、表格锚点引用的是数值所在的行、关键短语已扩展；
- 9 类错误笔记都被抓到：错的数值、原文没有的数值、缺章节、重复知识点、缺卡片字段、不存在的锚点、伪造的引文、章节乱序、status 自动降级。
```bash
python3 bench/make_notes_cases.py /tmp/nc && python3 bench/notes_selftest.py /tmp/nc     # 48/48 PASS
```

### 2. 解析层自检（`bench/make_hard_cases.py` + `bench/selftest.py`）
跨行表、换行单元格、无题注表、跨页续表、图片表格、中文无"摘要"标签、单页页眉、扫描件混合语言、作者网格与脚注：31/31 PASS（本题修改解析层后重新跑过，无回退）。

## 异常处理
- 加密或损坏的 PDF：run_case 输出 FAILED 及原因，status=failed，写明需要人工提供可读文件。
- 扫描件：自动按页 OCR；brief 和 parse_report 中标出 OCR 页和置信度；笔记的不确定项里注明"OCR 文本未与图像逐字核对"。局部复核用 `query.py ocr`。
- 超长论文：brief 自动降为关键句，`--section` 查看某节全文；notes 可以拆成多个文件写。
- 多篇论文：`notes.json` 写成 `{"papers": [...]}`，锚点在对应文件中解析，对比结果写在 `fields`。
- 预算不足：run_case 立即写出草稿 result.json，build 每次都完整写出全部产物，任何时刻停下都有诚实的 partial 结果。

## 自查方法
build 打印 `notes:` 统计行（章节覆盖、锚点核验数、数值命中数），以及 `CHECK`（必须修）、`FIXED`（已自动修）、`REVIEW`（建议看一眼）三类提示。`notes.md` 末尾有"覆盖与核验"一节。`python3 notes.py check` 只做校验，不写文件。

## 局限
- 数值核对只检查"笔记里的数是否出现在所引原文"，不检查语义：同一个数在原文里另有含义时（例如 3.5 days 与 3.5 BLEU）无法区分。
- 自动选句依据词和数值的重叠；中英跨语言且没有给关键短语时可能选偏，这种情况会提示核对。
- 卡片候选来自线索词和章节角色先验，只是阅读起点，不是答案。
- 笔记的概括和判断由 Agent 撰写，脚本只核对锚点、引文和数值，不评价概括是否到位。
- 版面解析的已知边界见阅读01 的说明：复杂公式只做线性化，图内文字依赖文字层。

## 复用
- 字段模板固定在 `docs/NOTES_SCHEMA.md`，`notes.jsonl` 可以直接导入检索库或表格，多篇论文的卡片可以并排比较。
- 解析层 `scripts/pdfdoc/` 可以单独用于其他阅读任务（翻译、问答、知识图谱）。
- 示例（示意，不是正式案例结果）：`examples/case.example.json`、`examples/notes.example.json`、`examples/notes.example.md`、`examples/notes.example.jsonl.txt`（JSONL 内容）、`examples/result.example.json`。

## 维护信息
版本 notes.py 1.0（2026-11）；解析层基于 scientific-pdf-parser v1.3 并加入本题修复。仓库：见 `GITHUB_URL.txt`。问题反馈请在 GitHub 仓库提 issue。
