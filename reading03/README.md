# paper-translation-verified · 论文翻译与核验 Skill（阅读03｜文献翻译）

把一篇论文（或任务指定的章节、页码区间）译成**段落级双语对照**，并让每一段都可以核验：

- **段落全**：段号就是原文块 id（带页码和 bbox），跨栏、跨页续接的段落先合并再翻译，build 逐段检查覆盖，不漏段、不重复、不错位。
- **术语稳**：case 给定的术语表（任务文字、case.json 或 /input 文件）自动锁定，Agent 补充领域术语；**每一段**都检查锁定译名，`glossary.csv` 统计每个术语是否全文一致。
- **关系准**：逐段核对数字（兼容千分位、英文数词、中文数字）、单位、引用标记 `[12]`、图表公式编号、带数字的模型或数据集名、否定词、数量上下限、可能性和近似词，以及表头单元格数。
- **可核验**：`alignment.jsonl` 每段都给出原文、译文、定位、核验结果和译者注；`qa_checklist.md` 列出需要人工确认的项目。

## 为什么需要它（基础 Agent 的典型失败）

| 问题 | 基础 Agent 的表现 | 本 Skill 的做法 |
|---|---|---|
| 漏译、重复 | 一次性输出长文时，跳过跨页的半段、把两段合成一句，或在输出上限处截断 | 版面解析还原阅读顺序，并合并跨栏、跨页的段落；按约 7000 字符一批，逐批落盘；build 按段号检查覆盖 |
| 术语漂移 | 同一术语前后译名不同（自注意力 / 自我注意 / 自关注），术语表只写在提示里 | 术语表以文件形式锁定，每段都检查，违反就报 CHECK；每批只提示本批用到的术语 |
| 数字、引用被改 | 4.5 million 换算成"450 万"，`[35, 2, 5]` 被删掉或改写，P100 被意译 | 数字、引用标记和标识符逐个比对，不符就报 CHECK |
| 否定和限定丢失 | without / at least / only 在润色时丢掉，意思反转 | 否定和数量上下限报 CHECK，可能性、近似、唯一性报 REVIEW |
| 无法回查 | 只有一整块中文，看不出哪句对应哪段 | 双语逐段对照，段号对应原文块（页码 + bbox），附译者注 |

## 快速开始
```bash
S=/skills/weekly-skill/scripts
python3 $S/run_case.py                         # 解析 PDF，写草稿 result.json
python3 $S/translate.py init [--sections Abstract,1,2]   # 分段 + 候选术语 + 批次计划
# 写 /app/work/tr/glossary.json，然后：
python3 $S/translate.py next                   # 第 1 批
# 写 /app/work/tr/batch-01.md（### 段号 + 译文），然后：
python3 $S/translate.py save /app/work/tr/batch-01.md   # 核验本批并打印下一批，如此循环
python3 $S/translate.py build                  # 全局核验 → 输出 → 契约映射 → finalize
```
本地使用（不在评测容器里）时：`run_case.py --case 路径/case.json --out out --work work`，之后的命令加 `--state work/pdfdoc_state.json`。

## 依赖（全部可选，自动探测）
python3 标准库即可运行。有 PyMuPDF（推荐）、pdfplumber、poppler-utils、tesseract（含 chi_sim）、Pillow 时自动使用。

## 输出
| 路径 | 内容 |
|---|---|
| `/app/output/result.json` | 全部契约字段与 case_id、status、status_reason、不确定项、修改记录 |
| `/app/output/translation/bilingual.md` | 逐段双语对照：`[段号 · 页码 · 类型]`、原文、译文、⚠ 核验项、【译注】；末尾列出保留原文的内容 |
| `/app/output/translation/translation.md` | 纯译文：保留标题层级，表头为表格，公式原样插回，每段后注明段号 |
| `/app/output/translation/alignment.jsonl` | 每行一段：原文、译文、页码、bbox、块 id、核验结果、状态 |
| `/app/output/translation/glossary.csv` | 术语、译名、来源（case/agent）、出现段数、一致性 |
| `/app/output/translation/qa_checklist.md`、`qa_report.json` | 需要人工确认的清单与统计 |
| `/app/output/parsed/` | 版面解析：带块锚点的 `document.md`、`document.json`、`parse_report.md`、表格、截图 |

分段规则、术语表格式、核验规则表和契约映射见 `docs/TRANSLATION_SCHEMA.md`；解析层字段见 `docs/OUTPUT_SCHEMA.md`。

## 方法
1. **版面解析**（`scripts/pdfdoc/`，来自本作者的阅读01 和阅读10 Skill）：阅读顺序、章节树、表格单元格、公式编号、脚注、参考文献，去除页眉页脚；扫描件按页选择语言做 OCR。
2. **分段**（`translate.py init`）：按阅读顺序取标题、章节标题、摘要、段落、列表项、脚注、图表题注和表头；用 `continues` 链把跨栏、跨页的半段合成一段；公式、参考文献、作者与单位保留原文并记录在清单中。支持按章节或页码限定范围。翻译方向按任务文字判断，判断不出时按原文语言选。
3. **术语**：读入 case 给定的术语表；自动抽取候选术语，包括"全称 (ABBR)"形式的缩写定义、多次出现的 2–3 词术语（中间带虚词的会排除）、标题和题注中的术语、全大写缩写；中文原文抽取高频 4–6 字词。Agent 选定后写成 glossary.json。
4. **逐批翻译与即时核验**（`next` / `save`）：每批约 7000 字符，只附本批用到的术语和上一段的译文作为上下文，并给出每段需要保留的元素；save 当场核验并打印下一批，所以每批只需 1 次调用。
5. **build**：全局核验（覆盖、术语一致性、重复译文），渲染 5 种输出，映射契约字段（英文或中文字段名，按契约声明的类型给字符串或列表），复制契约要求的文件，调用 finalize。

