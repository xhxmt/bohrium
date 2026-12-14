# 科研绘图 G04 文字修正与中英双语排版 Skill：`figure-label-fix-bilingual`

赛题：科研绘图 G04 文字修正与中英双语排版（`challenge-f2630d48`）。入口 [`SKILL.md`](SKILL.md)，脚本 `scripts/relabel.py`。

## 用途
按给定正确文字或已确认中英对照表，修正科研图中的错字、科学符号与单位写法，或生成中文/英文/双语版本，排版清楚且不改动其他图形。真实痛点：生图模型重画时把字写错、把箭头和色块一起改了；长标签换上后拥挤遮挡；中英双语字号失衡；没有逐条核对记录。

不处理：不自行翻译科学术语（只用给定对照表），不为缩短而删限定语，不因提问语言是中文就把要求保持英文的图改成中文，不做图形重绘与配色修改。

## 依赖
- Python 3.8+ 标准库即可运行核心流程（无需 python-pptx / pip）。Pillow（图像编辑）、tesseract（OCR 定位与回读）、fontTools（字形覆盖，可选）。
- 实际可用的工具会被检测并写入输出记录。

## 工作流程
1) 读 case/task/font_rules/capability_scope/术语表，列出每个目标标签（旧文字、批准文字、对象/位置）和语言版本；2) `env` 检查 Pillow/tesseract/CJK 字体，`ocr` 多种分割模式合并得到每行文字与像素框；3) `find` 模糊定位每个标签（或 `plan-terms` 按对照表批量匹配，含被折成两行的标签）；4) edits.json：逐条 old/new/box/对齐/分组；5) `apply` 擦除旧字（平坦或渐变背景按行插值）并按原字号排字（只向确实空白处扩展→小幅缩字→才折行），`uniform_size` 统一同级字号；6) `verify` OCR 回读、批准字符串逐码位排字证明、编辑框外像素零变化；7) 合同 result.json。

## 命令
见 `references/` 下的命令表与规则文档；最小示例见 `examples/`（内容为虚构 EXAMPLE），自测 `python3 tests/selftest.py`。

## 输出
`/app/output/result.json`（保留 case.json 的全部 output_contract 字段与 case_id，状态如实）以及题目要求的成品文件、检查记录、来源映射与复跑脚本。

## 限制
所有自动判断（溢出估算、OCR 定位、颜色吸附、裁图框）都是启发式，均写入记录供人工复核；无法完成的项目列入 exceptions，不伪造。

## 维护
版本 1.0.0（2026-12）。MIT 许可。
