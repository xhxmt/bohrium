> **示例输出（示意）**：`notes.py build` 对上面的 notes.example.json 渲染出的 notes.md，论文为 arXiv:1706.03762，不是平台正式案例结果。

# 结构化阅读笔记：Attention Is All You Need

- 文件：`paper.pdf`，15 页；作者：Ashish Vaswani; Noam Shazeer; Niki Parmar; Jakob Uszkoreit; Llion Jones; Aidan N. Gomez; Łukasz Kaiser; Illia Polosukhin
- 锚点格式：`p页码·块id`（块 id 对应 `parsed/document.md` 中 `<!-- 块id 页 [bbox] 类型 -->`，bbox 为 PDF pt、左上原点）；«» 内为逐字引文
- 生成：notes.py 1.0；笔记文字由 Agent 根据原文撰写，锚点、引文与数值由脚本逐条核验

**一句话概括**：提出完全基于注意力、不含循环与卷积的 Transformer；WMT 2014 英德 28.4 BLEU、英法 41.8 BLEU，训练成本为此前模型的一小部分。 [p1·p1-b8]

## 论文卡片

| 字段 | 内容 | 来源锚点 |
|---|---|---|
| 研究问题 | 能否去掉循环与卷积、只用注意力机制建模输入输出的全局依赖，从而提高并行度、缩短训练时间？ | [p2·p2-b4 «In this work we propose the Transformer, a model architecture eschewing recurrence and …»] [p2·p2-b2 «This inherently sequential nature precludes parallelization within training examples, …»] |
| 贡献 | 提出 Transformer：编码器-解码器均由堆叠的自注意力与逐位置前馈层构成 | [p3·p3-b1 «The Transformer follows this overall architecture using stacked self-attention and …»] |
| 数据/材料 | WMT 2014 English-German：约 4.5 million 句对，byte-pair encoding 共享词表约 37000 tokens | [p7·p7-b6 «We trained on the standard WMT 2014 English-German dataset consisting of about 4.5 …»] |
|  | WMT 2014 English-French：36M 句，32000 word-piece 词表 | [p7·p7-b6 «For English-French, we used the significantly larger WMT 2014 English-French dataset …»] |
|  | 英语成分句法分析：WSJ 约 40K 训练句（另有半监督设置） | [p9·p9-b6 «We trained a 4-layer transformer with dmodel = 1024 on the Wall Street Journal (WSJ) …»] |
| 方法与条件 | 编码器与解码器各 N = 6 层；多头注意力 h = 8 | [p3·p3-b3 «Encoder: The encoder is composed of a stack of N = 6 identical layers.»] [p5·p5-b5 «In this work we employ h = 8 parallel attention layers, or heads.»] |
|  | 训练条件：1 台机器 8 NVIDIA P100 GPUs；base 模型 100,000 steps（12 hours） | [p7·p7-b8 «We trained the base models for a total of 100,000 steps or 12 hours. For our big …»] |
| 主要发现 | big 模型 EN-DE 28.4 BLEU、EN-FR 41.8 BLEU，训练成本 2.3 · 1019 FLOPs | [p8·table-2 «Transformer (big) \| 28.4 \| 41.8 \| 2.3 · 1019»] |
|  | EN-DE 上比此前最好结果（含集成模型）高出 2.0 BLEU 以上 | [p8·p8-b5 «On the WMT 2014 English-to-German translation task, the big transformer model …»] |
|  | 成分句法分析 WSJ 23 节上取得 91.3 F1（仅 WSJ 训练） | [p10·table-4 «Parser \| Training \| WSJ 23 F1 \|\| Transformer (4 layers) \| WSJ only, discriminative \| 91.3»] |
| 结论 | Transformer 是首个完全基于注意力的序列转导模型，翻译任务上训练明显快于循环或卷积架构并取得新的最好结果 | [p10·p10-b5 «In this work, we presented the Transformer, the first sequence transduction model based …»] [p10·p10-b6 «For translation tasks, the Transformer can be trained significantly faster than …»] |
| 局限 | 对很长的序列，自注意力的计算代价随长度增长；作者提出限制为大小 r 的邻域，但留待未来研究 | [p7·p7-b0 «length n is smaller than the representation dimensionality d, which is most often the …»] |
|  | 实验只覆盖翻译与英语成分句法分析，未评估图像、音频等其他模态 | [p10·p10-b7 «We plan to extend the Transformer to problems involving input and output modalities other …»] |
| 后续方向 | 扩展到文本以外的输入输出模态，研究局部受限注意力以处理大输入；让生成更少顺序依赖 | [p10·p10-b7 «We are excited about the future of attention-based models and plan to apply them to other …»] |

## 章节笔记（顺序与原文章节一致）

### 1 Introduction（p2，`sec-2`）

**本节作用**：动机：循环模型的顺序计算限制并行

- 循环模型沿序列位置顺序计算，样本内无法并行，长序列时受内存限制 [p2·p2-b2 «This inherently sequential nature precludes parallelization within training examples, …»]
- 本文提出完全依赖注意力的 Transformer，8 块 P100 GPU 训练 12 小时即可达到新的翻译最好结果 [p2·p2-b4 «The Transformer allows for significantly more parallelization and can reach a new state …»]

**承接下文**：下一节对比卷积与自注意力的已有工作

### 2 Background（p2，`sec-3`）

**本节作用**：相关工作：减少顺序计算的卷积模型与自注意力

