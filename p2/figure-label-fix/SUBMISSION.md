# SUBMISSION — 科研绘图 G04 文字修正与中英双语排版（challenge-f2630d48）

## 好任务
按给定正确文字或已确认中英对照表，修正科研图中的错字、科学符号与单位写法，或生成中文/英文/双语版本，排版清楚且不改动其他图形。真实痛点：生图模型重画时把字写错、把箭头和色块一起改了；长标签换上后拥挤遮挡；中英双语字号失衡；没有逐条核对记录。

不处理：不自行翻译科学术语（只用给定对照表），不为缩短而删限定语，不因提问语言是中文就把要求保持英文的图改成中文，不做图形重绘与配色修改。

## 好作品
- 入口 `SKILL.md`：编号工作流（每步给出确切命令与产物路径）、时间闸门、Validation 清单、Failure modes 表。
- `scripts/relabel.py`：本作品原创的标准库实现脚本。
- `references/`：命令表与规则文档；`examples/`：虚构最小示例（标注 EXAMPLE）；`tests/selftest.py`：不依赖二进制样例的自测。

关键流程：1) 读 case/task/font_rules/capability_scope/术语表，列出每个目标标签（旧文字、批准文字、对象/位置）和语言版本；2) `env` 检查 Pillow/tesseract/CJK 字体，`ocr` 多种分割模式合并得到每行文字与像素框；3) `find` 模糊定位每个标签（或 `plan-terms` 按对照表批量匹配，含被折成两行的标签）；4) edits.json：逐条 old/new/box/对齐/分组；5) `apply` 擦除旧字（平坦或渐变背景按行插值）并按原字号排字（只向确实空白处扩展→小幅缩字→才折行），`uniform_size` 统一同级字号；6) `verify` OCR 回读、批准字符串逐码位排字证明、编辑框外像素零变化；7) 合同 result.json。

方法上的改进：面向纯文本模型的确定性改字流水线：OCR 定位 + 用同一字体按旧文字墨迹高度反推原字号；字体按字形覆盖实测选择（CJK 自动）；排版策略有序可解释（layout_strategy 记录）；希腊字母等形近字的容错回读；编辑框外逐像素比较证明“不该改的没改”；生图模型仅可用于复杂背景修复，最终文字一律按批准字符串排版。

## 好效果
在本地模拟评测环境（python:3.11 + Pillow + tesseract eng/chi_sim + Noto CJK；DeepSeek-v4.1-flash，64 次/900 秒）中用 3 张自制科研图做对照：A 类风湿关节炎通路图定点修正 3 处（MAPs→MMPs、inflamation→inflammation、TNF-a→TNF-α）。本 Skill 的 Agent 交付的 figure.png 三处修改 OCR 回读全部匹配（希腊字母按形近容错 + 批准字符串逐码位排字证明）、编辑框外像素变化为 0、字体与原图一致、同字号，labels_check.json all_pass=true。该次运行耗时 778 秒，主要因多个模拟并发导致 tesseract 争用 CPU，以及 Agent 自写像素检查；1.0.0 已改为 tesseract 单线程、默认两种分割模式、大图不放大，SKILL 明确 verify 即质检并设时间闸门。工具层面另用两张图验证：按确认词表把 5 个流程图标签转中文（含被折成两行的 'Feature extraction'），统一字号后 verify 全通过；渐变背景上的中文替换按行插值擦除无残影。

限制：以上为自建案例上的对照，不代表平台正式案例分数；评审为大模型盲评，存在波动。
