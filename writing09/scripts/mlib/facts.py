"""Fact extraction from experiment materials: configs, code, logs, environment files, data cards and notes.

Every fact = {id, cat, name, key, value, unit, src, line, text, kind} where src:line points at the exact place.
Categories: param, data, split, env, hardware, seed, command, metric, baseline, version, repeat, step, other.
"""
from __future__ import annotations

import ast
import csv
import io
import json
import os
import re

CJK = re.compile(r"[㐀-鿿]")

# canonical parameter names (key -> synonyms, matched on the last path component, case-insensitive)
CANON = {
    "learning_rate": ["lr", "learning_rate", "learningrate", "base_lr", "init_lr", "initial_lr", "max_lr", "学习率", "lr0"],
    "batch_size": ["batch_size", "bs", "batchsize", "train_batch_size", "per_device_train_batch_size", "mini_batch", "batch", "批大小", "批量大小"],
    "epochs": ["epochs", "epoch", "num_epochs", "max_epochs", "n_epochs", "train_epochs", "num_train_epochs", "训练轮数", "轮数"],
    "max_steps": ["max_steps", "steps", "num_steps", "total_steps", "train_steps", "iterations", "max_iter", "max_iters", "num_iterations"],
    "weight_decay": ["weight_decay", "wd", "l2", "weight_decay_rate", "权重衰减"],
    "momentum": ["momentum", "beta1", "动量"],
    "optimizer": ["optimizer", "optim", "opt", "优化器"],
    "scheduler": ["scheduler", "lr_scheduler", "lr_schedule", "schedule", "学习率策略"],
    "warmup": ["warmup", "warmup_steps", "warmup_epochs", "warmup_ratio", "预热"],
    "dropout": ["dropout", "drop_rate", "dropout_rate", "p_drop"],
    "seed": ["seed", "random_seed", "random_state", "manual_seed", "rng_seed", "随机种子", "种子"],
    "hidden_size": ["hidden_size", "hidden_dim", "d_model", "hidden", "embed_dim", "embedding_dim", "隐藏层维度"],
    "num_layers": ["num_layers", "n_layers", "layers", "depth", "num_hidden_layers", "层数"],
    "num_heads": ["num_heads", "n_heads", "heads", "num_attention_heads"],
    "image_size": ["image_size", "img_size", "input_size", "resolution", "crop_size"],
    "max_length": ["max_length", "max_len", "max_seq_length", "seq_len", "block_size", "context_length"],
    "gradient_clip": ["grad_clip", "clip_grad", "max_grad_norm", "gradient_clip_val", "clip_norm"],
    "label_smoothing": ["label_smoothing", "smoothing"],
    "num_workers": ["num_workers", "workers"],
    "precision": ["precision", "fp16", "bf16", "amp", "mixed_precision"],
    "model": ["model", "arch", "architecture", "backbone", "model_name", "model_name_or_path", "network", "模型"],
    "dataset": ["dataset", "data", "dataset_name", "data_name", "数据集"],
    "train_ratio": ["train_ratio", "train_split", "train_size", "train_frac"],
    "val_ratio": ["val_ratio", "valid_ratio", "val_split", "val_size", "validation_split", "dev_ratio", "val_frac"],
    "test_ratio": ["test_ratio", "test_split", "test_size", "test_frac"],
    "num_runs": ["num_runs", "runs", "n_runs", "repeats", "repetitions", "n_repeats", "trials", "num_seeds", "folds", "k_folds", "n_splits", "重复次数"],
    "loss": ["loss", "criterion", "loss_fn", "objective"],
    "temperature": ["temperature", "temp", "tau"],
    "beta2": ["beta2"], "eps": ["eps", "epsilon", "adam_eps"],
    "gamma": ["gamma", "lr_gamma", "decay_rate", "lr_decay"],
    "step_size": ["step_size", "lr_step", "milestones", "decay_steps"],
    "patience": ["patience", "early_stopping_patience"],
    "gpus": ["gpus", "n_gpu", "num_gpus", "devices", "world_size", "nproc_per_node"],
    "accumulation": ["gradient_accumulation_steps", "accumulate_grad_batches", "grad_accum"],
}
SYN = {}
for k, vs in CANON.items():
    for v in vs:
        SYN[v.lower()] = k
CAT_OF = {"seed": "seed", "dataset": "data", "train_ratio": "split", "val_ratio": "split", "test_ratio": "split", "num_runs": "repeat",
          "gpus": "hardware", "model": "param", "precision": "param"}


