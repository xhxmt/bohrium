# SUBMISSION — 多步骤数据分析 Agent（agent-6aefb2fd）

## 好任务
把“一批原始表格 + 一句需求”推进成可交回的组会报告：导入与字段对齐、清洗、统计、出图、报告五段在同一环境串通，每一步都能定位、回滚和复跑。真实痛点：不知道读哪张表/哪一列、跨表主键对不齐、清洗掉多少行说不清、只剩结论和截图、失败后只能从头再来。

适用对象：科研人员与研究助理在组会、论文、项目报告前处理实验记录、文献提取表、问卷或数据库导出表。典型输入：CSV/XLSX/JSON/SQLite + 数据字典/工单；期望产出：可直接用于下游统计的结果文件、图件、报告和能复跑的证据链。

明确不处理：不做实验设计、不训练机器学习模型、不替用户决定未在字典或题目中说明的研究设计。

## 好作品
- 入口 `SKILL.md`：编号工作流（每步给出确切命令和产物路径）、Validation 清单、Failure modes 表、预算策略（先存 partial result.json，脚本做计算，模型做判断）。
- `scripts/dakit.py` + `dakit_core.py`：标准库实现的数据工具包（inventory / profile / clean / sql / describe / compare / corr / regress / chisq / plot / chartcheck / fill / checknums / checkpoint / result），可选使用 scipy、matplotlib。
- `references/`：命令表、方法选择指南、图表选型与导出规范、流水线契约与闸门。
- `examples/`：虚构的最小示例（输入、规则、运行脚本、示意输出，均标注 EXAMPLE）；`tests/selftest.py` 自测。

关键流程：0) brief：读题与字典，写 plan.md（问题→表/字段/单位→命令），保存 partial result；1) import：`inventory`（含 SQLite schema、sha256）+ `profile` + 多源时 field_map.csv，键对齐用 SQL/profile 验证；2) clean：rules.json → `clean`（self_check）；3) analyse：每问题一个 JSON；4) visualise：`plot` + `chartcheck`；5) report：`fill` 回填 + `checknums`；6) deliver：合同完整 result.json。每步结束 `checkpoint` 写 pipeline_state.json（输入/输出 sha256、行数；声明 done 但输出缺失会自动记为 failed）。

方法上的改进：步骤间契约与闸门（pipeline.md）；checkpoint 记录每步产物哈希与行数，能逐步核对数字在哪一步变化；失败步骤隔离（依赖步骤标 skipped，不编造下游数字）；所有命令自动记入 reproduce.sh；跨表字段映射模板与孤儿键 SQL 检查。

## 好效果
在本地模拟评测环境中（python:3.11 镜像 + numpy/scipy/pandas/matplotlib、无网络；同一 DeepSeek-v4.1-flash 模型，同一案例、同一工具权限，预算 64 次请求/900 秒/16k token）做了 1 组对照：pipe/PIPE-WINE（自建：Wine 化学表 + 样品表/SQLite 两源，键大小写不一致、注入缺失与重复；问题：镁含量品种差异、酒精含量批次差异，各一张图并写组会报告）。基础 Agent 与加载本 Skill 的 Agent 都完成了交付；由另一大模型（qwen3.8-max）按本题“实际效果”子项盲评两份产物：基础 Agent 87 分、本 Skill 97 分。评审指出基础 Agent 缺少可执行脚本/运行日志/原始文件哈希、异常字段为空或异常只写在正文里；本 Skill 的产物带原始快照与 sha256、带出处的清洗规则、重复记录去向、报告数字回填与核对、图件元素复算和 reproduce.sh。评审也指出本 Skill 产物文件偏多、个别内部路径未一并交付（已在 1.0.0 中加入 work_files/ 复制）。

自测：`python3 tests/selftest.py` 全部通过（统计量与 scipy 1.17 参考值一致；清洗不变量；乱码修复；图件复算）。

1.1.0 新增“运行内公平对照”（`dakit gain`）：每次运行在同一份原始输入上用朴素口径（pandas 默认读入、不去重、不归一标签、-999 等代码按数值）重算同一批结果，与本 Skill 清洗/核对后的结果并排写入 `gain_report.json/.md` 并内嵌到 result.json，逐条列出“朴素分析会出错的数字与结论”。在上面的自建 Wine 案例上（示例，非正式案例结果），它自动给出：品种 1 的酒精均值朴素口径 −3.13、核对后 13.75（1 个 −999 代码进入均值，另有 2 条重复记录被重复计数），组间检验结论随之翻转（朴素 p=0.422，核对后 p<0.001）。增益因此由同次运行的计算证明，而不是靠文字自述；若清洗对结果无影响，报告也如实写“无差异”。

1.2.0 修正真实 UCI 原始文件的读入（用 UCI 原始文件本地复测）：无表头 `iris.data`/`bezdekIris.data` 以前首行被当列名、只剩 149 行，现在识别为无表头，保留 150 行并按 UCI 目录命名列；`wine.sqlite` 中同时有 `notes` 说明表时，以前默认取到 `notes`（1 行），现在跳过说明类表，按行数选 `wine`（178 行）；Concrete 原始长表头中 “strength(MPa, megapascals)” 未加引号时会多拆一列，现在按括号配平合并回 9 列（1030 行）。每项决定都以 `NOTE` 打印并写进 profile 的 `read_notes`。

1.2.0 绘图：同一 x 有多个观测时（如混凝土各龄期多批次），`line` 图以前会把原始行按顺序连成锯齿线，现在按 x 汇总画均值 ± 误差（误差口径写进 spec 和图注），原始点淡色叠底，n<3 的点给出警告；连续变量分组用 `--group-bins`/`--group-cuts` 生成有序分组，分箱表写入 `<前缀>_data.csv`，由图、chartcheck 复算和独立重绘脚本共用。在 UCI 混凝土原始数据上本地复测：3 个水泥用量分组各 343–344 行，chartcheck 12 项全过，独立脚本可重绘。

1.2.1 修正 1.2.0 引入的回归：1.2.0 把“首行过半是数字”判为无表头，会把汇总表里的年份/剂量表头（如 `Sample,2019,2020,2021`）误当数据行。现在仅当首行全部为数字、或文件名与列数都与 UCI 目录（iris/wine/concrete）吻合时才判为无表头；本地复测年份表头、剂量表头、UCI 三个原始文件均正确。

限制：以上是自建案例上的单次对照，不代表平台正式案例的分数；评审为大模型盲评，存在波动。正式案例的字段、单位与规则以运行时输入为准，Skill 不预设答案。
