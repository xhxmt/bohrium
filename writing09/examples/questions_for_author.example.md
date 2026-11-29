# Questions for the author / 待作者确认

1. [repro/unpinned packages] Which versions of timm were installed (unpinned in the requirements)?  (marked in text / answered)
2. [setup/single run] Results come from a single run: report this, or add runs with different seeds and give mean ± std?  (marked in text / answered)
3. [text/ASK] which timm version was installed?  (marked in text)
4. [text/ASK] add runs with different seeds and report mean ± std?  (marked in text)
5. [conflict/learning_rate] Which value ran: 0.01 (config.yaml:7) / 0.005 (train.log:4)?  (resolved: 0.005 ran (train.log:4 Namespace and command line); config.yaml/train.py default 0.01 diverged (notes.md:2))