def canon(name):
    parts = [x for x in re.split(r"[./\-\s:]", str(name).strip().lstrip("-")) if x] if name else []
    if len(parts) >= 2 and parts[-1].lower() in ("name", "type", "kind", "cls", "class", "_target_"):
        return canon(parts[-2])
    last = parts[-1].lower() if parts else ""
    full = str(name).strip().lstrip("-").lower().replace("-", "_")
    return SYN.get(full) or SYN.get(last.replace("-", "_")) or SYN.get(full.split(".")[-1]) or None


class Facts:
    def __init__(self):
        self.items = []
        self.n = 0

    def add(self, cat, name, value, src, line=None, text=None, unit=None, kind=None, key=None):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        v = value if isinstance(value, (int, float, bool)) else str(value).strip()
        if isinstance(v, str) and len(v) > 300:
            v = v[:300] + "…"
        k = key or canon(name)
        for f in self.items:  # exact duplicate (same source, same line, same name)
            if f["src"] == src and f["line"] == line and f["name"] == str(name) and str(f["value"]) == str(v):
                return f["id"]
        self.n += 1
        fid = "F%d" % self.n
        self.items.append({"id": fid, "cat": CAT_OF.get(k, cat) if cat in ("param", "other") else cat, "name": str(name), "key": k,
                           "value": v, "unit": unit, "src": src, "line": line, "text": (text or "").strip()[:240], "kind": kind or cat})
        return fid


def scalar(s):
    s = s.strip().strip(",").strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if re.fullmatch(r"[-+]?\d+", s):
        return int(s)
    if re.fullmatch(r"[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?", s):
        return float(s)
    if s.lower() in ("true", "yes", "on"):
        return True
    if s.lower() in ("false", "no", "off"):
        return False
    if s.lower() in ("null", "none", "~"):
        return None
    return s


def mini_yaml(text):
    """Small YAML subset (mappings, lists, scalars, inline [a, b]) -> [(path, value, line)]."""
    out, stack = [], [(-1, "")]
    for ln, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"\s+#.*$", "", raw.rstrip())
        if not line.strip() or line.strip().startswith("#") or line.strip() in ("---", "..."):
            continue
        ind = len(line) - len(line.lstrip())
        s = line.strip()
        while stack and ind <= stack[-1][0]:
            stack.pop()
        prefix = stack[-1][1] if stack else ""
        if s.startswith("- "):
            item = s[2:]
            m = re.match(r"^([\w\-.]+)\s*:\s*(.*)$", item)
            if m and m.group(2):
                out.append(((prefix + "." if prefix else "") + m.group(1), scalar(m.group(2)), ln))
            else:
                out.append((prefix + "[]", scalar(item), ln))
            continue
        m = re.match(r"^([\"']?[\w\-./ ]+[\"']?)\s*:\s*(.*)$", s)
        if not m:
            continue
        key = m.group(1).strip("\"'")
        path = (prefix + "." if prefix else "") + key
        val = m.group(2)
        if val == "" or val in ("|", ">"):
            stack.append((ind, path))
            continue
        if val.startswith("[") and val.endswith("]"):
            out.append((path, [scalar(x) for x in val[1:-1].split(",") if x.strip()], ln))
        elif val.startswith("{") and val.endswith("}"):
            for kv in val[1:-1].split(","):
                if ":" in kv:
                    a, b = kv.split(":", 1)
                    out.append((path + "." + a.strip(), scalar(b), ln))
        else:
            out.append((path, scalar(val), ln))
    return out


def flatten(o, prefix=""):
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            out += flatten(v, (prefix + "." if prefix else "") + str(k))
    elif isinstance(o, list) and o and all(not isinstance(x, (dict, list)) for x in o):
        out.append((prefix, o))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out += flatten(v, "%s[%d]" % (prefix, i))
    else:
        out.append((prefix, o))
    return out


def line_of(text, key, value):
    k = str(key).split(".")[-1]
    for i, ln in enumerate(text.splitlines(), 1):
        if re.search(r"[\"']?%s[\"']?\s*[:=]" % re.escape(k), ln) and (str(value)[:20] in ln or isinstance(value, (dict, list))):
            return i
    for i, ln in enumerate(text.splitlines(), 1):
        if re.search(r"[\"']?%s[\"']?\s*[:=]" % re.escape(k), ln):
            return i
    return None


