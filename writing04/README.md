# citation-sync-verified · 引用管理 Skill（写作04｜参考文献与引用管理）

从**一份稿件 + 一个文献库**出发，完成引用插入与定位、编号更新与交叉引用同步、文献去重与条目归并、格式转换与字段补齐、来源核验与一致性检查，交付**可继续编辑的修订稿**、**同步的参考文献表**和**每个引用点的匹配依据与改动记录**。

分工：Agent 负责需要理解的判断（哪句话需要来源、引哪一条、这条文献是否真的支持这句话、两条记录是不是同一篇）；脚本负责可以机械完成和验证的部分（解析各种文献格式、按规则去重、按首次出现重新编号、改写稿件中的标记、生成目标格式、检查和自检、记录每一步）。

## 四个问题，分别怎么解决

| 问题 | 基础 Agent 的典型做法 | 本 Skill |
|---|---|---|
| **挂得对** | 引用堆在段末；为没有引用的论断随手找一篇主题相近的文献，或干脆编一条 | load 逐句列出缺来源的论断句（归属提示语、他人的定量结论、句中出现文献库里的方法名如 U-Net / Dropout）和候选记录；Agent 逐句决定，`after` 可把引用挂到句内分句；段末堆引用报 `CLUSTER`；只能引用文献库里的记录，引不出来的写进 `evidence_insufficient`，进入人工确认清单 |
| **编得顺** | 手工改号，插入/删除/移动章节后正文与列表错位，[4-6] 之类的区间不展开 | 编号由脚本按首次出现顺序（含题注、附录）生成，正文标记与文献表一起重写，区间自动压缩；删除/移动章节后自动重排；build 重新读入输出稿件自检编号；LaTeX 改 `\cite` key 后编译并检查未定义引用 |
| **收得净** | 预印本和正式版、中英文题名各列一条；或者把同名作者同年的两篇误合并 | 去重规则 D1–D7（DOI、arXiv、PMID/ISBN、题名+第一作者、中英文题名对、预印本→正式版、近似题名）逐条写出依据；R1/R2 疑似对交给 Agent 决定；N1 同名作者同年不同题名永不合并；合并时只补空字段，冲突字段报告 |
| **对得上** | 文献表与文献库不一致没人发现；页码卷期缺失就凭记忆补；引了一篇和句子无关的文献 | 文献表每一条都与文献库比对（年份、卷期页、DOI、题名、第一作者），以文献库为准并记录；目标格式要求但记录缺少的字段留空并报告；不在文献库中的条目标为"无法核验"；每个引用点有核对结论（supports / partially_supports / does_not_support / contradicts / unrelated / cannot_verify）和依据，同语种时自动检查句子与记录摘要的词面重合 |

## 快速开始
```bash
C="python3 /skills/weekly-skill/scripts/cite.py"
$C load                        # 发现稿件与文献库 → 解析、去重、映射、问题清单、缺来源句 + 候选
$C read                        # 稿件逐句带 id 与已解析的引用；--library --abstracts 看文献库；--suggest 看候选
# 写 /app/work/cite/plan.json（格式见 SKILL.md）
$C build                       # 应用决定 → 重编号 → 格式化 → 改写稿件 → 检查/自检 → 导出 → result.json
$C check --online              # 可选：有网时用 Crossref 核对 DOI 与题名/年份
```
本地使用：加 `--work DIR --out DIR`，load 时加 `--input DIR --case DIR/case.json`。

依赖：python3 标准库。可选：LibreOffice（docx 的 PDF 预览）、LaTeX（latexmk / pdflatex / xelatex + bibtex，编译 .tex 并检查引用）、PyMuPDF 或 pdftotext（读取被引文献 PDF 的全文，用于核对）。

## 支持的输入与目标格式

