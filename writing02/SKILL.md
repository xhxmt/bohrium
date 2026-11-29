---
name: academic-polish-traceable
description: Polish academic text (English or Chinese; Markdown, plain text, LaTeX, Word .docx edited in place) sentence by sentence with minimal edits and a recorded original, revision, edit type and reason for every change. Fixes grammar, articles, agreement, Chinglish / formulaic phrasing, colloquial or promotional register, wordiness and punctuation; enforces a glossary and whole-text terminology consistency (variants such as pretraining / pre-training, data set / dataset, abbreviation defined twice or used before definition); and verifies that each edit keeps numbers, units, citations, figure/table/equation references, math, names, negations, hedges (may / suggest), quantifiers, conditions and the correlation-vs-causation distinction. Exports the polished text in the original format, a change list (md/csv/jsonl), an original-vs-revised comparison, a glossary and result.json. Use for language polishing, proofreading, copy-editing, terminology unification, register adjustment or Chinglish correction of papers, theses, grant proposals, abstracts and reviewer responses.
---

# 学术语言润色：改得对、说得像、没改坏、讲得清（academic-polish-traceable）

稿件 → 润色后的全文（原格式）+ 逐句修改清单（原文、改文、类型、理由）+ 术语表 + 对照。**你负责改写和判断**；切句、发现可能的错误、术语与缩写统计、逐句核对"没改坏"、全文术语回扫、写回原格式由脚本完成。

脚本 `/skills/weekly-skill/scripts/polish.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3。

## 工作流程（目标 6–12 轮）

**第 1 步：读入（只做一次；重新 load 会改变句子编号）**
先完整阅读 `/input/case.json`（任务、约束、受众与格式、`output_contract` 的全部字段和文件）；`/input/task.md` 是面向参赛者的总题面，不是本案例的任务。load 也会打印完整的案例任务和契约字段。
```bash
P="python3 /skills/weekly-skill/scripts/polish.py"
$P load
```
自动发现待润色的文本（.md/.txt/.tex/.docx，或 case.json 中的文本字段）、术语表（文件名含 glossary/term/术语）、风格要求（style/guide/风格/规范）。输出：句子数、目标文体（期刊/学位论文/基金/审稿回复/摘要）、术语表（及其内部冲突）、**可能的错误提示**（grammar / chinglish / register / punctuation / concision）、全文的**术语变体**、术语表禁用形式出现的位置、缩写问题（重复定义、先用后定义、定义后不用、未定义就反复使用）。

**第 2 步：逐段阅读**
```bash
$P read            # 每句带 id（P3#s2）和提示；--part 2 继续；--hints 只看有提示的句子；--terms 看术语与缩写
```

**第 3 步：只写改动的句子 `/app/work/polish/edits-1.md`**（长文分成 edits-2.md…，每个文件 ≤ 40 句）
```markdown
### P2#s2
However, existing methods require large amounts of labelled data.
> type: grammar, register; reason: subject-verb agreement (methods require); 'a lot of' is colloquial

### P4#s2+s3
Two sentences merged into one when the original split is broken.
> type: structure; reason: ...
```
- 类型：`grammar`、`word_choice`、`terminology`、`register`、`concision`、`chinglish`、`punctuation`、`structure`、`clarity`、`consistency`、`abbreviation`、`spelling`、`translation`、`format`（中文也可：语法、用词、术语、语气、简洁、中式英语、标点、句式…）。理由写具体：改了什么、为什么（"主谓一致"而不是"更好"）。
- 没写到的句子保持原样。不要整段重写；一句拆成两句直接在改文里写两句。
- 读一部分就写一部分（单次回复上限 16384 token 含思考）；可以先 build 一次看检查结果再继续。

**第 4 步：生成并检查**
```bash
$P build
```
- `CHECK`（必须修）：改动中**数字、引用编号、公式/交叉引用、图表编号**丢失或新增；**否定**丢失；**限定词被删**（may / suggest / 可能 → 结论变强）；**相关被改成因果**（associated with → leads to）；术语表禁用形式；未知句子 id；全文回扫仍有禁用形式。
- `REVIEW`（逐条看）：新增强化词（significantly、clearly、证明）、新增限定（结论变弱）、量词/条件变化、单位或名称没有原样保留、改动幅度过大（> 55%）、缺少类型或理由、改后仍被提示的错误、原文有提示却未改（确认无误就写进 plan.json 的 `keep`）、全文仍混用的术语变体（统一，或写进 `variants_ok`）、缩写问题。
- **build 没有 CHECK 就收尾**，最多修 2 轮；不要阅读脚本源码。

可选 `/app/work/polish/plan.json`：`{"keep": ["P5#s1"], "variants_ok": ["neural"], "preferred": {"dataset": "dataset"}, "output_name": "manuscript_polished", "fields": {"契约字段": "值"}, "uncertainties": [...], "manual_confirmation": [...]}`。

## 润色规则
- **改得对**：真正改掉错误（冠词、主谓一致、时态、单复数、不可数名词、悬垂修饰、搭配、标点、长句切分），不要换一种说法绕开。
- **说得像**：按目标文体改语气（期刊/学位论文正式、基金申请书可略带论证语气、审稿回复礼貌具体）；去掉口语和宣传化、绝对化表述（huge、a lot of、revolutionary、首次、国际领先），中式英语（With the rapid development of…、plays an important role in…、make a research）改成地道的学术表达；术语全文统一，术语表优先，缩写首次出现时定义一次、之后只用缩写。
- **没改坏**：**不得改变作者的主张强度**：may 不能变 can/will、suggest 不能变 demonstrate、associated 不能变 cause；不增删数据、单位、引用、图表编号、公式；不改否定范围和条件句；不补充原文没有的信息。原文的主张本身有问题时不要悄悄修正，写进 `uncertainties` 或 `manual_confirmation` 交作者确认。
- **讲得清**：每处改动一个类型和一句具体理由；不确定是否该改的（例如领域惯用说法）不改，列入人工确认。
- 中文稿：消除口语化、"进行+动词"、句式杂糅、半角标点；中英混排保持术语原文；不要把中文改成英文语序。

## 输出（`/app/output/`）
`<原文件名>_polished.<原格式>`（docx 原位修改，只改变动的文字，其余格式不变；有 LibreOffice / LaTeX 时生成 PDF 预览）、`changes.md`（原文—改文—类型—理由）、`changes.csv` / `changes.jsonl`（含逐词差异、改动幅度、检查结果）、`comparison.md`（全部句子的原文—改文对照）、`glossary.csv`（术语表 + 自动发现的变体 + 缩写）、`quality.json`、`result.json`（全部 output_contract 字段；字段名对不上时用 plan.json 的 `"fields"`）。

## 异常
没有找到文本、文件无法读取、编码混乱：load 报 PROBLEM，status 为 partial。术语表内部冲突：load 报 GLOSSARY CONFLICT，按任务或上下文选择并写进 uncertainties。目标文体不明：按期刊论文处理并说明。公式、引用、代码块不润色（代码块和公式块不会被切成句子）。超长文本：分多个 edits 文件，优先处理任务点名的章节，用到约 35 轮还没 build 时先 build 交付 partial。

## 最终回复
3–6 行：status，改动句数与类型分布，术语统一情况，CHECK/REVIEW 的处理，需要作者确认的项，输出位置。

更多：`README.md`、`docs/RULES.md`（每条检查与提示的规则和例子）、`examples/`（示意，不是正式案例结果）。
