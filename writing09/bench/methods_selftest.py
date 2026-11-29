#!/usr/bin/env python3
"""Rule self-test for methods.py: extraction, conflicts, gaps, number checks, references, draft diff, contract mapping.

  python3 bench/methods_selftest.py [--keep DIR]
All materials are synthetic and built here.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
from mlib import facts as FX  # noqa: E402

MT = os.path.join(SCRIPTS, "methods.py")
RES = []


def t(name, cond, info=""):
    RES.append(bool(cond))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name, ("  -- " + str(info)[:240]) if not cond and info else ""))


ML = {
    "config.yaml": "model:\n  backbone: resnet50\ntrain:\n  optimizer: sgd\n  lr: 0.01\n  momentum: 0.9\n  batch_size: 64\n  epochs: 30\ndata:\n  val_ratio: 0.1\nseed: 42\n",
    "train.py": ("import argparse, torch\np = argparse.ArgumentParser()\np.add_argument('--lr', type=float, default=0.01)\np.add_argument('--seed', type=int, default=42)\n"
                 "args = p.parse_args()\ntorch.manual_seed(args.seed)\nopt = torch.optim.SGD(params, lr=args.lr, momentum=0.9, weight_decay=1e-4)\n"),
    "train.log": ("commit 3f9a2c1\ntorch 2.1.2 CUDA 12.1 python 3.10.13\ndevice: NVIDIA A100-SXM4-40GB x1\n"
                  "Namespace(batch_size=64, epochs=30, lr=0.005, seed=42)\n$ python train.py --lr 0.005\n"
                  "epoch 1/30 train loss=2.1 val acc=55.3\nepoch 30/30 train loss=0.35 val acc=90.1\n"
                  "{'eval_loss': 0.47, 'eval_macro_f1': 0.81, 'epoch': 3.0}\ntest acc=89.7\nearly stopping at epoch 30\n"),
    "requirements.txt": "torch==2.1.2\ntimm\n",
    "DATA_CARD.md": "# Leaves\nLeaves v2.1 contains 18,600 images in 12 classes.\nSplit randomly 7:1:2 with seed 42.\nAccess: https://example.org/leaves\n",
    "notes.md": "- only one run per model so far; plan 3 seeds before camera-ready\n- fails on images under direct sunlight\n",
    "results.csv": "method,test_acc\nours,89.7\nbaseline-A,85.2\n",
}
LAB = {
    "记录.txt": "2026-05-12 批次 B3，手套箱 H2O < 0.1 ppm。\n钙钛矿：1.4 M 前驱液，1000 rpm 10 s + 4000 rpm 30 s 两步旋涂；\n110 °C 退火 10 min。\n电子传输层 150 °C 退火 30 min。\n本批共 4 个器件。\n",
    "SOP.md": "1. 旋涂：1000 rpm 10 s + 4000 rpm 30 s。\n2. 退火：100 °C，10 min。\n3. 配方见附录 A（附录未提供）。\n",
    "测试.csv": "参数,取值,单位\n光强,100,mW/cm2\n扫描速率,100,mV/s\n",
}


def mk(root, name, files, task, contract):
    d = os.path.join(root, name, "in")
    os.makedirs(d)
    for n, c in files.items():
        open(os.path.join(d, n), "w", encoding="utf-8").write(c)
    json.dump({"case_id": name, "task": task, "output_contract": contract}, open(os.path.join(d, "case.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return os.path.join(root, name)


def run(base, *args):
    r = subprocess.run([sys.executable, "-B", MT, "--work", os.path.join(base, "work"), "--out", os.path.join(base, "out")] + list(args),
                       capture_output=True, text=True)
    return r.stdout + r.stderr


def load(base):
    out = run(base, "load", "--input", os.path.join(base, "in"), "--case", os.path.join(base, "in", "case.json"), "--task-md", "/nonexistent")
    st = json.load(open(os.path.join(base, "work", "methods", "state.json"), encoding="utf-8"))
    return out, st


def fid(st, **kw):
    for f in st["facts"]:
        if all((f.get(k) == v) if not callable(v) else v(f.get(k)) for k, v in kw.items()):
            return f["id"]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep")
    a = ap.parse_args()
    root = a.keep or tempfile.mkdtemp(prefix="mtest-")
    if a.keep and os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root, exist_ok=True)

    t("canon: synonyms + optim.name", FX.canon("base_lr") == "learning_rate" and FX.canon("train.batch_size") == "batch_size" and FX.canon("optim.name") == "optimizer")
    t("mini yaml", ("train.lr", 0.01, 3) in FX.mini_yaml("train:\n  x: 1\n  lr: 0.01\n"), FX.mini_yaml("train:\n  x: 1\n  lr: 0.01\n"))

    base = mk(root, "ml", ML, "Write the Methods section.", {"fields": ["case_id", "status", "methods_section", "parameter_table", "questions", "uncertainties"], "files": ["methods.md"]})
    out, st = load(base)
    F = st["facts"]
    t("config keys with line numbers", fid(st, name="train.lr", value=0.01, line=5) is not None)
    t("argparse default + kwargs", fid(st, name="lr", kind="code_default") and fid(st, name="weight_decay", value=0.0001, kind="code_kwarg"))
    t("log Namespace value", fid(st, name="lr", value=0.005, kind="log_args"))
    t("env versions + unpinned", fid(st, name="torch", value="2.1.2") and fid(st, name="timm", value="(unpinned)"))
    t("hardware with model and count", fid(st, cat="hardware", value="NVIDIA A100-SXM4-40GB x1"), [f["value"] for f in F if f["cat"] == "hardware"])
    t("commit + command", fid(st, cat="version", value="3f9a2c1") and fid(st, cat="command"))
    t("metrics incl. HF dict lines", fid(st, key="metric:val:macro_f1") and fid(st, key="metric:test:acc"), [f["key"] for f in F if f["cat"] == "metric"])
    t("data size / version / access / split", fid(st, kind="doc_size") and fid(st, name="data_version", value="v2.1") and fid(st, kind="doc_access") and fid(st, name="data_ratio", value="7:1:2"))
    t("repeats: done vs planned", fid(st, key="num_runs", value=1) and fid(st, key="num_runs_planned", value=3))
    t("note lines + key log lines citable", fid(st, cat="note", value=lambda v: "direct sunlight" in str(v)) and fid(st, cat="note", value=lambda v: "early stopping" in str(v)))
    t("conflict lr 0.01 vs 0.005", any(c["key"] == "learning_rate" for c in st["conflicts"]), st["conflicts"])
    t("variable values are not conflicts", not any(c["key"] == "seed" for c in st["conflicts"]), st["conflicts"])
    gaps = {"%s/%s" % (g["element"], g["item"]) for g in st["gaps"]}
    t("gaps: unpinned packages + single run", "repro/unpinned packages" in gaps and "setup/single run" in gaps, gaps)

    lr_log = fid(st, name="lr", value=0.005, kind="log_args")
    bs = fid(st, name="train.batch_size")
    sun = fid(st, cat="note", value=lambda v: "direct sunlight" in str(v))
    sec = ("## Methods\n\n### Training\nWe train with learning rate {{%s}} and batch size {{%s}}. Dropout of 0.5 is used.\n\n"
           "### Limitations\nThe model fails under direct sunlight {{%s|}}. Results may not generalize.\n") % (lr_log, bs, sun)
    os.makedirs(os.path.join(base, "work", "methods"), exist_ok=True)
    open(os.path.join(base, "work", "methods", "section.md"), "w").write(sec)
    b = run(base, "build")
    t("unsourced number -> CHECK (0.5 not accepted via 0.005x100)", "CHECK number '0.5'" in b, b[-600:])
    t("conflict used without resolve -> REVIEW", "REVIEW conflict on learning_rate" in b)
    t("boilerplate limitation -> REVIEW", "boilerplate" in b)
    t("gaps not asked -> REVIEW", "material gap(s) not marked" in b)
    md = open(os.path.join(base, "out", "methods_section.md")).read()
    t("references replaced, source-only marker empty", "learning rate 0.005 and batch size 64" in md and "sunlight." in md and "{{" not in md, md)
    res = json.load(open(os.path.join(base, "out", "result.json")))
    t("partial while CHECK open", res["status"] == "partial")

    sec2 = sec.replace("Dropout of 0.5 is used.", "Dropout {{ASK: which dropout rate?}}.").replace("Results may not generalize.", "") + \
        "\nSoftware versions of timm {{ASK: which timm version was installed?}}; single run {{ASK: add runs with more seeds?}}.\n"
    open(os.path.join(base, "work", "methods", "section.md"), "w").write(sec2)
    json.dump({"resolve": {"learning_rate": "log value ran"}, "gaps_answered": [g for g in gaps if not g.startswith(("repro/unpinned", "setup/single"))]},
              open(os.path.join(base, "work", "methods", "plan.json"), "w"))
    b2 = run(base, "build")
    res = json.load(open(os.path.join(base, "out", "result.json")))
    t("clean build -> success", res["status"] == "success" and "CHECK" not in b2, b2[-600:])
    t("ASK rendered + in questions", "[TO CONFIRM: which dropout rate?]" in open(os.path.join(base, "out", "methods_section.md")).read() and
      "which dropout rate" in open(os.path.join(base, "out", "questions_for_author.md")).read())
    t("contract fields mapped + file copied", all(res.get(k) for k in ("methods_section", "parameter_table", "questions")) and os.path.exists(os.path.join(base, "out", "methods.md")))
    import csv
    rows = list(csv.DictReader(open(os.path.join(base, "out", "parameters.csv"), encoding="utf-8")))
    t("parameter table rows with source + conflict note", any(r["fact"] == lr_log and r["source"] == "train.log:4" and r["conflict"] for r in rows), rows[:2])
    fm = [json.loads(x) for x in open(os.path.join(base, "out", "fact_map.jsonl"))]
    t("fact map: sentence -> facts -> source", any(any(x["source"] == "train.log:4" for x in r["facts"]) for r in fm))

    # override numbers must match the source
    open(os.path.join(base, "work", "methods", "section.md"), "w").write("## Training\nLearning rate {{%s|1e-3}}.\n" % lr_log)
    t("override with a different number -> CHECK", "not in the source" in run(base, "build"))

    # lab domain
    base = mk(root, "lab", LAB, "撰写实验部分", {"fields": ["case_id", "status", "实验部分", "待确认问题"]})
    out, st = load(base)
    t("lab quantities with units", fid(st, unit="rpm", value="4000") and fid(st, unit="°C", value="110") and fid(st, unit="M", value="1.4"))
    t("csv parameter table", fid(st, name="光强", value=100, unit="mW/cm2"), [f for f in st["facts"] if f["src"] == "测试.csv"][:2])
    t("lab conflict only on anneal temperature", [c["key"] for c in st["conflicts"]] == ["qty:退火:°C"], [c["key"] for c in st["conflicts"]])
    gi = {g["item"] for g in st["gaps"]}
    t("lab gaps (suppliers, instruments, missing appendix); no ML gaps", {"suppliers / purity", "instrument models", "missing document"} <= gi and "learning_rate" not in gi, gi)
    ann = fid(st, unit="°C", value="110")
    note = fid(st, cat="note", value=lambda v: "110" in str(v))
    sec = ("## 实验部分\n\n### 制备步骤\n1. 两步旋涂后 {{%s}} 退火 {{%s|}}，共 12 个器件。\n\n### 测试条件\n光强 {{%s}}。试剂供应商 {{ASK: 请补充试剂供应商与纯度}}；仪器型号 {{ASK: 请补充仪器厂家与型号}}；附录 {{ASK: 请提供附录 A 配方}}。\n\n"
           "### 统计\n每批 4 个器件 {{%s|}}。\n\n### 限制条件\n仅在手套箱中制备。\n") % (ann, note, fid(st, name="光强"), fid(st, cat="note", value=lambda v: "4 个器件" in str(v)))
    os.makedirs(os.path.join(base, "work", "methods"), exist_ok=True)
    open(os.path.join(base, "work", "methods", "section.md"), "w").write(sec)
    b = run(base, "build")
    t("derived number without declaration -> CHECK", "CHECK number '12'" in b, b[-500:])
    json.dump({"derived": [{"value": "12", "from": [fid(st, cat="note", value=lambda v: "4 个器件" in str(v))], "how": "3 batches x 4"}],
               "resolve": {"qty:退火:°C": "110 °C used (记录.txt)"}}, open(os.path.join(base, "work", "methods", "plan.json"), "w"), ensure_ascii=False)
    b = run(base, "build")
    t("declared derived value + Chinese ASKs match lab gaps -> clean", "CHECK" not in b and "material gap" not in b, b[-500:])
    t("list markers not counted as numbers", "number '1'" not in b and "REVIEW number" not in b, b[-400:])

    # draft revision
    files = dict(ML)
    files["draft_methods.md"] = "## Methods\nWe train with learning rate 0.01 for 30 epochs. Dropout of 0.3 is applied.\n"
    base = mk(root, "draft", files, "Revise the draft.", {"fields": ["case_id", "status", "revised_methods", "change_record"]})
    out, st = load(base)
    t("draft facts are not sources", all(f["cat"] == "draft" for f in st["facts"] if f["src"] == "draft_methods.md"))
    lr_log = fid(st, name="lr", value=0.005, kind="log_args")
    os.makedirs(os.path.join(base, "work", "methods"), exist_ok=True)
    open(os.path.join(base, "work", "methods", "section.md"), "w").write("## Methods\nWe train with learning rate {{%s}} for {{%s}} epochs.\n" % (lr_log, fid(st, name="train.epochs")))
    b = run(base, "build")
    d = json.load(open(os.path.join(base, "out", "changes_vs_draft.json")))
    t("draft diff: numbers removed/added", any("0.01" in x["numbers_removed"] and "0.005" in x["numbers_added"] for x in d) and
      any("0.3" in x["numbers_removed"] for x in d), d)
    res = json.load(open(os.path.join(base, "out", "result.json")))
    t("change record in contract field", "against_draft" in json.dumps(res.get("change_record")))

    print("\n%d/%d passed (%s)" % (sum(RES), len(RES), root))
    return 0 if all(RES) else 1


if __name__ == "__main__":
    sys.exit(main())
