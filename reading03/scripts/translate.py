#!/usr/bin/env python3
"""Segment-aligned, glossary-locked, verifiable translation of a parsed paper (run_case.py first).

  python3 translate.py init  [--direction auto|en-zh|zh-en] [--sections 2,3.1|sec-4] [--pages 3-5]
                             [--include-refs] [--include-front] [--batch-chars 7000] [--glossary FILE]
      Splits the parsed document into translation segments in reading order (paragraphs joined
      across columns/pages, headings, captions, table headers, footnotes; equations and the
      reference list are kept in the original), extracts glossary candidates, loads a glossary
      given by the case (case.json / task text / input file) and prints the plan.

  python3 translate.py next                -- print the next batch of untranslated segments
  python3 translate.py save FILE [FILE..]  -- check a batch you wrote and store it, then print the next batch
  python3 translate.py build [--no-finalize]
      Global checks (coverage, glossary, numbers, citations, negation/limits, untranslated text),
      writes /app/output/translation/{bilingual.md, translation.md, alignment.jsonl, glossary.csv,
      qa_checklist.md}, maps them onto the output_contract fields and runs finalize.py.
  python3 translate.py status              -- progress

Batch files (/app/work/tr/batch-01.md):
    ### p3-b12
    译文……
    ### table-2.caption
    表 2：……
    > note: 译法依据 / 不确定之处（可选，写在该段译文后）
JSON {"p3-b12": "译文", "p3-b13": {"t": "译文", "note": "..."}} is accepted too.
"""
from __future__ import annotations

import argparse
import csv
import glob
import io
import json
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pdfdoc import caseio as C  # noqa: E402

VERSION = "translate.py 1.0"
STATE = "/app/work/pdfdoc_state.json"
WORK = "/app/work"


def trdir():
    return os.path.join(WORK, "tr")


# ---------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------

CJK_RX = re.compile(r"[一-鿿]")
LAT_RX = re.compile(r"[A-Za-z]")


def cjk_ratio(t):
    c = len(CJK_RX.findall(t or ""))
    l = len(LAT_RX.findall(t or ""))
    return c / max(1, c + l)


def clip(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n].rstrip() + " …"


ABBR = r"(?:e\.g|i\.e|et al|etc|vs|cf|Fig|Figs|Eq|Eqs|Sec|Secs|Ref|Refs|Tab|No|approx|resp|ca|Dr|Prof|al|[A-Z])"


def sentences(text):
    text = re.sub(r"\s+", " ", text or "").strip()
    out = []
    for part in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[\"“])|(?<=[。！？])", text):
        part = part.strip()
        if not part:
            continue
        if out and re.search(r"\b%s\.$" % ABBR, out[-1]):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


NUM_RX = re.compile(r"(?<![A-Za-z\d.])[-−+±]?\d+(?:[,，]\d{3})*(?:\.\d+)?")
EN_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                       "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
EN_NUM.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
               "hundred": 100, "thousand": 1000, "dozen": 12, "twice": 2, "half": 0.5, "single": 1, "double": 2})
ZH_DIG = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def norm_num(s):
    s = s.replace("−", "-").replace("±", "").replace("+", "").replace("，", ",")
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s).lstrip("-")
    if re.match(r"^\d+\.\d+$", s):
        s = s.rstrip("0").rstrip(".")
    return s


def zh_numeral_values(t):
    """Values written with Chinese numerals: 三 / 十二 / 二十 / 一百 (small numbers only)."""
    out = set()
    for m in re.finditer(r"[零〇一二两三四五六七八九十百千]+", t):
        s = m.group(0)
        v, cur, ok = 0, 0, True
        for ch in s:
            if ch in ZH_DIG:
                cur = ZH_DIG[ch]
            elif ch == "十":
                v += (cur or 1) * 10
                cur = 0
            elif ch == "百":
                v += (cur or 1) * 100
                cur = 0
            elif ch == "千":
                v += (cur or 1) * 1000
                cur = 0
            else:
                ok = False
        if ok:
            out.add(str(v + cur))
    return out


def digit_numbers(t):
    t = (t or "").replace("−", "-")
    t = re.sub(r"(?<=\d)[   ](?=\d{3}\b)", "", t)
    return [norm_num(m.group(0)) for m in NUM_RX.finditer(t)]


def all_number_forms(t):
    """Digits + spelled English numbers + Chinese numerals (for 'is this value present')."""
    out = set(digit_numbers(t))
    for w in re.findall(r"[A-Za-z]+", t or ""):
        v = EN_NUM.get(w.lower())
        if v is not None:
            out.add(str(v) if not isinstance(v, float) else "0.5")
    out |= zh_numeral_values(t or "")
    return out


CITE_RX = re.compile(r"\[\s*\d+(?:\s*[,–\-—;]\s*\d+)*\s*\]")
AUTHOR_RX = re.compile(r"\b([A-Z][a-zA-Z\-']+)\s+et al\.?|\b([A-Z][a-z\-']+) (?:and|&) [A-Z][a-z\-']+(?=\s*(?:\[\d|\(\d{4}|,?\s\d{4}))")
LABEL_RX = re.compile(r"\b(Table|Tab\.|Figure|Fig\.|Figs\.|Equation|Eq\.|Eqs\.|Section|Sec\.|Appendix|Algorithm)\s*~?\(?([A-Z]?\d+(?:\.\d+)*[a-z]?)\)?")
LABEL_ZH = {"table": r"表\s*%s", "tab.": r"表\s*%s", "figure": r"图\s*%s", "fig.": r"图\s*%s", "figs.": r"图\s*%s",
            "equation": r"(式|公式|方程)\s*[(（]?\s*%s", "eq.": r"(式|公式|方程)\s*[(（]?\s*%s",
            "eqs.": r"(式|公式|方程)\s*[(（]?\s*%s", "section": r"(第\s*%s\s*节|%s\s*节|节\s*%s)",
            "sec.": r"(第\s*%s\s*节|%s\s*节|节\s*%s)", "appendix": r"附录\s*%s", "algorithm": r"算法\s*%s"}
# identifiers that must survive translation verbatim: tokens with letters+digits (P100, ResNet-152, LiFePO4,
# newstest2014), ALL-CAPS acronyms, CamelCase names
IDENT_RX = re.compile(r"(?<![\w\-])(?:[A-Za-z]+[\-]?\d[\w\-.]*|\d+[A-Za-z][\w\-]*|[A-Z]{2,}[A-Za-z0-9\-]*|[A-Z][a-z]+[A-Z][\w\-]*)(?![\w])")
UNIT_RX = re.compile(r"(?<![A-Za-z])(mS/cm|S/cm|mA\s?h\s?g-1|mAh/g|GPa|MPa|kPa|Pa|nm|μm|µm|mm|cm|km|mg|μg|kg|mL|μL|mM|μM|nM|"
                     r"mol/L|mol|kJ|kcal|eV|meV|keV|MeV|GeV|Hz|kHz|MHz|GHz|kW|mW|W|°C|K|ppm|wt%|vol%|FLOPs|Mpc|M⊙|GB|MB|TB)(?![A-Za-z])")
NEG_EN = re.compile(r"\b(not|no|never|none|neither|nor|without|cannot|can't|don't|doesn't|didn't|isn't|aren't|wasn't|"
                    r"weren't|won't|hardly|fail(?:s|ed)? to|unable|lack(?:s|ed|ing)?|absence|absent|unlike|nor)\b", re.I)
NEG_ZH_RAW = re.compile(r"[不未无没非否勿毋]|缺乏|缺少|难以|而非|并非|除了|免于")
NOT_NEG_ZH = re.compile(r"不同|不仅|不断|不论|不久|不少|不管|未来|非常|非线性|无线|无监督|无需|无论|无人机|无机|否则|没有之一")


class _NegZh:
    """Chinese negation markers, ignoring words that only contain a negation character (不同, 未来, 非常, 无监督 ...)."""
    def findall(self, t):
        return NEG_ZH_RAW.findall(NOT_NEG_ZH.sub("", t or ""))

    def search(self, t):
        return NEG_ZH_RAW.search(NOT_NEG_ZH.sub("", t or ""))


