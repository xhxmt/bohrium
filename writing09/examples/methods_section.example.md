## 3 Methods and Experiments

### 3.1 Dataset and splits
We use PlantLeaf-12 v2.1 (18,600 images of tomato and pepper leaves in 12 classes: 11 diseases and healthy). Images were resized to 256 px on the short side and near-duplicates were removed by perceptual hashing. The data are split randomly into training, validation and test sets with ratio 7:1:2 using seed 42; the validation set is used for model selection and the test set only for the final numbers. Data access: https://example.org/plantleaf12 (registration required).

### 3.2 Model and training
The classifier is a ResNet-50 backbone pretrained on ImageNet. We train with SGD (momentum 0.9, weight decay 1e-4), batch size 64, for 30 epochs with a cosine schedule and 2 warm-up epochs, label smoothing 0.1 and 224 px inputs with random resized crops, horizontal flips and colour jitter. The learning rate of the final run was 0.005; the configured default of 0.01 diverged in the first epochs.

### 3.3 Implementation details
Training ran on one NVIDIA A100-SXM4-40GB with Python 3.10.13, PyTorch 2.1.2 (CUDA 12.1) and torchvision 0.16.2; the timm version is not pinned [TO CONFIRM: which timm version was installed?]. Code version: commit 3f9a2c1; command: `python train.py --config config.yaml --lr 0.005`.

### 3.4 Baselines and evaluation
We compare against MobileNetV3-L and ViT-B/16 (timm checkpoints) trained with the same 30-epoch schedule and augmentation. Test accuracy / macro-F1: ours 89.7 / 0.881; MobileNetV3-L 85.2 / 0.836; ViT-B/16 88.1 / 0.866. All numbers come from a single run per model [TO CONFIRM: add runs with different seeds and report mean ± std?].

### 3.5 Limitations
The model fails on images taken under direct sunlight with strong specular highlights and on early-stage lesions smaller than about 5 px; it was trained and tested only on greenhouse photographs of tomato and pepper leaves.
