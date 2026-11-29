> **示例输出（示意）**：本地模拟中 deepseek-v4.1-flash 加载本 Skill 对 arXiv:1706.03762 摘要与第 1–3 节的翻译结果（节选前若干段），不是平台正式案例结果。

# 双语对照：注意力就是你所需要的一切

- 方向：en-zh；段落 57（已译 57）；段号 = 原文块 id（`parsed/document.md` 中 `<!-- 块id 页 [bbox] -->`），跨栏/跨页续接段合并为一段并列出全部块 id
- 公式、参考文献列表、作者与单位保留原文（见文末清单）；术语表见 `glossary.csv`；需人工确认项见 `qa_checklist.md`

**[p1-b2 · p1 · title]**

Attention Is All You Need

> 注意力就是你所需要的一切
>
> 【译注】标题按通行中文译名处理，glossary 锁定 attention=注意力，故保留"注意力"字样。

**[p1-b7 · p1 · heading]**

Abstract

> 摘要

**[p1-b8 · p1 · abstract]**

The dominant sequence transduction models are based on complex recurrent or convolutional neural networks that include an encoder and a decoder. The best performing models also connect the encoder and decoder through an attention mechanism. We propose a new simple network architecture, the Transformer, based solely on attention mechanisms, dispensing with recurrence and convolutions entirely. Experiments on two machine translation tasks show these models to be superior in quality while being more parallelizable and requiring significantly less time to train. Our model achieves 28.4 BLEU on the WMT 2014 Englishto-German translation task, improving over the existing best results, including ensembles, by over 2 BLEU. On the WMT 2014 English-to-French translation task, our model establishes a new single-model state-of-the-art BLEU score of 41.8 after training for 3.5 days on eight GPUs, a small fraction of the training costs of the best models from the literature. We show that the Transformer generalizes well to other tasks by applying it successfully to English constituency parsing both with large and limited training data.

> 主流的序列转换模型基于复杂的循环神经网络或卷积神经网络，其中包含一个编码器和一个解码器。性能最好的模型还通过注意力机制把编码器和解码器连接起来。我们提出一种全新的简单网络架构——Transformer，它完全基于注意力机制，彻底摒弃了循环和卷积。在两个机器翻译任务上的实验表明，这些模型在质量上更优，同时更易于并行化，训练所需时间也显著减少。在 WMT 2014 英德翻译任务上，我们的模型达到 28.4 BLEU，比现有最佳结果（包括集成模型）高出 2 BLEU 以上。在 WMT 2014 英法翻译任务上，我们的模型在 8 块 GPU 上训练 3.5 天后，创下 41.8 的单模型最优 BLEU 成绩，训练成本仅为文献中最佳模型的一小部分。我们还把 Transformer 成功应用于英语成分句法分析（同时使用大规模和有限的训练数据），表明它能很好地泛化到其他任务。
>
> 【译注】"a small fraction" 直译为"一小部分"；"eight GPUs" 中的英文数词按规则写作阿拉伯数字 8，单位保留 GPU。

**[p1-b9 · p1 · footnote]**

∗Equal contribution. Listing order is random. Jakob proposed replacing RNNs with self-attention and started the effort to evaluate this idea. Ashish, with Illia, designed and implemented the first Transformer models and has been crucially involved in every aspect of this work. Noam proposed scaled dot-product attention, multi-head attention and the parameter-free position representation and became the other person involved in nearly every detail. Niki designed, implemented, tuned and evaluated countless model variants in our original codebase and tensor2tensor. Llion also experimented with novel model variants, was responsible for our initial codebase, and efficient inference and visualizations. Lukasz and Aidan spent countless long days designing various parts of and implementing tensor2tensor, replacing our earlier codebase, greatly improving results and massively accelerating our research.

> ∗同等贡献。作者排序为随机顺序。Jakob 提出用自注意力取代 RNN，并启动了对这一想法的评估工作。Ashish 与 Illia 一起设计并实现了最初的 Transformer 模型，并深度参与了本工作的各个方面。Noam 提出了缩放点积注意力、多头注意力和无参数位置表示，并成为几乎参与每个细节的另一位作者。Niki 在最初的代码库和 tensor2tensor 中设计、实现、调优并评估了不计其数的模型变体。Llion 也试验了新的模型变体，负责我们最初的代码库以及高效推理和可视化。Lukasz 和 Aidan 花了无数漫长的日子设计 tensor2tensor 的各个部分并加以实现，替换了我们早先的代码库，大幅改善了结果并极大加快了我们的研究。
>
> 【译注】人名与 tensor2tensor 保留拉丁字母；"countless" 译为"不计其数/无数"，不改变数量含义。

