#!/usr/bin/env python3
"""Build the 3 simulation cases for the methods-section skill (synthetic materials written for this test).

  python3 make_cases.py TASK_MD
"""
import json
import os
import shutil
import sys

SIM = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(SIM, "cases")

A = {
"config.json": json.dumps({"model_name_or_path": "distilbert-base-uncased", "num_labels": 3, "max_seq_length": 256, "learning_rate": 2e-5,
                           "per_device_train_batch_size": 32, "num_train_epochs": 3, "weight_decay": 0.01, "warmup_ratio": 0.06,
                           "lr_scheduler_type": "linear", "optimizer": "adamw", "fp16": True, "eval_strategy": "epoch"}, indent=2),
"train_log.txt": """[2026-09-14 10:02:11] transformers 4.44.2 | torch 2.3.1 | python 3.11.9
[2026-09-14 10:02:11] args: max_seq_length=128 seed=13 learning_rate=2e-05 per_device_train_batch_size=32 num_train_epochs=3
$ python run_classifier.py --config config.json --max_seq_length 128 --seed 13
{'loss': 0.8123, 'learning_rate': 1.5e-05, 'epoch': 1.0}
{'eval_loss': 0.5124, 'eval_accuracy': 0.8012, 'eval_macro_f1': 0.7815, 'epoch': 1.0}
{'loss': 0.4411, 'learning_rate': 7.6e-06, 'epoch': 2.0}
{'eval_loss': 0.4630, 'eval_accuracy': 0.8240, 'eval_macro_f1': 0.8077, 'epoch': 2.0}
{'loss': 0.3127, 'learning_rate': 0.0, 'epoch': 3.0}
{'eval_loss': 0.4702, 'eval_accuracy': 0.8296, 'eval_macro_f1': 0.8131, 'epoch': 3.0}
test_accuracy = 0.8254 test_macro_f1 = 0.8093
""",
"requirements.txt": "transformers==4.44.2\ntorch==2.3.1\ndatasets\nscikit-learn==1.5.1\n",
"data/README.md": """# ShopReviews-3 (v1.0)

5,000 customer reviews of household products labelled negative / neutral / positive (1,412 / 1,503 / 2,085).
Collected from a public review site in March 2025; reviews shorter than 5 words were dropped and HTML was stripped.
Stratified random split 80/10/10 (train 4,000 / validation 500 / test 500) with seed 13.
Download: https://example.org/shopreviews3
""",
"results.csv": """method,test_accuracy_mean,test_accuracy_std,test_macro_f1_mean,test_macro_f1_std
TF-IDF + logistic regression,0.7420,0.0000,0.7188,0.0000
BERT-base-uncased,0.8310,0.0042,0.8150,0.0051
DistilBERT-base-uncased (ours),0.8268,0.0031,0.8102,0.0038
""",
"notes.md": """- three seeds for the transformer models: 13, 21, 42; results.csv reports mean and std over the three runs
- BERT-base baseline: same data, same 3 epochs, lr 2e-5, batch 32
- TF-IDF baseline: unigrams+bigrams, C=1.0, deterministic so std is 0
- max_seq_length was lowered to 128 for all final runs to fit the batch in memory
- known failure cases: sarcastic reviews ("great, it broke after two days") are often labelled positive; reviews longer than 128 tokens are truncated and lose the verdict at the end
""",
}
TASK_A = ("Write the 'Experimental Setup' section (English, for a conference paper) for the review classifier from the attached materials: "
          "dataset and splits, model and training details with a parameter table, baselines and evaluation protocol, reproducibility information, and limitations. "
          "Every value must match the configuration, logs and notes; mark anything the materials do not provide for the author instead of guessing.")
CONTRACT_A = {"fields": ["case_id", "status", "section", "parameter_table", "reproducibility", "author_questions", "source_trace", "uncertainties"]}

