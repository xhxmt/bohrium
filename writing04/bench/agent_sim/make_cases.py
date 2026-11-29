#!/usr/bin/env python3
"""Build the 3 simulation cases for the citation-management skill.

  python3 make_cases.py TASK_MD

Library records describe real, well-known papers (metadata checked against the publishers' pages);
the abstracts are short paraphrases written for this test, not the original abstracts.
The manuscripts are synthetic texts written for this test.
"""
import json
import os
import shutil
import sys
import zipfile

SIM = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(SIM, "..", "..", "scripts"))
OUT = os.path.join(SIM, "cases")

BIB = r"""
@inproceedings{he2016deep,
  title={Deep Residual Learning for Image Recognition},
  author={He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  booktitle={Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (CVPR)},
  pages={770--778}, year={2016}, doi={10.1109/CVPR.2016.90},
  abstract={Residual learning reformulates layers as learning residual functions with reference to the layer inputs, which makes very deep networks easier to optimize; residual nets with up to 152 layers are evaluated on ImageNet and won ILSVRC 2015 classification.}
}
@article{he2015deep,
  title={Deep Residual Learning for Image Recognition},
  author={He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  journal={arXiv preprint arXiv:1512.03385}, year={2015}, eprint={1512.03385}, archivePrefix={arXiv}
}
@inproceedings{he2016identity,
  title={Identity Mappings in Deep Residual Networks},
  author={He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  booktitle={European Conference on Computer Vision (ECCV)}, pages={630--645}, year={2016}, doi={10.1007/978-3-319-46493-0_38},
  abstract={Analyses the propagation formulation behind residual building blocks and shows that identity skip connections and after-addition activation make training easier; a 1001-layer ResNet is trained on CIFAR.}
}
@inproceedings{vaswani2017attention,
  title={Attention is All you Need},
  author={Vaswani, Ashish and Shazeer, Noam and Parmar, Niki and Uszkoreit, Jakob and Jones, Llion and Gomez, Aidan N. and Kaiser, {\L}ukasz and Polosukhin, Illia},
  booktitle={Advances in Neural Information Processing Systems}, volume={30}, pages={5998--6008}, year={2017},
  abstract={Proposes the Transformer, a sequence transduction architecture based solely on attention mechanisms without recurrence or convolution; it reaches 28.4 BLEU on WMT 2014 English-German translation and trains faster.}
}
@inproceedings{devlin2019bert,
  title={{BERT}: Pre-training of Deep Bidirectional Transformers for Language Understanding},
  author={Devlin, Jacob and Chang, Ming-Wei and Lee, Kenton and Toutanova, Kristina},
  booktitle={Proceedings of the 2019 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies},
  pages={4171--4186}, year={2019}, doi={10.18653/v1/N19-1423},
  abstract={Introduces BERT, which pre-trains deep bidirectional representations from unlabeled text by jointly conditioning on left and right context; fine-tuned BERT obtains new state-of-the-art results on eleven natural language processing tasks.}
}
@misc{devlin2018bert,
  title={BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding},
  author={Devlin, Jacob and Chang, Ming-Wei and Lee, Kenton and Toutanova, Kristina},
  year={2018}, eprint={1810.04805}, archivePrefix={arXiv}, howpublished={arXiv preprint}
}
@article{lecun2015deep,
  title={Deep learning}, author={LeCun, Yann and Bengio, Yoshua and Hinton, Geoffrey},
  journal={Nature}, volume={521}, number={7553}, pages={436--444}, year={2015}, doi={10.1038/nature14539},
  abstract={Review of deep learning: multi-layer models learn representations with multiple levels of abstraction and have dramatically improved speech recognition, visual object recognition and object detection.}
}
@article{hochreiter1997long,
  title={Long Short-Term Memory}, author={Hochreiter, Sepp and Schmidhuber, J{\"u}rgen},
  journal={Neural Computation}, volume={9}, number={8}, pages={1735--1780}, year={1997}, doi={10.1162/neco.1997.9.8.1735},
  abstract={Learning long time lags with recurrent backpropagation fails because the error signal decays; LSTM enforces constant error flow through special units whose multiplicative gates learn to open and close access to it.}
}
@article{krizhevsky2017imagenet,
  title={ImageNet Classification with Deep Convolutional Neural Networks},
  author={Krizhevsky, Alex and Sutskever, Ilya and Hinton, Geoffrey E.},
  journal={Communications of the ACM}, volume={60}, number={6}, pages={84--90}, year={2017}, doi={10.1145/3065386},
  abstract={Journal version of the 2012 ImageNet paper: a large deep convolutional network trained on ImageNet achieved top-5 test error of 15.3% in ILSVRC-2012, far better than the second-best entry.}
}
@article{srivastava2014dropout,
  title={Dropout: A Simple Way to Prevent Neural Networks from Overfitting},
  author={Srivastava, Nitish and Hinton, Geoffrey and Krizhevsky, Alex and Sutskever, Ilya and Salakhutdinov, Ruslan},
  journal={Journal of Machine Learning Research}, volume={15}, number={56}, pages={1929--1958}, year={2014},
  abstract={Dropout randomly drops units and their connections during training, which prevents co-adaptation and reduces overfitting; it improves results on vision, speech and document classification benchmarks.}
}
@inproceedings{ioffe2015batch,
  title={Batch Normalization: Accelerating Deep Network Training by Reducing Internal Covariate Shift},
  author={Ioffe, Sergey and Szegedy, Christian},
  booktitle={Proceedings of the 32nd International Conference on Machine Learning}, pages={448--456}, year={2015}, series={PMLR}, volume={37},
  abstract={Normalizes layer inputs over each mini-batch, which allows much higher learning rates and less careful initialization and reaches the same accuracy with 14 times fewer training steps.}
}
@inproceedings{goodfellow2014generative,
  title={Generative Adversarial Nets},
  author={Goodfellow, Ian and Pouget-Abadie, Jean and Mirza, Mehdi and Xu, Bing and Warde-Farley, David and Ozair, Sherjil and Courville, Aaron and Bengio, Yoshua},
  booktitle={Advances in Neural Information Processing Systems}, volume={27}, pages={2672--2680}, year={2014},
  abstract={Estimates generative models via an adversarial process in which a generator and a discriminator are trained simultaneously in a minimax game.}
}
@inproceedings{ronneberger2015unet,
  title={U-Net: Convolutional Networks for Biomedical Image Segmentation},
  author={Ronneberger, Olaf and Fischer, Philipp and Brox, Thomas},
  booktitle={Medical Image Computing and Computer-Assisted Intervention (MICCAI)}, pages={234--241}, year={2015}, doi={10.1007/978-3-319-24574-4_28},
  abstract={A contracting path and a symmetric expanding path with skip connections enable precise biomedical image segmentation from very few training images.}
}
@inproceedings{brown2020language,
  title={Language Models are Few-Shot Learners},
  author={Brown, Tom and Mann, Benjamin and Ryder, Nick and Subbiah, Melanie and Kaplan, Jared and Dhariwal, Prafulla and others},
  booktitle={Advances in Neural Information Processing Systems}, volume={33}, pages={1877--1901}, year={2020},
  abstract={Scaling a language model to 175 billion parameters (GPT-3) greatly improves task-agnostic few-shot performance, sometimes reaching competitiveness with fine-tuning approaches.}
}
"""