- 稿件：`.docx`（zipfile + XML 原位修改，只改动引用标记和参考文献段落，其余段落、样式和 run 格式不变；上标引用保持上标）、`.tex`（`\cite` 系列命令、`thebibliography`、`\bibliography{}`）、`.md`、`.txt`。
- 文献库：BibTeX/BibLaTeX、RIS、EndNote（.enw）、PubMed（.nbib）、CNKI / NoteExpress / RefWorks 导出、CSL-JSON 或任意结构的 JSON、格式化的文献表文本；可以同时给多个文件。
- 引用体系：顺序编码 `[1]`、`[1,3-5]`、上标、`\cite{}`、著者-出版年（括号式与叙述式，中英文）。
- 目标格式：GB/T 7714-2015 顺序编码制 / 著者-出版年制、APA 7、IEEE、Vancouver；同时导出 BibTeX、RIS、CSL-JSON。格式映射表见 `docs/RULES.md` 第 4 节。

## 输出（`/app/output/`）

| 文件 | 内容 |
|---|---|
| `<稿件名>_revised.<原格式>` | 修订稿；md/txt 另有 `.docx` 副本，docx 在有 LibreOffice 时生成 PDF 预览，tex 生成 PDF 和编译日志 |
| `references_<style>.txt` | 目标格式的参考文献表 |
| `references.bib` / `.ris` / `.csl.json` | 被引文献的结构化导出（BibTeX 中的重音字母已转义） |
| `library_dedup.bib` | 去重后的完整文献库（含未被引用的记录） |
| `citation_map.csv` / `.jsonl` | 每个引用点一行：句子 id、所在章节、句子原文、记录、新编号/标签、原标记、改动（kept/inserted/removed）、核对结论、依据、是否在文献库中 |
| `numbering_map.json` | 每条文献的旧编号 → 新编号；被移出列表的条目 |
| `dedup_report.json` | 合并组、命中规则与依据、补全的字段、冲突字段、保持分开或待定的对 |
| `change_log.json` | 改动记录：插入/删除引用、文本编辑、重编号、合并、元数据更正、格式转换 |
| `quality.json` / `report.md` | 检查结果、覆盖情况、自检结果；人可读的报告 |
| `result.json` | `case_id`、`status`、全部 output_contract 字段（按字段名含义映射，中英文均可）、sources、change_records、manual_confirmation、uncertainties |

## 方法要点

- **去重**：规则表与优先级见 `docs/RULES.md` 第 2 节。稿件自己的文献表条目（M1、M2…）也参与去重，这样每个旧编号都能映射到文献库记录；映射不上就说明文献库里没有这条。
- **编号**：先建立"句子 → 引用点 → 记录"的模型，插入、删除、移动都在这个模型上做，最后一次性按文档顺序编号并重写；不在原文上做字符串替换，所以不会出现"改了一半"的编号。
- **docx 原位修改**：旧文本与新文本按词元比较，引用标记作为一个整体；只改变化的 run，新插入的标记复制相邻 run 的格式并按需设为上标。
- **核验**：词面重合只是提示；结论由 Agent 根据摘要或全文给出。断网时 DOI 只检查格式，不声称已核验存在性。
- **不编造**：不新增文献库以外的文献；缺失字段不补写；文献表中无法核验的条目如实列出。

## 自查方法
```bash
python3 bench/cite_selftest.py            # 57 项：解析、去重规则、标记识别、分句、格式、md/docx/tex 端到端
```

## 本地对照（基础 Agent vs 加载本 Skill）

自建的 3 个模拟案例（Markdown 稿 GB/T 重编号与核对、中文 Word 稿删除/移动章节与上标、顺序编码改 APA 著者-出版年），deepseek-v4.1-flash，预算与题面相同（64 次请求 / 900 s / 16384 token），v1.1 代码，base 与 skill 同一批次（2026-11-30）、每种条件 2 次、同一检查脚本：

| | base | 加载本 Skill |
|---|---|---|
| 检查项通过 | 52/64（sim-c 一次只有 2/11：没有交出改写后的稿件和 APA 文献表） | **64/64** |
| 典型失败 | 文献表没有 [J]/[C] 类型码和大写姓（GB/T）、悬空引用 [11]、正文仍是数字引用、同一作者同年未加 a/b | — |
| 平均请求数 | 54.2（2 次用满 64 次） | **25.8** |
| 平均用时 | 707 s | **238 s** |

逐次记录、检查项定义、历史各轮和局限见 `bench/agent_sim/RESULTS.md`，`bench/agent_sim/run_matrix.sh` 可复现。这些是自建的模拟案例和打分脚本，不是组织方的正式案例或白板。

