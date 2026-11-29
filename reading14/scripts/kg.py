#!/usr/bin/env python3
"""Evidence-bound literature knowledge graph: multi-paper corpus loading, validated nodes/edges,
cross-paper alignment, executed queries and exports.

  python3 kg.py load   [--input /input] [--case /input/case.json]
      Finds every material (JSON in any paragraph-list shape, JATS XML, Markdown/TXT, PDF), groups
      files into papers (manifest / DOI / title / text overlap: the same paper in two formats is
      ONE source), keeps the organiser's paragraph ids, writes /app/work/kg/corpus.json, prints the
      corpus overview + entity candidates and writes a draft /app/output/result.json.
  python3 kg.py read   [--source S1] [--part N] [--section TEXT] [--all-sections]
      Paragraphs of one source with their ids, in order (back matter skipped unless --all-sections).
  python3 kg.py build  [--graph /app/work/kg/graph.json]
      Validates the graph you wrote (graph.json + graph-*.json parts), runs its queries, writes
      /app/output/kg/{graph.json,nodes.csv,edges.csv,graph.graphml,kg.md,queries.md,kg_preview.svg/.png}
      and /app/output/result.json with every output_contract field.
  python3 kg.py query  '{"entity": "ADT", "hops": 1}'   -- run one query against the last build

graph.json format: SKILL.md / docs/KG_SCHEMA.md.
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import io
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict, defaultdict, deque

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pdfdoc import caseio as C  # noqa: E402

VERSION = "kg.py 1.0"
WORK = "/app/work"
OUT = "/app/output"

ENTITY_TYPES = ["Material", "Compound", "Device", "Sample", "Method", "Technique", "Process", "Task", "Metric",
                "Property", "Result", "Claim", "Dataset", "Model", "Organism", "Disease", "Gene", "Protein", "Condition",
                "Instrument", "Software", "Researcher", "Organization", "Concept", "Paper"]
# types that denote one paper's own physical object / run / measurement: never merged across papers
INSTANCE_TYPES = {"Device", "Sample", "Result", "Claim", "Condition", "Dataset_instance", "Experiment", "Measurement", "Film"}
RELATION_TYPES = ["uses", "part_of", "is_a", "composed_of", "modifies", "treats", "passivates", "improves", "reduces",
                  "increases", "suppresses", "causes", "enables", "measured_by", "characterized_by", "has_value",
                  "evaluated_on", "compared_with", "outperforms", "underperforms", "supports", "contradicts",
                  "associated_with", "produces", "located_in", "authored_by", "cites", "hypothesized_to",
                  "使用", "属于", "验证", "对比", "包含", "改善", "降低", "提高", "导致", "测量", "优于", "支持", "矛盾"]
STRENGTHS = ("direct", "indirect", "hypothesis", "cited", "negative")
BACK_MATTER = re.compile(r"author contribution|funding|conflicts? of interest|competing interest|informed consent|"
                         r"institutional review|acknowledg|data availability|ethics|abbreviations|supplementary|"
                         r"declaration|作者贡献|基金|利益冲突|致谢", re.I)
HEDGE = re.compile(r"\b(may|might|could|possibly|perhaps|likely|suggest(?:s|ed|ing)?|indicat(?:e|es|ed|ing)|"
                   r"presumably|plausibl[ey]|hypothes\w+|speculat\w+|appears? to|seems? to|point(?:s)? to)\b|可能|或许|推测|表明|提示", re.I)
CITED = re.compile(r"\[\d+(?:\s*[,–\-]\s*\d+)*\]|\(([A-Z][A-Za-z\-]+ et al\.?|[A-Z][A-Za-z\-]+ and [A-Z][A-Za-z\-]+),? \d{4}\)|"
                   r"\b(previous(?:ly)?|prior) (work|stud(?:y|ies)|reports?)\b|has been (shown|reported|demonstrated)|"
                   r"have been (shown|reported)|were reported", re.I)
NEG = re.compile(r"\b(not|no|never|without|failed to|did not|does not|cannot|neither|nor)\b|未|没有|无", re.I)


def wd():
    return os.path.join(WORK, "kg")


def jload(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def jdump(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(o, fh, ensure_ascii=False, indent=1)


def norm_space(s):
    return re.sub(r"\s+", " ", s or "").strip()


SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789" "0123456789+-")


def norm_text(s):
    s = (s or "").translate(SUB).replace("−", "-").replace("–", "-").replace("—", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    return norm_space(s).lower()


def loose(s):
    return re.sub(r"[^0-9a-z一-鿿]+", "", norm_text(s))


def norm_name(s):
    s = norm_text(s)
    s = re.sub(r"[\s\-_/()\[\],.]+", " ", s).strip()
    s = re.sub(r"(?<=[a-z]{3})s$", "", s)  # plural
    return s


def sentences(t):
    t = norm_space(t)
    out = []
    for part in re.split(r"(?<=[.!?。！？])\s+(?=[A-Z(\[\"“0-9])|(?<=[。！？])", t):
        part = part.strip()
        if part:
            if out and re.search(r"\b(e\.g|i\.e|et al|Fig|Figs|Eq|Ref|vs|ca|approx|[A-Z])\.$", out[-1]):
                out[-1] += " " + part
            else:
                out.append(part)
    return out


NUM_RX = re.compile(r"(?<![A-Za-z\d.])[-−+±]?\d+(?:[,，]\d{3})*(?:\.\d+)?")


def numbers(t):
    t = (t or "").translate(SUB).replace("−", "-")
    t = re.sub(r"(?<=\d)[   ](?=\d{3}\b)", "", t)
    out = []
    for m in NUM_RX.finditer(t):
        n = m.group(0).replace(",", "").replace("，", "").lstrip("+-±")
        if re.match(r"^\d+\.\d+$", n):
            n = n.rstrip("0").rstrip(".")
        out.append(n)
    return out


# ---------------------------------------------------------------------------
# corpus loading
# ---------------------------------------------------------------------------

TEXT_KEYS = ("text", "content", "body", "paragraph", "para_text", "raw_text", "value", "plain_text", "sentence", "passage")
ID_KEYS = ("paragraph_id", "para_id", "pid", "paragraphId", "paragraph", "jats_id", "xml_id", "anchor", "block_id",
           "segment_id", "id", "p_id", "locator")
SEC_KEYS = ("section", "section_title", "heading", "sec", "section_path", "title_path", "path", "header", "sec_title")
SRC_KEYS = ("source_id", "paper_id", "doc_id", "document_id", "article_id", "source", "paper", "doc", "sourceId")
DOI_KEYS = ("doi", "DOI")
TITLE_KEYS = ("title", "article_title", "paper_title")
AUTH_KEYS = ("authors", "author", "creators")


def _first(d, keys):
    for k in keys:
        if k in d and d[k] not in (None, "", [], {}):
            return k, d[k]
    return None, None


def _authors(v):
    if isinstance(v, str):
        return [x.strip() for x in re.split(r";|,(?![^()]*\))| and ", v) if x.strip()]
    out = []
    for a in v or []:
        if isinstance(a, str):
            out.append(a)
        elif isinstance(a, dict):
            n = a.get("name") or " ".join(x for x in (a.get("given") or a.get("given_names") or a.get("first"),
                                                       a.get("family") or a.get("surname") or a.get("last")) if x)
            if n:
                out.append(n)
    return out


def _walk_lists(o, path=""):
    if isinstance(o, list):
        if o and all(isinstance(x, dict) for x in o[:5]):
            yield path, o
        for i, x in enumerate(o[:2000]):
            if isinstance(x, (dict, list)):
                yield from _walk_lists(x, "%s[%d]" % (path, i))
    elif isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, (dict, list)):
                yield from _walk_lists(v, path + "." + str(k) if path else str(k))


def _meta(d):
    m = {}
    if isinstance(d, dict):
        for keys, name in ((DOI_KEYS, "doi"), (TITLE_KEYS, "title"), (AUTH_KEYS, "authors"), (SRC_KEYS, "source_id"),
                           (("license", "licence", "license_url"), "license"), (("sha256", "hash", "source_hash"), "sha256"),
                           (("year", "pub_year", "published"), "year"), (("journal", "venue"), "journal")):
            k, v = _first(d, keys)
            if v is not None and not isinstance(v, (list, dict)) or (name == "authors" and v):
                m[name] = _authors(v) if name == "authors" else (v if isinstance(v, str) else str(v))
        for k in ("metadata", "meta", "article", "front", "paper_metadata"):
            if isinstance(d.get(k), dict):
                for kk, vv in _meta(d[k]).items():
                    m.setdefault(kk, vv)
    return m


def load_json_doc(path):
    """Paragraph records from a JSON file of unknown shape + document-level metadata."""
    o = jload(path)
    if o is None:
        return None, "not valid JSON"
    meta = _meta(o)
    best = None
    for p, lst in _walk_lists(o):
        rows = [x for x in lst if isinstance(x, dict) and isinstance(_first(x, TEXT_KEYS)[1], str)]
        long_rows = [x for x in rows if len(_first(x, TEXT_KEYS)[1]) >= 30]
        if len(long_rows) >= 2 and (best is None or len(long_rows) > len(best[1])):
            best = (p, rows)
    out = {"path": path, "format": "json", "meta": meta, "paragraphs": [], "container": None}
    # manifest: list of records with doi/title but no long text
    man = []
    for p, lst in _walk_lists(o):
        rec = [x for x in lst if isinstance(x, dict) and _first(x, DOI_KEYS + TITLE_KEYS)[1] and
               not any(isinstance(x.get(k), str) and len(x.get(k)) > 400 for k in TEXT_KEYS)]
        if len(rec) >= 1 and len(rec) == len(lst) and len(rec) <= 50 and not best:
            man = [dict(_meta(x), **({"file": x.get("file") or x.get("path") or x.get("filename")} if
                                     (x.get("file") or x.get("path") or x.get("filename")) else {})) for x in rec]
            break
    if man:
        out["manifest"] = man
    if not best:
        return out, None
    p, rows = best
    out["container"] = p
    synth = 0
    for i, r in enumerate(rows):
        tk, text = _first(r, TEXT_KEYS)
        ik, pid = _first(r, ID_KEYS)
        if pid is None or isinstance(pid, (dict, list)):
            pid, synth = "%s#%d" % (os.path.basename(path), i + 1), synth + 1
        sk, sec = _first(r, SEC_KEYS)
        if isinstance(sec, list):
            sec = " > ".join(map(str, sec))
        srk, src = _first(r, SRC_KEYS)
        if isinstance(src, dict):
            src = src.get("id") or src.get("source_id")
        dk, doi = _first(r, DOI_KEYS)
        out["paragraphs"].append({"paragraph_id": str(pid), "section": str(sec) if sec else "", "text": norm_space(text),
                                  "kind": r.get("kind") or r.get("type") or "", "source_hint": str(src) if src else None,
                                  "doi_hint": doi, "id_synthetic": ik is None})
    out["synthetic_ids"] = synth
    return out, None


def _xt(el):
    return norm_space("".join(el.itertext())) if el is not None else ""


def load_xml_doc(path):
    try:
        raw = open(path, "rb").read()
        root = ET.fromstring(raw)
    except Exception as e:
        return None, "XML parse error: %s" % e
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    meta = {}
    am = root.find(".//article-meta")
    if am is not None:
        doi = next((x.text for x in am.iter("article-id") if x.get("pub-id-type") == "doi"), None)
        if doi:
            meta["doi"] = doi
        t = am.find(".//article-title")
        if t is not None:
            meta["title"] = _xt(t)
        au = []
        for c in am.iter("contrib"):
            if c.get("contrib-type", "author") == "author":
                n = c.find(".//name")
                if n is not None:
                    au.append(norm_space("%s %s" % (_xt(n.find("given-names")), _xt(n.find("surname")))))
        if au:
            meta["authors"] = au
    m = re.search(rb"https?://creativecommons\.org/licenses/[a-z\-]+/[0-9.]+/?", raw)
    if m:
        meta["license"] = m.group(0).decode()
    meta["sha256"] = hashlib.sha256(raw).hexdigest()
    paras = []
    synth = 0
    ab = am.find("abstract") if am is not None else None
    if ab is not None:
        for i, p in enumerate(ab.iter("p"), 1):
            pid = p.get("id")
            if not pid:
                synth += 1
            paras.append({"paragraph_id": pid or "abstract-p%d" % i, "section": "Abstract", "text": _xt(p), "kind": "",
                          "id_synthetic": not pid})
    body = root.find(".//body")

    def walk(sec, path, sid):
        nonlocal synth
        t = sec.find("title")
        name = path + ([_xt(t)] if t is not None else [])
        k = 0
        for ch in sec:
            if ch.tag == "p":
                k += 1
                pid = ch.get("id")
                if not pid:
                    synth += 1
                paras.append({"paragraph_id": pid or "%s-p%d" % (sid, k), "section": " > ".join(name), "text": _xt(ch),
                              "kind": "", "id_synthetic": not pid})
            elif ch.tag in ("table-wrap", "fig"):
                cap = ch.find("caption")
                if cap is not None:
                    lab = ch.find("label")
                    paras.append({"paragraph_id": ch.get("id") or "%s-%s%d" % (sid, ch.tag, k), "section": " > ".join(name),
                                  "text": norm_space((_xt(lab) + " " if lab is not None else "") + _xt(cap)), "kind": "caption",
                                  "id_synthetic": not ch.get("id")})
            elif ch.tag == "sec":
                walk(ch, name, ch.get("id") or sid + "-s")
    if body is not None:
        for s in body.findall("sec"):
            walk(s, [], s.get("id") or "sec")
        if not body.findall("sec"):
            for i, p in enumerate(body.iter("p"), 1):
                paras.append({"paragraph_id": p.get("id") or "body-p%d" % i, "section": "", "text": _xt(p), "kind": "",
                              "id_synthetic": not p.get("id")})
    return {"path": path, "format": "jats-xml", "meta": meta, "paragraphs": paras, "synthetic_ids": synth}, None


def load_md_doc(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    meta = {}
    m = re.search(r"^\s*doi\s*[:：]\s*(\S+)", txt, re.I | re.M)
    if m:
        meta["doi"] = m.group(1).strip()
    paras, sec, buf, start = [], [], [], None
    explicit = 0

    def flush():
        nonlocal buf, start, explicit
        if buf:
            t = norm_space(" ".join(buf))
            mid = re.match(r"^(?:\[|\{#|<a id=\"|【)([\w.:\-]+)(?:\]|\}|\"></a>|】)\s*(.*)$", t)
            if mid:
                pid, t = mid.group(1), mid.group(2)
                explicit += 1
            else:
                pid = "L%d" % start
            if len(t) > 2:
                paras.append({"paragraph_id": pid, "section": " > ".join(sec), "text": t, "kind": "",
                              "id_synthetic": not mid, "line": start})
        buf, start = [], None
    for i, line in enumerate(txt.splitlines(), 1):
        h = re.match(r"^(#{1,6})\s+(.*)$", line)
        if h:
            flush()
            lvl = len(h.group(1))
            if lvl == 1 and "title" not in meta:
                meta["title"] = norm_space(h.group(2))
            sec = sec[:lvl - 1] + [norm_space(h.group(2))]
            continue
        if not line.strip():
            flush()
            continue
        if not buf and re.match(r"^\s*(doi|title|authors?|license|source_id|source)\s*[:：]", line, re.I):
            continue  # front-matter metadata line, not body text
        if start is None:
            start = i
        buf.append(line.strip())
    flush()
    return {"path": path, "format": "markdown", "meta": meta, "paragraphs": paras,
            "synthetic_ids": sum(1 for p in paras if p["id_synthetic"])}, None


def load_pdf_doc(path):
    try:
        from pdfdoc import structure as S, export as E
    except Exception as e:
        return None, "PDF parser unavailable: %s" % e
    try:
        d = S.parse_document(path, None, workdir=os.path.join(wd(), "pdf_" + os.path.splitext(os.path.basename(path))[0]),
                             log=lambda *x: None)
        sub = os.path.join(OUT, "parsed", os.path.splitext(os.path.basename(path))[0])
        os.makedirs(sub, exist_ok=True)
        E.write_outputs(d, path, sub, previews=False)
    except Exception as e:
        return None, "PDF parse failed: %r" % e
    secs = {s["id"]: ("%s %s" % (s.get("number") or "", s.get("title") or "")).strip() for s in d.get("sections", [])}
    paras = []
    for b in d["blocks"]:
        if b["type"] in ("paragraph", "abstract", "list_item", "title", "footnote") and len(b.get("text", "")) > 2:
            paras.append({"paragraph_id": b["id"], "section": secs.get(b.get("section"), ""), "text": norm_space(b["text"]),
                          "kind": b["type"], "page": b["page"], "bbox": b["bbox"], "id_synthetic": False})
    for t in d.get("tables", []) + d.get("figures", []):
        cap = (t.get("caption") or {}).get("text")
        if cap:
            paras.append({"paragraph_id": t["id"], "section": "", "text": norm_space(cap), "kind": "caption",
                          "page": t["page"], "bbox": t.get("bbox"), "id_synthetic": False})
    md = d.get("metadata") or {}
    meta = {"title": md.get("title")}
    if md.get("authors"):
        meta["authors"] = [a.get("name") if isinstance(a, dict) else a for a in md["authors"]]
    return {"path": path, "format": "pdf", "meta": meta, "paragraphs": paras, "synthetic_ids": 0,
            "pages": len(d["source"].get("pages_parsed") or [])}, None


def shingles(paras, n=400):
    out = set()
    for p in paras[:n]:
        t = loose(p["text"])
        for i in range(0, max(1, len(t) - 40), 40):
            out.add(t[i:i + 40])
    return out


def norm_doi(d):
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", (d or "").strip(), flags=re.I).lower() or None


def cmd_load(a):
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    inp = a.input
    files, seen_real = [], set()

    def add_file(p):
        rp = os.path.realpath(p)
        if os.path.isfile(rp) and rp not in seen_real and os.path.basename(rp) not in ("case.json", "task.md"):
            seen_real.add(rp)
            files.append(p)
    # case.json may list non-PDF materials too
    for pth, v in C._walk(case) if case else []:
        if isinstance(v, str) and re.search(r"\.(json|xml|nxml|jats|md|markdown|txt|pdf)$", v, re.I):
            if re.search(r"(output|result|work)", str(pth), re.I) or v.startswith(("/app/output", "/app/work")):
                continue  # where to write, not what to read
            cand = v if os.path.isabs(v) and os.path.realpath(v).startswith(os.path.realpath(inp) + os.sep) else \
                os.path.join(inp, os.path.basename(v))
            add_file(cand)
    for p in sorted(glob.glob(os.path.join(inp, "**", "*"), recursive=True)):
        add_file(p)
    docs, problems, manifest = [], [], []
    for f in files:
        ext = os.path.splitext(f)[1].lower()
        loader = {".json": load_json_doc, ".xml": load_xml_doc, ".jats": load_xml_doc, ".nxml": load_xml_doc,
                  ".md": load_md_doc, ".markdown": load_md_doc, ".txt": load_md_doc, ".pdf": load_pdf_doc}.get(ext)
        if not loader:
            problems.append({"file": f, "issue": "unsupported file type (ignored)"})
            continue
        d, err = loader(f)
        if err:
            problems.append({"file": f, "issue": err})
            continue
        if d.get("manifest"):
            manifest += d["manifest"]
        if d["paragraphs"]:
            docs.append(d)
        elif not d.get("manifest"):
            problems.append({"file": f, "issue": "no paragraphs found"})
    # split index documents whose paragraphs carry several source hints
    expanded = []
    for d in docs:
        hints = Counter(p.get("source_hint") or p.get("doi_hint") for p in d["paragraphs"])
        hints.pop(None, None)
        if len(hints) >= 2:
            for h in hints:
                sub = dict(d, paragraphs=[p for p in d["paragraphs"] if (p.get("source_hint") or p.get("doi_hint")) == h],
                           meta={"source_id": h} if not str(h).startswith("10.") else {"doi": h}, role="index", hint=h)
                expanded.append(sub)
        else:
            if hints:
                h = next(iter(hints))
                d["meta"].setdefault("source_id" if not str(h).startswith("10.") else "doi", h)
            expanded.append(d)
    docs = expanded
    # group into papers
    papers = []
    for d in docs:
        doi = norm_doi(d["meta"].get("doi"))
        sid = d["meta"].get("source_id")
        title = norm_name(d["meta"].get("title") or "")
        sh = shingles(d["paragraphs"])
        match = None
        for P in papers:
            if sid and sid in P["source_ids"]:
                match = P
            elif doi and doi in P["dois"]:
                match = P
            elif title and len(title) > 20 and title in P["titles"] and not (doi and P["dois"] and doi not in P["dois"]):
                match = P
            else:
                ov = len(sh & P["shingles"]) / max(1, min(len(sh), len(P["shingles"])))
                if ov >= 0.5:
                    match = P
            if match:
                break
        if not match:
            match = {"docs": [], "dois": set(), "titles": set(), "source_ids": set(), "shingles": set()}
            papers.append(match)
        match["docs"].append(d)
        if doi:
            match["dois"].add(doi)
        if title:
            match["titles"].add(title)
        if sid:
            match["source_ids"].add(sid)
        match["shingles"] |= sh
    # manifest order and metadata
    man_by_doi = {norm_doi(m.get("doi")): m for m in manifest if m.get("doi")}
    sources, paragraphs = [], []
    for i, P in enumerate(papers, 1):
        man = next((man_by_doi[x] for x in P["dois"] if x in man_by_doi), None)
        sid = (man or {}).get("source_id") or next(iter(sorted(P["source_ids"])), None) or "S%d" % i
        # canonical document: the one with real (non-synthetic) ids and most paragraphs; prefer non-index
        canon = sorted(P["docs"], key=lambda d: (d.get("role") == "index", d.get("synthetic_ids", 0) > 0,
                                                 -len(d["paragraphs"])))[0]
        meta = {}
        for d in [canon] + P["docs"]:
            for k, v in d["meta"].items():
                meta.setdefault(k, v)
        if man:
            for k, v in man.items():
                if v and k != "file":
                    meta[k] = v
        seen = OrderedDict()
        for d in [canon] + [x for x in P["docs"] if x is not canon]:
            for p in d["paragraphs"]:
                key = p["paragraph_id"]
                lt = loose(p["text"])
                if key in seen:
                    seen[key]["files"].append(os.path.basename(d["path"]))
                    continue
                dup = next((k for k, q in seen.items() if loose(q["text"]) == lt), None) if d is not canon else None
                if dup:
                    seen[dup].setdefault("alt_ids", []).append({"file": os.path.basename(d["path"]), "id": key})
                    seen[dup]["files"].append(os.path.basename(d["path"]))
                    continue
                if d is not canon and d.get("role") != "index":
                    # extra paragraph present only in an alternative format: keep it, flagged
                    p = dict(p, only_in_alt_format=True)
                seen[key] = dict(p, source_id=sid, files=[os.path.basename(d["path"])])
        roles = []
        for d in P["docs"]:
            roles.append({"file": os.path.basename(d["path"]), "format": d["format"],
                          "role": "canonical" if d is canon else (d.get("role") or "same paper, other format"),
                          "paragraphs": len(d["paragraphs"]), "synthetic_ids": d.get("synthetic_ids", 0)})
        sources.append(OrderedDict([("source_id", sid), ("doi", meta.get("doi")), ("title", meta.get("title")),
                                    ("authors", meta.get("authors") or []), ("license", meta.get("license")),
                                    ("sha256", meta.get("sha256")), ("files", roles), ("paragraphs", len(seen)),
                                    ("locator", "pdf page + block id" if canon["format"] == "pdf" else
                                     "paragraph id from %s (%s)" % (os.path.basename(canon["path"]),
                                                                    "organiser ids" if not canon.get("synthetic_ids") else
                                                                    "ids synthesised by kg.py: file#n / L<line>"))]))
        paragraphs += list(seen.values())
    # manifest papers without any material
    for m in manifest:
        if norm_doi(m.get("doi")) not in {norm_doi(s["doi"]) for s in sources if s["doi"]}:
            problems.append({"file": m.get("file") or "-", "issue": "manifest lists %s but no material for it was found" % (m.get("doi") or m.get("title"))})
    corpus = {"version": VERSION, "sources": sources, "paragraphs": paragraphs, "problems": problems,
              "manifest": manifest, "files": files}
    jdump(corpus, os.path.join(wd(), "corpus.json"))
    print_overview(corpus)
    write_draft(case, case_path, corpus)
    return 0


# ---------------------------------------------------------------------------
# candidates
# ---------------------------------------------------------------------------

def candidates(paras):
    text = " ".join(p["text"] for p in paras if not BACK_MATTER.search(p.get("section") or ""))
    out = OrderedDict()
    for m in re.finditer(r"((?:[A-Za-z0-9][\w\-–]*\s+){0,6}[A-Za-z0-9][\w\-–]*)\s*\(([A-Z][A-Za-z0-9\-]{1,12}?s?)\)", text):
        ab = m.group(2)
        letters = [c.lower() for c in ab if c.isalpha()]
        if ab.endswith("s") and len(letters) > 2 and ab[:-1].isupper():
            letters = letters[:-1]
        words = m.group(1).split()
        best = None

        def alpha_parts(tail):
            return [x for w in tail for x in re.split(r"[-–]", w) if x and x[0].isalpha()]

        def subseq(ls, s_):
            i = 0
            for c in ls:
                i = s_.find(c, i)
                if i < 0:
                    return False
                i += 1
            return True
        for k in range(1, min(len(words), 8) + 1):
            parts = alpha_parts(words[-k:])
            if parts and parts[0][0].lower() == letters[0] and subseq(letters, "".join(parts).lower()) and \
                    len(parts) <= len(letters) + 1:
                best = words[-k:]
                break
        if best is None:
            for k in range(1, min(len(words), 8) + 1):
                parts = alpha_parts(words[-k:])
                inits = [x[0].lower() for x in parts]
                if parts and set(inits) <= set(letters) and set(letters) <= set(inits) and len(parts) <= len(letters):
                    best = words[-k:]
                    break
        if best:
            out.setdefault(ab, {"name": " ".join(best), "abbr": ab, "why": "defined acronym"})
    for m in re.finditer(r"\b(?:[A-Z][a-z]?\d*(?:\.\d+)?){2,}(?:[A-Za-z0-9.]*)\b", text):
        t = m.group(0)
        if re.search(r"\d", t) and re.search(r"[A-Z][a-z]?\d", t) and len(t) >= 3 and t not in out:
            out.setdefault(t, {"name": t, "why": "chemical formula / composition"})
    for m in re.finditer(r"\b([A-Z]{2,}[A-Za-z0-9\-]*)\b", text):
        t = m.group(1)
        if t not in out and len(t) <= 12:
            out.setdefault(t, {"name": t, "why": "acronym"})
    cnt = Counter()
    for v in out.values():
        cnt[v["name"]] = len(re.findall(re.escape(v.get("abbr") or v["name"]), text))
    res = sorted(out.values(), key=lambda v: (-("abbr" in v), -cnt[v["name"]]))
    for v in res:
        v["count"] = cnt[v["name"]]
    return [v for v in res if v["count"] >= 1][:45]


def print_overview(corpus):
    print("CORPUS: %d source(s), %d paragraphs" % (len(corpus["sources"]), len(corpus["paragraphs"])))
    for s in corpus["sources"]:
        print("- %s | doi %s | %s | %d authors | license %s | %d paragraphs | locator: %s" % (
            s["source_id"], s["doi"] or "-", (s["title"] or "(no title)")[:90], len(s["authors"]), s["license"] or "-",
            s["paragraphs"], s["locator"]))
        for f in s["files"]:
            print("    file %s [%s] role=%s paragraphs=%d%s" % (f["file"], f["format"], f["role"], f["paragraphs"],
                                                               " synthetic-ids=%d" % f["synthetic_ids"] if f["synthetic_ids"] else ""))
    if len(corpus["sources"]) == 1 and any(len(s["files"]) > 1 for s in corpus["sources"]):
        print("NOTE: all files are ONE paper in several formats -> no cross-paper evidence exists")
    for p in corpus["problems"]:
        print("PROBLEM: %s: %s" % (os.path.basename(str(p["file"])), p["issue"]))
    print()
    for s in corpus["sources"]:
        ps = [p for p in corpus["paragraphs"] if p["source_id"] == s["source_id"]]
        secs = OrderedDict()
        for p in ps:
            secs.setdefault(p.get("section") or "-", 0)
            secs[p.get("section") or "-"] += 1
        body = [k for k in secs if not BACK_MATTER.search(k)]
        print("%s sections: %s" % (s["source_id"], "; ".join("%s(%d)" % (k[:50], secs[k]) for k in body[:30])))
        back = [k for k in secs if BACK_MATTER.search(k)]
        if back:
            print("%s back matter (skipped by read): %s" % (s["source_id"], "; ".join(k[:40] for k in back)))
        print("%s paragraph ids look like: %s" % (s["source_id"], ", ".join(p["paragraph_id"] for p in ps[:4])))
        cs = candidates(ps)
        print("%s entity candidates: %s" % (s["source_id"], "; ".join(
            "%s%s" % (c["name"], (" (%s)" % c["abbr"]) if c.get("abbr") and c["abbr"] != c["name"] else "") for c in cs[:40])))
    if len(corpus["sources"]) > 1:
        names = [set(norm_name(c.get("abbr") or c["name"]) for c in candidates([p for p in corpus["paragraphs"] if p["source_id"] == s["source_id"]]))
                 for s in corpus["sources"]]
        shared = set.intersection(*names) if names else set()
        if shared:
            print("\nSHARED SURFACE FORMS across sources (decide merge vs keep_separate in \"alignment\"; a shared generic term "
                  "never means the same sample/device/dataset/condition): %s" % ", ".join(sorted(shared)[:40]))
    total = sum(len(p["text"]) for p in corpus["paragraphs"] if not BACK_MATTER.search(p.get("section") or ""))
    print("\ncorpus -> %s/corpus.json | body text %d chars" % (wd(), total))
    print("NEXT: python3 %s/kg.py read --source %s   (read each source; --part N continues), then write %s/graph.json "
          "and run kg.py build" % (HERE, corpus["sources"][0]["source_id"] if corpus["sources"] else "S1", wd()))


def write_draft(case, case_path, corpus):
    os.makedirs(OUT, exist_ok=True)
    contract, fields = C.find_contract(case) if case else (None, [])
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", "partial"),
                       ("status_reason", "corpus loaded (%d sources); knowledge graph not built yet" % len(corpus["sources"]))])
    for f in fields or []:
        if f not in res:
            res[f] = None
    res["sources"] = corpus["sources"]
    res["uncertainties"] = [p["issue"] for p in corpus["problems"]]
    jdump(res, os.path.join(OUT, "result.json"))


# ---------------------------------------------------------------------------
# read
# ---------------------------------------------------------------------------

def load_corpus():
    c = jload(os.path.join(wd(), "corpus.json"))
    if not c:
        sys.exit("no corpus: run kg.py load first")
    return c


def cmd_read(a):
    c = load_corpus()
    sid = a.source or c["sources"][0]["source_id"]
    ps = [p for p in c["paragraphs"] if p["source_id"] == sid]
    if not ps:
        sys.exit("no source %s (have %s)" % (sid, [s["source_id"] for s in c["sources"]]))
    if a.section:
        ps = [p for p in ps if a.section.lower() in (p.get("section") or "").lower()]
    elif not a.all_sections:
        skipped = [p["paragraph_id"] for p in ps if BACK_MATTER.search(p.get("section") or "")]
        ps = [p for p in ps if not BACK_MATTER.search(p.get("section") or "")]
    parts, cur, cur_sec = [], io.StringIO(), None
    for p in ps:
        sec = p.get("section") or ""
        chunk = ""
        if sec != cur_sec:
            chunk += "\n== %s\n" % (sec or "-")
            cur_sec = sec
        loc = (" p%s" % p["page"]) if p.get("page") else ""
        chunk += "[%s%s%s] %s\n" % (p["paragraph_id"], loc, (" " + p["kind"]) if p.get("kind") else "", p["text"])
        if cur.tell() + len(chunk) > a.part_chars and cur.tell():
            parts.append(cur.getvalue())
            cur = io.StringIO()
            cur.write("== %s (continued)\n" % (sec or "-"))
        cur.write(chunk)
    parts.append(cur.getvalue())
    k = max(1, min(a.part, len(parts)))
    src = next(s for s in c["sources"] if s["source_id"] == sid)
    print("SOURCE %s | %s | doi %s | part %d of %d" % (sid, (src["title"] or "")[:80], src["doi"] or "-", k, len(parts)))
    print(parts[k - 1])
    print("NOW: write %s/graph-%s-%d.json with the entities and relations of THIS part only (<= 15 + 15, compact form, "
          "evidence like \"%s/<paragraph id>\"), then read on." % (wd(), sid, k, sid))
    if k < len(parts):
        print("NEXT: python3 %s/kg.py read --source %s --part %d" % (HERE, sid, k + 1))
    else:
        rest = [s["source_id"] for s in c["sources"] if s["source_id"] != sid]
        print("end of %s.%s" % (sid, (" Other sources: %s" % ", ".join(rest)) if rest else ""))
    return 0


# ---------------------------------------------------------------------------
# build: validation
# ---------------------------------------------------------------------------

class Graph:
    def __init__(self, corpus, raw):
        self.c = corpus
        self.raw = raw
        self.par = {(p["source_id"], p["paragraph_id"]): p for p in corpus["paragraphs"]}
        self.by_pid = defaultdict(list)
        for p in corpus["paragraphs"]:
            self.by_pid[p["paragraph_id"]].append(p)
            for alt in p.get("alt_ids") or []:
                self.by_pid[alt["id"]].append(p)
        self.sources = {s["source_id"]: s for s in corpus["sources"]}
        self.checks, self.reviews, self.fixes = [], [], []
        self.n_ev = self.n_ev_ok = self.n_auto = 0
        self.seen_types = set()

    def src_of(self, s):
        if s in self.sources:
            return s
        for k, v in self.sources.items():
            if s and (norm_doi(s) == norm_doi(v.get("doi")) or s.lower() == k.lower()):
                return k
        if len(self.sources) == 1 and not s:
            return next(iter(self.sources))
        return None

    def evidence(self, ev, names, where, need_all=False):
        """Resolve one evidence item {source, paragraph, quote}; returns enriched dict."""
        self.n_ev += 1
        if isinstance(ev, str):
            ev = {"paragraph": ev}
        ev = dict(ev)
        for k in ("paragraph_id", "para", "pid", "block", "location", "locator"):
            if k in ev and "paragraph" not in ev:
                ev["paragraph"] = ev.pop(k)
        for k in ("source_id", "paper", "doc"):
            if k in ev and "source" not in ev:
                ev["source"] = ev.pop(k)
        sid = self.src_of(ev.get("source"))
        pid = str(ev.get("paragraph") or "")
        if not sid and pid in self.by_pid and len({p["source_id"] for p in self.by_pid[pid]}) == 1:
            sid = self.by_pid[pid][0]["source_id"]
            self.fixes.append("%s: source filled from paragraph id %s -> %s" % (where, pid, sid))
        if not sid:
            self.checks.append("%s: unknown source '%s' (sources: %s)" % (where, ev.get("source"), ", ".join(self.sources)))
            ev["resolved"] = False
            return ev
        ev["source"] = sid
        p = self.par.get((sid, pid))
        if p is None and pid in self.by_pid:
            cand = [q for q in self.by_pid[pid] if q["source_id"] == sid]
            p = cand[0] if cand else None
        q = ev.get("quote") or ""
        if p is None and q:
            hits = [x for x in self.c["paragraphs"] if x["source_id"] == sid and loose(q) and loose(q) in loose(x["text"])]
            if len(hits) == 1:
                self.fixes.append("%s: paragraph '%s' not in %s; quote found in %s -> relocated" % (where, pid, sid, hits[0]["paragraph_id"]))
                p = hits[0]
        if p is None:
            self.checks.append("%s: paragraph '%s' not found in source %s (use ids printed by kg.py read)" % (where, pid, sid))
            ev["resolved"] = False
            return ev
        ev["paragraph"] = p["paragraph_id"]
        if p.get("page"):
            ev["page"] = p["page"]
        ev["section"] = p.get("section")
        text = p["text"]
        if q:
            if loose(q) and loose(q) in loose(text):
                self.n_ev_ok += 1
                ev["quote_verified"] = True
            else:
                other = [x for x in self.c["paragraphs"] if x["source_id"] == sid and loose(q) and loose(q) in loose(x["text"])]
                if other:
                    self.fixes.append("%s: quote is in %s, not %s -> relocated" % (where, other[0]["paragraph_id"], p["paragraph_id"]))
                    p = other[0]
                    ev["paragraph"], ev["section"], text = p["paragraph_id"], p.get("section"), p["text"]
                    self.n_ev_ok += 1
                    ev["quote_verified"] = True
                else:
                    ev["quote_agent"] = q
                    ev["quote"] = self.pick(text, names)
                    ev["quote_verified"] = bool(ev["quote"])
                    self.fixes.append("%s: quote not verbatim in %s/%s -> replaced by the source sentence" % (where, sid, p["paragraph_id"]))
                    self.n_auto += 1
        else:
            ev["quote"] = self.pick(text, names)
            ev["quote_verified"] = bool(ev["quote"])
            ev["quote_auto"] = True
            self.n_auto += 1
        ev["_text"] = text
        ev["resolved"] = True
        return ev

    @staticmethod
    def pick(text, names):
        ss = sentences(text) or [text]
        nn = [loose(n) for n in names if n and len(loose(n)) >= 2]

        def sc(s):
            ls = loose(s)
            return sum(1 for n in nn if n in ls)
        best = max(ss, key=lambda s: (sc(s), -abs(len(s) - 180)))
        b = norm_space(best)
        return b if len(b) <= 320 else b[:320].rsplit(" ", 1)[0]


def present(names, text):
    lt = loose(text)
    for n in names:
        ln = loose(n)
        if ln and len(ln) >= 2 and ln in lt:
            return n
    return None


EKEYS = {"n": "name", "t": "type", "a": "aliases", "m": "mentions", "mb": "merge_basis", "sc": "scope"}
RKEYS = {"h": "head", "r": "type", "t": "tail", "v": "value", "c": "conditions", "s": "strength", "e": "evidence",
         "rel": "type", "relation": "type", "predicate": "type"}


def ev_from_str(x):
    """'primary/abs-p1' or 'primary/abs-p1|quote' or 'abs-p1' -> evidence dict."""
    if not isinstance(x, str):
        return x
    q = None
    if "|" in x:
        x, q = x.split("|", 1)
    if "/" in x:
        src, pid = x.split("/", 1)
    elif "::" in x:
        src, pid = x.split("::", 1)
    else:
        src, pid = None, x
    d = {"source": src, "paragraph": pid.strip()}
    if q:
        d["quote"] = q.strip()
    return d


def expand_entity(e):
    if not isinstance(e, dict):
        return e
    e = {EKEYS.get(k, k): v for k, v in e.items()}
    if isinstance(e.get("aliases"), str):
        e["aliases"] = [x.strip() for x in e["aliases"].split(";") if x.strip()]
    e["mentions"] = [ev_from_str(m) for m in as_list(e.get("mentions"))]
    return e


def expand_relation(r):
    if not isinstance(r, dict):
        return r
    r = {RKEYS.get(k, k): v for k, v in r.items()}
    r["evidence"] = [ev_from_str(m) for m in as_list(r.get("evidence"))]
    return r


def load_graph_files(path):
    files = [path] if os.path.isfile(path) else []
    base, ext = os.path.splitext(path)
    files += sorted(f for f in glob.glob(base + "-*" + ext) if f != path)
    if not files:
        sys.exit("no %s or %s-*.json: write the graph parts first (SKILL.md step 3)" % (path, base))
    merged, errs, notes = OrderedDict(), [], []
    ents, rels, rel_ids = OrderedDict(), [], set()
    for f in files:
        o = jload(f)
        if not isinstance(o, dict):
            errs.append("%s is not a valid JSON object (fix or delete it)" % os.path.basename(f))
            continue
        for e in as_list(o.get("entities") or o.get("nodes")):
            e = expand_entity(e)
            if not isinstance(e, dict):
                continue
            eid = str(e.get("id") or e.get("name"))
            if eid in ents:
                old = ents[eid]
                old["mentions"] = as_list(old.get("mentions")) + as_list(e.get("mentions"))
                old["aliases"] = list(dict.fromkeys(as_list(old.get("aliases")) + as_list(e.get("aliases"))))
                for k, v in e.items():
                    old.setdefault(k, v)
                notes.append("entity %s defined in several parts: mentions/aliases merged" % eid)
            else:
                ents[eid] = dict(e, id=eid)
        for r in as_list(o.get("relations") or o.get("edges") or o.get("triples")):
            r = expand_relation(r)
            if not isinstance(r, dict):
                continue
            rid = str(r.get("id") or "R%d" % (len(rels) + 1))
            if rid in rel_ids:
                k = 2
                while "%s_%d" % (rid, k) in rel_ids:
                    k += 1
                notes.append("relation id %s used again in %s -> renamed %s_%d" % (rid, os.path.basename(f), rid, k))
                rid = "%s_%d" % (rid, k)
            rel_ids.add(rid)
            rels.append(dict(r, id=rid))
        for k, v in o.items():
            if k in ("entities", "nodes", "relations", "edges", "triples"):
                continue
            if isinstance(v, list) and isinstance(merged.get(k), list):
                merged[k] = merged[k] + v
            elif isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k].update(v)
            else:
                merged[k] = v
    merged["entities"] = list(ents.values())
    merged["relations"] = rels
    merged["_notes"] = notes
    return merged, files, errs


def as_list(v):
    return v if isinstance(v, list) else ([] if v is None else [v])


def build_graph(G):
    raw = G.raw
    ents, rels = OrderedDict(), []
    id_of_name = {}
    # entities
    for i, e in enumerate(as_list(raw.get("entities") or raw.get("nodes"))):
        if not isinstance(e, dict):
            G.checks.append("entities[%d] must be an object" % i)
            continue
        eid = str(e.get("id") or e.get("name") or "E%d" % (i + 1))
        name = str(e.get("name") or e.get("label") or eid)
        if eid in ents:
            G.checks.append("entity id %s used twice" % eid)
            continue
        typ = str(e.get("type") or "Concept")
        if typ not in ENTITY_TYPES and typ not in INSTANCE_TYPES and typ not in G.seen_types:
            G.seen_types.add(typ)
            G.reviews.append("entity type '%s' (first: %s) not in the schema (%s ...) -- fine if deliberate" % (typ, eid, ", ".join(ENTITY_TYPES[:8])))
        aliases = [str(x) for x in as_list(e.get("aliases"))]
        names = [name] + aliases
        ments = []
        for j, m in enumerate(as_list(e.get("mentions") or e.get("evidence") or e.get("sources"))):
            ev = G.evidence(m, names, "entity %s mention %d" % (eid, j))
            if ev.get("resolved"):
                hit = present(names, ev["_text"])
                ev["surface_form_found"] = hit
                if not hit:
                    G.checks.append("entity %s: neither name '%s' nor aliases %s occur in %s/%s -- add the paper's own "
                                    "wording as an alias or fix the mention" % (eid, name, aliases[:3], ev["source"], ev["paragraph"]))
            ments.append(ev)
        if not ments:
            G.checks.append("entity %s has no mentions (every node needs source + paragraph + quote)" % eid)
        srcs = sorted({m["source"] for m in ments if m.get("resolved")})
        scope = e.get("scope") or ("instance" if typ in INSTANCE_TYPES else "concept")
        if len(srcs) > 1 and (typ in INSTANCE_TYPES or scope == "instance"):
            G.checks.append("entity %s (%s, %s) has mentions in %s: an instance (device/sample/result/condition) of one paper "
                            "must not be merged with another paper's -- split it into one node per source" % (eid, typ, scope, srcs))
        if len(srcs) > 1 and not (e.get("merge_basis") or e.get("alignment_basis")):
            G.checks.append("entity %s is shared by %s without merge_basis -- say why it is the same concept (definition, "
                            "identifier) or split it" % (eid, srcs))
        ents[eid] = OrderedDict([("id", eid), ("name", name), ("type", typ), ("scope", scope), ("aliases", aliases),
                                 ("sources", srcs), ("mentions", ments)] +
                                [(k, v) for k, v in e.items() if k not in ("id", "name", "label", "type", "aliases", "mentions",
                                                                           "evidence", "sources", "scope")])
        for n in names:
            id_of_name.setdefault(norm_name(n), eid)
    # duplicate candidates
    by_norm = defaultdict(list)
    for eid, e in ents.items():
        for n in [e["name"]] + e["aliases"]:
            k = norm_name(n)
            if k and eid not in by_norm[k]:
                by_norm[k].append(eid)
    decided = set()
    for al in as_list(raw.get("alignment") or raw.get("merges") or raw.get("not_merged")):
        if isinstance(al, dict):
            ids = [str(x) for x in as_list(al.get("entities") or al.get("ids") or [al.get("a"), al.get("b")]) if x]
            decided.add(frozenset(ids))
    for k, ids in by_norm.items():
        if len(ids) < 2:
            continue
        same_src = [i for i in ids if any(set(ents[i]["sources"]) & set(ents[j]["sources"]) for j in ids if j != i)]
        if same_src and len(set(tuple(ents[i]["sources"]) for i in ids)) == 1:
            G.checks.append("entities %s share the surface form '%s' within the same source -- merge them (aliases) or "
                            "record why they differ in alignment" % (ids, k))
        elif not any(frozenset(ids) <= d or len(frozenset(ids) & d) >= 2 for d in decided):
            G.checks.append("entities %s share the surface form '%s' across sources -- add an alignment entry: decision "
                            "merge (same concept, with basis) or keep_separate (different sample/condition/instance)" % (ids, k))
    # relations
    seen_edges = set()
    for i, r in enumerate(as_list(raw.get("relations") or raw.get("edges") or raw.get("triples"))):
        if not isinstance(r, dict):
            G.checks.append("relations[%d] must be an object" % i)
            continue
        rid = str(r.get("id") or "R%d" % (i + 1))
        h, t = r.get("head") or r.get("source_entity") or r.get("subject"), r.get("tail") or r.get("target") or r.get("object")
        h = str(h) if h is not None else None
        t = str(t) if t is not None else None
        for side in ("h", "t"):
            v = h if side == "h" else t
            if v not in ents:
                alt = id_of_name.get(norm_name(v or ""))
                if alt:
                    G.fixes.append("relation %s: %s '%s' resolved by name to entity %s" % (rid, "head" if side == "h" else "tail", v, alt))
                    if side == "h":
                        h = alt
                    else:
                        t = alt
                else:
                    G.checks.append("relation %s: %s '%s' is not an entity id" % (rid, "head" if side == "h" else "tail", v))
        typ = str(r.get("type") or r.get("relation") or r.get("predicate") or "associated_with")
        if typ not in RELATION_TYPES and typ not in G.seen_types:
            G.seen_types.add(typ)
            G.reviews.append("relation type '%s' (first: %s) not in the schema -- fine if deliberate (e.g. the task's own types)" % (typ, rid))
        evs_raw = as_list(r.get("evidence"))
        if not evs_raw and (r.get("paragraph") or r.get("quote")):
            evs_raw = [{"source": r.get("source"), "paragraph": r.get("paragraph"), "quote": r.get("quote")}]
        names_h = [ents[h]["name"]] + ents[h]["aliases"] if h in ents else []
        names_t = [ents[t]["name"]] + ents[t]["aliases"] if t in ents else []
        evs = [G.evidence(ev, names_h + names_t, "relation %s evidence %d" % (rid, j)) for j, ev in enumerate(evs_raw)]
        if not evs:
            G.checks.append("relation %s has no evidence (source + paragraph + quote)" % rid)
        ok_ev = [e for e in evs if e.get("resolved")]
        srcs = sorted({e["source"] for e in ok_ev})
        if len(srcs) > 1 and typ not in ("compared_with", "contradicts", "supports") and not r.get("cross_paper"):
            G.checks.append("relation %s combines evidence from %s -- one edge per paper (do not merge different papers' "
                            "conditions/samples/values); use cross_paper: true only for an explicit cross-paper comparison" % (rid, srcs))
        for e in ok_ev:
            if h in ents and e["source"] not in ents[h]["sources"]:
                G.checks.append("relation %s: head %s has no mention in %s, the evidence source" % (rid, h, e["source"]))
            if t in ents and e["source"] not in ents[t]["sources"]:
                G.checks.append("relation %s: tail %s has no mention in %s, the evidence source" % (rid, t, e["source"]))
        both = [e for e in ok_ev if present(names_h, e["_text"]) and present(names_t, e["_text"])]
        if ok_ev and not both:
            G.reviews.append("relation %s (%s %s %s): no evidence paragraph mentions both ends -- co-reference is fine, "
                             "co-occurrence is not evidence" % (rid, h, typ, t))
        txt = " ".join(e["_text"] for e in ok_ev)
        qtxt = " ".join(e.get("quote") or "" for e in ok_ev)
        for fld in ("value", "conditions", "condition", "context"):
            v = r.get(fld)
            if v:
                miss = [n for n in numbers(str(v)) if n not in set(numbers(txt)) and not re.fullmatch(r"\d", n)]
                if miss:
                    G.checks.append("relation %s: %s numbers %s not in its evidence paragraph(s)" % (rid, fld, miss))
        strength = r.get("strength") or "direct"
        if strength not in STRENGTHS:
            G.reviews.append("relation %s: strength '%s' not one of %s" % (rid, strength, STRENGTHS))
        if strength == "direct" and HEDGE.search(qtxt):
            G.reviews.append("relation %s: evidence is hedged (%s) but strength=direct -- use hypothesis/indirect" % (
                rid, HEDGE.search(qtxt).group(0)))
        if strength == "direct" and CITED.search(qtxt) and not r.get("attribution"):
            G.reviews.append("relation %s: evidence cites other work (%s) -- set attribution: cited if the claim is not this "
                             "paper's own finding" % (rid, CITED.search(qtxt).group(0)))
        key = (h, typ, t, tuple(srcs))
        if key in seen_edges:
            G.reviews.append("relation %s duplicates an earlier edge %s-%s-%s in %s" % (rid, h, typ, t, srcs))
        seen_edges.add(key)
        rels.append(OrderedDict([("id", rid), ("head", h), ("type", typ), ("tail", t), ("sources", srcs),
                                 ("strength", strength), ("evidence", evs)] +
                                [(k, v) for k, v in r.items() if k not in ("id", "head", "tail", "type", "relation", "predicate",
                                                                           "evidence", "subject", "object", "source_entity",
                                                                           "target", "strength", "paragraph", "quote", "source")]))
    return ents, rels


# ---------------------------------------------------------------------------
# queries
# ---------------------------------------------------------------------------

def run_query(q, ents, rels):
    q = q or {}
    name_idx = {}
    for eid, e in ents.items():
        for n in [e["name"]] + e["aliases"] + [eid]:
            name_idx.setdefault(norm_name(n), eid)

    def ent(x):
        if x in ents:
            return x
        return name_idx.get(norm_name(str(x or "")))
    rtypes = set(as_list(q.get("relation") or q.get("relations")))
    src = q.get("source")
    nodes, edges = OrderedDict(), []

    def add_edge(r):
        if r not in edges:
            edges.append(r)
        for x in (r["head"], r["tail"]):
            if x in ents:
                nodes[x] = ents[x]
    sel = [r for r in rels if (not rtypes or r["type"] in rtypes) and (not src or src in r["sources"])]
    kind = "?"
    if q.get("path"):
        kind = "path"
        a, b = [ent(x) for x in q["path"][:2]]
        if a and b:
            adj = defaultdict(list)
            for r in sel:
                adj[r["head"]].append((r["tail"], r))
                adj[r["tail"]].append((r["head"], r))
            prev = {a: None}
            dq = deque([a])
            while dq:
                x = dq.popleft()
                if x == b:
                    break
                for y, r in adj[x]:
                    if y not in prev and len(prev) < 5000:
                        prev[y] = (x, r)
                        dq.append(y)
            if b in prev:
                x = b
                while prev[x]:
                    px, r = prev[x]
                    add_edge(r)
                    x = px
                nodes[a] = ents[a]
    elif q.get("entity") or q.get("node"):
        kind = "neighbourhood"
        start = ent(q.get("entity") or q.get("node"))
        if start:
            nodes[start] = ents[start]
            frontier = {start}
            d = q.get("direction", "both")
            for _ in range(int(q.get("hops") or 1)):
                nxt = set()
                for r in sel:
                    if r["head"] in frontier and d in ("out", "both"):
                        add_edge(r)
                        nxt.add(r["tail"])
                    if r["tail"] in frontier and d in ("in", "both"):
                        add_edge(r)
                        nxt.add(r["head"])
                frontier = nxt
    elif q.get("shared") or q.get("cross_source"):
        kind = "shared"
        for eid, e in ents.items():
            if len(e["sources"]) > 1:
                nodes[eid] = e
    elif q.get("type") or q.get("entity_type"):
        kind = "by type"
        want = set(as_list(q.get("type") or q.get("entity_type")))
        for eid, e in ents.items():
            if e["type"] in want and (not src or src in e["sources"]):
                nodes[eid] = e
        for r in sel:
            if (q.get("with_relations") and (r["head"] in nodes or r["tail"] in nodes)):
                add_edge(r)
    elif rtypes or q.get("head_type") or q.get("tail_type"):
        kind = "edges"
        for r in sel:
            if q.get("head_type") and ents.get(r["head"], {}).get("type") not in as_list(q["head_type"]):
                continue
            if q.get("tail_type") and ents.get(r["tail"], {}).get("type") not in as_list(q["tail_type"]):
                continue
            add_edge(r)
    elif q.get("text"):
        kind = "text"
        rx = re.compile(q["text"], re.I)
        for eid, e in ents.items():
            if any(rx.search(n) for n in [e["name"]] + e["aliases"]):
                nodes[eid] = e
        for r in sel:
            if any(rx.search(ev.get("quote") or "") for ev in r["evidence"]):
                add_edge(r)
    undetermined = [r["id"] for r in edges if r["strength"] in ("hypothesis", "indirect", "cited")]
    return {"kind": kind, "nodes": list(nodes), "edges": [r["id"] for r in edges], "undetermined_edges": undetermined,
            "empty": not nodes and not edges}


def describe(res, ents, rels, limit=25):
    rmap = {r["id"]: r for r in rels}
    lines = []
    for rid in res["edges"][:limit]:
        r = rmap[rid]
        ev = next((e for e in r["evidence"] if e.get("resolved")), {})
        lines.append("%s: %s -[%s%s]-> %s  (%s %s/%s: \"%s\")" % (
            rid, ents.get(r["head"], {}).get("name", r["head"]), r["type"], "" if r["strength"] == "direct" else ", " + r["strength"],
            ents.get(r["tail"], {}).get("name", r["tail"]), r.get("value") or "", ev.get("source"), ev.get("paragraph"),
            (ev.get("quote") or "")[:140]))
    if not res["edges"]:
        for eid in res["nodes"][:limit]:
            e = ents[eid]
            m = next((x for x in e["mentions"] if x.get("resolved")), {})
            lines.append("%s [%s] %s  (%s/%s: \"%s\")" % (eid, e["type"], e["name"], m.get("source"), m.get("paragraph"),
                                                       (m.get("quote") or "")[:120]))
    return lines


# ---------------------------------------------------------------------------
# exports
# ---------------------------------------------------------------------------

def clean_ev(e):
    return OrderedDict((k, e[k]) for k in ("source", "paragraph", "page", "section", "quote", "quote_verified", "quote_auto",
                                           "quote_agent") if k in e and e[k] not in (None, ""))


def export(ents, rels, align, queries, corpus, stats, G, od):
    os.makedirs(od, exist_ok=True)
    nodes_out = [OrderedDict([(k, v) for k, v in e.items() if k != "mentions"] + [("mentions", [clean_ev(m) for m in e["mentions"]])])
                 for e in ents.values()]
    edges_out = [OrderedDict([(k, v) for k, v in r.items() if k != "evidence"] + [("evidence", [clean_ev(x) for x in r["evidence"]])])
                 for r in rels]
    graph = OrderedDict([("version", VERSION), ("sources", corpus["sources"]), ("nodes", nodes_out), ("edges", edges_out),
                         ("alignment", align), ("queries", queries), ("stats", stats),
                         ("checks_open", G.checks), ("review", G.reviews), ("auto_fixes", G.fixes)])
    jdump(graph, os.path.join(od, "graph.json"))
    with open(os.path.join(od, "nodes.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "name", "type", "scope", "aliases", "sources", "first_source", "first_paragraph", "first_quote"])
        for e in nodes_out:
            m = e["mentions"][0] if e["mentions"] else {}
            w.writerow([e["id"], e["name"], e["type"], e["scope"], "; ".join(e["aliases"]), " ".join(e["sources"]),
                        m.get("source"), m.get("paragraph"), m.get("quote")])
    with open(os.path.join(od, "edges.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "head", "type", "tail", "strength", "value", "conditions", "sources", "paragraphs", "quote"])
        for r in edges_out:
            w.writerow([r["id"], r["head"], r["type"], r["tail"], r["strength"], r.get("value", ""),
                        r.get("conditions") or r.get("condition") or "", " ".join(r["sources"]),
                        " ".join("%s/%s" % (x.get("source"), x.get("paragraph")) for x in r["evidence"]),
                        (r["evidence"][0].get("quote") if r["evidence"] else "")])
    # GraphML
    def xe(s):
        return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    g = io.StringIO()
    g.write('<?xml version="1.0" encoding="UTF-8"?>\n<graphml xmlns="http://graphml.graphdrawing.org/xmlns">\n')
    for k, f, t in (("name", "node", "string"), ("type", "node", "string"), ("sources", "node", "string"), ("aliases", "node", "string"),
                    ("rtype", "edge", "string"), ("strength", "edge", "string"), ("evidence", "edge", "string"), ("value", "edge", "string")):
        g.write('  <key id="%s" for="%s" attr.name="%s" attr.type="%s"/>\n' % (k, f, k, t))
    g.write('  <graph id="kg" edgedefault="directed">\n')
    for e in nodes_out:
        g.write('    <node id="%s"><data key="name">%s</data><data key="type">%s</data><data key="sources">%s</data><data key="aliases">%s</data></node>\n' % (
            xe(e["id"]), xe(e["name"]), xe(e["type"]), xe(" ".join(e["sources"])), xe("; ".join(e["aliases"]))))
    for r in edges_out:
        ev = "; ".join("%s/%s: %s" % (x.get("source"), x.get("paragraph"), (x.get("quote") or "")[:200]) for x in r["evidence"])
        g.write('    <edge id="%s" source="%s" target="%s"><data key="rtype">%s</data><data key="strength">%s</data><data key="value">%s</data><data key="evidence">%s</data></edge>\n' % (
            xe(r["id"]), xe(r["head"]), xe(r["tail"]), xe(r["type"]), xe(r["strength"]), xe(r.get("value", "")), xe(ev)))
    g.write("  </graph>\n</graphml>\n")
    open(os.path.join(od, "graph.graphml"), "w", encoding="utf-8").write(g.getvalue())
    render_svg(ents, rels, corpus, od)
    # report
    m = io.StringIO()
    w = m.write
    w("# 文献知识图谱\n\n- 生成：%s；节点 %d，边 %d，来源 %d；位置 = 组织方段落 ID（PDF 输入时为页码 + 块 id）\n\n" % (
        VERSION, len(ents), len(rels), len(corpus["sources"])))
    w("## 来源\n\n| source_id | DOI | 标题 | 作者数 | 许可 | 段落 | 文件（角色） |\n|---|---|---|---|---|---|---|\n")
    for s in corpus["sources"]:
        w("| %s | %s | %s | %d | %s | %d | %s |\n" % (s["source_id"], s["doi"] or "-", (s["title"] or "")[:80], len(s["authors"]),
                                                   s["license"] or "-", s["paragraphs"],
                                                   "; ".join("%s（%s）" % (f["file"], f["role"]) for f in s["files"])))
    w("\n## 节点\n\n| id | 名称 | 类型 | 别名 | 来源 | 证据 |\n|---|---|---|---|---|---|\n")
    for e in nodes_out:
        mm = e["mentions"][0] if e["mentions"] else {}
        w("| %s | %s | %s | %s | %s | %s/%s «%s» |\n" % (e["id"], e["name"], e["type"], ", ".join(e["aliases"]), " ".join(e["sources"]),
                                                       mm.get("source"), mm.get("paragraph"), (mm.get("quote") or "")[:100].replace("|", "/")))
    w("\n## 边\n\n| id | 头 | 关系 | 尾 | 强度 | 值/条件 | 证据 |\n|---|---|---|---|---|---|---|\n")
    for r in edges_out:
        ev = r["evidence"][0] if r["evidence"] else {}
        w("| %s | %s | %s | %s | %s | %s | %s/%s «%s» |\n" % (
            r["id"], ents.get(r["head"], {}).get("name", r["head"]), r["type"], ents.get(r["tail"], {}).get("name", r["tail"]),
            r["strength"], (str(r.get("value") or "") + " " + str(r.get("conditions") or "")).strip().replace("|", "/"),
            ev.get("source"), ev.get("paragraph"), (ev.get("quote") or "")[:120].replace("|", "/")))
    if align:
        w("\n## 跨篇对齐（合并 / 不得合并）\n\n")
        for al in align:
            w("- %s：%s — %s\n" % (al.get("decision"), ", ".join(map(str, al.get("entities", []))), al.get("basis") or al.get("why") or ""))
    w("\n## 查询\n\n")
    for q in queries:
        w("### %s %s\n\n`%s`\n\n" % (q["id"], q.get("question", ""), json.dumps(q.get("query"), ensure_ascii=False)))
        if q["result"]["empty"]:
            w("- 无结果（图谱中没有满足条件的节点或边）\n")
        for line in q["lines"]:
            w("- %s\n" % line)
        if q["result"]["undetermined_edges"]:
            w("- 不确定的边（hypothesis/indirect/cited）：%s\n" % ", ".join(q["result"]["undetermined_edges"]))
        w("\n")
    for key, title in (("not_reported", "未报告"), ("conflicts", "冲突"), ("uncertainties", "不确定")):
        v = as_list(G.raw.get(key))
        if v:
            w("## %s\n\n" % title + "".join("- %s\n" % (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)) for x in v) + "\n")
    w("## 核验\n\n- 证据 %d 条，引文核验通过 %d（另有 %d 条由脚本从段落中逐字选句）\n- 未解决 CHECK %d，REVIEW %d，自动修复 %d\n" % (
        G.n_ev, G.n_ev_ok, G.n_auto, len(G.checks), len(G.reviews), len(G.fixes)))
    for c in G.checks[:40]:
        w("  - CHECK %s\n" % c)
    open(os.path.join(od, "kg.md"), "w", encoding="utf-8").write(m.getvalue())
    qm = io.StringIO()
    for q in queries:
        qm.write("## %s %s\n\n```json\n%s\n```\n\n%s\n\n" % (q["id"], q.get("question", ""), json.dumps(q.get("query"), ensure_ascii=False),
                                                         "\n".join("- " + x for x in q["lines"]) or "- 无结果"))
    open(os.path.join(od, "queries.md"), "w", encoding="utf-8").write(qm.getvalue())


def render_svg(ents, rels, corpus, od):
    srcs = [s["source_id"] for s in corpus["sources"]]
    W, H = 1400, 900
    groups = defaultdict(list)
    for eid, e in ents.items():
        key = "shared" if len(e["sources"]) > 1 else (e["sources"][0] if e["sources"] else "none")
        groups[key].append(eid)
    order = srcs[:1] + (["shared"] if groups.get("shared") else []) + srcs[1:] + (["none"] if groups.get("none") else [])
    pos = {}
    ncol = max(1, len(order))
    for ci, key in enumerate(order):
        ids = groups.get(key, [])
        cx = W * (ci + 0.5) / ncol
        n = len(ids)
        for k, eid in enumerate(ids):
            ang = 2 * math.pi * k / max(1, n)
            rad = min(W / ncol * 0.4, 60 + 9 * n)
            pos[eid] = (cx + rad * math.cos(ang) * 0.9, H / 2 + rad * math.sin(ang) * 1.6)
    col = {"Material": "#4e79a7", "Compound": "#4e79a7", "Method": "#f28e2b", "Technique": "#f28e2b", "Process": "#f28e2b",
           "Metric": "#59a14f", "Property": "#59a14f", "Result": "#e15759", "Claim": "#e15759", "Device": "#b07aa1",
           "Sample": "#b07aa1", "Condition": "#9c755f"}
    s = io.StringIO()
    s.write('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">\n' % (W, H))
    s.write('<rect width="100%%" height="100%%" fill="white"/>\n')
    for ci, key in enumerate(order):
        s.write('<text x="%d" y="24" font-size="15" text-anchor="middle" fill="#333">%s</text>\n' % (W * (ci + 0.5) / ncol, key))
    for r in rels:
        if r["head"] in pos and r["tail"] in pos:
            (x1, y1), (x2, y2) = pos[r["head"]], pos[r["tail"]]
            dash = "" if r["strength"] == "direct" else ' stroke-dasharray="4,3"'
            s.write('<line x1="%.0f" y1="%.0f" x2="%.0f" y2="%.0f" stroke="#999"%s/>\n' % (x1, y1, x2, y2, dash))
            s.write('<text x="%.0f" y="%.0f" fill="#777" font-size="9">%s</text>\n' % ((x1 + x2) / 2, (y1 + y2) / 2, r["type"]))
    for eid, (x, y) in pos.items():
        e = ents[eid]
        s.write('<circle cx="%.0f" cy="%.0f" r="7" fill="%s"/>\n' % (x, y, col.get(e["type"], "#bab0ab")))
        lab = (e["name"] if len(e["name"]) <= 28 else e["name"][:26] + "…").replace("&", "&amp;").replace("<", "&lt;")
        s.write('<text x="%.0f" y="%.0f">%s</text>\n' % (x + 9, y + 4, lab))
    s.write("</svg>\n")
    open(os.path.join(od, "kg_preview.svg"), "w", encoding="utf-8").write(s.getvalue())
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (W, H), "white")
        dr = ImageDraw.Draw(im)
        for r in rels:
            if r["head"] in pos and r["tail"] in pos:
                dr.line([pos[r["head"]], pos[r["tail"]]], fill=(160, 160, 160), width=1)
        for eid, (x, y) in pos.items():
            c = col.get(ents[eid]["type"], "#bab0ab")
            dr.ellipse([x - 6, y - 6, x + 6, y + 6], fill=c)
            dr.text((x + 9, y - 5), ents[eid]["name"][:28].encode("ascii", "replace").decode(), fill=(30, 30, 30))
        for ci, key in enumerate(order):
            dr.text((W * (ci + 0.5) / ncol - 20, 10), key, fill=(0, 0, 0))
        im.save(os.path.join(od, "kg_preview.png"))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# result.json
# ---------------------------------------------------------------------------

def field_key(f):
    t = str(f)
    zh = (("节点", "nodes"), ("实体", "nodes"), ("边", "edges"), ("关系", "edges"), ("三元组", "edges"), ("查询", "queries"),
          ("对齐", "alignment"), ("合并", "alignment"), ("别名", "alignment"), ("冲突", "conflicts"), ("来源", "sources"),
          ("证据", "evidence"), ("图谱", "graph"), ("统计", "stats"), ("未报告", "not_reported"), ("不确定", "uncertainties"))
    for k, v in zh:
        if k in t:
            return v
    toks = "_".join(C.field_tokens(t))
    for rx, k in ((r"(^|_)(node|nodes|entit|concept)", "nodes"), (r"(^|_)(edge|edges|relation|triple|link)", "edges"),
                  (r"quer", "queries"), (r"align|merge|alias|dedup|normali[sz]|canonical", "alignment"),
                  (r"conflict|not_merged|keep_separate|contradict", "conflicts"),
                  (r"(^|_)(source|sources|corpus|paper|papers|document|provenance|manifest)", "sources"),
                  (r"evidence|anchor|locator|citation", "evidence"), (r"graph|export|kg($|_)|file", "graph"),
                  (r"stat|summary|count|metric", "stats"), (r"not_reported|missing", "not_reported"),
                  (r"uncertain", "uncertainties"), (r"change|update|incremental|log", "changes")):
        if re.search(rx, toks):
            return k
    return None


def cmd_build(a):
    corpus = load_corpus()
    raw, files, errs = load_graph_files(a.graph)
    G = Graph(corpus, raw)
    for e in errs:
        G.checks.append(e)
    G.fixes += raw.pop("_notes", [])
    print("graph parts: %s" % ", ".join(os.path.basename(f) for f in files))
    ents, rels = build_graph(G)
    align = []
    for al in as_list(raw.get("alignment") or raw.get("merges")):
        if isinstance(al, dict):
            ids = [str(x) for x in as_list(al.get("entities") or al.get("ids") or [al.get("a"), al.get("b")]) if x]
            bad = [x for x in ids if x not in ents]
            if bad:
                G.checks.append("alignment %s: unknown entity id(s) %s" % (ids, bad))
            dec = al.get("decision") or ("merge" if al.get("merge") else "keep_separate")
            if dec not in ("merge", "keep_separate", "undetermined"):
                G.reviews.append("alignment %s: decision '%s' (use merge / keep_separate / undetermined)" % (ids, dec))
            if not (al.get("basis") or al.get("why") or al.get("reason")):
                G.checks.append("alignment %s: give the basis/why of the decision" % ids)
            if dec == "merge" and any(ents.get(x, {}).get("type") in INSTANCE_TYPES for x in ids):
                G.checks.append("alignment %s: merging instance-type entities across papers is not allowed" % ids)
            align.append(OrderedDict([("entities", ids), ("decision", dec), ("basis", al.get("basis") or al.get("why") or al.get("reason")),
                                      ("canonical", al.get("canonical"))]))
    for eid, e in ents.items():
        if len(e["sources"]) > 1:
            align.append(OrderedDict([("entities", [eid]), ("decision", "merge"), ("basis", e.get("merge_basis") or e.get("alignment_basis")),
                                      ("sources", e["sources"])]))
    for x in as_list(raw.get("not_merged")):
        if isinstance(x, dict):
            align.append(OrderedDict([("entities", [str(y) for y in as_list(x.get("entities") or [x.get("a"), x.get("b")]) if y]),
                                      ("decision", "keep_separate"), ("basis", x.get("why") or x.get("basis"))]))
    queries = []
    for i, q in enumerate(as_list(raw.get("queries"))):
        if not isinstance(q, dict):
            continue
        spec = q.get("query") or {k: v for k, v in q.items() if k not in ("id", "question", "expected")}
        res = run_query(spec, ents, rels)
        queries.append(OrderedDict([("id", q.get("id") or "Q%d" % (i + 1)), ("question", q.get("question")), ("query", spec),
                                    ("result", res), ("lines", describe(res, ents, rels))]))
        if res["empty"]:
            G.reviews.append("query %s returned no result -- report it as such (that is allowed) or fix the query" % queries[-1]["id"])
    if len(queries) < 3:
        G.checks.append("only %d executed queries: give at least 3 in \"queries\" (see SKILL.md query forms)" % len(queries))
    tcount = Counter(e["type"] for e in ents.values())
    rcount = Counter(r["type"] for r in rels)
    per_src = {s: {"nodes": sum(1 for e in ents.values() if s in e["sources"]), "edges": sum(1 for r in rels if s in r["sources"])}
               for s in G.sources}
    for s, v in per_src.items():
        if len(G.sources) > 1 and (v["nodes"] == 0 or v["edges"] == 0):
            G.checks.append("source %s has %d nodes / %d edges -- every source must be represented in the graph" % (s, v["nodes"], v["edges"]))
    stats = OrderedDict([("nodes", len(ents)), ("edges", len(rels)), ("node_types", dict(tcount)), ("relation_types", dict(rcount)),
                         ("per_source", per_src), ("shared_nodes", sum(1 for e in ents.values() if len(e["sources"]) > 1)),
                         ("alignment_decisions", len(align)), ("queries", len(queries)), ("evidence_items", G.n_ev),
                         ("quotes_verified", G.n_ev_ok), ("quotes_auto_selected", G.n_auto), ("checks_open", len(G.checks)),
                         ("reviews", len(G.reviews))])
    print("graph: %d nodes (%s) | %d edges (%s) | shared nodes %d | alignment %d | queries %d | evidence %d (verified %d, "
          "auto-quoted %d) | %d CHECK, %d REVIEW" % (
              len(ents), ", ".join("%s %d" % kv for kv in tcount.most_common(6)), len(rels),
              ", ".join("%s %d" % kv for kv in rcount.most_common(6)), stats["shared_nodes"], len(align), len(queries),
              G.n_ev, G.n_ev_ok, G.n_auto, len(G.checks), len(G.reviews)))
    for f in G.fixes[:15]:
        print("FIXED: " + f)
    for c in G.checks[:40]:
        print("CHECK: " + c)
    for r in G.reviews[:20]:
        print("REVIEW: " + r)
    if len(G.reviews) > 20:
        print("REVIEW: ... %d more in kg.md" % (len(G.reviews) - 20))
    for q in queries:
        print("QUERY %s %s -> %d nodes, %d edges%s" % (q["id"], (q.get("question") or "")[:70], len(q["result"]["nodes"]),
                                                       len(q["result"]["edges"]), " (no result)" if q["result"]["empty"] else ""))
    od = os.path.join(OUT, "kg")
    export(ents, rels, align, queries, corpus, stats, G, od)
    print("wrote %s/{graph.json,nodes.csv,edges.csv,graph.graphml,kg.md,queries.md,kg_preview.svg%s}" % (
        od, ",kg_preview.png" if os.path.exists(os.path.join(od, "kg_preview.png")) else ""))
    write_result(a, corpus, ents, rels, align, queries, stats, G, raw)
    if G.checks:
        print("=== %d CHECK(s) open: fix graph.json (or add graph-2.json) and run kg.py build again; outputs are written ===" % len(G.checks))
    return 0


def write_result(a, corpus, ents, rels, align, queries, stats, G, raw):
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    contract, fields = C.find_contract(case) if case else (None, [])
    specs = C.contract_specs(contract) if contract else {}
    sf = jload(os.path.join(wd(), "status.json"), {}) or {}
    user = dict(sf.get("fields") or {})
    if isinstance(raw.get("fields"), dict):
        user.update(raw["fields"])
    nodes_v = [OrderedDict([("id", e["id"]), ("name", e["name"]), ("type", e["type"]), ("aliases", e["aliases"]),
                            ("sources", e["sources"]), ("evidence", [clean_ev(m) for m in e["mentions"]])]) for e in ents.values()]
    edges_v = [OrderedDict([("id", r["id"]), ("head", r["head"]), ("head_name", ents.get(r["head"], {}).get("name")), ("type", r["type"]),
                            ("tail", r["tail"]), ("tail_name", ents.get(r["tail"], {}).get("name")), ("strength", r["strength"])] +
                           [(k, r[k]) for k in ("value", "conditions", "condition", "attribution", "polarity") if r.get(k)] +
                           [("sources", r["sources"]), ("evidence", [clean_ev(x) for x in r["evidence"]])]) for r in rels]
    q_v = [OrderedDict([("id", q["id"]), ("question", q.get("question")), ("query", q["query"]), ("result_nodes", q["result"]["nodes"]),
                        ("result_edges", q["result"]["edges"]), ("undetermined_edges", q["result"]["undetermined_edges"]),
                        ("no_result", q["result"]["empty"]), ("answer", q["lines"])]) for q in queries]
    conflicts = [x for x in align if x["decision"] == "keep_separate"] + as_list(raw.get("conflicts"))
    evidence = []
    for r in rels:
        for x in r["evidence"]:
            evidence.append(dict(clean_ev(x), supports=r["id"]))
    vals = {"nodes": nodes_v, "edges": edges_v, "queries": q_v, "alignment": align, "conflicts": conflicts,
            "sources": corpus["sources"], "evidence": evidence, "stats": stats, "not_reported": as_list(raw.get("not_reported")),
            "uncertainties": as_list(raw.get("uncertainties")) + ["open check: " + c for c in G.checks] + caveats(corpus, G),
            "graph": {"graph_json": "kg/graph.json", "nodes_csv": "kg/nodes.csv", "edges_csv": "kg/edges.csv",
                      "graphml": "kg/graph.graphml", "report": "kg/kg.md", "preview_svg": "kg/kg_preview.svg"},
            "changes": [{"step": "kg.py build", "graph_files": [os.path.basename(f) for f in [a.graph]], "auto_fixes": G.fixes[:30]}]}
    status = sf.get("status") or raw.get("status")
    auto = "success" if not G.checks else "partial"
    if status not in ("success", "partial", "cannot_determine", "failed", "refused") or (status == "success" and G.checks):
        status = auto
    reason = sf.get("status_reason") or raw.get("status_reason") or (
        "graph built: %d nodes, %d edges, %d queries executed; all evidence bound to source + paragraph" % (len(ents), len(rels), len(queries))
        if status == "success" else "%d check(s) open (see kg/kg.md)" % len(G.checks))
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
    extra = OrderedDict([("sources", corpus["sources"]), ("stats", stats), ("outputs", vals["graph"]),
                         ("uncertainties", vals["uncertainties"]), ("not_reported", vals["not_reported"]),
                         ("change_records", vals["changes"])])
    if strict:
        jdump(extra, os.path.join(OUT, "result_details.json"))
    else:
        for k, v in extra.items():
            res.setdefault(k, v)
    jdump(res, os.path.join(OUT, "result.json"))
    # contract files
    import shutil
    od = os.path.join(OUT, "kg")
    copied = []
    for fn in C.contract_files(contract) if contract else []:
        base = os.path.basename(fn).lower()
        src = None
        if re.search(r"node|entit", base) and base.endswith(".csv"):
            src = "nodes.csv"
        elif re.search(r"edge|relation|triple", base) and base.endswith(".csv"):
            src = "edges.csv"
        elif base.endswith((".graphml", ".xml")):
            src = "graph.graphml"
        elif base.endswith(".json") and base != "result.json":
            src = "graph.json"
        elif base.endswith(".md"):
            src = "queries.md" if "quer" in base else "kg.md"
        elif base.endswith(".svg"):
            src = "kg_preview.svg"
        elif base.endswith(".png") and os.path.exists(os.path.join(od, "kg_preview.png")):
            src = "kg_preview.png"
        if src:
            dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(od, src), dst)
            copied.append(os.path.relpath(dst, OUT))
    empty = [f for f in fields or [] if res.get(f) in (None, "", [], {})]
    print("result.json -> %s | status=%s%s" % (os.path.join(OUT, "result.json"), status,
                                               (" | contract files copied: " + ", ".join(copied)) if copied else ""))
    if mapping:
        print("contract mapping: " + "; ".join(mapping))
    if empty:
        print("CHECK: contract field(s) empty: %s -- fill them in %s/status.json \"fields\"" % (empty, wd()))


def caveats(corpus, G):
    out = []
    if G.n_auto:
        out.append("%d of %d evidence quotes were selected by kg.py from the cited paragraph (verbatim; pairing by name "
                   "overlap)" % (G.n_auto, G.n_ev))
    out += ["review: " + r for r in G.reviews[:30]]
    for s in corpus["sources"]:
        if any(f["synthetic_ids"] for f in s["files"] if f["role"] == "canonical"):
            out.append("%s: paragraph ids were synthesised by kg.py (file#n / L<line>), the material had none" % s["source_id"])
        if all(f["format"] != "pdf" for f in s["files"]):
            out.append("%s: locations are the material's paragraph ids; no PDF page numbers exist in this input" % s["source_id"])
    out.append("node/edge texts and relation types are the agent's reading of the papers; quotes, ids and numbers were "
               "checked by kg.py, interpretations were not")
    return out


def cmd_query(a):
    g = jload(os.path.join(OUT, "kg", "graph.json"))
    if not g:
        sys.exit("run kg.py build first")
    ents = OrderedDict((n["id"], n) for n in g["nodes"])
    rels = g["edges"]
    q = json.loads(a.q)
    res = run_query(q, ents, rels)
    print(json.dumps(res, ensure_ascii=False))
    for line in describe(res, ents, rels, 50):
        print("- " + line)
    return 0


def main(argv=None):
    global WORK, OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("load")
    p.add_argument("--input", default="/input")
    p.add_argument("--case", default="/input/case.json")
    p = sub.add_parser("read")
    p.add_argument("--source", default=None)
    p.add_argument("--part", type=int, default=1)
    p.add_argument("--part-chars", type=int, default=12000)
    p.add_argument("--section", default=None)
    p.add_argument("--all-sections", action="store_true")
    p = sub.add_parser("build")
    p.add_argument("--graph", default=None)
    p.add_argument("--case", default="/input/case.json")
    p = sub.add_parser("query")
    p.add_argument("q")
    a = ap.parse_args(argv)
    WORK, OUT = a.work, a.out
    if a.cmd == "build" and not a.graph:
        a.graph = os.path.join(wd(), "graph.json")
    fn = {"load": cmd_load, "read": cmd_read, "build": cmd_build, "query": cmd_query}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 1
    return fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
