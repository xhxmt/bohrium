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
在本地模拟评测环境中（python:3.11 镜像 + numpy/scipy/pandas/matplotlib、无网络；DeepSeek-v4.1-flash，预算 64 次请求/900 秒/16k token）对 viz/VIZ-IRIS（自建：Iris bezdek 版本，单栏 85 mm、300 dpi、PNG+矢量、图注、代码、选型理由与元素核对） 做了基础 Agent 与加载本 Skill 的对照运行，两者都产出了合同完整的 result.json；本 Skill 额外交付规则表、逐格标记、变更日志、自检通过的质量报告与可复跑脚本。该对照中发现并修复了一个真实缺陷：非 UTF-8 文件的编码嗅探曾把 cp1252 误判为 shift_jis，导致 Agent 自行写解码脚本、耗时接近预算；1.0.0 已改为候选编码打分（孤立汉字、半角片假名、控制字符惩罚，µ±° 等科学符号加分），并加入自测。

自测：`python3 tests/selftest.py` 全部通过（统计量与 scipy 1.17 参考值一致；清洗不变量；乱码修复；图件复算）。

限制：以上是自建案例上的单次对照，不代表平台正式案例的分数；评审为大模型盲评，存在波动。正式案例的字段、单位与规则以运行时输入为准，Skill 不预设答案。
