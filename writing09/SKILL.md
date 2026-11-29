---
name: methods-from-materials
description: Write or revise the Methods / Experiments section of a paper from the real experiment materials (code, config files YAML/JSON/TOML/INI, training logs, metric CSV/JSON, requirements/environment files, notebooks, data cards, lab notes, a draft) so that every step, parameter, dataset version and split, hardware/software version, seed, repetition count, baseline and metric is traced to the file and line it came from. Extracts facts automatically, detects conflicts between sources (config vs log vs code default vs notes), lists material gaps as questions for the author, checks that no number in the prose lacks a source, flags boilerplate limitations, and exports the section (Markdown, Word, optional LaTeX), a parameter table with sources, a reproducibility checklist, an author-question list and result.json. Use for methods section writing, experimental setup, implementation details, parameter tables, reproducibility statements, or checking a methods draft against code and logs.
---

# 方法与实验章节：写得全、写得准、做得着、说得住（methods-from-materials）

材料（代码、配置、日志、数据说明、笔记）→ 方法与实验章节 + 参数表（每个值带来源）+ 复现清单 + 待作者确认清单。**你负责写作和判断**（步骤怎么组织、哪个值是实际运行的、哪些是限制）；抽取事实、发现冲突与缺口、核对正文中的每个数字、生成表格和清单由脚本完成。

脚本 `/skills/weekly-skill/scripts/methods.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3。

## 工作流程（目标 8–14 轮）

**第 1 步：读入（只做一次；重新 load 会改变事实编号）**
先完整阅读 `/input/case.json`（任务、约束、受众与格式、`output_contract` 的全部字段和文件）；`/input/task.md` 是面向参赛者的总题面，不是本案例的任务。load 也会打印完整的案例任务和契约字段。
```bash
M="python3 /skills/weekly-skill/scripts/methods.py"
$M load
```
自动发现 `/input` 下的全部材料并分类（config / code / log / table / env / notebook / doc），抽取事实并编号（`F12`）：参数（含规范名，如 lr → learning_rate）、数据集名称/版本/规模/划分/获取方式、种子、重复次数（区分"已做"和"计划"）、硬件、软件版本、命令、代码版本、指标（每个划分的最终值和最好值）、基线表的行，以及笔记和数据说明的每一行（`note`，可原样引用）。输出**冲突**（`CONFLICT learning_rate: 0.01 (config.yaml:7) vs 0.005 (train.log:4)`）和**缺口**（`GAP setup/seed: ...`），同时写出草稿 result.json。

**第 2 步：看事实和原文**
```bash
$M read --facts            # 全部事实，按类别；--facts param / data / note … 只看一类
$M read --conflicts        # 冲突的每个取值及来源
$M read --file train.log   # 原文带行号（--part 2 继续）
```

**第 3 步：写章节 `/app/work/methods/section.md`**（Markdown；长章节可分成 section-1.md、section-2.md…，按文件名顺序拼接）
- **正文中每个值都写成事实引用** `{{F12}}`，build 时替换为取值和单位。需要改写措辞时用 `{{F10|ResNet-50}}`（替换文字里的数字必须与来源一致，否则报 CHECK）；只标注来源、不插入文字用 `{{F27|}}`。
- 由材料计算得到的数（总数、比例换算）写进 plan.json 的 `derived`（取值、来源事实、算法），否则会被当成无来源数字。
- 材料里没有的值**不要写数字**，写 `{{ASK: 具体问题}}`，build 输出为"[待作者确认: …]"并进入待确认清单。
- 结构按任务要求；没有要求时用：数据集与划分 → 模型/方法步骤 → 训练与参数 → 实现细节（硬件、软件、种子、命令、代码版本）→ 对照实验与评价 → 复现说明 → 限制条件。
- **成稿本身要完整可读**（评审只看成稿也能核对）：
  - 步骤写成编号列表，每步写清**输入 / 操作 / 输出 / 判断或停止条件**，不要把多步压成一句；训练、验证、测试分开写（验证集用于什么，测试集只用于最终结果）。
  - 正文中**嵌入一张 Markdown 参数表**：参数 | 取值 | 单位 | 作用对象 | 来源（文件:行），取值用 `{{F..}}`；来源列直接写文件名和行号。
  - 对照实验写成表或列表：基线名称与版本/权重来源、是否同数据同预算、评价指标与统计方式（单次运行要明说）。
  - 复现信息一段（代码版本、环境与版本、命令、种子、硬件、数据获取方式），缺失项写 `{{ASK: …}}`。
- 关键数值写 `{{F..}}`；其他出现在材料原文中的数字可以直接写（build 只提示），材料中没有的数字一律不写。
- 写完立刻 build；可以先写一部分 build 一次，再补。

**第 4 步：`/app/work/methods/plan.json`（有冲突、派生数、作用对象需要说明或契约字段需要指定时必写）**
```json
{"resolve": {"learning_rate": "final run used 0.005 (train.log:4 Namespace + notes.md:2); config/code default 0.01 diverged"},
 "derived": [{"value": "12", "from": ["F34", "F23"], "how": "3 batches x 4 devices"}],
 "gaps_answered": ["setup/repeats"], "applies_to": {"F15": "SGD optimizer"},
 "latex": false, "output_name": "methods_section", "fields": {"契约字段": "值"}, "uncertainties": ["..."], "status": "success"}