def read_config(F, path, rel, text):
    ext = os.path.splitext(path)[1].lower()
    pairs = []
    try:
        if ext == ".json":
            pairs = [(k, v, line_of(text, k, v)) for k, v in flatten(json.loads(text))]
        elif ext == ".toml":
            import tomllib
            pairs = [(k, v, line_of(text, k, v)) for k, v in flatten(tomllib.loads(text))]
        elif ext in (".yaml", ".yml"):
            try:
                import yaml  # type: ignore
                data = yaml.safe_load(text)
                pairs = [(k, v, line_of(text, k, v)) for k, v in flatten(data)] if isinstance(data, (dict, list)) else []
            except Exception:
                pairs = mini_yaml(text)
        elif ext in (".ini", ".cfg", ".conf"):
            sec = ""
            for ln, raw in enumerate(text.splitlines(), 1):
                s = raw.strip()
                m = re.match(r"^\[(.+)\]$", s)
                if m:
                    sec = m.group(1)
                    continue
                m = re.match(r"^([\w.\-]+)\s*[=:]\s*(.*?)\s*(?:[#;].*)?$", s)
                if m:
                    pairs.append(((sec + "." if sec else "") + m.group(1), scalar(m.group(2)), ln))
    except Exception as e:
        F.add("other", "parse_error", "%s: %s" % (rel, e), rel, None, kind="problem")
        return
    for k, v, ln in pairs:
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        F.add("param", k, v, rel, ln, text=text.splitlines()[ln - 1] if ln else None, kind="config")


OPT_RX = re.compile(r"\b(optim\.\w+|torch\.optim\.\w+|SGD|Adam|AdamW|RMSprop|Adagrad|LAMB|Adafactor)\s*\(([^)]*)\)")
SPLIT_RX = re.compile(r"(train_test_split|random_split|KFold|StratifiedKFold|GroupKFold|ShuffleSplit)\s*\(([^)]*)\)")
SEED_RX = re.compile(r"(torch\.manual_seed|np\.random\.seed|numpy\.random\.seed|random\.seed|set_seed|seed_everything|tf\.random\.set_seed|torch\.cuda\.manual_seed_all|pl\.seed_everything)\s*\(\s*([^)]*)\)")
MODEL_RX = re.compile(r"\b(models\.\w+|timm\.create_model|AutoModel\w*\.from_pretrained|resnet\d+|vit_\w+|bert[\w-]*)\s*\(([^)]*)\)")


def kwargs_of(argstr):
    out = []
    for m in re.finditer(r"(\w+)\s*=\s*([^,]+?)(?=,\s*\w+\s*=|$)", argstr):
        out.append((m.group(1), m.group(2).strip()))
    return out


def read_code(F, path, rel, text):
    lines = text.splitlines()
    # argparse
    for ln, raw in enumerate(lines, 1):
        m = re.search(r"add_argument\(\s*['\"](--?[\w\-]+)['\"](.*)\)", raw)
        if m:
            name = m.group(1).lstrip("-").replace("-", "_")
            dm = re.search(r"default\s*=\s*([^,)]+(?:\([^)]*\))?)", m.group(2))
            hm = re.search(r"help\s*=\s*['\"]([^'\"]*)", m.group(2))
            if dm:
                F.add("param", name, scalar(dm.group(1)), rel, ln, text=raw, kind="code_default")
            elif hm:
                F.add("param", name, "(no default)", rel, ln, text=raw, kind="code_arg")
        for rx, cat in ((OPT_RX, "param"), (SPLIT_RX, "split"), (MODEL_RX, "param")):
            for mm in rx.finditer(raw):
                F.add(cat, mm.group(1), mm.group(0)[:160], rel, ln, text=raw, kind="code_call")
                for k, v in kwargs_of(mm.group(2)):
                    F.add(cat if cat != "param" else "param", k, scalar(v), rel, ln, text=raw, kind="code_kwarg")
        for mm in SEED_RX.finditer(raw):
            F.add("seed", "seed", scalar(mm.group(2)) if mm.group(2).strip() else "(argument)", rel, ln, text=raw, kind="code_seed")
        m = re.match(r"^\s*([A-Z][A-Z0-9_]{2,})\s*=\s*([-+\w.\"'/]+)\s*(#.*)?$", raw)
        if m and canon(m.group(1)):
            F.add("param", m.group(1), scalar(m.group(2)), rel, ln, text=raw, kind="code_const")
        if re.search(r"torch\.backends\.cudnn\.(deterministic|benchmark)\s*=", raw):
            F.add("seed", "cudnn." + re.search(r"cudnn\.(\w+)", raw).group(1), raw.split("=")[-1].strip(), rel, ln, text=raw, kind="code_determinism")