RIS = """TY  - CONF
TI  - ImageNet classification with deep convolutional neural networks
AU  - Krizhevsky, Alex
AU  - Sutskever, Ilya
AU  - Hinton, Geoffrey E.
T2  - Advances in Neural Information Processing Systems 25
PY  - 2012
SP  - 1097
EP  - 1105
AB  - A deep convolutional neural network with five convolutional layers, ReLU units and dropout achieved a top-5 test error of 15.3% in ILSVRC-2012, compared with 26.2% for the second-best entry.
ER  -

TY  - JOUR
TI  - Adam: A Method for Stochastic Optimization
AU  - Kingma, Diederik P.
AU  - Ba, Jimmy
T2  - arXiv
PY  - 2014
UR  - https://arxiv.org/abs/1412.6980
AB  - Adam is a first-order gradient-based optimizer for stochastic objectives based on adaptive estimates of lower-order moments; it is computationally efficient and well suited to large data and parameter counts.
ER  -

TY  - JOUR
TI  - Seventy Years beyond Neural Networks: Retrospect and Prospect
AU  - Jiao, Licheng
AU  - Yang, Shuyuan
AU  - Liu, Fang
AU  - Wang, Shigang
AU  - Feng, Zhixi
T2  - Chinese Journal of Computers
PY  - 2016
VL  - 39
IS  - 8
SP  - 1697
EP  - 1716
DO  - 10.11897/SP.J.1016.2016.01697
ER  -

TY  - JOUR
TI  - Long short-term memory
AU  - Hochreiter, S.
AU  - Schmidhuber, J.
T2  - Neural Computation
PY  - 1997
VL  - 9
IS  - 8
SP  - 1735
EP  - 1780
DO  - 10.1162/NECO.1997.9.8.1735
ER  -
"""