B = {
"实验记录.txt": """2026-05-12 批次 B3
基底：FTO 玻璃（7 Ω/sq），依次用洗涤剂、去离子水、丙酮、乙醇超声清洗各 15 min，UV-臭氧处理 20 min。
电子传输层：SnO2 胶体溶液（稀释至 2.67 wt%），3000 rpm 旋涂 30 s，150 °C 退火 30 min。
钙钛矿：1.4 M FA0.95Cs0.05PbI3 前驱液（DMF:DMSO = 4:1，体积比），1000 rpm 10 s + 4000 rpm 30 s 两步旋涂，第二步结束前 10 s 滴加 150 μL 氯苯；
110 °C 退火 10 min（按导师建议比 SOP 提高了 10 °C）。
空穴传输层：Spiro-OMeTAD 溶液 4000 rpm 旋涂 30 s。
电极：热蒸镀 Au，厚度 80 nm。
本批共 4 个器件；B1、B2 两批同条件各 4 个器件。
手套箱 O2 < 0.1 ppm，H2O < 0.1 ppm。
""",
"SOP_钙钛矿制备.md": """# 钙钛矿层制备 SOP（课题组 2025 版）
1. 前驱液：1.4 M，DMF:DMSO = 4:1。
2. 旋涂：1000 rpm 10 s + 4000 rpm 30 s；反溶剂氯苯 150 μL，第二步结束前 10 s 滴加。
3. 退火：100 °C，10 min。
4. Spiro-OMeTAD 溶液配方见附录 A（附录未提供）。
""",
"JV测试设置.csv": """参数,取值,单位
光源,AAA 级太阳光模拟器 AM 1.5G,
光强,100,mW/cm2
扫描方向,反扫+正扫,
扫描速率,100,mV/s
电压范围,-0.1~1.2,V
有效面积（掩膜）,0.09,cm2
""",
"器件结果.csv": """批次,器件数,PCE_mean(%),PCE_max(%),Voc_mean(V)
B1,4,21.3,22.0,1.12
B2,4,21.6,22.4,1.13
B3,4,22.1,22.9,1.14
""",
}
TASK_B = ("根据所给实验记录、SOP、测试设置和器件结果，撰写论文“实验部分”（中文）：器件制备步骤（逐步写清材料、浓度、转速、时间、温度）、表征与测试条件、"
          "器件数量与统计方式、可复现所需信息和限制条件。所有参数必须与材料一致，材料之间不一致或缺失的地方要标出，交作者确认，不得补写。")
CONTRACT_B = {"fields": ["case_id", "status", "实验部分", "参数表", "复现清单", "待确认问题", "来源对照", "不确定项"]}

C = {
"draft_methods.md": """## Methods

We fine-tune a ResNet-18 on the CellImages dataset (12,000 images) using Adam with a learning rate of 1e-3 and batch size 128 for 100 epochs.
Dropout of 0.3 is applied before the final layer. Images are resized to 128 x 128 pixels.
All results are averaged over 5 runs with different random seeds.
The model achieves 94.2% test accuracy.
""",
"config.yaml": """model:
  arch: resnet18
  pretrained: true
optim:
  name: adam
  lr: 3.0e-4
  batch_size: 128
train:
  max_epochs: 100
  early_stopping_patience: 10
data:
  image_size: 128
  dataset: CellImages
""",
"train.log": """torch 2.2.0 cuda 11.8
device: NVIDIA RTX 4090 x1
seed=1
epoch 1/100 train_loss=1.82 val_acc=0.611
epoch 40/100 train_loss=0.21 val_acc=0.928
epoch 70/100 train_loss=0.11 val_acc=0.941
epoch 80/100 train_loss=0.09 val_acc=0.939
early stopping at epoch 80 (best epoch 70, val_acc=0.941)
test_acc=0.936
""",
"notes.txt": """CellImages: 12,000 fluorescence microscopy images, 4 cell-cycle classes, split 70/15/15 by slide (not by image) to avoid leakage.
Runs: seeds 1, 2, 3 (three runs). Mean test accuracy 93.4%, std 0.3.
The 94.2% in the draft was the best single run from an older config (lr 1e-3) and should not be reported.
""",
}
TASK_C = ("Revise the Methods draft (draft_methods.md) so that it agrees with the configuration, training log and notes: correct every wrong value, remove or flag "
          "values that have no source, add the missing training/evaluation details (split, seeds, early stopping, hardware), and give a change record that lists every "
          "correction with its source.")
CONTRACT_C = {"fields": ["case_id", "status", "revised_methods", "change_record", "parameter_sources", "open_questions", "uncertainties"]}


def main():
    task_md = sys.argv[1]
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for cid, files, task, contract in (("sim-a-nlp-setup-en", A, TASK_A, CONTRACT_A), ("sim-b-perovskite-zh", B, TASK_B, CONTRACT_B),
                                       ("sim-c-revise-draft", C, TASK_C, CONTRACT_C)):
        d = os.path.join(OUT, cid)
        os.makedirs(d)
        for n, t in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
            with open(os.path.join(d, n), "w", encoding="utf-8") as fh:
                fh.write(t)
        mats = [{"path": "/input/" + n} for n in sorted(files)]
        json.dump({"case_id": cid, "task": task, "materials": mats, "output_contract": contract},
                  open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        shutil.copyfile(task_md, os.path.join(d, "task.md"))
        print(cid, sorted(files))


if __name__ == "__main__":
    main()
