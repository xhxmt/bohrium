# Reproducibility checklist

| item | status | value | source |
|-|-|-|-|
| code version | given | 3f9a2c1 | train.log:1 |
| environment / software | given | 2.1.2 | requirements.txt:1 |
| hardware | given | NVIDIA A100-SXM4-40GB x1 | train.log:3 |
| command | given | python train.py --config config.yaml --lr 0.005 | train.log:5 |
| random seed | given | 42 | DATA_CARD.md:5 |
| repetitions | given | 1 | notes.md:4 |
| data access | given | https://example.org/plantleaf12 | DATA_CARD.md:6 |
| data version | given | v2.1 | DATA_CARD.md:3 |
| data split | given | 7:1:2 | DATA_CARD.md:5 |