CNKI = """SrcDatabase-来源库: 期刊
Title-题名: 神经网络七十年:回顾与展望
Author-作者: 焦李成;杨淑媛;刘芳;王士刚;冯志玺;
Source-刊名: 计算机学报
Summary-摘要: 回顾神经网络七十年的发展历程，总结其主要理论成果与应用，并展望未来研究方向。
Year-年: 2016
Volume-卷: 39
Period-期: 08
PageCount-页码: 1697-1716
DOI-DOI: 10.11897/SP.J.1016.2016.01697

SrcDatabase-来源库: 图书
Title-题名: 机器学习
Author-作者: 周志华;
Source-刊名: 清华大学出版社
Year-年: 2016
Summary-摘要: 机器学习教材，系统介绍机器学习的基础知识、经典方法与理论。

SrcDatabase-来源库: 图书
Title-题名: 统计学习方法
Author-作者: 李航;
Source-刊名: 清华大学出版社
Year-年: 2012
Summary-摘要: 系统介绍统计学习的主要方法，包括感知机、支持向量机、提升方法、隐马尔可夫模型等。
"""

MS_A = """# Deep architectures for perception and language: a short review

## 1 Introduction

Deep learning has transformed pattern recognition over the last decade [4]. Convolutional networks trained on ImageNet reduced the top-5 error far below earlier methods. Residual connections make it possible to train networks with more than 100 layers [1]. Self-attention models dispense with recurrence entirely and now dominate machine translation [2, 6].

Recurrent networks with gating units were proposed to address vanishing gradients in long sequences. Pre-trained bidirectional encoders achieved state-of-the-art results on eleven language understanding benchmarks. Adaptive moment estimation is widely used for training these models [5-7].

## 2 Regularization and normalization

Dropout prevents co-adaptation of hidden units and reduces overfitting. Normalizing layer inputs over mini-batches allows much higher learning rates [3]. Chinese-language surveys have reviewed seventy years of neural network research [11].

## 3 Outlook

Very large language models show strong few-shot performance. Quantum residual transformers were recently reported to outperform all classical models [8]. In this paper we only consider classical architectures.

## References

[1] He K, Zhang X, Ren S, et al. Deep residual learning for image recognition[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition. 2016: 770-778.
[2] Vaswani A, Shazeer N, Parmar N, et al. Attention is all you need[C]//Advances in Neural Information Processing Systems. 2017: 5998-6008.
[3] Ioffe S, Szegedy C. Batch normalization: accelerating deep network training by reducing internal covariate shift[C]//International Conference on Machine Learning. 2015: 448-456.
[4] LeCun Y, Bengio Y, Hinton G. Deep learning[J]. Nature, 2015, 521(7553): 436-444.
[5] Kingma D P, Ba J. Adam: A method for stochastic optimization[J]. arXiv preprint arXiv:1412.6980, 2014.
[6] Devlin J, Chang M W, Lee K, et al. BERT: Pre-training of deep bidirectional transformers for language understanding[C]//NAACL. 2018: 4171-4186.
[7] Hochreiter S, Schmidhuber J. Long short-term memory[J]. Neural Computation, 1997, 9(8): 1735-1780.
[8] Smith J, Doe A. Quantum residual transformers[J]. Nature Machine Intelligence, 2021, 3: 101-110.
"""

