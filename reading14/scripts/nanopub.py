#!/usr/bin/env python3
"""Evidence-bound nanopublications from research papers: atomic assertions, minimal verbatim evidence
with exact locations, source metadata, quality checks and machine-readable exports.

  python3 nanopub.py load  [--input /input] [--case /input/case.json]
      Reads every material (PDF, JSON of any paragraph-list shape, JATS XML, Markdown/TXT), groups files
      into papers, keeps the organiser's paragraph ids (PDF: page + block id, table rows as
      table-N.rK), collects source metadata (DOI, arXiv id + version, year, authors, licence, hash) with
      WHERE each value was found, lists claim-candidate sentences and writes a draft result.json.
  python3 nanopub.py read  [--source S1] [--part N] [--section TEXT] [--paragraph ID] [--all-sections]
      Paragraphs with ids; claim-candidate sentences are marked.
  python3 nanopub.py build
      Validates the assertion files you wrote (/app/work/np/claims*.json), binds every assertion to a
      minimal verbatim evidence span (paragraph id, sentence no., character offsets, page), checks
      atomicity / numbers / hedging / citation / negation / subject presence / duplicates, computes a
      confidence basis, and writes /app/output/nanopub/{nanopubs.trig, nanopubs.nq, nanopubs.jsonld,
      assertions.jsonl, assertions.csv, quality.json, report.md} + /app/output/result.json.
  python3 nanopub.py validate [FILE.nq|FILE.trig|FILE.jsonld]   -- re-parse the exports
  python3 nanopub.py vocab > docs/VOCAB.md                       -- controlled vocabulary as Markdown

Assertion file format: SKILL.md / docs/SCHEMA.md.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import glob
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import kg as K  # noqa: E402  (corpus loading: JSON/JATS/MD/PDF -> sources + paragraphs)
from pdfdoc import caseio as C  # noqa: E402

VERSION = "nanopub.py 1.0"
WORK = "/app/work"
OUT = "/app/output"
VOCAB_NS = "https://github.com/xhxmt/bohrium/blob/main/reading14/docs/VOCAB.md#"

PFX = OrderedDict([
    ("np", "http://www.nanopub.org/nschema#"), ("prov", "http://www.w3.org/ns/prov#"),
    ("dct", "http://purl.org/dc/terms/"), ("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#"),
    ("rdfs", "http://www.w3.org/2000/01/rdf-schema#"), ("xsd", "http://www.w3.org/2001/XMLSchema#"),
    ("oa", "http://www.w3.org/ns/oa#"), ("cito", "http://purl.org/spar/cito/"), ("bibo", "http://purl.org/ontology/bibo/"),
    ("pav", "http://purl.org/pav/"), ("skos", "http://www.w3.org/2004/02/skos/core#"), ("cv", VOCAB_NS),
])

# ---------------------------------------------------------------------------
# controlled vocabulary (docs/VOCAB.md documents each term; closeMatch only where the match is exact enough)
# ---------------------------------------------------------------------------
PREDICATES = OrderedDict([
    # term: (definition, closeMatch IRI or None, synonyms incl. Chinese)
    ("has_value", ("subject (a model/method/sample/result) has the measured or reported value given in `value`",
                   "http://semanticscience.org/resource/SIO_000300",
                   ["achieves", "achieved", "reaches", "obtains", "scores", "yields", "has_result", "measured_as", "value",
                    "达到", "取得", "数值", "测得"])),
    ("outperforms", ("subject performs better than object on the stated metric/condition", None,
                     ["better_than", "superior_to", "surpasses", "exceeds", "beats", "优于", "超过", "胜过"])),
    ("underperforms", ("subject performs worse than object", None, ["worse_than", "inferior_to", "劣于", "不如"])),
    ("comparable_to", ("subject performs on par with object (no significant difference reported)", None,
                       ["on_par_with", "similar_to", "matches", "相当", "持平"])),
    ("compared_with", ("subject is compared with object without a direction of the result", None, ["对比", "比较"])),
    ("increases", ("subject raises the level/amount/value of object", None,
                   ["improves", "enhances", "boosts", "raises", "promotes", "upregulates", "提高", "提升", "改善", "增加", "增强"])),
    ("decreases", ("subject lowers the level/amount/value of object", None,
                   ["reduces", "lowers", "suppresses", "inhibits", "mitigates", "downregulates", "降低", "减少", "抑制"])),
    ("no_effect_on", ("subject was tested and reported NOT to change object", None, ["does_not_affect", "无影响", "不影响"])),
    ("causes", ("subject is reported as a cause of object (author-stated causal claim)", None,
                ["leads_to", "results_in", "induces", "导致", "引起"])),
    ("enables", ("subject makes object possible", None, ["allows", "permits", "使得", "实现"])),
    ("correlates_with", ("subject and object are reported as statistically associated (no causality claimed)", None,
                         ["associated_with", "linked_to", "相关"])),
    ("uses", ("subject (method/system/study) employs object", None, ["employs", "utilizes", "based_on", "relies_on", "使用", "采用", "基于"])),
    ("part_of", ("subject is a component of object", "http://purl.obolibrary.org/obo/BFO_0000050", ["component_of", "属于", "组成部分"])),
    ("has_part", ("subject contains object as a component", "http://purl.obolibrary.org/obo/BFO_0000051",
                  ["consists_of", "composed_of", "contains", "包含", "由…组成"])),
    ("is_a", ("subject is an instance or kind of object", None, ["type_of", "instance_of", "是一种"])),
    ("evaluated_on", ("subject was evaluated on object (dataset/benchmark/task/cohort)", None, ["tested_on", "benchmarked_on", "评估于"])),
    ("trained_on", ("subject was trained/fitted on object", None, ["fitted_on", "训练于"])),
    ("measured_by", ("subject quantity was measured with object (instrument/technique/metric)", None,
                     ["characterized_by", "assessed_by", "detected_by", "测量", "表征"])),
    ("requires", ("subject needs object", None, ["needs", "depends_on", "需要"])),
    ("located_in", ("subject is located in object", "http://purl.obolibrary.org/obo/RO_0001025", ["位于"])),
    ("produces", ("subject generates object", None, ["generates", "outputs", "产生", "生成"])),
    ("supports", ("subject (evidence/result) supports object (hypothesis/claim)", None, ["confirms", "validates", "支持", "验证"])),
    ("contradicts", ("subject (evidence/result) contradicts object", None, ["refutes", "conflicts_with", "矛盾", "反驳"])),
    ("hypothesized_to", ("authors hypothesise/speculate that subject relates to object as stated", None, ["may_cause", "推测"])),
    ("defined_as", ("subject term is defined as object", None, ["means", "定义为"])),
    ("first_to", ("subject is claimed to be the first to do object (novelty claim)", None, ["first", "首次"])),
])
SYN = {}
for _t, (_d, _m, _s) in PREDICATES.items():
    SYN[_t] = _t
    for _x in _s:
        SYN[_x.lower().replace(" ", "_")] = _t
COMPARATIVE = {"outperforms", "underperforms", "comparable_to", "compared_with"}
EVIDENCE_TYPES = OrderedDict([
    ("direct", "the paper's own result/observation states the assertion"),
    ("indirect", "the assertion is an inference from the paper's own stated results (inference written in `note`)"),
    ("hypothesis", "the authors hedge (may/might/suggest/likely/推测...) - speculative"),
    ("cited", "the paper reports someone else's finding (citation marker / 'previously reported')"),
    ("negative", "the paper explicitly reports the absence of an effect/difference"),
    ("method", "a description of what the authors did (design/setting), not a finding"),
    ("background", "general/background statement by the authors without own evidence"),
])
EVT_SYN = {"direct_evidence": "direct", "inferred": "indirect", "inference": "indirect", "speculative": "hypothesis",
           "hedged": "hypothesis", "citation": "cited", "reported_by_others": "cited", "null": "negative",
           "直接": "direct", "间接": "indirect", "推测": "hypothesis", "引用": "cited", "否定": "negative", "方法": "method",
           "背景": "background"}
CLAIM_KINDS = ("result", "comparison", "method", "dataset", "definition", "background", "limitation", "hypothesis",
               "novelty", "conclusion")
VERDICTS = ("supported", "partially_supported", "not_supported", "contradicted", "not_found", "cannot_determine")

HEDGE = re.compile(r"\b(may|might|could|possibly|perhaps|likely|unlikely|suggest(?:s|ed|ing)?|indicat(?:e|es|ed|ing)|"
                   r"presumably|plausibl[ey]|hypothes\w+|speculat\w+|appears? to|seems? to|potentially|we believe|"
                   r"we expect|we conjecture)\b|可能|或许|推测|提示|似乎", re.I)
CITED = K.CITED
NEG = re.compile(r"\b(not|no|never|without|neither|nor|none|cannot|can't|didn't|doesn't|wasn't|weren't|isn't|aren't|"
                 r"fail(?:s|ed)? to|absence of|lack of|unaffected|insignificant|non-significant|no significant)\b|"
                 r"未|没有|无显著|不显著|并不|不能", re.I)
OWN_WORK = re.compile(r"\b(we|our|ours|us|this (work|paper|study|article)|here(in)?|in this work)\b|本文|我们|本研究", re.I)
NULL_RX = re.compile(r"\b(comparable|similar|unchanged|indistinguishable|no (significant |statistical(ly)? )?difference|did not differ|"
                     r"remained (essentially |largely )?(the same|constant|stable|comparable))\b|相当|无差异|不变", re.I)
CLAIM_CUE = re.compile(
    r"\b(we (show|find|found|demonstrate|observe|observed|report|propose|present|introduce|achieve|establish|conclude)|"
    r"achiev\w+|outperform\w*|improv\w+|increas\w+|decreas\w+|reduc\w+|enhanc\w+|surpass\w*|exceed\w*|"
    r"significant(ly)?|state[- ]of[- ]the[- ]art|higher|lower|better|worse|faster|slower|robust\w*|"
    r"result(s|ed)? in|lead(s)? to|enabl\w+|confirm\w*|reveal\w*|associated with|correlat\w+|first|novel|"
    r"consistent with|in contrast|whereas|compared (to|with))\b|提高|降低|优于|显著|首次|表明|发现|证明|实现", re.I)
MULTI_CLAUSE = re.compile(
    r"(,|;)?\s*\b(and|while|whereas|but|as well as|and also|which (in turn )?(also )?)\s+(it |they |we |this |the \w+ )?"
    r"(also |further |significantly |substantially )?(achiev|outperform|improv|increas|decreas|reduc|enhanc|surpass|"
    r"exceed|show|lead|result|caus|enabl|suppress|inhibit|requir|yield|obtain|reach|is |are |was |were |has |have )", re.I)
VERBISH = re.compile(r"\b(is|are|was|were|has|have|had|can|could|may|might|will|would|does|do|did|shows?|showed|drops?|"
                     r"rises?|falls?|leads?|yields?|reaches?|achiev\w*|outperform\w*|improv\w*|increas\w*|decreas\w*|reduc\w*|"
                     r"enabl\w*|requir\w*|caus\w*|remain\w*|becom\w*|[a-z]{3,}ed)\b|提高|降低|优于|导致|达到|下降|上升", re.I)
BACK = K.BACK_MATTER
SUB = K.SUB


def wd():
    return os.path.join(WORK, "np")


jload, jdump, norm_space, loose, norm_name, as_list = K.jload, K.jdump, K.norm_space, K.loose, K.norm_name, K.as_list


def numbers(t):
    """Numbers in a text, normalised; years/ids are numbers too (callers decide)."""
    return K.numbers(t)


def sentences(t):
    return K.sentences(t)


def words(t):
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9.\-]*|[一-鿿]", t or "")


def slug(s, n=48):
    s = norm_text(s)
    s = re.sub(r"[^0-9a-z一-鿿]+", "-", s).strip("-")
    return (s[:n].strip("-") or "x")


def norm_text(s):
    return K.norm_text(s)


# ---------------------------------------------------------------------------
# loose span search: find a quote in a paragraph tolerant to case/space/dash/sub-superscript, return offsets
# ---------------------------------------------------------------------------

def _fold_map(text):
    """alnum-only folded string + index map back into text."""
    out, idx = [], []
    t = (text or "").translate(SUB)
    for i, ch in enumerate(t):
        c = ch.lower()
        if c.isalnum():
            out.append(c)
            idx.append(i)
    return "".join(out), idx


def find_span(text, quote):
    """(start, end) of quote in text or None. Exact first, then folded (ignores case, spaces, punctuation)."""
    if not quote or not text:
        return None
    i = text.find(quote)
    if i >= 0:
        return i, i + len(quote)
    low = text.lower().find(quote.lower())
    if low >= 0:
        return low, low + len(quote)
    ft, idx = _fold_map(text)
    fq, _ = _fold_map(quote)
    if len(fq) < 4:
        return None
    j = ft.find(fq)
    if j < 0:
        return None
    return idx[j], idx[j + len(fq) - 1] + 1


def sentence_spans(text):
    """[(start, end, sentence)] over the paragraph text."""
    out, pos = [], 0
    for s in sentences(text):
        sp = find_span(text[pos:], s)
        if sp:
            a, b = sp[0] + pos, sp[1] + pos
            out.append((a, b, text[a:b]))
            pos = b
    if not out and text:
        out.append((0, len(text), text))
    return out


# ---------------------------------------------------------------------------
# load: corpus via kg.py + PDF table rows + metadata enrichment
# ---------------------------------------------------------------------------

_orig_pdf = K.load_pdf_doc


def load_pdf_doc(path):
    d, err = _orig_pdf(path)
    if err or not d:
        return d, err
    # table rows as their own addressable paragraphs (evidence for numbers usually sits in tables)
    try:
        doc = jload(os.path.join(OUT, "parsed", os.path.splitext(os.path.basename(path))[0], "document.json"))
        for t in (doc or {}).get("tables", []):
            hdr = None
            for k, r in enumerate(t.get("grid", []), 1):
                cells = [norm_space(c.get("text", "")) for c in r.get("cells", []) if c.get("text")]
                if not cells:
                    continue
                txt = " | ".join(cells)
                if r.get("header") and hdr is None:
                    hdr = txt
                d["paragraphs"].append({"paragraph_id": "%s.r%d" % (t["id"], k), "section": "%s %s" % (
                    t["id"], ((t.get("caption") or {}).get("text") or "")[:60]), "text": txt,
                    "kind": "table_header" if r.get("header") else "table_row", "page": t.get("page"),
                    "bbox": r.get("bbox"), "id_synthetic": False, "table_header": hdr if not r.get("header") else None})
        md = (doc or {}).get("metadata") or {}
        d["front_text"] = " ".join([md.get("title") or ""] + [x.get("text", "") for x in md.get("front_matter", [])])
        d["first_pages_text"] = " ".join(b.get("text", "") for b in (doc or {}).get("blocks", []) if b.get("page", 9) <= 2)
    except Exception as e:  # tables are a bonus; never fail the load
        d.setdefault("notes", []).append("table rows not added: %r" % e)
    try:
        r = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=20)
        info = dict((k.strip(), v.strip()) for k, v in (ln.split(":", 1) for ln in r.stdout.splitlines() if ":" in ln))
        d["pdfinfo"] = {k: info[k] for k in ("Title", "Author", "Subject", "Keywords", "CreationDate", "Pages") if info.get(k)}
    except Exception:
        d["pdfinfo"] = {}
    try:
        r = subprocess.run(["pdftotext", "-f", "1", "-l", "1", "-layout", path, "-"], capture_output=True, text=True, timeout=30)
        d["page1_raw"] = r.stdout[:20000]
    except Exception:
        d["page1_raw"] = ""
    d["meta"]["sha256"] = hashlib.sha256(open(path, "rb").read()).hexdigest()
    return d, None


K.load_pdf_doc = load_pdf_doc

DOI_RX = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>,;]+[^\s\"<>,;.)\]])")
ARXIV_RX = re.compile(r"arXiv\s*:?\s*(\d{4}\.\d{4,5})(v\d+)?(?:\s*\[([a-z\-]+(?:\.[A-Za-z]{2})?)\])?(?:\s+(\d{1,2}\s+[A-Z][a-z]{2,8}\.?\s+(?:19|20)\d{2}))?")
YEAR_CTX = re.compile(r"(?:(?:NIPS|NeurIPS|ICML|ICLR|CVPR|ICCV|ECCV|ACL|EMNLP|NAACL|AAAI|IJCAI|KDD|SIGIR|WWW|Conference|Proceedings|"
                      r"Symposium|Workshop)[^.\n]{0,60}?((?:19|20)\d{2}))|(?:(?:©|\(c\)|Copyright)\s*((?:19|20)\d{2}))|"
                      r"(?:(?:Published|Received|Accepted|Available online)[^.\n]{0,40}?((?:19|20)\d{2}))", re.I)


def enrich_sources(corpus, case):
    """Add metadata values WITH where they were found; never invent. Returns per-source metadata_evidence."""
    raw_docs = corpus.pop("_raw_docs", {})
    case_meta = K._meta(case) if case else {}
    for m in as_list((case or {}).get("materials")) + as_list((case or {}).get("paper")) + as_list((case or {}).get("metadata")):
        if isinstance(m, dict):
            for k, v in K._meta(m).items():
                case_meta.setdefault(k, v)
    for s in corpus["sources"]:
        mev = OrderedDict()
        for k in ("doi", "title", "authors", "license", "sha256", "year", "journal"):
            if s.get(k):
                mev[k] = "material file metadata (%s)" % ", ".join(f["file"] for f in s["files"][:3])
        # case.json metadata (only when the corpus has one source, or the DOI matches)
        if case_meta and (len(corpus["sources"]) == 1 or (case_meta.get("doi") and K.norm_doi(case_meta.get("doi")) == K.norm_doi(s.get("doi")))):
            for k in ("doi", "title", "authors", "year", "journal", "license"):
                if case_meta.get(k) and not s.get(k):
                    s[k] = case_meta[k]
                    mev[k] = "case.json"
        texts = []
        for f in s["files"]:
            d = raw_docs.get(f["file"]) or {}
            for k in ("year", "journal", "doi", "title", "license"):
                v = (d.get("meta") or {}).get(k)
                if v and not s.get(k):
                    s[k] = v
                    mev[k] = "material file metadata (%s)" % f["file"]
            if d.get("format") == "jats-xml" and d.get("path"):
                try:
                    xml = open(d["path"], encoding="utf-8", errors="replace").read()
                except Exception:
                    xml = ""
                for key, rx in (("year", r"<pub-date[^>]*>(?:(?!</pub-date>).)*?<year>((?:19|20)\d{2})</year>"),
                                ("journal", r"<journal-title>([^<]{2,200})</journal-title>"),
                                ("volume", r"<article-meta>.*?<volume>([^<]{1,20})</volume>"),
                                ("issue", r"<article-meta>.*?<issue>([^<]{1,20})</issue>"),
                                ("pmcid", r"<article-id pub-id-type=\"(?:pmc|pmcid)\">([^<]+)</article-id>"),
                                ("publisher", r"<publisher-name>([^<]{2,200})</publisher-name>")):
                    if not s.get(key):
                        m = re.search(rx, xml, re.S)
                        if m:
                            s[key] = norm_space(m.group(1))
                            mev[key] = "JATS XML %s (%s)" % ({"year": "<pub-date>"}.get(key, "<%s>" % key.replace("pmcid", "article-id")), f["file"])
                if not s.get("version") and re.search(r"<article-version[^>]*>([^<]+)<", xml):
                    s["version"] = re.search(r"<article-version[^>]*>([^<]+)<", xml).group(1)
                    mev["version"] = "JATS XML <article-version> (%s)" % f["file"]
            if d.get("page1_raw"):
                texts.append(("PDF page 1 text layer (%s)" % f["file"], d["page1_raw"]))
            if d.get("first_pages_text"):
                texts.append(("PDF pages 1-2 (%s)" % f["file"], d["first_pages_text"]))
            if d.get("pdfinfo"):
                s.setdefault("pdf_info", d["pdfinfo"])
                texts.append(("PDF document info (%s)" % f["file"], " ".join("%s: %s" % kv for kv in d["pdfinfo"].items())))
        if not texts:
            ps = [p for p in corpus["paragraphs"] if p["source_id"] == s["source_id"]][:6]
            texts.append(("first paragraphs", " ".join(p["text"] for p in ps)))
        for where, t in texts:
            if not s.get("doi"):
                m = DOI_RX.search(t)
                if m:
                    s["doi"], mev["doi"] = m.group(1), where
            if not s.get("arxiv"):
                m = ARXIV_RX.search(t)
                if m:
                    s["arxiv"] = m.group(1)
                    mev["arxiv"] = where
                    if m.group(2):
                        s["version"], mev["version"] = m.group(2), where + " (arXiv stamp)"
                    if m.group(3):
                        s["arxiv_category"] = m.group(3)
                    if m.group(4):
                        s["version_date"] = m.group(4)
                        mev["version_date"] = where + " (arXiv stamp: date of this version, not first publication)"
            if not s.get("year"):
                m = YEAR_CTX.search(t)
                if m:
                    s["year"] = next(g for g in m.groups() if g)
                    mev["year"] = "%s: '%s'" % (where, norm_space(m.group(0))[:80])
            if not s.get("title") and "Title" in (s.get("pdf_info") or {}):
                s["title"], mev["title"] = s["pdf_info"]["Title"], "PDF document info"
        if not s.get("year") and s.get("arxiv"):
            s["year_first_submitted"] = "20" + s["arxiv"][:2]
            mev["year_first_submitted"] = "derived from arXiv id %s (YYMM)" % s["arxiv"]
        if s.get("authors") and "authors" not in mev:
            mev["authors"] = "parsed from the paper's front matter"
        missing = [k for k in ("doi", "title", "authors", "year", "version") if not s.get(k) and not
                   (k == "year" and s.get("year_first_submitted")) and not (k == "doi" and s.get("arxiv"))]
        s["metadata_evidence"] = mev
        s["metadata_not_reported"] = missing
        s["iri"] = paper_iri(s)


def paper_iri(s):
    if s.get("doi"):
        return "https://doi.org/" + K.norm_doi(s["doi"])
    if s.get("arxiv"):
        return "https://arxiv.org/abs/%s%s" % (s["arxiv"], s.get("version") or "")
    if s.get("sha256"):
        return "urn:sha256:" + s["sha256"]
    return "urn:local:source:" + slug(s["source_id"])


FOOTNOTE_LIKE = re.compile(r"^(abstract\s+)?[∗*†‡§¶]|^(abstract\s+)?(equal contribution|work (was )?(performed|done) while|"
                           r"corresponding author|e-?mail|these authors contributed|\d+(st|nd|rd|th) conference on)", re.I)


def claim_candidates(ps, limit=400):
    out = []
    for p in ps:
        if BACK.search(p.get("section") or "") or p.get("kind") in ("table_header",):
            continue
        if p.get("kind") in ("table_row", "footnote", "title", "front_matter") or FOOTNOTE_LIKE.match(p["text"]):
            continue
        for k, (a, b, s) in enumerate(sentence_spans(p["text"]), 1):
            if len(words(s)) < 6:
                continue
            score = 0
            if CLAIM_CUE.search(s):
                score += 2
            if re.search(r"\d", s) and re.search(r"%|\b(BLEU|F1|accuracy|error|AUC|p\s*[<=]|±|fold|times|×)\b", s, re.I):
                score += 2
            if re.search(r"abstract|conclusion|result|discussion|摘要|结论|结果", (p.get("section") or "") + " " + (p.get("kind") or ""), re.I):
                score += 1
            if HEDGE.search(s):
                score += 0.5
            if score >= 2:
                out.append({"loc": "%s#s%d" % (p["paragraph_id"], k), "paragraph": p["paragraph_id"], "sentence": k,
                            "score": score, "text": s, "hedged": bool(HEDGE.search(s)), "cited": bool(CITED.search(s))})
    return out[:limit]


def cmd_load(a):
    os.makedirs(wd(), exist_ok=True)
    raw_docs = {}
    real_loaders = {}
    for name in ("load_json_doc", "load_xml_doc", "load_md_doc", "load_pdf_doc"):
        fn = getattr(K, name)
        real_loaders[name] = fn

        def wrap(path, _fn=fn):
            d, err = _fn(path)
            if d:
                raw_docs[os.path.basename(path)] = d
            return d, err
        setattr(K, name, wrap)
    K.WORK, K.OUT = WORK, OUT
    K.wd = wd  # corpus.json goes to /app/work/np
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        K.cmd_load(a)
    for name, fn in real_loaders.items():
        setattr(K, name, fn)
    corpus = jload(os.path.join(wd(), "corpus.json"))
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    corpus["_raw_docs"] = raw_docs
    enrich_sources(corpus, case)
    for s in corpus["sources"]:
        ps = [p for p in corpus["paragraphs"] if p["source_id"] == s["source_id"]]
        s["claim_candidates"] = len(claim_candidates(ps))
        s["table_rows"] = sum(1 for p in ps if p.get("kind") in ("table_row", "table_header"))
    corpus["version"] = VERSION
    jdump(corpus, os.path.join(wd(), "corpus.json"))
    # overview: kg.py's text minus its kg-specific NEXT line
    for line in buf.getvalue().splitlines():
        if line.startswith(("NEXT:", "corpus ->")) or line.startswith("SHARED SURFACE"):
            continue
        if " entity candidates: " in line:
            sid, rest = line.split(" entity candidates: ", 1)
            line = "%s terms (abbreviations/formulas seen): %s" % (sid, rest[:600])
        print(line)
    print("\nSOURCE METADATA (value <- where found; missing = not in the material, never guess it):")
    for s in corpus["sources"]:
        bits = []
        for k in ("doi", "arxiv", "pmcid", "version", "version_date", "year", "year_first_submitted", "journal", "volume", "license"):
            if s.get(k):
                bits.append("%s=%s" % (k, s[k]))
        print("- %s: %s | authors %d | iri %s" % (s["source_id"], "; ".join(bits) or "-", len(s.get("authors") or []), s["iri"]))
        for k, w in s["metadata_evidence"].items():
            print("    %s <- %s" % (k, w))
        if s["metadata_not_reported"]:
            print("    NOT IN MATERIAL: %s" % ", ".join(s["metadata_not_reported"]))
    print("\nCLAIM-CANDIDATE SENTENCES (cue words / numbers; locator = paragraph#sentence; [H]=hedged [C]=cites others):")
    for s in corpus["sources"]:
        ps = [p for p in corpus["paragraphs"] if p["source_id"] == s["source_id"]]
        cc = sorted(claim_candidates(ps), key=lambda c: -c["score"])[:a.candidates]
        cc.sort(key=lambda c: [p["paragraph_id"] for p in ps].index(c["paragraph"]))
        print("%s: %d candidates%s" % (s["source_id"], s["claim_candidates"], " (top %d shown)" % len(cc) if len(cc) < s["claim_candidates"] else ""))
        for c in cc:
            print("  %s%s%s %s" % (c["loc"], " [H]" if c["hedged"] else "", " [C]" if c["cited"] else "", c["text"][:150]))
    write_draft(case, case_path, corpus)
    total = sum(len(p["text"]) for p in corpus["paragraphs"] if not BACK.search(p.get("section") or ""))
    print("\ncorpus -> %s/corpus.json | body text %d chars | draft result.json written" % (wd(), total))
    print("NEXT: python3 %s/nanopub.py read --source %s   (or --section / --paragraph ID for the passage the task names), "
          "then write %s/claims-<source>-<n>.json and run nanopub.py build" % (HERE, corpus["sources"][0]["source_id"] if corpus["sources"] else "S1", wd()))
    return 0


def write_draft(case, case_path, corpus):
    os.makedirs(OUT, exist_ok=True)
    contract, fields = C.find_contract(case) if case else (None, [])
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", "partial"),
                       ("status_reason", "material loaded (%d source(s)); assertions not built yet" % len(corpus["sources"]))])
    for f in fields or []:
        if f not in res:
            res[f] = None
    res["sources"] = [public_source(s) for s in corpus["sources"]]
    res["uncertainties"] = [p["issue"] for p in corpus["problems"]]
    jdump(res, os.path.join(OUT, "result.json"))


def public_source(s):
    keep = ("source_id", "iri", "doi", "arxiv", "pmcid", "version", "version_date", "title", "authors", "year", "year_first_submitted",
            "journal", "volume", "issue", "publisher", "license", "sha256", "files", "paragraphs", "locator", "metadata_evidence", "metadata_not_reported")
    return OrderedDict((k, s.get(k)) for k in keep if s.get(k) not in (None, "", []))


# ---------------------------------------------------------------------------
# read
# ---------------------------------------------------------------------------

def load_corpus():
    c = jload(os.path.join(wd(), "corpus.json"))
    if not c:
        sys.exit("no corpus: run nanopub.py load first")
    return c


def cmd_read(a):
    c = load_corpus()
    sid = source_of({s["source_id"]: s for s in c["sources"]}, a.source) or a.source or c["sources"][0]["source_id"]
    ps = [p for p in c["paragraphs"] if p["source_id"] == sid]
    if not ps:
        sys.exit("no source %s (have %s)" % (sid, [s["source_id"] for s in c["sources"]]))
    if a.paragraph:
        want = set(x.strip() for x in a.paragraph.split(","))
        ps = [p for p in ps if p["paragraph_id"] in want or any(p["paragraph_id"].startswith(w + ".r") for w in want)]
        if not ps:
            sys.exit("paragraph(s) %s not found in %s" % (a.paragraph, sid))
    elif a.section:
        ps = [p for p in ps if a.section.lower() in (p.get("section") or "").lower()]
    elif not a.all_sections:
        ps = [p for p in ps if not BACK.search(p.get("section") or "")]
    cands = {c_["loc"] for c_ in claim_candidates(ps)}
    parts, cur, cur_sec = [], io.StringIO(), None
    for p in ps:
        sec = p.get("section") or ""
        chunk = ""
        if sec != cur_sec:
            chunk += "\n== %s\n" % (sec or "-")
            cur_sec = sec
        loc = (" p%s" % p["page"]) if p.get("page") else ""
        txt = p["text"]
        if a.sentences or a.paragraph:
            sp = sentence_spans(txt)
            txt = " ".join("{s%d%s} %s" % (k, "*" if "%s#s%d" % (p["paragraph_id"], k) in cands else "", s) for k, (x, y, s) in enumerate(sp, 1))
        else:
            sp = sentence_spans(txt)
            marks = [k for k in range(1, len(sp) + 1) if "%s#s%d" % (p["paragraph_id"], k) in cands]
            if marks:
                txt += "  <claims: %s>" % ",".join("s%d" % k for k in marks)
        chunk += "[%s%s%s] %s\n" % (p["paragraph_id"], loc, (" " + p["kind"]) if p.get("kind") else "", txt)
        if cur.tell() + len(chunk) > a.part_chars and cur.tell():
            parts.append(cur.getvalue())
            cur = io.StringIO()
            cur.write("== %s (continued)\n" % (sec or "-"))
        cur.write(chunk)
    parts.append(cur.getvalue())
    k = max(1, min(a.part, len(parts)))
    src = next(s for s in c["sources"] if s["source_id"] == sid)
    print("SOURCE %s | %s | %s | part %d of %d" % (sid, (src.get("title") or "")[:80], src.get("iri"), k, len(parts)))
    print(parts[k - 1])
    print("NOW: write %s/claims-%s-%d.json with the atomic assertions of THIS part only (<= 15, compact form, evidence "
          "\"%s/<paragraph id>|<verbatim minimal phrase>\"), then read on." % (wd(), sid, k, sid))
    if k < len(parts):
        print("NEXT: python3 %s/nanopub.py read --source %s --part %d%s" % (HERE, sid, k + 1, (" --section '%s'" % a.section) if a.section else ""))
    else:
        rest = [s["source_id"] for s in c["sources"] if s["source_id"] != sid]
        print("end of %s.%s" % (sid, (" Other sources: %s" % ", ".join(rest)) if rest else ""))
    return 0


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------
AKEYS = {"st": "statement", "s": "subject", "p": "predicate", "o": "object", "v": "value", "u": "unit", "c": "conditions",
         "q": "qualifiers", "et": "evidence_type", "e": "evidence", "cf": "confidence", "k": "kind", "g": "group",
         "n": "note", "neg": "negated", "x": "cross_paper", "given": "given_claim", "vd": "verdict",
         "claim": "statement", "text": "statement", "assertion": "statement", "relation": "predicate", "rel": "predicate",
         "head": "subject", "tail": "object", "evidence_strength": "evidence_type", "strength": "evidence_type",
         "condition": "conditions", "scope": "qualifiers", "type": "kind", "from": "group"}


def expand_claim(x):
    if not isinstance(x, dict):
        return None
    y = OrderedDict()
    for k, v in x.items():
        y[AKEYS.get(k, k)] = v
    y["evidence"] = [K.ev_from_str(e) for e in as_list(y.get("evidence"))]
    for k in ("conditions", "qualifiers"):
        if isinstance(y.get(k), str):
            y[k] = [z.strip() for z in re.split(r";|；", y[k]) if z.strip()]
        elif isinstance(y.get(k), dict):
            y[k] = ["%s: %s" % kv for kv in y[k].items()]
        else:
            y[k] = [str(z) for z in as_list(y.get(k))]
    return y


def load_claim_files(path):
    files = []
    if os.path.isfile(path):
        files.append(path)
    files += sorted(f for f in glob.glob(os.path.join(os.path.dirname(path), "claims*.json")) if f != path)
    if not files:
        sys.exit("no %s/claims*.json yet: write the assertion parts first (SKILL.md step 3)" % os.path.dirname(path))
    claims, extra, errs, ids = [], OrderedDict(), [], set()
    for f in files:
        o = jload(f)
        if o is None:
            errs.append("%s is not valid JSON (fix or delete it)" % os.path.basename(f))
            continue
        if isinstance(o, list):
            o = {"assertions": o}
        for x in as_list(o.get("assertions") or o.get("claims") or o.get("nanopubs")):
            y = expand_claim(x)
            if not y:
                continue
            cid = str(y.get("id") or "A%d" % (len(claims) + 1))
            if cid in ids:
                k = 2
                while "%s_%d" % (cid, k) in ids:
                    k += 1
                cid = "%s_%d" % (cid, k)
            ids.add(cid)
            y["id"] = cid
            y["_file"] = os.path.basename(f)
            claims.append(y)
        for k, v in o.items():
            if k in ("assertions", "claims", "nanopubs"):
                continue
            if isinstance(v, list):
                extra[k] = as_list(extra.get(k)) + v
            elif isinstance(v, dict) and isinstance(extra.get(k), dict):
                extra[k].update(v)
            else:
                extra[k] = v
    return claims, extra, files, errs


class Ctx:
    def __init__(self, corpus):
        self.c = corpus
        self.sources = {s["source_id"]: s for s in corpus["sources"]}
        self.par = {(p["source_id"], p["paragraph_id"]): p for p in corpus["paragraphs"]}
        self.by_pid = defaultdict(list)
        for p in corpus["paragraphs"]:
            self.by_pid[p["paragraph_id"]].append(p)
            for alt in p.get("alt_ids") or []:
                self.by_pid[alt["id"]].append(p)
        self.checks, self.reviews, self.fixes = [], [], []
        self.n_ev = self.n_verified = self.n_auto = self.n_trim = 0

    def src_of(self, s):
        return source_of(self.sources, s)

    def paragraph(self, sid, pid, quote, where):
        """locate paragraph by id; relocate by quote when the id is wrong."""
        p = self.par.get((sid, pid)) if sid else None
        if p is None and pid in self.by_pid:
            cand = [q for q in self.by_pid[pid] if not sid or q["source_id"] == sid]
            if cand:
                p = cand[0]
        if p is None and pid and "#s" in pid:
            return self.paragraph(sid, pid.split("#s")[0], quote, where)
        if quote and (p is None or not find_span(p["text"], quote)):
            hits = [x for x in self.c["paragraphs"] if (not sid or x["source_id"] == sid) and find_span(x["text"], quote)]
            if hits:
                if p is not None or pid:
                    self.fixes.append("%s: quote found in %s/%s, not in '%s' -> relocated" % (where, hits[0]["source_id"], hits[0]["paragraph_id"], pid))
                p = hits[0]
        return p


def source_of(sources, s):
    """source id from an id, DOI, file name or file stem (case-insensitive)."""
    if s in sources:
        return s
    if s:
        ls = str(s).lower()
        for k, v in sources.items():
            if K.norm_doi(s) == K.norm_doi(v.get("doi")) or ls == k.lower():
                return k
        for k, v in sources.items():
            for f in v.get("files") or []:
                fn = f["file"].lower()
                if ls in (fn, os.path.splitext(fn)[0]):
                    return k
    if not s and len(sources) == 1:
        return next(iter(sources))
    return None


def names_of(x):
    if isinstance(x, dict):
        return [str(x.get("name") or x.get("label") or x.get("id") or "")] + [str(a) for a in as_list(x.get("aliases"))]
    return [str(x)] if x not in (None, "") else []


def present(names, text):
    lt = loose(text)
    for n in names:
        ln = loose(n)
        if ln and len(ln) >= 2 and ln in lt:
            return n
    # most tokens present (e.g. "0.5 mg/mL ADT" vs "0.5 mg/mL is below ...")
    for n in names:
        toks = [loose(t) for t in re.findall(r"[A-Za-z0-9.]+|[一-鿿]+", n or "") if len(loose(t)) >= 2]
        if len(toks) >= 2 and sum(1 for t in toks if t in lt) >= 0.6 * len(toks):
            return n
    # head word match (e.g. "the Transformer (big)" vs "Transformer")
    for n in names:
        for w in sorted(re.findall(r"[A-Za-z][A-Za-z0-9\-]{3,}|[一-鿿]{2,}", n or ""), key=len, reverse=True)[:2]:
            if loose(w) and loose(w) in lt:
                return w
    return None


def min_span(text, sent_spans, need_nums, need_names):
    """smallest sentence window that contains all needed numbers and at least one name."""
    best = None
    for i in range(len(sent_spans)):
        for j in range(i, min(i + 3, len(sent_spans))):
            a, b = sent_spans[i][0], sent_spans[j][1]
            seg = text[a:b]
            nums = set(numbers(seg))
            if need_nums - nums:
                continue
            if need_names and not present(need_names, seg):
                continue
            if best is None or (b - a) < (best[1] - best[0]):
                best = (a, b)
            break
    return best


def resolve_evidence(X, claim, ev, where, need_nums, names, cond_nums=frozenset(), other_nums=frozenset()):
    X.n_ev += 1
    if isinstance(ev, str):
        ev = {"paragraph": ev}
    ev = dict(ev)
    for k in ("paragraph_id", "para", "pid", "block", "location", "locator", "loc"):
        if k in ev and not ev.get("paragraph"):
            ev["paragraph"] = ev.pop(k)
    for k in ("source_id", "paper", "doc"):
        if k in ev and not ev.get("source"):
            ev["source"] = ev.pop(k)
    if "text" in ev and not ev.get("quote"):
        ev["quote"] = ev.pop("text")
    sid = X.src_of(ev.get("source"))
    pid = str(ev.get("paragraph") or "")
    q = norm_space(ev.get("quote") or "")
    if not sid and pid in X.by_pid and len({p["source_id"] for p in X.by_pid[pid]}) == 1:
        sid = X.by_pid[pid][0]["source_id"]
    p = X.paragraph(sid, pid, q, where)
    if p is None:
        X.checks.append("%s: evidence '%s/%s' not found (use the paragraph ids printed by nanopub.py read)" % (where, ev.get("source") or "", pid))
        return OrderedDict([("source", sid or ev.get("source")), ("paragraph", pid), ("quote", q), ("resolved", False)])
    sid = p["source_id"]
    text = p["text"]
    spans = sentence_spans(text)
    out = OrderedDict([("source", sid), ("paragraph", p["paragraph_id"])])
    if p.get("page"):
        out["page"] = p["page"]
    if p.get("section"):
        out["section"] = p["section"]
    if p.get("kind") in ("table_row", "table_header", "caption"):
        out["object"] = p["kind"]
        if p.get("table_header"):
            out["table_header"] = p["table_header"]
    how = "agent quote, verbatim"
    sp = find_span(text, q) if q else None
    if q and not sp:
        out["quote_agent"] = q
        how = "agent quote not verbatim -> replaced by the minimal source span"
        X.fixes.append("%s: quote not verbatim in %s/%s -> replaced by source text" % (where, sid, p["paragraph_id"]))
        X.n_auto += 1
    if sp:
        X.n_verified += 1
        a, b = sp
        seg = text[a:b]
        # sufficiency: the quote must carry the assertion's value numbers (extend to the sentence(s) that do);
        # condition numbers only pull in the rest of the sentence the quote already sits in
        cm = cond_nums - set(numbers(seg))
        if cm:
            cover = [(x, y) for x, y, _ in spans if x < b and y > a]
            if cover and cm <= set(numbers(text[cover[0][0]:cover[-1][1]])):
                a, b = min(a, cover[0][0]), max(b, cover[-1][1])
                how = "agent quote extended to its whole sentence (conditions %s)" % ", ".join(sorted(cm))
        miss = need_nums - set(numbers(seg)) - set(other_nums)  # another evidence item of the claim may carry them
        if miss and p.get("kind") not in ("table_row",):
            ms = min_span(text, spans, need_nums, [])
            if ms and ms[0] <= a and ms[1] >= b or (ms and set(numbers(text[ms[0]:ms[1]])) >= need_nums):
                a, b = min(a, ms[0]), max(b, ms[1])
                how = "agent quote extended to the sentence(s) carrying %s" % ", ".join(sorted(miss))
                X.fixes.append("%s: quote lacked %s -> extended to the sentence that states it" % (where, ", ".join(sorted(miss))))
        # minimality: whole-paragraph quotes are trimmed to the smallest sufficient sentence window
        if len(words(text[a:b])) > 70 and len(spans) > 2:
            ms = min_span(text, spans, need_nums, names)
            if ms and (ms[1] - ms[0]) < (b - a) * 0.7:
                a, b = ms
                how = "agent quote was not minimal (%d words) -> trimmed to the sufficient sentence window" % len(words(seg))
                X.fixes.append("%s: quote spanned most of the paragraph -> trimmed to the minimal sufficient sentence(s)" % where)
                X.n_trim += 1
    else:
        ms = min_span(text, spans, need_nums, names) or min_span(text, spans, set(), names) or min_span(text, spans, need_nums, [])
        if ms is None:
            ms = (spans[0][0], spans[0][1]) if spans else (0, len(text))
            how = "no sentence carries the assertion's numbers/names -> first sentence (UNSUPPORTED?)"
        elif not q:
            how = "auto: minimal sentence window with the assertion's numbers/names"
            X.n_auto += 1
        a, b = ms
    out["quote"] = text[a:b]
    out["char_start"], out["char_end"] = a, b
    sk = [k for k, (x, y, s) in enumerate(spans, 1) if x < b and y > a]
    out["sentences"] = sk
    out["locator"] = "%s/%s#s%s" % (sid, p["paragraph_id"], ("%d-%d" % (sk[0], sk[-1])) if len(sk) > 1 else (sk[0] if sk else 1))
    out["prefix"] = text[max(0, a - 40):a]
    out["suffix"] = text[b:b + 40]
    out["quote_method"] = how
    out["resolved"] = True
    out["_text"] = text
    out["_sent"] = " ".join(s for k, (x, y, s) in enumerate(spans, 1) if k in sk) or text[a:b]
    return out


def assertion_numbers(cl):
    """(value numbers, condition numbers): value numbers = value + statement numbers that are not condition/name numbers."""
    name_nums = set(numbers(" ".join(names_of(cl.get("subject")) + names_of(cl.get("object")))))
    cond = set(n for z in cl.get("conditions") or [] for n in numbers(str(z))) | \
        set(n for z in cl.get("qualifiers") or [] for n in numbers(str(z)))
    val = set(numbers(str(cl.get("value") or "")))
    # "152-layer", "3-layer", "two 16-bit": numbers that are part of a compound word name a thing, not a value
    stt = re.sub(r"\b\d+(?:\.\d+)?-(?=[A-Za-z])|(?<=[A-Za-z])-\d+(?:\.\d+)?\b", " ", cl.get("statement") or "")
    st = set(numbers(stt)) - cond - name_nums
    return (val | st) - name_nums, cond - name_nums - val


def check_atomic(X, cl, where):
    st = cl.get("statement") or ""
    w = len(words(st))
    rng = re.compile(r"(\d(?:[\d.]*))\s*(?:[–—-]|to|~|～)\s*(\d[\d.]*)")
    collapse = lambda t: rng.sub(r"\1", t or "")  # a range "20–25" is one value
    cond = set(n for z in (cl.get("conditions") or []) + (cl.get("qualifiers") or []) for n in numbers(collapse(str(z))))
    nums = set(numbers(collapse(st))) - set(numbers(" ".join(names_of(cl.get("subject")) + names_of(cl.get("object"))))) - cond
    flags = []
    if ";" in st or "；" in st:
        flags.append("contains ';'")
    if re.search(r"\brespectively\b|分别", st, re.I):
        flags.append("'respectively' packs several values")
    if len(nums) >= 4:
        flags.append("%d different numbers" % len(nums))
    if w > 45:
        flags.append("%d words" % w)
    if flags:
        X.checks.append("%s: not atomic (%s) -> split into one assertion per subject-predicate-object(-value); keep a shared \"g\" group id"
                        % (where, ", ".join(flags)))
        return "compound"
    halves = [h for h in re.split(r",?\s+\b(?:and|while|whereas|but|although)\b\s+|[,，]\s*(?:并且|而且|同时|但)|并且|而且", st) if h.strip()]
    if MULTI_CLAUSE.search(st) or (len(halves) >= 2 and sum(1 for h in halves if len(words(h)) >= 3 and VERBISH.search(h)) >= 2):
        X.reviews.append("%s: may join two claims ('%s...') -- split if each part can be true/false on its own" % (where, st[:70]))
        return "possibly_compound"
    return "atomic"


def build_claims(X, claims):
    out = []
    seen = {}
    for cl in claims:
        where = "assertion %s" % cl["id"]
        st = norm_space(str(cl.get("statement") or ""))
        cl["statement"] = st
        given = cl.get("given_claim")
        verdict = (cl.get("verdict") or "").strip().lower().replace(" ", "_") or None
        if verdict and verdict not in VERDICTS:
            X.reviews.append("%s: verdict '%s' -> use one of %s" % (where, verdict, ", ".join(VERDICTS)))
        if not st and given:
            st = cl["statement"] = norm_space(str(given))
        if not st:
            X.checks.append("%s: empty statement (\"st\")" % where)
            continue
        pred_raw = str(cl.get("predicate") or "").strip()
        pk = pred_raw.lower().replace(" ", "_").replace("-", "_")
        pred = SYN.get(pk)
        if not pred and pk:
            pred = pk if re.match(r"^[a-z][a-z0-9_]{1,40}$", pk) else slug(pred_raw).replace("-", "_")
            X.reviews.append("%s: predicate '%s' is not in the controlled vocabulary -> kept as custom term cv:%s "
                             "(prefer one of: %s)" % (where, pred_raw, pred, ", ".join(list(PREDICATES)[:14])))
        if not pred:
            X.checks.append("%s: no predicate (\"p\")" % where)
            pred = "related_to"
        elif pred != pk and pk:
            cl["predicate_original"] = pred_raw
        cl["predicate"] = pred
        if cl.get("subject") in (None, "", []):
            X.checks.append("%s: no subject (\"s\")" % where)
        if cl.get("object") in (None, "", []) and not cl.get("value"):
            if pred == "has_value":
                X.checks.append("%s: has_value needs \"v\" (value) or an object" % where)
            else:
                X.checks.append("%s: no object (\"o\")" % where)
        et_raw = str(cl.get("evidence_type") or "").strip().lower()
        et = et_raw if et_raw in EVIDENCE_TYPES else EVT_SYN.get(et_raw)
        if not et:
            et = "direct"
            if et_raw:
                X.reviews.append("%s: evidence type '%s' unknown -> direct (use %s)" % (where, et_raw, "/".join(EVIDENCE_TYPES)))
        kind = str(cl.get("kind") or "").lower() or None
        if kind and kind not in CLAIM_KINDS:
            X.reviews.append("%s: kind '%s' (known: %s)" % (where, kind, ", ".join(CLAIM_KINDS)))
        cl["atomicity"] = check_atomic(X, cl, where)
        names = names_of(cl.get("subject")) + names_of(cl.get("object"))
        need, cond_need = assertion_numbers(cl)
        evs = []
        if not cl["evidence"]:
            if verdict in ("not_found", "cannot_determine"):
                pass
            else:
                X.checks.append("%s: no evidence (\"e\": [\"S1/<paragraph id>|<verbatim phrase>\"])" % where)
        raw_q = [(i, str(ev.get("quote") or "") if isinstance(ev, dict) else "") for i, ev in enumerate(cl["evidence"])]
        for i, ev in enumerate(cl["evidence"]):
            other = set(n for j, q in raw_q if j != i for n in numbers(q))
            evs.append(resolve_evidence(X, cl, ev, "%s evidence %d" % (where, i + 1), need, names, cond_need, other))
        ok = [e for e in evs if e.get("resolved")]
        srcs = sorted({e["source"] for e in ok})
        if len(srcs) > 1 and not cl.get("cross_paper"):
            X.checks.append("%s: evidence from %s -- one assertion must rest on ONE paper (split it, or mark \"x\": true for an "
                            "explicit cross-paper comparison)" % (where, " + ".join(srcs)))
        # numbers must be in the evidence
        ev_text = " ".join(e["_text"] for e in ok)
        ev_quote = " ".join(e["quote"] for e in ok)
        missing_par = sorted(n for n in need | cond_need if n not in set(numbers(ev_text)))
        if ok and missing_par:
            X.checks.append("%s: number(s) %s not in the cited evidence paragraph(s) -- cite the paragraph/table row that states "
                            "them or correct the value" % (where, ", ".join(missing_par)))
        # subject / object presence
        flags = []
        if ok:
            sp = present(names_of(cl.get("subject")), ev_text)
            op = present(names_of(cl.get("object")), ev_text) if cl.get("object") else True
            if not sp and not op:
                X.reviews.append("%s: neither subject nor object appears in the evidence -- wrong paragraph or subject confusion?" % where)
                flags.append("subject_object_not_in_evidence")
            elif not sp:
                if not any(e.get("object") == "table_row" for e in ok):
                    X.reviews.append("%s: subject '%s' does not appear in the evidence (pronoun/implicit is fine; else fix)" % (where, names_of(cl.get("subject"))[:1]))
                flags.append("subject_implicit")
            elif not op:
                flags.append("object_implicit")
                if pred in COMPARATIVE:
                    X.reviews.append("%s: comparison target '%s' not in the evidence" % (where, names_of(cl.get("object"))[:1]))
        # hedging / citation / negation consistency, judged on the evidence sentence(s)
        sent = " ".join(e["_sent"] for e in ok)
        if ok and et in ("direct", "method", "indirect") and HEDGE.search(ev_quote):
            cl["evidence_type_agent"] = et
            et = "hypothesis"
            X.fixes.append("%s: evidence is hedged ('%s') -> evidence_type hypothesis" % (where, HEDGE.search(ev_quote).group(0)))
        elif ok and et == "direct" and HEDGE.search(sent):
            X.reviews.append("%s: the evidence sentence is hedged ('%s') -- is this a hypothesis?" % (where, HEDGE.search(sent).group(0)))
            flags.append("hedged_context")
        if ok and et == "direct" and CITED.search(ev_quote) and not OWN_WORK.search(ev_quote):
            X.reviews.append("%s: the evidence cites other work ('%s') -- use evidence type 'cited' if the finding is not this paper's"
                             % (where, CITED.search(ev_quote).group(0)))
            flags.append("citation_in_evidence")
        negq = bool(NEG.search(ev_quote))
        negs = bool(NEG.search(st)) or bool(cl.get("negated")) or pred == "no_effect_on" or et == "negative"
        if negs and not negq and NULL_RX.search(ev_quote):
            negq = True  # "remained comparable", "no difference": a null result without a negation word
        if ok and negq != negs and verdict not in ("not_found", "contradicted", "not_supported", "cannot_determine", "partially_supported"):
            X.reviews.append("%s: polarity differs -- the %s negated but the %s not" % (
                where, "evidence is" if negq else "assertion is", "assertion is" if negq else "evidence is"))
            flags.append("polarity_mismatch")
        if verdict == "supported" and not ok:
            X.checks.append("%s: verdict supported without resolvable evidence" % where)
        cl["evidence_type"] = et
        cl["evidence"] = evs
        cl["sources"] = srcs
        cl["flags"] = flags
        # confidence basis (reproducible)
        basis = []
        if ok and all(e["quote_method"].startswith("agent quote, verbatim") or e["quote_method"].startswith("agent quote extended")
                      or e["quote_method"].startswith("agent quote was not minimal") for e in ok):
            basis.append("verbatim evidence")
        elif ok:
            basis.append("evidence span selected by script")
        if need or cond_need:
            basis.append("numbers %s" % ("found in evidence" if not missing_par else "MISSING: " + ",".join(missing_par)))
        basis.append("evidence type %s" % et)
        if flags:
            basis.append("flags: " + ",".join(flags))
        if not ok:
            conf = "none"
        elif et in ("hypothesis",) or missing_par or "subject_object_not_in_evidence" in flags or "polarity_mismatch" in flags:
            conf = "low"
        elif et in ("indirect", "cited", "background") or flags or "selected by script" in basis[0]:
            conf = "medium"
        else:
            conf = "high"
        if cl.get("confidence") and str(cl["confidence"]).lower() != conf:
            cl["confidence_agent"] = cl["confidence"]
        cl["confidence"] = conf
        cl["confidence_basis"] = "; ".join(basis)
        # duplicates
        key = (norm_name(" ".join(names_of(cl.get("subject")))), pred, norm_name(" ".join(names_of(cl.get("object")))),
               norm_name(str(cl.get("value") or "")), tuple(sorted(norm_name(z) for z in cl.get("conditions") or [])))
        if key in seen:
            first = seen[key]
            first["evidence"] += [e for e in evs if e.get("resolved") and e["locator"] not in {x.get("locator") for x in first["evidence"]}]
            first.setdefault("merged_duplicates", []).append(cl["id"])
            X.fixes.append("%s: same subject/predicate/object/value/conditions as %s -> merged into it" % (where, first["id"]))
            continue
        seen[key] = cl
        out.append(cl)
    # near-duplicate statements
    toks = [(c["id"], set(re.findall(r"\w+", c["statement"].lower()))) for c in out]
    for i in range(len(toks)):
        for j in range(i + 1, len(toks)):
            a, b = toks[i][1], toks[j][1]
            if a and b and len(a & b) / len(a | b) > 0.85:
                X.reviews.append("assertions %s and %s are near-duplicates -- merge or make the difference explicit" % (toks[i][0], toks[j][0]))
    return out


def coverage(X, corpus, claims, raw):
    """which claim-candidate sentences are bound to at least one assertion."""
    used = set()
    for cl in claims:
        for e in cl["evidence"]:
            if e.get("resolved"):
                for k in e.get("sentences") or []:
                    used.add("%s/%s#s%d" % (e["source"], e["paragraph"], k))
    res = OrderedDict()
    target = [str(x) for x in as_list(raw.get("target_paragraphs"))]
    for s in corpus["sources"]:
        ps = [p for p in corpus["paragraphs"] if p["source_id"] == s["source_id"]]
        if target:
            ps = [p for p in ps if p["paragraph_id"] in target or "%s/%s" % (s["source_id"], p["paragraph_id"]) in target]
        cc = claim_candidates(ps)
        cov = [c for c in cc if "%s/%s" % (s["source_id"], c["loc"]) in used]
        unc = [c for c in cc if "%s/%s" % (s["source_id"], c["loc"]) not in used]
        res[s["source_id"]] = {"candidate_sentences": len(cc), "covered": len(cov),
                               "uncovered_top": [{"loc": c["loc"], "text": c["text"][:200]} for c in sorted(unc, key=lambda c: -c["score"])[:12]]}
        if target:
            # every sentence of a targeted paragraph should be decomposed (or declared non-claim)
            allsent = ["%s/%s#s%d" % (s["source_id"], p["paragraph_id"], k) for p in ps for k in range(1, len(sentence_spans(p["text"])) + 1)]
            skipped = set(str(x) for x in as_list(raw.get("non_claim_sentences")))
            miss = [x for x in allsent if x not in used and x not in skipped and x.split("/", 1)[1] not in skipped]
            res[s["source_id"]]["target_sentences"] = len(allsent)
            res[s["source_id"]]["target_uncovered"] = miss
            if miss:
                X.reviews.append("target paragraph sentence(s) without an assertion: %s -- decompose them or list them in "
                                 "\"non_claim_sentences\" with the reason" % ", ".join(miss[:12]))
    return res


# ---------------------------------------------------------------------------
# RDF (quads) -> TriG / N-Quads / JSON-LD
# ---------------------------------------------------------------------------

def I(x):
    return ("iri", x)


def L(v, dtype=None, lang=None):
    return ("lit", str(v), dtype, lang)


def P_(q):
    p, l = q.split(":", 1)
    return PFX[p] + l


XSD = PFX["xsd"]


def build_quads(claims, corpus, case_id, base, now):
    quads = []
    srcs = {s["source_id"]: s for s in corpus["sources"]}
    ents = OrderedDict()

    def ent(x, sid):
        nm = names_of(x)[0] if names_of(x) else "unknown"
        eid = str(x.get("id")) if isinstance(x, dict) and x.get("id") else nm
        iri = base + "entity/" + slug(eid)
        if iri not in ents:
            ents[iri] = {"label": nm, "aliases": names_of(x)[1:], "sources": set()}
        ents[iri]["sources"].add(sid)
        return iri
    for cl in claims:
        sid = cl["sources"][0] if cl["sources"] else (next(iter(srcs)) if srcs else "S1")
        this = base + "np/" + slug(cl["id"])
        sub = this + "#"
        H, A, PV, PI = I(sub + "Head"), I(sub + "assertion"), I(sub + "provenance"), I(sub + "pubinfo")
        q = []
        q += [(I(this), I(P_("rdf:type")), I(P_("np:Nanopublication")), H),
              (I(this), I(P_("np:hasAssertion")), A, H), (I(this), I(P_("np:hasProvenance")), PV, H),
              (I(this), I(P_("np:hasPublicationInfo")), PI, H)]
        s_iri = ent(cl.get("subject") or "unknown", sid)
        pred_iri = VOCAB_NS + cl["predicate"]
        claim = I(sub + "claim")
        if cl["predicate"] == "has_value" and cl.get("value"):
            q.append((I(s_iri), I(pred_iri), L(("%s %s" % (cl["value"], cl.get("unit") or "")).strip()), A))
        elif cl.get("object") not in (None, "", []):
            o_iri = ent(cl["object"], sid)
            q.append((I(s_iri), I(pred_iri), I(o_iri), A))
        elif cl.get("value"):
            q.append((I(s_iri), I(pred_iri), L(cl["value"]), A))
        q += [(claim, I(P_("rdf:type")), I(VOCAB_NS + "AtomicClaim"), A),
              (claim, I(P_("rdfs:label")), L(cl["statement"]), A),
              (claim, I(VOCAB_NS + "subject"), I(s_iri), A),
              (claim, I(VOCAB_NS + "predicate"), I(pred_iri), A)]
        if cl.get("object") not in (None, "", []):
            q.append((claim, I(VOCAB_NS + ("metric" if cl["predicate"] == "has_value" else "object")), I(ent(cl["object"], sid)), A))
        if cl.get("value") not in (None, ""):
            q.append((claim, I(VOCAB_NS + "value"), L(cl["value"]), A))
        if cl.get("unit"):
            q.append((claim, I(VOCAB_NS + "unit"), L(cl["unit"]), A))
        for z in cl.get("conditions") or []:
            q.append((claim, I(VOCAB_NS + "condition"), L(z), A))
        for z in cl.get("qualifiers") or []:
            q.append((claim, I(VOCAB_NS + "qualifier"), L(z), A))
        if cl.get("kind"):
            q.append((claim, I(VOCAB_NS + "claimKind"), I(VOCAB_NS + str(cl["kind"])), A))
        neg = bool(cl.get("negated")) or cl["predicate"] == "no_effect_on" or cl["evidence_type"] == "negative"
        q.append((claim, I(VOCAB_NS + "polarity"), L("negative" if neg else "positive"), A))
        for iri in {s_iri} | ({ent(cl["object"], sid)} if cl.get("object") not in (None, "", []) else set()):
            q.append((I(iri), I(P_("rdfs:label")), L(ents[iri]["label"]), A))
        # provenance
        q += [(A, I(VOCAB_NS + "evidenceType"), I(VOCAB_NS + cl["evidence_type"]), PV),
              (A, I(VOCAB_NS + "confidence"), L(cl["confidence"]), PV),
              (A, I(VOCAB_NS + "confidenceBasis"), L(cl["confidence_basis"]), PV),
              (A, I(VOCAB_NS + "atomicity"), L(cl["atomicity"]), PV)]
        if cl.get("verdict"):
            q.append((A, I(VOCAB_NS + "verdict"), I(VOCAB_NS + cl["verdict"]), PV))
        if cl.get("given_claim"):
            q.append((A, I(VOCAB_NS + "givenClaim"), L(cl["given_claim"]), PV))
        if cl.get("note"):
            q.append((A, I(P_("rdfs:comment")), L(cl["note"]), PV))
        for s_ in cl["sources"]:
            q.append((A, I(P_("prov:wasDerivedFrom")), I(srcs[s_]["iri"]), PV))
            q.append((A, I(P_("cito:citesAsEvidence")), I(srcs[s_]["iri"]), PV))
        for k, e in enumerate([e for e in cl["evidence"] if e.get("resolved")], 1):
            ev = I(sub + "evidence-%d" % k)
            src = srcs[e["source"]]
            q += [(A, I(VOCAB_NS + "hasEvidence"), ev, PV), (ev, I(P_("rdf:type")), I(P_("oa:SpecificResource")), PV),
                  (ev, I(P_("oa:hasSource")), I(src["iri"]), PV),
                  (ev, I(VOCAB_NS + "sourceId"), L(e["source"]), PV),
                  (ev, I(VOCAB_NS + "paragraphId"), L(e["paragraph"]), PV),
                  (ev, I(VOCAB_NS + "locator"), L(e["locator"]), PV)]
            if e.get("page"):
                q.append((ev, I(VOCAB_NS + "page"), L(e["page"], XSD + "integer"), PV))
            if e.get("section"):
                q.append((ev, I(VOCAB_NS + "section"), L(e["section"]), PV))
            qs, ps_ = I(sub + "evidence-%d-quote" % k), I(sub + "evidence-%d-position" % k)
            q += [(ev, I(P_("oa:hasSelector")), qs, PV), (qs, I(P_("rdf:type")), I(P_("oa:TextQuoteSelector")), PV),
                  (qs, I(P_("oa:exact")), L(e["quote"]), PV), (qs, I(P_("oa:prefix")), L(e["prefix"]), PV),
                  (qs, I(P_("oa:suffix")), L(e["suffix"]), PV),
                  (ev, I(P_("oa:hasSelector")), ps_, PV), (ps_, I(P_("rdf:type")), I(P_("oa:TextPositionSelector")), PV),
                  (ps_, I(P_("oa:start")), L(e["char_start"], XSD + "nonNegativeInteger"), PV),
                  (ps_, I(P_("oa:end")), L(e["char_end"], XSD + "nonNegativeInteger"), PV)]
        # pubinfo: paper metadata (only values found in the material) + generation info
        for s_ in cl["sources"]:
            src = srcs[s_]
            pi = I(src["iri"])
            if src.get("title"):
                q.append((pi, I(P_("dct:title")), L(src["title"]), PI))
            for au in src.get("authors") or []:
                q.append((pi, I(P_("dct:creator")), L(au), PI))
            if src.get("doi"):
                q.append((pi, I(P_("bibo:doi")), L(K.norm_doi(src["doi"])), PI))
            if src.get("arxiv"):
                q.append((pi, I(P_("dct:identifier")), L("arXiv:" + src["arxiv"] + (src.get("version") or "")), PI))
            if src.get("version"):
                q.append((pi, I(P_("pav:version")), L(src["version"]), PI))
            if src.get("year"):
                q.append((pi, I(P_("dct:issued")), L(src["year"], XSD + "gYear"), PI))
            if src.get("pmcid"):
                q.append((pi, I(P_("dct:identifier")), L(src["pmcid"]), PI))
            if src.get("journal"):
                q.append((pi, I(VOCAB_NS + "journal"), L(src["journal"]), PI))
            for k_ in ("volume", "issue"):
                if src.get(k_):
                    q.append((pi, I(PFX["bibo"] + k_), L(src[k_]), PI))
            if src.get("version_date"):
                q.append((pi, I(VOCAB_NS + "versionDate"), L(src["version_date"]), PI))
            if src.get("license"):
                q.append((pi, I(P_("dct:license")), I(src["license"]) if str(src["license"]).startswith("http") else L(src["license"]), PI))
            if src.get("sha256"):
                q.append((pi, I(VOCAB_NS + "sha256"), L(src["sha256"]), PI))
        q += [(I(this), I(P_("dct:created")), L(now, XSD + "dateTime"), PI),
              (I(this), I(P_("prov:wasGeneratedBy")), L("%s (agent-written assertions, script-verified evidence)" % VERSION), PI),
              (I(this), I(VOCAB_NS + "caseId"), L(case_id), PI),
              (I(this), I(VOCAB_NS + "publicationStatus"), L("local, unsigned, not published to a nanopub server"), PI)]
        body = sorted(nq_line(x) for x in q if x[3] in (A, PV))
        h = hashlib.sha256("".join(body).encode()).hexdigest()
        q.append((I(this), I(VOCAB_NS + "contentHash"), L("sha256:" + h), PI))
        cl["nanopub_iri"] = this
        cl["content_hash"] = "sha256:" + h
        quads += q
    return quads, ents


def _esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def term_nt(t):
    if t[0] == "iri":
        return "<%s>" % t[1].replace(" ", "%20").replace(">", "%3E").replace("<", "%3C")
    s = '"%s"' % _esc(t[1])
    if t[2]:
        s += "^^<%s>" % t[2]
    elif t[3]:
        s += "@" + t[3]
    return s


def nq_line(q):
    return "%s %s %s %s .\n" % (term_nt(q[0]), term_nt(q[1]), term_nt(q[2]), term_nt(q[3]))


LOCAL_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]*$")


def term_ttl(t, pfx):
    if t[0] == "iri":
        for p, ns in pfx.items():
            if t[1].startswith(ns) and LOCAL_OK.match(t[1][len(ns):] or "_"):
                if t[1][len(ns):]:
                    return "%s:%s" % (p, t[1][len(ns):])
        return term_nt(t)
    s = '"%s"' % _esc(t[1])
    if t[2]:
        dt_ = term_ttl(("iri", t[2]), pfx)
        s += "^^" + dt_
    elif t[3]:
        s += "@" + t[3]
    return s


def write_trig(quads, path, base):
    pfx = OrderedDict(PFX)
    pfx["ent"] = base + "entity/"
    by_g = OrderedDict()
    for s, p, o, g in quads:
        by_g.setdefault(g[1], OrderedDict()).setdefault(s, []).append((p, o))
    with open(path, "w", encoding="utf-8") as fh:
        for p, ns in pfx.items():
            fh.write("@prefix %s: <%s> .\n" % (p, ns))
        fh.write("\n")
        for g, subs in by_g.items():
            fh.write("%s {\n" % term_nt(("iri", g)))
            for s, pos in subs.items():
                fh.write("  %s\n" % term_ttl(s, pfx))
                for i, (p, o) in enumerate(pos):
                    fh.write("    %s %s%s\n" % (term_ttl(p, pfx), term_ttl(o, pfx), " ;" if i < len(pos) - 1 else " ."))
            fh.write("}\n\n")


def write_nq(quads, path):
    with open(path, "w", encoding="utf-8") as fh:
        for q in quads:
            fh.write(nq_line(q))


def write_jsonld(quads, path):
    by_g = OrderedDict()
    for s, p, o, g in quads:
        node = by_g.setdefault(g[1], OrderedDict()).setdefault(s[1], OrderedDict([("@id", s[1])]))
        if p[1] == PFX["rdf"] + "type":
            node.setdefault("@type", []).append(o[1])
            continue
        v = {"@id": o[1]} if o[0] == "iri" else (OrderedDict([("@value", o[1])] + ([("@type", o[2])] if o[2] else []) +
                                                            ([("@language", o[3])] if o[3] else [])))
        node.setdefault(p[1], []).append(v)
    doc = {"@context": dict(PFX), "@graph": [OrderedDict([("@id", g), ("@graph", list(n.values()))]) for g, n in by_g.items()]}
    jdump(doc, path)


NQ_RX = re.compile(r'^(<[^<>\s]*>|_:\S+)\s+(<[^<>\s]*>)\s+(<[^<>\s]*>|_:\S+|"(?:[^"\\]|\\.)*"(?:\^\^<[^<>\s]*>|@[A-Za-z\-]+)?)\s+(<[^<>\s]*>)?\s*\.$')


def validate_nq(path):
    n, bad = 0, []
    for i, line in enumerate(open(path, encoding="utf-8"), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        n += 1
        if not NQ_RX.match(line):
            bad.append(i)
    return n, bad


def validate_trig(path):
    """structural parse of the TriG we write; uses rdflib when installed."""
    try:
        import rdflib  # noqa
        ds = rdflib.Dataset()
        ds.parse(path, format="trig")
        return sum(1 for _ in ds.quads((None, None, None, None))), [], "rdflib %s" % rdflib.__version__
    except ImportError:
        pass
    except Exception as e:
        return 0, [str(e)[:200]], "rdflib"
    txt = open(path, encoding="utf-8").read()
    errs = []
    if txt.count("{") != txt.count("}") and not re.search(r'"[^"\n]*[{}][^"\n]*"', txt):
        errs.append("unbalanced graph braces")
    n = len(re.findall(r" [;.]\n", txt))
    return n, errs, "built-in structural check (rdflib not installed)"


def cmd_validate(a):
    paths = a.files or [os.path.join(OUT, "nanopub", x) for x in ("nanopubs.nq", "nanopubs.trig", "nanopubs.jsonld")]
    rc = 0
    for p in paths:
        if p.endswith(".nq"):
            n, bad = validate_nq(p)
            print("%s: %d quads, %d malformed lines%s" % (p, n, len(bad), (" " + str(bad[:5])) if bad else ""))
            rc |= bool(bad)
        elif p.endswith(".trig"):
            n, errs, how = validate_trig(p)
            print("%s: %d statements, %s, %s" % (p, n, how, "; ".join(errs) or "OK"))
            rc |= bool(errs)
        elif p.endswith((".jsonld", ".json")):
            o = jload(p)
            print("%s: %s" % (p, "valid JSON, %d named graphs" % len(o.get("@graph", [])) if isinstance(o, dict) else "INVALID JSON"))
            rc |= not isinstance(o, dict)
    return rc


# ---------------------------------------------------------------------------
# exports + result.json
# ---------------------------------------------------------------------------

def public_claim(cl, ents_iri=None):
    keep = ["id", "statement", "subject", "predicate", "predicate_iri", "object", "value", "unit", "conditions", "qualifiers",
            "kind", "group", "evidence_type", "confidence", "confidence_basis", "atomicity", "verdict", "given_claim", "note",
            "sources", "evidence", "flags", "nanopub_iri", "content_hash", "merged_duplicates", "predicate_original",
            "evidence_type_agent", "confidence_agent", "cross_paper", "negated"]
    out = OrderedDict()
    cl = dict(cl, predicate_iri=VOCAB_NS + cl["predicate"])
    for k in keep:
        v = cl.get(k)
        if v in (None, "", [], {}):
            continue
        if k == "evidence":
            v = [OrderedDict((kk, vv) for kk, vv in e.items() if not kk.startswith("_")) for e in v]
        out[k] = v
    return out


def field_key(f):
    t = str(f)
    zh = (("断言", "assertions"), ("主张", "assertions"), ("结论", "assertions"), ("纳米出版", "nanopubs"), ("证据", "evidence"),
          ("来源", "sources"), ("元数据", "sources"), ("出处", "provenance"), ("质量", "quality"), ("校验", "quality"),
          ("检查", "quality"), ("判定", "verdicts"), ("核验", "verdicts"), ("导出", "exports"), ("文件", "exports"),
          ("统计", "stats"), ("未报告", "not_reported"), ("不确定", "uncertainties"), ("置信", "confidence"),
          ("覆盖", "coverage"), ("关系", "triples"), ("三元组", "triples"), ("实体", "entities"), ("主体", "entities"))
    for k, v in zh:
        if k in t:
            return v
    toks = "_".join(C.field_tokens(t))
    for rx, k in ((r"nanopub|np_", "nanopubs"), (r"(^|_)(assertion|claim|statement|proposition|finding|conclusion)", "assertions"),
                  (r"triple|relation|spo", "triples"), (r"entit|subject|concept", "entities"),
                  (r"verdict|verif|check_result|support", "verdicts"),
                  (r"evidence|anchor|locator|span|quote|citation", "evidence"),
                  (r"provenance|pubinfo|publication_info", "provenance"),
                  (r"(^|_)(source|sources|metadata|paper|papers|document|bibliograph|reference)", "sources"),
                  (r"quality|qc|check|issue|lint|validation|error", "quality"), (r"confiden", "confidence"),
                  (r"export|file|serializ|trig|rdf|jsonld|output", "exports"), (r"cover", "coverage"),
                  (r"stat|summary|count|metric", "stats"), (r"not_reported|missing", "not_reported"),
                  (r"uncertain|limitation", "uncertainties"), (r"change|log|history", "changes")):
        if re.search(rx, toks):
            return k
    return None


def cmd_build(a):
    corpus = load_corpus()
    claims, raw, files, errs = load_claim_files(a.claims)
    X = Ctx(corpus)
    X.checks += errs
    print("assertion files: %s" % ", ".join(os.path.basename(f) for f in files))
    # agent-supplied source metadata must be backed by a verbatim quote
    for sid, md in (raw.get("source_metadata") or {}).items():
        s = X.sources.get(X.src_of(sid) or "")
        sid = s["source_id"] if s else sid
        if not s or not isinstance(md, dict):
            X.checks.append("source_metadata: unknown source %s" % sid)
            continue
        ev = K.ev_from_str(md.get("evidence")) if md.get("evidence") else None
        for k, v in md.items():
            if k == "evidence" or v in (None, ""):
                continue
            hit = ev and (X.paragraph(s["source_id"], str(ev.get("paragraph") or ""), str(v), "source_metadata") or {}).get("text")
            if hit and find_span(hit, str(v)):
                s[k] = v
                s.setdefault("metadata_evidence", {})[k] = "agent, verified in %s/%s" % (s["source_id"], ev.get("paragraph"))
                if k in s.get("metadata_not_reported", []):
                    s["metadata_not_reported"].remove(k)
                s["iri"] = paper_iri(s)
            else:
                X.checks.append("source_metadata %s.%s='%s' is not found verbatim in its evidence paragraph -- metadata must "
                                "come from the material" % (sid, k, v))
    out = build_claims(X, claims)
    cov = coverage(X, corpus, out, raw)
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    case_id = C.case_id(case, case_path) if case_path else "local"
    base = a.base or "https://example.org/np/%s/" % slug(case_id, 40)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    for s in corpus["sources"]:
        s["iri"] = s.get("iri") or paper_iri(s)
    quads, ents = build_quads(out, corpus, case_id, base, now)
    od = os.path.join(OUT, "nanopub")
    os.makedirs(od, exist_ok=True)
    write_trig(quads, os.path.join(od, "nanopubs.trig"), base)
    write_nq(quads, os.path.join(od, "nanopubs.nq"))
    write_jsonld(quads, os.path.join(od, "nanopubs.jsonld"))
    nqn, nqbad = validate_nq(os.path.join(od, "nanopubs.nq"))
    tn, terr, thow = validate_trig(os.path.join(od, "nanopubs.trig"))
    if nqbad or terr:
        X.checks.append("serialization problem: N-Quads bad lines %s; TriG %s" % (nqbad[:5], terr))
    pub = [public_claim(c) for c in out]
    with open(os.path.join(od, "assertions.jsonl"), "w", encoding="utf-8") as fh:
        for c in pub:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    with open(os.path.join(od, "assertions.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "statement", "subject", "predicate", "object", "value", "unit", "conditions", "kind", "evidence_type",
                    "confidence", "verdict", "source", "locator", "page", "quote", "char_start", "char_end", "paper_iri", "nanopub_iri"])
        for c in out:
            for e in [e for e in c["evidence"] if e.get("resolved")] or [{}]:
                w.writerow([c["id"], c["statement"], "; ".join(names_of(c.get("subject"))[:1]), c["predicate"],
                            "; ".join(names_of(c.get("object"))[:1]), c.get("value") or "", c.get("unit") or "",
                            "; ".join(c.get("conditions") or []), c.get("kind") or "", c["evidence_type"], c["confidence"],
                            c.get("verdict") or "", e.get("source", ""), e.get("locator", ""), e.get("page", ""), e.get("quote", ""),
                            e.get("char_start", ""), e.get("char_end", ""),
                            X.sources[e["source"]]["iri"] if e.get("source") in X.sources else "", c.get("nanopub_iri", "")])
    stats = OrderedDict([("assertions", len(out)), ("assertions_written", len(claims)),
                         ("predicates", dict(Counter(c["predicate"] for c in out))),
                         ("evidence_types", dict(Counter(c["evidence_type"] for c in out))),
                         ("confidence", dict(Counter(c["confidence"] for c in out))),
                         ("atomicity", dict(Counter(c["atomicity"] for c in out))),
                         ("kinds", dict(Counter(c.get("kind") or "-" for c in out))),
                         ("verdicts", dict(Counter(c["verdict"] for c in out if c.get("verdict")))),
                         ("evidence_items", X.n_ev), ("quotes_verbatim_from_agent", X.n_verified), ("quotes_selected_by_script", X.n_auto),
                         ("quotes_trimmed_to_minimal", X.n_trim), ("entities", len(ents)), ("quads", len(quads)),
                         ("per_source", {s: sum(1 for c in out if s in c["sources"]) for s in X.sources}),
                         ("coverage", {s: "%d/%d claim-candidate sentences" % (v["covered"], v["candidate_sentences"]) for s, v in cov.items()}),
                         ("checks_open", len(X.checks)), ("reviews", len(X.reviews)), ("auto_fixes", len(X.fixes)),
                         ("serialization", {"nquads_lines": nqn, "nquads_malformed": len(nqbad), "trig": "%s: %s" % (thow, "; ".join(terr) or "OK")})])
    for s, v in stats["per_source"].items():
        if len(X.sources) > 1 and v == 0 and not raw.get("skip_sources"):
            X.reviews.append("source %s has no assertion" % s)
    quality = OrderedDict([("checks", X.checks), ("reviews", X.reviews), ("auto_fixes", X.fixes),
                           ("per_assertion", [OrderedDict([("id", c["id"]), ("atomicity", c["atomicity"]), ("flags", c["flags"]),
                                                           ("confidence", c["confidence"]), ("basis", c["confidence_basis"]),
                                                           ("evidence", [e.get("quote_method") for e in c["evidence"]])]) for c in out]),
                           ("coverage", cov), ("rules", "docs/QUALITY_RULES.md")])
    jdump(quality, os.path.join(od, "quality.json"))
    write_report(out, corpus, stats, X, cov, raw, os.path.join(od, "report.md"))
    print("assertions: %d (%s) | evidence types %s | confidence %s | atomic %s | evidence %d (agent verbatim %d, script-selected %d, "
          "trimmed %d) | %d CHECK, %d REVIEW" % (
              len(out), ", ".join("%s %d" % kv for kv in Counter(c["predicate"] for c in out).most_common(6)),
              dict(stats["evidence_types"]), dict(stats["confidence"]), dict(stats["atomicity"]), X.n_ev, X.n_verified, X.n_auto,
              X.n_trim, len(X.checks), len(X.reviews)))
    print("coverage: " + "; ".join("%s %s" % kv for kv in stats["coverage"].items()))
    for f in X.fixes[:15]:
        print("FIXED: " + f)
    for c in X.checks[:40]:
        print("CHECK: " + c)
    for r in X.reviews[:20]:
        print("REVIEW: " + r)
    if len(X.reviews) > 20:
        print("REVIEW: ... %d more in nanopub/quality.json" % (len(X.reviews) - 20))
    for s, v in cov.items():
        if v["uncovered_top"]:
            print("UNCOVERED %s (claim-like sentences without an assertion; add them if the task asks for them): %s" % (
                s, " | ".join("%s %s" % (u["loc"], u["text"][:70]) for u in v["uncovered_top"][:6])))
    print("exports: %s/{nanopubs.trig (%s), nanopubs.nq (%d quads), nanopubs.jsonld, assertions.jsonl, assertions.csv, quality.json, report.md}"
          % (od, "OK" if not terr else "ERROR", nqn))
    write_result(a, case, case_path, corpus, out, pub, stats, quality, raw, X)
    if X.checks:
        print("=== %d CHECK(s) open: fix the claims files and run nanopub.py build again; outputs are written ===" % len(X.checks))
    return 0


def write_report(out, corpus, stats, X, cov, raw, path):
    srcs = {s["source_id"]: s for s in corpus["sources"]}
    w = io.StringIO()
    w.write("# Nanopublication assertions\n\n")
    w.write("Generated by %s. Assertions are the agent's reading; evidence spans, locations, numbers and metadata were checked by the script.\n\n" % VERSION)
    w.write("## Sources\n\n")
    for s in corpus["sources"]:
        w.write("- **%s** %s — %s%s%s%s\n" % (s["source_id"], s.get("title") or "(title not in material)", s["iri"],
                                              (" | %s" % ", ".join((s.get("authors") or [])[:6]) + (" et al." if len(s.get("authors") or []) > 6 else "")) if s.get("authors") else "",
                                              (" | year %s" % s["year"]) if s.get("year") else "",
                                              (" | version %s" % s["version"]) if s.get("version") else ""))
        if s.get("metadata_not_reported"):
            w.write("  - not in material: %s\n" % ", ".join(s["metadata_not_reported"]))
    w.write("\n## Summary\n\n")
    for k in ("assertions", "predicates", "evidence_types", "confidence", "atomicity", "verdicts", "coverage"):
        w.write("- %s: %s\n" % (k, json.dumps(stats.get(k), ensure_ascii=False)))
    w.write("\n## Assertions\n\n")
    for c in out:
        w.write("### %s — %s\n\n" % (c["id"], c["statement"]))
        w.write("- triple: `%s` —**%s**→ `%s`%s\n" % (names_of(c.get("subject"))[:1], c["predicate"],
                                                      names_of(c.get("object"))[:1] if c.get("object") else "-",
                                                      (" | value **%s**%s" % (c["value"], (" " + c["unit"]) if c.get("unit") else "")) if c.get("value") else ""))
        if c.get("conditions"):
            w.write("- conditions: %s\n" % "; ".join(c["conditions"]))
        w.write("- evidence type: %s | confidence: %s (%s) | atomicity: %s%s\n" % (
            c["evidence_type"], c["confidence"], c["confidence_basis"], c["atomicity"], (" | verdict: %s" % c["verdict"]) if c.get("verdict") else ""))
        for e in c["evidence"]:
            if e.get("resolved"):
                w.write("- `%s`%s: \"%s\"\n" % (e["locator"], (" (page %s)" % e["page"]) if e.get("page") else "", e["quote"]))
            else:
                w.write("- UNRESOLVED evidence %s/%s\n" % (e.get("source"), e.get("paragraph")))
        w.write("\n")
    for k in ("not_reported", "uncertainties", "conflicts"):
        if raw.get(k):
            w.write("## %s\n\n" % k.replace("_", " ").capitalize())
            for x in as_list(raw[k]):
                w.write("- %s\n" % (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)))
            w.write("\n")
    w.write("## Quality checks\n\n")
    for c in X.checks:
        w.write("- CHECK: %s\n" % c)
    for r in X.reviews:
        w.write("- REVIEW: %s\n" % r)
    for f in X.fixes:
        w.write("- FIXED: %s\n" % f)
    if not (X.checks or X.reviews or X.fixes):
        w.write("- none\n")
    open(path, "w", encoding="utf-8").write(w.getvalue())


def write_result(a, case, case_path, corpus, out, pub, stats, quality, raw, X):
    contract, fields = C.find_contract(case) if case else (None, [])
    specs = C.contract_specs(contract) if contract else {}
    sf = jload(os.path.join(wd(), "status.json"), {}) or {}
    user = dict(sf.get("fields") or {})
    if isinstance(raw.get("fields"), dict):
        user.update(raw["fields"])
    srcs = [public_source(s) for s in corpus["sources"]]
    evidence = []
    for c in pub:
        for e in c.get("evidence", []):
            evidence.append(OrderedDict([("assertion", c["id"])] + list(e.items())))
    triples = [OrderedDict([("id", c["id"]), ("subject", names_of(c.get("subject"))[:1][0] if names_of(c.get("subject")) else None),
                            ("predicate", c["predicate"]), ("object", names_of(c.get("object"))[:1][0] if c.get("object") else c.get("value")),
                            ("value", c.get("value")), ("conditions", c.get("conditions")), ("locator", [e.get("locator") for e in c.get("evidence", [])])])
               for c in pub]
    ents = OrderedDict()
    for c in pub:
        for role in ("subject", "object"):
            for n in names_of(c.get(role))[:1]:
                ents.setdefault(norm_name(n), {"name": n, "assertions": []})["assertions"].append(c["id"])
    exports = OrderedDict([("trig", "nanopub/nanopubs.trig"), ("nquads", "nanopub/nanopubs.nq"), ("jsonld", "nanopub/nanopubs.jsonld"),
                           ("assertions_jsonl", "nanopub/assertions.jsonl"), ("assertions_csv", "nanopub/assertions.csv"),
                           ("quality", "nanopub/quality.json"), ("report", "nanopub/report.md"),
                           ("schema", "docs/SCHEMA.md of the skill"), ("serialization_check", stats["serialization"])])
    unc = as_list(raw.get("uncertainties")) + ["open check: " + c for c in X.checks] + ["review: " + r for r in X.reviews[:25]]
    for s in corpus["sources"]:
        if all(f["format"] != "pdf" for f in s["files"]):
            unc.append("%s: locations are the material's paragraph ids; the input has no PDF page numbers" % s["source_id"])
        if s.get("metadata_not_reported"):
            unc.append("%s: metadata not in the material: %s (left empty, not guessed)" % (s["source_id"], ", ".join(s["metadata_not_reported"])))
    for p in corpus.get("problems", []):
        unc.append("material problem: %s: %s" % (os.path.basename(str(p["file"])), p["issue"]))
    unc.append("assertion wording, predicate choice and evidence type are the agent's reading; quotes, offsets, numbers, "
               "metadata and serialization were checked by nanopub.py")
    nps = [OrderedDict([("id", c["id"]), ("nanopub_iri", c.get("nanopub_iri")), ("assertion", OrderedDict(
        [("statement", c["statement"]), ("subject", c.get("subject")), ("predicate", c["predicate_iri"]), ("object", c.get("object")),
         ("value", c.get("value")), ("conditions", c.get("conditions"))])),
        ("provenance", OrderedDict([("evidence_type", c["evidence_type"]), ("confidence", c["confidence"]),
                                    ("confidence_basis", c["confidence_basis"]), ("derived_from", [next(s["iri"] for s in srcs if s["source_id"] == x) for x in c.get("sources", [])]),
                                    ("evidence", c.get("evidence"))])),
        ("pubinfo", OrderedDict([("content_hash", c.get("content_hash")), ("generated_by", VERSION)]))]) for c in pub]
    vals = {"assertions": pub, "nanopubs": nps, "triples": triples, "entities": list(ents.values()),
            "verdicts": [OrderedDict([("id", c["id"]), ("claim", c.get("given_claim") or c["statement"]), ("verdict", c.get("verdict") or
                                       ("supported" if c["confidence"] in ("high", "medium") else "partially_supported")),
                                      ("evidence", [e.get("locator") for e in c.get("evidence", [])]), ("confidence", c["confidence"])]) for c in pub],
            "evidence": evidence, "provenance": [OrderedDict([("id", c["id"]), ("derived_from", c.get("sources")), ("evidence_type", c["evidence_type"]),
                                                              ("locators", [e.get("locator") for e in c.get("evidence", [])])]) for c in pub],
            "sources": srcs, "quality": {"checks": X.checks, "reviews": X.reviews, "auto_fixes": X.fixes, "summary": {
                "atomicity": stats["atomicity"], "confidence": stats["confidence"], "evidence_types": stats["evidence_types"]}},
            "confidence": [{"id": c["id"], "confidence": c["confidence"], "basis": c["confidence_basis"]} for c in pub],
            "exports": exports, "coverage": stats["coverage"], "stats": stats,
            "not_reported": as_list(raw.get("not_reported")) + ["%s: %s not in material" % (s["source_id"], ", ".join(s["metadata_not_reported"]))
                                                                 for s in corpus["sources"] if s.get("metadata_not_reported")],
            "uncertainties": unc,
            "changes": [{"step": "nanopub.py build", "claim_files": [os.path.basename(f) for f in glob.glob(os.path.join(wd(), "claims*.json"))],
                         "auto_fixes": X.fixes[:40]}]}
    status = sf.get("status") or raw.get("status")
    auto = "success" if not X.checks and out else "partial"
    if status not in ("success", "partial", "cannot_determine", "failed", "refused") or (status == "success" and X.checks):
        status = auto
    reason = sf.get("status_reason") or raw.get("status_reason") or (
        "%d atomic assertions as nanopublications; every assertion bound to verbatim evidence with location" % len(out)
        if status == "success" else "%d check(s) open (see nanopub/quality.json)" % len(X.checks))
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", status), ("status_reason", reason)])
    mapping = []
    for f in fields or []:
        if f in ("case_id", "status", "status_reason"):
            continue
        if f in user:
            res[f] = user[f]
            mapping.append("%s <- fields" % f)
            continue
        k = field_key(f)
        v = vals.get(k) if k else None
        if v is None:
            res[f] = None
            mapping.append("%s <- NOT MAPPED (give it in %s/status.json \"fields\")" % (f, wd()))
            continue
        exp = (specs.get(f) or {}).get("type")
        if exp and not C.type_ok(v, exp):
            v = C.coerce(v, exp)
        res[f] = v
        mapping.append("%s <- %s" % (f, k))
    for f, v in user.items():
        res.setdefault(f, v)
    strict = C.strict_schema(contract) if contract else False
    extra = OrderedDict([("assertions", pub), ("sources", srcs), ("stats", stats), ("outputs", exports), ("uncertainties", unc),
                         ("not_reported", vals["not_reported"]), ("conflicts", as_list(raw.get("conflicts"))), ("change_records", vals["changes"])])
    if strict:
        jdump(extra, os.path.join(OUT, "result_details.json"))
    else:
        for k, v in extra.items():
            if k == "assertions" and any(field_key(f) == "assertions" for f in fields or []):
                continue
            res.setdefault(k, v)
    jdump(res, os.path.join(OUT, "result.json"))
    import shutil
    od = os.path.join(OUT, "nanopub")
    copied = []
    for fn in C.contract_files(contract) if contract else []:
        base = os.path.basename(fn).lower()
        src = None
        if base.endswith(".trig"):
            src = "nanopubs.trig"
        elif base.endswith((".nq", ".nquads")):
            src = "nanopubs.nq"
        elif base.endswith((".jsonld", ".json-ld")):
            src = "nanopubs.jsonld"
        elif base.endswith(".jsonl"):
            src = "assertions.jsonl"
        elif base.endswith(".csv"):
            src = "assertions.csv"
        elif base.endswith((".ttl", ".rdf", ".nt")):
            src = "nanopubs.trig" if base.endswith(".ttl") else "nanopubs.nq"
        elif base.endswith(".md"):
            src = "report.md"
        elif base.endswith(".json") and base != "result.json":
            src = "quality.json" if re.search(r"qual|check|qc", base) else None
            if src is None:
                dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                jdump({"assertions": pub, "sources": srcs}, dst)
                copied.append(os.path.relpath(dst, OUT))
                continue
        if src:
            dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.abspath(dst) != os.path.abspath(os.path.join(od, src)):
                shutil.copyfile(os.path.join(od, src), dst)
            copied.append(os.path.relpath(dst, OUT))
    empty = [f for f in fields or [] if res.get(f) in (None, "", [], {})]
    print("result.json -> %s | status=%s%s" % (os.path.join(OUT, "result.json"), status,
                                               (" | contract files: " + ", ".join(copied)) if copied else ""))
    if mapping:
        print("contract mapping: " + "; ".join(mapping))
    if empty:
        print("CHECK: contract field(s) empty: %s -- fill them in %s/status.json \"fields\"" % (empty, wd()))


def cmd_vocab(a):
    """print docs/VOCAB.md generated from the tables above (keeps the doc and the code in sync)."""
    w = sys.stdout
    w.write("# 受控词表（cv: 命名空间）\n\n命名空间：`cv: <%s>`。本文件即词表本身，每个术语的锚点就是它的 IRI（例如 `cv:outperforms` = `%soutperforms`）。\n"
            "本文件由 `python3 scripts/nanopub.py vocab > docs/VOCAB.md` 从 `PREDICATES` / `EVIDENCE_TYPES` / `CLAIM_KINDS` / `VERDICTS` 生成，与代码一致。\n\n"
            "`closeMatch` 只在含义确实一致时给出（BFO/RO/SIO）；其余术语是本 Skill 自定义的，不声称与任何外部本体等同。\n\n"
            "## 谓词（predicate）\n\n方向约定：`subject` 是做出动作、拥有数值或在比较中占优的一方；`object` 是被作用、被比较或被包含的一方。\n\n"
            "| 术语 | 定义 | closeMatch | 自动映射的同义词 |\n|---|---|---|---|\n" % (VOCAB_NS, VOCAB_NS))
    for t, (d, m, syn) in PREDICATES.items():
        w.write("| <a id=\"%s\"></a>`%s` | %s | %s | %s |\n" % (t, t, d, ("<%s>" % m) if m else "-", ", ".join(syn)))
    w.write("\n不在表内的谓词会保留为 `cv:<小写下划线名>`，build 时给出 REVIEW；任务限定了关系类型时，可以直接用任务给的名称。\n\n"
            "## 证据类型（evidenceType）\n\n| 术语 | 含义 |\n|---|---|\n")
    for k, v in EVIDENCE_TYPES.items():
        w.write("| <a id=\"%s\"></a>`%s` | %s |\n" % (k, k, v))
    w.write("\n## 断言种类（claimKind）\n\n%s\n\n## 校验结论（verdict）\n\n| 术语 | 含义 |\n|---|---|\n" % ", ".join("`%s`" % k for k in CLAIM_KINDS))
    for k, v in VERDICT_DEF.items():
        w.write("| <a id=\"%s\"></a>`%s` | %s |\n" % (k, k, v))
    w.write("\n## 类与其他属性\n\n| 术语 | 用途 |\n|---|---|\n")
    for k, v in PROPS_DEF:
        w.write("| %s | %s |\n" % (k, v))
    w.write("\n外部词表：`np:`（nanopub schema）、`prov:`、`dct:`、`oa:`（W3C Web Annotation）、`cito:`、`bibo:`、`pav:`、`rdfs:`、`xsd:`。\n")
    return 0


VERDICT_DEF = OrderedDict([
    ("supported", "原文证据完整支持断言（主体、方向、数值、条件都一致）"),
    ("partially_supported", "一部分成立：条件、数值精度、范围或确定性（原文只是推测）不一致"),
    ("not_supported", "原文有相关内容，但不足以支持该断言"),
    ("contradicted", "原文给出与断言相反的数值或结论"),
    ("not_found", "材料中找不到相关内容（写明查过的范围）"),
    ("cannot_determine", "材料不足以判断（例如证据在没有提供的补充材料或图像里）")])
PROPS_DEF = [
    ("<a id=\"AtomicClaim\"></a>`cv:AtomicClaim`", "assertion 图中的断言节点（rdfs:label = 断言陈述）"),
    ("`cv:subject` / `cv:predicate` / `cv:object` / `cv:metric`", "断言节点的三元组成分（has_value 时客体是指标，记为 `cv:metric`，数值在 `cv:value`）"),
    ("`cv:value` / `cv:unit` / `cv:condition` / `cv:qualifier` / `cv:polarity` / `cv:claimKind`", "数值、单位、适用条件、限定范围、正/负向、断言种类"),
    ("`cv:evidenceType` / `cv:confidence` / `cv:confidenceBasis` / `cv:atomicity` / `cv:verdict` / `cv:givenClaim`", "provenance 图中描述断言的属性"),
    ("`cv:hasEvidence`", "断言 → 证据（`oa:SpecificResource`，带 `oa:TextQuoteSelector` 与 `oa:TextPositionSelector`）"),
    ("`cv:sourceId` / `cv:paragraphId` / `cv:locator` / `cv:page` / `cv:section`", "证据位置"),
    ("`cv:sha256` / `cv:journal` / `cv:versionDate`", "论文文件哈希、期刊名、arXiv 版本日期（pubinfo 图）"),
    ("`cv:caseId` / `cv:publicationStatus` / `cv:contentHash`", "nanopublication 的生成信息；contentHash 是 assertion 与 provenance 两个图排序后的 N-Quads 的 SHA-256，**不是** Trusty URI")]


def main(argv=None):
    global WORK, OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("load")
    p.add_argument("--input", default="/input")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--candidates", type=int, default=30)
    p = sub.add_parser("read")
    p.add_argument("--source", default=None)
    p.add_argument("--part", type=int, default=1)
    p.add_argument("--part-chars", type=int, default=12000)
    p.add_argument("--section", default=None)
    p.add_argument("--paragraph", default=None, help="comma-separated paragraph ids (sentences are numbered)")
    p.add_argument("--sentences", action="store_true", help="number every sentence {sK}")
    p.add_argument("--all-sections", action="store_true")
    p = sub.add_parser("build")
    p.add_argument("--claims", default=None)
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--base", default=None, help="base IRI for minted nanopub/entity IRIs")
    p = sub.add_parser("validate")
    p.add_argument("files", nargs="*")
    sub.add_parser("vocab")
    a = ap.parse_args(argv)
    WORK, OUT = a.work, a.out
    K.WORK, K.OUT = WORK, OUT
    K.wd = wd
    if a.cmd == "build" and not a.claims:
        a.claims = os.path.join(wd(), "claims.json")
    fn = {"load": cmd_load, "read": cmd_read, "build": cmd_build, "validate": cmd_validate, "vocab": cmd_vocab}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 1
    return fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
