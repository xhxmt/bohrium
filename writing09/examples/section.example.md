## 3 Methods and Experiments

### 3.1 Dataset and splits
We use PlantLeaf-12 {{F6}} ({{F5}} of tomato and pepper leaves in {{F12}} classes: 11 diseases and healthy) {{F1|}}. Images were resized to 256 px on the short side and near-duplicates were removed by perceptual hashing {{F2|}}. The data are split randomly into training, validation and test sets with ratio {{F7}} using seed {{F8}} {{F3|}}; the validation set is used for model selection and the test set only for the final numbers. Data access: {{F9}} (registration required) {{F4|}}.

### 3.2 Model and training
The classifier is a {{F10|ResNet-50}} backbone pretrained on {{F11|ImageNet}} with a {{F12}}-way output layer. Training proceeds as follows:

1. **Input preparation.** Input: training images. Operation: random resized crop to {{F21}} px, horizontal flip and colour jitter {{F22|}}. Output: augmented mini-batches of {{F49}} images.
2. **Optimisation.** Input: mini-batches. Operation: {{F13|SGD}} with momentum {{F15}}, weight decay {{F16|1e-4}}, label smoothing {{F52}} and learning rate {{F53}} under a {{F19}} schedule with {{F20}} warm-up epochs. Output: updated weights after each epoch.
3. **Model selection and stopping.** Input: the validation split. Operation: accuracy after every epoch; training stops after {{F51}} epochs. Output: the final checkpoint; the test split is used only once, for the numbers in Section 3.4.

The learning rate of the final run was {{F53}}; the configured default of 0.01 diverged in the first epochs {{F27|}}.

| Parameter | Value | Applies to | Source |
|---|---|---|---|
| learning rate | {{F53}} | optimizer | train.log:4 |
| momentum | {{F15}} | optimizer | config.yaml:8 |
| weight decay | {{F16|1e-4}} | optimizer | config.yaml:9 |
| batch size | {{F49}} | training loop | train.log:4 |
| epochs | {{F51}} | training loop | train.log:4 |
| warm-up epochs | {{F20}} | schedule | config.yaml:13 |
| label smoothing | {{F52}} | loss | train.log:4 |
| input size | {{F21}} px | data | config.yaml:15 |
| seed | {{F8}} | data split, training | DATA_CARD.md:5 |

### 3.3 Implementation details
Training ran on one {{F48|NVIDIA A100-SXM4-40GB}} with Python {{F47}}, PyTorch {{F45}} (CUDA {{F46}}) and torchvision {{F34}}; the timm version is not pinned {{ASK: which timm version was installed?}}. Code version: commit {{F44}}; command: `{{F55}}`.

### 3.4 Baselines and evaluation
We compare against MobileNetV3-L and ViT-B/16 (timm checkpoints) trained with the same 30-epoch schedule and augmentation {{F28|}}. Test accuracy / macro-F1: ours {{F62}} / {{F63}}; MobileNetV3-L {{F42|85.2 / 0.836}}; ViT-B/16 {{F43|88.1 / 0.866}}. All numbers come from a single run per model {{F29|}} {{ASK: add runs with different seeds and report mean ± std?}}.

### 3.5 Limitations
The model fails on images taken under direct sunlight with strong specular highlights and on early-stage lesions smaller than about 5 px {{F30|}}; it was trained and tested only on greenhouse photographs of tomato and pepper leaves {{F1|}}.
