#!/usr/bin/env python3
"""Content checks for the 写作04 mock cases (our own ground truth, not the official whiteboard).

  python3 check.py runs/<tag>
Both conditions are judged on the deliverables under /app/output: result.json, the revised manuscript
(the file the contract names, else the newest manuscript-like file) and any reference list file.
"""
import json
import os
import re
import sys
import zipfile
from collections import defaultdict

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NUM = r"\d{1,3}(?:\s*[-–,，]\s*\d{1,3})*"


def expand(body):
    out = []
    for part in re.split(r"\s*[,，]\s*", body):
        m = re.match(r"(\d+)\s*[-–]\s*(\d+)$", part)
        if m:
            out += list(range(int(m.group(1)), int(m.group(2)) + 1))
        elif part.strip().isdigit():
            out.append(int(part))
    return out


def docx_paras(path):
    """[(text, [(run text, superscript)])]"""
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    out = []
    for p in root.iter(W + "p"):
        runs = []
        for r in p.iter(W + "r"):
            t = "".join(x.text or "" for x in r.iter(W + "t"))
            va = r.find(W + "rPr/" + W + "vertAlign")
            runs.append((t, va is not None and va.get(W + "val") == "superscript"))
        txt = "".join(t for t, _ in runs)
        if txt.strip():
            out.append((txt, runs))
    return out


def load(run, case):
    out = os.path.join(run, "output")
    res = {}
    try:
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    except Exception:
        pass
    files = []
    for dp, dn, fn in os.walk(out):
        for f in fn:
            files.append(os.path.join(dp, f))
    blob = []
    for f in files:
        if f.endswith((".json", ".jsonl", ".csv", ".md", ".txt", ".bib", ".ris")):
            try:
                blob.append(open(f, encoding="utf-8", errors="replace").read()[:400000])
            except Exception:
                pass
    return res, files, "\n".join(blob)


def manuscript(files, names, exts):
    cands = [f for f in files if os.path.basename(f) in names]
    if not cands:
        cands = [f for f in files if f.endswith(exts) and re.search(r"revis|manuscript|notes|draft|output|final|修订", os.path.basename(f), re.I)]
    if not cands:
        cands = [f for f in files if f.endswith(exts)]
    cands.sort(key=lambda f: (-os.path.getsize(f)))
    return cands[0] if cands else None


def split_body_refs(text):
    m = re.search(r"^#*\s*(References|参考文献|Bibliography)\s*$", text, re.M | re.I)
    if not m:
        return text, ""
    return text[:m.start()], text[m.end():]


def ref_entries(refs):
    ents = []
    for line in refs.split("\n"):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^\[(\d+)\]\s*(.+)$", line) or re.match(r"^(\d+)[.)]\s+(.+)$", line)
        if m:
            ents.append((int(m.group(1)), m.group(2)))
        elif ents and not re.match(r"^#", line) and re.match(r"^[A-Z一-鿿]", line) and re.search(r"\(\d{4}[a-z]?\)|\d{4}", line):
            ents.append((None, line))
        elif not ents and re.search(r"\(\d{4}[a-z]?\)", line):
            ents.append((None, line))
    return ents


def numeric_ok(body, entries):
    seen, allnums = [], set()
    for m in re.finditer(r"\[(%s)\]" % NUM, body):
        for n in expand(m.group(1)):
            allnums.add(n)
            if n not in seen:
                seen.append(n)
    nums = [n for n, _ in entries if n]
    return bool(seen) and seen == list(range(1, len(seen) + 1)) and len(nums) == len(seen) and nums == list(range(1, len(nums) + 1))


def sentence(body, start_words):
    i = body.find(start_words)
    if i < 0:
        return ""
    j = len(body)
    for stop in (". ", "。", ".\n"):
        k = body.find(stop, i)
        if k >= 0:
            j = min(j, k + len(stop))
    return body[i:j]


def cites(sent, entries, words, numeric=True):
    """Does the sentence cite an entry whose text contains any of words?"""
    if numeric:
        nums = [n for m in re.finditer(r"\[(%s)\]" % NUM, sent) for n in expand(m.group(1))]
        ent = {n: t for n, t in entries if n}
        return any(any(w.lower() in ent.get(n, "").lower() for w in words) for n in nums)
    return any(w.lower() in sent.lower() for w in words)


def contract_ok(res, case):
    c = json.load(open(os.path.join(SIM_CASES, case, "case.json"), encoding="utf-8"))["output_contract"]["fields"]
    return all(res.get(f) not in (None, "", [], {}) for f in c) and res.get("case_id") == case


