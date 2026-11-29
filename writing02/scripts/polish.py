#!/usr/bin/env python3
"""polish.py - sentence-level academic polishing with a reason for every edit and meaning-preservation checks.

  polish.py load  [--input /input] [--case /input/case.json]   find text, glossary, style rules; split; hints
  polish.py read  [--part N | --block P3,P4 | --hints | --terms]
  polish.py build                                              apply edits-*.md, check invariants, sweep terms, export

State in /app/work/polish/, outputs in /app/output/. Stdlib only (LibreOffice / LaTeX used for previews when present).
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

from plib import caseio as C  # noqa: E402
from plib import manuscript as M  # noqa: E402
from plib import rules as R  # noqa: E402

WORK = "/app/work"
OUT = "/app/output"
TYPES = ("grammar", "word_choice", "terminology", "register", "concision", "chinglish", "punctuation", "structure", "clarity", "consistency",
         "abbreviation", "spelling", "translation", "format")
TYPE_ZH = {"语法": "grammar", "用词": "word_choice", "术语": "terminology", "语气": "register", "语域": "register", "简洁": "concision",
           "冗余": "concision", "中式英语": "chinglish", "直译": "chinglish", "标点": "punctuation", "句式": "structure", "结构": "structure",
           "清晰": "clarity", "一致": "consistency", "缩写": "abbreviation", "拼写": "spelling", "翻译": "translation", "格式": "format"}
REGISTERS = {"journal": r"journal|期刊|paper|论文|manuscript|稿件", "thesis": r"thesis|dissertation|学位论文|毕业论文",
             "grant": r"grant|proposal|基金|申请书|项目书", "response": r"response|rebuttal|reviewer|审稿|回复", "abstract": r"abstract|摘要"}


def wd():
    return os.path.join(WORK, "polish")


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


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()[:16]


def read_glossary(path):
    """CSV/TSV/JSON/MD table/'a: b' lines -> [{term, preferred, avoid[], note}]"""
    txt = M.read_text_file(path)
    out = []
    if path.endswith(".json"):
        try:
            d = json.loads(txt)
            items = d.items() if isinstance(d, dict) else [(x.get("term") or x.get("source") or x.get("zh") or x.get("en"), x) for x in d if isinstance(x, dict)]
            for k, v in items:
                if isinstance(v, str):
                    out.append({"term": str(k), "preferred": v, "avoid": []})
                elif isinstance(v, dict):
                    out.append({"term": str(k), "preferred": v.get("preferred") or v.get("target") or v.get("en") or v.get("translation") or str(k),
                                "avoid": [a for a in re.split(r"[;,/|，；]", str(v.get("avoid") or v.get("variants") or "")) if a.strip()], "note": v.get("note")})
            return out
        except Exception:
            pass
    rows = []
    if path.endswith((".csv", ".tsv")) or "," in txt.split("\n")[0] or "\t" in txt.split("\n")[0]:
        import io
        dl = "\t" if "\t" in txt.split("\n")[0] else ","
        rows = list(csv.reader(io.StringIO(txt), delimiter=dl))
    elif "|" in txt:
        rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in txt.splitlines() if ln.strip().startswith("|") and not re.match(r"^\|\s*-", ln.strip())]
    else:
        rows = [re.split(r"\s*(?:[:：=]|->|→|\t)\s*", ln.strip(" -*"), maxsplit=2) for ln in txt.splitlines() if re.search(r"[:：=→]|->|\t", ln)]
    if rows and rows[0] and re.search(r"term|术语|source|原文|preferred|推荐|中文|英文|zh|en|avoid|禁用", " ".join(rows[0]), re.I):
        head = [h.lower() for h in rows[0]]
        rows = rows[1:]
    else:
        head = []
    for r in rows:
        r = [x.strip() for x in r]
        if len(r) < 2 or not r[0]:
            continue
        def col(*names):
            for i, h in enumerate(head):
                if any(n in h for n in names) and i < len(r):
                    return r[i]
            return None
        term = col("term", "术语", "source", "原文", "中文", "zh") or r[0]
        pref = col("preferred", "推荐", "规范", "target", "英文", "en", "统一") or r[1]
        avoid = col("avoid", "禁用", "不用", "variant", "变体", "错误") or (r[2] if len(r) > 2 and not head else "")
        out.append({"term": term, "preferred": pref, "avoid": [a.strip() for a in re.split(r"[;,/|，；、]", avoid or "") if a.strip()], "note": col("note", "备注", "说明")})
    return out


def find_inputs(inp, case_path, case):
    files = []
    for root, _d, fs in os.walk(inp):
        for f in sorted(fs):
            p = os.path.join(root, f)
            if os.path.abspath(p) == os.path.abspath(case_path or "") or f == "task.md" or f.startswith("."):
                continue
            files.append(p)
    gl = [p for p in files if re.search(r"gloss|term|术语|词表|vocab", os.path.basename(p), re.I)]
    sty = [p for p in files if re.search(r"style|guide|风格|规范|要求|instruction|rule", os.path.basename(p), re.I) and p not in gl]
    text = [p for p in files if p not in gl and p not in sty and p.lower().endswith((".md", ".txt", ".tex", ".docx", ".markdown"))]
    text.sort(key=lambda p: (-(re.search(r"draft|manuscript|paper|abstract|稿|正文|摘要|论文|text|input|原文", os.path.basename(p), re.I) is not None), -os.path.getsize(p)))
    return text, gl, sty, [p for p in files if p not in text + gl + sty]


def cmd_load(a):
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    task = C.case_task(case) if case_path else ""
    texts, gls, stys, others = find_inputs(a.input, case_path, case)
    problems = []
    inline = None
    if not texts:
        # text may be inline in case.json
        for k in ("text", "source_text", "input_text", "原文", "manuscript", "paragraphs", "content"):
            r = C.find_key(case, [k]) if case else None
            if r and isinstance(r[1], (str, list)) and len(json.dumps(r[1], ensure_ascii=False)) > 200:
                inline = "\n\n".join(r[1]) if isinstance(r[1], list) else r[1]
                p = os.path.join(wd(), "inline_text.md")
                os.makedirs(wd(), exist_ok=True)
                open(p, "w", encoding="utf-8").write(inline)
                texts = [p]
                break
    if not texts:
        problems.append("PROBLEM no text to polish found (looked for .md/.txt/.tex/.docx and text fields in case.json)")
    docs = []
    for p in texts[: a.max_files]:
        try:
            ms = M.load(p)
            docs.append(ms)
        except Exception as e:
            problems.append("PROBLEM %s could not be read (%s)" % (p, e))
    gloss = []
    for p in gls:
        try:
            gloss += [dict(g, src=os.path.relpath(p, a.input)) for g in read_glossary(p)]
        except Exception as e:
            problems.append("PROBLEM glossary %s unreadable (%s)" % (p, e))
    # glossary given inline in the task ('A -> B', 'use X not Y')
    for m in re.finditer(r"[\"“']?([\w\- ]{2,40})[\"”']?\s*(?:->|→|统一为|统一成|改为)\s*[\"“']?([\w\- ]{2,40})[\"”']?", task or ""):
        gloss.append({"term": m.group(1).strip(), "preferred": m.group(2).strip(), "avoid": [], "src": "task"})
    # glossary conflicts
    seen = {}
    gconf = []
    for g in gloss:
        k = g["term"].lower()
        if k in seen and seen[k]["preferred"] != g["preferred"]:
            gconf.append("glossary conflict for '%s': '%s' (%s) vs '%s' (%s)" % (g["term"], seen[k]["preferred"], seen[k].get("src"), g["preferred"], g.get("src")))
        seen.setdefault(k, g)
    style = "\n".join(M.read_text_file(p)[:6000] for p in stys)
    tx = (task or "") + " " + style
    spelling = "us" if re.search(r"American|US English|U\.S\. English|美式|美国英语", tx, re.I) else "uk" if re.search(r"British|UK English|英式|英国英语", tx, re.I) else None
    reg = next((k for k, rx in REGISTERS.items() if re.search(rx, (task or "") + " " + style, re.I)), None)
    segs, n = [], 0
    for di, ms in enumerate(docs):
        blocks = M.mark_sections(ms["blocks"])
        for b in blocks:
            b["doc"] = di
            if b["kind"] not in ("para", "caption", "heading", "ref"):
                continue
            if b["kind"] == "ref":
                continue
            mk = M.find_markers(b["text"]) if b["kind"] != "heading" else []
            spans = M.split_sentences(b["text"], mk) if b["kind"] != "heading" else [(0, len(b["text"]))]
            for k, (s0, e0) in enumerate(spans, 1):
                t = b["text"][s0:e0]
                if not t.strip():
                    continue
                n += 1
                sid = "%s%s#s%d" % ("D%d." % di if len(docs) > 1 else "", b["id"], k)
                segs.append({"id": sid, "doc": di, "block": b["id"], "span": [s0, e0], "kind": b["kind"], "section": b.get("section_title"),
                             "text": t, "hints": R.hints(t, spelling)})
    sents = [(s["id"], s["text"]) for s in segs]
    variants = [v for v in R.term_variants(sents) if not all(
        (f[:1].isupper() and f.lower() in [x.lower() for x in v["forms"] if x != f] and R.sentence_initial(f, sents)) for f in v["forms"] if f[:1].isupper())]
    abbr = R.abbreviations(sents)
    abbr_issues = []
    order = {s["id"]: i for i, s in enumerate(segs)}
    for ab, d in abbr.items():
        if len(d["defined_at"]) > 1:
            abbr_issues.append("%s defined %d times (%s) - define once at first use" % (ab, len(d["defined_at"]), ", ".join(d["defined_at"][:4])))
        if d["first_use"] and d["defined_at"] and order.get(d["first_use"], 0) < order.get(d["defined_at"][0], 0):
            abbr_issues.append("%s used at %s before its definition at %s" % (ab, d["first_use"], d["defined_at"][0]))
        if d["uses"] <= 1:
            abbr_issues.append("%s defined but never used again - consider spelling it out" % ab)
    # undefined acronyms used repeatedly
    acr = Counter(m.group(0) for _sid, t in sents for m in re.finditer(r"\b[A-Z]{2,6}s?\b", t))
    known = set(abbr) | {"DNA", "RNA", "PCR", "USA", "UK", "EU", "GPU", "CPU", "AI", "ID", "IEEE", "ACM", "URL", "PDF", "API", "II", "III", "IV", "OK", "SI", "XML", "JSON"}
    undefined = [x for x, c in acr.items() if c >= 2 and x not in known and x.rstrip("s") not in known]
    st = {"case_path": case_path, "input": a.input, "task": task, "register": reg, "spelling": spelling, "style": style[:4000], "problems": problems,
          "docs": [{"path": d["path"], "format": d["format"], "sha256_16": sha(d["path"]), "blocks": d["blocks"]} for d in docs],
          "segments": segs, "glossary": gloss, "glossary_conflicts": gconf, "variants": variants, "abbreviations": abbr,
          "abbr_issues": abbr_issues, "undefined_acronyms": undefined, "lang": "zh" if sum(len(R.CJK.findall(s["text"])) for s in segs) > 0.3 * max(1, sum(len(s["text"]) for s in segs)) else "en"}
    jdump(st, os.path.join(wd(), "state.json"))
    # print
    print("CASE: %s" % (C.case_id(case, case_path) if case_path else "?"))
    print("TASK (from case.json, in full; /input/task.md is the general topic statement):\n" + ((task or "")[:4000]))
    print("OUTPUT CONTRACT:\n" + "\n".join(C.contract_summary(C.find_contract(case)[0] if case else None)))
    for p in problems:
        print(p)
    for d in docs:
        print("TEXT %s [%s] %d blocks" % (os.path.relpath(d["path"], a.input) if d["path"].startswith(a.input) else d["path"], d["format"], len(d["blocks"])))
    print("SPELLING target: %s" % ({"us": "American", "uk": "British"}.get(spelling) or "not stated (mixed variants are reported)"))
    print("SENTENCES: %d (%s) | register: %s | glossary: %d entries%s | style rules: %s" % (
        len(segs), st["lang"], reg or "not stated", len(gloss), (" from " + ", ".join(os.path.basename(x) for x in gls)) if gls else "",
        ", ".join(os.path.basename(x) for x in stys) or "none"))
    for c in gconf:
        print("  GLOSSARY CONFLICT " + c)
    hc = Counter(h["type"] for s in segs for h in s["hints"])
    print("HINTS (possible errors, verify each): %s" % (dict(hc) or "none"))
    for v in variants[:15]:
        print("  TERM VARIANTS %s" % ", ".join("%s x%d" % kv for kv in v["forms"].items()))
    for g in gloss[:20]:
        hits = [s["id"] for s in segs if any(re.search(r"(?<![\w-])%s(?:s|es)?(?![\w-])" % re.escape(x), s["text"], re.I) for x in g["avoid"])]
        if hits:
            print("  GLOSSARY avoid-form of '%s' -> '%s' at %s" % (g["term"], g["preferred"], ", ".join(hits[:8])))
    for x in abbr_issues[:10]:
        print("  ABBREVIATION " + x)
    if undefined:
        print("  UNDEFINED ACRONYMS used repeatedly: %s" % ", ".join(undefined[:12]))
    print("\nNEXT: polish.py read (sentences with ids + hints), then write %s/edits-1.md (only changed sentences) and run polish.py build" % wd())
    _c, fields = C.find_contract(case) if case else (None, [])
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", "partial"), ("status_reason", "draft from polish.py load")])
    for f in fields:
        res.setdefault(f, None)
    res["uncertainties"] = problems + gconf
    jdump(res, os.path.join(OUT, "result.json"))
    return 0


def cmd_read(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run polish.py load first")
        return 1
    if a.terms:
        for g in st["glossary"]:
            print("GLOSSARY %s -> %s%s" % (g["term"], g["preferred"], ("  (avoid: %s)" % ", ".join(g["avoid"])) if g["avoid"] else ""))
        for v in st["variants"]:
            print("VARIANTS %s" % ", ".join("%s x%d" % kv for kv in v["forms"].items()))
        for ab, d in st["abbreviations"].items():
            print("ABBR %s = %s (defined %s, first use %s, %d uses)" % (ab, d["expansion"][0], ",".join(d["defined_at"]), d["first_use"], d["uses"]))
        for x in st["abbr_issues"]:
            print("ABBR ISSUE " + x)
        return 0
    segs = st["segments"]
    if a.block:
        want = set(a.block.split(","))
        segs = [s for s in segs if s["block"] in want or s["id"] in want]
    if a.hints:
        segs = [s for s in segs if s["hints"]]
    parts, cur, size = [[]], None, 0
    for s in segs:
        line = ""
        if s["block"] != cur:
            line += "\n%s%s [%s]\n" % (s["block"], " (heading)" if s["kind"] == "heading" else "", s.get("section") or "")
            cur = s["block"]
        h = "; ".join("%s: '%s' (%s)" % (x["type"], x["match"][:30], x["why"]) for x in s["hints"][:4])
        line += "  {%s} %s%s" % (s["id"], s["text"].strip(), ("\n      <hint %s>" % h) if h else "")
        if size + len(line) > a.part_chars and parts[-1]:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line)
    p = max(1, min(a.part, len(parts)))
    print("== part %d/%d | register: %s | write only the sentences you change ==" % (p, len(parts), st.get("register") or "not stated"))
    print("\n".join(parts[p - 1]))
    if p < len(parts):
        print("\n-- next: polish.py read --part %d" % (p + 1))
    return 0


EDIT_HEAD = re.compile(r"^###\s+(\S+)\s*$", re.M)


def parse_edits(paths):
    edits, errs = OrderedDict(), []
    for p in paths:
        txt = open(p, encoding="utf-8").read()
        if p.endswith(".json") or p.endswith(".jsonl"):
            items = []
            try:
                d = json.loads(txt)
                items = d.get("edits") if isinstance(d, dict) else d
            except Exception:
                items = [json.loads(x) for x in txt.splitlines() if x.strip().startswith("{")]
            for it in items or []:
                sid = it.get("id") or it.get("sentence")
                edits[sid] = {"revised": it.get("revised") or it.get("text") or "", "types": as_types(it.get("type") or it.get("types")),
                              "reason": it.get("reason") or it.get("why") or "", "file": os.path.basename(p)}
            continue
        heads = list(EDIT_HEAD.finditer(txt))
        if not heads:
            errs.append("CHECK %s: no '### <sentence id>' headings found" % os.path.basename(p))
        for i, m in enumerate(heads):
            body = txt[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(txt)].strip("\n")
            meta = re.search(r"^>\s*(.*)$", body, re.M)
            revised = body[:meta.start()].strip() if meta else body.strip()
            info = meta.group(1) if meta else ""
            tm = re.search(r"(?:type|类型)\s*[:：]\s*([^;；]+)", info, re.I)
            rm = re.search(r"(?:reason|理由|原因)\s*[:：]\s*(.+)$", info, re.I)
            edits[m.group(1)] = {"revised": revised, "types": as_types(tm.group(1) if tm else ""), "reason": (rm.group(1).strip() if rm else ""),
                                 "file": os.path.basename(p)}
    return edits, errs


def as_types(v):
    if not v:
        return []
    items = v if isinstance(v, list) else re.split(r"[,，/、+ ]+", str(v))
    out = []
    for x in items:
        x = x.strip().lower().replace(" ", "_")
        if not x:
            continue
        x = TYPE_ZH.get(x, x)
        out.append(x)
    return out


def cmd_build(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run polish.py load first")
        return 1
    case_path = st.get("case_path")
    case = C.load_case(case_path)[0] if case_path else {}
    plan = jload(os.path.join(wd(), "plan.json"), {}) or {}
    paths = sorted(glob.glob(os.path.join(wd(), "edits*.md")) + glob.glob(os.path.join(wd(), "edits*.json")) + glob.glob(os.path.join(wd(), "edits*.jsonl")))
    edits, errs = parse_edits(paths)
    checks, reviews, fixed = list(errs), [], []
    segs = st["segments"]
    byid = {s["id"]: s for s in segs}
    # merged ids 'P3#s2+s3'
    for sid in list(edits):
        if "+" in sid:
            base, more = sid.split("+", 1)
            parts = [base] + ["%s#%s" % (base.split("#")[0], x if x.startswith("s") else "s" + x) for x in more.split("+")]
            if all(p in byid for p in parts):
                e = edits.pop(sid)
                edits[parts[0]] = dict(e, merged=parts[1:])
                for p in parts[1:]:
                    edits[p] = {"revised": "", "types": e["types"], "reason": "merged into %s" % parts[0], "file": e["file"], "merged_into": parts[0]}
            else:
                checks.append("CHECK merged id %s: unknown sentence(s)" % sid)
    unknown = [x for x in edits if x not in byid]
    for x in unknown:
        checks.append("CHECK unknown sentence id %s (use the ids shown by polish.py read)" % x)
    gloss = st["glossary"]
    rows = []
    for s in segs:
        e = edits.get(s["id"])
        if not e:
            continue
        orig = s["text"].strip()
        rev = e["revised"].strip()
        if e.get("merged"):
            orig = " ".join([orig] + [byid[p]["text"].strip() for p in e["merged"]])
        if e.get("merged_into"):
            continue
        ck, rv = R.invariants(orig, rev) if rev else (["empty revision (to delete a sentence write type: structure and explain)"], [])
        if not e["types"]:
            rv.append("no modification type")
        bad_types = [t for t in e["types"] if t not in TYPES]
        if bad_types:
            rv.append("unknown type(s) %s (use %s)" % (", ".join(bad_types), ", ".join(TYPES)))
        if not e["reason"]:
            rv.append("no reason given")
        ratio = R.edit_ratio(orig, rev)
        if ratio > (0.75 if "structure" in e["types"] or "chinglish" in e["types"] or "translation" in e["types"] else 0.55):
            rv.append("heavy rewrite (%.0f%% changed) - keep minimal edits unless the structure is broken" % (ratio * 100))
        if rev == orig:
            rv.append("revision identical to the original - drop it")
        for g in gloss:
            for av in g["avoid"]:
                if re.search(r"(?<![\w-])%s(?:s|es)?(?![\w-])" % re.escape(av), rev, re.I):
                    ck.append("glossary: '%s' must be '%s'" % (av, g["preferred"]))
        left = [h for h in R.hints(rev, st.get("spelling")) if h["type"] in ("grammar", "register", "chinglish", "punctuation", "spelling")]
        for h in left[:3]:
            rv.append("still flagged after edit: %s '%s' (%s)" % (h["type"], h["match"][:30], h["why"]))
        for c in ck:
            checks.append("CHECK %s: %s" % (s["id"], c))
        for r in rv:
            reviews.append("REVIEW %s: %s" % (s["id"], r))
        rows.append(OrderedDict([("id", s["id"]), ("section", s.get("section")), ("original", orig), ("revised", rev), ("diff", R.word_diff(orig, rev)),
                                 ("types", e["types"]), ("reason", e["reason"]), ("edit_ratio", ratio), ("checks", ck), ("reviews", rv),
                                 ("merged", e.get("merged"))]))
    # hints left untouched
    untouched = [s for s in segs if s["id"] not in edits and [h for h in s["hints"] if h["type"] in ("grammar", "chinglish", "register", "punctuation", "spelling")]]
    keep = set(plan.get("keep") or [])
    for s in untouched:
        if s["id"] in keep:
            continue
        hs = [h for h in s["hints"] if h["type"] in ("grammar", "chinglish", "register", "punctuation", "spelling")]
        reviews.append("REVIEW %s unchanged but flagged: %s -- edit it or list it in plan.json 'keep'" % (s["id"], "; ".join("%s '%s'" % (h["type"], h["match"][:25]) for h in hs[:2])))
    # final text per block
    final = {}
    for s in segs:
        e = edits.get(s["id"])
        final[s["id"]] = (e["revised"].strip() if e else s["text"]) if not (e and e.get("merged_into")) else ""
    # whole-text sweep: glossary + variants on the revised text
    sweep = []
    for g in gloss:
        for av in g["avoid"]:
            hits = [sid for sid, t in final.items() if re.search(r"(?<![\w-])%s(?:s|es)?(?![\w-])" % re.escape(av), t, re.I)]
            if hits:
                sweep.append({"term": g["term"], "preferred": g["preferred"], "found": av, "at": hits})
                checks.append("CHECK glossary sweep: '%s' still used at %s (preferred '%s')" % (av, ", ".join(hits[:8]), g["preferred"]))
    fsents = [(sid, t) for sid, t in final.items() if t]
    vars_after = [v for v in R.term_variants(fsents) if not all(
        (f[:1].isupper() and f.lower() in [x.lower() for x in v["forms"] if x != f] and R.sentence_initial(f, fsents)) for f in v["forms"] if f[:1].isupper())]
    accepted = {k.lower() for k in (plan.get("variants_ok") or [])}
    for v in vars_after:
        if v["key"] in accepted or any(f.lower() in accepted for f in v["forms"]):
            continue
        reviews.append("REVIEW term variants still mixed: %s -- unify (glossary) or list the key in plan.json 'variants_ok'" % ", ".join("%s x%d" % kv for kv in v["forms"].items()))
        sweep.append({"variants": v["forms"]})
    abbr_after = R.abbreviations(fsents)
    order = {sid: i for i, (sid, _t) in enumerate(fsents)}
    for ab, d in abbr_after.items():
        if len(d["defined_at"]) > 1:
            reviews.append("REVIEW abbreviation %s defined %d times (%s)" % (ab, len(d["defined_at"]), ", ".join(d["defined_at"][:4])))
        if d["first_use"] and d["defined_at"] and order.get(d["first_use"], 0) < order.get(d["defined_at"][0], 0):
            reviews.append("REVIEW abbreviation %s used at %s before its definition" % (ab, d["first_use"]))
    # write outputs
    os.makedirs(OUT, exist_ok=True)
    out_files = {}
    for di, d in enumerate(st["docs"]):
        out_files.update(write_doc(st, di, d, segs, edits, final, plan))
    with open(os.path.join(OUT, "changes.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "section", "original", "revised", "types", "reason", "edit_ratio", "checks", "reviews"])
        for r in rows:
            w.writerow([r["id"], r["section"], r["original"], r["revised"], "; ".join(r["types"]), r["reason"], r["edit_ratio"], " | ".join(r["checks"]), " | ".join(r["reviews"])])
    with open(os.path.join(OUT, "changes.jsonl"), "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    zh = st.get("lang") == "zh"
    with open(os.path.join(OUT, "changes.md"), "w", encoding="utf-8") as fh:
        fh.write("# %s\n\n| # | %s | %s | %s | %s |\n|-|-|-|-|-|\n" % ("修改清单" if zh else "Change list", "原文" if zh else "Original", "改文" if zh else "Revised",
                                                                    "类型" if zh else "Type", "理由" if zh else "Reason"))
        for i, r in enumerate(rows, 1):
            cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ")  # noqa: E731
            fh.write("| %d %s | %s | %s | %s | %s |\n" % (i, r["id"], cell(r["original"]), cell(r["revised"]), ", ".join(r["types"]), cell(r["reason"])))
    with open(os.path.join(OUT, "comparison.md"), "w", encoding="utf-8") as fh:
        fh.write("# %s\n\n" % ("原文—改文对照" if zh else "Original vs revised (all sentences)"))
        for s in segs:
            t = final[s["id"]]
            e = edits.get(s["id"])
            fh.write("- **%s** %s\n" % (s["id"], s["text"].strip()))
            if e:
                fh.write("  - → %s  _(%s)_\n" % (t or "(merged)", ", ".join(e["types"])))
    gl_rows = [OrderedDict([("term", g["term"]), ("preferred", g["preferred"]), ("avoid", g["avoid"]), ("source", g.get("src")),
                            ("uses_after", sum(len(re.findall(r"(?<![\w-])%s(?![\w-])" % re.escape(g["preferred"]), t, re.I)) for t in final.values()))]) for g in gloss]
    for v in st["variants"]:
        gl_rows.append(OrderedDict([("term", v["key"]), ("preferred", (plan.get("preferred") or {}).get(v["key"]) or v["preferred"]), ("avoid", [f for f in v["forms"] if f != v["preferred"]]),
                                    ("source", "auto: variants in the original %s" % v["forms"]), ("uses_after", None)]))
    for ab, d in abbr_after.items():
        gl_rows.append(OrderedDict([("term", ab), ("preferred", "%s (%s) at first use, %s afterwards" % (d["expansion"][0], ab, ab)), ("avoid", []),
                                    ("source", "abbreviation defined at %s" % ",".join(d["defined_at"])), ("uses_after", d["uses"])]))
    with open(os.path.join(OUT, "glossary.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["term", "preferred", "avoid", "source", "uses_after"])
        for g in gl_rows:
            w.writerow([g["term"], g["preferred"], "; ".join(g["avoid"]), g["source"], g["uses_after"]])
    tcount = Counter(t for r in rows for t in r["types"])
    quality = OrderedDict([("sentences", len(segs)), ("edited", len(rows)), ("edit_types", tcount), ("mean_edit_ratio", round(sum(r["edit_ratio"] for r in rows) / max(1, len(rows)), 3)),
                           ("checks", checks), ("reviews", reviews), ("glossary_sweep", sweep), ("abbreviations", abbr_after), ("register", st.get("register"))])
    jdump(quality, os.path.join(OUT, "quality.json"))
    status, reason = write_result(st, case, case_path, plan, rows, gl_rows, quality, out_files, checks, final)
    print("edit files: %s | edited %d/%d sentences | types %s | mean change %.0f%%" % (", ".join(os.path.basename(p) for p in paths) or "-", len(rows), len(segs),
                                                                                    dict(tcount), quality["mean_edit_ratio"] * 100))
    for x in checks:
        print(x)
    for x in reviews[:30]:
        print(x)
    if len(reviews) > 30:
        print("... %d more REVIEW lines in quality.json" % (len(reviews) - 30))
    print("outputs: %s, changes.md/.csv/.jsonl, comparison.md, glossary.csv, quality.json" % ", ".join(os.path.relpath(v, OUT) for v in out_files.values()))
    print("result.json -> %s | status=%s (%s)" % (os.path.join(OUT, "result.json"), status, reason))
    return 0


def write_doc(st, di, d, segs, edits, final, plan):
    files = {}
    path = d["path"]
    base, ext = os.path.splitext(os.path.basename(path))
    name = plan.get("output_name") or ("%s_polished" % base)
    out = os.path.join(OUT, name + ext)
    bsegs = {}
    for s in segs:
        if s["doc"] == di:
            bsegs.setdefault(s["block"], []).append(s)
    blocks = {b["id"]: b for b in d["blocks"]}
    newtext = {}
    for bid, ss in bsegs.items():
        if not any(s["id"] in edits for s in ss):
            continue
        t = blocks[bid]["text"]
        for s in sorted(ss, key=lambda s: -s["span"][0]):
            if s["id"] in edits:
                a0, e0 = s["span"]
                rep = final[s["id"]]
                # keep the sentence's leading/trailing whitespace
                orig = t[a0:e0]
                lead = orig[:len(orig) - len(orig.lstrip())]
                trail = orig[len(orig.rstrip()):]
                if not rep:
                    lead = ""
                t = t[:a0] + lead + rep + trail + t[e0:]
        newtext[bid] = re.sub(r"  +", " ", t)
    fmt = d["format"]
    if fmt == "docx":
        doc = M.Docx(path)
        for bid, t in newtext.items():
            pidx = blocks[bid].get("pidx")
            if pidx is None:
                continue
            try:
                M.apply_diff_docx(doc, pidx, blocks[bid]["text"], t)
            except Exception:
                doc.set_para_text(pidx, t)
        doc.save(out)
        files["polished_%d" % di] = out
        exe = shutil.which("soffice") or shutil.which("libreoffice")
        if exe:
            try:
                subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", OUT, out], capture_output=True, timeout=120)
                pdf = os.path.join(OUT, name + ".pdf")
                if os.path.exists(pdf):
                    files["preview_pdf_%d" % di] = pdf
            except Exception:
                pass
    else:
        src = M.read_text_file(path)
        edl = sorted(((blocks[b]["span"][0], blocks[b]["span"][1], t) for b, t in newtext.items()), key=lambda x: -x[0])
        for a0, e0, t in edl:
            src = src[:a0] + t + src[e0:]
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(src)
        files["polished_%d" % di] = out
        if fmt == "tex" and (shutil.which("xelatex") or shutil.which("pdflatex")) and "\\documentclass" in src:
            eng = shutil.which("xelatex") if R.CJK.search(src) else (shutil.which("pdflatex") or shutil.which("xelatex"))
            tmp = os.path.join(wd(), "latex")
            os.makedirs(tmp, exist_ok=True)
            shutil.copyfile(out, os.path.join(tmp, os.path.basename(out)))
            try:
                for _ in range(2):
                    subprocess.run([eng, "-interaction=nonstopmode", os.path.basename(out)], cwd=tmp, capture_output=True, timeout=120)
                pdf = os.path.join(tmp, name + ".pdf")
                if os.path.exists(pdf):
                    shutil.copyfile(pdf, os.path.join(OUT, name + ".pdf"))
                    files["preview_pdf_%d" % di] = os.path.join(OUT, name + ".pdf")
            except Exception:
                pass
    return files


FIELD_MAP = [
    (r"polish|revised|edit|tex|improved|final|润色|修改后|改后|成稿|全文|正文|text|manuscript|document|稿件|output|产物|artifact", "text"),
    (r"change|modif|revision|修改|改动|清单|记录|diff|log", "changes"),
    (r"glossar|term|术语|词表|vocab|abbrev|缩写", "glossary"),
    (r"compar|bilingual|parallel|对照|双语", "comparison"),
    (r"check|verif|quality|issue|核对|检查|质量|一致", "quality"),
    (r"manual|confirm|human|确认|人工|待定", "manual"),
    (r"uncertain|不确定|limit|risk|gap|局限", "uncertainties"),
    (r"source|provenance|来源|original|原文", "sources"),
    (r"summary|stat|统计|概要|overview", "summary"),
]


def field_key(f):
    return C.best_key(f, FIELD_MAP, broad=(FIELD_MAP[0][1],))


def write_result(st, case, case_path, plan, rows, gl_rows, q, out_files, checks, final):
    contract, fields = C.find_contract(case) if case else (None, [])
    specs = C.contract_specs(contract) if contract else {}
    user = dict(plan.get("fields") or {})
    rel = lambda p: os.path.relpath(p, OUT) if p else None  # noqa: E731
    full = []
    for s in st["segments"]:
        t = final.get(s["id"])
        if t:
            full.append(t)
    manual = [r for r in q["reviews"]] + list(plan.get("manual_confirmation") or [])
    uncert = ["open check: " + c for c in checks] + st["problems"] + st["glossary_conflicts"] + list(plan.get("uncertainties") or [])
    if not st.get("register"):
        uncert.append("target register/genre not stated - polished for a journal article")
    uncert += ["left for the author: " + r.replace("REVIEW ", "", 1) for r in q["reviews"]]
    if not uncert:
        uncert.append("no open issue found by the automatic checks (numbers, units, citations, references, negations, hedges, quantifiers, "
                      "causal wording, glossary); word-choice preferences remain the author's decision")
    vals = {"text": OrderedDict([("files", {k: rel(v) for k, v in out_files.items()}), ("text", "\n".join(full)[:200000])]),
            "changes": [OrderedDict((k, r[k]) for k in ("id", "original", "revised", "types", "reason", "edit_ratio", "checks", "reviews")) for r in rows],
            "glossary": gl_rows, "comparison": "comparison.md", "quality": OrderedDict((k, q[k]) for k in ("sentences", "edited", "edit_types", "mean_edit_ratio", "checks", "glossary_sweep")),
            "manual": manual, "uncertainties": uncert,
            "sources": [OrderedDict([("file", os.path.relpath(d["path"], st["input"]) if d["path"].startswith(st["input"]) else os.path.basename(d["path"])),
                                     ("format", d["format"]), ("sha256_16", d["sha256_16"])]) for d in st["docs"]],
            "summary": OrderedDict([("sentences", q["sentences"]), ("edited", q["edited"]), ("edit_types", q["edit_types"]), ("register", q["register"])])}
    status = plan.get("status")
    auto = "success" if not checks else "partial"
    if status not in ("success", "partial", "cannot_determine", "failed", "refused") or (status == "success" and checks):
        status = auto
    reason = plan.get("status_reason") or ("%d of %d sentences edited, every edit with type and reason; numbers, citations, hedges and negations checked" % (q["edited"], q["sentences"])
                                          if status == "success" else "%d open check(s)" % len(checks))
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

    extra = OrderedDict([("all_outputs", C.list_outputs(OUT)), ("limits", _limits), ("outputs", {k: rel(v) for k, v in out_files.items()}), ("summary", vals["summary"]), ("sources", vals["sources"]),
                         ("manual_confirmation", manual), ("uncertainties", uncert), ("change_records", vals["changes"])])
    if C.strict_schema(contract) if contract else False:
        jdump(extra, os.path.join(OUT, "result_details.json"))
    else:
        for k, v in extra.items():
            res.setdefault(k, v)
    jdump(res, os.path.join(OUT, "result.json"))
    for fn in C.contract_files(contract) if contract else []:
        ext = os.path.splitext(fn)[1].lower()
        src = None
        if re.search(r"change|修改|清单|edit|log", fn, re.I):
            src = os.path.join(OUT, "changes" + (ext if ext in (".md", ".csv", ".jsonl") else ".md"))
        elif re.search(r"gloss|term|术语", fn, re.I):
            src = os.path.join(OUT, "glossary.csv")
        elif re.search(r"compar|对照|bilingual", fn, re.I):
            src = os.path.join(OUT, "comparison.md")
        else:
            src = next((v for k, v in out_files.items() if k.startswith("polished") and v.endswith(ext)), None)
        dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
        if src and os.path.exists(src) and os.path.abspath(src) != os.path.abspath(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            print("contract file: %s" % fn)
        elif not src:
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
    p.add_argument("--max-files", type=int, default=3)
    p = sub.add_parser("read")
    p.add_argument("--part", type=int, default=1)
    p.add_argument("--part-chars", type=int, default=9000)
    p.add_argument("--block", default=None)
    p.add_argument("--hints", action="store_true")
    p.add_argument("--terms", action="store_true")
    sub.add_parser("build")
    a = ap.parse_args(argv)
    WORK, OUT = a.work, a.out
    fn = {"load": cmd_load, "read": cmd_read, "build": cmd_build}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 1
    return fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
