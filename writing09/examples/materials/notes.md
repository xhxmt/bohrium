Experiment notes
- final run used lr 0.005 because 0.01 diverged in the first epochs
- baselines (MobileNetV3-L, ViT-B/16) trained with the same 30-epoch schedule and augmentation, timm checkpoints
- only one run per model so far; plan 3 seeds before camera-ready
- the model fails on images taken under direct sunlight (strong specular highlights) and on early-stage lesions smaller than ~5 px