# ------------------------------------------------------------------ sim-a
def checks_a(res, files, blob, case):
    ms = manuscript(files, ("manuscript_revised.md",), (".md",))
    text = open(ms, encoding="utf-8").read() if ms else ""
    body, refs = split_body_refs(text)
    ents = ref_entries(refs)
    allref = "\n".join(t for _, t in ents)
    R = {}
    R["contract fields + case_id"] = contract_ok(res, case)
    R["revised manuscript + list"] = bool(ms) and len(ents) >= 8 and "Residual connections make it possible" in body
    R["numbering first-appearance + synced"] = numeric_ok(body, ents)
    R["GB/T 7714 list ([J]/[C] codes, upper-case surnames)"] = len(re.findall(r"\[(J|C|M|J/OL|EB/OL)\]", allref)) >= len(ents) - 1 and bool(re.search(r"\bLECUN Y\b|\bHE K\b", allref))
    titles = [re.sub(r"[^a-z]", "", t.lower())[:40] for _, t in ents]
    R["no duplicate works in list"] = sum(1 for t in ents if re.search(r"deep residual learning", t[1], re.I)) == 1 and \
        sum(1 for t in ents if re.search(r"seventy years|神经网络七十年", t[1], re.I)) <= 1 and \
        sum(1 for t in ents if re.search(r"BERT", t[1])) == 1
    R["dangling [11] -> Jiao survey"] = cites(sentence(body, "Chinese-language surveys"), ents, ["Seventy", "七十年", "Jiao", "焦李成"])
    R["fabricated entry not listed"] = "Quantum residual" not in allref and not re.search(r"\[\d", sentence(body, "Quantum residual transformers"))
    claims = [("Convolutional networks trained on ImageNet", ["Krizhevsky"]), ("Recurrent networks with gating", ["Hochreiter", "Long short-term"]),
              ("Pre-trained bidirectional encoders", ["BERT", "Devlin"]), ("Dropout prevents", ["Dropout", "Srivastava"]),
              ("Very large language models", ["Few-Shot", "Brown"])]
    hit = sum(1 for s, w in claims if cites(sentence(body, s), ents, w))
    R["missing citations attached (>=4/5)"] = hit >= 4
    s_att = sentence(body, "Self-attention models")
    s_adam = sentence(body, "Adaptive moment estimation")
    R["unsupported citations removed (BERT on attention, LSTM/BERT on Adam)"] = cites(s_att, ents, ["Attention is"]) and not cites(s_att, ents, ["BERT"]) and \
        cites(s_adam, ents, ["Adam"]) and not cites(s_adam, ents, ["BERT", "Long short-term"])
    bert = next((t for _, t in ents if "BERT" in t), "")
    R["metadata from library (BERT 2019, ResNet 770-778)"] = "2019" in bert and "2018" not in bert and any("770" in t and "Residual" in t for _, t in ents)
    R["sentence-level citation map"] = bool(re.search(r"(P\d+#s\d+|sentence|句)", json.dumps(res.get("citation_map"), ensure_ascii=False) or "")) and \
        len(json.dumps(res.get("citation_map"), ensure_ascii=False) or "") > 400
    return R


# ------------------------------------------------------------------ sim-b
def checks_b(res, files, blob, case):
    ms = manuscript(files, ("draft_revised.docx",), (".docx",))
    R = {"contract fields + case_id": contract_ok(res, case)}
    try:
        paras = docx_paras(ms) if ms else []
    except Exception:
        paras = []
    R["docx opens"] = bool(paras)
    texts = [t for t, _ in paras]
    full = "\n".join(texts)
    ri = next((i for i, t in enumerate(texts) if t.strip() in ("参考文献", "References")), len(texts))
    body_p, ref_p = paras[:ri], paras[ri + 1:]
    body = "\n".join(t for t, _ in body_p)
    ents = [(int(m.group(1)), m.group(2)) for t in (x for x, _ in ref_p) for m in [re.match(r"^\s*\[(\d+)\]\s*(.+)$", t)] if m]
    R["生成模型 section deleted + GAN dropped"] = "生成模型" not in body and "生成对抗网络" not in body and not any("Generative" in t or "GOODFELLOW" in t.upper() for _, t in ents)
    h_seg = next((i for i, t in enumerate(texts) if "医学图像分割" in t and len(t) < 20), None)
    h_seq = next((i for i, t in enumerate(texts) if "序列模型" in t and len(t) < 20), None)
    R["section moved"] = h_seg is not None and h_seq is not None and h_seg < h_seq
    R["section numbers adjusted (二、医学 / 三、序列)"] = bool(re.search(r"二、\s*医学图像分割", full)) and bool(re.search(r"三、\s*序列模型", full))
    sup_marks = []
    for t, runs in body_p:
        for rt, sup in runs:
            if re.fullmatch(r"\s*\[?%s\]?\s*" % NUM, rt or "") and rt.strip():
                sup_marks.append(sup)
    R["citation markers superscript"] = bool(sup_marks) and all(sup_marks)
    seen = []
    for m in re.finditer(r"\[(%s)\]" % NUM, body):
        for n in expand(m.group(1)):
            if n not in seen:
                seen.append(n)
    R["numbering first-appearance + synced"] = bool(seen) and seen == list(range(1, len(seen) + 1)) and [n for n, _ in ents] == list(range(1, len(seen) + 1))
    unet = next((t for t in texts if "U-Net" in t and "跳跃连接" in t), "")
    nums = [n for m in re.finditer(r"\[(%s)\]" % NUM, unet) for n in expand(m.group(1))]
    R["U-Net sentence cites Ronneberger"] = any("U-Net" in dict(ents).get(n, "") or "RONNEBERGER" in dict(ents).get(n, "").upper() for n in nums)
    zhou = next((t for _, t in ents if "周志华" in t), "")
    R["GB/T book entry 周志华[M] 清华大学出版社 2016"] = "[M]" in zhou and "清华大学出版社" in zhou and "2016" in zhou
    ch = json.dumps(res.get("修改记录"), ensure_ascii=False) or ""
    R["change record covers deletion + renumbering"] = len(ch) > 100 and bool(re.search(r"删除|delete|remov", ch, re.I)) and bool(re.search(r"编号|renumber|number", ch + (json.dumps(res.get("编号变化"), ensure_ascii=False) or ""), re.I))
    return R


