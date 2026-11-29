# 规则手册：提示、守恒检查、术语与缩写

与 `scripts/plib/rules.py`、`scripts/polish.py` 一一对应。

## 1. 守恒检查（每条改动，原文 vs 改文）

| 类别 | 级别 | 规则 | 例 |
|---|---|---|---|
| 数字 | CHECK | 数字多重集合必须相同（千分位、负号、百分号空格归一化） | 72 h → 3 days ✗ |
| 引用 | CHECK | `[1-4]`、`[5, 6]`、`^[1]^`、`\cite{..}`、`(Smith et al., 2020)` 原样保留 | [1-4] → [1,2] ✗ |
| 公式/交叉引用 | CHECK | `$..$`、`\(..\)`、`\ref{}`、`\eqref{}`、`\label{}` 逐字保留 | |
| 图表编号 | CHECK | Fig./Figure、Table/Tab.、Eq./Equation、Section/Sec.、表/图/式 同义归一后比较 | Fig. 3b → Figure 3b ✓ |
| 否定 | CHECK（丢失）/ REVIEW（新增） | not/no/never/without/fail to/lack…；不/未/无/没/非/否/缺乏/难以/并非（排除"非常""未来""无论""不断""不同"等） | was not effective → was effective ✗ |
| 限定（hedge） | CHECK（减少）/ REVIEW（增加） | may/might/could/can/possibly/likely/suggest/indicate/appear to/seem to/partly；可能/或许/有望/表明/提示/推测/一定程度 | may suppress → suppresses ✗ |
| 强化 | REVIEW | 新增 prove/demonstrate/clearly/significantly/always/all/first/novel/best；证明/证实/显著/明显/必然/完全/首次/最优 | |
| 量词与限制语 | REVIEW | all/most/many/some/few/a few/only/at least/up to/approximately…；所有/大多数/部分/仅/至少/约… 的增减 | only few → only a few（语义变化：几乎没有 → 有一些） |
| 相关→因果 | CHECK | 原文有 associated/correlated/related/linked，改文去掉并新增 cause/lead to/result in/due to/drive | associated with → leads to ✗ |
| 新增因果 | REVIEW | 原文没有因果词而改文出现 | |
| 条件 | REVIEW | if/unless/when/provided that/only if/assuming；如果/若/当/只要/除非 的减少 | |
| 单位 | REVIEW | 数字后的单位必须保留 | 2.1 mS/cm → 2.1 ✗ |
| 名称/标识符 | REVIEW | 含数字的名称、全大写缩写、驼峰名称原样保留 | Li6PS5Cl |
| 改动幅度 | REVIEW | 按词（中文按字）编辑距离 > 55%（类型含 structure/chinglish/translation 时 > 75%） | 整句重写 |
| 类型与理由 | REVIEW | 缺类型、未知类型、缺理由、改文与原文相同 | |
| 术语表 | CHECK | 改文中出现禁用形式（含复数） | data set → dataset |

## 2. 提示（load 时给出，帮助发现原文的错误）

英文：冠词 a/an 与音（排除 one/use/uni/hour/honest/常见缩写）、不可数名词复数（informations、researches、evidences、equipments…）、重复词、双重比较、double article、复数主语 + 单数动词（the/these/few/most… + 复数名词 + needs/shows/has/suffers/is…）、data/criteria/phenomena + is、each/every + 复数动词、comprised of、标点空格、英文中的全角标点；中式英语套话（With the rapid development of…、more and more、play an important role、it is worth noting that、make a research、do an experiment…）；口语与缩约（a lot of、really、huge、amazing、can't、it's…）、宣传与绝对化（revolutionary、groundbreaking、unprecedented、perfect、obviously…）、人称代词；冗余（the fact that、in order to → to、is able to、make use of、堆叠名词化）；英美拼写（任务指定 American/British 时）。

中文：口语与感叹（非常、特别、很多、大家、我们觉得、搞、挺、！）、宣传化与绝对化（首次、首创、填补空白、国际领先、革命性、彻底解决、完美）、半角标点与半角括号、句式杂糅、重复字、"进行+动词"、冗余插入语（基本上、总的来说、可以说）。

LaTeX 命令与公式在提示阶段被屏蔽，不会被当作标点错误。

## 3. 术语与缩写

- 术语表：禁用形式在 load 时列出位置，在 build 时检查每条改文，并对**改后全文**回扫。
- 自动变体：按"小写 + 去连字符/空格 + -ise/-ize、-our/-or、-re/-er 归一"分组，同组出现两种以上写法即为变体（句首大写不算）；build 后仍混用的报 REVIEW，确认无误时写进 `variants_ok`。
- 缩写：`Full Name (ABC)` 形式的定义（首字母须对应）；重复定义、先用后定义、定义后只用一次、未定义却出现 2 次以上的全大写词（排除 DNA、GPU、IEEE 等通用缩写）都会报告。

## 4. 修改类型

grammar（语法）、word_choice（用词）、terminology（术语）、register（语气/语域）、concision（简洁/冗余）、chinglish（中式英语/直译）、punctuation（标点）、structure（句式/结构）、clarity（清晰）、consistency（一致）、abbreviation（缩写）、spelling（拼写）、translation（翻译）、format（格式）。
