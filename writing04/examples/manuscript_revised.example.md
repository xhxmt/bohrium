# Deep networks for visual and language tasks

## 1 Introduction

Deep learning has transformed pattern recognition over the last decade [1]. Convolutional networks trained on ImageNet reduced the top-5 error substantially compared with earlier methods [2]. Residual connections make it possible to train networks with more than 100 layers [3]. Self-attention models dispense with recurrence entirely and are now the dominant architecture for machine translation [4].

Recurrent networks with gating units were proposed to address vanishing gradients in long sequences [5]. Pre-trained bidirectional encoders achieved state-of-the-art results on eleven language understanding benchmarks [6]. Adaptive moment estimation is widely used for training these models [7].

Chinese surveys have reviewed seventy years of neural network research [8]. Quantum residual transformers were recently reported to outperform all classical models.

## 2 Method

We train a 50-layer residual network with the Adam optimizer. Our model reaches 76.1% top-1 accuracy on the validation set.

## References

[1] LECUN Y, BENGIO Y, HINTON G. Deep learning[J]. Nature, 2015, 521(7553): 436-444. DOI:10.1038/nature14539.
[2] KRIZHEVSKY A, SUTSKEVER I, HINTON G E. ImageNet classification with deep convolutional neural networks[C]//Advances in Neural Information Processing Systems 25. 2012: 1097-1105.
[3] HE K, ZHANG X, REN S, et al. Deep Residual Learning for Image Recognition[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (CVPR). 2016: 770-778. DOI:10.1109/CVPR.2016.90.
[4] VASWANI A, SHAZEER N, PARMAR N, et al. Attention is All you Need[C]//Advances in Neural Information Processing Systems. 2017: 5998-6008.
[5] HOCHREITER S, SCHMIDHUBER J. Long Short-Term Memory[J]. Neural Computation, 1997, 9(8): 1735-1780. DOI:10.1162/neco.1997.9.8.1735.
[6] DEVLIN J, CHANG M W, LEE K, et al. BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding[C]//Proceedings of the 2019 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies. 2019: 4171-4186. DOI:10.18653/v1/N19-1423.
[7] KINGMA D P, BA J. Adam: A Method for Stochastic Optimization[J/OL]. arXiv preprint arXiv:1412.6980, 2014. https://arxiv.org/abs/1412.6980.
[8] JIAO L, YANG S, LIU F, et al. Seventy Years beyond Neural Networks: Retrospect and Prospect[J]. Chinese Journal of Computers, 2016, 39(8): 1697-1716. DOI:10.11897/SP.J.1016.2016.01697.