- Extended Neural GPU、ByteNet、ConvS2S 用卷积并行计算，但远距离位置关联的操作数随距离增长 [p2·p2-b6 «The goal of reducing sequential computation also forms the foundation of the Extended …»]
- Transformer 是首个完全依赖自注意力、不用 RNN 或卷积的转导模型 [p2·p2-b9 «To the best of our knowledge, however, the Transformer is the first transduction model …»]

### 3 Model Architecture（p2-6，`sec-4`）

**本节作用**：模型结构

- 编码器与解码器均为 N = 6 层；每层含多头自注意力与逐位置前馈网络，加残差连接与层归一化 [p3·p3-b3 «Encoder: The encoder is composed of a stack of N = 6 identical layers.»]
- 缩放点积注意力按 1/√dk 缩放点积，避免 softmax 梯度过小 [p4·p4-b8 «To counteract this effect, we scale the dot products by √dk 1 .»]
- 使用 h = 8 个注意力头，每头 dk = dv = dmodel/h = 64 [p5·p5-b5 «In this work we employ h = 8 parallel attention layers, or heads. For each of these we …»]
- 用正弦位置编码注入位置信息 [p6·p6-b3 «In this work, we use sine and cosine functions of different frequencies:»]

### 4 Why Self-Attention（p6-7，`sec-13`）

**本节作用**：从计算复杂度、并行度和路径长度比较自注意力与循环/卷积层

- 自注意力层的顺序操作数为常数，循环层需要 O(n) 次顺序操作 [p6·p6-b9 «constant number of sequentially executed operations»] [p6·table-1 «Table 1: Maximum path lengths, per-layer complexity and minimum number of sequential …»]

### 5 Training（p7-8，`sec-14`）

**本节作用**：训练设置

- 8 NVIDIA P100 GPUs；base 每步约 0.4 秒，共 100,000 steps（12 hours）；big 模型训练 300,000 steps（3.5 days） [p7·p7-b8 «For our base models using the hyperparameters described throughout the paper, each …»]
- Adam 优化器，warmup_steps = 4000 [p7·p7-b10 «We used the Adam optimizer [20] with β1 = 0.9, β2 = 0.98 and ϵ = 10−9.»] [p7·p7-b12 «We used warmup_steps = 4000.»]

### 6 Results（p8-10，`sec-19`）

**本节作用**：结果：翻译、模型变体与句法分析

- big 模型 EN-DE 28.4 BLEU，比此前最好结果高 2.0 BLEU 以上 [p8·p8-b5 «On the WMT 2014 English-to-German translation task, the big transformer model …»] [p8·table-2 «MoE [32] | 26.03 | 40.56 | 2.0 · 1019 1.2 · 1020 || Transformer (big) | 28.4 | 41.8 | 2.3 …»]
- EN-FR 41.0 BLEU（正文），训练成本不到此前最好模型的 1/4 [p8·p8-b6 «On the WMT 2014 English-to-French translation task, our big model achieves a BLEU score …»]
- 单头注意力比最佳设置低 0.9 BLEU [p9·p9-b2 «While single-head attention is 0.9 BLEU worse than the best setting, quality also drops …»]

### 7 Conclusion（p10，`sec-23`）

**本节作用**：总结与展望

- 首个完全基于注意力的序列转导模型，翻译训练显著快于循环或卷积架构 [p10·p10-b5 «In this work, we presented the Transformer, the first sequence transduction model based …»]
- 计划扩展到图像、音频、视频等模态 [p10·p10-b7 «We are excited about the future of attention-based models and plan to apply them to other …»]

## 知识点

| 术语 | 类型 | 定义/说明 | 别名 | 锚点 |
|---|---|---|---|---|
| Transformer | method | 完全基于注意力、不含循环与卷积的编码器-解码器序列转导模型 |  | [p1·p1-b8] |
| Scaled Dot-Product Attention | method | 查询与键做点积、除以 √dk 后 softmax，加权求和值 | 缩放点积注意力 | [p4·p4-b4] |
| Multi-Head Attention | method | 把查询、键、值线性投影 h 次并行做注意力后拼接 | 多头注意力 | [p4·p4-b10] |
| self-attention | concept | 关联同一序列不同位置以计算序列表示的注意力 | intra-attention, 自注意力 | [p2·p2-b7] |
| positional encoding | method | 加到嵌入上的不同频率正余弦函数，提供位置信息 | 位置编码 | [p6·p6-b2] |
| BLEU | metric | 翻译质量指标（论文未定义，沿用通用含义） |  | [p8·table-2] |
| WMT 2014 English-German | dataset | 约 4.5 million 句对的英德翻译数据 |  | [p7·p7-b6] |
| label smoothing | method | 训练时 ϵls = 0.1 的标签平滑，损害困惑度但提高 BLEU | 标签平滑 | [p8·p8-b2] |

## 原文未报告

- 随机种子与重复运行的方差

## 不确定 / 需人工确认

- EN-FR big 模型：摘要与表 2 为 41.8，6.1 节正文为 41.0，两处不一致（见 conflicts）

## 材料冲突

- EN-FR BLEU：p1-b8 与 table-2 为 41.8；p8-b6 为 41.0

## 覆盖与核验

- 需覆盖章节 7，已覆盖 7
- 锚点 45 个，引文核验通过 45 个（其中 34 个由脚本从所引区块中逐字选取）
- 笔记中的数值 31 个，在所引原文中找到 31 个
