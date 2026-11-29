# 规则手册：去重、编号、放置、格式映射、检查项

本文件与 `scripts/citelib/*.py` 的实现一一对应；改规则时同时改代码和这里。

## 1. 读入

| 来源 | 识别方式 | 说明 |
|---|---|---|
| BibTeX / BibLaTeX | `.bib` 或 `@article{` | 嵌套大括号、`@string`、`#` 拼接；LaTeX 重音解码（`{\"u}`→ü、`{\L}`→Ł）；`eprint`+`archivePrefix` → arXiv 号 |
| RIS | `TY  - ` | `SP`/`EP` 合成页码，`T2`/`JO`/`JF` → 刊名，`DO` → DOI |
| EndNote 标签 | `%0 ` | `%A` 作者、`%J` 刊名、`%R` DOI … |
| PubMed MEDLINE | `PMID- ` | `FAU` 作者、`LID … [doi]` |
| CNKI / NoteExpress / RefWorks | `Title-题名:`、`{Title}:`、`RT ` | 中文字段名自动映射（题名、作者、刊名、年、卷、期、页码、英文篇名、DOI）；作者以 `;` 分隔 |
| CSL-JSON / 任意 JSON | `.json` | 列表或字典里的条目，`author` 为 `{family, given}` 或字符串，`issued.date-parts` |
| 格式化文献表 | 其他文本 | GB/T 7714（`[J]`/`[C]//`/`[M]`）、著者-出版年（`作者. 2016a. 题名`）、APA、IEEE、Vancouver，尽力解析 |
| 稿件 | `.docx` / `.tex` / `.md` / `.txt` | docx 用 zipfile+XML 原位读写，上标 run 读作 `^[1]^`；tex 识别 `\cite`/`\citep`/`\citet`… 与 `thebibliography`/`\bibliography{}` |

引用标记：`[1]`、`[1,3-5]`、`［1］`、`^[1]^`、`<sup>1,2</sup>`、`\cite{a,b}`、`(Smith et al., 2020; Wang, 2019a)`、`（张三等, 2020）`、叙述式 `Smith et al. (2020)` / `张三等(2016)`。

## 2. 去重规则（`dedup.py`，先命中先生效）

| 规则 | 条件 | 决定 |
|---|---|---|
| D1 | 同 DOI（大小写不敏感） | 合并 |
| D2 | 同 arXiv 号（含 `10.48550/arXiv.X` 形式的 DOI） | 合并 |
| D3 | 同 PMID / ISBN | 合并 |
| D4 | 规范化题名相同 + 第一作者姓相同（缺作者时同年） | 合并 |
| D5 | 跨语言：一条的英文题名（CNKI「英文篇名」等）与另一条题名相似度 ≥ 0.9，且同年或同第一作者 | 合并 |
| D6 | 预印本 vs 正式版：题名相似度 ≥ 0.88，同第一作者，年份差 ≤ 2 | 合并，**正式版为规范记录**，预印本号保留 |
| D7 | 题名相似度 ≥ 0.93 + 同第一作者 + 年份差 ≤ 1 | 合并 |
| R1 | 题名相似但第一作者不同或年份差 > 2（如会议原版与多年后的期刊转载版） | 不合并，`REVIEW` 交给 Agent |
| R2 | 题名几乎相同但 DOI 不同 | 不合并，`REVIEW`（不同版本或元数据错误） |
| N1 | 同第一作者、同年份、题名不同 | **永不合并**（同名作者防误合并） |

- 两条 DOI 不同且都不是预印本时，D4–D7 不生效。
- 规范记录：正式版优先 → 与稿件同语种优先 → 字段最全。其他成员只补空字段（预印本不向正式版补年份/卷期/页码），字段冲突记录在 `field_conflicts` 并报 REVIEW；跨语种的刊名不同不算冲突。
- Agent 可用 `merge` / `keep_separate` 覆盖；`keep_separate` 同时拆开传递合并。
- 稿件文献表的每一条（M1、M2…）也参与去重，从而映射到文献库记录；映射不上的就是「不在文献库中」。

## 3. 放置与编号

