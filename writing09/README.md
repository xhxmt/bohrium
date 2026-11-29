# methods-from-materials · 方法与实验章节写作 Skill（写作09｜方法与实验章节写作）

从**真实的实验材料**（代码、配置文件、训练/实验日志、指标表、环境文件、Notebook、数据说明、实验记录、SOP、已有草稿）出发，写出（或修订）论文的方法与实验章节，并保证**正文中的每一个数值都能回到具体文件的具体行**；材料之间的冲突和缺口不靠猜测填平，而是标出来交作者确认。

分工：Agent 负责写作和判断（章节怎么组织、哪个值才是实际运行的、限制条件落在哪些场景）；脚本负责抽取事实、发现冲突与缺口、逐个核对正文中的数字、生成参数表、复现清单、待确认清单和与草稿的差异。

## 四个问题，分别怎么解决

| 问题 | 基础 Agent 的典型做法 | 本 Skill |
|---|---|---|
| **写得全** | 只写能读通的主干：模型、优化器、学习率；种子、重复次数、划分方式、软件版本、命令经常缺 | load 按六类要素（步骤、实验设置、参数、数据集与划分、对照、复现与限制）检查材料，ML 与实验室两类材料各有一套缺口清单；build 检查章节是否覆盖每类要素，没写到的报 REVIEW |
| **写得准** | 用配置文件里的默认值，而实际运行的值在日志里（如 lr 0.01 vs 0.005、max_length 256 vs 128）；为了行文顺畅补出数值（"dropout 0.3"） | 抽取时记录每个值的来源类型，按 **日志 > 配置 > 代码默认 > 笔记** 给出实际值；同一参数在不同文件中取值不同时报 `CONFLICT`，用到时必须在 `resolve` 中说明；正文中的数字逐个核对，**材料中找不到的数字报 CHECK**，草稿本身不算来源 |
| **做得着** | 复现信息只有一句"代码将开源" | 复现清单逐项列出代码版本、环境（含未固定版本的包）、硬件、命令、种子、重复次数、数据获取方式、数据版本、划分，缺失项标为 MISSING 并转成问题 |
| **说得住** | 限制条件是套话（"may not generalize"、"有待进一步研究"）；计划中的实验写成已完成 | 套话报 REVIEW，要求落到笔记中记录的具体失效场景；"plan 3 seeds" 记为计划而不是已完成；缺口用 `{{ASK: …}}` 写在正文对应位置，输出为"[待作者确认: …]"并进入待确认清单 |

## 快速开始
```bash
M="python3 /skills/weekly-skill/scripts/methods.py"
$M load                     # 分类材料 → 抽取事实（F1…）→ 冲突 → 缺口 → 草稿 result.json
$M read --facts             # 按类别列出事实（--facts param / data / note …）；--conflicts；--file NAME 看原文
# 写 /app/work/methods/section.md：每个值写 {{F12}}，缺的写 {{ASK: …}}
$M build                    # 替换、核对数字、覆盖检查、参数表、复现清单、待确认清单、与草稿的差异 → result.json
```
本地使用：加 `--work DIR --out DIR`，load 时加 `--input DIR --case DIR/case.json`。

依赖：python3 标准库（有 PyYAML 时用它解析 YAML，否则用内置的简化解析器；TOML 用 tomllib）。可选：LibreOffice（Word 的 PDF 预览）、PyMuPDF 或 pdftotext（读取 PDF 形式的材料）。

## 能读的材料

| 类型 | 抽取内容 |
|---|---|
| 配置 `.yaml/.json/.toml/.ini/.cfg` | 嵌套键展平（`train.lr`），带行号；参数名规范化（lr / learning_rate / base_lr → learning_rate，`optim.name` → optimizer） |
| 代码 `.py/.sh/…` | argparse 默认值、优化器/划分/模型调用及其关键字参数、随机种子调用、cudnn 确定性设置、大写常量 |
| 日志 `.log/.txt`、HF Trainer 输出 | Namespace/args 转储、命令行、软件版本、硬件、代码 commit、种子、训练进度（实际 epoch/step）、每个划分的指标（最终值与最好值）、关键日志行（early stopping、best、diverge、truncate…） |
| 指标/结果表 `.csv` | 指标列、基线或结果表的每一行；"参数,取值,单位"型参数表 |
| 环境 `requirements.txt / environment.yml / Dockerfile / pyproject.toml` | 包与版本（未固定版本单独标出）、基础镜像、Python 版本 |
| 文档、数据说明、实验记录、SOP（`.md/.txt/.docx/.pdf`） | 数据集规模、版本、划分比例、获取方式、命令、种子、重复次数（区分已做/计划）、实验室数量（rpm、°C、min、M、wt%、μL、nm、mW/cm2…）以及**每一行原文**（可被正文原样引用） |
| 草稿（文件名含 draft/草稿） | 只作为待核对的对象，不作为来源；build 生成逐句差异和数值变化 |

## 输出（`/app/output/`）

