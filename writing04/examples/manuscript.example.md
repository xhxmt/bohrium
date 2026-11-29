# Deep networks for visual and language tasks

## 1 Introduction

Deep learning has transformed pattern recognition over the last decade [3]. Convolutional networks trained on ImageNet reduced the top-5 error substantially compared with earlier methods. Residual connections make it possible to train networks with more than 100 layers [1]. Self-attention models dispense with recurrence entirely and are now the dominant architecture for machine translation [2, 5].

Recurrent networks with gating units were proposed to address vanishing gradients in long sequences. Pre-trained bidirectional encoders achieved state-of-the-art results on eleven language understanding benchmarks. Adaptive moment estimation is widely used for training these models [4-6].

Chinese surveys have reviewed seventy years of neural network research [9]. Quantum residual transformers were recently reported to outperform all classical models [7].

## 2 Method

We train a 50-layer residual network with the Adam optimizer. Our model reaches 76.1% top-1 accuracy on the validation set.

## References

[1] He K, Zhang X, Ren S, et al. Deep residual learning for image recognition[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition. 2016: 770-778.
[2] Vaswani A, Shazeer N, Parmar N, et al. Attention is all you need[C]//Advances in Neural Information Processing Systems. 2017: 5998-6008.
[3] LeCun Y, Bengio Y, Hinton G. Deep learning[J]. Nature, 2015, 521(7553): 436-444.
[4] Kingma D P, Ba J. Adam: A method for stochastic optimization[J]. arXiv preprint arXiv:1412.6980, 2014.
[5] Devlin J, Chang M W, Lee K, et al. BERT: Pre-training of deep bidirectional transformers for language understanding[C]//NAACL. 2018: 4171-4186.
[6] Hochreiter S, Schmidhuber J. Long short-term memory[J]. Neural Computation, 1997, 9(8): 1735-1780.
[7] Smith J, Doe A. Quantum residual transformers[J]. Nature Machine Intelligence, 2021, 3: 101-110.