```

**第 5 步：生成并检查**
```bash
$M build
```
- `CHECK`（必须修）：正文中有**材料里找不到的数字**（为了行文补出的数值）、未知事实编号、替换文字中的数字与来源不一致、没有章节文件。
- `REVIEW`（逐条处理）：数字在材料里但没有写成 `{{F..}}`；用到的参数在材料中有冲突却没在 `resolve` 中说明；六类要素（步骤、设置、参数、数据集、对照、复现与限制）没有覆盖；限制条件是套话（"may not generalize"、"有待进一步研究"）而不是具体失效场景；材料缺口没有用 `{{ASK}}` 标出。
- **build 没有 CHECK 就收尾**（最多修 2 轮），不要阅读脚本源码。

## 写作规则
- **写得准**：数值以**实际运行**的为准——优先级 日志（Namespace/命令行/日志头）> 配置文件 > 代码默认值 > 笔记；冲突时在正文写实际值，在 `resolve` 写依据，必要时 ASK。不要把计划（"plan 3 seeds"）写成已完成。
- **写得全**：训练、验证、测试分开写；数据集写名称、版本、规模、预处理、划分比例与方式（随机/分层/官方划分、种子）、各子集用途；基线写名称和版本/权重来源、是否同预算同数据、评价指标与统计方式（单次运行要明说）。
- **做得着**：给出代码版本、环境（Python/框架/CUDA/关键库版本，未固定版本的要 ASK）、硬件、随机种子、确切命令、数据获取方式。
- **说得住**：限制条件落到具体场景（"阳光直射下的高光图像""小于约 5 px 的早期病斑"），引用笔记中的来源；材料缺口不编造，全部列入待确认。
- 修订草稿时：章节正文只写**正确的值**（来自配置、日志、笔记），不要在正文里复述或讨论草稿中的错误值；"原稿写的是什么、改成什么、依据哪一行"写进变更记录（build 自动生成 changes_vs_draft.md，补充说明写进 plan.json 的 `changes`）。草稿的事实（类别 draft）不能被 `{{F..}}` 引用。
- 不新增材料外的事实；任务要求中文就用中文写，事实值保持原样。

## 输出（`/app/output/`）
`methods_section.md` / `.docx`（有 LibreOffice 时另有 PDF 预览；任务或 plan 要求时另有 `.tex`）、`parameters.csv`（事实编号、名称、规范名、取值、单位、作用对象、来源文件:行、来源原文、是否在正文中、冲突与处理）、`fact_map.jsonl`（每句 → 用到的事实 → 来源）、`reproducibility_checklist.md/.json`、`questions_for_author.md`、`quality.json`、`result.json`（全部 output_contract 字段，字段名对不上时用 plan.json 的 `"fields"`）。

## 异常
材料缺失、文件无法读取（二进制、扫描件）：load 报 PROBLEM，写入 uncertainties，status 为 partial。配置冲突、参数无来源、数据集版本不明：在正文中 ASK 并列入待确认清单，不要自行选择一个值而不说明。预算：64 次调用、900 秒、单次 16384 token（含思考）；章节分段写，用到约 35 轮还没 build 时先 build 交付 partial。

## 最终回复
3–6 行：status，章节结构，用到的事实数与来源文件，冲突及处理，待作者确认的问题数，输出位置。

更多：`README.md`（方法、限制）、`docs/RULES.md`（抽取规则、优先级、检查项）、`examples/`（示意，不是正式案例结果）。