| 文件 | 内容 |
|---|---|
| `methods_section.md` / `.docx` | 章节（有 LibreOffice 时另有 PDF 预览；任务提到 LaTeX 时另有 `.tex`） |
| `parameters.csv` | 事实编号、类别、名称、规范名、取值、单位、作用对象、来源文件:行、来源类型、来源原文、是否在正文中、冲突与处理 |
| `fact_map.jsonl` | 每句话 → 用到的事实 → 来源及原文 |
| `reproducibility_checklist.md/.json` | 复现所需各项的状态、取值与来源 |
| `questions_for_author.md` | 缺口、正文中的 ASK、未解决的冲突 |
| `changes_vs_draft.md/.json` | 有草稿时：逐句差异、删除和新增的数值、草稿中无来源的数值 |
| `quality.json` | 检查结果、覆盖情况、派生数值 |
| `result.json` | `case_id`、`status`、全部 output_contract 字段（按字段名含义映射，中英文均可）、sources、manual_confirmation、uncertainties、change_records |

## 方法要点

- **事实引用**：正文中写 `{{F12}}`（插入取值和单位）、`{{F10|ResNet-50}}`（改写措辞，替换文字中的数字仍须与来源一致）、`{{F27|}}`（只标注来源）。这样每个值在写作时就绑定了来源，而不是写完再找。
- **数字核对**：去掉事实引用、图表/章节编号、文件:行定位、列表序号和 0–3 的小整数后，正文中的每个数字必须属于被引用事实的来源；属于材料但没写引用的报 REVIEW；材料中没有的报 CHECK。百分数只在带 % 时与小数互换（0.005 不会被当成 0.5%）。计算得到的数写进 `derived`（来源事实 + 算法）。
- **冲突**：同一规范参数在不同文件中取值不同即为冲突；实验室数量以"步骤动作词 + 单位"为键，两个文件的取值集合互不包含时才算冲突（避免把多个旋涂步骤误判为冲突）。
- **领域**：有代码/配置/日志时按 ML 实验检查缺口（硬件、软件、种子、重复、划分、版本、获取方式、命令、基线、指标）；否则按实验室流程检查（试剂来源与纯度、仪器型号、环境条件、样本数与统计、批次、材料中提到但未提供的文件）。

## 自查方法
```bash
python3 bench/methods_selftest.py          # 抽取、冲突、缺口、数字核对、引用替换、草稿差异、契约映射
```

## 本地对照（基础 Agent vs 加载本 Skill）

自建的 3 个模拟案例（英文 NLP 实验设置、中文钙钛矿器件制备、修订有错误的方法草稿），deepseek-v4.1-flash，预算与题面相同，每种条件 2 次：

| | base | 加载本 Skill |
|---|---|---|
| 检查项通过 | 59/68 | **65/68** |
| 出现材料中没有的数字 | 6 次中 6 次 | 6 次中 3 次（全部是由材料数字计算出的派生数） |
| 平均请求数 | 60.7（5 次用满 64 次） | 40.2 |
| 平均用时 | 651 s | 362 s |

skill 在第 1 轮修订草稿案例上失分（正文复述了草稿的错误值），修复后重跑；两轮的逐次记录、检查项定义和局限见 `bench/agent_sim/RESULTS.md`。这些是自建的模拟案例和打分脚本，不是组织方的正式案例或白板。

## 目录
```
SKILL.md                    Agent 使用说明（触发描述、工作流、写作规则）
scripts/methods.py          load / read / build
scripts/mlib/facts.py       事实抽取（配置、代码、日志、表格、环境、文档、Notebook）、规范名、冲突
scripts/mlib/docx_io.py     Word 读写（来自本作者写作04作品）
scripts/mlib/caseio.py      case.json / output_contract 处理（来自本作者阅读系列作品）
docs/RULES.md               抽取规则、来源优先级、缺口清单、检查项
examples/                   最小调用示例（示意，不是正式案例结果）
bench/methods_selftest.py   规则自测
bench/agent_sim/            本地对照模拟：案例生成、harness、打分脚本与结果
```

## 适用范围与限制

- 适用于机器学习/计算实验和实验室流程类（材料、化学、生物）方法章节，中英文均可。
- 抽取基于规则：非常规的日志格式、写在图片里的参数、二进制格式（TensorBoard event、pickle）读不到；读不到的值会作为缺口出现，不会被补写。
- 冲突检测按参数规范名和"动作词 + 单位"对齐；名称完全不同的同一参数（作者自定义变量名）可能识别不到冲突，需要 Agent 结合原文判断。
- 数字核对检查"数字是否有来源"，不检查数字是否被放在了正确的语义位置（例如把验证集准确率写成测试集准确率）；这一点由 Agent 按 `fact_map.jsonl` 复核。
- 草稿差异按句子对齐，句子大幅重组时差异会合并成较大的替换块。

## 维护

- 版本：methods.py 1.0（2026-11）。新增参数同义词：编辑 `mlib/facts.py` 的 `CANON`；新增实验室单位或动作词：`UNIT`、`ACT`；新增缺口规则：`methods.py` 的 `find_gaps` / `lab_gaps`。
- 问题与改进：GitHub 仓库 issue（链接见 `GITHUB_URL.txt`）。

示例与测试材料是为本 Skill 编写的合成材料，不来自真实项目。