## 目录
```
SKILL.md                    Agent 使用说明（触发描述、工作流、plan.json 格式、判断规则）
scripts/cite.py             load / read / build / check
scripts/citelib/bibio.py    文献格式读写（BibTeX、RIS、EndNote、MEDLINE、CNKI/NoteExpress、CSL-JSON、格式化文献表）
scripts/citelib/dedup.py    去重规则与记录合并
scripts/citelib/manuscript.py  稿件读写（md/tex/docx）、引用标记识别、分句
scripts/citelib/styles.py   目标格式与正文标记
scripts/citelib/caseio.py   case.json / output_contract 处理（来自本作者阅读系列作品）
docs/RULES.md               去重、放置与编号、格式映射、检查项
examples/                   最小调用示例（示意，不是正式案例结果）
bench/cite_selftest.py      规则自测
bench/agent_sim/            本地对照模拟：案例生成、harness、打分脚本与结果
```

## 适用范围与限制

- 适用于中英文稿件；GB/T 7714 著者-出版年制的中文文献按 Unicode 顺序排在西文之前（没有拼音排序库，需要按拼音排序时人工调整）。
- 论断句识别和候选记录是启发式提示，可能漏报（尤其是没有提示语的中文句子）；最终判断由 Agent 做。
- 跨语种（中文句子 + 英文摘要）不做词面重合检查，只依赖 Agent 的核对结论。
- docx：文本框、脚注、尾注中的引用不处理；域代码（EndNote/Zotero 插件生成的 CITATION 域）中的引用按显示文本处理，不更新域代码本身。
- 页码、卷期、出版地等缺失字段不会补写；文献表中给出、文献库缺少的字段会被采用，并列入人工确认项。
- DOI 在线核验需要网络；断网时只检查格式。

## 维护

- 版本：cite.py 1.2（2026-12-01）。
  - 1.2：report.md 的 Open items 与 result.json 一致——分为必须修的 CHECK、文献库中没有支持记录的论断（列出句子与原因）、无法核验的条目、需作者确认、其他不确定项，不再在仍有待确认项时写"none"；`merge` / `keep_separate` 可带 `basis`，合并理由写进 report.md 与 dedup_report.json；已由 agent 决定合并或分开的疑似重复不再列为待复核；同一组的合并规则与不确定项去重；没有 LibreOffice 时 build 用 PyMuPDF 生成同内容的 PDF/PNG 文字版预览（md 与 docx 稿件）。
  - 1.1：上标幂次（m²、10⁵、R² = …）、区间 [0, 1]、张量形状不再识别为引用；"名词（年份）"不再识别为叙述式引用（中文人名 2–3 字或带"等"）；正文中以普通段落写的"参考文献/References"（Word 加粗、纯文本稿）也能识别为文献表标题；"把 IEEE 改为 APA"这类任务取转换目标而不是当前格式；NoteExpress/EndNote 标签不再子串误配（Publisher→期号、Start Page→类型）；`\url`、`\kappa` 等 LaTeX 命令不再被当作重音；格式化文献条目解析：GB/T 首字母缩写作者、Nature 格式、DOI 中的数字不再当页码、APA 的 et al.；机构作者 `{World Health Organization}` 整体保留；带 arXiv 号的会议/期刊正式版不再算预印本；契约中"未核验/编造/悬空"类字段不再填入全部有效文献，`*_path` 字段给路径、`*_bibtex` 给 BibTeX 导出、`deliverables` 给输出清单；平铺写法的契约（含 `result` 字段）不再解析成零个字段；SKILL.md 明确不要创建 /app/submission、build 后不要手工重写 result.json。自测 56 → 66 项。
- 1.0（2026-11）。新增格式：在 `citelib/styles.py` 中加一个 `fmt_*` 函数并登记到 `STYLES` 与 `format_ref`；新增去重规则：改 `citelib/dedup.py` 的 `compare` 并同步 `docs/RULES.md`。
- 问题与改进：GitHub 仓库 issue（链接见 `GITHUB_URL.txt`）。

示例与测试中的文献元数据来自公开的出版信息（论文题名、作者、卷期页、DOI）；摘要文字是为测试写的简短转述，不是原文摘要；稿件文本是为测试写的。
