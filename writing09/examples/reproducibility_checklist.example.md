# Reproducibility checklist

| item | status | value | source |
|-|-|-|-|
| code version | given | 3f9a2c1 | train.log:1 |
| environment / software | given | torch 2.1.2; torchvision 0.16.2; numpy 1.26.4; timm (unpinned); cuda 12.1; python 3.10.13 | requirements.txt:1; requirements.txt:2; requirements.txt:3; requirements.txt:4; train.log:2; train.log:2 |
| hardware | given | NVIDIA A100-SXM4-40GB x1 | train.log:3 |
| command | given | python train.py --config config.yaml --lr 0.005 | train.log:5 |
| random seed | given | 42; args.seed | DATA_CARD.md:5; train.py:18 |
| repetitions (done) | given | 1 | notes.md:4 |
| repetitions (planned, not done) | planned only - not done | 3 | notes.md:4 |
| data access | given | https://example.org/plantleaf12 | DATA_CARD.md:6 |
| data version | given | v2.1 | DATA_CARD.md:3 |
| data size | given | 18,600 images | DATA_CARD.md:3 |
| data split | given | 7:1:2; 0.1; 0.2; random_split(full, [n - n_val - n_test, n_val, n_test], generator=torch.Generator(); torch.Generator( | DATA_CARD.md:5; config.yaml:17; config.yaml:18; train.py:21; train.py:21 |
