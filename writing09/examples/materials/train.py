import argparse, random
import numpy as np
import torch
from torch.utils.data import random_split

def parse():
    p = argparse.ArgumentParser()
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--lr", type=float, default=0.01, help="base learning rate")
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--epochs", type=int, default=30)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--label-smoothing", type=float, default=0.1)
    return p.parse_args()

def main():
    args = parse()
    torch.manual_seed(args.seed); np.random.seed(args.seed); random.seed(args.seed)
    full = load_dataset("data/plantleaf")
    n = len(full); n_test = int(0.2 * n); n_val = int(0.1 * n)
    train, val, test = random_split(full, [n - n_val - n_test, n_val, n_test], generator=torch.Generator().manual_seed(args.seed))
    model = build_model("resnet50", num_classes=12)
    opt = torch.optim.SGD(model.parameters(), lr=args.lr, momentum=0.9, weight_decay=1e-4)
    criterion = torch.nn.CrossEntropyLoss(label_smoothing=args.label_smoothing)
