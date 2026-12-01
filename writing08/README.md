# intro-related-work-grounded · 引言与相关工作写作 Skill（写作08｜引言与相关工作写作）

从**相关文献库**（BibTeX/RIS/EndNote/CNKI/CSL-JSON 或任意结构的论文 JSON 列表、PDF 全文、阅读笔记）和**本文材料**（方法说明、结果表、草稿）出发，写出背景、相关工作、研究空白、贡献四个部分齐全的引言，**每个关于他人工作的论断都绑定到该文献证据卡中的原句**，每个关于本文的数字都来自本文材料。

分工：Agent 负责组织论证和写作；脚本负责建证据卡、编号本文事实、核对论断/数字/空白/贡献、格式化引用、导出证据映射与比较矩阵。

## 四个问题，分别怎么解决

| 问题 | 基础 Agent 的典型做法 | 本 Skill |
|---|---|---|
| **立得住** | "近年来受到广泛关注""具有重要意义"式空转开头 | 空话式背景报 REVIEW；SKILL.md 要求背景写具体问题和技术约束，并用已引工作的证据支撑 |
| **分得清** | 逐篇摘要拼接（"X et al. proposed… Y et al. proposed…"） | `groups`（名称、比较维度、成员、依据）显式给出分组；超过 60% 的句子以作者名开头时报"逐篇罗列"；分组内不足两篇、分组文献未在正文引用都报 REVIEW；输出文献 × 维度的比较矩阵 |
| **说得实** | 研究空白凭空断言；转述与原文不符；凭记忆补充文献库里没有的细节 | 每句关于他人工作的论断后写证据编号 `{{key#a2}}`，指向该文献卡中的原句；数字必须出现在所引文献的证据中（CHECK）；研究空白必须引用已引工作的 limitation 类证据；只有题名的文献被标出，不能转述其结论 |
| **对得上** | 引用文献库以外的文献；贡献夸大适用范围；贡献中的数字与结果表不一致 | 只能引用证据卡中的 key（CHECK）；贡献必须绑定本文证据 `{{O2#s3}}`，数字必须出现在本文材料中（CHECK）；修订草稿时报告被删除/新增的引用、草稿中不在文献库的引用；引用格式与参考文献表按目标规范生成（GB/T 7714、APA、IEEE、Vancouver），缺失字段不补写 |

## 快速开始
```bash
K="python3 /skills/weekly-skill/scripts/introkit.py"
$K load                 # 证据卡（KEY#a1 …）+ 本文事实（O1#s3 …）
$K read --cards         # --own 看本文材料，--find "words" 检索
# 写 /app/work/intro/intro.md：[@key] 引用 + {{key#a2}} 证据 + {{O1#s3}} 本文证据 + {{JUDGE}} 作者判断
$K build                # 渲染引用、核对、导出 → result.json
```
本地使用：加 `--work DIR --out DIR`，load 时加 `--input DIR --case DIR/case.json`。依赖：python3 标准库；可选：PyMuPDF（读取 PDF 全文、生成 PDF/PNG 预览）、pdftotext / pdftoppm（poppler）、LibreOffice（有则用它把 .docx 转为 PDF）。缺少可选依赖时对应输出跳过，并在 result.json 中列出实际生成的文件。

## 输出（`/app/output/`）

| 文件 | 内容 |
|---|---|
| `introduction.md` / `.docx`（可选 `.tex` + `references.bib`） | 成稿与参考文献表（可继续编辑） |
| `introduction.pdf` / `introduction_preview-*.png` | 渲染预览：有 LibreOffice 时由 .docx 转换，否则用 PyMuPDF 排版（中文用 MuPDF 内置字体） |
| `verification.md` | 人可读的逐句核对表：论断 → 引用 → 证据原句；空白 ← 已引工作的局限；贡献 ← 本文证据 |
| `references_<style>.txt` | 参考文献表 |
| `evidence_map.jsonl` | 每句：所在部分、引用、证据原句及来源、作者判断标记、问题 |
| `related_work_matrix.csv` | 文献 × 比较维度、所属分组、用到的证据编号 |
| `contribution_map.json` | 每条贡献 → 本文证据 |
| `changes_vs_draft.md/.json` | 有草稿时：删除/新增的引用、草稿中不在文献库的引用、逐句差异 |
| `quality.json` / `result.json` | 检查结果、统计；全部 output_contract 字段（按字段名含义映射，中英文均可） |

## 方法要点

- **证据卡**：摘要逐句、JSON 字段（findings/limitations…）逐句、全文中的方法/结果/局限句、阅读笔记逐句，每句标注 method / result / limitation / context（局限按 however/only/fixed/must be chosen/approximation error/仅/无法/依赖… 识别）。
- **证据绑定**：证据编号写在句子里，build 时移除；`evidence_map.jsonl` 保留"句子 → 引用 → 证据原句"的对应，审稿人可以逐句核对。
- **数字核对**：关于他人工作的句子，其数字必须出现在所引文献的证据或元数据中；关于本文的句子，其数字必须出现在本文材料中（草稿不算来源）。
- **研究空白**：空白部分的句子需要引用 limitation 类证据，或标为 `{{JUDGE}}`；全部空白句都没有局限证据时报 REVIEW。

