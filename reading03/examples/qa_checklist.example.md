> 示例输出（示意）

# 译文核验清单（需人工确认）

- 自动检查：数字、引用标记、名称/编号、单位、否定与限定词、术语表、表头单元格数、漏译/未译、长度异常
- 统计：{"segments": 57, "translated": 57, "chars_source": 15478, "checks_open": 0, "reviews": 0, "glossary_terms": 38, "glossary_consistent": 38, "kept_original": 5}

## 未解决（CHECK）：0 条


## 建议复核（REVIEW）：0 条


## 译者注（译法依据 / 不确定）

- `p1-b2`：标题按通行中文译名处理，glossary 锁定 attention=注意力，故保留"注意力"字样。
- `p1-b8`："a small fraction" 直译为"一小部分"；"eight GPUs" 中的英文数词按规则写作阿拉伯数字 8，单位保留 GPU。
- `p1-b9`：人名与 tensor2tensor 保留拉丁字母；"countless" 译为"不计其数/无数"，不改变数量含义。
- `p1-b12`：会议名与地名保留原文，NIPS/CA/USA 按术语保留缩写。
- `p2-b1`：原文 "gated recurrent [7] neural networks" 中 neural networks 被共用，译文补足为"门控循环神经网络"；引用标记原样保留。
- `p2-b2`：符号 ht、ht−1、t 按原文保留。
- `p2-b4`："as little as twelve hours" 的"仅/只"程度由"只需……就能"体现；英文数词 twelve 写作 12。
- `p2-b6`："albeit at the cost of" 的让步关系译为"尽管代价是"；模型名 Extended Neural GPU、ByteNet、ConvS2S 原样保留。
- `p2-b7`："intra-attention" 译为"内部注意力"（与 self-attention=自注意力 区分）。
- `p2-b8`：原文 "sequencealigned" 为跨行连字符合并后的缺连字符形式，指 sequence-aligned；"instead of" 的否定对比译为"而非"。
- `p2-b9`："without using" 的否定译为"无需使用"。
- `p2-b11`："one element at a time" 译为"一次一个元素"，保留逐个生成的含义；符号与下标原样保留。
- `p3-b1`："point-wise" 译为"逐位置"，与后文 position-wise 用语一致。
- `p3-b3`：N = 6、dmodel = 512、LayerNorm 等符号与函数名原样保留。
- `p3-b4`："only on the known outputs at positions less than i" 的限定译为"只能……位置小于 i"，不作放宽。
- `p3-b6`：该句在原文中跨页（p3→p4）中断，与 p4-b2 合为一句；此处按原文块边界保留断句，不合并。
- `p4-b0`：该块是图 2 两个子图上方并排的栏目标签（非完整句子），按图注惯例译出，两标签用空格分隔。
- `p4-b2`：原文块 p4-b2 是 p3-b6 同一句的续写，译文加"（续上段）"标记以便回看，句子边界不变。
- `p4-b4`：dk、dv、√dk 等数学符号原样保留。
- `p4-b7`：上标脚注标记 1 保留为独立数字；"identical ... except for" 译为"除……之外完全相同"，不改变否定/排除关系。
- `p4-b8`：原文 "we scale the dot products by √dk 1 ." 因上标折行拆分，实际含义为按 1/√dk 缩放（与式 (1) 一致）；此处保留脚注标记 1、4。
- `p4-b10`：该段原文跨页（p4→p5），已按语义合并为一个段号 p4-b10。
- `p4-b11`：原文脚注开头的"4To"是脚注序号 4 与正文首词 To 在文本层粘连的整体，按核验要求原样保留，后用"说明："给出中文；公式折行求和号按 LaTeX 行内形式保留。
- `p5-b1`："jointly attend to" 译为"同时关注"。
- `p5-b4`：上标/下标因 PDF 文本层顺序不便，按原文线性顺序保留（W i Q 等），未擅自改写矩阵维数。
- `p5-b8`："memory keys and values" 译为"记忆的键和值"（memory 指编码器输出作为记忆）。
- `p5-b10`："up to and including" 的范围限定译为"至多到并包括该位置本身"，保留右端点、不扩大范围；−∞ 原样保留。
- `p5-b12`："separately and identically" 译为"分别地、相同地"，保留"对每个位置单独施加"的含义。
- `p5-b14`：kernel size 按术语表译为"卷积核大小"；dff = 2048 原样保留。
- `p5-b15`：标题中 Embeddings 泛指嵌入层，此处不引入术语表条目"嵌入层"以免改变原文用词。
- `p5-b16`：dmodel、√dmodel 原样保留；tokens 译为"词元"（全文统一）。
- `table-1.caption`：表题中的 n、d、k、r 为符号，原样保留；k 对应术语表 kernel size=卷积核大小。
- `table-1.header`：原文表头 PDF 文本层为 5 个单元格（Layer Type | Complexity per Layer | Sequential | Maximum Path Length | Operations），其中后两列原文并列标题为 Sequential Operations，此处按 5 个单元格逐一对应翻译，未合并。
- `p6-b2`：双重否定 "no recurrence and no convolution" 译为"既不包含循环也不包含卷积"。
- `p6-b5`："sinusoid" 译为"正弦曲线"；PEpos、PEpos+k、2π、10000 · 2π 原样保留。
- `p6-b6`："may allow" 的可能性译为"可能使……能"；Table 3 → 表 3，行标 (E) 原样保留。
