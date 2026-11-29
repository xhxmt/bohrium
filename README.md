# bohrium

Bohrium Playground 赛题作品。

| 目录 | 题目 | 说明 |
|---|---|---|
| [`reading01/`](reading01/) | 文献文档解析：科研阅读：回答问题，也给出依据（`product-arena-08-3027d350`） | Skill：科研 PDF 版面解析（多栏阅读顺序、章节层级；表格支持多层表头、跨行跨列、单元格换行、无题注表、跨页续表拼接、图片表格 OCR；公式编号；扫描件逐页选语言 OCR），每个区块带页码 + bbox，引文逐字核对，result.json 保留并校验 output_contract 字段。入口：[`reading01/SKILL.md`](reading01/SKILL.md) |
| [`reading10/`](reading10/) | 文献总结与结构化笔记：科研阅读：回答问题，也给出依据（`product-arena-06-6d8cf72b`） | Skill：论文结构化笔记。论文卡片（研究问题/数据/方法与条件/主要发现/结论/局限/后续方向）、与原文章节对齐的逐节笔记、去重知识点；每条带页码 + 块 id + bbox + 逐字引文，笔记中的数值逐个与原文核对，章节覆盖与卡片完整性自动检查，输出 notes.md / notes.jsonl / knowledge.csv 与契约 result.json。入口：[`reading10/SKILL.md`](reading10/SKILL.md) |