**[p1-b10 · p1 · footnote]**

†Work performed while at Google Brain.

> †在 Google Brain 工作期间完成。

**[p1-b11 · p1 · footnote]**

‡Work performed while at Google Research.

> ‡在 Google Research 工作期间完成。

**[p1-b12 · p1 · footnote]**

31st Conference on Neural Information Processing Systems (NIPS 2017), Long Beach, CA, USA.

> 第 31 届神经信息处理系统大会（NIPS 2017），Long Beach, CA, USA。
>
> 【译注】会议名与地名保留原文，NIPS/CA/USA 按术语保留缩写。

**[p2-b0 · p2 · heading]**

1 Introduction

> 1 引言

**[p2-b1 · p2 · paragraph]**

Recurrent neural networks, long short-term memory [13] and gated recurrent [7] neural networks in particular, have been firmly established as state of the art approaches in sequence modeling and transduction problems such as language modeling and machine translation [35, 2, 5]. Numerous efforts have since continued to push the boundaries of recurrent language models and encoder-decoder architectures [38, 24, 15].

> 循环神经网络，尤其是长短期记忆 [13] 和门控循环 [7] 神经网络，已被牢固确立为序列建模和转换问题（如语言建模和机器翻译 [35, 2, 5]）中的最先进方法。此后大量工作不断推进循环语言模型和编码器-解码器架构的边界 [38, 24, 15]。
>
> 【译注】原文 "gated recurrent [7] neural networks" 中 neural networks 被共用，译文补足为"门控循环神经网络"；引用标记原样保留。

**[p2-b2 · p2 · paragraph]**

Recurrent models typically factor computation along the symbol positions of the input and output sequences. Aligning the positions to steps in computation time, they generate a sequence of hidden states ht, as a function of the previous hidden state ht−1 and the input for position t. This inherently sequential nature precludes parallelization within training examples, which becomes critical at longer sequence lengths, as memory constraints limit batching across examples. Recent work has achieved significant improvements in computational efficiency through factorization tricks [21] and conditional computation [32], while also improving model performance in case of the latter. The fundamental constraint of sequential computation, however, remains.

> 循环模型通常沿输入和输出序列的符号位置来分解计算。把位置对齐到计算时间步，它们生成隐状态序列 ht，作为前一隐状态 ht−1 和位置 t 处输入的函数。这种固有的顺序性排斥了训练样本内部的并行化，而在序列较长时这一点变得关键，因为内存限制会限制跨样本的批处理。近期工作通过分解技巧 [21] 和条件计算 [32] 在计算效率上取得了显著改进，其中后者还同时改善了模型性能。然而，顺序计算这一根本限制依然存在。
>
> 【译注】符号 ht、ht−1、t 按原文保留。

**[p2-b3 · p2 · paragraph]**

Attention mechanisms have become an integral part of compelling sequence modeling and transduction models in various tasks, allowing modeling of dependencies without regard to their distance in the input or output sequences [2, 19]. In all but a few cases [27], however, such attention mechanisms are used in conjunction with a recurrent network.

> 注意力机制已成为各种任务中极具表现力的序列建模和转换模型不可或缺的一部分，它使得依赖关系的建模无需考虑其在输入或输出序列中的距离 [2, 19]。然而，除了少数情况 [27] 之外，这类注意力机制都与循环网络结合使用。

**[p2-b4 · p2 · paragraph]**

In this work we propose the Transformer, a model architecture eschewing recurrence and instead relying entirely on an attention mechanism to draw global dependencies between input and output. The Transformer allows for significantly more parallelization and can reach a new state of the art in translation quality after being trained for as little as twelve hours on eight P100 GPUs.

> 在本工作中，我们提出 Transformer，一种摒弃循环、转而完全依赖注意力机制来建立输入与输出之间全局依赖的模型架构。Transformer 允许显著更多的并行化，并且只需在 8 块 P100 GPU 上训练 12 小时，就能达到新的翻译质量最优水平。
>
> 【译注】"as little as twelve hours" 的"仅/只"程度由"只需……就能"体现；英文数词 twelve 写作 12。

**[p2-b5 · p2 · heading]**

2 Background

> 2 背景