NEG_ZH = _NegZh()
CATS = {
    "modal": (re.compile(r"\b(may|might|could|possibly|perhaps|likely|unlikely|probably|presumably|potentially|"
                         r"suggest(?:s|ed)?|appear(?:s|ed)? to|seem(?:s|ed)? to)\b", re.I),
              re.compile(r"可能|或许|也许|大概|似乎|看来|有望|表明|提示|暗示|推测|估计|或可|潜在|未必"),
              re.compile(r"可能|或许|也许|大概|似乎|有望|推测|暗示|表明"),
              re.compile(r"\b(may|might|could|possibly|perhaps|likely|probably|suggest|appear|seem|potential)\w*", re.I)),
    "approx": (re.compile(r"\b(approximately|approx\.|about|around|roughly|nearly|almost|circa|~)\s*\d|\b(nearly|almost|roughly)\b", re.I),
               re.compile(r"约|大约|左右|近|几乎|接近|大致|上下|将近|差不多|~|≈"),
               re.compile(r"约|大约|左右|近|几乎|接近|大致|将近"),
               re.compile(r"\b(approximately|about|around|roughly|nearly|almost|~|≈)", re.I)),
    "bound": (re.compile(r"\b(at least|at most|up to|more than|less than|fewer than|greater than|lower than|higher than|"
                         r"no more than|no less than|over \d|under \d|exceed(?:s|ed|ing)?|below \d|above \d|within \d)\b|[<>≤≥]", re.I),
              re.compile(r"至少|至多|最多|多达|超过|多于|大于|高于|少于|小于|低于|不到|不足|不超过|不少于|以上|以下|以内|之内|[<>≤≥]"),
              re.compile(r"至少|至多|最多|多达|超过|多于|大于|高于|少于|小于|低于|不到|不超过|不少于|以上|以下|以内"),
              re.compile(r"\b(at least|at most|up to|more than|less than|fewer than|greater than|lower than|higher than|"
                         r"exceed|over|under|below|above|within)\b|[<>≤≥]", re.I)),
    "only": (re.compile(r"\b(only|solely|exclusively|merely)\b", re.I),
             re.compile(r"仅|只|唯|单|纯|完全|全部依赖|专门"),
             re.compile(r"仅|只有|只是|唯一|单纯|完全"),
             re.compile(r"\b(only|solely|exclusively|merely|entirely|purely)\b", re.I)),
}


def lang_of(text):
    return "zh" if cjk_ratio(text) > 0.3 else "en"


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def load_state(path):
    if not os.path.isfile(path):
        sys.exit("state file %s missing: run run_case.py first" % path)
    st = json.load(open(path, encoding="utf-8"))
    docs = [json.load(open(p, encoding="utf-8")) for p in st["docs"]]
    if not docs:
        sys.exit("no parsed document (run_case.py found no readable material)")
    return st, docs


def jload(p, default=None):
    if os.path.isfile(p):
        try:
            return json.load(open(p, encoding="utf-8"))
        except Exception:
            return default
    return default


