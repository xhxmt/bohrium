# Abstract

With the rapid development of deep learning, graph neural network (GNN) plays an important role in molecular property prediction. However, the existing methods needs a lot of labelled data. In this paper, we propose a pretraining strategy that may improve the accuracy on small data sets. Our method reduces the error by 12.5% on the FreeSolv benchmark [3] and is associated with better calibration (Fig. 2). It is worth noting that the improvement was not observed on datasets with more than 10,000 molecules.

# Introduction

Graph Neural Networks (GNN) have been widely used for molecules [1, 2]. A informations bottleneck exists when the pre-training data is very different from the target task. We do a experiment on three dataset to verify this, and the results shows that the gap is huge.
