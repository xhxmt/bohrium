# 论文转学术 PPT Skill：`paper-to-academic-pptx`

赛题：论文转学术 PPT（`ppt-c7b80f0d`）。入口 [`SKILL.md`](SKILL.md)，脚本 `scripts/pptkit.py`。

## 用途
把一篇论文（PDF / 结构化 material.json / Markdown）在给定母版模板里做成可讲、可核验、可编辑的学术 PPT：主线按论文自身贡献组织（问题→方法→证据→结论→局限），每页一个主张并挂论文页码/图表编号，图表用论文原图（按题注自动裁切），数字与原文逐个核对，有讲稿备注，能导出 PDF。真实痛点：按段落顺序搬运、图号错位、数字被改写、长句溢出或被压成小字、模板母版被覆盖、换机打开字体崩坏。

不处理：不负责论文精读结论生成、不做科研绘图的再设计、不做学术写作润色；没有 PDF 文本层的扫描页只在有 OCR 时处理并标注不确定。

## 依赖
- Python 3.8+ 标准库即可运行核心流程（无需 python-pptx / pip）。LibreOffice（导出 PDF，可选，缺失时输出明确标注的纯文本预览 PDF）、poppler（pdftotext/pdftoppm/pdfinfo/pdffonts）、Pillow（裁图与缩略图）。
- 实际可用的工具会被检测并写入输出记录。

## 工作流程
1) 读 case/workorder，记下页数、时长、受众、语言、模板；2) `material` 把全部输入拉平为带定位符的语料，`inspect` 模板，`pdftext` 题注与标题；3) 先存 partial result；4) 大块阅读语料，边读边写 storyline.md（每条带定位符）；5) `figcrop-all` 一次按题注裁出全部图表并做健全性检查，`locate` 批量取逐字引文；6) 写 plan.json（版式名、主张式标题、≤5 要点、图/表、备注、来源、计时）；7) `build`→`render`→`check`→`verify` 一条命令串跑，按问题修 plan 重建；8) 合同完整 result.json（内联检查与内容映射）+ reproduce.sh。

## 命令
见 `references/` 下的命令表与规则文档；最小示例见 `examples/`（内容为虚构 EXAMPLE），自测 `python3 tests/selftest.py`。

## 输出
`/app/output/result.json`（保留 case.json 的全部 output_contract 字段与 case_id，状态如实）以及题目要求的成品文件、检查记录、来源映射与复跑脚本。

## 限制
所有自动判断（溢出估算、OCR 定位、颜色吸附、裁图框）都是启发式，均写入记录供人工复核；无法完成的项目列入 exceptions，不伪造。

## 维护
版本 1.1.0（2026-12-20；变更见 SUBMISSION.md）。MIT 许可。
