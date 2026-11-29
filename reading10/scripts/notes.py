#!/usr/bin/env python3
"""Section-aligned, anchored reading notes on top of the parsed PDF (run_case.py first).

  python3 notes.py brief  [--max-chars 26000] [--section sec-4] [--doc FILE]
      Prints the paper in its own section order (heading tree, every paragraph block id with
      its key sentences, tables/figures/equations), candidate evidence for each note-card
      field, and acronym definitions. Writes /app/work/notes_skeleton.json.

  python3 notes.py build  [--notes /app/work/notes.json] [--no-finalize]
      Reads the notes you wrote (notes.json, plus notes-*.json parts if you split it),
      resolves every anchor to page/bbox/section, picks or verifies a verbatim quote,
      checks that every number in a note occurs in its anchored source, checks section
      coverage and card completeness, then writes
        /app/output/notes/notes.md        human-readable note (card, section notes, knowledge points)
        /app/output/notes/notes.json      enriched notes (every anchor resolved + verified)
        /app/output/notes/notes.jsonl     one retrievable record per note item
        /app/output/notes/knowledge.csv   knowledge points table
      maps the notes onto the case's output_contract fields (/app/work/answers.json "fields")
      and runs finalize.py, which writes /app/output/result.json.

  python3 notes.py check  -- same validation as build, writes nothing.

notes.json format: see SKILL.md / docs/NOTES_SCHEMA.md.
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
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pdfdoc import caseio as C  # noqa: E402

VERSION = "notes.py 1.0"
STATE = "/app/work/pdfdoc_state.json"
WORK = "/app/work"

# ---------------------------------------------------------------------------
# section roles and cue patterns
# ---------------------------------------------------------------------------

ROLE_PATTERNS = [
    ("abstract", r"^(abstract|summary)$|摘\s*要"),
    ("references", r"^(references?|bibliography|literature cited|works cited)$|参考文献"),
    ("acknowledgements", r"acknowledg|funding|致\s*谢|基金"),
    ("appendix", r"^(appendix|appendices|supplement|supplementary)|^[a-h]\s*$|附\s*录"),
    ("limitations", r"limitation|局限|不足"),
    ("conclusion", r"conclu|concluding|summary and|outlook|future work|结\s*论|总\s*结|展\s*望|结\s*语"),
    ("discussion", r"discussion|讨\s*论"),
    ("results", r"result|finding|evaluation|performance|experiments? and|结\s*果|性能|评估"),
    ("experiment", r"experiment|setup|set-up|training|implementation|实\s*验|训练|实现"),
    ("data", r"\bdata\b|dataset|corpus|sample|participant|cohort|数\s*据|样本"),
    ("method", r"method|approach|model|architecture|framework|theory|formulation|algorithm|design|materials|"
               r"preliminar|方\s*法|模\s*型|理\s*论|算\s*法|材料|框架|设计"),
    ("related_work", r"related|background|prior work|literature|previous|相关工作|研究现状|背景|综述"),
    ("introduction", r"introduction|motivation|引\s*言|绪\s*论|前\s*言|概\s*述|问题提出"),
]
SKIP_ROLES = ("references", "acknowledgements")

CUES = OrderedDict([
    ("research_question", r"\b(we (propose|present|introduce|study|investigate|address|ask|aim|explore|examine|report|"
                          r"describe|develop|show)|this (paper|work|study|article|letter|report)|in this (paper|work|"
                          r"study|article|letter)|our (goal|aim|objective|contribution)s?|the (goal|aim|objective|"
                          r"purpose) of|research question|hypothes[ie]s)\b|本文|本研究|我们提出|旨在|目的是|研究问题"),
    ("data", r"\b(data ?sets?|corpus|corpora|benchmarks?|samples?|participants|subjects|patients|cohort|collected|"
             r"recorded|observations?|measurements?|sentence pairs|images|trained on|evaluated on|sample size)\b|"
             r"数据集|样本|受试|采集|收集|观测"),
    ("methods", r"\b(we (use|used|employ|employed|apply|applied|train|trained|fit|fitted|compute|computed|measure|"
                r"measured|synthesi[sz]ed|prepared|simulate|simulated|estimate|estimated)|method|approach|algorithm|"
                r"architecture|procedure|protocol|pipeline|framework|technique)\b|方法|采用|利用|基于|构建|制备|模拟"),
    ("key_findings", r"\b(achiev\w*|outperform\w*|improv\w*|results? (show|indicate|suggest)|we (find|found|observe|"
                     r"observed|show|demonstrate)|significant\w*|increas\w*|decreas\w*|reduc\w*|higher|lower|"
                     r"state[- ]of[- ]the[- ]art|accuracy|error|detected|confirm\w*)\b|结果表明|表明|提高|降低|显著|优于"),
    ("limitations", r"\b(limitations?|limited|caveats?|drawbacks?|weakness\w*|shortcomings?|fails?|failed|cannot|"
                    r"could not|remains? (unclear|open|unknown|to be)|leave\w* .{0,40}for future|not (yet )?(address|"
                    r"consider|evaluat|explor|stud|tune|tuned)\w*|restricted to|uncertaint\w*|bias\w*|may not (generali[sz]e|"
                    r"transfer|apply|hold|extend)|(do|does|did) not (generali[sz]e|transfer|hold)|covers? only|only (small|a few|"
                    r"a single|one|limited|two|three)|small sample|single (site|dataset|center|centre))\b|"
                    r"局限|不足|尚未|有待|无法|仅限|偏差"),
    ("future_work", r"\b(future (work|research|studies|directions?)|we plan|plan to|we (intend|hope) to|next step|"
                    r"we will|further (work|research|study|investigation)|open question)\b|未来|下一步|进一步研究|展望"),
    ("conclusion", r"\b(in (conclusion|summary)|to (conclude|summari[sz]e)|we (have )?(conclude|presented|shown|"
                   r"demonstrated)|this (paper|work) (has )?(presented|shown|introduced))\b|综上|总之|结论"),
])
ROLE_PRIOR = {
    "research_question": {"abstract": 3, "introduction": 3, "conclusion": 1},
    "data": {"data": 3, "experiment": 2, "method": 1, "results": 1},
    "methods": {"method": 3, "experiment": 2, "abstract": 1, "data": 1},
    "key_findings": {"results": 3, "abstract": 2, "discussion": 2, "conclusion": 2},
    "limitations": {"limitations": 4, "discussion": 3, "conclusion": 2, "results": 1},
    "future_work": {"conclusion": 3, "discussion": 2, "limitations": 2},
    "conclusion": {"conclusion": 4, "abstract": 1, "discussion": 1},
}
CARD_FIELDS = ["research_question", "contributions", "data", "methods", "key_findings", "conclusion",
               "limitations", "future_work"]
CARD_REQUIRED = ["research_question", "data", "methods", "key_findings", "conclusion", "limitations"]
CARD_LABELS = {"research_question": "研究问题", "contributions": "贡献", "data": "数据/材料", "methods": "方法与条件",
               "key_findings": "主要发现", "conclusion": "结论", "limitations": "局限", "future_work": "后续方向"}
NOT_REPORTED_RX = re.compile(r"^\s*(not[ _]reported|n/?a|none reported|未报告|原文未报告|无|未提及|未说明)\b", re.I)
TEXT_TYPES = ("paragraph", "abstract", "list_item", "caption")


def role_of(title):
    t = (title or "").strip().lower()
    t = re.sub(r"^[\divxlc]+[.)]?\s+|^[a-h][.)]\s+|^第.{1,3}[章节]\s*", "", t)
    for role, rx in ROLE_PATTERNS:
        if re.search(rx, t):
            return role
    return "body"


# ---------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------

ABBR = r"(?:e\.g|i\.e|et al|etc|vs|cf|Fig|Figs|Eq|Eqs|Sec|Secs|Ref|Refs|Tab|No|approx|resp|ca|Dr|Prof|Mr|Ms|St|al|[A-Z])"


def sentences(text):
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    out = []
    for part in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[\"“])|(?<=[。！？；])", text):
        part = part.strip()
        if not part:
            continue
        # undo splits after abbreviations such as "et al." / "Fig." / single capitals
        if out and re.search(r"\b%s\.$" % ABBR, out[-1]):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


NUM_RX = re.compile(r"(?<![\w.])[-−+±]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s?%)?")
NUM_SKIP_CTX = re.compile(r"(table|tab\.|fig\.|figure|figs\.|section|sec\.|eq\.|eqs\.|equation|ref\.|refs\.|chapter|"
                          r"appendix|step|stage|phase|表|图|式|第|节|章)\s*$", re.I)


def norm_num(s):
    s = s.replace("−", "-").replace("±", "").replace("+", "").replace(" ", "")
    s = s.rstrip("%")
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = s.lstrip("-")
    if "." in s:
        s = s.rstrip("0").rstrip(".") if re.match(r"^\d+\.\d+$", s) else s
    return s


def numbers_in(text, for_check=False):
    """Numbers a note relies on. For checking we skip single-digit integers and labels like 'Table 3'."""
    out = []
    t = text or ""
    for m in NUM_RX.finditer(t):
        raw = m.group(0)
        pre = t[max(0, m.start() - 14):m.start()]
        if for_check:
            if NUM_SKIP_CTX.search(pre):
                continue
            n = norm_num(raw)
            if re.fullmatch(r"\d", n):
                continue
            if re.fullmatch(r"\(?\d+\)?", raw) and t[m.end():m.end() + 1] == ")" and t[m.start() - 1:m.start()] == "(":
                continue  # "(3)" equation / list label
        out.append(norm_num(raw))
    return out


EN_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                       "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
EN_NUM.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
               "hundred": 100, "thousand": 1000, "dozen": 12, "single": 1, "double": 2, "twice": 2, "triple": 3})
ZH_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "百": 100,
          "千": 1000, "万": 10000}


def text_numbers(text):
    t = (text or "").replace("−", "-")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"(?<=\d) (?=\d{3}\b)", "", t)  # thin-space thousands: "203 000"
    out = set(norm_num(m.group(0)) for m in NUM_RX.finditer(t))
    for w in re.findall(r"[A-Za-z]+", t):
        v = EN_NUM.get(w.lower())
        if v is not None:
            out.add(str(v))
    for ch in re.findall(r"[一二两三四五六七八九十百千]", t):
        out.add(str(ZH_NUM[ch]))
    for m in re.finditer(r"([一二两三四五六七八九])十([一二三四五六七八九]?)|十([一二三四五六七八九])", t):
        if m.group(3):
            out.add(str(10 + ZH_NUM[m.group(3)]))
        else:
            out.add(str(ZH_NUM[m.group(1)] * 10 + (ZH_NUM[m.group(2)] if m.group(2) else 0)))
    return out


WORD_RX = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}|[一-鿿]{2}|\d+(?:\.\d+)?")
STOP = set("the and for with that this from are was were has have been its their our which into than then also "
           "these those such can using use used based between over under more most other each both all not".split())


def toks(text):
    out = set()
    for w in WORD_RX.findall((text or "").lower()):
        if w in STOP:
            continue
        if re.match(r"[一-鿿]{2}", w):
            out.add(w)
        else:
            out.add(w[:6])
    return out


def clip(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > n * 0.6 else cut) + " …"


def quote_from(sentence, n=300):
    """A verbatim prefix of a sentence (no ellipsis added, so it still matches the source)."""
    s = re.sub(r"\s+", " ", sentence or "").strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    sp = cut.rfind(" ")
    return cut[:sp] if sp > n * 0.6 else cut


# ---------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------

def load_state(path=STATE):
    if not os.path.isfile(path):
        sys.exit("state file %s missing: run run_case.py first" % path)
    st = json.load(open(path, encoding="utf-8"))
    docs = []
    for p, files in zip(st["docs"], st["files"]):
        docs.append({"doc": json.load(open(p, encoding="utf-8")), "files": files})
    if not docs:
        sys.exit("no parsed document in %s (run_case.py found no readable material)" % path)
    return st, docs


def doc_name(d):
    return os.path.basename(d["source"]["file"])


def pick_doc(docs, name):
    if not name:
        return docs[0]
    for x in docs:
        if doc_name(x["doc"]) == name or os.path.splitext(doc_name(x["doc"]))[0] == name:
            return x
    sys.exit("no parsed document named %s; have: %s" % (name, [doc_name(x["doc"]) for x in docs]))


class Paper:
    """Section tree + block index of one parsed document."""

    def __init__(self, d):
        self.d = d
        self.name = doc_name(d)
        self.blocks = {b["id"]: b for b in d["blocks"]}
        self.order = [b["id"] for b in d["blocks"]]
        self.secs = OrderedDict((s["id"], dict(s)) for s in d.get("sections", []))
        for s in self.secs.values():
            s["role"] = role_of(s.get("title"))
            s["children"] = []
        for s in self.secs.values():
            p = s.get("parent")
            if p in self.secs:
                self.secs[p]["children"].append(s["id"])
        # top-level ancestor of each section; children of appendix/refs inherit the role
        for s in self.secs.values():
            top = s
            seen = set()
            while top.get("parent") in self.secs and top["id"] not in seen:
                seen.add(top["id"])
                top = self.secs[top["parent"]]
            s["top"] = top["id"]
            if top["role"] in ("appendix", "references", "acknowledgements"):
                s["role"] = top["role"]
        # top-level sections after the reference list are appendices / supplementary material
        after_refs = False
        for s in self.secs.values():
            if s["top"] != s["id"]:
                continue
            if s["role"] == "references":
                after_refs = True
            elif after_refs and s["role"] not in ("acknowledgements",):
                s["role"] = "appendix"
                s["after_references"] = True
        for s in self.secs.values():
            if s["top"] != s["id"] and self.secs[s["top"]].get("after_references"):
                s["role"] = "appendix"
        self.sec_blocks = OrderedDict((sid, []) for sid in self.secs)
        self.front = []
        for b in d["blocks"]:
            sid = b.get("section")
            if sid in self.sec_blocks:
                self.sec_blocks[sid].append(b)
            else:
                self.front.append(b)
        # abstract outside any section (common in journals): pseudo section
        self.abstract_blocks = [b for b in d["blocks"] if b["type"] == "abstract"]
        has_abs_sec = any(s["role"] == "abstract" for s in self.secs.values())
        if self.abstract_blocks and not has_abs_sec:
            sid = "front-abstract"
            ab = [b for b in self.front if b["type"] == "abstract"]
            if ab:
                self.secs[sid] = {"id": sid, "level": 1, "number": None, "title": "Abstract", "page": ab[0]["page"],
                                  "block": ab[0]["id"], "parent": None, "role": "abstract", "children": [],
                                  "top": sid, "pseudo": True}
                self.secs.move_to_end(sid, last=False)
                self.sec_blocks[sid] = ab
                self.sec_blocks.move_to_end(sid, last=False)
        self.tables = {t["id"]: t for t in d.get("tables", [])}
        self.figures = {f["id"]: f for f in d.get("figures", [])}
        self.eqs = {e["id"]: e for e in d.get("equations", [])}

    # all blocks of a section subtree in reading order
    def subtree(self, sid):
        ids = {sid}
        stack = [sid]
        while stack:
            x = stack.pop()
            for c in self.secs.get(x, {}).get("children", []):
                if c not in ids:
                    ids.add(c)
                    stack.append(c)
        return ids

    def top_sections(self):
        return [s for s in self.secs.values() if s["top"] == s["id"]]

    def content_tops(self):
        """Top-level sections that a faithful note must cover."""
        out = []
        for s in self.top_sections():
            if s["role"] in SKIP_ROLES or s["role"] in ("appendix", "abstract"):
                continue  # the abstract is covered by summary + card
            n_text = sum(1 for sid in self.subtree(s["id"]) for b in self.sec_blocks.get(sid, [])
                         if b["type"] in TEXT_TYPES and len(b.get("text", "")) > 40)
            if n_text == 0 and not s["children"]:
                continue
            out.append(s)
        return out

    def section_of_block(self, bid):
        b = self.blocks.get(bid)
        if not b:
            return None
        if b.get("section") in self.secs:
            return b["section"]
        if b["type"] == "abstract" and "front-abstract" in self.secs:
            return "front-abstract"
        return None

    def label(self, sid):
        s = self.secs.get(sid)
        if not s:
            return sid or "-"
        return ("%s %s" % (s.get("number") or "", s.get("title") or "")).strip()

    def page_range(self, sid):
        pages = [b["page"] for x in self.subtree(sid) for b in self.sec_blocks.get(x, [])]
        if not pages:
            return str(self.secs[sid].get("page"))
        a, z = min(pages), max(pages)
        return str(a) if a == z else "%d-%d" % (a, z)

    def object_text(self, oid):
        """Text of a block / table / figure / equation id, including table cells."""
        if oid in self.tables:
            t = self.tables[oid]
            cells = [c.get("text", "") for r in t.get("grid", []) for c in r.get("cells", [])]
            return (t.get("caption") or {}).get("text", "") + "\n" + " | ".join(cells)
        if oid in self.figures:
            f = self.figures[oid]
            return (f.get("caption") or {}).get("text", "") + " " + " ".join(f.get("text_inside") or [])
        if oid in self.eqs:
            return self.eqs[oid].get("text", "")
        b = self.blocks.get(oid)
        return b.get("text", "") if b else ""

    def table_rows(self, tid):
        t = self.tables.get(tid) or {}
        rows = []
        for r in t.get("grid", []):
            cells = [c.get("text", "") for c in r.get("cells", []) if c.get("text")]
            if cells:
                rows.append(" | ".join(cells))
        return rows

    def locate(self, oid):
        """(page, bbox, block id, section id) for a block or object id."""
        for coll in (self.tables, self.figures, self.eqs):
            if oid in coll:
                o = coll[oid]
                return o.get("page"), o.get("bbox"), o.get("block") or oid, self.section_of_block(o.get("block"))
        b = self.blocks.get(oid)
        if b:
            return b["page"], b["bbox"], b["id"], self.section_of_block(b["id"])
        for r in self.d.get("references", []):
            if r.get("id") == oid:
                return r.get("page"), r.get("bbox"), r.get("block") or oid, self.section_of_block(r.get("block"))
        return None, None, None, None


# ---------------------------------------------------------------------------
# brief
# ---------------------------------------------------------------------------

def acronyms(P):
    out = OrderedDict()
    rx_en = re.compile(r"((?:[A-Za-z][\w\-]*\s+){0,7}[A-Za-z][\w\-]*)\s*\(([A-Z][A-Za-z0-9\-]{1,10}?s?)\)")
    rx_zh = re.compile(r"([一-鿿A-Za-z\-\s]{2,30}?)[（(]([A-Za-z][A-Za-z0-9\-]{1,10})[）)]")
    for bid in P.order:
        b = P.blocks[bid]
        if b["type"] not in TEXT_TYPES + ("title",):
            continue
        t = b.get("text", "")
        for m in rx_en.finditer(t):
            ab = m.group(2)
            core = ab[:-1] if ab.endswith("s") and ab[:-1].isupper() else ab
            letters = [c for c in core if c.isalpha()]
            words = re.findall(r"[A-Za-z][\w\-]*", m.group(1))
            if len(letters) < 2 or sum(1 for c in letters if c.isupper()) < 2:
                continue
            # long form = shortest tail of words whose initials cover the acronym letters in order
            best = None
            for k in range(1, len(words) + 1):
                tail = words[-k:]
                init = "".join(w[0] for w in tail).lower()
                joined = "".join(tail).lower()
                if init[0] == letters[0].lower() and _subseq(letters, joined):
                    best = tail
                    break
            if not best or core in out:
                continue
            out[core] = {"abbr": core, "long": " ".join(best), "block": bid, "page": b["page"]}
        for m in rx_zh.finditer(t):
            ab = m.group(2)
            lf = m.group(1).strip()
            if ab in out or not re.search(r"[一-鿿]", lf):
                continue
            out[ab] = {"abbr": ab, "long": lf[-14:], "block": bid, "page": b["page"]}
    return list(out.values())


def _subseq(letters, s):
    i = 0
    for c in letters:
        i = s.find(c.lower(), i)
        if i < 0:
            return False
        i += 1
    return True


def card_candidates(P, per_field=4):
    res = OrderedDict((f, []) for f in CUES)
    for f, rx in CUES.items():
        crx = re.compile(rx, re.I)
        scored = []
        for sid, blocks in P.sec_blocks.items():
            s = P.secs[sid]
            if s["role"] in SKIP_ROLES:
                continue
            prior = ROLE_PRIOR.get(f, {}).get(s["role"], 0)
            for b in blocks:
                if b["type"] not in TEXT_TYPES:
                    continue
                for i, sent in enumerate(sentences(b.get("text", ""))):
                    hits = len(crx.findall(sent))
                    if not hits and not (prior >= 4 and i == 0):
                        continue  # in a section named after the field, the first sentence of each paragraph counts
                    sc = hits + prior * 1.5 + (0.5 if numbers_in(sent, True) and f == "key_findings" else 0)
                    if f == "research_question" and s["role"] in ("introduction",) and i < 3:
                        sc += 0.5
                    scored.append((sc, P.order.index(b["id"]), b["id"], sent))
        scored.sort(key=lambda x: (-x[0], x[1]))
        seen = set()
        for sc, _o, bid, sent in scored:
            if bid in seen:
                continue
            seen.add(bid)
            res[f].append({"block": bid, "page": P.blocks[bid]["page"], "section": P.section_of_block(bid),
                           "sentence": sent})
            if len(res[f]) >= per_field:
                break
    return res


def key_sentences(text, k):
    ss = sentences(text)
    if not ss:
        return []
    if k <= 0:
        return [ss[0]]
    picked = [0]
    cue = re.compile("|".join("(?:%s)" % v for v in CUES.values()), re.I)
    scored = []
    for i, s in enumerate(ss[1:], 1):
        sc = 2 * len(numbers_in(s, True)) + len(cue.findall(s))
        if sc:
            scored.append((sc, i))
    for sc, i in sorted(scored, reverse=True)[:k]:
        picked.append(i)
    if len(ss) > 1 and (len(ss) - 1) not in picked and k >= 2:
        picked.append(len(ss) - 1)  # last sentence often carries the paragraph's conclusion
    return [ss[i] for i in sorted(set(picked))]


def skeleton(P, docs_all):
    secs = []
    for s in P.secs.values():
        blocks = [b for b in P.sec_blocks.get(s["id"], []) if b["type"] in TEXT_TYPES]
        secs.append({"section": s["id"], "number": s.get("number"), "title": s.get("title"), "level": s.get("level"),
                     "parent": s.get("parent"), "top": s["top"], "role": s["role"], "pages": P.page_range(s["id"]),
                     "heading_block": s.get("block"), "paragraph_blocks": [b["id"] for b in blocks],
                     "must_cover": s["id"] in [x["id"] for x in P.content_tops()]})
    return {"version": VERSION, "file": P.name, "title": (P.d.get("metadata") or {}).get("title"),
            "pages": len(P.d["source"].get("pages_parsed") or []), "sections": secs,
            "tables": [{"id": t["id"], "page": t["page"], "caption": (t.get("caption") or {}).get("text", ""),
                        "rows": t.get("nrows"), "cols": t.get("ncols")} for t in P.tables.values()],
            "figures": [{"id": f["id"], "page": f["page"], "caption": (f.get("caption") or {}).get("text", "")}
                        for f in P.figures.values()],
            "equations": [{"id": e["id"], "number": e.get("number"), "page": e["page"]} for e in P.eqs.values()],
            "acronyms": acronyms(P), "card_candidates": card_candidates(P),
            "documents": [doc_name(x["doc"]) for x in docs_all]}


def _section_body(P, sid, k, full_sections):
    """Text of one section for the brief; k=None -> full paragraphs, else key sentences."""
    s = P.secs[sid]
    buf = io.StringIO()
    if s["role"] in SKIP_ROLES and not full_sections:
        buf.write("\n=== %s %s (p%s) role=%s: skipped\n" % (sid, P.label(sid), P.page_range(sid), s["role"]))
        return buf.getvalue()
    buf.write("\n=== %s %s (p%s) role=%s\n" % (sid, P.label(sid), P.page_range(sid), s["role"]))
    for b in P.sec_blocks.get(sid, []):
        t = b["type"]
        if t in ("heading", "reference", "empty"):
            continue
        if t == "equation":
            e = next((e for e in P.eqs.values() if e.get("block") == b["id"]), None)
            buf.write("[%s = %s %s] %s\n" % (b["id"], (e or {}).get("id", "eq"), (e or {}).get("number") or "",
                                              clip(b.get("text", ""), 120 if k is None else 60)))
            continue
        if t in ("table", "figure"):
            o = next((o for o in list(P.tables.values()) + list(P.figures.values()) if o.get("block") == b["id"]), None)
            if o:
                buf.write("[%s = %s] %s\n" % (b["id"], o["id"], clip((o.get("caption") or {}).get("text", ""), 200)))
            continue
        if t == "footnote":
            if k is None or k >= 2:
                buf.write("[%s footnote] %s\n" % (b["id"], clip(b.get("text", ""), 200)))
            continue
        if t not in TEXT_TYPES:
            continue
        text = b.get("text", "")
        if k is None or t == "abstract" or s["role"] == "abstract" or full_sections:
            buf.write("[%s p%d] %s\n" % (b["id"], b["page"], re.sub(r"\s+", " ", text).strip()))
        else:
            ks = key_sentences(text, k)
            lim = 260 if k >= 2 else 200
            buf.write("[%s p%d] %s\n" % (b["id"], b["page"], " ‖ ".join(clip(x, lim) for x in ks)))
    return buf.getvalue()


def render_brief(P, sk, part_chars, max_parts, only=None):
    """Return (parts, level). Part 1 starts with the header; the last part ends with tables/candidates."""
    md = P.d.get("metadata") or {}
    out = io.StringIO()
    w = out.write
    w("PAPER %s | %s | %d pages | lang %s\n" % (P.name, md.get("title") or "(title not detected)",
                                                 sk["pages"], C._lang_of([{"doc": P.d}]) or "?"))
    au = md.get("authors") or []
    if au:
        names = [a.get("name") if isinstance(a, dict) else str(a) for a in au][:12]
        w("AUTHORS %s\n" % "; ".join(n for n in names if n))
    if md.get("keywords"):
        w("KEYWORDS %s\n" % md.get("keywords"))
    if len(sk["documents"]) > 1:
        w("OTHER DOCUMENTS (use --doc NAME): %s\n" % [x for x in sk["documents"] if x != P.name])
    w("\nSECTION TREE (ids for notes.json \"section\"; * = must be covered by section notes)\n")
    for s in sk["sections"]:
        ind = "  " * max(0, (s["level"] or 1) - 1)
        w("%s%s %s %s  p%s  role=%s  paragraphs=%d\n" % (
            ind, "*" if s["must_cover"] else " ", s["section"], P.label(s["section"]), s["pages"], s["role"],
            len(s["paragraph_blocks"])))
    head = out.getvalue()
    out2 = io.StringIO()
    w2 = out2.write
    if sk["tables"]:
        w2("\nTABLES (python3 %s/query.py table N prints the cells)\n" % HERE)
        for t in sk["tables"]:
            w2("  %s p%s %sx%s  %s\n" % (t["id"], t["page"], t["rows"], t["cols"], clip(t["caption"], 150)))
    if sk["figures"]:
        w2("FIGURES\n")
        for f in sk["figures"]:
            w2("  %s p%s  %s\n" % (f["id"], f["page"], clip(f["caption"], 150)))
    if sk["equations"]:
        w2("EQUATIONS %d: %s\n" % (len(sk["equations"]), ", ".join("%s%s p%s" % (e["id"], e["number"] or "", e["page"])
                                                                    for e in sk["equations"][:30])))
    w2("\nCARD CANDIDATES (automatic keyword hits -- starting points, not answers; check the context)\n")
    for f, items in sk["card_candidates"].items():
        for it in items[:3]:
            w2("  %-17s [%s p%s %s] %s\n" % (f, it["block"], it["page"], it["section"] or "-", clip(it["sentence"], 170)))
    if sk["acronyms"]:
        w2("ACRONYMS (first definition): %s\n" % "; ".join("%s=%s [%s]" % (a["abbr"], a["long"], a["block"])
                                                          for a in sk["acronyms"][:40]))
    tail = out2.getvalue()
    targets = [sid for sid in P.secs if (only is None or sid in only)]
    budget = part_chars * max_parts - len(head) - len(tail)
    level, chunks = None, []
    for k in (None, 3, 2, 1, 0):
        chunks = [_section_body(P, sid, k, bool(only)) for sid in targets]
        level = k
        if only or sum(len(c) for c in chunks) <= budget:
            break
    # pack sections into parts
    parts, cur = [], head if not only else ""
    for c in chunks:
        while len(c) > part_chars:  # one huge section: split on block lines
            cut = c.rfind("\n[", 0, part_chars - len(cur)) if len(cur) < part_chars else -1
            if cut <= 0:
                if cur:
                    parts.append(cur)
                    cur = ""
                    continue
                cut = part_chars
            cur += c[:cut]
            parts.append(cur)
            cur, c = "", "\n(continued)" + c[cut:]
        if len(cur) + len(c) > part_chars and cur:
            parts.append(cur)
            cur = ""
        cur += c
    if not only:
        if len(cur) + len(tail) > part_chars and cur:
            parts.append(cur)
            cur = ""
        cur += tail
    if cur:
        parts.append(cur)
    return parts, level


def cmd_brief(a):
    st, docs = load_state(a.state)
    x = pick_doc(docs, a.doc)
    P = Paper(x["doc"])
    sk = skeleton(P, docs)
    os.makedirs(WORK, exist_ok=True)
    stem = "" if (len(docs) == 1 or not a.doc) else "." + os.path.splitext(P.name)[0]
    skp = os.path.join(WORK, "notes_skeleton%s.json" % stem)
    with open(skp, "w", encoding="utf-8") as fh:
        json.dump(sk, fh, ensure_ascii=False, indent=1)
    only = None
    if a.section:
        only = []
        for wnt in [s.strip() for s in a.section.split(",") if s.strip()]:
            sid = wnt if wnt in P.secs else next((s["id"] for s in P.secs.values()
                                                  if (s.get("number") or "") == wnt or (s.get("title") or "").lower() == wnt.lower()), None)
            if not sid:
                sys.exit("no section %s; see the SECTION TREE in notes.py brief" % wnt)
            only += [y for y in P.secs if y in P.subtree(sid) and y not in only]
    parts, level = render_brief(P, sk, a.part_chars, a.max_parts, only)
    n = len(parts)
    for i, p in enumerate(parts, 1):
        with open(os.path.join(WORK, "brief%s_part%d.txt" % (stem, i)), "w", encoding="utf-8") as fh:
            fh.write(p)
    k = max(1, min(a.part, n))
    print(parts[k - 1])
    lv = "full paragraph text" if level is None else ("key sentences per paragraph (k=%s); full text of a section: "
                                                      "notes.py brief --section <id>" % level)
    print("\n[brief part %d of %d | %s]" % (k, n, lv))
    if k < n:
        print("NEXT: python3 %s/notes.py brief --part %d%s   (read every part before writing notes)" % (
            HERE, k + 1, (" --doc " + P.name) if stem else ""))
    elif not only:
        must = [s["section"] for s in sk["sections"] if s["must_cover"]]
        print("skeleton -> %s" % skp)
        print("NEXT: write %s/notes.json: card fields + one entry per * section (%s) + knowledge points; every item "
              "\"anchors\": [block ids] from the brief (quotes optional: build picks and verifies them). Then run "
              "python3 %s/notes.py build" % (WORK, ", ".join(must), HERE))


# ---------------------------------------------------------------------------
# build / check
# ---------------------------------------------------------------------------

class Checker:
    def __init__(self):
        self.checks, self.reviews, self.fixes = [], [], []

    def check(self, msg):
        self.checks.append(msg)

    def review(self, msg):
        self.reviews.append(msg)

    def fix(self, msg):
        self.fixes.append(msg)


def as_items(v):
    """Card field value -> list of {text, anchors, ...}."""
    if v is None:
        return []
    if isinstance(v, str):
        return [{"text": v}]
    if isinstance(v, dict):
        if "text" in v or "anchors" in v or "points" in v:
            return [v]
        return [{"text": json.dumps(v, ensure_ascii=False)}]
    if isinstance(v, list):
        out = []
        for x in v:
            out += as_items(x)
        return out
    return [{"text": str(v)}]


def norm_anchor(a):
    if isinstance(a, str):
        return {"block": a.strip()}
    if isinstance(a, dict):
        a = dict(a)
        if "block" not in a:
            for k in ("id", "block_id", "anchor", "loc", "locator", "ref"):
                if k in a:
                    a["block"] = a.pop(k)
                    break
        return a
    return {"block": str(a)}


def item_anchors(it):
    raw = it.get("anchors")
    if raw is None:
        raw = it.get("anchor") or it.get("evidence") or it.get("source") or it.get("sources") or []
    if not isinstance(raw, list):
        raw = [raw]
    out = []
    for a in raw:
        a = norm_anchor(a)
        if a.get("block"):
            a["block"] = re.sub(r"^\[|\]$", "", str(a["block"]).strip())
            m = re.match(r"^(p\d+-b\d+)", a["block"])
            if m and m.group(1) != a["block"] and not re.match(r"^(table|figure|eq|ref)-", a["block"]):
                a["block"] = m.group(1)
            out.append(a)
    return out


def item_text(it):
    t = it.get("text")
    if t is None:
        for k in ("note", "summary", "content", "value", "definition", "point", "finding"):
            if it.get(k):
                t = it[k]
                break
    if isinstance(t, (list, dict)):
        t = json.dumps(t, ensure_ascii=False)
    return (t or "").strip()


class Builder:
    def __init__(self, st, docs, ck):
        self.st, self.docs, self.ck = st, docs, ck
        self.papers = {doc_name(x["doc"]): Paper(x["doc"]) for x in docs}
        self.default = next(iter(self.papers))
        self.n_anchor = self.n_verified = self.n_auto_quote = 0
        self.n_num = self.n_num_ok = 0
        self.records = []

    def paper(self, name):
        if name and name in self.papers:
            return self.papers[name]
        if name:
            for k in self.papers:
                if os.path.splitext(k)[0] == os.path.splitext(os.path.basename(name))[0]:
                    return self.papers[k]
        return self.papers[self.default]

    def resolve(self, P, a, note_text, where):
        """Fill page/bbox/section/quote for one anchor and verify it."""
        self.n_anchor += 1
        bid = a["block"]
        page, bbox, base, sid = P.locate(bid)
        if page is None:
            # maybe the anchor is in another document
            for Q in self.papers.values():
                if Q is not P and Q.locate(bid)[0] is not None:
                    P = Q
                    page, bbox, base, sid = Q.locate(bid)
                    a["file"] = Q.name
                    break
        if page is None:
            self.ck.check("%s: anchor %s not found in document.json (use block ids from notes.py brief)" % (where, bid))
            a["resolved"] = False
            return a, P
        a.update({"page": page, "bbox": bbox, "section": sid, "section_title": P.label(sid) if sid else None})
        if len(self.papers) > 1:
            a["file"] = P.name
        src = P.object_text(bid)
        if bid in P.tables:
            # quote candidates for a table: its caption sentence(s) and each body row
            cap = (P.tables[bid].get("caption") or {}).get("text", "")
            src = "\n".join(sentences(cap) + P.table_rows(bid))
        q = a.get("quote")
        if q:
            v = C.verify_quote([{"doc": P.d}], q, block_id=bid, page=page)
            a["quote_check"] = {k: v.get(k) for k in ("verified", "match", "how", "block", "page")}
            if v.get("verified"):
                self.n_verified += 1
                if len(q) < 80 and v.get("block") in (base, bid):
                    full = self.expand_quote(src, q)
                    if full and len(full) > len(q) + 5:
                        a["key_phrase"] = q
                        a["quote"] = full
                if v.get("block") not in (base, bid) and "cited" not in v.get("how", "") and \
                        "found in the cited block" not in v.get("how", ""):
                    self.ck.review("%s: quote found in %s, not in the cited %s" % (where, v.get("block"), bid))
            else:
                best = self.best_sentence(src, note_text)
                self.ck.fix("%s: quote not found verbatim in %s, replaced by the closest source sentence" % (where, bid))
                a["quote_agent"] = q
                a["quote"] = best
                a["quote_check"] = {"verified": bool(best), "match": "auto", "how": "auto-selected from the cited block"}
                if best:
                    self.n_verified += 1
                    self.n_auto_quote += 1
        else:
            best, how = self.best_sentence(src, note_text, with_how=True)
            if best:
                a["quote"] = best
                a["quote_check"] = {"verified": True, "match": "auto", "how": how}
                self.n_verified += 1
                self.n_auto_quote += 1
                if how.startswith("auto: no"):
                    self.n_weak = getattr(self, "n_weak", 0) + 1
            else:
                a["quote_check"] = {"verified": False, "how": "cited object has no text"}
        a["resolved"] = True
        return a, P

    @staticmethod
    def best_sentence(src, note_text, with_how=False):
        table = "\n" in src
        if table:  # table: one candidate per line (caption sentences, rows)
            ss = [x.strip() for x in src.split("\n") if len(x.strip()) > 2]
        else:
            ss = [s for s in sentences(src) if len(s) > 8] or ([src] if src.strip() else [])
        if not ss:
            return (None, "no text") if with_how else None
        nt, nn = toks(note_text), set(numbers_in(note_text))

        def score(x):
            return len(nt & toks(x)) + 3 * len(nn & text_numbers(x))
        if table:
            rows = [x for x in ss if " | " in x]
            hit = [x for x in rows if nn & text_numbers(x)]
            if hit:
                hit.sort(key=lambda x: (-len(nn & text_numbers(x)), -len(nt & toks(x))))
                chosen, got = [], set()
                for x in hit:
                    new = (nn & text_numbers(x)) - got
                    if new or not chosen:
                        chosen.append(x)
                        got |= nn & text_numbers(x)
                    if len(chosen) == 3 or got >= nn:
                        break
                chosen.sort(key=ss.index)
                q = " || ".join(chosen)
                how = "auto: table row(s) whose cells contain the note's numbers"
                return (q, how) if with_how else q
        sc = [score(x) for x in ss]
        i = max(range(len(ss)), key=lambda j: (sc[j], -j))
        how = "auto-selected verbatim from the cited block"
        if sc[i] == 0:
            i = 0
            how = "auto: no word/number overlap with the note, first sentence of the cited block used -- check the anchor"
            q = quote_from(ss[0])
            return (q, how) if with_how else q
        q = ss[i]
        if not table:
            # a neighbour sentence that carries note numbers/words the best one lacks -> quote both
            covered = (nt & toks(q)) | {"#" + n for n in nn & text_numbers(q)}
            for j in (i + 1, i - 1):
                if 0 <= j < len(ss):
                    extra = ((nt & toks(ss[j])) | {"#" + n for n in nn & text_numbers(ss[j])}) - covered
                    if any(e.startswith("#") for e in extra) or len(extra) >= 2:
                        q = (ss[j] + " " + q) if j < i else (q + " " + ss[j])
                        break
        q = quote_from(q, 420)
        return (q, how) if with_how else q

    @staticmethod
    def expand_quote(src, quote):
        """A short verified key phrase -> the full sentence of the source that contains it."""
        qn = re.sub(r"\s+", " ", quote).strip().lower()
        for x in ([y.strip() for y in src.split("\n")] if "\n" in src else sentences(src)):
            if qn and qn in re.sub(r"\s+", " ", x).lower():
                return quote_from(x, 420)
        return None

    def check_numbers(self, P, text, anchors, where):
        nums = [n for n in numbers_in(text, for_check=True)]
        if not nums:
            return []
        pool = set()
        for a in anchors:
            if a.get("resolved"):
                Q = self.paper(a.get("file")) if a.get("file") else P
                pool |= text_numbers(Q.object_text(a["block"]))
                pool |= text_numbers(Q.object_text(a.get("block")))
        missing = []
        for n in dict.fromkeys(nums):
            self.n_num += 1
            if n in pool or (n.isdigit() and any(p.startswith(n + ".") or p == n for p in pool)):
                self.n_num_ok += 1
                continue
            # where does it occur? suggest the block
            hits = [bid for bid in P.order if n in text_numbers(P.blocks[bid].get("text", ""))]
            hits += [tid for tid in P.tables if n in text_numbers(P.object_text(tid))]
            missing.append(n)
            if hits:
                self.ck.check("%s: number %s is not in its anchors %s; it occurs in %s -- add that anchor or fix "
                              "the number" % (where, n, [a["block"] for a in anchors] or "(none)", hits[:4]))
            else:
                self.ck.check("%s: number %s does not occur anywhere in the parsed text -- write numbers exactly as the "
                              "paper does (no unit conversion such as 4.5 million -> 450万; add the converted form in "
                              "brackets after the original if needed), or remove it" % (where, n))
        return missing

    def item(self, P, it, kind, where, field=None, section=None):
        it = dict(it) if isinstance(it, dict) else {"text": str(it)}
        text = item_text(it)
        nr = bool(NOT_REPORTED_RX.match(text)) or it.get("not_reported") is True
        anchors = item_anchors(it)
        if it.get("quote") and anchors and not any(x.get("quote") for x in anchors):
            anchors[0]["quote"] = it["quote"]
        out_anchors = []
        for a in anchors:
            a, _Q = self.resolve(P, a, text, where)
            out_anchors.append(a)
        if not out_anchors and not nr:
            self.ck.check("%s: no anchors -- every note item needs at least one block id (or state 'not reported')" % where)
        if section and P.secs.get(section):
            sub = P.subtree(section)
            off = [a["block"] for a in out_anchors if a.get("resolved") and a.get("section") not in sub and
                   not a.get("file")]
            if off and len(off) == len([a for a in out_anchors if a.get("resolved")]):
                self.ck.review("%s: all anchors %s lie outside section %s (%s)" % (where, off, section, P.label(section)))
        missing = [] if nr else self.check_numbers(P, text, out_anchors, where)
        rec = OrderedDict()
        rec["text"] = text
        for k, v in it.items():
            if k not in ("text", "anchors", "anchor", "evidence", "source", "sources"):
                rec[k] = v
        rec["anchors"] = out_anchors
        if nr:
            rec["not_reported"] = True
        if missing:
            rec["unverified_numbers"] = missing
        self.records.append({"kind": kind, "field": field, "section": section, "where": where, "rec": rec, "paper": P.name})
        return rec

    def build_paper(self, raw, P):
        n = OrderedDict()
        md = P.d.get("metadata") or {}
        paper = OrderedDict([("file", P.name), ("title", md.get("title")),
                             ("authors", [a.get("name") if isinstance(a, dict) else a for a in (md.get("authors") or [])]),
                             ("pages", len(P.d["source"].get("pages_parsed") or []))])
        if isinstance(raw.get("paper"), dict):
            paper.update(raw["paper"])
        n["paper"] = paper
        if raw.get("summary"):
            s = raw["summary"]
            n["summary"] = self.item(P, s if isinstance(s, dict) else {"text": s}, "summary", "summary")
        # card
        card_raw = raw.get("card") or {}
        if not isinstance(card_raw, dict):
            self.ck.check("card must be an object {field: text or [items]}")
            card_raw = {}
        alias = {"question": "research_question", "problem": "research_question", "research_questions": "research_question",
                 "objective": "research_question", "data_materials": "data", "dataset": "data", "datasets": "data",
                 "materials": "data", "method": "methods", "findings": "key_findings", "results": "key_findings",
                 "main_findings": "key_findings", "conclusions": "conclusion", "limitation": "limitations",
                 "future": "future_work", "future_directions": "future_work", "contribution": "contributions"}
        card = OrderedDict()
        for k, v in card_raw.items():
            kk = alias.get(k, k)
            items = [self.item(P, it, "card", "card.%s[%d]" % (kk, i), field=kk) for i, it in enumerate(as_items(v))]
            card.setdefault(kk, []).extend(items)
        for f in CARD_REQUIRED:
            if not card.get(f):
                self.ck.check("card.%s missing: give it with anchors, or {\"text\": \"not reported\", \"why\": ...} if "
                              "the paper does not report it" % f)
        n["card"] = card
        # sections
        secs = []
        raw_secs = raw.get("sections") or raw.get("section_notes") or []
        if isinstance(raw_secs, dict):
            raw_secs = [dict(v, section=k) if isinstance(v, dict) else {"section": k, "points": v} for k, v in raw_secs.items()]
        covered = set()
        for i, s in enumerate(raw_secs):
            if not isinstance(s, dict):
                self.ck.check("sections[%d] must be an object" % i)
                continue
            sid = str(s.get("section") or s.get("id") or "")
            if sid not in P.secs:
                alt = next((x["id"] for x in P.secs.values() if sid and ((x.get("number") or "") == sid or
                            (x.get("title") or "").lower() == sid.lower() or P.label(x["id"]).lower() == sid.lower())), None)
                if alt:
                    sid = alt
                else:
                    self.ck.check("sections[%d]: unknown section id '%s' (use ids from the SECTION TREE)" % (i, sid))
            entry = OrderedDict([("section", sid), ("number", P.secs.get(sid, {}).get("number")),
                                 ("title", P.secs.get(sid, {}).get("title")),
                                 ("pages", P.page_range(sid) if sid in P.secs else None)])
            if sid in P.secs:
                covered |= {sid, P.secs[sid]["top"]}
            for k in ("purpose", "role_in_argument", "link_to_next", "link_to_previous"):
                if s.get(k):
                    entry[k] = s[k] if isinstance(s[k], str) else json.dumps(s[k], ensure_ascii=False)
            pts = s.get("points") or s.get("notes") or s.get("items") or []
            if isinstance(pts, (str, dict)):
                pts = [pts]
            if not pts and s.get("summary"):
                pts = [{"text": s["summary"], "anchors": s.get("anchors") or []}]
            if not pts:
                self.ck.check("sections[%d] (%s) has no points" % (i, sid))
            entry["points"] = [self.item(P, p if isinstance(p, dict) else {"text": p}, "section_point",
                                         "sections[%s].points[%d]" % (sid, j), section=sid) for j, p in enumerate(pts)]
            secs.append(entry)
        # order must follow the paper
        pos = {sid: i for i, sid in enumerate(P.secs)}
        seq = [pos[e["section"]] for e in secs if e["section"] in pos]
        if seq != sorted(seq):
            secs.sort(key=lambda e: pos.get(e["section"], 1e9))
            self.ck.fix("section notes re-ordered to follow the paper's section order")
        must = P.content_tops()
        miss = [s for s in must if s["id"] not in covered and not (P.subtree(s["id"]) & covered)]
        for s in miss:
            self.ck.check("section %s (%s, p%s) has no section note -- add one (or explain why in uncertainties)" % (
                s["id"], P.label(s["id"]), P.page_range(s["id"])))
        n["sections"] = secs
        n["coverage"] = {"must_cover": [s["id"] for s in must], "covered": [s["id"] for s in must if s not in miss],
                         "missing": [s["id"] for s in miss]}
        # knowledge points
        kn = []
        seen = {}
        for i, k in enumerate(raw.get("knowledge") or raw.get("knowledge_points") or []):
            if isinstance(k, str):
                k = {"term": k}
            if not isinstance(k, dict):
                continue
            term = (k.get("term") or k.get("name") or k.get("concept") or "").strip()
            if not term:
                self.ck.check("knowledge[%d] has no term" % i)
                continue
            key = re.sub(r"[\s\-_]+", " ", term.lower())
            for al in [term] + list(k.get("aliases") or []):
                ak = re.sub(r"[\s\-_]+", " ", str(al).lower())
                if ak in seen and seen[ak] != i:
                    self.ck.check("knowledge[%d] '%s' duplicates knowledge[%d] (same term/alias '%s'): merge them" % (
                        i, term, seen[ak], al))
                seen.setdefault(ak, i)
            k2 = dict(k, term=term)
            if "text" not in k2:
                k2["text"] = k.get("definition") or k.get("description") or ""
            rec = self.item(P, k2, "knowledge", "knowledge[%d] %s" % (i, term))
            rec.pop("definition", None)
            rec["definition"] = rec.pop("text")
            rec["term"] = term
            kn.append(rec)
        n["knowledge"] = kn
        for k in ("not_reported", "uncertainties", "conflicts"):
            v = raw.get(k)
            if v:
                n[k] = v if isinstance(v, list) else [v]
        return n


def load_notes(path):
    parts = []
    files = [path] if os.path.isfile(path) else []
    base, ext = os.path.splitext(path)
    files += sorted(f for f in glob.glob(base + "-*" + ext) + glob.glob(base + ".part*" + ext)
                    if f != path and "skeleton" not in os.path.basename(f))
    if not files:
        sys.exit("no notes file %s: write it first (see SKILL.md step 3)" % path)
    errs = []
    for f in files:
        try:
            parts.append(json.load(open(f, encoding="utf-8")))
        except Exception as e:
            errs.append("%s is not valid JSON: %s" % (f, e))
    if errs and not parts:
        sys.exit("\n".join("CHECK: " + e for e in errs))
    merged = OrderedDict()
    for p in parts:
        if not isinstance(p, dict):
            errs.append("a notes file must be a JSON object")
            continue
        for k, v in p.items():
            if k not in merged:
                merged[k] = v
            elif isinstance(merged[k], list) and isinstance(v, list):
                merged[k] = merged[k] + v
            elif isinstance(merged[k], dict) and isinstance(v, dict):
                merged[k] = OrderedDict(list(merged[k].items()) + list(v.items()))
            else:
                merged[k] = v
    return merged, files, errs


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------

def anchor_str(a, with_quote=True):
    if not a.get("resolved"):
        return "[%s ?]" % a.get("block")
    s = "%sp%s·%s" % ((a["file"] + " ") if a.get("file") else "", a.get("page"), a["block"])
    if with_quote and a.get("quote"):
        s += " «%s»" % clip(a["quote"], 90)
    return "[" + s + "]"


def md_cell(s):
    return (s or "").replace("|", "\\|").replace("\n", " ")


def render_md(notes_list, stats, ck):
    out = io.StringIO()
    w = out.write
    for n in notes_list:
        p = n["paper"]
        w("# 结构化阅读笔记：%s\n\n" % (p.get("title") or p["file"]))
        w("- 文件：`%s`，%s 页；作者：%s\n" % (p["file"], p.get("pages"), "; ".join(str(x) for x in (p.get("authors") or [])[:10]) or "未识别"))
        w("- 锚点格式：`p页码·块id`（块 id 对应 `parsed/document.md` 中 `<!-- 块id 页 [bbox] 类型 -->`，bbox 为 PDF pt、左上原点）；«» 内为逐字引文\n")
        w("- 生成：%s；笔记文字由 Agent 根据原文撰写，锚点、引文与数值由脚本逐条核验\n\n" % VERSION)
        if n.get("summary"):
            w("**一句话概括**：%s %s\n\n" % (n["summary"]["text"], " ".join(anchor_str(a, False) for a in n["summary"]["anchors"])))
        w("## 论文卡片\n\n| 字段 | 内容 | 来源锚点 |\n|---|---|---|\n")
        for f in CARD_FIELDS + [k for k in n["card"] if k not in CARD_FIELDS]:
            for i, it in enumerate(n["card"].get(f, [])):
                w("| %s | %s%s | %s |\n" % (CARD_LABELS.get(f, f) if i == 0 else "", md_cell(it["text"]),
                                            " ⚠未核验数值:" + ",".join(it["unverified_numbers"]) if it.get("unverified_numbers") else "",
                                            md_cell(" ".join(anchor_str(a) for a in it["anchors"])) or ("未报告" if it.get("not_reported") else "")))
        w("\n## 章节笔记（顺序与原文章节一致）\n\n")
        for s in n["sections"]:
            w("### %s %s（p%s，`%s`）\n\n" % (s.get("number") or "", s.get("title") or "", s.get("pages"), s["section"]))
            if s.get("purpose"):
                w("**本节作用**：%s\n\n" % s["purpose"])
            for pnt in s["points"]:
                w("- %s %s%s\n" % (pnt["text"], " ".join(anchor_str(a) for a in pnt["anchors"]),
                                   " ⚠未核验数值:" + ",".join(pnt["unverified_numbers"]) if pnt.get("unverified_numbers") else ""))
            if s.get("link_to_next"):
                w("\n**承接下文**：%s\n" % s["link_to_next"])
            w("\n")
        if n["knowledge"]:
            w("## 知识点\n\n| 术语 | 类型 | 定义/说明 | 别名 | 锚点 |\n|---|---|---|---|---|\n")
            for k in n["knowledge"]:
                w("| %s | %s | %s | %s | %s |\n" % (md_cell(k["term"]), md_cell(k.get("type", "")), md_cell(k.get("definition", "")),
                                                   md_cell(", ".join(map(str, k.get("aliases") or []))),
                                                   md_cell(" ".join(anchor_str(a, False) for a in k["anchors"]))))
            w("\n")
        for key, title in (("not_reported", "原文未报告"), ("uncertainties", "不确定 / 需人工确认"), ("conflicts", "材料冲突")):
            if n.get(key):
                w("## %s\n\n" % title)
                for x in n[key]:
                    w("- %s\n" % (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)))
                w("\n")
        cov = n["coverage"]
        w("## 覆盖与核验\n\n- 需覆盖章节 %d，已覆盖 %d%s\n" % (len(cov["must_cover"]), len(cov["covered"]),
                                                        ("，缺：" + ", ".join(cov["missing"])) if cov["missing"] else ""))
    w("- 锚点 %d 个，引文核验通过 %d 个（其中 %d 个由脚本从所引区块中逐字选取）\n" % (stats["anchors"], stats["verified"], stats["auto_quotes"]))
    w("- 笔记中的数值 %d 个，在所引原文中找到 %d 个\n" % (stats["numbers"], stats["numbers_ok"]))
    if ck.checks:
        w("- 未解决的问题 %d 条：\n" % len(ck.checks))
        for c in ck.checks[:30]:
            w("  - %s\n" % c)
    return out.getvalue()


# ---------------------------------------------------------------------------
# contract mapping
# ---------------------------------------------------------------------------

ZH_FIELD = (("研究问题", "research_question"), ("问题", "research_question"), ("目的", "research_question"),
            ("数据", "data"), ("材料", "data"), ("样本", "data"), ("方法", "methods"), ("发现", "key_findings"),
            ("结果", "key_findings"), ("结论", "conclusion"), ("局限", "limitations"), ("限制", "limitations"),
            ("不足", "limitations"), ("展望", "future_work"), ("未来", "future_work"), ("延伸", "future_work"),
            ("贡献", "contributions"), ("知识点", "knowledge"), ("术语", "knowledge"), ("概念", "knowledge"),
            ("章节", "sections"), ("卡片", "card"), ("笔记", "notes"), ("摘要", "summary"), ("总结", "summary"),
            ("概括", "summary"), ("证据", "evidence"), ("来源", "evidence"), ("锚点", "evidence"), ("关键词", "keywords"),
            ("不确定", "uncertainties"), ("未报告", "not_reported"), ("元数据", "paper"), ("文献信息", "paper"))


def field_key(field):
    f = str(field)
    for zh, en in ZH_FIELD:
        if zh in f:
            return en
    t = "_".join(C.field_tokens(f))
    rules = [
        (r"(^|_)(card|paper_card|note_card|structured_note)", "card"),
        (r"section|chapter|outline", "sections"),
        (r"knowledge|key_?point|concept|term|glossar|keypoint|entit", "knowledge"),
        (r"research_question|question|problem|objective|aim|purpose|motivation", "research_question"),
        (r"contribution|novelty", "contributions"),
        (r"(^|_)(data|dataset|sample|material|corpus)", "data"),
        (r"method|approach|design|procedure|condition", "methods"),
        (r"finding|result|outcome", "key_findings"),
        (r"limitation|weakness|caveat", "limitations"),
        (r"future|direction|extension|open", "future_work"),
        (r"conclusion|takeaway", "conclusion"),
        (r"summary|abstract_note|tldr|gist|overview", "summary"),
        (r"evidence|source|anchor|citation|provenance|locator", "evidence"),
        (r"keyword|tag", "keywords"),
        (r"not_reported|missing_info", "not_reported"),
        (r"uncertaint|unclear|unknown", "uncertainties"),
        (r"conflict", "conflicts"),
        (r"(^|_)(note|notes|structured_notes|reading_notes)($|_)", "notes"),
        (r"(^|_)(paper|metadata|bibliograph|citation_info)", "paper"),
    ]
    for rx, k in rules:
        if re.search(rx, t):
            return k
    return None


def clean_anchor(a):
    keys = ("file", "page", "block", "section", "section_title", "quote", "bbox")
    out = OrderedDict((k, a[k]) for k in keys if a.get(k) is not None)
    qc = a.get("quote_check") or {}
    out["verified"] = bool(qc.get("verified"))
    return out


def clean_item(it):
    out = OrderedDict()
    for k, v in it.items():
        if k == "anchors":
            out["anchors"] = [clean_anchor(a) for a in v]
        else:
            out[k] = v
    return out


def card_value(n):
    return OrderedDict((k, [clean_item(i) for i in v]) for k, v in n["card"].items())


def value_for(key, notes_list, ev):
    one = len(notes_list) == 1

    def per(fn):
        vals = [fn(n) for n in notes_list]
        return vals[0] if one else [{"file": n["paper"]["file"], "value": v} for n, v in zip(notes_list, vals)]
    if key == "card":
        return per(card_value)
    if key in CARD_FIELDS:
        return per(lambda n: [clean_item(i) for i in n["card"].get(key, [])])
    if key == "sections":
        return per(lambda n: [OrderedDict(list((k, v) for k, v in s.items() if k != "points") +
                                          [("points", [clean_item(p) for p in s["points"]])]) for s in n["sections"]])
    if key == "knowledge":
        return per(lambda n: [clean_item(k) for k in n["knowledge"]])
    if key == "summary":
        return per(lambda n: clean_item(n["summary"]) if n.get("summary") else
                   {"text": " ".join(i["text"] for i in (n["card"].get("research_question", []) +
                                                         n["card"].get("key_findings", [])[:2] +
                                                         n["card"].get("conclusion", [])[:1])),
                    "note": "assembled from card fields"})
    if key == "notes":
        return per(lambda n: OrderedDict([("paper", n["paper"]), ("summary", clean_item(n["summary"]) if n.get("summary") else None),
                                          ("card", card_value(n)), ("sections", value_for("sections", [n], ev)),
                                          ("knowledge", [clean_item(k) for k in n["knowledge"]]),
                                          ("files", {"markdown": "notes/notes.md", "jsonl": "notes/notes.jsonl"})]))
    if key == "evidence":
        return ev
    if key == "keywords":
        return per(lambda n: [k["term"] for k in n["knowledge"]][:20])
    if key == "paper":
        return per(lambda n: n["paper"])
    if key in ("not_reported", "uncertainties", "conflicts"):
        vals = []
        for n in notes_list:
            vals += n.get(key) or []
        return vals
    return None


# ---------------------------------------------------------------------------

def cmd_build(a, write=True):
    st, docs = load_state(a.state)
    ck = Checker()
    raw, files, errs = load_notes(a.notes)
    for e in errs:
        ck.check(e)
    B = Builder(st, docs, ck)
    papers_raw = raw.get("papers") if isinstance(raw.get("papers"), list) else [raw]
    notes_list = []
    for i, pr in enumerate(papers_raw):
        if not isinstance(pr, dict):
            ck.check("papers[%d] must be an object" % i)
            continue
        pinfo = pr.get("paper") if isinstance(pr.get("paper"), dict) else {}
        P = B.paper(pr.get("file") or pinfo.get("file"))
        notes_list.append(B.build_paper(pr, P))
    if len(docs) > 1:
        done = {n["paper"]["file"] for n in notes_list}
        for x in docs:
            if doc_name(x["doc"]) not in done:
                ck.review("document %s has no notes (fine if the task needs only some documents)" % doc_name(x["doc"]))
    stats = {"anchors": B.n_anchor, "verified": B.n_verified, "auto_quotes": B.n_auto_quote,
             "numbers": B.n_num, "numbers_ok": B.n_num_ok, "sections_missing": sum(len(n["coverage"]["missing"]) for n in notes_list),
             "notes_files": files}
    # evidence list (unique anchors) for the contract
    ev, seen = [], set()
    for r in B.records:
        for an in r["rec"]["anchors"]:
            k = (an.get("file"), an.get("block"), an.get("quote"))
            if an.get("resolved") and k not in seen:
                seen.add(k)
                e = clean_anchor(an)
                e["supports"] = r["where"]
                ev.append(e)
    status = raw.get("status")
    if status not in ("success", "partial", "cannot_determine", "refused", "failed"):
        status = None
    auto_status = "success" if not ck.checks else "partial"
    if status == "success" and ck.checks:
        status = "partial"
        ck.review("status 'success' lowered to 'partial' because %d check(s) are unresolved" % len(ck.checks))
    status = status or auto_status
    reason = raw.get("status_reason") or ("structured notes complete; all anchors verified" if status == "success" else
                                          "notes written with %d unresolved check(s), listed in uncertainties" % len(ck.checks))
    print("notes: %d paper(s) | card fields %s | section notes %d (missing %d) | knowledge %d | anchors %d, verified %d "
          "(%d auto-quoted) | numbers %d/%d found in their anchors" % (
              len(notes_list), ",".join(sorted({k for n in notes_list for k in n["card"]})) or "-",
              sum(len(n["sections"]) for n in notes_list), stats["sections_missing"],
              sum(len(n["knowledge"]) for n in notes_list), stats["anchors"], stats["verified"], stats["auto_quotes"],
              stats["numbers_ok"], stats["numbers"]))
    for f in ck.fixes:
        print("FIXED: " + f)
    for c in ck.checks:
        print("CHECK: " + c)
    for r in ck.reviews:
        print("REVIEW: " + r)
    if not write:
        return 0 if not ck.checks else 2
    out_root = st["out"]
    nd = os.path.join(out_root, "notes")
    os.makedirs(nd, exist_ok=True)
    full = {"version": VERSION, "status": status, "status_reason": reason, "stats": stats,
            "checks_open": ck.checks, "auto_fixes": ck.fixes, "review": ck.reviews,
            "papers": notes_list}
    with open(os.path.join(nd, "notes.json"), "w", encoding="utf-8") as fh:
        json.dump(full, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(nd, "notes.md"), "w", encoding="utf-8") as fh:
        fh.write(render_md(notes_list, stats, ck))
    with open(os.path.join(nd, "notes.jsonl"), "w", encoding="utf-8") as fh:
        for i, r in enumerate(B.records, 1):
            P = B.paper(r["paper"])
            rec = OrderedDict([("id", "n%03d" % i), ("paper", r["paper"]), ("kind", r["kind"]), ("field", r["field"]),
                               ("section", r["section"]), ("section_title", P.label(r["section"]) if r["section"] else None)])
            rec.update(clean_item(r["rec"]))
            rec["pages"] = sorted({an["page"] for an in r["rec"]["anchors"] if an.get("page")})
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with open(os.path.join(nd, "knowledge.csv"), "w", encoding="utf-8", newline="") as fh:
        cw = csv.writer(fh)
        cw.writerow(["paper", "term", "type", "definition", "aliases", "pages", "blocks", "quote"])
        for n in notes_list:
            for k in n["knowledge"]:
                an = [x for x in k["anchors"] if x.get("resolved")]
                cw.writerow([n["paper"]["file"], k["term"], k.get("type", ""), k.get("definition", ""),
                             "; ".join(map(str, k.get("aliases") or [])), " ".join(str(x["page"]) for x in an),
                             " ".join(x["block"] for x in an), an[0].get("quote", "") if an else ""])
    # contract files: copy our outputs to the names/paths the contract asks for; notes.md also at the root
    import shutil
    produced = {"notes.md": "notes.md", "notes.json": "notes.json", "notes.jsonl": "notes.jsonl",
                "knowledge.csv": "knowledge.csv"}
    wanted = list(st.get("contract_files") or [])
    copied = []
    for fn in wanted + ["notes.md"]:
        base = os.path.basename(fn)
        ext = os.path.splitext(base)[1].lower()
        src = produced.get(base)
        if not src:
            src = {".md": "notes.md", ".jsonl": "notes.jsonl", ".csv": "knowledge.csv"}.get(ext)
            if not src or not re.search(r"note|card|summar|笔记|卡片|knowledge|知识|outline|总结", base, re.I):
                continue
        dst = fn if os.path.isabs(fn) else os.path.join(out_root, fn)
        if os.path.abspath(dst) == os.path.abspath(os.path.join(nd, src)):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(nd, src), dst)
        copied.append(os.path.relpath(dst, out_root))
    print("wrote %s/{notes.md,notes.json,notes.jsonl,knowledge.csv}%s" % (nd, ("; copied to " + ", ".join(sorted(set(copied)))) if copied else ""))
    # answers.json for finalize: contract mapping
    ans_path = os.path.join(WORK, "answers.json")
    ans = {}
    if os.path.isfile(ans_path):
        try:
            ans = json.load(open(ans_path, encoding="utf-8"))
        except Exception:
            ans = {}
    # honest verification caveats: an empty uncertainties field would read as "fully checked by a human"
    caveats = []
    if B.n_auto_quote:
        caveats.append("%d of %d evidence quotes were selected automatically from the cited block (verbatim, but the "
                       "pairing note->sentence is by word/number overlap)" % (B.n_auto_quote, B.n_anchor))
    if getattr(B, "n_weak", 0):
        caveats.append("%d anchor(s) had no word/number overlap with their note; the first sentence of the block is "
                       "quoted -- check these anchors" % B.n_weak)
    if B.n_num and B.n_num_ok < B.n_num:
        caveats.append("%d of %d numbers in the notes were not found in their anchored source" % (B.n_num - B.n_num_ok, B.n_num))
    caveats.append("note texts are the agent's paraphrase of the paper; numbers and quotes were checked by notes.py, "
                   "interpretations were not")
    for n in notes_list:
        n.setdefault("uncertainties", [])
        n["uncertainties"] = list(n["uncertainties"]) + [c for c in caveats if c not in n["uncertainties"]]
    fields_out = OrderedDict(ans.get("fields") or {})
    mapping = []
    contract_fields = list(st.get("fields") or []) + list(st.get("soft_fields") or [])
    user_fields = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}
    for f in contract_fields:
        if f in user_fields:
            fields_out[f] = user_fields[f]
            mapping.append("%s <- notes.json fields" % f)
            continue
        key = field_key(f)
        if f in ("case_id", "status", "status_reason") or key is None:
            if f not in ("case_id", "status", "status_reason"):
                mapping.append("%s <- NOT MAPPED (set it in notes.json \"fields\" if the parse cannot fill it)" % f)
            continue
        v = value_for(key, notes_list, ev)
        if key in ("not_reported", "uncertainties", "conflicts") and not v:
            mapping.append("%s <- finalize built-in (notes have none)" % f)
            continue
        if v is not None:
            fields_out[f] = v
            mapping.append("%s <- notes %s" % (f, key))
    for f, v in user_fields.items():
        if f not in fields_out:
            fields_out[f] = v
    unc = list(ans.get("uncertainties") or [])
    for n in notes_list:
        unc += [x for x in (n.get("uncertainties") or []) if x not in unc]
    unc += ["notes check: " + c for c in ck.checks]
    nr = list(ans.get("not_reported") or [])
    for n in notes_list:
        nr += [x for x in (n.get("not_reported") or []) if x not in nr]
        for f, items in n["card"].items():
            for it in items:
                if it.get("not_reported"):
                    nr.append("%s: %s" % (CARD_LABELS.get(f, f), it.get("why") or it["text"]))
    ans.update({"status": status, "status_reason": reason, "fields": fields_out, "uncertainties": unc,
                "not_reported": nr})
    ch = list(ans.get("change_records") or [])
    ch.append({"step": "notes.py build", "what": "structured notes from %s; anchors resolved and verified; %d auto fix(es)" % (
        ", ".join(os.path.basename(x) for x in files), len(ck.fixes)), "fixes": ck.fixes[:20]})
    ans["change_records"] = ch
    ans["notes_outputs"] = {"markdown": os.path.join(nd, "notes.md"), "json": os.path.join(nd, "notes.json"),
                            "jsonl": os.path.join(nd, "notes.jsonl"), "knowledge_csv": os.path.join(nd, "knowledge.csv")}
    with open(ans_path, "w", encoding="utf-8") as fh:
        json.dump(ans, fh, ensure_ascii=False, indent=1)
    if mapping:
        print("contract mapping: " + "; ".join(mapping))
    if a.no_finalize:
        return 0
    print("-" * 60 + "\nfinalize.py:", flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "finalize.py"), "--answers", ans_path, "--state", a.state])
    if ck.checks:
        print("=== %d notes CHECK(s) open: fix notes.json and run notes.py build again (outputs are already written) ===" % len(ck.checks))
    return r.returncode


def main(argv=None):
    global WORK
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("brief")
    b.add_argument("--part", type=int, default=1, help="which part of a long brief to print")
    b.add_argument("--part-chars", type=int, default=22000)
    b.add_argument("--max-parts", type=int, default=3)
    b.add_argument("--section", default=None, help="print full text of these section ids/numbers (comma separated)")
    b.add_argument("--doc", default=None)
    for name in ("build", "check"):
        p = sub.add_parser(name)
        p.add_argument("--notes", default=os.path.join(WORK, "notes.json"))
        p.add_argument("--no-finalize", action="store_true")
    for p in sub.choices.values():
        p.add_argument("--state", default=STATE)
    a = ap.parse_args(argv)
    if getattr(a, "state", None):
        WORK = os.path.dirname(os.path.abspath(a.state))
        if a.cmd in ("build", "check") and a.notes == os.path.join("/app/work", "notes.json"):
            a.notes = os.path.join(WORK, "notes.json")
    if a.cmd == "brief":
        return cmd_brief(a)
    if a.cmd == "build":
        return cmd_build(a)
    if a.cmd == "check":
        return cmd_build(a, write=False)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
