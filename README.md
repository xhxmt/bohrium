# bohrium

Bohrium Playground 赛题作品。

| 目录 | 题目 | 说明 |
|---|---|---|
| [`reading01/`](reading01/) | 文献文档解析：科研阅读：回答问题，也给出依据（`product-arena-08-3027d350`） | Skill：科研 PDF 版面解析（多栏阅读顺序、章节层级；表格支持多层表头、跨行跨列、单元格换行、无题注表、跨页续表拼接、图片表格 OCR；公式编号；扫描件逐页选语言 OCR），每个区块带页码 + bbox，引文逐字核对，result.json 保留并校验 output_contract 字段。入口：[`reading01/SKILL.md`](reading01/SKILL.md) |
| [`reading10/`](reading10/) | 文献总结与结构化笔记：科研阅读：回答问题，也给出依据（`product-arena-06-6d8cf72b`） | Skill：论文结构化笔记。论文卡片（研究问题/数据/方法与条件/主要发现/结论/局限/后续方向）、与原文章节对齐的逐节笔记、去重知识点；每条带页码 + 块 id + bbox + 逐字引文，笔记中的数值逐个与原文核对，章节覆盖与卡片完整性自动检查，输出 notes.md / notes.jsonl / knowledge.csv 与契约 result.json。入口：[`reading10/SKILL.md`](reading10/SKILL.md) |
| [`reading03/`](reading03/) | 文献翻译：科研阅读：回答问题，也给出依据（`product-arena-01-5a9928c1`） | Skill：论文翻译与核验。段落级双语对照（段号 = 原文块 id，跨栏/跨页段落合并），术语表锁定并逐段强制核对，逐段核验数字/单位/引用标记/图表公式编号/型号名/否定与限定词/未译/表头单元格；英译中与中译英，分批翻译即时核验，输出 bilingual.md / translation.md / alignment.jsonl / glossary.csv / qa_checklist.md 与契约 result.json。入口：[`reading03/SKILL.md`](reading03/SKILL.md) |
| [`reading15/`](reading15/) | 文献知识图谱构建：科研阅读：回答问题，也给出依据（`product-arena-10-760d1a0b`） | Skill：证据绑定的文献知识图谱。多格式语料加载（任意结构 JSON / JATS XML / Markdown / PDF，识别索引与同篇其他格式，保留组织方段落 ID），节点与边逐条绑定 source_id + paragraph_id + 逐字短引并校验（实体落地、头尾共现、数值、推测/转引强度），跨篇对齐（合并依据 / 实例不得合并 / 单篇证据），实际执行查询，导出 graph.json / CSV / GraphML / SVG 预览与契约 result.json。入口：[`reading15/SKILL.md`](reading15/SKILL.md) |
| [`reading14/`](reading14/) | Nanopublication：科研阅读：回答问题，也给出依据（`product-arena-09-0e8befd4`） | Skill：断言 + 证据 + 来源 → Nanopublication。把论文（PDF / 任意结构 JSON / JATS XML / Markdown）拆成可独立判真假的原子断言（主体-谓词-客体 + 数值/单位 + 条件），每条绑定最小逐字证据与精确位置（来源、段落/块 id、句号、字符偏移、页码、表格行），区分 direct/indirect/hypothesis/cited/negative，元数据只用材料中有出处的值；复合句/数值/推测/转引/极性/主体/重复检查，给定断言校验；导出 TriG / N-Quads / JSON-LD（Head/assertion/provenance/pubinfo 四图）/ JSONL / CSV 与契约 result.json。入口：[`reading14/SKILL.md`](reading14/SKILL.md) |
| [`writing04/`](writing04/) | 参考文献与引用管理：学术写作：完成产物，也保留来源（`product-arena-03-429cc14d`） | Skill：引用管理与核验。从稿件（docx 原位修改 / tex / md）+ 文献库（BibTeX、RIS、EndNote、CNKI/NoteExpress、CSL-JSON、格式化文献表）出发：逐句标出缺来源的论断并插入引用（句内定位）、插入/删除/移动章节后按首次出现自动重编号（正文与文献表同步、区间压缩、输出自检）、可解释的去重（同 DOI/arXiv、中英文题名对、预印本→正式版、同名作者防误合并）、GB/T 7714 / APA 7 / IEEE / Vancouver 格式化与 BibTeX/RIS/CSL 导出、文献表与文献库元数据比对、逐个引用点的核对结论与依据，输出修订稿、引用映射、编号变化、去重报告、修改记录与契约 result.json。入口：[`writing04/SKILL.md`](writing04/SKILL.md) |