def jdump(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(o, fh, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------
# segmentation
# ---------------------------------------------------------------------------

def sec_index(d):
    secs = OrderedDict((s["id"], s) for s in d.get("sections", []))
    return secs


def sec_label(s):
    return ("%s %s" % (s.get("number") or "", s.get("title") or "")).strip() if s else ""


def in_scope_sections(d, spec):
    if not spec:
        return None
    secs = sec_index(d)
    want = set()
    for w in [x.strip() for x in spec.split(",") if x.strip()]:
        sid = w if w in secs else next((s["id"] for s in secs.values() if (s.get("number") or "") == w or
                                        (s.get("title") or "").lower() == w.lower()), None)
        if not sid:
            sys.exit("no section %s (numbers/ids: %s)" % (w, ", ".join("%s=%s" % (k, s.get("number") or s["title"][:20])
                                                                     for k, s in list(secs.items())[:40])))
        stack = [sid]
        while stack:
            x = stack.pop()
            want.add(x)
            stack += [k for k, s in secs.items() if s.get("parent") == x]
    return want


def page_set(spec):
    if not spec:
        return None
    out = set()
    for part in str(spec).split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            out |= set(range(int(a), int(b) + 1))
        elif part.strip():
            out.add(int(part))
    return out


def rich_src(b):
    """Source text with sub/superscripts kept readable: 10<sup>4</sup> -> 10^4, d<sub>k</sub> -> d_k, a footnote mark after a word
    (functions<sup>2</sup>) -> functions[^2]. The plain text layer would give '104' / 'functions2'."""
    r = b.get("text_rich")
    if not r or "<su" not in r:
        return b.get("text", "")

    def fmt(x):
        return x if re.fullmatch(r"[\w.+\-−]+", x) else "{%s}" % x

    def sup(m):
        pre, x, nxt = m.group(1) or "", m.group(2).strip(), m.group(3) or ""
        mark = re.fullmatch(r"[\d,\s*†‡§]+", x)
        if mark and ((len(pre) >= 3 and pre.isalpha()) or (not pre and nxt[:1].isupper())):  # functions<sup>2</sup>, <sup>4</sup>To: a footnote mark
            return pre + "[^%s]" % re.sub(r"\s+", "", x) + (" " if nxt[:1].isalpha() else "")
        return pre + "^" + fmt(x)  # 10<sup>4</sup>, x<sup>2</sup>, cm<sup>2</sup>: a power
    t = re.sub(r"(\w{0,4})<sup>(.*?)</sup>(?=(.?))", sup, r)
    t = re.sub(r"<sub>(.*?)</sub>", lambda m: "_" + (m.group(1) if re.fullmatch(r"\w+", m.group(1)) else "{%s}" % m.group(1)), t)
    t = re.sub(r"</?(?:b|i|em|strong|span)[^>]*>", "", t)
    return t


def build_segments(d, fname, a):
    secs = sec_index(d)
    want_secs = in_scope_sections(d, a.sections)
    pages = page_set(a.pages)
    refs_sec = {k for k, s in secs.items() if re.search(r"^(references?|bibliography)$|参考文献", (s.get("title") or "").strip(), re.I)}
    segs = []
    chain_head = {}
    by_id = {b["id"]: b for b in d["blocks"]}
    for b in d["blocks"]:
        if b.get("continues") and b["continues"] in by_id:
            head = b["continues"]
            while by_id[head].get("continues") in by_id:
                head = by_id[head]["continues"]
            chain_head[b["id"]] = head
    seg_of_block = {}
    kept = []
    tables = {t.get("block"): t for t in d.get("tables", []) if t.get("block")}
    figures = {f.get("block"): f for f in d.get("figures", []) if f.get("block")}
    done_objs = set()

    def scope_ok(b, sid=None):
        sid = sid if sid is not None else b.get("section")
        if pages and b.get("page") not in pages:
            return False
        if want_secs is not None and sid not in want_secs and not (b["type"] == "title" and a.include_title):
            return False
        return True

    def add(sid, kind, text, blocks, page, bbox, section, extra=None):
        s = OrderedDict([("id", sid), ("file", fname), ("kind", kind), ("section", section),
                         ("section_title", sec_label(secs.get(section))), ("page", page), ("bbox", bbox),
                         ("blocks", blocks), ("src", re.sub(r"[ \t]+", " ", text).strip())])
        if extra:
            s.update(extra)
        segs.append(s)
        for x in blocks:
            seg_of_block[x] = sid

    for b in d["blocks"]:
        t = b["type"]
        if b["id"] in chain_head:
            head = chain_head[b["id"]]
            sid = seg_of_block.get(head)
            if sid:
                seg = next(s for s in segs if s["id"] == sid)
                seg["src"] = (seg["src"] + " " + rich_src(b)).strip()
                seg["blocks"].append(b["id"])
                seg.setdefault("pages", [seg["page"]])
                if b["page"] not in seg["pages"]:
                    seg["pages"].append(b["page"])
            continue
        if t == "empty" or not b.get("text", "").strip() and t not in ("table", "figure"):
            continue
        in_refs = b.get("section") in refs_sec
        if t in ("table", "figure"):
            o = tables.get(b["id"]) if t == "table" else figures.get(b["id"])
            if not o or o["id"] in done_objs or not scope_ok(b):
                continue
            done_objs.add(o["id"])
            cap = (o.get("caption") or {}).get("text", "")
            if cap:
                add(o["id"] + ".caption", "caption", cap, [b["id"]], o["page"], (o.get("caption") or {}).get("bbox") or o["bbox"],
                    b.get("section"), {"object": o["id"]})
            if t == "table":
                hdr = [str(x or "") for x in (o.get("header") or [])] or \
                      [c.get("text", "") for r in o.get("grid", []) if r.get("header") for c in r.get("cells", []) if c.get("text")]
                textual = [h for h in hdr if re.search(r"[A-Za-z一-鿿]{2,}", h)]
                if textual:
                    add(o["id"] + ".header", "table_header", " | ".join(h.replace("|", "/") for h in hdr), [b["id"]], o["page"], o["bbox"],
                        b.get("section"), {"object": o["id"], "cells": len(hdr)})
                # textual body cells (row labels, method names, units): translated once each; numbers and formulas stay as they are
                body = (o.get("matrix") or [])[int(o.get("header_rows") or (1 if hdr else 0)):]
                tcells = []
                for row in body:
                    for c in row:
                        c = str(c or "").strip()
                        if re.search(r"[a-z一-鿿]{2,}", c) and re.search(r"[A-Za-z一-鿿]{3,}", c) and not re.fullmatch(r"[A-Z]?\(.*\)", c) and c not in tcells:
                            tcells.append(c.replace("|", "/"))
                if tcells:
                    add(o["id"] + ".body", "table_body", " | ".join(tcells), [b["id"]], o["page"], o["bbox"],
                        b.get("section"), {"object": o["id"], "cells": len(tcells)})
            continue
        if not scope_ok(b):
            continue
        if t == "reference" or (in_refs and t != "heading"):
            if a.include_refs:
                add(b["id"], "reference", b["text"], [b["id"]], b["page"], b["bbox"], b.get("section"))
            else:
                kept.append({"id": b["id"], "kind": "reference", "page": b["page"], "why": "reference list kept in the original"})
            continue
        if t == "equation":
            kept.append({"id": b["id"], "kind": "equation", "page": b["page"], "text": b["text"],
                         "why": "display equation kept verbatim (symbols are not translated)"})
            continue
        if t == "front_matter" and not a.include_front:
            kept.append({"id": b["id"], "kind": "front_matter", "page": b["page"], "text": b["text"][:200],
                         "why": "author names / affiliations / e-mail kept in the original"})
            continue
        kind = {"title": "title", "heading": "heading", "abstract": "abstract", "footnote": "footnote",
                "list_item": "list_item", "front_matter": "front_matter"}.get(t, "paragraph")
        text = rich_src(b) if kind in ("paragraph", "abstract", "footnote", "list_item") else b.get("text", "")
        if kind == "heading" and b.get("number") and not text.startswith(str(b.get("number"))):
            text = "%s %s" % (b["number"], text)
        add(b["id"], kind, text, [b["id"]], b["page"], b["bbox"], b.get("section"))
    # figures/tables whose block lies outside the block list (captions only)
    for coll, kind in (("tables", "table"), ("figures", "figure")):
        for o in d.get(coll, []):
            if o["id"] in done_objs:
                continue
            if pages and o.get("page") not in pages:
                continue
            cap = (o.get("caption") or {}).get("text", "")
            if cap and (want_secs is None or by_id.get(o.get("block"), {}).get("section") in want_secs):
                add(o["id"] + ".caption", "caption", cap, [o.get("block") or o["id"]], o["page"], o["bbox"],
                    by_id.get(o.get("block"), {}).get("section"), {"object": o["id"]})
    for s in segs:
        s["chars"] = len(s["src"])
    return segs, kept


# ---------------------------------------------------------------------------
# glossary
# ---------------------------------------------------------------------------

STOP = set("the a an of and or for to in on with by from as at is are was were be been this that these those it its "
           "we our their which using used use based than then also can into over under between each both all such "
           "not no more most other new two one first second results result paper section table figure fig".split())


GLUE = set("you your they them there here what when where while how why who whom whose very much many some any "
           "consists consist running run runs need needs make makes made show shows shown give gives given allow allows "
           "different same several various several respectively previous following".split())


def glossary_candidates(segs, src_lang, limit=60):
    text = "\n".join(s["src"] for s in segs if s["kind"] != "reference")
    cands = OrderedDict()
    if src_lang == "en":
        for m in re.finditer(r"((?:[A-Za-z][\w\-]*\s+){0,6}[A-Za-z][\w\-]*)\s*\(([A-Z][A-Za-z0-9\-]{1,10}?s?)\)", text):
            ab = m.group(2)
            letters = [c for c in ab if c.isalpha()]
            words = re.findall(r"[A-Za-z][\w\-]*", m.group(1))
            for k in range(1, len(words) + 1):
                tail = words[-k:]
                if tail[0][0].lower() == letters[0].lower() and len(tail) >= max(1, len(letters) - 2):
                    lf = " ".join(tail)
                    cands.setdefault(lf.lower(), {"term": lf, "abbr": ab, "why": "defined acronym"})
                    break
        words = re.findall(r"[A-Za-z][A-Za-z\-]+", text)
        lw = [w.lower() for w in words]
        grams = Counter()
        for n in (2, 3):
            for i in range(len(lw) - n + 1):
                g = lw[i:i + n]
                if any(x in STOP or x in GLUE for x in g) or any(len(x) < 3 for x in g):
                    continue
                grams[" ".join(g)] += 1
        heads = " ".join(s["src"].lower() for s in segs if s["kind"] in ("title", "heading", "caption"))
        for g, c in grams.most_common(400):
            if c < 3 and not (c >= 2 and g in heads):
                continue
            if any(g in k or k in g for k in cands):
                continue
            cands[g] = {"term": g, "why": "%d occurrences%s" % (c, ", in a heading/caption" if g in heads else "")}
            if len(cands) >= limit:
                break
        for m in re.finditer(r"\b[A-Z]{2,}[A-Za-z0-9\-]*\b", text):
            if m.group(0).endswith("s") and m.group(0)[:-1].isupper() and m.group(0)[:-1].lower() in cands:
                continue
            k = re.sub(r"(?<=[A-Z])s$", "", m.group(0)).lower()
            if not any(v.get("abbr") == m.group(0) for v in cands.values()):
                cands.setdefault(k, {"term": m.group(0), "why": "acronym / name (keep or define)"})
    else:
        for m in re.finditer(r"([一-鿿]{2,12})[（(]([A-Za-z][A-Za-z0-9\-]{1,12})[)）]", text):
            cands.setdefault(m.group(1), {"term": m.group(1), "abbr": m.group(2), "why": "defined acronym"})
        grams = Counter()
        for m in re.finditer(r"[一-鿿]{2,8}", text):
            s = m.group(0)
            for n in (4, 5, 6):
                for i in range(len(s) - n + 1):
                    grams[s[i:i + n]] += 1
        for g, c in grams.most_common(300):
            if c < 3 or any(g in k or k in g for k in cands):
                continue
            cands[g] = {"term": g, "why": "%d occurrences" % c}
            if len(cands) >= limit:
                break
    out = []
    for k, v in cands.items():
        term = v["term"]
        rx = term_rx(term, src_lang)
        hits = [s["id"] for s in segs if rx.search(s["src"])]
        if not hits:
            continue
        v["count"] = len(hits)
        v["first"] = hits[0]
        out.append(v)
    out.sort(key=lambda v: (-("abbr" in v), -v["count"]))
    return out[:limit]


def term_rx(term, src_lang):
    if src_lang == "en" or re.match(r"^[A-Za-z]", term):
        base = term[:-1] if (len(term) > 4 and term.endswith("s") and not term.endswith("ss") and not term.isupper() and not term.endswith("ics")) else term
        t = re.escape(base).replace(r"\ ", r"[\s\-]+")
        return re.compile(r"(?<![A-Za-z])%s(?:e?s)?(?![A-Za-z])" % t, re.I if not term.isupper() else 0)
    return re.compile(re.escape(term))


def parse_glossary_text(text, colon=False):
    """term=译名 pairs. In free task text only '=', '＝', '→', '->' separate a pair (a colon there is ordinary prose)."""
    sep = r"(?:[=＝→:：]|->)" if colon else r"(?:[=＝→]|->)"
    pairs = OrderedDict()
    for m in re.finditer(r"(?<![A-Za-z])([A-Za-z][A-Za-z0-9\-]*(?:\s[A-Za-z0-9\-]+){0,4})\s*%s\s*([一-鿿A-Za-z(（][^，,;；。\n=＝]{0,30}?)\s*(?=[，,;；。\n]|$|\s+[A-Za-z][A-Za-z0-9\-]*(?:\s[A-Za-z0-9\-]+){0,4}\s*%s)" % (sep, sep), text or ""):
        k, v = m.group(1).strip(), m.group(2).strip().rstrip("）)") if m.group(2).count("（") + m.group(2).count("(") < m.group(2).count("）") + m.group(2).count(")") else m.group(2).strip()
        if k.lower() not in ("task", "case", "input", "output", "note", "status", "example") and (re.search(r"[一-鿿]", v) or v.lower() == k.lower() or v.isupper()):
            pairs[k] = v
    for m in re.finditer(r"([一-鿿][一-鿿A-Za-z0-9\-]{0,15})\s*%s\s*([A-Za-z][A-Za-z0-9\-]*(?:\s[A-Za-z0-9\-]+){0,4})(?=[，,;；。)\]）\s]|$)" % sep, text or ""):
        if m.group(1) not in pairs.values():
            pairs.setdefault(m.group(1).strip(), m.group(2).strip())
    return pairs


def given_glossary(case, task_txt, st, gfile):
    """Glossary supplied by the case: a file, a case.json field, or term=translation pairs in the task."""
    g, src = OrderedDict(), []
    files = [gfile] if gfile else []
    for m in (st.get("materials") or []) + glob.glob("/input/**/*", recursive=True) + (glob.glob(os.path.join(os.path.dirname(st.get("case_path") or ""), "**", "*"), recursive=True) if st.get("case_path") else []):
        if re.search(r"gloss|term|术语|词表", os.path.basename(m), re.I) and m not in files:
            files.append(m)
    for f in files:
        if not f or not os.path.isfile(f):
            continue
        try:
            if f.endswith(".json"):
                o = json.load(open(f, encoding="utf-8"))
                items = o.items() if isinstance(o, dict) else [(x.get("term") or x.get("source") or x.get("en"),
                                                                 x.get("translation") or x.get("target") or x.get("zh"))
                                                                for x in o if isinstance(x, dict)]
                for k, v in items:
                    if k and v:
                        g[str(k)] = str(v)
            elif f.endswith((".csv", ".tsv", ".txt", ".md")):
                txt = open(f, encoding="utf-8-sig", errors="replace").read()
                if f.endswith(".md") and re.search(r"^\s*\|.*\|.*\|", txt, re.M):  # Markdown table
                    txt = "\n".join(",".join(c.strip() for c in ln.strip().strip("|").split("|")) for ln in txt.splitlines()
                                    if ln.strip().startswith("|") and not re.match(r"^\|?\s*:?-{2,}", ln.strip()))
                delim = "\t" if "\t" in txt else ","
                rows = list(csv.reader(io.StringIO(txt), delimiter=delim))
                for r in rows:
                    if len(r) >= 2 and r[0].strip() and r[1].strip() and r[0].strip().lower() not in ("term", "source", "en", "术语"):
                        g[r[0].strip()] = r[1].strip()
                if not g:
                    g.update(parse_glossary_text(txt, colon=True))
            src.append(f)
        except Exception as e:
            src.append("%s (unreadable: %s)" % (f, e))
    TK = ("term", "source", "en", "english", "src", "original", "原文", "术语", "英文")
    TV = ("translation", "target", "zh", "chinese", "tgt", "译名", "译文", "中文", "preferred", "required")

    def take(v):
        if isinstance(v, dict):
            k1 = next((v[k] for k in TK if isinstance(v.get(k), str)), None)
            v1 = next((v[k] for k in TV if isinstance(v.get(k), str)), None)
            if k1 and v1:
                g[k1.strip()] = v1.strip()
                return
            for k, x in v.items():
                if isinstance(x, str) and x.strip():
                    g[str(k).strip()] = x.strip()
                elif isinstance(x, (dict, list)):
                    take(x)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, str):
                    g.update(parse_glossary_text(x, colon=True))
                else:
                    take(x)
        elif isinstance(v, str):
            g.update(parse_glossary_text(v, colon=True))

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                pk = path + "/" + str(k)
                if re.search(r"gloss|termin|术语|词表|词汇表", str(k), re.I):
                    n0 = len(g)
                    take(v)
                    src.append("case.json:%s (%d terms)" % (pk, len(g) - n0))
                else:
                    walk(v, pk)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, "%s[%d]" % (path, i))
    if case:
        walk(case)
    if re.search(r"术语|glossary|terminolog", task_txt or "", re.I):
        pairs = parse_glossary_text(task_txt)
        if pairs:
            g.update(pairs)
            src.append("task text")
    return g, src