METRIC_WORDS = r"(acc(?:uracy)?|top-?1|top-?5|macro[_-]?f1|micro[_-]?f1|weighted[_-]?f1|f1|f1_score|precision|recall|auc|auroc|map|mAP|bleu|rouge[-_]?\w*|ppl|perplexity|loss|mse|rmse|mae|r2|iou|miou|dice|psnr|ssim|wer|cer|em|exact_match|spearman|pearson)"
HW_RX = re.compile(r"(NVIDIA\s+[^,;\n()]{2,40}|Tesla\s+\w+|A100[\w\-]*|V100[\w\-]*|H100[\w\-]*|RTX\s*\d{4}\w*|GeForce[\w ]+|TPU\s*v\d\w*|Intel\(R\)[^,\n]+|AMD\s+EPYC[^,\n]+|Apple M\d\w*)", re.I)
VER_RX = re.compile(r"\b(python|torch|pytorch|tensorflow|jax|cuda|cudnn|transformers|numpy|scikit-learn|sklearn|pandas|timm|lightning|pytorch-lightning|keras|mmcv|mmdet|detectron2|opencv(?:-python)?|scipy|matlab|R(?= version| \d+\.\d+\.\d))\s*(?:==|=|version[:\s]*|:|\s)\s*v?(\d+(?:\.\d+){1,3}[\w+.\-]*)", re.I)


