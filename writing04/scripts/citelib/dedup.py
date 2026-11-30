"""Explainable duplicate detection and record merging.

Rules (first match wins; each pair decision carries a rule id and a human-readable basis):
  D1 same DOI                         -> merge
  D2 same arXiv id (incl. 10.48550/arXiv.X DOIs) -> merge
  D3 same PMID / ISBN                 -> merge
  D4 same normalised title + same first-author surname (or same year when an author list is missing) -> merge
  D5 cross-language: one record's alternate title (English title of a CNKI record) equals the other's title,
     plus same year or same first author (pinyin initials not used) -> merge
  D6 preprint vs published: title similarity >= 0.88, same first author, year gap <= 2, one side is a preprint
     -> merge, published version is canonical, preprint id kept as alias
  D7 near-duplicate title (similarity >= 0.93) + same first author + |year| <= 1 -> merge
  R1 similar title but different first author or year gap > 2 -> REVIEW (not merged)
  N1 same first author + same year but different title -> never merged (homonym guard)
Conflicting identifiers (two different DOIs) block D4-D7 unless one record is a preprint (D6).
"""
from __future__ import annotations

import difflib
import re

from .bibio import CJK, fold, surname

STOP = set("a an the of and for in on to with by from at via using towards toward into".split())


def yint(y):
    m = re.search(r"\d{4}", str(y or ""))
    return int(m.group(0)) if m else None


