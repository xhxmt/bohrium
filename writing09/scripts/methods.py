#!/usr/bin/env python3
"""methods.py - write Methods / Experiments sections whose every value is traced to code, config, logs or notes.

  methods.py load  [--input /input] [--case /input/case.json]   extract facts, find conflicts and gaps
  methods.py read  [--facts [CAT]] [--file NAME [--part N]] [--gaps] [--conflicts] [--draft]
  methods.py build [--section /app/work/methods/section.md]    resolve {{F12}} refs, check numbers, tables, checklist, questions

State in /app/work/methods/, outputs in /app/output/. Stdlib only (PyYAML used when present; LibreOffice/LaTeX for previews).
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from mlib import caseio as C  # noqa: E402
from mlib import docx_io as DX  # noqa: E402
from mlib import facts as FX  # noqa: E402

WORK = "/app/work"
OUT = "/app/output"
CONFIG_EXT = (".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".conf")
CODE_EXT = (".py", ".sh", ".bash", ".r", ".m", ".jl", ".lua", ".cpp", ".c", ".java", ".js", ".ts")
LOG_EXT = (".log", ".out", ".err")
DOC_EXT = (".md", ".markdown", ".txt", ".rst", ".tex", ".docx", ".pdf", ".html")
ENV_NAMES = ("requirements.txt", "requirements-dev.txt", "environment.yml", "environment.yaml", "pyproject.toml", "setup.py", "setup.cfg",
             "dockerfile", "pipfile", "conda.txt", "pip_freeze.txt", "env.txt", "versions.txt", "renv.lock", "package.json")
FACT_REF = re.compile(r"\{\{\s*(F\d+)(?:\|([^}]*))?\s*\}\}")
ASK = re.compile(r"\{\{\s*(?:ASK|TODO|确认)\s*[:：]\s*([^}]+)\}\}")
NUM = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?(?:\s?%)?")
BOILER = re.compile(r"(may not generali[sz]e|further (research|work|studies) (is|are) needed|has (some|certain) limitations|"
                    r"results may vary|in future work we|limited by the dataset|may be affected by|仍有(一定)?局限|存在(一定的?)?局限|有待进一步|"
                    r"未来工作|可能不适用于所有|结果可能受到)", re.I)

# required elements (the six the task names) -> how to recognise them in facts / text
ELEMENTS = OrderedDict([
    ("steps", {"label": "方法步骤 / procedure", "facts": ["command"], "text": r"(step|first|then|finally|stage|pipeline|procedure|步骤|首先|然后|最后|阶段)"}),
    ("setup", {"label": "实验设置 (train/val/test, hardware, software, seed, repeats)", "facts": ["hardware", "env", "seed", "repeat"],
               "need": {"hardware": "hardware (GPU/CPU model and count)", "env": "software versions (framework, CUDA, Python)",
                        "seed": "random seed(s)", "repeat": "number of runs / repetitions"}}),
    ("params", {"label": "参数 (name, value, unit, applies to, source)", "facts": ["param"],
                "need_keys": ["learning_rate", "batch_size", "optimizer", "epochs|max_steps"]}),
    ("dataset", {"label": "数据集与划分 (name, version, size, preprocessing, split ratio, split method)", "facts": ["data", "split"],
                 "need_kinds": {"name": r"dataset|data_name|doc_|data", "version": "version", "size": "size", "split": "ratio|split|fold"}}),
    ("baselines", {"label": "对照实验 (baselines, versions, same budget, metrics, statistics)", "facts": ["baseline", "metric"]}),
    ("repro", {"label": "可复现性 (code version, environment, command, data access)", "facts": ["version", "command", "env"],
               "need": {"version": "code version (git commit / release)", "command": "exact command(s)", "access": "data access (URL/DOI/request)"}}),
    ("limits", {"label": "限制条件 (concrete failure scenarios and scope)", "facts": []}),
])


GENERIC = {"which", "what", "were", "used", "with", "from", "this", "that", "there", "have", "should", "would", "could", "value", "values",
           "confirm", "author", "please", "report", "given", "does", "used?", "many", "much", "where", "when", "they"}


def words(t):
    t = t.lower()
    w = {x for x in re.findall(r"[a-z]{4,}", t)} - GENERIC
    for run in re.findall(r"[\u3400-\u9fff]+", t):
        w |= {run[i:i + 2] for i in range(len(run) - 1)} - {"请问", "是否", "哪些", "确认", "请提", "提供", "补充", "所用", "使用"}
    return w


def wd():
    return os.path.join(WORK, "methods")


def jdump(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(o, fh, ensure_ascii=False, indent=1)


def jload(p, default=None):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()[:16]


def read_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        try:
            d = DX.Docx(path)
            return "\n".join(b["text"] for b in d.blocks())
        except Exception as e:
            return ""
    if ext == ".pdf":
        try:
            import fitz  # type: ignore
            return "\n".join(p.get_text() for p in fitz.open(path))
        except Exception:
            pass
        if shutil.which("pdftotext"):
            r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60)
            return r.stdout.decode("utf-8", "replace")
        return ""
    with open(path, "rb") as fh:
        raw = fh.read(4_000_000)
    if b"\x00" in raw[:4096]:
        return ""
    for enc in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return ""


def classify(path, text):
    base = os.path.basename(path).lower()
    if re.search(r"draft|草稿|初稿|待修改|to.?revise", base) and os.path.splitext(base)[1] in (".md", ".txt", ".docx", ".tex", ".markdown"):
        return "draft"
    ext = os.path.splitext(base)[1]
    if base in ENV_NAMES or base.startswith("requirements") or base == "dockerfile" or base.endswith(".dockerfile"):
        return "env"
    if ext == ".ipynb":
        return "notebook"
    if ext in LOG_EXT or re.search(r"(^|[_\-.])(log|logs|train_log|stdout|output)([_\-.]|$)", base):
        return "log"
    if ext == ".csv" or ext == ".tsv":
        return "table"
    if ext in CONFIG_EXT:
        if ext == ".json" and re.search(r"(metric|result|history|log)", base):
            return "log_json"
        return "config"
    if ext in CODE_EXT:
        return "code"
    if ext == ".txt" and re.search(r"(epoch|step|iter)\s*[:=\[]?\s*\d+.*(loss|acc)", text[:20000], re.I):
        return "log"
    if ext in DOC_EXT or ext == "":
        return "doc"
    return "other"


def cmd_load(a):
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    task = C.case_task(case) if case_path else ""
    F = FX.Facts()
    files, problems = [], []
    for root, _d, fs in os.walk(a.input):
        for f in sorted(fs):
            p = os.path.join(root, f)
            if os.path.abspath(p) == os.path.abspath(case_path or "") or f == "task.md" or f.startswith("."):
                continue
            rel = os.path.relpath(p, a.input)
            text = read_text(p)
            kind = classify(p, text)
            if kind in ("doc",) and task and re.search(r"(revis\w*|edit\w*|correct\w*|rewrite|improve|polish|修改|修订|改写|润色|更正)[^。.\n]{0,60}%s|%s[^。.\n]{0,60}(revis|edit|correct|rewrite|修改|修订|改写)" % (
                    re.escape(f), re.escape(f)), task, re.I):
                kind = "draft"  # the task names this file as the text to revise
            info = {"file": rel, "kind": kind, "bytes": os.path.getsize(p), "sha256_16": sha(p), "lines": text.count("\n") + 1 if text else 0}
            if not text and kind not in ("other",):
                problems.append("PROBLEM %s: no readable text (%s)" % (rel, "binary/scanned" if os.path.getsize(p) else "empty"))
                info["readable"] = False
            files.append(info)
            try:
                if kind == "config":
                    FX.read_config(F, p, rel, text)
                elif kind == "code":
                    FX.read_code(F, p, rel, text)
                    if p.endswith((".sh", ".bash")):
                        FX.read_log(F, p, rel, text, 2000)
                elif kind == "log":
                    FX.read_log(F, p, rel, text)
                elif kind == "log_json":
                    FX.read_config(F, p, rel, text)
                elif kind == "table":
                    FX.read_csv_metrics(F, p, rel, text)
                elif kind == "env":
                    FX.read_env(F, p, rel, text)
                elif kind == "notebook":
                    FX.read_notebook(F, p, rel, text)
                elif kind == "doc":
                    FX.read_doc(F, p, rel, text)
                elif kind == "draft":  # claims to verify, never a source of truth
                    n0 = len(F.items)
                    FX.read_doc(F, p, rel, text)
                    for f in F.items[n0:]:
                        f["kind"] = "draft_" + f["kind"]
                        f["cat"] = "draft" if f["cat"] != "note" else "draft"
            except Exception as e:
                problems.append("PROBLEM %s: extraction failed (%s)" % (rel, e))
            os.makedirs(os.path.join(wd(), "text"), exist_ok=True)
            with open(os.path.join(wd(), "text", re.sub(r"[^\w.\-]", "_", rel) + ".txt"), "w", encoding="utf-8") as fh:
                fh.write(text)
    if not files:
        problems.append("PROBLEM no materials under %s" % a.input)
    items = F.items
    conf = FX.conflicts(items)
    gaps = find_gaps(items, files)
    st = {"case_path": case_path, "input": a.input, "task": task, "files": files, "facts": items, "conflicts": conf, "gaps": gaps,
          "problems": problems, "lang": "zh" if len(re.findall(r"[\u3400-\u9fff]", task)) > 20 else "en"}
    jdump(st, os.path.join(wd(), "state.json"))
    print_load(st, case, case_path)
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", "partial"),
                       ("status_reason", "draft written by methods.py load; run methods.py build")])
    _c, fields = C.find_contract(case) if case else (None, [])
    for f in fields:
        res.setdefault(f, None)
    res["sources"] = files
    res["uncertainties"] = problems + ["conflict: %s" % c["key"] for c in conf]
    jdump(res, os.path.join(OUT, "result.json"))
    return 0


def domain_of(items, files):
    kinds = Counter(f["kind"] for f in files)
    ml = kinds.get("code", 0) + kinds.get("config", 0) + kinds.get("log", 0) + kinds.get("notebook", 0) + kinds.get("log_json", 0)
    mlwords = sum(1 for f in items if f["key"] in ("learning_rate", "batch_size", "epochs", "optimizer", "max_steps"))
    return "ml" if ml or mlwords >= 2 else "lab"


def find_gaps(items, files):
    if domain_of(items, files) == "lab":
        return lab_gaps(items, files)
    items = [f for f in items if f["cat"] != "draft"]
    cats = Counter(f["cat"] for f in items)
    keys = {f["key"] for f in items if f["key"]}
    kinds = " ".join(f["kind"] + " " + f["name"] for f in items)
    gaps = []
    if not any(f["cat"] == "hardware" for f in items):
        gaps.append({"element": "setup", "item": "hardware", "question": "Which hardware was used (GPU/CPU model, number of devices, memory)?"})
    envs = {f["name"] for f in items if f["cat"] == "env"}
    if not envs:
        gaps.append({"element": "setup", "item": "software", "question": "Which software versions were used (Python, framework, CUDA, key libraries)?"})
    elif not envs & {"torch", "pytorch", "tensorflow", "jax", "scikit-learn", "sklearn", "keras", "r", "matlab", "lightning", "transformers"}:
        gaps.append({"element": "setup", "item": "framework version", "question": "Which version of the main framework was used?"})
    if not any(f["cat"] == "seed" for f in items):
        gaps.append({"element": "setup", "item": "seed", "question": "Which random seed(s) were used, and is training deterministic?"})
    unpinned = [f["name"] for f in items if f["cat"] == "env" and f["value"] == "(unpinned)"]
    if unpinned:
        gaps.append({"element": "repro", "item": "unpinned packages", "question": "Which versions of %s were installed (unpinned in the requirements)?" % ", ".join(unpinned[:6])})
    runs = [f for f in items if f["key"] == "num_runs"]
    if runs and all(str(f["value"]) == "1" for f in runs):
        gaps.append({"element": "setup", "item": "single run", "question": "Results come from a single run: report this, or add runs with different seeds and give mean ± std?"})
    if not any(f["cat"] == "repeat" or f["key"] == "num_runs" for f in items):
        gaps.append({"element": "setup", "item": "repeats", "question": "How many independent runs/seeds were averaged, and how is variance reported (std, CI)?"})
    for k, q in (("learning_rate", "learning rate"), ("batch_size", "batch size"), ("optimizer", "optimizer")):
        if k not in keys and not any(f["name"].lower().endswith(("sgd", "adam", "adamw")) for f in items if k == "optimizer"):
            gaps.append({"element": "params", "item": k, "question": "What %s was used?" % q})
    if "epochs" not in keys and "max_steps" not in keys and "epochs_logged" not in keys:
        gaps.append({"element": "params", "item": "training length", "question": "How long was training (epochs or steps), and what stopping rule was used?"})
    if not any(f["kind"] == "doc_size" for f in items) and not any(k and k.startswith("csv_rows") for k in keys):
        gaps.append({"element": "dataset", "item": "size", "question": "How many samples are in the dataset and in each split?"})
    if not any(f["cat"] == "split" for f in items):
        gaps.append({"element": "dataset", "item": "split", "question": "How was the data split (ratios, random/stratified, seed, fixed official split)?"})
    if not any(f["kind"] == "doc_version" for f in items) and not any("data_version" in f["name"] for f in items):
        gaps.append({"element": "dataset", "item": "version", "question": "Which dataset version/release (or download date) was used?"})
    if not any(f["kind"] == "doc_access" for f in items):
        gaps.append({"element": "repro", "item": "data access", "question": "Where can the data be obtained (URL, DOI, access request)?"})
    if not any(f["cat"] == "version" for f in items):
        gaps.append({"element": "repro", "item": "code version", "question": "Which code version (git commit or release tag) produced the results?"})
    if not any(f["cat"] == "command" for f in items):
        gaps.append({"element": "repro", "item": "command", "question": "What exact command(s) run training and evaluation?"})
    if not any(f["cat"] == "baseline" for f in items):
        gaps.append({"element": "baselines", "item": "baselines", "question": "Which baselines were compared (name, version/checkpoint), under the same budget and data?"})
    if not any(f["cat"] == "metric" for f in items):
        gaps.append({"element": "baselines", "item": "metrics", "question": "Which evaluation metrics and statistics (mean ± std, significance test) are reported?"})
    return gaps


def lab_gaps(items, files):
    gaps = []
    blob = " ".join(str(f["value"]) + " " + (f.get("text") or "") for f in items).lower()
    checks = [("materials", "suppliers / purity", r"(sigma|aldrich|alfa|tci|macklin|阿拉丁|麦克林|纯度|purity|supplier|供应商|99\.\d*\s*%)",
               "Which suppliers and purities were used for the chemicals / materials?", "试剂 供应商 纯度"),
              ("setup", "instrument models", r"(model|型号|keithley|newport|oriel|enlitech|bruker|zeiss|hitachi|thermo|agilent|shimadzu|岛津)",
               "Which instruments (manufacturer and model) were used for deposition and measurement?", "仪器 型号 厂家 设备"),
              ("setup", "ambient conditions", r"(humidity|湿度|rh\b|温度|room temperature|glove ?box|手套箱|ppm)",
               "Under which ambient conditions (atmosphere, temperature, humidity) were the steps performed?", "环境 湿度 温度 气氛"),
              ("repeats", "sample statistics", r"(\bn\s*=|器件数|samples?|devices?|批次|个器件|重复|std|标准差|±)",
               "How many samples/devices per condition, from how many batches, and how is variation reported?", "器件 样品 批次 标准差 统计"),
              ("repro", "date / batch ids", r"(20\d\d-\d\d-\d\d|批次|batch)", "Which batches/dates do the reported results come from?", "批次 日期")]
    for el, item, rx, q, zh in checks:
        if not re.search(rx, blob, re.I):
            gaps.append({"element": el, "item": item, "question": q, "zh": zh})
    for f in items:
        if f["kind"] == "doc_missing":
            gaps.append({"element": "materials", "item": "missing document", "zh": "未提供 附录 " + str(f["value"])[:60],
                         "question": "The materials refer to information that is not provided: \"%s\" (%s:%s). Please supply it." % (f["value"][:120], f["src"], f["line"])})
    if not any(f["cat"] == "data" for f in items) and not any(f["kind"] in ("csv_rows",) for f in items):
        pass
    return gaps


def fact_line(f, n=90):
    v = f["value"]
    vs = ("%g" % v) if isinstance(v, float) else str(v)
    return "%s [%s] %s = %s%s  <- %s:%s%s" % (f["id"], f["cat"], f["name"], vs[:n], (" " + f["unit"]) if f.get("unit") else "",
                                              f["src"], f["line"] or "-", ("  (%s)" % f["key"]) if f.get("key") and f["key"] != f["name"] else "")


def print_load(st, case, case_path):
    print("CASE: %s" % (C.case_id(case, case_path) if case_path else "?"))
    print("TASK (from case.json, in full; /input/task.md is the general topic statement):\n" + ((st["task"] or "")[:4000]))
    print("OUTPUT CONTRACT:\n" + "\n".join(C.contract_summary(C.find_contract(case)[0] if case else None)))
    for p in st["problems"]:
        print(p)
    print("MATERIALS:")
    for f in st["files"]:
        print("  %-45s %-9s %7d lines" % (f["file"][:45], f["kind"], f["lines"]))
    cats = Counter(f["cat"] for f in st["facts"])
    print("FACTS: %d (%s)" % (len(st["facts"]), ", ".join("%s %d" % kv for kv in cats.most_common())))
    keyfacts = [f for f in st["facts"] if f["key"] in ("learning_rate", "batch_size", "epochs", "max_steps", "optimizer", "seed", "weight_decay", "num_runs", "dataset", "model")]
    for f in keyfacts[:30]:
        print("  " + fact_line(f))
    for c in st["conflicts"]:
        print("  CONFLICT %s: %s" % (c["key"], " vs ".join("%s (%s)" % (v["value"], ", ".join(v["sources"][:2])) for v in c["values"])))
    print("GAPS (ask the author / mark in the text):")
    for g in st["gaps"]:
        print("  GAP %s/%s: %s" % (g["element"], g["item"], g["question"]))
    print("\nNEXT: methods.py read --facts (all facts by category), read --file NAME, then write %s/section.md with {{F<id>}} for every value and run methods.py build" % wd())


def cmd_read(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run methods.py load first")
        return 1
    if a.file:
        cand = [f for f in st["files"] if a.file in f["file"]]
        if not cand:
            print("no file matching %s" % a.file)
            return 1
        f = cand[0]
        t = open(os.path.join(wd(), "text", re.sub(r"[^\w.\-]", "_", f["file"]) + ".txt"), encoding="utf-8").read()
        lines = t.splitlines()
        per = max(50, a.part_lines)
        part = max(1, a.part)
        tot = (len(lines) - 1) // per + 1
        print("== %s [%s] lines %d-%d of %d (part %d/%d) ==" % (f["file"], f["kind"], (part - 1) * per + 1, min(len(lines), part * per), len(lines), part, tot))
        for i, ln in enumerate(lines[(part - 1) * per: part * per], (part - 1) * per + 1):
            print("%5d| %s" % (i, ln[:300]))
        return 0
    if a.conflicts:
        for c in st["conflicts"]:
            print("CONFLICT %s" % c["key"])
            for v in c["values"]:
                print("   %s  facts %s  sources %s  kinds %s" % (v["value"], ",".join(v["facts"]), "; ".join(v["sources"]), ",".join(v["kinds"])))
        return 0
    if a.gaps:
        for g in st["gaps"]:
            print("GAP %s/%s: %s" % (g["element"], g["item"], g["question"]))
        return 0
    cat = a.facts if isinstance(a.facts, str) and a.facts not in ("", "all") else None
    by = OrderedDict()
    for f in st["facts"]:
        if cat and f["cat"] != cat:
            continue
        by.setdefault(f["cat"], []).append(f)
    for c, fs in by.items():
        print("## %s (%d)" % (c, len(fs)))
        for f in fs[: a.limit]:
            print("  " + fact_line(f))
        if len(fs) > a.limit:
            print("  ... %d more: read --facts %s --limit %d" % (len(fs) - a.limit, c, len(fs)))
    return 0


# ============================================================== build
def fmt_value(f, override=None):
    if override:
        return override
    v = f["value"]
    if isinstance(v, bool):
        s = str(v).lower()
    elif isinstance(v, float):
        s = ("%g" % v) if abs(v) >= 1e-4 or v == 0 else ("%.0e" % v).replace("e-0", "e-")
        if re.fullmatch(r"\d+e-\d+", s):
            m = re.match(r"(\d+)e-(\d+)", s)
            s = "%s×10^-%s^" % (m.group(1), m.group(2)) if False else s
    else:
        s = str(v)
    return s + ((f["unit"] if f["unit"] == "%" else " " + f["unit"]) if f.get("unit") else "")


APPLY = [(r"optim|lr|learning|momentum|weight_decay|beta|eps|warmup|schedul|gamma|step_size", "optimizer / schedule"), (r"batch|epoch|step|iter|patience|accum|clip|precision|fp16|bf16|seed", "training loop"),
         (r"model|arch|backbone|hidden|layer|head|dropout|dim|embed|pretrain|num_classes|num_labels", "model"), (r"data|image_size|img|crop|augment|max_len|seq|token|split|ratio|fold", "data / input"),
         (r"eval|metric|test|val", "evaluation")]


def applies_to(f):
    name = (f.get("name") or "") + " " + (f.get("key") or "")
    pre = name.split(".")[0] if "." in name else ""
    for rx, lab in APPLY:
        if re.search(rx, name, re.I):
            return lab + ((" (%s)" % pre) if pre and pre.lower() not in lab else "")
    return {"env": "software environment", "hardware": "hardware", "seed": "randomness", "split": "data split", "repeat": "evaluation protocol",
            "data": "dataset", "metric": "evaluation", "baseline": "baseline"}.get(f.get("cat"), None)


def numbers_in(text):
    out = []
    for m in NUM.finditer(text):
        s = m.group(0).strip()
        if re.fullmatch(r"\d{4}", s) and 1900 <= int(s) <= 2100:
            continue  # years are checked separately only if they come from facts
        if re.search(r"\.\w{1,6}:\s*$|\bline\s*$|第\s*$|L$", text[max(0, m.start() - 12):m.start()]):
            continue  # file:line locators
        out.append((m.start(), m.end(), s))
    return out


def num_norm(s):
    s = s.replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except Exception:
        return None


def fact_numbers(f):
    vals = set()
    v = f["value"]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        vals.add(float(v))
    blob = re.sub(r"\b\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?|\b\d{2}:\d{2}:\d{2}\b", " ", str(v) + " " + (f.get("text") or ""))
    for m in re.finditer(r"\d+(?:\.\d+)?", re.sub(r"\b\d{4}-\d{2}-\d{2}", " ", str(v))):  # digits inside identifiers (resnet18, v2.1)
        vals.add(float(m.group(0)))
    for m in NUM.finditer(blob):
        x = num_norm(m.group(0))
        if x is not None:
            vals.add(x)
    return vals


def cmd_build(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run methods.py load first")
        return 1
    case_path = st.get("case_path")
    case = C.load_case(case_path)[0] if case_path else {}
    facts = {f["id"]: f for f in st["facts"]}
    plan = jload(os.path.join(wd(), "plan.json"), {}) or {}
    parts = sorted(glob.glob(os.path.join(wd(), "section*.md")), key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", os.path.basename(p))])
    if len(parts) > 1 and os.path.join(wd(), "section.md") in parts:
        parts.remove(os.path.join(wd(), "section.md"))  # section-1.md, section-2.md ... replace a stale section.md
    if a.section and os.path.exists(a.section) and a.section not in parts:
        parts = [a.section]
    checks, reviews, fixed = [], [], []
    if not parts:
        checks.append("CHECK no section file: write %s/section.md (or section-1.md, section-2.md …)" % wd())
    src = "\n\n".join(open(p, encoding="utf-8").read().strip() for p in parts)
    # 1. fact references
    used, unknown, bad_override, draft_refs = [], [], [], []

    def sub_ref(m):
        fid, override = m.group(1), m.group(2)
        f = facts.get(fid)
        if not f:
            unknown.append(fid)
            return "[%s?]" % fid
        used.append(fid)
        if f["cat"] == "draft":
            draft_refs.append(fid)
        if override is not None and override.strip() == "":
            return ""  # source marker only: {{F12|}}
        if override:
            fn = fact_numbers(f)
            for _a, _b, tok in numbers_in(override):
                x = num_norm(tok)
                if x is not None and x not in fn and not (tok.endswith("%") and round(x / 100, 9) in {round(v, 9) for v in fn}):
                    bad_override.append((fid, tok, override))
        return fmt_value(f, override)
    text = FACT_REF.sub(sub_ref, src)
    for fid in sorted(set(draft_refs)):
        checks.append("CHECK {{%s}} is a value from the draft being revised, not a source - use the config/log/notes fact, or put the old value in the change record only" % fid)
    for fid, tok, ov in bad_override:
        checks.append("CHECK {{%s|%s}}: number '%s' is not in the source of %s" % (fid, ov, tok, fid))
    text = re.sub(r"[ \t]+([.,;:)])", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    for fid in sorted(set(unknown)):
        checks.append("CHECK unknown fact id %s (use ids from methods.py read --facts)" % fid)
    asks = [m.group(1).strip() for m in ASK.finditer(text)]
    text = ASK.sub(lambda m: "[待作者确认: %s]" % m.group(1).strip() if re.search(r"[\u3400-\u9fff]", m.group(1)) else "[TO CONFIRM: %s]" % m.group(1).strip(), text)
    # 2. number provenance: every number in the prose must come from a referenced fact or the material
    src_nums = re.sub(r"\{\{[^}]*\}\}", " ", src)
    allowed = set()
    for fid in used:
        allowed |= fact_numbers(facts[fid])
    derived = [d for d in (plan.get("derived") or []) if isinstance(d, dict)]
    for d in derived:
        srcs = [x for x in (d.get("from") or []) if x in facts]
        if not srcs or not d.get("how"):
            checks.append("CHECK derived value %s needs 'from' (fact ids) and 'how' (the calculation)" % d.get("value"))
            continue
        for _a, _b, tok in numbers_in(str(d.get("value"))):
            if num_norm(tok) is not None:
                allowed.add(num_norm(tok))
    material_nums = set()
    for f in st["facts"]:
        if f["cat"] != "draft":  # the draft is what is being checked, not a source
            material_nums |= fact_numbers(f)
    raw_nums = set()  # every number in the raw text of the (non-draft) materials, also long documents and tables
    for fi in st["files"]:
        if fi["kind"] == "draft":
            continue
        tp = os.path.join(wd(), "text", re.sub(r"[^\w.\-]", "_", fi["file"]) + ".txt")
        if os.path.exists(tp):
            raw = re.sub(r"\b\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?", " ", open(tp, encoding="utf-8").read())
            for m in NUM.finditer(raw):
                x = num_norm(m.group(0))
                if x is not None:
                    raw_nums.add(x)
            for m in re.finditer(r"\d+(?:\.\d+)?", raw):
                raw_nums.add(float(m.group(0)))
    sentences = re.split(r"(?<=[.!?。！？])\s+|\n+", src)
    unsourced, from_material = [], []
    for sent in sentences:
        plain = re.sub(r"\{\{[^}]*\}\}", " ", sent)
        plain = re.sub(r"^\s*(\d+[.)、]|[-*+])(\s+|$)", " ", plain)  # list markers
        plain = re.sub(r"(\d+(?:\.\d+)?)\s*(?:[×x]|\\times)\s*10\^?\{?([-−]?\d+)\}?", lambda m: "%ge%s" % (float(m.group(1)), m.group(2).replace("−", "-")), plain)  # 2 × 10^-5 -> 2e-5
        plain = re.sub(r"\[\d+(?:\s*[,–-]\s*\d+)*\]|\b(?:top|Top)-?\d+\b|\b\d+-(?:fold|gram|shot|layer|bit|way)\b|\b[A-Za-z]+-\d+\b", " ", plain)  # citations, Top-5, 5-fold, ResNet-50
        if re.match(r"^\s*(#|\|?\s*-{3})", plain):
            plain = re.sub(r"^#+\s*[\d.]*", "", plain)
        for _s, _e, tok in numbers_in(plain):
            x = num_norm(tok)
            if x is None or (x in (0, 1, 2, 3) and not tok.endswith("%")):
                continue  # counts like 'two stages' / small ordinals are not checked
            if re.search(r"(Table|Fig\.?|Figure|Eq\.?|Section|Sec\.|Algorithm|表|图|式|节|步骤|Step)\s*%s" % re.escape(tok), plain):
                continue
            pct = tok.endswith("%")
            if x in allowed or (pct and round(x / 100, 9) in {round(v, 9) for v in allowed}):
                continue
            if x in material_nums or x in raw_nums or (pct and round(x / 100, 9) in {round(v, 9) for v in material_nums | raw_nums}):
                from_material.append((tok, sent.strip()[:140]))
            else:
                unsourced.append((tok, sent.strip()[:140]))
    for tok, s in unsourced:
        checks.append("CHECK number '%s' has no source in the materials: \"%s\" -- reference a fact {{F..}}, or mark it {{ASK: ...}}" % (tok, s))
    for tok, s in from_material[:20]:
        reviews.append("REVIEW number '%s' is in the materials but written without a {{F..}} reference: \"%s\"" % (tok, s))
    # 3. conflicts: used facts that belong to a conflicting key must be acknowledged
    resolved = {k: v for k, v in (plan.get("resolve") or {}).items()} if isinstance(plan.get("resolve"), dict) else {}
    for c in st["conflicts"]:
        ids = [x for v in c["values"] for x in v["facts"]]
        if set(ids) & set(used) and c["key"] not in resolved:
            reviews.append("REVIEW conflict on %s (%s) - say in plan.json 'resolve' which value ran and why, or ASK the author" % (
                c["key"], " vs ".join(str(v["value"]) for v in c["values"])))
    # 4. element coverage
    low = text.lower()
    cover = OrderedDict()
    for el, spec in ELEMENTS.items():
        fs = [facts[f] for f in used if facts[f]["cat"] in spec.get("facts", [])]
        cover[el] = {"facts_used": [f["id"] for f in fs], "label": spec["label"]}
    heads = [h.lower() for h in re.findall(r"^#+\s*(.+)$", src, re.M)]
    if domain_of(st["facts"], st["files"]) != "lab" and not re.search(r"^\s*\d+[.)]\s|^\s*[-*]\s+\*\*?(step|stage)|步骤", src, re.M | re.I):
        reviews.append("REVIEW no ordered procedure: write the method as numbered steps with input / operation / output / stopping condition")
    need_heads = {"setup": r"setup|setting|implementation|training|环境|设置|实现|训练", "dataset": r"data|dataset|数据", "params": r"param|hyper|training|optimi|model|implementation|参数|超参|训练|模型",
                  "baselines": r"baseline|compar|对照|比较|基线", "repro": r"reproduc|复现|availability|code", "limits": r"limit|局限|限制|threat|scope|适用"}
    if domain_of(st["facts"], st["files"]) == "lab":
        need_heads = {"procedure": r"制备|步骤|procedure|fabricat|preparat|synthes|protocol|流程|方法",
                      "conditions": r"条件|condition|atmosphere|手套箱|环境|温度|ambient",
                      "characterization": r"表征|测试|测量|character|measure|analysis|检测",
                      "statistics": r"统计|数量|重复|statistic|replicate|sample size|器件数|样本",
                      "limits": r"limit|局限|限制|scope|适用"}
        ELEMENTS.update({k: {"label": k, "facts": []} for k in need_heads if k not in ELEMENTS})
    for el, rx in need_heads.items():
        if not any(re.search(rx, h) for h in heads) and not re.search(rx, low[:20000]):
            reviews.append("REVIEW element '%s' (%s) not visibly covered (no heading/paragraph)" % (el, ELEMENTS[el]["label"]))
            cover[el]["missing"] = True
    # limitations: boilerplate vs concrete
    lim = re.split(r"^#+\s*.*(limit|局限|限制|threat|scope).*$", src, flags=re.M | re.I)
    lim_text = lim[-1] if len(lim) > 1 else ""
    for m in BOILER.finditer(lim_text or ""):
        reviews.append("REVIEW limitation '%s' is boilerplate - name the concrete failure scenario / data or setting where it breaks" % m.group(0))
    # 5. open gaps: each gap must be ASKed in the text or answered by a used fact or listed in plan.answered
    answered = set(plan.get("gaps_answered") or [])
    open_gaps = []
    for g in st["gaps"]:
        tag = "%s/%s" % (g["element"], g["item"])
        if tag in answered:
            continue
        gw = words(g["question"] + " " + g["item"] + " " + g.get("zh", ""))
        iw = words(g["item"] + " " + g.get("zh", "")) - {"data", "version", "model", "dataset"}
        if any(len(gw & words(q)) >= 2 or (iw & words(q)) for q in asks):
            continue
        open_gaps.append(g)
    if open_gaps:
        reviews.append("REVIEW %d material gap(s) not marked in the text: %s -- add {{ASK: ...}} where the value belongs, or list them in plan.json 'gaps_answered' with the fact that answers them" % (
            len(open_gaps), ", ".join("%s/%s" % (g["element"], g["item"]) for g in open_gaps)))
    # 6. outputs
    os.makedirs(OUT, exist_ok=True)
    base = plan.get("output_name") or "methods_section"
    md_path = os.path.join(OUT, base + ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(text.strip() + "\n")
    out_files = {"section_md": md_path}
    blocks = DX.md_to_blocks(text)
    docx = os.path.join(OUT, base + ".docx")
    DX.write_min_docx(docx, blocks)
    out_files["section_docx"] = docx
    if plan.get("latex") or re.search(r"latex|\.tex|overleaf", st.get("task") or "", re.I):
        texp = os.path.join(OUT, base + ".tex")
        with open(texp, "w", encoding="utf-8") as fh:
            fh.write(md_to_tex(text))
        out_files["section_tex"] = texp
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if exe:
        try:
            subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", OUT, docx], capture_output=True, timeout=120)
            if os.path.exists(os.path.join(OUT, base + ".pdf")):
                out_files["preview_pdf"] = os.path.join(OUT, base + ".pdf")
        except Exception:
            pass
    # parameter table: every used fact + key params, with sources
    ptab = []
    seen = set()
    for fid in list(dict.fromkeys(used)) + [f["id"] for f in st["facts"] if f["cat"] == "param" and f["key"] in
                                             ("learning_rate", "batch_size", "epochs", "optimizer", "weight_decay", "momentum", "seed")]:
        f = facts[fid]
        if f["cat"] in ("note", "draft", "other"):
            continue  # whole sentences are sources of the prose, not parameters
        k = (f["key"] or f["name"], str(f["value"]))
        if k in seen:
            continue
        seen.add(k)
        conf = next((c for c in st["conflicts"] if c["key"] == f["key"]), None)
        ptab.append(OrderedDict([("fact", fid), ("category", f["cat"]), ("name", f["name"]), ("canonical", f["key"]), ("value", f["value"]),
                                 ("unit", f.get("unit")), ("applies_to", (plan.get("applies_to") or {}).get(fid) or applies_to(f)), ("source", "%s:%s" % (f["src"], f["line"] or "-")),
                                 ("source_kind", f["kind"]), ("source_text", f["text"]), ("in_text", fid in used),
                                 ("conflict", " vs ".join(str(v["value"]) for v in conf["values"]) if conf else None),
                                 ("resolution", resolved.get(f["key"]) if conf else None)]))
    with open(os.path.join(OUT, "parameters.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        cols = list(ptab[0].keys()) if ptab else ["fact"]
        w.writerow(cols)
        for r in ptab:
            w.writerow([r.get(c) for c in cols])
    # reproducibility checklist
    def first(cat, rx=None):
        for f in st["facts"]:
            if f["cat"] == cat and (not rx or re.search(rx, f["name"] + " " + f["kind"], re.I)):
                return f
        return None
    def allf(cat, rx=None, key=None):
        out, seen_v = [], set()
        for f in st["facts"]:
            if f["cat"] != cat or (rx and not re.search(rx, f["name"] + " " + f["kind"], re.I)) or (key and f.get("key") != key):
                continue
            label = ("%s %s" % (f["name"], f["value"])) if cat == "env" else str(f["value"])
            if label in seen_v:
                continue
            seen_v.add(label)
            out.append((label, "%s:%s" % (f["src"], f["line"] or "-")))
        return out
    lab_domain = domain_of(st["facts"], st["files"]) == "lab"
    items = [("code version", allf("version")), ("environment / software", allf("env")), ("hardware", allf("hardware")),
             ("command", allf("command")), ("random seed", allf("seed")), ("repetitions (done)", allf("repeat", key="num_runs")),
             ("repetitions (planned, not done)", allf("repeat", key="num_runs_planned")),
             ("data access", allf("data", "access")), ("data version", allf("data", "version")), ("data size", allf("data", "size")), ("data split", allf("split"))]
    if lab_domain:
        items = [("procedure steps (documented lines)", [(str(f["value"])[:80], "%s:%s" % (f["src"], f["line"])) for f in st["facts"] if f["kind"] == "doc_line"][:12]),
                 ("quantities (value + unit)", [("%s %s" % (f["value"], f.get("unit") or ""), "%s:%s" % (f["src"], f["line"])) for f in st["facts"] if f["kind"] == "doc_quantity"][:20]),
                 ("measurement settings", [("%s = %s %s" % (f["name"], f["value"], f.get("unit") or ""), "%s:%s" % (f["src"], f["line"])) for f in st["facts"] if f["kind"] == "csv_param"]),
                 ("missing documents", [(str(f["value"])[:80], "%s:%s" % (f["src"], f["line"])) for f in st["facts"] if f["kind"] == "doc_missing"])]
    checklist = OrderedDict()
    for item, vals in items:
        planned = "planned" in item
        checklist[item] = OrderedDict([("status", ("given" if not planned else "planned only - not done") if vals else ("MISSING - ask author" if not planned and "missing" not in item else "none")),
                                       ("value", "; ".join(v for v, _src in vals) or None), ("source", "; ".join(src for _v, src in vals) or None)])
    questions = [OrderedDict([("element", g["element"]), ("item", g["item"]), ("question", g["question"]),
                              ("status", "open" if g in open_gaps else "marked in text / answered")]) for g in st["gaps"]]
    for q in asks:
        questions.append(OrderedDict([("element", "text"), ("item", "ASK"), ("question", q), ("status", "marked in text")]))
    for c in st["conflicts"]:
        questions.append(OrderedDict([("element", "conflict"), ("item", c["key"]),
                                      ("question", "Which value ran: %s?" % " / ".join("%s (%s)" % (v["value"], v["sources"][0]) for v in c["values"])),
                                      ("status", "resolved: " + resolved[c["key"]] if c["key"] in resolved else "open")]))
    with open(os.path.join(OUT, "questions_for_author.md"), "w", encoding="utf-8") as fh:
        fh.write("# Questions for the author / 待作者确认\n\n")
        for i, q in enumerate(questions, 1):
            fh.write("%d. [%s/%s] %s  (%s)\n" % (i, q["element"], q["item"], q["question"], q["status"]))
    # fact map: sentence -> facts
    fmap = []
    for sent in sentences:
        ids = FACT_REF.findall(sent)
        if ids:
            fmap.append(OrderedDict([("sentence", FACT_REF.sub(lambda m: fmt_value(facts[m.group(1)], m.group(2)) if m.group(1) in facts else m.group(0), sent).strip()[:400]),
                                     ("facts", [OrderedDict([("fact", i), ("value", facts[i]["value"] if i in facts else None),
                                                             ("source", "%s:%s" % (facts[i]["src"], facts[i]["line"] or "-") if i in facts else None),
                                                             ("source_text", facts[i]["text"] if i in facts else None)]) for i, _o in ids])]))
    with open(os.path.join(OUT, "fact_map.jsonl"), "w", encoding="utf-8") as fh:
        for r in fmap:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    quality = OrderedDict([("derived", derived), ("facts_total", len(st["facts"])), ("facts_used", len(set(used))), ("numbers_unsourced", [t for t, _ in unsourced]),
                           ("numbers_without_ref", [t for t, _ in from_material]), ("conflicts", st["conflicts"]), ("resolved", resolved),
                           ("gaps", st["gaps"]), ("open_gaps", open_gaps), ("asks", asks), ("coverage", cover), ("checks", checks), ("reviews", reviews)])
    jdump(quality, os.path.join(OUT, "quality.json"))
    jdump(checklist, os.path.join(OUT, "reproducibility_checklist.json"))
    with open(os.path.join(OUT, "reproducibility_checklist.md"), "w", encoding="utf-8") as fh:
        fh.write("# Reproducibility checklist\n\n| item | status | value | source |\n|-|-|-|-|\n")
        for k, v in checklist.items():
            fh.write("| %s | %s | %s | %s |\n" % (k, v["status"], str(v["value"] or "").replace("|", "\\|")[:120], v["source"] or ""))
    # diff against a draft in the materials (revision tasks)
    draft = None
    for f in sorted(st["files"], key=lambda f: f["kind"] != "draft"):
        if f["kind"] == "draft" or False and re.search(r"draft|method|section|manuscript|paper|稿|方法|章节|正文", f["file"], re.I) and not re.search(r"note|card|readme|data", f["file"], re.I):
            draft = f
            break
    diff = []
    if draft:
        import difflib
        dt = open(os.path.join(wd(), "text", re.sub(r"[^\w.\-]", "_", draft["file"]) + ".txt"), encoding="utf-8").read()
        split = lambda t: [x.strip() for x in re.split(r"(?<=[.!?。！？])\s+|\n+", re.sub(r"^#+\s*", "", t, flags=re.M)) if x.strip()]  # noqa: E731
        a_s, b_s = split(dt), split(text)
        sm = difflib.SequenceMatcher(None, a_s, b_s, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            old_t, new_t = " ".join(a_s[i1:i2]), " ".join(b_s[j1:j2])
            on = [t for _a, _b, t in numbers_in(old_t)]
            nn = [t for _a, _b, t in numbers_in(new_t)]
            diff.append(OrderedDict([("type", tag), ("draft", old_t[:600]), ("revised", new_t[:600]),
                                     ("numbers_removed", [x for x in on if x not in nn]), ("numbers_added", [x for x in nn if x not in on])]))
        for d in diff:
            for x in d["numbers_removed"]:
                if num_norm(x) is not None and num_norm(x) not in material_nums:
                    d.setdefault("note", []).append("draft value %s has no source in the materials" % x)
        with open(os.path.join(OUT, "changes_vs_draft.md"), "w", encoding="utf-8") as fh:
            fh.write("# Changes vs draft `%s`\n\n" % draft["file"])
            for i, d in enumerate(diff, 1):
                fh.write("%d. **%s**\n   - draft: %s\n   - revised: %s\n%s\n" % (i, d["type"], d["draft"] or "(none)", d["revised"] or "(removed)",
                         ("   - numbers: -%s +%s\n" % (d["numbers_removed"], d["numbers_added"])) if d["numbers_removed"] or d["numbers_added"] else ""))
        jdump(diff, os.path.join(OUT, "changes_vs_draft.json"))
        out_files["changes_vs_draft"] = os.path.join(OUT, "changes_vs_draft.md")
    plan.setdefault("changes", [])
    if diff:
        plan["changes"] = list(plan["changes"]) + [OrderedDict([("against_draft", draft["file"]), ("edits", diff)])]
    status, reason = write_result(st, case, case_path, plan, text, ptab, checklist, questions, fmap, quality, out_files, checks)
    print("section files: %s | facts used %d/%d | asks %d | conflicts %d | gaps open %d" % (
        ", ".join(os.path.basename(p) for p in parts) or "-", len(set(used)), len(st["facts"]), len(asks), len(st["conflicts"]), len(open_gaps)))
    for x in checks:
        print(x)
    for x in reviews[:25]:
        print(x)
    print("outputs: %s" % ", ".join(os.path.relpath(p, OUT) for p in out_files.values()) + ", parameters.csv, fact_map.jsonl, reproducibility_checklist.md, questions_for_author.md, quality.json")
    print("result.json -> %s | status=%s (%s)" % (os.path.join(OUT, "result.json"), status, reason))
    return 0


def md_to_tex(text):
    text = re.sub(r"(?m)^(#{1,6}\s.*)\n(?=[^\n])", r"\1\n\n", text)
    out = []
    for blk in re.split(r"\n\s*\n", text.strip()):
        hm = re.match(r"^(#{1,6})\s+(.*)", blk.strip())
        esc = lambda s: s.replace("\\", "\\textbackslash{}").replace("&", "\\&").replace("%", "\\%").replace("_", "\\_").replace("#", "\\#")  # noqa: E731
        if hm:
            lvl = len(hm.group(1))
            out.append("\\%s{%s}" % ({1: "section", 2: "subsection", 3: "subsubsection"}.get(lvl, "paragraph"), esc(hm.group(2))))
        elif blk.strip().startswith("|"):
            rows = [r for r in blk.strip().split("\n") if not re.match(r"^\|\s*-", r)]
            cells = [[esc(c.strip()) for c in r.strip().strip("|").split("|")] for r in rows]
            n = max(len(r) for r in cells)
            out.append("\\begin{tabular}{%s}\n\\hline\n%s\n\\hline\n\\end{tabular}" % ("l" * n, " \\\\\n".join(" & ".join(r) for r in cells) + " \\\\"))
        else:
            out.append(esc(" ".join(x.strip() for x in blk.strip().split("\n"))))
    return "\n\n".join(out) + "\n"


FIELD_MAP = [
    (r"section|chapter|draft|text|manuscript|methods?|experiment|章节|正文|成稿|稿件|方法|实验|artifact|deliverable|产物|output", "section"),
    (r"param|hyper|参数|超参|config|配置", "parameters"),
    (r"checklist|reproduc|复现|清单", "checklist"),
    (r"question|ask|confirm|manual|human|追问|确认|人工|todo|pending", "questions"),
    (r"source|provenance|trace|evidence|map|来源|证据|溯源|映射|fact", "fact_map"),
    (r"gap|missing|缺口|缺失|uncertain|不确定|limitation|局限|risk|conflict|冲突", "uncertainties"),
    (r"dataset|data|数据", "dataset"),
    (r"change|diff|修改|改动|log|history|version|版本|record", "changes"),
    (r"baseline|compar|对照|基线", "baselines"),
    (r"setup|setting|environment|hardware|设置|环境|硬件", "setup"),
    (r"summary|stat|overview|概要|统计|quality|check|检查", "summary"),
]


def field_key(f):
    return C.best_key(f, FIELD_MAP, broad=(FIELD_MAP[0][1],))


def write_result(st, case, case_path, plan, text, ptab, checklist, questions, fmap, q, out_files, checks):
    contract, fields = C.find_contract(case) if case else (None, [])
    specs = C.contract_specs(contract) if contract else {}
    user = dict(plan.get("fields") or {})
    rel = lambda p: os.path.relpath(p, OUT) if p else None  # noqa: E731
    uncert = ["open check: " + c for c in checks] + st["problems"] + \
             ["conflict %s: %s" % (c["key"], " vs ".join("%s (%s)" % (v["value"], v["sources"][0]) for v in c["values"])) for c in st["conflicts"] if c["key"] not in (q["resolved"] or {})] + \
             ["material gap %s/%s: %s" % (g["element"], g["item"], g["question"]) for g in st["gaps"] if not (plan.get("gaps_answered") and "%s/%s" % (g["element"], g["item"]) in plan["gaps_answered"])] + \
             list(plan.get("uncertainties") or [])
    facts = {f["id"]: f for f in st["facts"]}
    vals = {
        "section": OrderedDict([("markdown", rel(out_files.get("section_md"))), ("docx", rel(out_files.get("section_docx"))),
                                ("tex", rel(out_files.get("section_tex"))), ("preview_pdf", rel(out_files.get("preview_pdf"))), ("text", text.strip())]),
        "parameters": ptab, "checklist": checklist, "questions": questions, "fact_map": fmap, "uncertainties": uncert,
        "changes": [OrderedDict([("step", "methods.py build"), ("facts_used", len(fmap)), ("asks", q["asks"]),
                                 ("conflict_resolutions", q["resolved"])])] + list(plan.get("changes") or []),
        "dataset": [OrderedDict([("fact", f["id"]), ("name", f["name"]), ("value", f["value"]), ("source", "%s:%s" % (f["src"], f["line"]))])
                    for f in st["facts"] if f["cat"] in ("data", "split")],
        "baselines": [OrderedDict([("fact", f["id"]), ("name", f["name"]), ("value", f["value"]), ("source", "%s:%s" % (f["src"], f["line"]))])
                      for f in st["facts"] if f["cat"] in ("baseline", "metric")],
        "setup": [OrderedDict([("fact", f["id"]), ("name", f["name"]), ("value", f["value"]), ("source", "%s:%s" % (f["src"], f["line"]))])
                  for f in st["facts"] if f["cat"] in ("hardware", "env", "seed", "repeat")],
        "summary": OrderedDict([("facts_total", q["facts_total"]), ("facts_used", q["facts_used"]), ("numbers_unsourced", q["numbers_unsourced"]),
                                ("open_gaps", len(q["open_gaps"])), ("conflicts", len(st["conflicts"])), ("checks", checks), ("reviews", q["reviews"])]),
    }
    status = plan.get("status")
    auto = "success" if not checks else "partial"
    if status not in ("success", "partial", "cannot_determine", "failed", "refused") or (status == "success" and checks):
        status = auto
    reason = plan.get("status_reason") or ("section written; every value traced to the materials (%d facts), %d open questions for the author" % (
        q["facts_used"], sum(1 for x in questions if x["status"] == "open" or x["item"] == "ASK")) if status == "success" else "%d open check(s)" % len(checks))
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", status), ("status_reason", reason)])
    for f in fields:
        if f in ("case_id", "status", "status_reason"):
            continue
        if f in user:
            res[f] = user[f]
            continue
        k = field_key(f)
        v = vals.get(k) if k else None
        if v is None:
            res[f] = None
            print("contract: %s <- NOT MAPPED (give it in plan.json \"fields\")" % f)
            continue
        exp = (specs.get(f) or {}).get("type")
        if exp and not C.type_ok(v, exp):
            v = C.coerce(v, exp)
        res[f] = v
        print("contract: %s <- %s" % (f, k))
    for f, v in user.items():
        res.setdefault(f, v)
    for _pdf in glob.glob(os.path.join(OUT, "*.pdf")):
        if not glob.glob(os.path.splitext(_pdf)[0] + "_preview*.png"):
            C.png_preview(_pdf, OUT)
    _unc = [v for k, v in res.items() if re.search(r"uncertain|不确定", str(k))]
    _unc = _unc[0] if _unc and isinstance(_unc[0], list) else (locals().get("uncert") or [])
    _limits = C.split_uncertainties(_unc)

    extra = OrderedDict([("all_outputs", C.list_outputs(OUT)), ("limits", _limits), ("outputs", {k: rel(v) for k, v in out_files.items()}), ("sources", st["files"]), ("summary", vals["summary"]),
                         ("manual_confirmation", [x for x in questions if x["status"] != "marked in text / answered"]), ("uncertainties", uncert),
                         ("change_records", vals["changes"])])
    if C.strict_schema(contract) if contract else False:
        jdump(extra, os.path.join(OUT, "result_details.json"))
    else:
        for k, v in extra.items():
            res.setdefault(k, v)
    jdump(res, os.path.join(OUT, "result.json"))
    for fn in C.contract_files(contract) if contract else []:
        ext = os.path.splitext(fn)[1].lower()
        srcf = {".md": out_files.get("section_md"), ".docx": out_files.get("section_docx"), ".tex": out_files.get("section_tex"),
                ".csv": os.path.join(OUT, "parameters.csv"), ".pdf": out_files.get("preview_pdf"), ".jsonl": os.path.join(OUT, "fact_map.jsonl")}.get(ext)
        if ext == ".md" and re.search(r"question|confirm|追问|确认", fn, re.I):
            srcf = os.path.join(OUT, "questions_for_author.md")
        if ext == ".md" and re.search(r"checklist|reproduc|复现", fn, re.I):
            srcf = os.path.join(OUT, "reproducibility_checklist.md")
        if ext == ".tex" and not srcf:
            srcf = os.path.join(OUT, "methods_section.tex")
            with open(srcf, "w", encoding="utf-8") as fh:
                fh.write(md_to_tex(text))
        dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
        if srcf and os.path.exists(srcf) and os.path.abspath(srcf) != os.path.abspath(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(srcf, dst)
            print("contract file: %s" % fn)
        elif not srcf:
            print("contract file %s: NOT PRODUCED" % fn)
    return status, reason


def main(argv=None):
    global WORK, OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("load")
    p.add_argument("--input", default="/input")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--task-md", default="/input/task.md")
    p = sub.add_parser("read")
    p.add_argument("--facts", nargs="?", const="all", default=None)
    p.add_argument("--limit", type=int, default=60)
    p.add_argument("--file", default=None)
    p.add_argument("--part", type=int, default=1)
    p.add_argument("--part-lines", type=int, default=200)
    p.add_argument("--gaps", action="store_true")
    p.add_argument("--conflicts", action="store_true")
    p = sub.add_parser("build")
    p.add_argument("--section", default=None)
    a = ap.parse_args(argv)
    WORK, OUT = a.work, a.out
    if a.cmd == "read" and not (a.facts or a.file or a.gaps or a.conflicts):
        a.facts = "all"
    fn = {"load": cmd_load, "read": cmd_read, "build": cmd_build}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 1
    return fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