TASK_A = ("Revise the citations of manuscript.md with the provided reference library (library.bib, export.ris, cnki.txt): "
          "convert the reference list to GB/T 7714-2015 numeric style (顺序编码制, bracketed [n]), renumber citations in order of first appearance, "
          "merge duplicate library records and explain each merge, attach a citation to every sentence that states someone else's finding "
          "(only records from the library may be cited), remove citations that do not support their sentence, check every reference against the library "
          "and flag entries that cannot be verified. Deliver the revised manuscript, the synchronised reference list and a sentence-level citation map.")
CONTRACT_A = {"fields": ["case_id", "status", "revised_manuscript", "reference_list", "citation_map", "dedup_decisions", "verification",
                         "change_log", "uncertainties"], "files": ["manuscript_revised.md", "references.bib"]}

MS_B = [("heading", "深度学习方法综述（草稿）", 1),
        ("heading", "一、引言", 2),
        ("para", "深度学习通过多层表示学习显著提升了语音识别和视觉识别的性能^[3]^。残差连接使训练超过100层的网络成为可能^[1]^。机器学习的系统性介绍可参考国内教材^[6]^。", 0),
        ("heading", "二、生成模型", 2),
        ("para", "生成对抗网络通过生成器与判别器的极小极大博弈来学习数据分布^[2]^。", 0),
        ("heading", "三、序列模型", 2),
        ("para", "长短期记忆网络通过门控单元保持误差的恒定流动^[4]^。自注意力模型完全摒弃了循环结构^[5]^。", 0),
        ("heading", "四、医学图像分割", 2),
        ("para", "U-Net 采用编码—解码结构和跳跃连接，可以用很少的标注图像完成精确分割。", 0),
        ("heading", "参考文献", 2),
        ("para", "[1] HE K, ZHANG X, REN S, et al. Deep residual learning for image recognition[C]//CVPR. 2016: 770-778.", 0),
        ("para", "[2] GOODFELLOW I, POUGET-ABADIE J, MIRZA M, et al. Generative adversarial nets[C]//NIPS. 2014: 2672-2680.", 0),
        ("para", "[3] LECUN Y, BENGIO Y, HINTON G. Deep learning[J]. Nature, 2015, 521(7553): 436-444.", 0),
        ("para", "[4] HOCHREITER S, SCHMIDHUBER J. Long short-term memory[J]. Neural Computation, 1997, 9(8): 1735-1780.", 0),
        ("para", "[5] VASWANI A, SHAZEER N, PARMAR N, et al. Attention is all you need[C]//NIPS. 2017: 5998-6008.", 0),
        ("para", "[6] 周志华. 机器学习[M]. 北京: 清华大学出版社, 2016.", 0)]
TASK_B = ("对 Word 稿件 draft.docx 做引用整理：删除“二、生成模型”一节（连同其中的引用），把“四、医学图像分割”移到“三、序列模型”之前并相应调整章节序号，"
          "为缺少来源的论断补充文献库中的文献，按 GB/T 7714—2015 顺序编码制（上标）依首次出现顺序重新编号，正文上标与文末参考文献表必须同步，"
          "交付可继续编辑的 docx、修改记录与人工确认项。文献库：library.bib、cnki.txt。")