# ---------------------------------------------------------------------------
# per-segment checks
# ---------------------------------------------------------------------------

def expected_keep(src):
    keep = OrderedDict()
    for m in CITE_RX.finditer(src):
        keep[re.sub(r"\s+", "", m.group(0)).replace("–", "-").replace("—", "-")] = "citation"
    for m in AUTHOR_RX.finditer(src):
        name = m.group(1) or m.group(2)
        if name and name not in ("In", "The", "This", "We", "Our", "Table", "Figure", "Section"):
            keep[name] = "author"
    for m in IDENT_RX.finditer(src):
        tok = m.group(0).rstrip(".-")
        if re.fullmatch(r"\d+(st|nd|rd|th|s)", tok, re.I):
            continue  # ordinals / decades are numbers, checked as numbers
        if len(tok) >= 2 and not re.fullmatch(r"\d+", tok) and tok not in ("II", "III", "IV", "VI", "VII", "VIII", "IX", "XI"):
            keep.setdefault(tok, "identifier")
    for m in UNIT_RX.finditer(src):
        keep.setdefault(m.group(0), "unit")
    return keep


def check_segment(seg, tgt, direction, gloss, note=""):
    """Return (checks, reviews) for one translated segment."""
    ck, rv = [], []
    src = seg["src"]
    sid = seg["id"]
    if tgt is None or not str(tgt).strip():
        return ["%s: empty translation" % sid], rv
    tgt = str(tgt)
    tgt_lang = direction.split("-")[1]
    # untranslated
    if tgt_lang == "zh" and len(LAT_RX.findall(src)) >= 30 and cjk_ratio(tgt) < 0.15:
        ck.append("%s: translation is not in Chinese (looks untranslated)" % sid)
    if tgt_lang == "en" and len(CJK_RX.findall(src)) >= 15 and cjk_ratio(tgt) > 0.2:
        ck.append("%s: translation still contains mostly Chinese" % sid)
    # length (omission / addition)
    if seg["kind"] in ("paragraph", "abstract", "list_item", "footnote") and len(src) > 120:
        if tgt_lang == "zh":
            ratio = len(re.sub(r"\s", "", tgt)) / max(1, len(re.sub(r"\s", "", src)))
            lo, hi = 0.18, 1.2
        else:
            ratio = len(re.sub(r"\s", "", tgt)) / max(1, len(re.sub(r"\s", "", src))) / 3.0
            lo, hi = 0.3, 2.5
        if ratio < lo:
            ck.append("%s: translation much shorter than the source (ratio %.2f) -- possible omission" % (sid, ratio))
        elif ratio > hi:
            rv.append("%s: translation much longer than the source (ratio %.2f) -- possible additions" % (sid, ratio))
        ns = len(sentences(src)) if direction.startswith("en") else len(re.findall(r"[。！？]", src)) or 1
        nt = len(re.findall(r"[。！？]", tgt)) if tgt_lang == "zh" else len(sentences(tgt))
        if ns >= 4 and nt < ns / 2:
            rv.append("%s: %d source sentences but %d translated sentences -- check for merged/omitted sentences" % (sid, ns, nt))
    # numbers
    s_digits = Counter(digit_numbers(src))
    t_forms = all_number_forms(tgt)
    t_digits = Counter(digit_numbers(tgt))
    missing = [n for n in s_digits if n not in t_forms]
    if missing:
        ck.append("%s: number(s) %s missing in the translation" % (sid, ", ".join(missing[:8])))
    s_forms = all_number_forms(src)
    extra = [n for n in t_digits if n not in s_forms and not re.fullmatch(r"[0-9]", n)]
    if extra:
        ck.append("%s: number(s) %s in the translation do not occur in the source" % (sid, ", ".join(extra[:8])))
    # citations / identifiers / units
    keep = expected_keep(src)
    tnorm = re.sub(r"\s+", "", tgt).replace("–", "-").replace("—", "-")
    glossed_src = {k.lower() for k in gloss}
    for tok, kind in keep.items():
        if kind == "citation":
            if tok not in tnorm:
                ck.append("%s: citation %s missing or altered" % (sid, tok))
        elif kind == "author":
            if tok not in tgt:
                rv.append("%s: author name %s not kept in Latin" % (sid, tok))
        elif kind == "identifier":
            if tok in tgt or tok.lower() in glossed_src:
                continue
            if re.search(r"\d", tok):
                ck.append("%s: identifier %s (name/number) missing -- keep it verbatim" % (sid, tok))
            else:
                rv.append("%s: %s not kept (acronym/name); fine only if it is translated on purpose" % (sid, tok))
        elif kind == "unit" and tok not in tgt:
            rv.append("%s: unit %s not kept" % (sid, tok))
    # labels Table 2 / Fig. 3 / Eq. (1) / Section 4
    if tgt_lang == "zh":
        for m in LABEL_RX.finditer(src):
            k, n = m.group(1).lower(), m.group(2)
            rx = LABEL_ZH.get(k)
            if rx and not re.search(rx.replace("%s", re.escape(n)), tgt) and not re.search(re.escape(m.group(1)) + r"\s*~?\(?" + re.escape(n), tgt):
                rv.append("%s: '%s %s' not rendered as a matching label" % (sid, m.group(1), n))
    # negation and qualifiers
    if direction.startswith("en"):
        n_s = len(NEG_EN.findall(src))
        n_t = len(NEG_ZH.findall(tgt))
        if n_s and not n_t:
            ck.append("%s: source has a negation (%s) but the translation has none" % (sid, ", ".join(sorted(set(x.lower() for x in NEG_EN.findall(src)))[:4])))
        for cat, (en_rx, zh_rx, _zh_strict, _en2) in CATS.items():
            hits = en_rx.findall(src)
            if hits and not zh_rx.search(tgt):
                msg = "%s: %s qualifier in the source (%s) has no counterpart in the translation" % (
                    sid, cat, ", ".join(sorted(set((h if isinstance(h, str) else (h[0] or h[-1])).lower() for h in hits))[:3]))
                (ck if cat == "bound" else rv).append(msg)
    else:
        if NEG_ZH.search(src) and not NEG_EN.search(tgt):
            rv.append("%s: source has a negation but the translation has none" % sid)
        for cat, (_en_rx, _zh_rx, zh_strict, en2) in CATS.items():
            if zh_strict.search(src) and not en2.search(tgt):
                (ck if cat == "bound" else rv).append("%s: %s qualifier in the source has no counterpart" % (sid, cat))
    # glossary
    for term, tr in gloss.items():
        if not tr:
            continue
        rx = term_rx(term, direction.split("-")[0])
        if rx.search(src):
            alts = [x.strip() for x in re.split(r"[/|；;]", tr) if x.strip()]
            if not any(x in tgt or x.lower() in tgt.lower() for x in alts):
                ck.append("%s: glossary term '%s' must be rendered as '%s'" % (sid, term, tr))
    # table header / body cells
    if seg["kind"] in ("table_header", "table_body"):
        nc = len([x for x in tgt.split("|")])
        if nc != seg.get("cells"):
            ck.append("%s: table %s has %s cells, translation has %d (keep ' | ' between cells, same order)" % (sid, "header" if seg["kind"] == "table_header" else "body text", seg.get("cells"), nc))
    return ck, rv


