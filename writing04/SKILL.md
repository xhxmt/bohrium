---
name: citation-sync-verified
description: Manage citations in a manuscript against a reference library with a traceable record of every change - insert citations at the sentences that need support (not paragraph ends), renumber after inserts/deletions/section moves (text markers and reference list stay in sync, first-appearance order, ranges like [3-5]), merge duplicate records with explainable rules (same DOI/arXiv, Chinese/English title pairs, preprint vs published version, homonym guard), convert between BibTeX/RIS/EndNote/CNKI/NoteExpress/CSL-JSON/formatted lists and GB/T 7714-2015 (numeric / author-year), APA 7, IEEE, Vancouver, check metadata (list entry vs library, missing fields, malformed DOI, entries not in the library) and record a claim-level verdict per citation. Works on .docx (edited in place, formatting kept), .tex (\cite keys + .bib, compiled), Markdown/TXT. Use for reference management, citation insertion, renumbering, deduplication, format conversion, citation verification or bibliography consistency tasks.
---

# 引用管理：挂得对、编得顺、收得净、对得上（citation-sync-verified）

稿件 + 文献库 → 修订稿 + 同步的参考文献表 + 每个引用点的依据和核对结论。**你负责判断**（哪句话需要来源、引哪条、引得对不对、两条记录是不是同一篇）；读入、去重、编号、格式化、改写稿件、输出和自检由脚本完成。

脚本 `/skills/weekly-skill/scripts/cite.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3。

## 工作流程（目标 8–15 轮）

**第 1 步：读入（必须先做）**
先完整阅读 `/input/case.json`（任务、约束、受众与格式、`output_contract` 的全部字段和文件）。`/input/task.md` 通常是面向参赛者的总题面：其中"创建 SKILL.md、提交到 /app/submission"之类的要求不是本案例的任务，**不要创建或修改 /app/submission**；如果 task.md 写的是本案例的具体要求（格式、期刊、范围），照做。load 也会打印完整的案例任务和契约字段。
```bash
C="python3 /skills/weekly-skill/scripts/cite.py"
$C load
```
自动发现 `/input` 下的稿件（.docx/.tex/.md/.txt）、文献库（.bib/.ris/.enw/.nbib/CNKI·NoteExpress 导出/CSL-JSON/格式化文献表）和被引文献 PDF。输出：稿件结构与现有引用体系、文献表条目、**自动合并的重复记录及规则**（`MERGED … D1 same DOI`）、待定对（`REVIEW`）、不能合并的同名作者（`KEPT APART`）、悬空引用（`DANGLING`，附相近的 key）、未被引用的条目、**不在文献库中的条目**（`NOT IN LIBRARY`）、文献表与文献库的元数据差异（`MISMATCH`）、编号顺序问题、段末堆引用（`CLUSTER`）、**缺少来源的论断句**和候选文献。同时写出草稿 `/app/output/result.json`。

**第 2 步：读稿件和文献库**
```bash
$C read                      # 稿件：每句带 id（P3#s2），引用标记显示为 {[2]=he2016deep}，缺来源的句子标 <needs-source?>
$C read --library --abstracts   # 每条记录：id、类型、元数据、摘要、合并/引用情况
$C read --suggest            # 每个缺来源的句子 + 词面相近的候选记录（只是提示，要你判断）
$C read --ref he2016deep     # 单条记录全部字段、原始条目、被引文献全文（有 PDF 时）
$C read --find "residual 152 layers"   # 在摘要/全文中查找
```
稿件很长时 `read --part 2` 继续。

**第 3 步：写决策文件 `/app/work/cite/plan.json`**（所有键可选；可以分成 plan-1.json、plan-2.json 写，脚本会合并）
```json
{"style": "gbt7714-numeric", "superscript": false,
 "cite":   [{"at": "P3#s2", "refs": ["krizhevsky2012"], "basis": "摘要：ImageNet top-5 误差 17.0%，显著优于此前最好结果"},
            {"at": "P4#s1", "refs": ["hochreiter1997long"], "after": "gating units", "basis": "..."}],
 "uncite": [{"at": "P4#s3", "refs": ["devlin2019bert"]}, {"at": "P5#s1", "marker": "[9]"}],
 "move":   [{"from": "P4#s3", "to": "P4#s2", "refs": ["devlin2019bert"], "basis": "..."}],
 "remap":  {"devlin2019": "devlin2019bert", "[12]": "lecun2015deep"},
 "verify": [{"at": "P3#s4", "ref": "vaswani2017attention", "verdict": "partially_supports", "basis": "摘要支持'摒弃循环'，未支持'主导架构'"}],
 "merge": [{"ids": ["x", "y"], "canonical": "x", "basis": "同 DOI / 预印本与正式版…"}], "keep_separate": [{"ids": ["he2016deep", "he2016identity"], "basis": "同作者同年、题名不同的两篇论文"}],
 "fix": {"devlin2019bert": {"year": "2019", "basis": "文献库 DOI 10.18653/v1/N19-1423 对应 NAACL 2019"}},
 "edits": [{"op": "move_section", "target": "P6", "after": "P2"}, {"op": "replace", "at": "P6", "old": "三、", "new": "二、"},
           {"op": "delete_sentence", "at": "P5#s3"}, {"op": "insert_sentence", "after": "P5#s2", "text": "...", "refs": ["x"]},
           {"op": "delete_section", "target": "P9"}],
 "no_cite_needed": [{"at": "P7#s2", "reason": "本文自己的结果"}],
 "evidence_insufficient": [{"at": "P5#s2", "reason": "文献库中没有支持该论断的记录"}],
 "keep_uncited": [], "uncertainties": ["..."], "fields": {"契约字段": "值"}}
