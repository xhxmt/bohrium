# 规则手册：抽取、来源优先级、缺口、检查项

本文件与 `scripts/mlib/facts.py`、`scripts/methods.py` 一一对应；改规则时同时改代码和这里。

## 1. 材料分类（`methods.py classify`）

| 分类 | 判据 |
|---|---|
| env | `requirements*.txt`、`environment.yml`、`pyproject.toml`、`setup.py/cfg`、`Dockerfile`、`Pipfile` 等 |
| notebook | `.ipynb`（代码单元按 code、输出按 log、Markdown 单元按 doc 抽取） |
| log | `.log/.out/.err`，文件名含 log/stdout/output，或 `.txt` 中出现 `epoch … loss/acc` |
| table | `.csv/.tsv` |
| config | `.yaml/.yml/.json/.toml/.ini/.cfg/.conf`（名含 metric/result/history/log 的 JSON 按日志处理） |
| code | `.py/.sh/.r/.m/.jl/…`（`.sh` 同时按日志抽取命令） |
| draft | 文件名含 draft / 草稿 / 初稿 / 待修改：**只作为待核对对象**，事实类别记为 draft，不参与来源和冲突 |
| doc | 其余文本（`.md/.txt/.rst/.tex/.docx/.pdf/.html`） |

## 2. 事实

每条事实：`id`（F1…，load 一次后固定）、`cat`、`name`、`key`（规范名）、`value`、`unit`、`src`、`line`、`text`（原文行）、`kind`（来源类型）。

| cat | 来源与规则 |
|---|---|
| param | 配置键、argparse 默认值、优化器/模型调用的关键字参数、大写常量、日志 Namespace/args、日志头的 key=value、文档中的 `name = value`、中文"学习率/批大小/训练轮数…"、实验室数量（数值 + 单位）、"参数,取值,单位"型表格 |
| data | 数据集名称、规模（数字 + images/samples/reviews/…/张/条/例）、版本（v1.0、release、dump 日期）、获取方式（URL/DOI） |
| split | 划分比例（7:1:2、80/10/10、20% test）、K 折、`train_test_split` / `random_split` 调用 |
| seed | 种子调用、日志 seed=、文档中的种子；cudnn 确定性设置 |
| repeat | 运行次数（"three seeds"、"5 runs"、"重复 3 次"）；前文有 plan/will/before/计划 时记为**计划**（`num_runs_planned`）；"best single run" 之类不计 |
| env | 包与版本（`==`、日志中 `torch 2.1.2`）、未固定版本（`(unpinned)`）、基础镜像、Python |
| hardware | GPU/CPU/TPU 型号与数量（`NVIDIA A100-SXM4-40GB x1`） |
| command | 命令行（`python …`、`torchrun …`、`bash …`） |
| version | 代码 commit / revision |
| metric | 日志中每个划分、每个指标的最终值和最好值（loss 类取最小）；CSV 指标列最后一行 |
| baseline / result | 结果表的每一行（首列名含 method/model/baseline 时为 baseline） |
| note | 短文档（≤ 400 行）的**每一行原文**；日志中的关键行（early stopping、best、diverge、nan、resume、checkpoint、truncate、test、final…） |
| step | 日志中实际达到的 epoch/step、CSV 行数 |

参数规范名表见 `facts.py` 的 `CANON`（learning_rate、batch_size、epochs、max_steps、weight_decay、momentum、optimizer、scheduler、warmup、dropout、seed、hidden_size、num_layers、num_heads、image_size、max_length、gradient_clip、label_smoothing、precision、model、dataset、train/val/test_ratio、num_runs、patience、gpus…）。路径最后一段是 name/type/kind/class 时取上一段（`optim.name` → optimizer）。

## 3. 来源优先级与冲突

- 实际运行的值：`log_args` > `log_header` > `log_progress` > `config` > `code_kwarg` > `code_const` > `code_default` > `doc_param`。
- 冲突：同一规范名在**不同文件**中取值不同（变量名如 `args.seed` 不算取值）。
- 实验室数量的键为"所在句的动作词 + 单位"（`qty:退火:°C`）；同一文件可以有多个步骤共用一个键，只有两个文件的取值集合**互不包含**时才算冲突。
- 正文用到冲突参数时必须在 `plan.json` 的 `resolve` 中写明实际值与依据，否则报 REVIEW；未解决的冲突进入 uncertainties 和待确认清单。

## 4. 缺口

ML 类材料（有代码/配置/日志/Notebook，或出现 2 个以上训练参数）：硬件、软件版本、框架版本、未固定版本的包、种子、重复次数、单次运行、学习率、批大小、优化器、训练长度、数据规模、划分、数据版本、数据获取、代码版本、命令、基线、指标。

实验室类材料：试剂来源与纯度、仪器厂家与型号、环境条件、样本数与统计、批次/日期、材料中提到但未提供的文件（"见附录…未提供"、"missing"）。

缺口在正文中用 `{{ASK: …}}` 标出（中英文均可，按关键词/汉字二元组匹配），或在 `gaps_answered` 中说明由哪个事实回答。

## 5. 检查项

| 级别 | 内容 |
|---|---|
| CHECK | 正文数字在材料中找不到（不含事实引用、图表/章节编号、文件:行定位、列表序号、0–3 的小整数、年份）；未知事实编号；`{{F|替换文字}}` 中的数字不在该事实来源中；`derived` 缺少来源或算法；没有章节文件 |
| REVIEW | 数字在材料中但没有写引用；冲突参数未 `resolve`；要素未覆盖（ML：设置、数据、参数、对照、复现、限制；实验室：步骤、条件、表征、统计、限制）；限制条件是套话；缺口未标出 |

套话词表（`BOILER`）：may not generalize、further research is needed、has some limitations、results may vary、in future work we、limited by the dataset、仍有局限、存在一定局限、有待进一步、未来工作、可能不适用于所有、结果可能受到。

## 6. 与草稿的差异

有草稿时按句对齐（difflib），输出每处 replace/insert/delete 的原句、新句、删除与新增的数值；草稿中在材料里找不到来源的数值单独注明。