def ntitle(t):
    t = fold(t or "")
    t = re.sub(r"<[^>]+>|\$[^$]*\$", " ", t)
    t = re.sub(r"[^\w㐀-鿿]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def title_sim(a, b):
    a, b = ntitle(a), ntitle(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if CJK.search(a) or CJK.search(b):
        return difflib.SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio()
    ta = [w for w in a.split() if w not in STOP]
    tb = [w for w in b.split() if w not in STOP]
    seq = difflib.SequenceMatcher(None, ta, tb).ratio()
    ch = difflib.SequenceMatcher(None, a, b).ratio()
    return max(seq, ch)


def first_sur(r):
    for a in r.get("authors") or []:
        s = surname(a)
        if s:
            return fold(s)
    return ""


def is_preprint(r):
    if r.get("type") in ("conference", "book", "chapter", "thesis", "report", "patent", "standard") or (r.get("type") == "article" and r.get("volume")):
        return False  # a published version that also lists its arXiv id
    return r.get("type") == "preprint" or bool(r.get("arxiv") and not r.get("volume") and not (r.get("doi") or "").startswith("10.") or
                                               re.search(r"arxiv|biorxiv|medrxiv|chemrxiv|ssrn|research square|preprint|10\.1101/", (r.get("container") or "") + (r.get("doi") or ""), re.I))


def ids(r):
    out = {}
    d = (r.get("doi") or "").lower()
    if d.startswith("10.48550/arxiv."):
        out["arxiv"] = d.split("arxiv.", 1)[1]
    elif d:
        out["doi"] = d
    if r.get("arxiv"):
        out["arxiv"] = r["arxiv"]
    if r.get("pmid"):
        out["pmid"] = re.sub(r"[^0-9]", "", r["pmid"])
    v = re.sub(r"[^0-9Xx]", "", r.get("isbn") or "")
    # an ISBN identifies a book, not its chapters; ISSNs (8 digits) identify a journal and are never used
    if len(v) in (10, 13) and r.get("type") == "book" and not re.fullmatch(r"\d{4}-?\d{3}[\dXx]", (r.get("isbn") or "").strip()):
        out["isbn"] = v.upper()
    return out


def compare(a, b):
    """(decision, rule, basis) with decision in merge|review|distinct."""
    ia, ib = ids(a), ids(b)
    if ia.get("doi") and ia.get("doi") == ib.get("doi"):
        return "merge", "D1", "same DOI %s" % ia["doi"]
    if ia.get("arxiv") and ia.get("arxiv") == ib.get("arxiv"):
        return "merge", "D2", "same arXiv id %s" % ia["arxiv"]
    for k in ("pmid", "isbn"):
        if ia.get(k) and ia.get(k) == ib.get(k):
            return "merge", "D3", "same %s %s" % (k.upper(), ia[k])
    doi_conflict = ia.get("doi") and ib.get("doi") and ia["doi"] != ib["doi"]
    fa, fb = first_sur(a), first_sur(b)
    ya, yb = a.get("year"), b.get("year")
    ygap = abs(yint(ya) - yint(yb)) if yint(ya) and yint(yb) else None
    ts = title_sim(a.get("title"), b.get("title"))
    alt = max(title_sim(a.get("title_alt"), b.get("title")) if a.get("title_alt") else 0,
              title_sim(b.get("title_alt"), a.get("title")) if b.get("title_alt") else 0,
              title_sim(a.get("title_alt"), b.get("title_alt")) if a.get("title_alt") and b.get("title_alt") else 0)
    pre = is_preprint(a) != is_preprint(b)
    same_au = bool(fa and fb and fa == fb)
    if doi_conflict and not pre:
        if ts >= 0.93:
            return "review", "R2", "titles match (%.2f) but DOIs differ (%s vs %s): different versions or a metadata error" % (ts, ia["doi"], ib["doi"])
        return "distinct", "-", "different DOIs"
    if ntitle(a.get("title")) == ntitle(b.get("title")) and ntitle(a.get("title")):
        if same_au or (not fa or not fb) and ya and ya == yb:
            if ygap is not None and ygap > 2 and not pre:
                return "review", "R1", "identical title, same first author, but years %s vs %s" % (ya, yb)
            if pre:
                return "merge", "D6", "identical title + first author '%s'; preprint vs published version (%s vs %s)" % (fa, ya, yb)
            return "merge", "D4", "identical normalised title + %s" % ("first author '%s'" % fa if same_au else "same year %s" % ya)
        if fa and fb and fa != fb:
            return "review", "R1", "identical title but first authors differ (%s vs %s)" % (fa, fb)
    if alt >= 0.9:
        if (ya and ya == yb) or same_au:
            return "merge", "D5", "cross-language pair: alternate title matches (%.2f) + %s" % (alt, "year %s" % ya if ya == yb else "first author")
        return "review", "R1", "alternate-language title matches (%.2f) but year/author differ" % alt
    if pre and ts >= 0.88 and same_au and (ygap is None or ygap <= 2):
        return "merge", "D6", "preprint vs published: title similarity %.2f, first author '%s', years %s/%s" % (ts, fa, ya, yb)
    if ts >= 0.93 and same_au and (ygap is None or ygap <= 1):
        return "merge", "D7", "near-identical title (%.2f) + first author '%s' + year %s/%s" % (ts, fa, ya, yb)
    if ts >= 0.85:
        return "review", "R1", "similar titles (%.2f) but %s" % (ts, "first authors differ" if not same_au else "year gap %s" % ygap)
    if same_au and ya and ya == yb and ts < 0.6:
        return "distinct", "N1", "same first author and year, different works (title similarity %.2f)" % ts
    return "distinct", "-", ""


def completeness(r):
    keys = ("authors", "title", "container", "year", "volume", "issue", "pages", "doi", "publisher")
    return sum(1 for k in keys if r.get(k))


def canonical_of(group, lang=None, prefer=None):
    if prefer:
        for r in group:
            if r.get("id") == prefer:
                return r
    pub = [r for r in group if not is_preprint(r)]
    pool = pub or group
    yrs = [yint(r["year"]) for r in pool if yint(r.get("year"))]
    if len(yrs) >= 2 and max(yrs) - min(yrs) > 2:  # original vs later reprint: the original is the work being cited
        first = min(yrs)
        pool = [r for r in pool if yint(r.get("year")) == first]
    return max(pool, key=lambda r: (r.get("lang") == lang if lang else 0, completeness(r), r.get("fmt") == "bib", -group.index(r)))


MERGE_FIELDS = ("title_alt", "container", "year", "volume", "issue", "pages", "doi", "arxiv", "pmid", "url", "publisher",
                "place", "isbn", "abstract", "keywords", "edition")


def merge_group(group, lang=None, prefer=None):
    """Canonical record + filled fields + field conflicts."""
    c = dict(canonical_of(group, lang, prefer))
    filled, conflicts = [], []
    for r in group:
        if r is c:
            continue
        for k in MERGE_FIELDS:
            v = r.get(k)
            if not v:
                continue
            if k == "title_alt":
                pass
            if not c.get(k):
                if is_preprint(r) and not is_preprint(c) and k in ("year", "container", "volume", "issue", "pages", "doi"):
                    continue
                if yint(r.get("year")) and yint(c.get("year")) and abs(yint(r["year"]) - yint(c["year"])) > 2 and k in ("container", "volume", "issue", "pages", "doi"):
                    continue  # a reprint's journal data do not belong to the original
                c[k] = v
                filled.append({"field": k, "value": v, "from": r["id"]})
            elif yint(r.get("year")) and yint(c.get("year")) and abs(yint(r["year"]) - yint(c["year"])) > 2:
                continue  # original vs reprint: different by design
            elif str(c[k]).strip().lower() != str(v).strip().lower() and k in ("year", "volume", "issue", "pages", "doi", "container"):
                if k == "container" and r.get("lang") != c.get("lang"):
                    continue  # same journal, other-language name
                if is_preprint(r) and not is_preprint(c):
                    continue  # preprint metadata is expected to differ
                conflicts.append({"field": k, "kept": c[k], "other": v, "other_record": r["id"]})
        if r.get("lang") != c.get("lang") and r.get("title") and not c.get("title_alt"):
            c["title_alt"] = r["title"]
            filled.append({"field": "title_alt", "value": r["title"], "from": r["id"]})
        if len(r.get("authors") or []) > len(c.get("authors") or []) and r.get("lang") == c.get("lang"):
            if first_sur(r) == first_sur(c):
                filled.append({"field": "authors", "value": "%d names" % len(r["authors"]), "from": r["id"]})
                c["authors"] = r["authors"]
    for r in group:
        if is_preprint(r) and r is not c and r.get("arxiv") and not c.get("arxiv"):
            c["arxiv"] = r["arxiv"]
    return c, filled, conflicts


def find_duplicates(recs, force_merge=(), force_split=()):
    """recs: list with unique 'id'. Returns (groups[list of ids], pair_log, reviews)."""
    n = len(recs)
    parent = list(range(n))
    idx = {r["id"]: i for i, r in enumerate(recs)}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    split = {frozenset(p) for p in force_split}
    log, reviews = [], []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = recs[i], recs[j]
            if frozenset((a["id"], b["id"])) in split:
                log.append({"a": a["id"], "b": b["id"], "decision": "distinct", "rule": "USER", "basis": "kept separate by agent decision"})
                continue
            dec, rule, basis = compare(a, b)
            if dec == "merge":
                parent[find(i)] = find(j)
                log.append({"a": a["id"], "b": b["id"], "decision": "merge", "rule": rule, "basis": basis})
            elif dec == "review":
                reviews.append({"a": a["id"], "b": b["id"], "rule": rule, "basis": basis})
                log.append({"a": a["id"], "b": b["id"], "decision": "review", "rule": rule, "basis": basis})
            elif rule == "N1":
                log.append({"a": a["id"], "b": b["id"], "decision": "distinct", "rule": rule, "basis": basis})
    for pair in force_merge:
        pair = [p for p in pair if p in idx]
        for p in pair[1:]:
            parent[find(idx[p])] = find(idx[pair[0]])
            log.append({"a": pair[0], "b": p, "decision": "merge", "rule": "USER", "basis": "merged by agent decision"})
    # a split request also has to undo transitive merges
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(recs[i]["id"])
    out = []
    for g in groups.values():
        sub = [g]
        for p in split:
            p = list(p)
            if p[0] in g and p[1] in g:
                nxt = []
                for s in sub:
                    if p[0] in s and p[1] in s:
                        a = [x for x in s if x != p[1]]
                        nxt += [a, [p[1]]]
                    else:
                        nxt.append(s)
                sub = nxt
        out += sub
    return out, log, reviews