def read_log(F, path, rel, text, max_lines=20000):
    lines = text.splitlines()[:max_lines]
    metrics = {}
    epochs_seen, steps_seen = [], []
    for ln, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            continue
        # argparse Namespace / dict dumps
        m = re.search(r"Namespace\((.*)\)", s)
        if m:
            for k, v in re.findall(r"(\w+)=('[^']*'|\"[^\"]*\"|[^,]+)", m.group(1)):
                F.add("param", k, scalar(v), rel, ln, text=s, kind="log_args")
            continue
        if re.search(r"^\s*(\$|>|#)?\s*(python3?|torchrun|accelerate launch|deepspeed|bash|sh|srun|CUDA_VISIBLE_DEVICES=\S+ python)\s+\S+", s):
            F.add("command", "command", re.sub(r"^\s*[$>#]\s*", "", s), rel, ln, text=s, kind="log_command")
        for mm in VER_RX.finditer(s):
            F.add("env", mm.group(1).lower(), mm.group(2), rel, ln, text=s, kind="log_version")
        for mm in HW_RX.finditer(s):
            F.add("hardware", "device", mm.group(1).strip(), rel, ln, text=s, kind="log_hardware")
        mm = re.search(r"\b(commit|git[_ ]hash|revision|sha)\b[:= ]+([0-9a-f]{7,40})\b", s, re.I)
        if mm:
            F.add("version", "code_commit", mm.group(2), rel, ln, text=s, kind="log_commit")
        mm = re.search(r"\bseed\b\s*[:=]\s*(\d+)", s, re.I)
        if mm:
            F.add("seed", "seed", int(mm.group(1)), rel, ln, text=s, kind="log_seed")
        em = re.search(r"\b(?:epoch|ep)\b\s*[:=\[]?\s*(\d+)\s*(?:/\s*(\d+))?", s, re.I)
        if em:
            epochs_seen.append((int(em.group(1)), int(em.group(2)) if em.group(2) else None, ln))
        sm = re.search(r"\b(?:step|iter|iteration)\b\s*[:=\[]?\s*(\d+)\s*(?:/\s*(\d+))?", s, re.I)
        if sm:
            steps_seen.append((int(sm.group(1)), int(sm.group(2)) if sm.group(2) else None, ln))
        split = None
        sp = re.search(r"\b(train|training|val|valid|validation|dev|test|testing|eval)\b", s, re.I)
        if sp:
            split = {"training": "train", "valid": "val", "validation": "val", "dev": "val", "testing": "test", "eval": "val"}.get(sp.group(1).lower(), sp.group(1).lower())
        for mm in re.finditer(r"(?:(train|val|valid|test|dev|eval)[_/ ])?%s(?:_\w+)?['\"]?\s*[:=]\s*([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)\s*(%%)?" % METRIC_WORDS, s, re.I):
            sp2 = (mm.group(1) or split or "?").lower().replace("valid", "val").replace("dev", "val").replace("eval", "val")
            name = mm.group(2).lower()
            metrics.setdefault((sp2, name), []).append((float(mm.group(3)), ln, s, bool(mm.group(4))))
        # key: value lines in a header (before the first epoch line)
        if not epochs_seen and not steps_seen:
            for k, v in re.findall(r"\b([a-zA-Z][\w.]{1,40})\s*[:=]\s*([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?|True|False|[A-Za-z][\w\-./]{0,40})(?=[\s,;]|$)", s):
                if canon(k):
                    F.add("param", k, scalar(v), rel, ln, text=s, kind="log_header")
    for ln, raw in enumerate(lines[:400], 1):
        s = raw.strip()
        if s and re.search(r"early.?stop|best|stopp|diverg|nan|resum|restart|saved|checkpoint|error|warn|skip|truncat|oom|out of memory|test|final", s, re.I):
            F.add("note", "log line", s[:300], rel, ln, text=s, kind="log_line")
    if epochs_seen:
        mx = max(epochs_seen, key=lambda x: x[0])
        tot = next((x[1] for x in epochs_seen if x[1]), None)
        F.add("step", "epochs_logged", mx[0], rel, mx[2], text=lines[mx[2] - 1], kind="log_progress", key="epochs_logged")
        if tot:
            F.add("param", "epochs (from log)", tot, rel, next(x[2] for x in epochs_seen if x[1]), text=lines[next(x[2] for x in epochs_seen if x[1]) - 1], kind="log_progress", key="epochs")
    if steps_seen:
        mx = max(steps_seen, key=lambda x: x[0])
        F.add("step", "steps_logged", mx[0], rel, mx[2], text=lines[mx[2] - 1], kind="log_progress", key="steps_logged")
    for (sp, name), vals in metrics.items():
        last = vals[-1]
        higher = name not in ("loss", "mse", "rmse", "mae", "ppl", "perplexity", "wer", "cer")
        best = max(vals, key=lambda x: x[0]) if higher else min(vals, key=lambda x: x[0])
        F.add("metric", "%s %s (final)" % (sp, name), last[0], rel, last[1], text=last[2], unit="%" if last[3] else None, kind="log_metric_final", key="metric:%s:%s" % (sp, name))
        if best is not last:
            F.add("metric", "%s %s (best)" % (sp, name), best[0], rel, best[1], text=best[2], unit="%" if best[3] else None, kind="log_metric_best", key="metric:%s:%s:best" % (sp, name))


def read_csv_metrics(F, path, rel, text):
    try:
        rows = list(csv.DictReader(io.StringIO(text)))
    except Exception:
        return
    if not rows:
        return
    cols = list(rows[0].keys())
    F.add("other", "table_columns", ", ".join(cols)[:200], rel, 1, kind="csv_header")
    lc = [str(c or "").strip().lower() for c in cols]
    if len(cols) >= 2 and re.search(r"param|parameter|setting|item|name|参数|项目|名称", lc[0]) and re.search(r"value|取值|数值|值|setting", lc[1]):
        for i, r in enumerate(rows, 2):
            unit = r.get(cols[2]) if len(cols) > 2 else None
            F.add("param", r.get(cols[0]), scalar(str(r.get(cols[1]) or "")), rel, i, text=",".join(str(r.get(x) or "") for x in cols), unit=unit or None, kind="csv_param")
        return
    F.add("step", "rows", len(rows), rel, None, kind="csv_rows", key="csv_rows:" + rel)
    for c in cols:
        if re.search(METRIC_WORDS, c or "", re.I):
            vals = []
            for i, r in enumerate(rows, 2):
                try:
                    vals.append((float(r[c]), i))
                except Exception:
                    pass
            if vals:
                F.add("metric", "%s (last row)" % c, vals[-1][0], rel, vals[-1][1], text=",".join(str(rows[-1].get(x)) for x in cols)[:200], kind="csv_metric", key="metric:csv:%s" % c)
    # a results table: first column = method/model, other columns = metrics
    first = cols[0]
    if len(rows) <= 60:
        for i, r in enumerate(rows, 2):
            F.add("baseline" if re.search(r"method|model|baseline|system|方法|模型|基线", first or "", re.I) else "result", r.get(first), ", ".join("%s=%s" % (k, r[k]) for k in cols[1:] if r.get(k) not in (None, ""))[:200], rel, i,
                  text=",".join(str(r.get(x)) for x in cols)[:200], kind="results_row")