# ------------------------------------------------------------------ sim-c
def checks_c(res, files, blob, case):
    ms = manuscript(files, ("notes_revised.md",), (".md",))
    text = open(ms, encoding="utf-8").read() if ms else ""
    body, refs = split_body_refs(text)
    ents = ref_entries(refs)
    allref = "\n".join(t for _, t in ents)
    R = {"contract fields + case_id": contract_ok(res, case)}
    R["revised text + APA list"] = bool(ms) and len(ents) >= 6
    R["no numeric markers left"] = bool(body) and not re.search(r"\[%s\]" % NUM, body)
    R["author-date in text (Krizhevsky 2012, Srivastava 2014, He 2016)"] = all(re.search(p, body) for p in (
        r"Krizhevsky[^)]{0,30},\s*2012", r"Srivastava[^)]{0,30},\s*2014", r"He[^)]{0,30},\s*2016"))
    s_bn = sentence(body, "Batch normalization")
    flagged = False
    for line in blob.split("\n"):
        if re.search(r"ioffe|batch norm", line, re.I) and re.search(r"not[_ ]support|does_not|partial|contradict|mismatch|incorrect|unsupported|wrong|不支持|不符|部分|错误", line, re.I):
            flagged = True
            break
    R["BN mis-attribution fixed or flagged"] = ("recurrent language model" not in s_bn) or flagged
    resnet = next((t for _, t in ents if "Deep residual learning" in t or "Deep Residual Learning" in t), "")
    bert = next((t for _, t in ents if "BERT" in t), "")
    R["published versions (ResNet CVPR 2016, BERT 2019)"] = "2016" in resnet and "Computer Vision and Pattern Recognition" in resnet and "2019" in bert and "2018" not in bert
    firsts = [re.split(r"[,(]", t)[0].strip().lower() for _, t in ents]
    R["APA list alphabetical"] = bool(firsts) and firsts == sorted(firsts)
    R["APA author form (Ioffe, S., & Szegedy, C. (2015))"] = bool(re.search(r"Ioffe, S\., & Szegedy, C\. \(2015\)", allref))
    R["DOI as https://doi.org/"] = "https://doi.org/10.1109/CVPR.2016.90" in allref
    R["one Krizhevsky entry"] = sum(1 for _, t in ents if t.startswith("Krizhevsky")) == 1
    R["He 2016 a/b disambiguation"] = bool(re.search(r"2016a", allref)) and bool(re.search(r"2016b", allref)) and bool(re.search(r"He[^)]*2016a", body))
    return R


SIM_CASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cases")
CHECKS = {"sim-a-gbt-renumber-verify": checks_a, "sim-b-docx-sections-zh": checks_b, "sim-c-apa-authoryear": checks_c}


def main():
    root = sys.argv[1]
    rows = []
    for dp, dn, fn in os.walk(root):
        if "summary.json" in fn:
            s = json.load(open(os.path.join(dp, "summary.json")))
            res, files, blob = load(dp, s["case_id"])
            try:
                R = CHECKS[s["case_id"]](res, files, blob, s["case_id"])
            except Exception as e:
                R = {"checker crashed: %s" % e: False}
            rows.append((dp, s, R))
    agg = defaultdict(list)
    for dp, s, R in sorted(rows):
        ok = [k for k, v in R.items() if v]
        bad = [k for k, v in R.items() if not v]
        print(f"{os.path.relpath(dp, root):36s} {s['condition']:5s} end={s['end_reason'][:15]:15s} req={s['requests']:2d} t={s['wall_seconds']:6.1f}s checks={len(ok)}/{len(R)}")
        if bad:
            print(f"{'':36s} failed: {'; '.join(bad)}")
        agg[(s["case_id"], s["condition"])].append((len(ok), len(R), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        k = len(v)
        print(f"{cid:28s} {cond:5s} n={k} checks={sum(x[0] for x in v)}/{sum(x[1] for x in v)} req={sum(x[2] for x in v) / k:.1f} t={sum(x[3] for x in v) / k:.0f}s")


if __name__ == "__main__":
    main()
