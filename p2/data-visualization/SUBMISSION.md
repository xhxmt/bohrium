# SUBMISSION — 科研数据可视化（challenge-9562cc8d）

## 好任务
把一份科研数据表做成可直接投稿/汇报的图件，同时交付绘图代码、图注和“图上每个元素都能对回源数据”的证据。真实痛点：图型与数据结构不匹配、截断柱状图基线、误差线不说明是 SD/SE/CI、配色在灰度和色觉障碍下不可分、分辨率与栏宽不合规、中文乱码、重跑得到另一张图。

适用对象：科研人员与研究助理在组会、论文、项目报告前处理实验记录、文献提取表、问卷或数据库导出表。典型输入：CSV/XLSX/JSON/SQLite + 数据字典/工单；期望产出：可直接用于下游统计的结果文件、图件、报告和能复跑的证据链。

明确不处理：不做实验设计、统计方法创新、图像后期美化和论文写作。

## 好作品
- 入口 `SKILL.md`：编号工作流（每步给出确切命令和产物路径）、Validation 清单、Failure modes 表、预算策略（先存 partial result.json，脚本做计算，模型做判断）。
- `scripts/dakit.py` + `dakit_core.py`：标准库实现的数据工具包（inventory / profile / clean / sql / describe / compare / corr / regress / chisq / plot / chartcheck / fill / checknums / checkpoint / result），可选使用 scipy、matplotlib。
- `references/`：命令表、方法选择指南、图表选型与导出规范。
- `examples/`：虚构的最小示例（输入、规则、运行脚本、示意输出，均标注 EXAMPLE）；`tests/selftest.py` 自测。

关键流程：1) 读题，记下目的（比较/分布/关系/趋势/构成）、栏宽、dpi、格式、语言；2) `inventory`+`profile`；3) partial result.json；4) 必要时 `clean`；5) 写 figure_plan.md（选型理由与被拒方案）；6) 需要时 `compare`/`corr` 支撑标注；7) `plot` 一次产出 PNG(≥300 dpi)+SVG(活文字)+PDF(嵌入字体)+spec.json+图注；8) `chartcheck` 从源数据重算每个绘制统计量并核对 dpi/英寸尺寸/字体；9) 合同完整 result.json。

方法上的改进：图表选型表把“数据结构×目的”映射到推荐/拒绝图型；Okabe-Ito 色盲安全配色 + 形状/纹理冗余编码（灰度可辨）；箱线图叠加全部观测点并在类别下标 n；误差线定义写入图注；spec.json 记录每个绘制数字，chartcheck 逐元素复算（n、均值、中位数、四分位、SD）；按期刊栏宽（85/180 mm）出图并实测 PNG 物理尺寸；matplotlib 缺失时有 SVG 回退。

## 好效果
在本地模拟评测环境中（python:3.11 镜像 + numpy/scipy/pandas/matplotlib、无网络；同一 DeepSeek-v4.1-flash 模型，同一案例、同一工具权限，预算 64 次请求/900 秒/16k token）做了 1 组对照：viz/VIZ-IRIS（自建：Iris bezdek 版本，单栏 85 mm、300 dpi、PNG+矢量、图注、代码、选型理由与元素核对）。基础 Agent 与加载本 Skill 的 Agent 都完成了交付；由另一大模型（qwen3.8-max）按本题“实际效果”子项盲评两份产物：基础 Agent 91 分、本 Skill 93 分。评审指出基础 Agent 缺少可执行脚本/运行日志/原始文件哈希、异常字段为空或异常只写在正文里；本 Skill 的产物带原始快照与 sha256、带出处的清洗规则、重复记录去向、报告数字回填与核对、图件元素复算和 reproduce.sh。评审也指出本 Skill 产物文件偏多、个别内部路径未一并交付（已在 1.0.0 中加入 work_files/ 复制）。评审认为两者差距小，并指出本 Skill 的绘图代码分散在工具包中、宽度按英寸取整为 3.35 in 而非 85 mm；已增加 `--width-mm` 精确尺寸与每张图独立的 `<name>_plot.py`（仅依赖 matplotlib 的重绘脚本）。

自测：`python3 tests/selftest.py` 全部通过（统计量与 scipy 1.17 参考值一致；清洗不变量；乱码修复；图件复算）。

1.1.0 新增“运行内公平对照”（`dakit gain`）：每次运行在同一份原始输入上用朴素口径（pandas 默认读入、不去重、不归一标签、-999 等代码按数值）重算同一批结果，与本 Skill 清洗/核对后的结果并排写入 `gain_report.json/.md` 并内嵌到 result.json，逐条列出“朴素分析会出错的数字与结论”。在上面的自建 Wine 案例上（示例，非正式案例结果），它自动给出：品种 1 的酒精均值朴素口径 −3.13、核对后 13.75（1 个 −999 代码进入均值，另有 2 条重复记录被重复计数），组间检验结论随之翻转（朴素 p=0.422，核对后 p<0.001）。增益因此由同次运行的计算证明，而不是靠文字自述；若清洗对结果无影响，报告也如实写“无差异”。

1.2.0 修正真实 UCI 原始文件的读入（用 UCI 原始文件本地复测）：无表头 `iris.data`/`bezdekIris.data` 以前首行被当列名、只剩 149 行，现在识别为无表头，保留 150 行并按 UCI 目录命名列；`wine.sqlite` 中同时有 `notes` 说明表时，以前默认取到 `notes`（1 行），现在跳过说明类表，按行数选 `wine`（178 行）；Concrete 原始长表头中 “strength(MPa, megapascals)” 未加引号时会多拆一列，现在按括号配平合并回 9 列（1030 行）。每项决定都以 `NOTE` 打印并写进 profile 的 `read_notes`。

1.2.0 绘图：同一 x 有多个观测时（如混凝土各龄期多批次），`line` 图以前会把原始行按顺序连成锯齿线，现在按 x 汇总画均值 ± 误差（误差口径写进 spec 和图注），原始点淡色叠底，n<3 的点给出警告；连续变量分组用 `--group-bins`/`--group-cuts` 生成有序分组，分箱表写入 `<前缀>_data.csv`，由图、chartcheck 复算和独立重绘脚本共用。在 UCI 混凝土原始数据上本地复测：3 个水泥用量分组各 343–344 行，chartcheck 12 项全过，独立脚本可重绘。

1.2.1 修正 1.2.0 引入的回归：1.2.0 把“首行过半是数字”判为无表头，会把汇总表里的年份/剂量表头（如 `Sample,2019,2020,2021`）误当数据行。现在仅当首行全部为数字、或文件名与列数都与 UCI 目录（iris/wine/concrete）吻合时才判为无表头；本地复测年份表头、剂量表头、UCI 三个原始文件均正确。

限制：以上是自建案例上的单次对照，不代表平台正式案例的分数；评审为大模型盲评，存在波动。正式案例的字段、单位与规则以运行时输入为准，Skill 不预设答案。