def read_env(F, path, rel, text):
    base = os.path.basename(path).lower()
    for ln, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^-?\s*([A-Za-z0-9_.\-\[\]]+)\s*(==|>=|<=|~=|=)\s*([\w.+\-*]+)", s)
        if m:
            F.add("env", m.group(1).lower(), ("" if m.group(2) in ("==", "=") else m.group(2)) + m.group(3), rel, ln, text=s, kind="env_pin")
        elif base in ("requirements.txt",) and re.match(r"^[A-Za-z0-9_.\-]+$", s):
            F.add("env", s.lower(), "(unpinned)", rel, ln, text=s, kind="env_unpinned")
        m = re.match(r"^FROM\s+(\S+)", s)
        if m:
            F.add("env", "base_image", m.group(1), rel, ln, text=s, kind="env_docker")
        m = re.search(r"python\s*[=:]?\s*(\d\.\d+(?:\.\d+)?)", s, re.I)
        if m and ("python" in s.lower()):
            F.add("env", "python", m.group(1), rel, ln, text=s, kind="env_python")


DATA_RX = [
    (r"(\d[\d,，]*(?:\.\d+)?\s*(?:k|K|M|万|千)?)\s*(?:[A-Za-z][A-Za-z\-]*\s+){0,3}(images|samples|examples|sentences|documents|patients|subjects|participants|videos|utterances|pairs|reviews|texts|comments|posts|tweets|articles|questions|dialogues|cells|slides|molecules|compounds|frames|scans|recordings|records|cases|张|条|例|个样本|名|篇|段)", "size"),
    (r"(?<![\d,.])(\d{1,2}\s*[:：/]\s*\d{1,2}(?:\s*[:：/]\s*\d{1,2})?)(?![\d,.])\s*(?:split|划分|比例|ratio)?", "ratio"),
    (r"(\d{1,3}(?:\.\d+)?\s*%)\s*(?:of the data\s*)?(?:for\s*)?(train(?:ing)?|validation|val|test(?:ing)?|训练|验证|测试)", "ratio"),
    (r"\b(v\d+(?:\.\d+)*|version\s*\d+(?:\.\d+)*|release\s*\d+[\w.]*|\d{4}-\d{2}-\d{2} (?:release|snapshot|dump))\b", "version"),
    (r"(https?://\S+|doi:\s*10\.\S+|10\.\d{4,9}/\S+)", "access"),
    (r"(\d+)[-\s]?(?:fold|折)\s*(?:cross[- ]validation|交叉验证)?", "folds"),
]


UNIT = (r"rpm|°C|℃|K(?![a-zA-Z])|min|h(?![a-zA-Z])|s(?![a-zA-Z])|ms|M(?![a-zA-Z])|mM|μM|uM|nM|mol/L|mg/mL|g/L|wt\s?%|vol\s?%|%|"
        r"μL|uL|mL|L(?![a-zA-Z])|nm|μm|um|mm|cm2|cm²|mW/cm2|mW/cm²|mV/s|V(?![a-zA-Z])|mA|Ω/sq|ppm|Pa|kPa|MPa|bar|Torr|mbar|W(?![a-zA-Z])|kW|Hz|kHz|MHz|"
        r"g(?![a-zA-Z])|mg|μg|kg|nm/s|Å/s|cycles|次|个|片|只|天|周|小时|分钟|秒")
QTY = re.compile(r"(?<![\w.])([-+]?\d+(?:\.\d+)?(?:\s*[~～\-–]\s*[-+]?\d+(?:\.\d+)?)?)\s*(%s)" % UNIT)
ACT = ("退火", "旋涂", "蒸镀", "清洗", "超声", "处理", "滴加", "浓度", "前驱", "干燥", "烘", "加热", "搅拌", "离心", "沉积", "溅射", "测试", "扫描", "光强", "面积",
       "厚度", "anneal", "spin", "coat", "evaporat", "sonicat", "clean", "dry", "bake", "heat", "stir", "centrifug", "deposit", "sputter", "scan",
       "intensity", "illuminat", "area", "thickness", "concentration", "incubat", "wash", "rinse", "dilut", "dissolv", "mix", "cultur", "load", "inject",
       "flow", "pressure", "temperature", "humidity", "湿度", "温度", "压力", "流速", "培养", "孵育", "稀释", "溶解", "混合")