# ---------------------------------------------------------------------------
# batches
# ---------------------------------------------------------------------------

def load_plan():
    p = os.path.join(trdir(), "plan.json")
    plan = jload(p)
    if not plan:
        sys.exit("no translation plan: run translate.py init first")
    return plan


def load_store():
    return jload(os.path.join(trdir(), "translations.json"), {}) or {}


def load_glossary(plan):
    g = OrderedDict(plan.get("glossary_given") or {})
    agent = jload(os.path.join(trdir(), "glossary.json"))
    if isinstance(agent, dict):
        for k, v in agent.items():
            if isinstance(v, dict):
                v = v.get("translation") or v.get("zh") or v.get("target") or ""
            if k not in g and isinstance(v, str):
                g[k] = v
    elif isinstance(agent, list):
        for x in agent:
            if isinstance(x, dict) and (x.get("term") or x.get("source")):
                k = x.get("term") or x.get("source")
                if k not in g:
                    g[k] = x.get("translation") or x.get("zh") or x.get("target") or ""
    return g


def parse_batch(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    out = OrderedDict()
    s = txt.strip()
    if s.startswith("{"):
        try:
            o = json.loads(s)
            for k, v in o.items():
                if isinstance(v, dict):
                    out[k] = {"t": v.get("t") or v.get("text") or v.get("translation"), "note": v.get("note") or ""}
                else:
                    out[k] = {"t": v, "note": ""}
            return out, []
        except Exception as e:
            return out, ["%s is not valid JSON (%s); use the '### id' text format instead" % (path, e)]
    cur, buf, note = None, [], []
    for line in txt.splitlines():
        m = re.match(r"^#{2,4}\s*\[?([\w.\-]+(?::[\w.\-]+)?)\]?\s*$", line.strip())
        if m:
            if cur:
                out[cur] = {"t": "\n".join(buf).strip(), "note": " ".join(note).strip()}
            cur, buf, note = m.group(1), [], []
            continue
        mn = re.match(r"^>\s*(note|注|译注)\s*[:：]\s*(.*)$", line.strip(), re.I)
        if mn and cur:
            note.append(mn.group(2))
            continue
        if cur:
            buf.append(line)
    if cur:
        out[cur] = {"t": "\n".join(buf).strip(), "note": " ".join(note).strip()}
    if not out:
        return out, ["%s: no '### <segment id>' headers found" % path]
    return out, []


def render_batch(plan, store, gloss, nbatch_chars):
    segs = plan["segments"]
    todo = [s for s in segs if s["id"] not in store]
    if not todo:
        return None, "all %d segments are translated: run translate.py build" % len(segs)
    batch, n = [], 0
    for s in todo:
        if batch and n + s["chars"] > nbatch_chars:
            break
        batch.append(s)
        n += s["chars"]
    idx = len(glob.glob(os.path.join(trdir(), "batch-*"))) + 1
    out = io.StringIO()
    w = out.write
    done = len(segs) - len(todo)
    w("BATCH %d | segments %d-%d of %d | %d chars | direction %s\n" % (
        idx, done + 1, done + len(batch), len(segs), n, plan["direction"]))
    # context carried over: previous segment
    pos = next(i for i, s in enumerate(segs) if s["id"] == batch[0]["id"])
    if pos > 0 and segs[pos - 1]["id"] in store:
        prev = segs[pos - 1]
        w("CONTEXT (previous segment, already translated): %s → %s\n" % (clip(prev["src"], 160), clip(store[prev["id"]]["t"], 120)))
    rel = OrderedDict()
    src_lang = plan["direction"].split("-")[0]
    for term, tr in gloss.items():
        if tr and any(term_rx(term, src_lang).search(s["src"]) for s in batch):
            rel[term] = tr
    if rel:
        w("GLOSSARY (must use): %s\n" % "; ".join("%s = %s" % kv for kv in rel.items()))
    w("RULES: translate every segment completely, sentence by sentence; keep numbers, units, citation marks like [12], "
      "Table/Figure/Eq numbers, model/dataset names and symbols exactly; keep negation (not/no/without) and qualifiers "
      "(may, about, at least, only); heading numbers stay; table headers keep ' | ' between cells.\n")
    for s in batch:
        loc = "p%s" % s["page"] if not s.get("pages") else "p" + "-".join(str(x) for x in (s["pages"][0], s["pages"][-1]))
        w("\n### %s\n[%s | %s | %s]\n%s\n" % (s["id"], s["kind"], s.get("section_title") or "-", loc, s["src"]))
        keep = [k for k, v in expected_keep(s["src"]).items() if v in ("citation", "identifier", "unit")]
        no_cite = CITE_RX.sub(" ", s["src"])
        nums = sorted(set(digit_numbers(no_cite)), key=lambda x: no_cite.find(x))
        hint = [x for x in keep[:12]] + [x for x in nums[:12] if x not in keep]
        if hint:
            w("(keep: %s)\n" % ", ".join(hint))
    w("\nWRITE %s/batch-%02d.md with one '### <id>' header per segment above followed by its translation "
      "(optional '> note: ...' line for 译法依据/uncertainty), then run: python3 %s/translate.py save %s/batch-%02d.md\n" % (
          trdir(), idx, HERE, trdir(), idx))
    return out.getvalue(), None


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def case_task_text(case, task_path):
    """The case's own task: case.json, plus task.md only when it is specific to this case (not the generic topic statement)."""
    t = C.task_text(case, None)
    if task_path and os.path.isfile(task_path):
        md = open(task_path, encoding="utf-8", errors="replace").read()
        if md.strip() and not C.GENERIC_TASK_MD_RE.search(md):
            t += "\ntask.md:\n" + md
    return t


def cmd_init(a):
    st, docs = load_state(a.state)
    case, _ = C.load_case(st["case_path"]) if os.path.isfile(st["case_path"]) else ({}, None)
    ttxt = case_task_text(case, st.get("task_path"))
    segs, kept = [], []
    for d in docs:
        s, k = build_segments(d, os.path.basename(d["source"]["file"]), a)
        if len(docs) > 1:
            stem = os.path.splitext(os.path.basename(d["source"]["file"]))[0]
            for x in s:
                x["id"] = stem + ":" + x["id"]
        segs += s
        kept += k
    if not segs:
        sys.exit("no translatable segments in scope (check --sections/--pages)")
    src_text = " ".join(s["src"] for s in segs[:80])
    src_lang = lang_of(src_text)
    direction = a.direction
    if direction == "auto":
        task_l = ttxt or ""
        if re.search(r"英译中|译成中文|翻译成中文|中文译文|into chinese|to chinese|en.?→.?zh|英文.{0,6}(译|翻译)", task_l, re.I):
            direction = "en-zh"
        elif re.search(r"中译英|译成英文|翻译成英文|英文译文|into english|to english|zh.?→.?en", task_l, re.I):
            direction = "zh-en"
        else:
            direction = "en-zh" if src_lang == "en" else "zh-en"
    gg, gsrc = given_glossary(case, ttxt, st, a.glossary)
    cands = glossary_candidates(segs, direction.split("-")[0])
    plan = {"version": VERSION, "direction": direction, "source_language": direction.split("-")[0],
            "target_language": direction.split("-")[1], "scope": {"sections": a.sections, "pages": a.pages,
                                                                   "include_refs": a.include_refs, "include_front": a.include_front},
            "batch_chars": a.batch_chars, "segments": segs, "kept_original": kept, "glossary_given": gg,
            "glossary_sources": gsrc, "glossary_candidates": cands,
            "documents": [os.path.basename(d["source"]["file"]) for d in docs]}
    jdump(plan, os.path.join(trdir(), "plan.json"))
    kinds = Counter(s["kind"] for s in segs)
    total = sum(s["chars"] for s in segs)
    nb = max(1, -(-total // a.batch_chars))
    print("TRANSLATION PLAN %s | %d segments (%s) | %d chars -> about %d batch(es) of %d chars" % (
        direction, len(segs), ", ".join("%s %d" % kv for kv in kinds.most_common()), total, nb, a.batch_chars))
    print("kept in the original: %s" % (", ".join("%s %d" % kv for kv in Counter(k["kind"] for k in kept).most_common()) or "nothing"))
    if a.sections or a.pages:
        print("scope: sections=%s pages=%s" % (a.sections, a.pages))
    if gg:
        print("GLOSSARY GIVEN by the case (%s), locked: %s" % ("; ".join(gsrc), "; ".join("%s = %s" % kv for kv in gg.items())))
    print("\nGLOSSARY CANDIDATES (term | why | segments containing it | first):")
    for c in cands[:45]:
        print("  %s%s | %s | %d | %s" % (c["term"], (" (%s)" % c["abbr"]) if c.get("abbr") else "", c["why"], c["count"], c["first"]))
    print("\nNEXT: write %s/glossary.json  {\"source term\": \"译名\", ...}  -- 15-40 domain terms from the candidates "
          "(acronyms: \"BLEU\": \"BLEU\" to keep them; long forms: \"self-attention\": \"自注意力\"); given terms are already "
          "locked. Then run python3 %s/translate.py next  (both in one turn is fine)." % (trdir(), HERE))
    return 0


def cmd_next(a):
    plan = load_plan()
    store = load_store()
    text, msg = render_batch(plan, store, load_glossary(plan), a.batch_chars or plan["batch_chars"])
    print(text if text else msg)
    return 0


def cmd_save(a):
    plan = load_plan()
    store = load_store()
    gloss = load_glossary(plan)
    segs = {s["id"]: s for s in plan["segments"]}
    total_ck = 0
    for path in a.files:
        if not os.path.isfile(path):
            print("CHECK: %s does not exist" % path)
            continue
        got, errs = parse_batch(path)
        for e in errs:
            print("CHECK: " + e)
        unknown = [k for k in got if k not in segs]
        if unknown:
            print("CHECK: unknown segment id(s) %s -- copy the ids from the batch headers" % unknown[:8])
        n_ck = n_rv = 0
        for k, v in got.items():
            if k not in segs:
                continue
            ck, rv = check_segment(segs[k], v["t"], plan["direction"], gloss, v.get("note"))
            store[k] = {"t": (v["t"] or "").strip(), "note": v.get("note") or "", "batch": os.path.basename(path)}
            for c in ck:
                print("CHECK: " + c)
            for r in rv[:6]:
                print("REVIEW: " + r)
            n_ck += len(ck)
            n_rv += len(rv)
        total_ck += n_ck
        print("saved %d segment(s) from %s | %d CHECK, %d REVIEW" % (len([k for k in got if k in segs]), os.path.basename(path), n_ck, n_rv))
    jdump(store, os.path.join(trdir(), "translations.json"))
    done = sum(1 for s in plan["segments"] if s["id"] in store)
    print("progress: %d / %d segments" % (done, len(plan["segments"])))
    if total_ck:
        print("fix CHECK items by putting corrected '### <id>' entries at the top of your next batch file "
              "(a later save overrides an earlier one)")
    print("-" * 60)
    text, msg = render_batch(plan, store, gloss, plan["batch_chars"])
    print(text if text else "NEXT: " + msg)
    return 0


def cmd_status(a):
    plan = load_plan()
    store = load_store()
    segs = plan["segments"]
    done = [s for s in segs if s["id"] in store]
    print("%s | %d / %d segments translated | %d / %d chars" % (
        plan["direction"], len(done), len(segs), sum(s["chars"] for s in done), sum(s["chars"] for s in segs)))
    left = [s["id"] for s in segs if s["id"] not in store]
    if left:
        print("untranslated: %s%s" % (", ".join(left[:30]), " ..." if len(left) > 30 else ""))
    return 0


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------

def md_heading_level(seg):
    if seg["kind"] == "title":
        return 1
    if seg["kind"] == "heading":
        num = re.match(r"^([\dIVX]+(?:\.\d+)*)", seg["src"])
        return 2 + (num.group(1).count(".") if num else 0)
    return 0


def cmd_build(a):
    st, docs = load_state(a.state)
    plan = load_plan()
    store = load_store()
    gloss = load_glossary(plan)
    segs = plan["segments"]
    direction = plan["direction"]
    checks, reviews = [], []
    rows = []
    for s in segs:
        e = store.get(s["id"])
        if not e:
            checks.append("%s: not translated (p%s, %s)" % (s["id"], s["page"], s["kind"]))
            rows.append((s, None, [], []))
            continue
        if re.match(r"^\s*\[?(untranslated|未译|无法翻译|保留原文)", e["t"] or "", re.I):
            reviews.append("%s: marked untranslated: %s" % (s["id"], e.get("note") or e["t"][:80]))
            rows.append((s, e, [], ["marked untranslated"]))
            continue
        ck, rv = check_segment(s, e["t"], direction, gloss, e.get("note"))
        checks += ck
        reviews += rv
        rows.append((s, e, ck, rv))
    # duplicates (misalignment)
    seen = {}
    for s, e, _c, _r in rows:
        if e and len(e["t"]) > 30:
            k = re.sub(r"\s+", "", e["t"])
            if k in seen:
                reviews.append("%s: same translation as %s -- check the alignment" % (s["id"], seen[k]))
            seen.setdefault(k, s["id"])
    # glossary: candidates used often but not locked; consistency of locked terms
    gl_rows = []
    src_lang = direction.split("-")[0]
    for term, tr in gloss.items():
        rx = term_rx(term, src_lang)
        used = [s["id"] for s, e, _c, _r in rows if rx.search(s["src"])]
        ok = [i for i, (s, e, _c, _r) in enumerate(rows) if e and rx.search(s["src"]) and tr and
              any(x.strip().lower() in e["t"].lower() for x in re.split(r"[/|；;]", tr) if x.strip())]
        gl_rows.append({"term": term, "translation": tr, "source": "case" if term in (plan.get("glossary_given") or {}) else "agent",
                        "segments": len(used), "rendered_as_locked": len(ok), "first_segment": used[0] if used else None,
                        "consistent": len(ok) == len(used)})
    unl = [c for c in plan.get("glossary_candidates", []) if c["count"] >= 4 and c["term"] not in gloss and
           not any(c["term"].lower() == k.lower() for k in gloss)]
    if unl and not gloss:
        checks.append("no glossary: write %s/glossary.json (terms such as %s) so terms are locked and checked" % (
            trdir(), ", ".join(c["term"] for c in unl[:5])))
    n_tr = sum(1 for r in rows if r[1])
    stats = {"segments": len(segs), "translated": n_tr, "chars_source": sum(s["chars"] for s in segs),
             "checks_open": len(checks), "reviews": len(reviews), "glossary_terms": len(gloss),
             "glossary_consistent": sum(1 for g in gl_rows if g["consistent"]), "kept_original": len(plan.get("kept_original", []))}
    print("translation: %s | %d / %d segments | glossary %d terms (%d fully consistent) | %d CHECK, %d REVIEW" % (
        direction, n_tr, len(segs), len(gloss), stats["glossary_consistent"], len(checks), len(reviews)))
    for c in checks[:40]:
        print("CHECK: " + c)
    if len(checks) > 40:
        print("CHECK: ... %d more (see qa_checklist.md)" % (len(checks) - 40))
    for r in reviews[:15]:
        print("REVIEW: " + r)
    if len(reviews) > 15:
        print("REVIEW: ... %d more in qa_checklist.md" % (len(reviews) - 15))
    out_root = st["out"]
    od = os.path.join(out_root, "translation")
    os.makedirs(od, exist_ok=True)
    tl = plan["target_language"]
    # bilingual.md
    b = io.StringIO()
    title = next((e["t"] for s, e, _c, _r in rows if s["kind"] == "title" and e), None)
    b.write("# 双语对照%s\n\n" % ("：" + title if title else ""))
    b.write("- 方向：%s；段落 %d（已译 %d）；段号 = 原文块 id（`parsed/document.md` 中 `<!-- 块id 页 [bbox] -->`），跨栏/跨页续接段合并为一段并列出全部块 id\n" % (direction, len(segs), n_tr))
    b.write("- 公式、参考文献列表、作者与单位保留原文（见文末清单）；术语表见 `glossary.csv`；需人工确认项见 `qa_checklist.md`\n\n")
    cur_sec = None
    for s, e, ck, rv in rows:
        if s.get("section_title") != cur_sec and s["kind"] != "heading":
            cur_sec = s.get("section_title")
        loc = "p%s" % s["page"] if not s.get("pages") else "p%s" % "-".join(str(x) for x in (s["pages"][0], s["pages"][-1]))
        flag = " ⚠" + "；".join(c.split(": ", 1)[1] for c in ck) if ck else ""
        b.write("**[%s · %s · %s]**%s\n\n" % (s["id"], loc, s["kind"], (" 块 " + "+".join(s["blocks"])) if len(s["blocks"]) > 1 else ""))
        b.write("%s\n\n" % s["src"])
        b.write("> %s%s\n" % ((e["t"].replace("\n", "\n> ") if e else "（未译）"), flag))
        if e and e.get("note"):
            b.write(">\n> 【译注】%s\n" % e["note"])
        b.write("\n")
    if plan.get("kept_original"):
        b.write("## 保留原文的内容\n\n")
        for k in plan["kept_original"]:
            b.write("- `%s` p%s %s：%s\n" % (k["id"], k["page"], k["kind"], clip(k.get("text", ""), 100) or k["why"]))
    with open(os.path.join(od, "bilingual.md"), "w", encoding="utf-8") as fh:
        fh.write(b.getvalue())
    # translation.md (target only, structure kept; equations inserted where they occur)
    t = io.StringIO()
    kept_by_block = {k["id"]: k for k in plan.get("kept_original", []) if k["kind"] == "equation"}
    order = {}
    for d in docs:
        for i, bl in enumerate(d["blocks"]):
            order[bl["id"]] = i
    items = [(order.get(s["blocks"][0], 1e9), "seg", s, e) for s, e, _c, _r in rows]
    items += [(order.get(k, 1e9), "eq", k, None) for k in kept_by_block]
    items.sort(key=lambda x: x[0])
    for _o, typ, s, e in items:
        if typ == "eq":
            t.write("$$ %s $$  <!-- %s 原文公式 -->\n\n" % (kept_by_block[s].get("text", ""), s))
            continue
        txt = e["t"] if e else "（未译：%s）" % s["id"]
        lvl = md_heading_level(s)
        if lvl:
            t.write("%s %s\n\n" % ("#" * min(lvl, 6), txt))
        elif s["kind"] == "caption":
            t.write("*%s*  <!-- %s -->\n\n" % (txt, s["id"]))
        elif s["kind"] == "table_header":
            cells = [x.strip() for x in txt.split("|")]
            t.write("| %s |\n|%s\n" % (" | ".join(cells), "---|" * len(cells)))
            obj = next((o for d in docs for o in d.get("tables", []) if o["id"] == s.get("object")), None)
            bseg = next(((s2, e2) for s2, e2, _c2, _r2 in rows if s2["id"] == (s.get("object") or "") + ".body"), (None, None))
            tr_map = {}
            if bseg[0] and bseg[1]:
                tr_map = dict(zip([x.strip() for x in bseg[0]["src"].split("|")], [x.strip() for x in bseg[1]["t"].split("|")]))
            for row in ((obj or {}).get("matrix") or [])[int((obj or {}).get("header_rows") or 1):]:
                vals = [tr_map.get(str(c or "").strip().replace("|", "/"), str(c or "").strip()) for c in row]
                vals = (vals + [""] * len(cells))[:max(len(cells), len(vals))]
                t.write("| %s |\n" % " | ".join(v.replace("|", "/") for v in vals))
            t.write("\n")
        elif s["kind"] == "table_body":
            continue  # rendered inside the table above
        else:
            t.write("%s  <!-- %s -->\n\n" % (txt, s["id"]))
    with open(os.path.join(od, "translation.md"), "w", encoding="utf-8") as fh:
        fh.write(t.getvalue())
    # alignment.jsonl
    with open(os.path.join(od, "alignment.jsonl"), "w", encoding="utf-8") as fh:
        for s, e, ck, rv in rows:
            fh.write(json.dumps(OrderedDict([
                ("id", s["id"]), ("file", s["file"]), ("kind", s["kind"]), ("section", s.get("section")),
                ("section_title", s.get("section_title")), ("page", s["page"]), ("pages", s.get("pages") or [s["page"]]),
                ("bbox", s["bbox"]), ("blocks", s["blocks"]), ("source", s["src"]), ("translation", e["t"] if e else None),
                ("note", (e or {}).get("note") or None), ("checks", ck), ("review", rv),
                ("status", "translated" if e and not ck else ("needs_fix" if e else "missing"))]), ensure_ascii=False) + "\n")
    with open(os.path.join(od, "glossary.csv"), "w", encoding="utf-8", newline="") as fh:
        cw = csv.writer(fh)
        cw.writerow(["term", "translation", "source", "segments", "rendered_as_locked", "consistent", "first_segment"])
        for g in gl_rows:
            cw.writerow([g["term"], g["translation"], g["source"], g["segments"], g["rendered_as_locked"],
                         "yes" if g["consistent"] else "no", g["first_segment"]])
    q = io.StringIO()
    q.write("# 译文核验清单（需人工确认）\n\n- 自动检查：数字、引用标记、名称/编号、单位、否定与限定词、术语表、表头单元格数、漏译/未译、长度异常\n")
    q.write("- 统计：%s\n\n" % json.dumps(stats, ensure_ascii=False))
    for title_, lst in (("未解决（CHECK）", checks), ("建议复核（REVIEW）", reviews)):
        q.write("## %s：%d 条\n\n" % (title_, len(lst)))
        for x in lst:
            q.write("- %s\n" % x)
        q.write("\n")
    notes = [(s["id"], e["note"]) for s, e, _c, _r in rows if e and e.get("note")]
    if notes:
        q.write("## 译者注（译法依据 / 不确定）\n\n")
        for sid, n in notes:
            q.write("- `%s`：%s\n" % (sid, n))
    with open(os.path.join(od, "qa_checklist.md"), "w", encoding="utf-8") as fh:
        fh.write(q.getvalue())
    jdump({"version": VERSION, "stats": stats, "checks": checks, "reviews": reviews, "glossary": gl_rows,
           "plan_scope": plan["scope"], "direction": direction}, os.path.join(od, "qa_report.json"))
    print("wrote %s/{bilingual.md, translation.md, alignment.jsonl, glossary.csv, qa_checklist.md, qa_report.json}" % od)
    # contract mapping
    raw_status = None
    sf = jload(os.path.join(trdir(), "status.json"), {}) or {}
    raw_status = sf.get("status")
    status = "success" if not checks and n_tr == len(segs) else "partial"
    if raw_status in ("partial", "cannot_determine", "failed", "refused"):
        status = raw_status
    reason = sf.get("status_reason") or (
        "all %d segments translated; numbers, citations, glossary and qualifiers checked" % len(segs) if status == "success"
        else "%d / %d segments translated, %d check(s) open (see translation/qa_checklist.md)" % (n_tr, len(segs), len(checks)))
    aligned = [OrderedDict([("id", s["id"]), ("page", s["page"]), ("kind", s["kind"]), ("section", s.get("section_title")),
                            ("source", s["src"]), ("translation", e["t"] if e else None)] +
                           ([("note", e["note"])] if e and e.get("note") else []) +
                           ([("issues", ck)] if ck else [])) for s, e, ck, _r in rows]
    full_txt = t.getvalue()
    specs = C.contract_specs(st.get("contract")) if st.get("contract") else {}

    def by_kind(kind):
        r = [x for x in aligned if x["kind"] == kind]
        return r

    def value(key, f):
        if key == "bilingual":
            return aligned
        if key == "translation":
            typ = (specs.get(f) or {}).get("type")
            return aligned if typ == "array" else full_txt
        if key == "title":
            r = by_kind("title")
            return r[0]["translation"] if r else None
        if key == "abstract":
            r = by_kind("abstract")
            return "\n".join(x["translation"] or "" for x in r) if r else None
        if key == "captions":
            return by_kind("caption") + by_kind("table_header")
        if key == "headings":
            return by_kind("heading")
        if key == "glossary":
            return [OrderedDict([("term", g["term"]), ("translation", g["translation"]), ("source", g["source"]),
                                 ("occurrences", g["segments"]), ("consistent", g["consistent"])]) for g in gl_rows]
        if key == "qa":
            return {"stats": stats, "checks_open": checks, "review": reviews[:200]}
        if key == "untranslated":
            return [{"id": s["id"], "page": s["page"], "why": "not translated" if not e else (e.get("note") or "marked untranslated")}
                    for s, e, ck, rv in rows if not e or "marked untranslated" in rv] + \
                   [{"id": k["id"], "page": k["page"], "kind": k["kind"], "why": k["why"]} for k in plan.get("kept_original", [])]
        if key == "notes":
            return [{"id": sid, "note": n} for sid, n in notes]
        if key == "source_language":
            return plan["source_language"]
        if key == "target_language":
            return plan["target_language"]
        if key == "direction":
            return direction
        if key == "evidence":
            return [OrderedDict([("id", s["id"]), ("page", s["page"]), ("bbox", s["bbox"]), ("blocks", s["blocks"]),
                                 ("quote", clip(s["src"], 200))]) for s, e, _c, _r in rows if e]
        if key == "uncertainties":
            u = list(sf.get("uncertainties") or [])
            u += ["%s: %s" % (sid, n) for sid, n in notes if re.search(r"不确定|uncertain|待确认|存疑|\?", n)]
            u += ["open check: " + c for c in checks]
            u += ["review: " + r for r in reviews[:30]]
            return u or None
        if key == "paragraphs":
            return [x for x in aligned if x["kind"] in ("paragraph", "abstract", "list_item", "footnote")]
        if key == "references":
            return [k for k in plan.get("kept_original", []) if k["kind"] == "reference"] or by_kind("reference")
        if key == "equations":
            return [k for k in plan.get("kept_original", []) if k["kind"] == "equation"]
        return None

    def field_key(f):
        t_ = str(f)
        zh = (("双语", "bilingual"), ("对照", "bilingual"), ("对齐", "bilingual"), ("段落", "paragraphs"), ("术语", "glossary"),
              ("词表", "glossary"), ("核验", "qa"), ("自检", "qa"), ("检查", "qa"), ("质量", "qa"), ("未译", "untranslated"),
              ("译注", "notes"), ("依据", "notes"), ("标题", "title"), ("摘要", "abstract"), ("图注", "captions"),
              ("表注", "captions"), ("题注", "captions"), ("公式", "equations"), ("参考文献", "references"), ("来源", "evidence"),
              ("证据", "evidence"), ("不确定", "uncertainties"), ("译文", "translation"), ("翻译", "translation"),
              ("源语言", "source_language"), ("目标语言", "target_language"))
        for k, v in zh:
            if k in t_:
                return v
        toks = "_".join(C.field_tokens(t_))
        rules = [(r"bilingual|parallel|align|side_by_side|segment|pair", "bilingual"),
                 (r"gloss|terminolog|(^|_)terms?($|_)|term_table|vocab", "glossary"),
                 (r"(^|_)(qa|quality|verif|check|checks|validation|self_check|review)", "qa"),
                 (r"untranslat|unresolved|skipped|kept_original", "untranslated"),
                 (r"(^|_)(note|notes|rationale|justification|comment)", "notes"),
                 (r"title", "title"), (r"abstract", "abstract"), (r"caption", "captions"), (r"heading", "headings"),
                 (r"paragraph", "paragraphs"), (r"source_lang|src_lang", "source_language"),
                 (r"target_lang|tgt_lang", "target_language"), (r"direction|language_pair", "direction"),
                 (r"evidence|source|anchor|locator|provenance", "evidence"),
                 (r"uncertaint|not_sure", "uncertainties"), (r"equation|formula", "equations"),
                 (r"reference|bibliograph", "references"),
                 (r"translat|target|chinese|english|zh|(^|_)en($|_)|output_text|full_text", "translation")]
        for rx, k in rules:
            if re.search(rx, toks):
                return k
        return None

    fields = OrderedDict()
    mapping = []
    user = sf.get("fields") if isinstance(sf.get("fields"), dict) else {}
    for f in list(st.get("fields") or []) + list(st.get("soft_fields") or []):
        if f in user:
            fields[f] = user[f]
            mapping.append("%s <- status.json fields" % f)
            continue
        if f in ("case_id", "status", "status_reason"):
            continue
        k = field_key(f)
        v = value(k, f) if k else None
        if v is None:
            mapping.append("%s <- %s" % (f, "NOT MAPPED (give it in %s/status.json \"fields\")" % trdir() if not k else
                                         "finalize built-in" if k == "uncertainties" else "empty (%s)" % k))
            continue
        fields[f] = v
        mapping.append("%s <- %s" % (f, k))
    for f, v in user.items():
        fields.setdefault(f, v)
    # contract files
    import shutil
    produced = {"bilingual.md": "bilingual.md", "translation.md": "translation.md", "alignment.jsonl": "alignment.jsonl",
                "glossary.csv": "glossary.csv", "qa_checklist.md": "qa_checklist.md"}
    copied = []
    for fn in st.get("contract_files") or []:
        base = os.path.basename(fn)
        srcf = produced.get(base)
        if not srcf:
            low = base.lower()
            if re.search(r"bilingual|parallel|align|对照", low):
                srcf = "alignment.jsonl" if low.endswith((".jsonl", ".json")) else "bilingual.md"
            elif re.search(r"gloss|term|术语", low):
                srcf = "glossary.csv"
            elif re.search(r"qa|check|verif|核验", low):
                srcf = "qa_report.json" if low.endswith(".json") else "qa_checklist.md"
            elif re.search(r"transl|译文|zh|chinese|english|target|output", low) and low.endswith((".md", ".txt")):
                srcf = "translation.md"
        if not srcf:
            continue
        dst = fn if os.path.isabs(fn) else os.path.join(out_root, fn)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if dst.lower().endswith(".csv") and srcf != "glossary.csv":
            continue
        srcp = os.path.join(od, srcf)
        if dst.lower().endswith(".json") and not srcf.endswith(".json"):  # a JSON file was asked for: write real JSON, not a copy of .jsonl/.csv/.md
            if srcf.endswith(".jsonl"):
                obj = [json.loads(x) for x in open(srcp, encoding="utf-8") if x.strip()]
            elif srcf.endswith(".csv"):
                obj = list(csv.DictReader(open(srcp, encoding="utf-8")))
            else:
                obj = OrderedDict([("checks", checks), ("file", srcf), ("text", open(srcp, encoding="utf-8").read())])
            with open(dst, "w", encoding="utf-8") as fh:
                json.dump(obj, fh, ensure_ascii=False, indent=1)
        else:
            shutil.copyfile(srcp, dst)
        copied.append(os.path.relpath(dst, out_root))
    if copied:
        print("copied for the contract: %s" % ", ".join(copied))
    ans = {"status": status, "status_reason": reason, "fields": fields,
           "uncertainties": (sf.get("uncertainties") or []) + ["open check: " + c for c in checks],
           "not_reported": sf.get("not_reported") or [],
           "change_records": [{"step": "translate.py build", "what": "%d segments, %d batches, glossary %d terms" % (
               n_tr, len(set(e.get("batch") for e in store.values())), len(gloss))}]}
    jdump(ans, os.path.join(WORK, "answers.json"))
    print("contract mapping: " + "; ".join(mapping))
    if a.no_finalize:
        return 0
    print("-" * 60 + "\nfinalize.py:", flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "finalize.py"), "--answers", os.path.join(WORK, "answers.json"),
                        "--state", a.state])
    if checks:
        print("=== %d CHECK(s) open: put corrected '### <id>' entries in a new batch file, run translate.py save FILE, "
              "then build again (outputs are already written) ===" % len(checks))
    return r.returncode


def main(argv=None):
    global WORK
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("init")
    p.add_argument("--direction", default="auto", choices=["auto", "en-zh", "zh-en"])
    p.add_argument("--sections", default=None)
    p.add_argument("--pages", default=None)
    p.add_argument("--include-refs", action="store_true")
    p.add_argument("--include-front", action="store_true")
    p.add_argument("--include-title", action="store_true", default=True)
    p.add_argument("--batch-chars", type=int, default=7000)
    p.add_argument("--glossary", default=None)
    p = sub.add_parser("next")
    p.add_argument("--batch-chars", type=int, default=0)
    p = sub.add_parser("save")
    p.add_argument("files", nargs="+")
    sub.add_parser("status")
    p = sub.add_parser("build")
    p.add_argument("--no-finalize", action="store_true")
    for p in sub.choices.values():
        p.add_argument("--state", default=STATE)
    a = ap.parse_args(argv)
    if getattr(a, "state", None):
        WORK = os.path.dirname(os.path.abspath(a.state))
    fn = {"init": cmd_init, "next": cmd_next, "save": cmd_save, "status": cmd_status, "build": cmd_build}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 1
    return fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