CONTRACT_B = {"fields": ["case_id", "status", "修订稿", "参考文献表", "引用对照", "编号变化", "修改记录", "人工确认项", "不确定项"],
              "files": ["draft_revised.docx"]}

MS_C = """# Notes on network training

Deep convolutional networks won the ImageNet challenge by a large margin [1]. Dropout reduces overfitting by randomly dropping units during training [2]. Batch normalization was introduced to stabilise the training of recurrent language models [3]. Residual networks with identity shortcuts are easier to optimise [4], and identity mappings with pre-activation allow training a 1001-layer network [5].

Generative adversarial nets train a generator against a discriminator [6]. Pre-training bidirectional encoders on unlabeled text improves eleven language tasks [7].

## References

[1] Krizhevsky, A., Sutskever, I., & Hinton, G. E. (2012). ImageNet classification with deep convolutional neural networks. Advances in Neural Information Processing Systems, 25, 1097-1105.
[2] Srivastava, N., Hinton, G., Krizhevsky, A., Sutskever, I., & Salakhutdinov, R. (2014). Dropout: A simple way to prevent neural networks from overfitting. Journal of Machine Learning Research, 15(56), 1929-1958.
[3] Ioffe, S., & Szegedy, C. (2015). Batch normalization: Accelerating deep network training by reducing internal covariate shift. ICML, 448-456.
[4] He, K., Zhang, X., Ren, S., & Sun, J. (2015). Deep residual learning for image recognition. arXiv:1512.03385.
[5] He, K., Zhang, X., Ren, S., & Sun, J. (2016). Identity mappings in deep residual networks. ECCV, 630-645.
[6] Goodfellow, I., et al. (2014). Generative adversarial nets. NIPS, 2672-2680.
[7] Devlin, J., Chang, M.-W., Lee, K., & Toutanova, K. (2018). BERT: Pre-training of deep bidirectional transformers for language understanding. arXiv:1810.04805.
"""
TASK_C = ("Convert notes.md from numbered citations to APA 7th edition author-date citations (in-text and reference list), "
          "using the published version of each work when the library has one (merge preprint and published records), "
          "check that every cited work actually supports its sentence and correct or remove citations that do not, "
          "and report every change. Library: library.bib, export.ris.")
CONTRACT_C = {"fields": ["case_id", "status", "revised_text", "references_apa", "citation_checks", "merged_records", "changes", "uncertainties"]}


def write(d, name, text):
    with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
        fh.write(text.lstrip("\n"))


def main():
    task_md = sys.argv[1]
    from citelib import manuscript as M
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for cid, files, task, contract in (
            ("sim-a-gbt-renumber-verify", {"manuscript.md": MS_A, "library.bib": BIB, "export.ris": RIS, "cnki.txt": CNKI}, TASK_A, CONTRACT_A),
            ("sim-b-docx-sections-zh", {"library.bib": BIB, "cnki.txt": CNKI}, TASK_B, CONTRACT_B),
            ("sim-c-apa-authoryear", {"notes.md": MS_C, "library.bib": BIB, "export.ris": RIS}, TASK_C, CONTRACT_C)):
        d = os.path.join(OUT, cid)
        os.makedirs(d)
        for n, t in files.items():
            write(d, n, t)
        if cid.startswith("sim-b"):
            M.write_min_docx(os.path.join(d, "draft.docx"), MS_B)
        mats = [{"path": "/input/" + n, "role": "manuscript" if n.startswith(("manuscript", "notes", "draft")) else "reference library"}
                for n in sorted(os.listdir(d))]
        json.dump({"case_id": cid, "task": task, "materials": mats, "output_contract": contract},
                  open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        shutil.copyfile(task_md, os.path.join(d, "task.md"))
        print(cid, sorted(os.listdir(d)))


if __name__ == "__main__":
    main()