## 自查方法
```bash
python3 bench/intro_selftest.py     # 27 项：证据卡、锚点、数字核对、空白/贡献/分组规则、草稿差异、契约文件、语言与格式、预览
```

## 本地对照（基础 Agent vs 加载本 Skill）

自建的 3 个模拟案例（英文引言、中文引言、重写逐篇罗列的相关工作草稿），deepseek-v4.1-flash，预算与题面相同（64 次请求 / 900 s / 16384 token），v3 代码，base 与 skill 同一批次、每种条件 2 次、同一检查脚本：

| | base | 加载本 Skill |
|---|---|---|
| 检查项通过 | 53/62 | **62/62** |
| 参考文献表不可用（未生成 / 含库外文献 / 留着原始标记） | 4 次 | 0 次 |
| 正文出现材料之外的数字 | 3 次 | 0 次 |
| 相关工作逐篇罗列 | 2 次 | 0 次 |
| 平均请求数 | 51.3（2 次用满 64 次） | **27.8** |
| 平均用时 | 655 s | **263 s** |
| 平均输入 token | 2.83 M | **0.91 M** |

逐次记录、检查项定义、历史版本和局限见 `bench/agent_sim/RESULTS.md`；用 `bench/agent_sim/run_matrix.sh` 可复现。这些是自建的模拟案例和打分脚本，不是组织方的正式案例或白板。

**和现有做法的边界**：通用对话模型直接写引言时，引用、数字和"某文献的局限"都来自模型记忆或自由转述，无法逐句回到原文（上表 base 的失败即此类）；文献管理工具的综述草稿功能能管理条目和格式，但不检查"这句话是否是该文献说过的"、空白是否由已引文献推出、贡献数字是否与本文结果一致。本 Skill 不替 Agent 写作，只把这三类核对变成脚本可执行的检查，并把核对记录作为交付物。它不判断转述在语义上是否完全准确（见下方限制）。

## 目录
```
SKILL.md                    Agent 使用说明
scripts/introkit.py         load / read / build
scripts/ilib/               文献格式读写、去重、格式化、docx 写出、契约处理（本作者在其他文献类 Skill 中共用的模块）
docs/RULES.md               证据卡、核对与提示规则
examples/                   最小调用示例（示意，不是正式案例结果）
bench/intro_selftest.py     规则自测
bench/agent_sim/            本地对照模拟
```

## 适用范围与限制

- 证据来自给定材料：没有摘要或全文的文献只能引用，不能转述其结论；材料以外的背景知识不会被核对，SKILL.md 要求标为 `{{JUDGE}}`。
- 论断与证据是否"意思一致"由 Agent 负责，脚本核对的是证据存在、属于被引文献、数字一致。
- 局限识别基于词表，可能漏判；Agent 可以用 `{{JUDGE}}` 或补充说明。

## 维护

- 版本：introkit.py 1.3（2026-12-01）。
  - 1.3（v4）：正文内比较表——intro.md 中单独一行 `{{MATRIX}}` 由 build 按 plan.json `matrix` 生成"表 1 相关工作比较"（编号引用、"本文"一行、来源未报告的单元格写"未报告"），写进 md/docx/pdf；修复段首证据编号把上一段句号挪走的问题；SKILL.md 增加"成稿质量"清单（背景 2–3 段、组内同维度比较 + 跨组比较、研究空白逐条推导并对应本文方法、贡献对应本文图表与空白、篇幅参考、通读承接），文献库中与主题相关的工作全部引用（只有题名的作为"另见"并列引用，不转述），轮次预算放宽到第一次 build 后继续按清单修改。自测 27 → 30 项。
  - 1.2（v3）：PDF/PNG 渲染预览；一个 `# 引言` 总标题下用 `## 3 研究空白` 时空白部分识别失败的问题；契约文件 `contribution_map.json` 被证据映射覆盖的问题；中文任务要求"用英文撰写"时语言与引用格式误判；贡献句中的"Table 3"等编号被当作数字核对；文献库为空时报 success；case.json 之外的本案 task.md 要求并入任务；本文材料中的 Markdown 标题不再与下一句粘连；SKILL.md 改为先写 plan.json、结构跟随任务、只有题名的文献不转述不归类、收尾前清理可修复的 REVIEW 与跨部分重复。自测 21 → 27 项。
  - 1.1（v2）：契约字段类型转换、字段映射打分、Markdown → Word 段落丢失修复、PDF 全文建卡等。
- 局限词表 `LIMIT`、空话词表 `BOILER`、部分识别 `PARTS` 都在 `introkit.py` 顶部。
- 问题与改进：GitHub 仓库 issue（链接见 `GITHUB_URL.txt`）。

示例与测试中的文献元数据来自公开的出版信息，摘要与要点是为测试写的简短转述；"本文"材料是合成的。
