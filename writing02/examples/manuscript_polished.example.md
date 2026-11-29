# Abstract

Graph neural networks (GNNs) have become a standard tool for molecular property prediction. However, existing methods require large amounts of labelled data. In this paper, we propose a pre-training strategy that may improve accuracy on small datasets. Our method reduces the error by 12.5% on the FreeSolv benchmark [3] and is associated with better calibration (Fig. 2). Notably, the improvement was not observed on datasets with more than 10,000 molecules.

# Introduction

GNNs have been widely used for molecules [1, 2]. An information bottleneck exists when the pre-training data are very different from the target task. We conducted an experiment on three datasets to verify this, and the results show that the gap is large.
