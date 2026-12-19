# SUBMISSION — 科研数据清洗与处理（challenge-a0e888fa）

## 好任务
把科研表格（含从已发表文献转录、带存储/编码故障的汇总表）按数据字典、逐指标单位/QC 规则和清洗工单清洗成可直接统计的表，并交付能逐字段复核的质量报告。真实痛点：缺失码（空白、-999、ND、<LOD、NR）被当成 0 或均值填补；同一样品因大小写/空格变体重复出现；mg/dL 与 µg/L 混排；文件经 Windows 工具导出后 µ 变成 Î¼；质量报告里的数字与清洗后的表对不上。

适用对象：科研人员与研究助理在组会、论文、项目报告前处理实验记录、文献提取表、问卷或数据库导出表。典型输入：CSV/XLSX/JSON/SQLite + 数据字典/工单；期望产出：可直接用于下游统计的结果文件、图件、报告和能复跑的证据链。

明确不处理：不做统计建模与假设检验、不做缺失值插补（除非工单明确给出替代值）、不推断总体统计量、不做数据库运维。

## 好作品
- 入口 `SKILL.md`：编号工作流（每步给出确切命令和产物路径）、Validation 清单、Failure modes 表、预算策略（先存 partial result.json，脚本做计算，模型做判断）。
- `scripts/dakit.py` + `dakit_core.py`：标准库实现的数据工具包（inventory / profile / clean / sql / describe / compare / corr / regress / chisq / plot / chartcheck / fill / checknums / checkpoint / result），可选使用 scipy、matplotlib。
- `references/`：命令表、清洗规则编写指南。
- `examples/`：虚构的最小示例（输入、规则、运行脚本、示意输出，均标注 EXAMPLE）；`tests/selftest.py` 自测。

关键流程：1) 读完字典/QC 规则/工单，把工单拆成 W1..Wn；2) `inventory` + `profile` 一次给出每字段缺失类 token、哨兵值、删失值、非数值、行内单位、大小写变体、乱码单元格、键重复组；3) 立即写 partial 的 result.json；4) 由字典生成 `rules.json`（每条规则带 source 出处）；5) `clean` 产出 cleaned.csv（含 source_row 回指）、flags.csv、changes.csv（原值→新值）、duplicates.json、raw_snapshot（字节拷贝+sha256）、quality_report.json/.md（报告数字由脚本从输出文件重新计数自检）；6) 清洗后再 profile，逐条核对工单；7) 报告数字用 `checknums` 校验；8) 合同完整的 result.json。

方法上的改进：状态分类而不是一个 NA：entry_missing / not_detected / below_lod / not_reported / sentinel_missing / out_of_range_flagged / unit_unknown / unparseable / duplicate_conflict；单位换算按行内单位列执行并同步改写单位列；'mean ± SD' 与 'mean (SD)' 拆列（含小数逗号）；cp1252/GBK/UTF-8 编码候选打分 + 乱码逐格修复并记录；冲突重复保留并标记而非静默取舍；质量报告 self_check 保证报告与表一致；每条命令自动写入 reproduce.sh。

## 好效果
在本地模拟评测环境中（python:3.11 镜像 + numpy/scipy/pandas/matplotlib、无网络；同一 DeepSeek-v4.1-flash 模型，同一案例、同一工具权限，预算 64 次请求/900 秒/16k token）做了 1 组对照：clean/CLEAN-AGG（自建：Meta 分析提取表，cp1252 编码导出，含 ±/括号 SD、小数逗号、mg/dL 与 µg/L 混排、Î¼ 乱码、-999、NR、<0.2、大小写重复、超范围 LDL=33.9）。基础 Agent 与加载本 Skill 的 Agent 都完成了交付；由另一大模型（qwen3.8-max）按本题“实际效果”子项盲评两份产物：基础 Agent 84 分、本 Skill 92 分。评审指出基础 Agent 缺少可执行脚本/运行日志/原始文件哈希、异常字段为空或异常只写在正文里；本 Skill 的产物带原始快照与 sha256、带出处的清洗规则、重复记录去向、报告数字回填与核对、图件元素复算和 reproduce.sh。评审也指出本 Skill 产物文件偏多、个别内部路径未一并交付（已在 1.0.0 中加入 work_files/ 复制）。该对照的第一次运行还暴露了一个真实缺陷：非 UTF-8 文件的编码嗅探把 cp1252 误判为 shift_jis，Agent 只好自己写解码脚本，耗时 742 秒（接近 900 秒预算）；1.0.0 改为候选编码打分（孤立汉字、半角片假名、控制字符惩罚，µ±° 等科学符号加分）并加入自测后，同一案例耗时降到 288 秒，评审分从 89 升到 92。评审对 1.0.0 的剩余意见（合同字段只给路径、换算后原始单位只能从变更日志追溯）已处理：`result --set-csv` 内联清洗表，清洗表新增 `<单位列>_as_reported` 保留原始单位。

自测：`python3 tests/selftest.py` 全部通过（统计量与 scipy 1.17 参考值一致；清洗不变量；乱码修复；图件复算）。

1.1.0 新增“运行内公平对照”（`dakit gain`）：每次运行在同一份原始输入上用朴素口径（pandas 默认读入、不去重、不归一标签、-999 等代码按数值）重算同一批结果，与本 Skill 清洗/核对后的结果并排写入 `gain_report.json/.md` 并内嵌到 result.json，逐条列出“朴素分析会出错的数字与结论”。在上面的自建 Wine 案例上（示例，非正式案例结果），它自动给出：品种 1 的酒精均值朴素口径 −3.13、核对后 13.75（1 个 −999 代码进入均值，另有 2 条重复记录被重复计数），组间检验结论随之翻转（朴素 p=0.422，核对后 p<0.001）。增益因此由同次运行的计算证明，而不是靠文字自述；若清洗对结果无影响，报告也如实写“无差异”。

1.2.0 修正真实 UCI 原始文件的读入（用 UCI 原始文件本地复测）：无表头 `iris.data`/`bezdekIris.data` 以前首行被当列名、只剩 149 行，现在识别为无表头，保留 150 行并按 UCI 目录命名列；`wine.sqlite` 中同时有 `notes` 说明表时，以前默认取到 `notes`（1 行），现在跳过说明类表，按行数选 `wine`（178 行）；Concrete 原始长表头中 “strength(MPa, megapascals)” 未加引号时会多拆一列，现在按括号配平合并回 9 列（1030 行）。每项决定都以 `NOTE` 打印并写进 profile 的 `read_notes`。

1.2.1 修正 1.2.0 引入的回归：1.2.0 把“首行过半是数字”判为无表头，会把汇总表里的年份/剂量表头（如 `Sample,2019,2020,2021`）误当数据行。现在仅当首行全部为数字、或文件名与列数都与 UCI 目录（iris/wine/concrete）吻合时才判为无表头；本地复测年份表头、剂量表头、UCI 三个原始文件均正确。

限制：以上是自建案例上的单次对照，不代表平台正式案例的分数；评审为大模型盲评，存在波动。正式案例的字段、单位与规则以运行时输入为准，Skill 不预设答案。