- 默认插入位置：句末标点之前（`…methods [2].`）；`after` 指定句内短语时插在短语之后。英文稿件沿用原稿「标记前是否有空格」的习惯。
- 同一位置已有标记时合并为一个（`[2,5]`），`separate: true` 另起。
- 编号：顺序编码制按**首次出现**顺序（正文、图表题注、附录按文档顺序）；连续 3 个及以上写成区间 `[3-5]`，否则逗号分隔。
- 著者-出版年制：标签按 GB/T 7714（1 人：姓；2 人：A and B / 甲和乙；3 人及以上：A et al. / 甲等）或 APA（A & B / A et al.）；同标签同年份自动加 a、b（按题名排序）；文献表按语种（中文在前）再按第一作者排序。
- 叙述式引用 `Smith et al. (2020)` 转顺序编码制时保留人名：`Smith et al.[3]`。
- 自检：build 重新读入输出稿件，确认编号从 1 开始按首次出现递增、所有编号都在文献表范围内、文献表条数一致；LaTeX 编译后检查未定义引用。

## 4. 格式映射（`styles.py`）

| 类型 | GB/T 7714 标识 | 必需字段（缺失时报告，不补写） |
|---|---|---|
| article 期刊论文 | [J] | 作者、题名、刊名、年、卷、页码 |
| conference 会议论文 | [C]// | 作者、题名、会议录名、年、页码 |
| book 专著 | [M] | 作者、题名、出版者、年 |
| chapter 析出文献 | [M]// | 作者、题名、书名、出版者、年 |
| thesis 学位论文 | [D] | 作者、题名、授予单位、年 |
| report 报告 | [R] | 作者、题名、年 |
| preprint 预印本 | [J/OL]（arXiv preprint arXiv:xxxx） | 作者、题名、年 |
| web 电子资源 | [EB/OL] | 题名、URL |
| patent / standard / dataset / software | [P] / [S] / [DS] / [CP] | 题名、年 |

- GB/T 作者：姓全大写 + 名首字母（`HE K M`），超过 3 人写前 3 人加 `et al` / `等`；中文作者原样。DOI 写成 `DOI:10.xxxx`。
- APA 7：最多 20 位作者，`&` 连接，DOI 写成 `https://doi.org/…`，刊名与卷号斜体（Markdown `*…*`，docx 转为真斜体）。
- IEEE：名首字母在前，超过 6 人写 `et al.`，`vol.`/`no.`/`pp.`。
- Vancouver：`Surname AB`，最多 6 人，`年;卷(期):页`。
- BibTeX 导出：非 ASCII 拉丁字母转为 LaTeX 命令（`{\L}ukasz`、`J{\"u}rgen`），中文保留（需 xelatex）；页码区间写 `--`。
- `\bibliographystyle` 在目标格式对应的 .bst 已安装时自动替换（IEEE→IEEEtran，GB/T→gbt7714-numerical / gbt7714-author-year，APA→apalike）。

## 5. 检查项

| 级别 | 内容 |
|---|---|
| CHECK | 悬空引用（编号/key/著者年找不到条目）；plan 中未知记录 id、句子 id、短语；DOI 格式错误；年份不合理；输出稿件编号自检失败；LaTeX 未定义引用 |
| REVIEW | 评分 ≥ 2 的论断句仍无引用（且未列入 `no_cite_needed` / `evidence_insufficient`）；引用点缺少依据；核对结论为不支持/矛盾/无关；引用了不在文献库中的条目；引用点与记录题名/摘要没有任何词面重合（同语种时）；疑似重复未决定；合并后字段冲突；目标格式缺少必需字段；LaTeX 错误 |
| FIXED | 著者年同标签加后缀；`\bibliographystyle` 替换 |
| 自动记录 | 文献表与文献库不一致的字段（以文献库为准）、合并依据、编号变化、删除的文献表条目 |

论断句评分（提示用，不是结论）：归属提示语（"研究表明 / has been shown / previous work / 被提出 …"）+2，非本文的定量结论 +1，专有方法名 +0.5，本文工作措辞 −1.5，图表题注 −0.5。
