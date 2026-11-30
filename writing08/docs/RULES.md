# 规则手册：证据卡、核对与提示

与 `scripts/introkit.py` 对应。

## 1. 材料分类（load）

| 类别 | 判据 |
|---|---|
| 相关文献库 | `.bib/.ris/.enw/.nbib/.csl`；文件名含 related/librar/refer/corpus/papers/literature/bib/cited/文献/参考/相关 的 JSON 或文本（JSON 列表的每个对象为一篇文献，title/authors/year/venue/doi/abstract 之外的长文本字段进入证据卡） |
| 全文 | PDF（按 DOI、文件名中的 key、题名前 50 字符匹配到文献卡） |
| 阅读笔记 | 文件名含 note/summary/review/reading/笔记/摘记；按标题或 key 切分到对应文献卡 |
| 草稿 | 文件名含 draft/草稿/初稿/待修改：作为本文材料中的 draft，不能作为证据，也不算数字来源 |
| 本文材料 | 其余文件（方法说明、结果 CSV/JSON、要点…），逐句编号 O<文件>#s<句> |

## 2. 证据卡

每篇文献一个 key（文献库的 key；缺失时为 第一作者+年份），重复记录按以下规则合并（先命中者为准，别名可继续使用）：D1 同 DOI；D2 同 arXiv 号；D3 同 PMID/ISBN；D4 规范化题名相同且第一作者姓相同（缺作者时同年）；D5 中英文题名互为对照；D6 预印本与正式发表版（题名相似度 ≥0.88、同第一作者、年份差 ≤2，以正式版为准）；D7 题名几乎相同（≥0.93）+ 同第一作者 + 年份差 ≤1。合并记录与依据写入 state.json 的 `dedup`。证据编号：`key#a<n>` 摘要、`key#<字段前三个字母><n>` JSON 字段（如 `#fin1`、`#lim1`）、`key#f<n>` 全文、`key#n<n>` 笔记。类型：

| 类型 | 判据 |
|---|---|
| limitation | 字段名含 limit/weak/drawback/局限/不足，或句中有 however、only、cannot、fail、does not、restricted、assume、require、quadratic、must/has to be chosen、per task、fixed pattern/length、does not adapt、approximation error、仅、无法、难以、依赖、未能、尚未、缺乏、只研究… |
| result | 字段名含 result/finding/结果，或有结果词且含数字 |
| method | we propose/present/introduce、本文提出… |
| context | 其他 |

## 3. 核对（build）

| 级别 | 规则 |
|---|---|
| CHECK | 引用的 key 不在文献库；证据编号不存在；关于他人工作的句子中的数字不在所引文献的证据/元数据中；关于本文的数字不在本文材料中（草稿除外）；引用了草稿句子作为证据；草稿中不在文献库的引用仍被引用；没有 intro.md |
| REVIEW | 引用他人工作的句子没有该文献的证据编号（也没有 `{{JUDGE}}`）；证据编号属于本句未引用的文献；贡献句没有本文证据；全部研究空白句都没有 limitation 证据；相关工作逐篇罗列（≥ 60% 的句子以作者名开头）；没有 `groups`；分组不足两篇或分组文献未在正文引用；空话式背景；任务要求的部分缺失；文献库中有未引用的工作（可在 `not_cited` 说明）；参考文献缺必需字段 |

数字：忽略年份和 ≤ 3 的整数；千分位逗号归一化。

## 4. 引用格式

`[@key]`、`[@k1; @k2]` 或 `\cite{k1,k2}`。顺序编码制按首次出现编号；著者-出版年制同标签同年份自动加 a/b。支持 GB/T 7714—2015 顺序编码制与著者-出版年制、APA 7、IEEE、Vancouver（实现见 `scripts/ilib/styles.py`）；缺失的卷、期、页码、DOI 不补写，只在 REVIEW 和 uncertainties 中列出。任务要求其他期刊格式时用最接近的一种并写明。