def read_quantities(F, rel, ln, s):
    """Lab-style 'value unit' quantities; key = action word of the clause + unit (used for cross-file conflicts)."""
    for clause in re.split(r"[，,；;。]|\s\+\s|(?<=\d)\s*\+\s*", s):
        for m in QTY.finditer(clause):
            act = next((w for w in ACT if w in clause.lower()), None) or next((w for w in ACT if w in s.lower()), None)
            unit = m.group(2).replace("℃", "°C").replace("cm²", "cm2")
            key = "qty:%s:%s" % (act, unit) if act else None
            F.add("param", clause.strip()[:60], m.group(1).replace(" ", ""), rel, ln, text=s, unit=unit, kind="doc_quantity", key=key)


def read_doc(F, path, rel, text):
    lines = text.splitlines()
    if len(lines) <= 1500:  # every line of a note / card / paper text is citable as written
        for ln, raw in enumerate(lines, 1):
            if len(raw.strip()) > 5 and not re.match(r"^\s*(#|```|\|?\s*-{3})", raw):
                F.add("note", "line", re.sub(r"^\s*[-*+]\s*", "", raw.strip())[:300], rel, ln, text=raw, kind="doc_line")
    datafile = bool(re.search(r"data|dataset|card|readme|corpus|数据", os.path.basename(rel), re.I))
    for ln, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            continue
        low = s.lower()
        dataish = datafile or re.search(r"data|dataset|corpus|split|train|test|valid|样本|数据|划分|训练集|测试集|验证集|预处理|preprocess|label|annotat|标注", low)
        read_quantities(F, rel, ln, s)
        if re.search(r"not provided|not included|missing|未提供|缺失|见附录|待补|unknown|未知", low):
            F.add("other", "missing_reference", s[:200], rel, ln, text=s, kind="doc_missing")
        for rx, kind in DATA_RX:
            for m in re.finditer(rx, s, re.I):
                if kind in ("size", "ratio", "folds") and not dataish:
                    continue
                if kind == "version" and not datafile and not re.search(r"data|dataset|corpus|release|version|版本|数据", low):
                    continue
                F.add("data" if kind != "ratio" and kind != "folds" else "split", "data_" + kind, m.group(0).strip(), rel, ln, text=s, kind="doc_" + kind,
                      key="data_" + kind if kind in ("size", "version", "ratio", "folds") else None)
        for mm in VER_RX.finditer(s):
            F.add("env", mm.group(1).lower(), mm.group(2), rel, ln, text=s, kind="doc_version")
        for mm in HW_RX.finditer(s):
            F.add("hardware", "device", mm.group(1).strip(), rel, ln, text=s, kind="doc_hardware")
        m = re.search(r"^\s*(?:\$|>)?\s*((?:python3?|torchrun|accelerate launch|bash|sh|Rscript|matlab -batch)\s+\S+.*)$", s)
        if m and len(m.group(1)) < 300:
            F.add("command", "command", m.group(1).strip("` "), rel, ln, text=s, kind="doc_command")
        for m in re.finditer(r"`(python3?\s+[^`]+|torchrun\s+[^`]+|bash\s+[^`]+)`", s):
            F.add("command", "command", m.group(1), rel, ln, text=s, kind="doc_command")
        m = re.search(r"\b(seed|随机种子)\D{0,12}(\d{1,6})", s, re.I)
        if m:
            F.add("seed", "seed", int(m.group(2)), rel, ln, text=s, kind="doc_seed")
        WORDN = {"one": 1, "single": 1, "a single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "一": 1, "两": 2, "三": 3, "五": 5, "十": 10}
        for m in re.finditer(r"(\d+|one|single|two|three|four|five|ten|[一两三五十])\s*(?:independent |random |different )?(runs?|seeds?|repeats?|repetitions?|trials?|次(?:独立)?(?:运行|重复|实验))(?:\s+per\s+\w+)?", s, re.I):
            if not re.search(r"run|seed|repeat|trial|average|mean|std|重复|运行|平均|标准差", low):
                continue
            pre = s[max(0, m.start() - 40):m.start()].lower()
            planned = bool(re.search(r"\b(plan|planned|will|future|todo|before|later|intend|should)\b|计划|将|拟", pre))
            if re.search(r"\b(best|worst|older|old|previous|that|this)\s*$", pre):
                continue
            n = int(m.group(1)) if m.group(1).isdigit() else WORDN.get(m.group(1).lower(), None)
            if n is None:
                continue
            F.add("repeat", "num_runs (planned, not done)" if planned else "num_runs", n, rel, ln, text=s, kind="doc_repeats_planned" if planned else "doc_repeats",
                  key="num_runs_planned" if planned else "num_runs")
        for k, v in re.findall(r"\b([a-zA-Z_][\w.]{1,40})\s*[=:]\s*([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)(?![\w.])", s):
            if canon(k):
                F.add("param", k, scalar(v), rel, ln, text=s, kind="doc_param")
        for zh, key in (("学习率", "learning_rate"), ("批大小", "batch_size"), ("批量大小", "batch_size"), ("训练轮数", "epochs"), ("轮", "epochs"),
                        ("权重衰减", "weight_decay"), ("随机种子", "seed"), ("动量", "momentum")):
            m = re.search(r"%s\D{0,6}?([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)" % zh, s)
            if m and (zh != "轮" or re.search(r"训练|epoch", s, re.I)):
                F.add("param", zh, scalar(m.group(1)), rel, ln, text=s, kind="doc_param", key=key)


def read_notebook(F, path, rel, text):
    try:
        nb = json.loads(text)
    except Exception:
        return
    code = []
    for i, c in enumerate(nb.get("cells") or []):
        src = "".join(c.get("source") or []) if isinstance(c.get("source"), list) else (c.get("source") or "")
        if c.get("cell_type") == "code":
            code.append(src)
            for o in c.get("outputs") or []:
                t = "".join(o.get("text") or []) if isinstance(o.get("text"), list) else (o.get("text") or "")
                if t:
                    read_log(F, path, "%s#cell%d-out" % (rel, i), t, 3000)
        else:
            read_doc(F, path, "%s#cell%d" % (rel, i), src)
    read_code(F, path, rel + "#code", "\n".join(code))


def norm_value(v):
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, (int, float)):
        return repr(float(v))
    s = str(v).strip().strip("'\"").lower()
    try:
        return repr(float(s))
    except Exception:
        return re.sub(r"\s+", "", s)