```
- `at` 用 read 显示的句子 id；标题块用块 id（P6）。`refs` 用记录 id（文献库 key；稿件文献表条目是 M1、M2…，会自动映射到合并后的记录）。
- `style`：`gbt7714-numeric`（顺序编码制）、`gbt7714-authoryear`（著者-出版年制）、`apa7`、`ieee`、`vancouver`。任务没说时保持稿件原来的体系。`superscript` 控制 [1] 还是上标 ^[1]^。
- 默认把引用放在句末标点前；`after` 写句内短语时放在该短语之后（一句多引、分句各引不同文献时用）。同一句已有引用时合并成一个标记，`"separate": true` 另起一个。
- 编号**不用你算**：build 按首次出现顺序（含图表题注、附录）重排，正文标记和文献表同步，连续号写成 [3-5]；删除、移动章节后自动重排。

**第 4 步：生成并自检**
```bash
$C build
```
输出 `CHECK`（必须修：悬空引用、未知记录 id、短语找不到、DOI 格式错误、输出稿件的编号自检失败、LaTeX 未定义引用）、`REVIEW`（逐条看：仍缺来源的论断句、依据缺失、核对结论为不支持、不在文献库中的条目、疑似重复、合并后字段冲突、目标格式缺少的字段）、`FIXED`。改 plan.json 再 build，最多 2 轮；处理不了的写进 `uncertainties`（只写脚本没有列出的事项：无支持记录的论断、不在库中的条目、缺失字段、预览方式等已由 build 自动列入 report.md 的 Open items 和 result.json，不要重复）。PDF/PNG 预览由 build 生成（有 LibreOffice 时渲染 Word，没有时生成同内容的文字版预览）。**build 没有 CHECK、且没有 `NOT MAPPED` 的契约字段（有就在 plan.json `fields` 里给值）就收尾**：不要手工重写 result.json，不要自己写脚本画预览图或另做校验，不要另写报告文件（report.md、citation_map、change_log 已由 build 写出）。不要阅读脚本源码。

## 判断规则
- **挂得对**：引用挂在需要来源的那句话上（他人的结论、数据、方法、"已有研究表明"），不挂在整段末尾、不只挂在图表题注上。本文自己的结果、方法描述、常识不需要引用，写进 `no_cite_needed`。一句话里不同分句有不同来源时用 `after` 分别挂。
- **对得上**：只能引用文献库里的记录，**不得编造文献**，也不得为了让句子有引用而引一篇主题不符的文献。每个引用点在 `verify` 中给结论：`supports` / `partially_supports` / `does_not_support` / `contradicts` / `unrelated` / `cannot_verify`，`basis` 写依据（摘要或全文中的原话、元数据）。只有标题、没有摘要时最多判 `cannot_verify` 或根据标题判断主题是否相关，并说明。不支持的引用要 `uncite` 或换成支持的记录；找不到支持记录的论断写进 `evidence_insufficient`（它会出现在人工确认清单里）。
- **收得净**：脚本已按规则合并（同 DOI、同 arXiv 号、同 PMID/ISBN、规范化题名 + 第一作者、中英文题名对、预印本与正式版——正式版为准）。`REVIEW possible duplicate` 必须决定 `merge` 或 `keep_separate`，理由写在该条的 `basis` 里（会进入 report.md 与 dedup_report.json），不要再写进 `uncertainties`。**同名作者同年的不同文献不能合并**；期刊转载版与会议原版是不同版本，按任务决定；合并时默认以**最早的原始发表版**为规范记录（转载版的刊名卷期不并入），需要另选时写 `"canonical"`。APA 题名自动转为句首大写（保留缩写与专有名词的大小写）。
- **元数据**：文献表与文献库不一致时以文献库为准（脚本自动记录）；文献库本身有错、你有证据时用 `fix` 并写 `basis`。缺少的字段（页码、卷期）**留空并报告**，不要补写。不在文献库中的条目无法核验真实性：如实列出，不要编造 DOI。
- 文本改动（删除/移动章节、改句子）只做任务要求的；每处改动都会进入 `change_log.json`。

## 输出（`/app/output/`）
修订稿（与原稿同格式：`*_revised.docx` 原位修改保留格式 / `*_revised.tex` + `references.bib` 并编译 PDF / `*_revised.md` + Word 副本）、`references_<style>.txt`、`references.bib/.ris/.csl.json`、`library_dedup.bib`、`citation_map.csv/.jsonl`（每个引用点：句子、记录、编号、旧标记、改动、核对结论、依据）、`numbering_map.json`（旧号→新号）、`dedup_report.json`、`change_log.json`、`quality.json`、`report.md`、`result.json`（含全部 output_contract 字段；字段名对不上时用 `"fields"` 指定）。

## 异常
- 没有稿件或文献库、文件无法解析：load 报 PROBLEM，如实写入，status 为 partial。
- 稿件格式不支持（.doc/.pdf 稿件）：说明原因，尽量输出文献部分的结果。
- 断网环境：DOI 只做格式检查；`cite.py check --online` 可在有网时查询 Crossref（每个 5 秒超时），断网时自动停止。
- 预算：64 次调用、900 秒、单次 16384 token（含思考）。plan 可以分几个文件写；第 15 轮前先 build 一次留下可交付结果；用到约 30 轮或 600 秒时停止修改，以最近一次 build 交付。

## 最终回复
3–6 行：status，引用体系与目标格式，引用点数（新增/删除/保留）、文献表条数、合并的重复记录、核对结论分布、仍需人工确认的项，输出位置。

更多：`README.md`（方法、限制）、`docs/RULES.md`（去重规则、编号与放置规则、格式映射表、检查项）、`examples/`（示意，不是正式案例结果）。