## 本地对照评测（可复现，不是平台成绩）

### 0. Agent 端到端对照：基础 Agent vs 加载本 Skill（`bench/agent_sim/`）
按题面复现运行约定：Skill 只读挂载，预算 64 次请求 / 900 s / 16384 token，容器断网，模型 deepseek-v4.1-flash。3 个模拟案例分别是：英译中带给定术语表（Attention 摘要与第 1–3 节）、中译英全文（合成的中文材料学论文）、长文分段翻译（ResNet 摘要与第 1–3 节，约 1.7 万字符）。检查项是我们从原文核对出的引用标记、数字、术语、否定、标题与题注、段落定位，只统计中文上下文中的引用和数字，所以回显的原文不算已翻译。不是平台白板。

| 案例 | 条件 | 内容检查 | 平均请求数 | 平均用时 |
|---|---|---|---|---|
| sim-a 英译中 + 给定术语表 | base | 90% | 54.5 | 620 s |
| | **skill** | **100%** | **28.0** | **234 s** |
| sim-b 中译英全文 | base | 89% | 59.5 | 699 s |
| | **skill** | **100%** | **29.5** | **217 s** |
| sim-c 长文分段 | base | 89% | 58.0 | 652 s |
| | **skill** | **100%** | **27.0** | **213 s** |

- skill 的 6 次运行全部是段落 100% 覆盖（57/57、20/20、56/56），遗留 CHECK 为 0，术语表 27–38 个术语**全文一致**。每次运行中途 save 都抓到过 1–3 处问题（数字、引用、术语或否定），Agent 都在下一批中改正了。
- base 的 6 次都缺段落级定位（整块译文，无法逐段回查）；请求数约为 skill 的 2 倍，用时约为 3 倍，有 1 次用满了 64 次请求。
- 逐次明细见 `bench/agent_sim/RESULTS.md`。复现命令：`DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=... bench/agent_sim/run_matrix.sh deepseek-v4.1-flash 2 6 skill base`。


### 翻译层自检（`bench/make_trans_cases.py` + `bench/trans_selftest.py`）：82/82 PASS
- **单元测试**：20 条核验规则，每条都验证"正确译文不报、错误译文必报"，涵盖数字、编造数字、英文数词、千分位、引用、标识符、否定、上下限、可能性、近似、唯一性、图表编号、未翻译、漏译、序数、作者名、中译英各项、术语表、表头单元格，以及从任务文字中解析术语表。
- **端到端测试**：用 xelatex 合成两篇论文，英文 GNN 论文做英译中、中文电解质论文做中译英，各走一遍 run_case → init → save → build。期望结果：方向识别正确、参考文献保留原文、0 个 CHECK、status=success、契约字段全部填写（含中文字段名）、契约文件已复制、对齐记录逐段带定位、译文保留标题层级。然后用改坏的批次（改数字、删否定或上限、违反术语表、漏一段）验证每一项都被抓到，并且 status 降为 partial。
```bash
python3 bench/make_trans_cases.py /tmp/tc && python3 bench/trans_selftest.py /tmp/tc
```
### 解析层自检（`bench/make_hard_cases.py` + `bench/selftest.py`）：31/31 PASS

## 异常处理
- 加密或损坏的 PDF：run_case 输出 FAILED，status=failed，并说明需要可读文件。
- 扫描件或 OCR：逐页 OCR，parse_report 标出置信度；译者注和 uncertainties 中注明"OCR 文本未逐字核对"；局部复核用 `query.py ocr`。
- 残缺或乱码段：写 `[未译] 原因`，列入 untranslated 和核验清单。
- 预算不足：每批 save 时进度都会落盘；随时可以 build 得到诚实的 partial 结果，未译段落逐一列出。
- 多份材料：段号加文件名前缀，按文件分别对照。

## 自查方法
save 会打印本批的 `CHECK` / `REVIEW` 和进度；build 打印 `translation:` 统计行（覆盖、术语一致、CHECK/REVIEW 数），并生成 `qa_checklist.md`。`translate.py status` 查看还剩哪些段未译。

## 局限
- 核验是规则式的：能发现数字、引用、名称、否定、限定和术语这类"硬"错误，不评价译文是否流畅，也不评价意译是否到位；这些留在 REVIEW 和人工确认清单里。
- 否定和限定按词表匹配：语义上等价但没有用到列表中的词时可能误报（报 REVIEW 或 CHECK，Agent 可以确认后保留）。
- 行内公式按文字层线性化，复杂符号以原文为准；行间公式不翻译。
- 合并跨栏、跨页段落依赖解析层的续接判断；判断不出的半段会单独成段（不会漏译，但可能被拆成两段）。

## 复用
- `translate.py` 不依赖学科，换一篇论文只需更换术语表；`glossary.csv` 可以作为下一篇的给定术语表（放进 /input 或通过 `--glossary` 传入）。
- `alignment.jsonl` 可以直接用于翻译记忆或人工校对工具。
- 示例（示意，不是正式案例结果，取自本地模拟中 sim-a 的 skill 运行）：`examples/case.example.json`（输入）、`batch.example.md`（Agent 写的批次文件）、`bilingual.example.md`（双语对照节选）、`alignment.example.jsonl.txt`（逐段对齐，JSONL 内容）、`glossary.example.csv`、`qa_checklist.example.md`。

## 维护信息
版本 translate.py 1.0（2026-11）；解析层基于 scientific-pdf-parser v1.3，并含阅读10 的修复（中文正文中的"表 N 列出…"不再被当作表题）。仓库：见 `GITHUB_URL.txt`。