def conflicts(items):
    """Same canonical parameter with different values in different sources."""
    by = {}
    for f in items:
        if isinstance(f["value"], str) and re.fullmatch(r"[A-Za-z_][\w]*\.[\w.]+|args|self\.\w+|cfg\W.*|config\W.*", f["value"].strip()):
            continue  # a variable, not a value
        if f["key"] and f["cat"] in ("param", "seed", "split", "repeat", "data") and f["kind"] not in ("code_arg", "code_call") and not str(f["value"]).startswith("("):
            by.setdefault(f["key"], []).append(f)
    out = []
    for k, fs in by.items():
        vals = {}
        for f in fs:
            vals.setdefault(norm_value(f["value"]), []).append(f)
        if k.startswith("qty:"):  # lab quantities: several steps share a key; conflict only if two files' value sets are not nested
            per = {}
            for f in fs:
                per.setdefault(f["src"], set()).add(norm_value(f["value"]))
            srcs = list(per)
            bad = any(not (per[a] <= per[b] or per[b] <= per[a]) for i, a in enumerate(srcs) for b in srcs[i + 1:])
            if not bad:
                continue
        if len(vals) > 1 and len({f["src"] for f in fs}) > 1:
            out.append({"key": k, "values": [{"value": v[0]["value"], "facts": [x["id"] for x in v], "sources": ["%s:%s" % (x["src"], x["line"]) for x in v],
                                              "kinds": sorted({x["kind"] for x in v})} for v in vals.values()]})
    return out


PRIORITY = ["log_args", "log_header", "log_progress", "config", "code_kwarg", "code_const", "code_default", "doc_param", "env_pin"]


def resolve(items, key):
    """Value that actually ran: log > config > code > notes; returns (fact, reason)."""
    fs = [f for f in items if f["key"] == key and not str(f["value"]).startswith("(")]
    if not fs:
        return None, "not found"
    fs.sort(key=lambda f: PRIORITY.index(f["kind"]) if f["kind"] in PRIORITY else 99)
    return fs[0], "highest-priority source (%s)" % fs[0]["kind"]
