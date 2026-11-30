"""Reference-library readers and writers (stdlib only).

Readers return a list of record dicts with these keys (missing ones absent):
  key, type, title, title_alt, authors[list "Family, Given"], year, container, volume, issue, pages,
  doi, arxiv, pmid, isbn, url, publisher, place, edition, lang (zh|en), abstract, keywords, note,
  src (file:line), fmt (bib|ris|enw|cnki|csl|nbib|reftext), raw (original entry text)
Formats: BibTeX/BibLaTeX, RIS, EndNote tagged (.enw), NoteExpress / CNKI / RefWorks exports,
PubMed MEDLINE (.nbib), CSL-JSON (any list/dict of entries), formatted reference lists
(GB/T 7714, APA, IEEE, Vancouver; one per line or numbered).
"""
from __future__ import annotations

import json
import os
import re
import unicodedata

CJK = re.compile(r"[\u3400-\u9fff]")

TYPE_MAP = {
    "article": "article", "journal article": "article", "jour": "article", "jfull": "article", "journal": "article",
    "article-journal": "article", "期刊": "article", "期刊论文": "article", "j": "article", "magazine article": "article",
    "inproceedings": "conference", "conference": "conference", "conf": "conference", "cpaper": "conference",
    "paper-conference": "conference", "proceedings": "proceedings", "conference paper": "conference",
    "conference proceedings": "conference", "会议": "conference", "会议论文": "conference", "c": "conference",
    "book": "book", "m": "book", "专著": "book", "图书": "book", "inbook": "chapter", "incollection": "chapter",
    "chap": "chapter", "chapter": "chapter", "book section": "chapter",
    "phdthesis": "thesis", "mastersthesis": "thesis", "thesis": "thesis", "thes": "thesis", "d": "thesis",
    "学位论文": "thesis", "博士论文": "thesis", "硕士论文": "thesis", "dissertation": "thesis",
    "techreport": "report", "report": "report", "rprt": "report", "r": "report", "报告": "report",
    "patent": "patent", "pat": "patent", "p": "patent", "专利": "patent",
    "standard": "standard", "s": "standard", "标准": "standard", "std": "standard",
    "misc": "misc", "online": "web", "webpage": "web", "elec": "web", "web page": "web", "eb/ol": "web", "电子文献": "web",
    "preprint": "preprint", "unpublished": "preprint", "posted-content": "preprint", "manuscript": "preprint",
    "dataset": "dataset", "data": "dataset", "software": "software", "computer program": "software",
    "newspaper": "newspaper", "newspaper article": "newspaper", "n": "newspaper", "报纸": "newspaper",
}


def norm_type(t, rec=None):
    t0 = (t or "").strip().lower().lstrip("@")
    t1 = TYPE_MAP.get(t0)
    if not t1:
        for k, v in TYPE_MAP.items():
            if len(k) > 2 and k in t0:
                t1 = v
                break
    t1 = t1 or "misc"
    if rec is not None and t1 in ("misc", "article", "preprint"):
        cont = (rec.get("container") or "") + " " + (rec.get("publisher") or "") + " " + (rec.get("note") or "")
        if rec.get("arxiv") or re.search(r"arxiv|biorxiv|medrxiv|chemrxiv|ssrn|preprint|research square", cont, re.I):
            if t1 == "misc" or not rec.get("volume"):
                t1 = "preprint"
    return t1


def lang_of(rec):
    s = (rec.get("title") or "") + " ".join(rec.get("authors") or [])
    return "zh" if CJK.search(s) else "en"


# ---------------------------------------------------------------- LaTeX decoding
ACC = {"\"": "\u0308", "'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", "=": "\u0304", ".": "\u0307",
       "u": "\u0306", "v": "\u030c", "H": "\u030b", "c": "\u0327", "k": "\u0328", "r": "\u030a"}
SPECIAL = {"\\ss": "ß", "\\o": "ø", "\\O": "Ø", "\\ae": "æ", "\\AE": "Æ", "\\aa": "å", "\\AA": "Å", "\\l": "ł",
           "\\L": "Ł", "\\i": "ı", "\\oe": "œ", "\\OE": "Œ", "\\&": "&", "\\%": "%", "\\_": "_", "\\$": "$", "\\#": "#",
           "--": "–", "~": " "}


def delatex(s):
    if not s:
        return s
    s = re.sub(r"\\(?:textit|textbf|emph|textrm|textsc|mathrm|mathit|text|textsuperscript|textsubscript)\s*\{([^{}]*)\}", r"\1", s)

    def acc(m):
        a, ch = m.group(1), m.group(2) or m.group(3)
        if ch == "\\i":
            ch = "i"
        return unicodedata.normalize("NFC", ch + ACC.get(a, ""))
    s = re.sub(r"\\url\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\{?\\([\"'`^~=.])\s*(?:\{(\\?[A-Za-z])\}|(\\?[A-Za-z]))\}?", acc, s)
    s = re.sub(r"\{?\\([uvHckr])(?:\s*\{(\\?[A-Za-z])\}|\s+(\\?[A-Za-z])(?![A-Za-z]))\}?", acc, s)  # \v{c}, \v c -- not \url, \kappa, \rho
    for k, v in SPECIAL.items():
        s = s.replace(k, v)
    s = s.replace("{", "").replace("}", "")
    s = re.sub(r"\$([^$]*)\$", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def split_authors_bib(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    if not s:
        return []
    depth, cur, parts, i = 0, "", [], 0
    while i < len(s):
        c = s[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        if depth == 0 and s[i:i + 5].lower() == " and ":
            parts.append(cur)
            cur = ""
            i += 5
            continue
        cur += c
        i += 1
    parts.append(cur)
    out = []
    for p in parts:
        raw = p.strip()
        if re.fullmatch(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", raw) and " " in raw:  # {World Health Organization}: an institution, kept whole
            out.append("{%s}" % delatex(raw[1:-1]).strip())
            continue
        p = delatex(p).strip()
        if not p:
            continue
        if p.lower() == "others":
            out.append("others")
            continue
        out.append(norm_person(p))
    return out


def norm_person(p):
    """'Given Family' / 'Family, Given' / 'FAMILY G' / '张三' -> 'Family, Given' (CJK kept as is)."""
    p = re.sub(r"\s+", " ", p.strip().strip(",;.")).strip()
    if not p or CJK.search(p):
        return p.replace(" ", "")
    if "," in p:
        fam, giv = p.split(",", 1)
        return "%s, %s" % (fam.strip(), giv.strip()) if giv.strip() else fam.strip()
    toks = p.split(" ")
    if len(toks) == 1:
        return p
    # 'HE K M' / 'He KM' (GB/T, Vancouver): family first, then initials
    if all(re.fullmatch(r"[A-Z]{1,3}\.?", t) for t in toks[1:]) and not re.fullmatch(r"[A-Z]\.?", toks[0]):
        fam = toks[0].title() if toks[0].isupper() else toks[0]
        return "%s, %s" % (fam, " ".join(t.rstrip(".") for t in toks[1:]))
    # particles: van, von, de, der, di, la
    for i in range(1, len(toks)):
        if toks[i].lower() in ("van", "von", "de", "der", "di", "da", "la", "le", "du", "dos", "del"):
            return "%s, %s" % (" ".join(toks[i:]), " ".join(toks[:i]))
    return "%s, %s" % (toks[-1], " ".join(toks[:-1]))


def surname(a):
    a = (a or "").strip()
    if not a or a == "others":
        return ""
    if a.startswith("{") and a.endswith("}"):
        return a[1:-1].strip()  # institutional author
    if CJK.search(a):
        return a[0] if len(a) <= 3 else a[:2]  # 张三 -> 张; 欧阳修 -> 欧 (ambiguous, used only as a key)
    return a.split(",")[0].strip()


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def norm_doi(d):
    if not d:
        return ""
    d = d.strip()
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*|DOI[:：]?\s*)", "", d, flags=re.I)
    d = d.strip().rstrip(".,;")
    return d if d.startswith("10.") else ""


def norm_arxiv(s):
    if not s:
        return ""
    m = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", s) or re.search(r"([a-z\-]+(?:\.[A-Z]{2})?/\d{7})", s)
    return m.group(1) if m else ""


def norm_pages(p):
    if not p:
        return ""
    p = str(p).strip().replace("--", "-").replace("–", "-").replace("—", "-").replace("~", "-")
    return re.sub(r"\s*-\s*", "-", p)


def norm_issue(i):
    i = str(i or "").strip()
    return re.sub(r"^0+(\d)", r"\1", i)


def year_of(s):
    m = re.search(r"(1[5-9]\d\d|20\d\d)([a-z])?", str(s or ""))
    return m.group(1) if m else ""


# ---------------------------------------------------------------- BibTeX
def parse_bib(text, src):
    out = []
    i, n = 0, len(text)
    strings = {}
    while True:
        m = re.compile(r"@\s*([A-Za-z]+)\s*([{(])").search(text, i)
        if not m:
            break
        typ = m.group(1).lower()
        open_c = m.group(2)
        close_c = "}" if open_c == "{" else ")"
        j = m.end()
        depth = 1
        k = j
        inq = False
        while k < n and depth:
            c = text[k]
            if c == "\\":
                k += 2
                continue
            if c == '"' and open_c == "{" and depth == 1:
                inq = not inq
            elif not inq and c == open_c:
                depth += 1
            elif not inq and c == close_c:
                depth -= 1
            elif not inq and c == "{" and open_c == "(":
                depth += 0
            k += 1
        body = text[j:k - 1]
        line = text.count("\n", 0, m.start()) + 1
        i = k
        if typ in ("comment", "preamble"):
            continue
        if typ == "string":
            mm = re.match(r"\s*(\w+)\s*=\s*[{\"](.*)[}\"]\s*$", body, re.S)
            if mm:
                strings[mm.group(1).lower()] = mm.group(2)
            continue
        km = re.match(r"\s*([^,\s]+)\s*,", body)
        key = km.group(1) if km else ""
        rest = body[km.end():] if km else body
        fields = {}
        p = 0
        while p < len(rest):
            fm = re.compile(r"\s*([A-Za-z][\w\-:.]*)\s*=\s*").match(rest, p)
            if not fm:
                nx = rest.find(",", p)
                if nx < 0:
                    break
                p = nx + 1
                continue
            name = fm.group(1).lower()
            q = fm.end()
            val, q = _bib_value(rest, q, strings)
            fields[name] = val
            nx = rest.find(",", q)
            p = (nx + 1) if nx >= 0 else len(rest)
        rec = {"key": key, "fmt": "bib", "src": "%s:%d" % (src, line), "raw": text[m.start():k].strip()}
        g = lambda *ks: next((delatex(fields[x]) for x in ks if fields.get(x)), "")  # noqa: E731
        rec["title"] = g("title")
        alt = g("title_en", "entitle", "englishtitle", "translatedtitle", "title-en", "origtitle", "titleaddon")
        if alt:
            rec["title_alt"] = alt
        rec["authors"] = split_authors_bib(fields.get("author", "")) or split_authors_bib(fields.get("editor", ""))
        if fields.get("editor") and fields.get("author"):
            rec["editors"] = split_authors_bib(fields["editor"])
        rec["year"] = year_of(g("year", "date"))
        rec["container"] = g("journal", "journaltitle", "booktitle", "school", "institution", "howpublished")
        if typ in ("phdthesis", "mastersthesis"):
            rec["thesis_kind"] = "phd" if typ == "phdthesis" else "master"
        rec["volume"] = g("volume")
        rec["issue"] = g("number", "issue")
        rec["pages"] = norm_pages(g("pages", "eid", "articleno"))
        rec["doi"] = norm_doi(g("doi"))
        eprint = g("eprint", "arxivid", "arxiv")
        if eprint and (g("archiveprefix", "eprinttype").lower() in ("arxiv", "") or re.match(r"\d{4}\.\d{4,5}", eprint)):
            rec["arxiv"] = norm_arxiv(eprint)
        rec["url"] = g("url")
        if not rec.get("arxiv") and re.search(r"arxiv\.org/abs/", rec["url"] or ""):
            rec["arxiv"] = norm_arxiv(rec["url"])
        if not rec.get("doi") and re.search(r"doi\.org/", rec["url"] or ""):
            rec["doi"] = norm_doi(rec["url"])
        rec["publisher"] = g("publisher", "organization")
        rec["place"] = g("address", "location")
        rec["edition"] = g("edition")
        rec["isbn"] = g("isbn")
        rec["issn"] = g("issn")
        rec["pmid"] = g("pmid")
        rec["abstract"] = g("abstract")
        rec["keywords"] = g("keywords")
        rec["note"] = g("note", "annote")
        rec["urldate"] = g("urldate")
        rec["lang"] = g("language", "langid") or ""
        rec["type"] = norm_type(typ, rec)
        if not rec["lang"] or rec["lang"].lower() not in ("zh", "en"):
            rec["lang"] = "zh" if re.match(r"(zh|chinese|中文)", rec["lang"] or "", re.I) else lang_of(rec)
        rec["bibtype"] = typ
        out.append(clean(rec))
    return out


def _bib_value(s, q, strings):
    parts = []
    while q < len(s):
        while q < len(s) and s[q].isspace():
            q += 1
        if q >= len(s):
            break
        c = s[q]
        if c == "{":
            d, k = 1, q + 1
            while k < len(s) and d:
                if s[k] == "\\":
                    k += 2
                    continue
                d += 1 if s[k] == "{" else -1 if s[k] == "}" else 0
                k += 1
            parts.append(s[q + 1:k - 1])
            q = k
        elif c == '"':
            k, d = q + 1, 0
            while k < len(s):
                if s[k] == "\\":
                    k += 2
                    continue
                if s[k] == "{":
                    d += 1
                elif s[k] == "}":
                    d -= 1
                elif s[k] == '"' and d == 0:
                    break
                k += 1
            parts.append(s[q + 1:k])
            q = k + 1
        else:
            m = re.compile(r"[\w\-.:/]+").match(s, q)
            if not m:
                break
            w = m.group(0)
            parts.append(strings.get(w.lower(), w))
            q = m.end()
        while q < len(s) and s[q].isspace():
            q += 1
        if q < len(s) and s[q] == "#":
            q += 1
            continue
        break
    return "".join(parts), q


# ---------------------------------------------------------------- RIS / EndNote / MEDLINE / NoteExpress / CNKI
RIS_MAP = {"TY": "type", "TI": "title", "T1": "title", "CT": "title", "BT": "booktitle", "TT": "title_alt", "ST": "short",
           "AU": "author", "A1": "author", "A2": "editor", "ED": "editor", "A3": "author3",
           "PY": "year", "Y1": "year", "DA": "date", "JO": "container", "JF": "container", "T2": "container", "JA": "abbr",
           "J2": "abbr", "SE": "container", "VL": "volume", "IS": "issue", "CP": "issue", "SP": "sp", "EP": "ep",
           "DO": "doi", "UR": "url", "L1": "url", "AB": "abstract", "N2": "abstract", "KW": "keywords", "SN": "isbn",
           "PB": "publisher", "CY": "place", "LA": "lang", "N1": "note", "M3": "note", "ID": "key", "ET": "edition",
           "AN": "accession", "C1": "note"}
ENW_MAP = {"%0": "type", "%T": "title", "%A": "author", "%E": "editor", "%D": "year", "%J": "container", "%B": "container",
           "%V": "volume", "%N": "issue", "%P": "pages", "%R": "doi", "%U": "url", "%X": "abstract", "%K": "keywords",
           "%@": "isbn", "%I": "publisher", "%C": "place", "%G": "lang", "%Z": "note", "%F": "key", "%9": "note",
           "%7": "edition", "%~": "note", "%Y": "editor", "%Q": "title_alt"}
NBIB_MAP = {"TI": "title", "FAU": "author", "DP": "year", "JT": "container", "VI": "volume", "IP": "issue",
            "PG": "pages", "AB": "abstract", "PMID": "pmid", "LA": "lang", "PT": "type", "TT": "title_alt"}
# NoteExpress {Field}: value / CNKI 'Title-题名: value' / RefWorks two-letter tags
NE_LABELS = [
    (r"reference type|文献类型|类型|srcdatabase|来源库|rt", "type"), (r"title-题名|^title$|题名|标题|t1", "title"),
    (r"英文题名|英文标题|translated title|title_en|英文篇名", "title_alt"),
    (r"author-作者|^author$|^authors?$|作者|责任者|a1|au", "author"), (r"secondary author|编者|主编|a2", "editor"),
    (r"source-刊名|journal|刊名|期刊|来源|出版物|secondary title|jf|jo|会议名称|meeting|学位授予单位|school", "container"),
    (r"year-年|^year$|年份|^年$|出版年|yr|pubtime|date|发表时间|出版日期", "year"), (r"volume|卷|vo", "volume"),
    (r"period-期|issue|number|^期$|期号|is", "issue"),
    (r"pagecount-页码|pages|页码|起止页|op|sp", "pages"), (r"doi", "doi"), (r"url|网址|链接|link", "url"),
    (r"summary-摘要|abstract|摘要|ab", "abstract"), (r"keyword-关键词|keywords|关键词|关键字|k1|kw", "keywords"),
    (r"publisher|出版者|出版社|pb", "publisher"), (r"place published|出版地|cy|pp", "place"),
    (r"isbn|issn|sn", "isbn"), (r"organ-单位|单位|机构|address|ad", "affiliation"), (r"language|语种|la", "lang"),
    (r"notes?|备注|no", "note"), (r"edition|版本|版次", "edition")]


def _rec_from_tags(items, fmt, src, line, raw):
    rec = {"fmt": fmt, "src": "%s:%d" % (src, line), "raw": raw}
    authors, editors, kws = [], [], []
    sp = ep = ""
    for tag, val in items:
        val = val.strip()
        if not val:
            continue
        if tag == "author":
            for a in re.split(r"\s*[;；]\s*|\s{2,}", val) if (";" in val or "；" in val) else [val]:
                if a.strip():
                    authors.append(norm_person(a))
        elif tag == "editor":
            editors.append(norm_person(val))
        elif tag == "keywords":
            kws += [k for k in re.split(r"\s*[;；,，]\s*", val) if k]
        elif tag == "sp":
            sp = val
        elif tag == "ep":
            ep = val
        elif tag == "date":
            rec.setdefault("year", year_of(val))
        elif tag == "year":
            rec["year"] = year_of(val)
        elif tag == "booktitle":
            rec.setdefault("container", val)
        elif tag in ("note", "abstract", "title_alt"):
            rec[tag] = (rec.get(tag, "") + " " + val).strip()
        else:
            rec.setdefault(tag, val)
    if sp:
        rec["pages"] = sp + ("-" + ep if ep and ep != sp else "")
    rec["pages"] = norm_pages(rec.get("pages"))
    rec["authors"] = authors or editors
    if editors and authors:
        rec["editors"] = editors
    if kws:
        rec["keywords"] = "; ".join(kws)
    rec["doi"] = norm_doi(rec.get("doi") or (rec.get("url") if "doi.org" in (rec.get("url") or "") else ""))
    for k in ("url", "note", "container"):
        if not rec.get("arxiv") and re.search(r"arxiv", rec.get(k) or "", re.I):
            rec["arxiv"] = norm_arxiv(rec.get(k))
    if rec.get("doi", "").lower().startswith("10.48550/arxiv."):
        rec["arxiv"] = norm_arxiv(rec["doi"])
    rec["type"] = norm_type(rec.get("type"), rec)
    if rec["type"] in ("book", "report") and rec.get("container") and not rec.get("publisher") and re.search(r"出版社|press|publisher|出版|verlag|books", rec["container"], re.I):
        rec["publisher"] = rec.pop("container")
    lg = (rec.get("lang") or "").lower()
    rec["lang"] = "zh" if re.match(r"(zh|chi|中文)", lg) else ("en" if re.match(r"(en|eng|英文)", lg) else lang_of(rec))
    return clean(rec)


def parse_tagged(text, src, fmt):
    """RIS ('TY  - ' ... 'ER  -'), EndNote ('%0 ...'), MEDLINE ('PMID- '), RefWorks ('RT ...')."""
    out = []
    lines = text.splitlines()
    cur, start, raw, last = [], 1, [], None
    tagmap = {"ris": RIS_MAP, "enw": ENW_MAP, "nbib": NBIB_MAP}[fmt]

    def flush():
        nonlocal cur, raw
        if cur:
            out.append(_rec_from_tags(cur, fmt, src, start, "\n".join(raw).strip()))
        cur, raw = [], []
    for ln, line in enumerate(lines, 1):
        s = line.rstrip("\r")
        if fmt == "ris":
            m = re.match(r"^([A-Z][A-Z0-9])\s{1,2}-\s?(.*)$", s)
            if m:
                tag, val = m.group(1), m.group(2)
                if tag == "TY":
                    flush()
                    start = ln
                if tag == "ER":
                    raw.append(s)
                    flush()
                    last = None
                    continue
                last = RIS_MAP.get(tag)
                if last:
                    cur.append((last, val))
            elif s.strip() and last and cur:
                cur[-1] = (cur[-1][0], cur[-1][1] + " " + s.strip())
        elif fmt == "enw":
            m = re.match(r"^(%[0-9A-Z@~!#$&()*+^>])\s+(.*)$", s)
            if m:
                if m.group(1) == "%0":
                    flush()
                    start = ln
                last = ENW_MAP.get(m.group(1))
                if last:
                    cur.append((last, m.group(2)))
            elif not s.strip():
                flush()
                last = None
            elif last and cur:
                cur[-1] = (cur[-1][0], cur[-1][1] + " " + s.strip())
        else:  # nbib
            m = re.match(r"^([A-Z]{2,4})\s*-\s(.*)$", s)
            if m:
                if m.group(1) == "PMID":
                    flush()
                    start = ln
                last = NBIB_MAP.get(m.group(1))
                if m.group(1) == "LID" and "[doi]" in m.group(2):
                    cur.append(("doi", m.group(2).replace("[doi]", "")))
                    last = None
                elif m.group(1) == "AID" and "[doi]" in m.group(2):
                    cur.append(("doi", m.group(2).replace("[doi]", "")))
                    last = None
                elif last:
                    cur.append((last, m.group(2)))
            elif s.startswith("      ") and last and cur:
                cur[-1] = (cur[-1][0], cur[-1][1] + " " + s.strip())
        if s.strip():
            raw.append(s)
    flush()
    return out


def _ne_label(lbl):
    l0 = lbl.strip().strip("{}").strip().lower()
    if re.match(r"(secondary|tertiary|subsidiary|translated|series)\s+(author|editor)", l0):
        return None  # 'Secondary Author' (editor / series editor) is not the author
    for rx, tag in NE_LABELS:
        if re.search(r"^(%s)$" % rx, l0):
            return tag
    for rx, tag in NE_LABELS:  # substring match only with the longer alternatives ('is', 'rt', 'au' would hit 'publisher', 'start', 'author')
        longs = [x for x in rx.split("|") if len(re.sub(r"[\\^$()?*+.]", "", x)) > 2]
        if len(l0) > 2 and longs and re.search("|".join(longs), l0):
            return tag
    return None


def parse_labeled(text, src):
    """NoteExpress '{Title}: x', CNKI 'Title-题名: x', RefWorks 'T1 x', generic 'Label: value' blocks."""
    out = []
    blocks = re.split(r"\n\s*\n+", text.replace("\r", ""))
    pos = 0
    for b in blocks:
        line0 = text.count("\n", 0, text.find(b, pos)) + 1 if b else 1
        pos = max(pos, text.find(b, pos))
        items = []
        last = None
        for s in b.split("\n"):
            m = re.match(r"^\s*\{?([^{}:：\n]{1,40}?)\}?\s*[:：]\s*(.*)$", s) or re.match(r"^([A-Z][A-Z0-9])\s+(.+)$", s)
            if m:
                tag = _ne_label(m.group(1))
                last = tag
                if tag:
                    items.append((tag, m.group(2)))
            elif s.strip() and last and items:
                items[-1] = (items[-1][0], items[-1][1] + " " + s.strip())
        if sum(1 for t, _ in items if t in ("title", "author", "year", "container")) >= 2:
            fixed = []
            for t, v in items:
                if t == "author" and re.search(r"[;；]", v) is None and re.search(r"[,，]", v) and CJK.search(v):
                    v = re.sub(r"[,，]", ";", v)
                fixed.append((t, v))
            out.append(_rec_from_tags(fixed, "cnki", src, line0, b.strip()))
    return out


# ---------------------------------------------------------------- CSL-JSON / generic JSON
def _person_json(p):
    if isinstance(p, str):
        return norm_person(p)
    if isinstance(p, dict):
        if p.get("literal"):
            return norm_person(p["literal"])
        fam = p.get("family") or p.get("last") or p.get("lastName") or p.get("surname") or ""
        giv = p.get("given") or p.get("first") or p.get("firstName") or p.get("forename") or ""
        if CJK.search(fam + giv):
            return fam + giv
        name = p.get("name") or p.get("full_name") or p.get("fullName")
        if not fam and name:
            return norm_person(name)
        return "%s, %s" % (fam, giv) if giv else fam
    return ""


def _jget(d, *ks):
    for k in ks:
        for kk in d:
            if kk.lower().replace("_", "-") == k:
                v = d[kk]
                if v not in (None, "", [], {}):
                    return v
    return None


def rec_from_json(d, src, idx):
    if not isinstance(d, dict):
        return None
    title = _jget(d, "title", "题名", "标题", "name")
    if isinstance(title, list):
        title = title[0] if title else ""
    if not title or not isinstance(title, str):
        return None
    rec = {"fmt": "csl", "src": "%s#%d" % (src, idx), "raw": json.dumps(d, ensure_ascii=False)[:3000]}
    rec["key"] = str(_jget(d, "id", "key", "citekey", "citation-key", "citationkey", "ref-id", "label") or "")
    rec["title"] = re.sub(r"\s+", " ", title).strip()
    alt = _jget(d, "title-en", "original-title", "translated-title", "title-alt", "英文题名", "en-title", "alt-title")
    if isinstance(alt, str):
        rec["title_alt"] = alt
    au = _jget(d, "author", "authors", "作者", "creators")
    if isinstance(au, str):
        au = [a for a in re.split(r"\s*;\s*|\s+and\s+|\s*；\s*|\s*，\s*", au) if a] if (";" in au or " and " in au or "；" in au or CJK.search(au)) else [au]
    rec["authors"] = [x for x in (_person_json(p) for p in (au or [])) if x]
    iss = _jget(d, "issued", "date", "published", "year", "publication-year", "年", "pubdate", "published-print")
    if isinstance(iss, dict):
        dp = iss.get("date-parts") or iss.get("raw") or iss.get("literal") or ""
        iss = dp[0][0] if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0] else dp
    rec["year"] = year_of(iss)
    cont = _jget(d, "container-title", "journal", "journal-title", "booktitle", "venue", "source", "刊名", "publication")
    if isinstance(cont, list):
        cont = cont[0] if cont else ""
    if isinstance(cont, dict):
        cont = cont.get("name") or cont.get("title") or ""
    rec["container"] = str(cont or "")
    for k, ks in (("volume", ("volume", "卷")), ("issue", ("issue", "number", "期")), ("pages", ("page", "pages", "页码")),
                  ("doi", ("doi",)), ("url", ("url", "link")), ("publisher", ("publisher", "出版社")),
                  ("place", ("publisher-place", "place")), ("abstract", ("abstract", "摘要")), ("isbn", ("isbn", "issn")),
                  ("pmid", ("pmid",)), ("note", ("note",)), ("lang", ("language", "lang")), ("edition", ("edition",))):
        v = _jget(d, *ks)
        if isinstance(v, list):
            v = v[0] if v else ""
        if v not in (None, ""):
            rec[k] = str(v)
    kw = _jget(d, "keyword", "keywords", "关键词")
    if kw:
        rec["keywords"] = "; ".join(kw) if isinstance(kw, list) else str(kw)
    arx = _jget(d, "arxiv", "arxiv-id", "eprint")
    rec["arxiv"] = norm_arxiv(str(arx)) if arx else ""
    rec["doi"] = norm_doi(rec.get("doi"))
    if rec["doi"].lower().startswith("10.48550/arxiv."):
        rec["arxiv"] = norm_arxiv(rec["doi"])
    if not rec.get("arxiv") and "arxiv" in (rec.get("url") or "").lower():
        rec["arxiv"] = norm_arxiv(rec["url"])
    rec["pages"] = norm_pages(rec.get("pages"))
    rec["type"] = norm_type(str(_jget(d, "type", "entrytype", "item-type", "文献类型") or ""), rec)
    lg = (rec.get("lang") or "").lower()
    rec["lang"] = "zh" if lg.startswith("zh") else ("en" if lg.startswith("en") else lang_of(rec))
    return clean(rec)


def parse_json(text, src):
    try:
        d = json.loads(text)
    except Exception:
        out = []
        for i, line in enumerate(text.splitlines()):
            try:
                r = rec_from_json(json.loads(line), src, i)
                if r:
                    out.append(r)
            except Exception:
                pass
        return out
    found = []

    def walk(o, depth=0):
        if depth > 6:
            return
        if isinstance(o, list):
            recs = [rec_from_json(x, src, i) for i, x in enumerate(o)]
            ok = [r for r in recs if r]
            if ok and len(ok) >= max(1, len(o) // 2):
                found.extend(ok)
                return
            for x in o:
                walk(x, depth + 1)
        elif isinstance(o, dict):
            r = rec_from_json(o, src, 0) if depth > 0 else None
            if r and (r.get("authors") or r.get("year") or r.get("doi")):
                found.append(r)
                return
            vals = list(o.values())
            if vals and all(isinstance(v, dict) for v in vals) and len(vals) > 1:
                recs = []
                for k, v in o.items():
                    r = rec_from_json(v, src, len(recs))
                    if r:
                        r["key"] = r.get("key") or str(k)
                        recs.append(r)
                if recs:
                    found.extend(recs)
                    return
            for v in vals:
                walk(v, depth + 1)
    walk(d)
    return found


# ---------------------------------------------------------------- formatted reference text
REF_ITEM = re.compile(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})[.)、]\s|［(\d{1,4})］)\s*(.+)$")
TYPE_CODE = re.compile(r"\[(J|C|M|D|R|P|S|N|G|Z|A|EB|DB|CP|DS|J/OL|C/OL|M/OL|EB/OL|DB/OL|Z/OL|OL|CP/OL)\]", re.I)
CODE_TYPE = {"J": "article", "C": "conference", "M": "book", "D": "thesis", "R": "report", "P": "patent", "S": "standard",
             "N": "newspaper", "G": "book", "A": "chapter", "Z": "misc", "EB": "web", "DB": "dataset", "CP": "software",
             "DS": "dataset", "OL": "web"}


NATURE_REF = re.compile(r"^(?P<au>(?:[A-Z][\w'’\-]+(?: [A-Z][\w'’\-]+)*,\s(?:[A-Z][a-z]?\.\s?-?)+,?\s?(?:&\s|and\s)?)+(?:et al\.\s)?)"
                        r"(?P<title>[^.]+(?:\.[^.\s][^.]*)*?)\.\s(?P<cont>[A-Z][^0-9()]*?)\s(?P<vol>\d+),\s*(?P<pages>[\w\-–]+)\s*\((?P<year>\d{4})\)\.?$")
_GB_AUTHOR = re.compile(r"^\s*(?:[A-Z][A-Za-z'’\-]+(?:\s+[A-Z][A-Za-z'’\-]+)?(?:\s+[A-Z](?:\.|\b)(?:\s*-?[A-Z]\.?)*)?|[\u3400-\u9fff·]{2,6}|et al\.?|等)\s*$")


def _gb_head_split(head):
    """'Ioffe S., Szegedy C. Batch normalization' -> ('Ioffe S., Szegedy C', 'Batch normalization'): the split is the first
    full stop after which the text before it is a list of author names (initials end with a full stop too)."""
    for m in re.finditer(r"[.．。]\s+", head):
        au, rest = head[:m.start()], head[m.end():]
        if not rest or rest.startswith((",", "，")):
            continue
        names = [x for x in re.split(r"\s*[,，、]\s*", au) if x.strip()]
        if names and all(_GB_AUTHOR.match(x + ("." if re.search(r"\b[A-Z]$", x) else "")) or _GB_AUTHOR.match(x) for x in names):
            nxt = re.match(r"([A-Z])\.?(?:\s|$)", rest)
            if nxt and len(rest.split()[0].strip(".")) == 1:
                continue  # 'Szegedy C. D. Title' -> the next token is still an initial
            return re.match(r"^(.*)$", au), rest
    return None


def parse_reftext_entry(t):
    """Best-effort parse of one formatted reference string (GB/T 7714, APA, IEEE, Vancouver)."""
    t = re.sub(r"\s+", " ", t).strip()
    rec = {"raw": t, "fmt": "reftext"}
    m = re.search(r"(?:doi[:：]?\s*|https?://(?:dx\.)?doi\.org/)(10\.\d{4,9}/[^\s,;]+)", t, re.I) or re.search(r"\b(10\.\d{4,9}/[^\s,;]+)", t)
    if m:
        rec["doi"] = norm_doi(m.group(1))
    m = re.search(r"arXiv[:\s]*(\d{4}\.\d{4,5})", t, re.I) or re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})", t, re.I)
    if m:
        rec["arxiv"] = m.group(1)
    m = re.search(r"https?://\S+", t)
    if m:
        rec["url"] = m.group(0).rstrip(".,;")
    # the identifiers are taken; parse the rest without them (a DOI's digits are not pages: 'DOI:10.1038/...' -> pages '10')
    t = re.sub(r"\s*(?:\[?(?:doi|DOI)[:：]?\s*\]?\s*10\.\d{4,9}/\S+|https?://\S+|arXiv[:\s]*\d{4}\.\d{4,5}(?:v\d+)?(?:\s*\[[^\]]*\])?)", "", t).strip()
    t = re.sub(r"[\s.,;，；]+$", ".", t) if t else t
    nm = NATURE_REF.match(t)
    if nm and not TYPE_CODE.search(t):  # Nature / Science: 'LeCun, Y., Bengio, Y. & Hinton, G. Deep learning. Nature 521, 436–444 (2015).'
        rec["type"] = "article"
        rec["authors"] = _split_apa_authors(nm.group("au").strip().rstrip(","))
        rec["title"] = nm.group("title").strip()
        rec["container"] = nm.group("cont").strip().rstrip(".,")
        rec["volume"], rec["pages"], rec["year"] = nm.group("vol"), norm_pages(nm.group("pages")), nm.group("year")
        rec["type"] = norm_type(rec["type"], rec)
        return rec
    tc = TYPE_CODE.search(t)
    if tc:  # GB/T 7714: AUTHORS. Title[J]. Journal, 2016, 12(3): 45-67.
        code = tc.group(1).upper().split("/")[0]
        rec["type"] = CODE_TYPE.get(code, "misc")
        head = t[:tc.start()]
        tail = t[tc.end():].lstrip(". //")
        ay = re.match(r"^(.*?)[.．。]\s*((?:1[5-9]|20)\d\d)([a-z])?[.．。]\s*(.+)$", head)  # author-year: 'A, B. 2016a. Title'
        pm = _gb_head_split(head)
        if ay:
            rec["authors"] = _split_gb_authors(ay.group(1))
            rec["year"] = ay.group(2)
            if ay.group(3):
                rec["year_suffix_in"] = ay.group(3)
            rec["title"] = ay.group(4).strip()
        elif pm:
            rec["authors"] = _split_gb_authors(pm[0].group(1))
            rec["title"] = pm[1].strip().rstrip(".")
        elif re.match(r"^(.*?)[.．。]\s*(.+)$", head):
            m2 = re.match(r"^(.*?)[.．。]\s*(.+)$", head)
            rec["authors"] = _split_gb_authors(m2.group(1))
            rec["title"] = m2.group(2).strip()
        else:
            rec["title"] = head.strip()
        conf = re.match(r"^(.*?)[.,，]\s*((?:1[5-9]|20)\d\d)[a-z]?\s*[:：]\s*([\d\-–—]+)\s*\.?\s*$", tail)
        cm = re.match(r"^([^,，]+)[,，]\s*(.*)$", tail)
        if conf and rec["type"] in ("conference", "chapter", "book", "report", "thesis", "misc"):
            rec["container"] = conf.group(1).strip().strip(".")
            rec["year"] = rec.get("year") or conf.group(2)
            rec["pages"] = norm_pages(conf.group(3))
            rest = ""
            cm = None
        if cm:
            rec["container"] = cm.group(1).strip().strip(".")
            rest = cm.group(2)
        else:
            rest = tail
        if not rec.get("year"):
            ym = re.search(r"(?<![\d:：\-–])((?:1[5-9]|20)\d\d)(?![\d\-–])", rest) or re.search(r"(?<![\d:：\-–])((?:1[5-9]|20)\d\d)(?![\d\-–])", tail)
            rec["year"] = ym.group(1) if ym else ""
        vm = re.search(r"(?:(?:1[5-9]|20)\d\d[a-z]?\s*[,，]\s*)?(\d+)?\s*(?:[(（]([^)）]+)[)）])?\s*[:：]\s*([\d\-–—A-Za-z]+)", rest)
        if vm and rest:
            rec["volume"] = vm.group(1) or ""
            rec["issue"] = vm.group(2) or ""
            rec["pages"] = norm_pages(vm.group(3))
            if rec["volume"] and re.fullmatch(r"(1[5-9]|20)\d\d", rec["volume"]) and rec["volume"] == rec.get("year"):
                rec["volume"] = ""
        if rec["type"] == "book":
            bm = re.match(r"^\s*(?:([^:：]+)[:：]\s*)?([^,，]+)[,，]\s*(\d{4})", tail)
            if bm:
                rec["place"] = (bm.group(1) or "").strip()
                rec["publisher"] = bm.group(2).strip()
                rec["container"] = ""
    else:
        m = re.match(r"^(.+?)\s*\((\d{4}[a-z]?|n\.d\.)\)\.?\s*(.+)$", t)
        if m:  # APA
            rec["authors"] = _split_apa_authors(m.group(1))
            rec["year"] = year_of(m.group(2))
            rest = m.group(3)
            tm = re.match(r"^(.+?[.?!])\s+(.+)$", rest)
            if tm:
                rec["title"] = tm.group(1).rstrip(".")
                rest2 = tm.group(2)
                pj = re.match(r"^([^,]+),\s*(\d+\s*[-–—]\s*\d+)\s*\.?", rest2)
                jm = re.match(r"^([^,]+),\s*(\d+)?\s*(?:\(([^)]+)\))?,?\s*([\d\-–—A-Za-z]+)?", rest2)
                if pj:
                    rec["container"] = pj.group(1).strip()
                    rec["pages"] = norm_pages(pj.group(2))
                elif jm:
                    rec["container"] = jm.group(1).strip()
                    rec["volume"] = jm.group(2) or ""
                    rec["issue"] = jm.group(3) or ""
                    rec["pages"] = norm_pages(jm.group(4) or "")
            else:
                rec["title"] = rest
        else:
            m = re.match(r'^(.+?),\s*[“"](.+?)[,，]?[”"]\s*,?\s*(?:in\s+)?(.*)$', t)
            if m:  # IEEE
                rec["authors"] = _split_ieee_authors(m.group(1))
                rec["title"] = m.group(2).strip().rstrip(",")
                rest = m.group(3)
                rec["container"] = re.split(r",\s*(?:vol\.|no\.|pp\.|\d{4})", rest)[0].strip()
                vm = re.search(r"vol\.\s*(\w+)", rest)
                im = re.search(r"no\.\s*(\w+)", rest)
                pm = re.search(r"pp?\.\s*([\d\-–—]+)", rest)
                rec["volume"] = vm.group(1) if vm else ""
                rec["issue"] = im.group(1) if im else ""
                rec["pages"] = norm_pages(pm.group(1)) if pm else ""
                rec["year"] = year_of(rest)
            else:  # Vancouver / unknown: 'Authors. Title. Journal. 2016;12(3):45-67.'
                parts = [p.strip() for p in re.split(r"(?<=[^A-Z\s])\.\s+", t) if p.strip()]
                if len(parts) >= 3:
                    rec["authors"] = _split_gb_authors(parts[0])
                    rec["title"] = parts[1]
                    rec["container"] = parts[2].split(".")[0]
                else:
                    rec["title"] = parts[0] if parts else t
                vm = re.search(r"(\d{4})\s*;\s*(\d+)?\s*(?:\(([^)]+)\))?\s*:\s*([\d\-–—]+)", t)
                if vm:
                    rec["year"], rec["volume"], rec["issue"], rec["pages"] = vm.group(1), vm.group(2) or "", vm.group(3) or "", norm_pages(vm.group(4))
                else:
                    rec["year"] = year_of(t)
    rec.setdefault("type", "misc")
    rec["type"] = norm_type(rec["type"], rec) if rec["type"] in ("misc", "article") else rec["type"]
    rec["lang"] = lang_of(rec)
    return clean(rec)


def _split_gb_authors(s):
    s = s.strip().rstrip(".")
    parts = [p.strip() for p in re.split(r"\s*[,，;；]\s*", s) if p.strip()]
    out = []
    for p in parts:
        if p in ("等", "et al", "et al.", "others"):
            out.append("others")
        else:
            out.append(norm_person(p))
    return out


def _split_apa_authors(s):
    s = s.replace("&", ",").replace(" and ", ", ")
    toks = [x.strip() for x in s.split(",") if x.strip()]
    out = []
    i = 0
    while i < len(toks):
        if i + 1 < len(toks) and re.fullmatch(r"([A-Z]\.\s?-?)+[A-Z]?\.?", toks[i + 1]):
            out.append("%s, %s" % (toks[i], toks[i + 1]))
            i += 2
        elif re.fullmatch(r"et\.?\s*al\.?|等|others|\.\.\.|…", toks[i], re.I):
            out.append("others")
            i += 1
        else:
            out.append(norm_person(toks[i]))
            i += 1
    return [a for a in out if a and a != "..."]


def _split_ieee_authors(s):
    s = s.replace(" and ", ", ").replace("et al.", "")
    return [norm_person(x) for x in s.split(",") if x.strip()]


def parse_reftext(text, src):
    out = []
    cur, n0, line0 = None, None, 0
    lines = text.replace("\r", "").split("\n")
    for ln, line in enumerate(lines, 1):
        m = REF_ITEM.match(line)
        if m:
            if cur:
                out.append((n0, line0, cur))
            n0 = int(m.group(1) or m.group(2) or m.group(3))
            cur, line0 = m.group(4), ln
        elif line.strip() and cur is not None and not re.match(r"^\s*#", line):
            cur += " " + line.strip()
        elif not line.strip() and cur:
            out.append((n0, line0, cur))
            cur = None
    if cur:
        out.append((n0, line0, cur))
    recs = []
    if not out:  # one reference per non-empty line (author-year lists)
        for ln, line in enumerate(lines, 1):
            if len(line.strip()) > 25 and year_of(line):
                out.append((None, ln, line.strip()))
    for n, ln, t in out:
        r = parse_reftext_entry(t)
        r["src"] = "%s:%d" % (src, ln)
        if n is not None:
            r["list_no"] = n
        recs.append(r)
    return recs


# ---------------------------------------------------------------- dispatch
def sniff(path, text):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".bib", ".bibtex") or re.search(r"^\s*@\s*(article|inproceedings|book|misc|phdthesis|techreport|online|incollection|conference)\s*[{(]", text, re.I | re.M):
        return "bib"
    if ext == ".ris" or re.search(r"^TY  - ", text, re.M):
        return "ris"
    if ext == ".enw" or re.search(r"^%0 ", text, re.M):
        return "enw"
    if ext in (".nbib", ".medline") or re.search(r"^PMID- ", text, re.M):
        return "nbib"
    if ext in (".json", ".jsonl", ".csljson"):
        return "json"
    if re.search(r"^\s*\{?(Reference Type|Title|Author|题名|作者|Title-题名|SrcDatabase-来源库)\}?\s*[:：]", text, re.M | re.I) or re.search(r"^RT\s+\w", text, re.M):
        return "labeled"
    return "reftext"


def parse_file(path, text=None, label=None):
    if text is None:
        with open(path, "rb") as fh:
            raw = fh.read()
        for enc in ("utf-8-sig", "gb18030", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except Exception:
                continue
    src = label or os.path.basename(path)
    kind = sniff(path, text)
    if kind == "bib":
        return kind, parse_bib(text, src)
    if kind in ("ris", "enw", "nbib"):
        return kind, parse_tagged(text, src, kind)
    if kind == "json":
        return kind, parse_json(text, src)
    if kind == "labeled":
        recs = parse_labeled(text, src)
        if recs:
            return "cnki", recs
    return "reftext", parse_reftext(text, src)


def clean(rec):
    if rec.get("issue"):
        rec["issue"] = norm_issue(rec["issue"])
    if rec.get("doi", "").lower().startswith("10.48550/arxiv."):
        rec["arxiv"] = rec.get("arxiv") or norm_arxiv(rec["doi"])
    out = {}
    for k, v in rec.items():
        if isinstance(v, str):
            v = re.sub(r"\s+", " ", v).strip()
        if v not in (None, "", []):
            out[k] = v
    out.setdefault("authors", [])
    return out


# ---------------------------------------------------------------- writers
CMB = {"\u0308": '"', "\u0301": "'", "\u0300": "`", "\u0302": "^", "\u0303": "~", "\u0304": "=", "\u0307": ".",
       "\u0306": "u", "\u030c": "v", "\u030b": "H", "\u0327": "c", "\u0328": "k", "\u030a": "r"}
SPECIAL_OUT = {"ß": "{\\ss}", "ø": "{\\o}", "Ø": "{\\O}", "æ": "{\\ae}", "Æ": "{\\AE}", "ł": "{\\l}", "Ł": "{\\L}",
               "œ": "{\\oe}", "Œ": "{\\OE}", "ı": "{\\i}", "–": "--", "—": "---"}


def latex_ascii(s):
    """Accented Latin letters -> BibTeX-safe commands ({\\"u}); CJK and other scripts kept (needs xelatex/biber)."""
    out = []
    for ch in s or "":
        if ord(ch) < 128 or CJK.match(ch):
            out.append(ch)
            continue
        if ch in SPECIAL_OUT:
            out.append(SPECIAL_OUT[ch])
            continue
        d = unicodedata.normalize("NFD", ch)
        if len(d) == 2 and d[1] in CMB and ord(d[0]) < 128:
            out.append("{\\%s%s}" % (CMB[d[1]], d[0]) if CMB[d[1]].isalpha() is False else "{\\%s{%s}}" % (CMB[d[1]], d[0]))
        else:
            out.append(ch)
    return "".join(out)


def _bib_escape(s):
    return latex_ascii((s or "").replace("&", r"\&").replace("%", r"\%"))


def to_bibtex(recs):
    tmap = {"article": "article", "conference": "inproceedings", "proceedings": "proceedings", "book": "book",
            "chapter": "incollection", "thesis": "phdthesis", "report": "techreport", "preprint": "misc", "web": "online",
            "patent": "patent", "standard": "standard", "dataset": "misc", "software": "software", "misc": "misc",
            "newspaper": "article"}
    out = []
    for r in recs:
        t = tmap.get(r.get("type"), "misc")
        if t == "phdthesis" and r.get("thesis_kind") == "master":
            t = "mastersthesis"
        f = []

        def add(k, v):
            if v:
                f.append("  %s = {%s}" % (k, _bib_escape(v) if k not in ("url", "doi") else v))
        add("author", " and ".join(a for a in r.get("authors") or []))
        if r.get("editors"):
            add("editor", " and ".join(r["editors"]))
        add("title", r.get("title"))
        if r.get("title_alt"):
            add("titleaddon", r["title_alt"])
        ck = {"article": "journal", "inproceedings": "booktitle", "incollection": "booktitle", "phdthesis": "school",
              "mastersthesis": "school", "techreport": "institution"}.get(t, "howpublished" if r.get("container") else "journal")
        add(ck, r.get("container"))
        for k in ("year", "volume"):
            add(k, r.get(k))
        add("number", r.get("issue"))
        add("pages", (r.get("pages") or "").replace("-", "--"))
        add("publisher", r.get("publisher"))
        add("address", r.get("place"))
        add("edition", r.get("edition"))
        add("doi", r.get("doi"))
        if r.get("arxiv"):
            add("eprint", r["arxiv"])
            add("archiveprefix", "arXiv")
        add("url", r.get("url"))
        add("isbn", r.get("isbn"))
        add("language", "chinese" if r.get("lang") == "zh" else "english")
        add("note", r.get("note_out"))
        out.append("@%s{%s,\n%s\n}" % (t, r.get("key") or "ref", ",\n".join(f)))
    return "\n\n".join(out) + "\n"


def to_ris(recs):
    tmap = {"article": "JOUR", "conference": "CPAPER", "proceedings": "CONF", "book": "BOOK", "chapter": "CHAP",
            "thesis": "THES", "report": "RPRT", "preprint": "UNPB", "web": "ELEC", "patent": "PAT", "standard": "STAND",
            "dataset": "DATA", "software": "COMP", "misc": "GEN", "newspaper": "NEWS"}
    out = []
    for r in recs:
        L = ["TY  - " + tmap.get(r.get("type"), "GEN"), "ID  - " + (r.get("key") or "")]
        for a in r.get("authors") or []:
            if a != "others":
                L.append("AU  - " + (a[1:-1] if a.startswith("{") and a.endswith("}") else a))
        for k, tag in (("title", "TI"), ("title_alt", "TT"), ("container", "T2"), ("year", "PY"), ("volume", "VL"),
                       ("issue", "IS"), ("doi", "DO"), ("url", "UR"), ("publisher", "PB"), ("place", "CY"), ("isbn", "SN"),
                       ("abstract", "AB")):
            if r.get(k):
                L.append("%s  - %s" % (tag, r[k]))
        if r.get("pages"):
            sp, _, ep = r["pages"].partition("-")
            L.append("SP  - " + sp)
            if ep:
                L.append("EP  - " + ep)
        L.append("LA  - " + ("zh" if r.get("lang") == "zh" else "en"))
        L.append("ER  - ")
        out.append("\n".join(L))
    return "\n\n".join(out) + "\n"


def to_csl(recs):
    tmap = {"article": "article-journal", "conference": "paper-conference", "book": "book", "chapter": "chapter",
            "thesis": "thesis", "report": "report", "preprint": "article", "web": "webpage", "patent": "patent",
            "dataset": "dataset", "software": "software", "misc": "document", "standard": "standard",
            "proceedings": "book", "newspaper": "article-newspaper"}
    out = []
    for r in recs:
        d = {"id": r.get("key"), "type": tmap.get(r.get("type"), "document"), "title": r.get("title")}
        au = []
        for a in r.get("authors") or []:
            if a == "others":
                continue
            if a.startswith("{") and a.endswith("}"):
                au.append({"literal": a[1:-1]})
            elif "," in a:
                fam, giv = a.split(",", 1)
                au.append({"family": fam.strip(), "given": giv.strip()})
            else:
                au.append({"literal": a})
        d["author"] = au
        if r.get("year"):
            m = re.search(r"\d{4}", str(r["year"]))
            d["issued"] = {"date-parts": [[int(m.group(0))]]} if m else {"literal": str(r["year"])}
        for k, ck in (("container", "container-title"), ("volume", "volume"), ("issue", "issue"), ("pages", "page"),
                      ("doi", "DOI"), ("url", "URL"), ("publisher", "publisher"), ("place", "publisher-place"),
                      ("isbn", "ISBN"), ("title_alt", "original-title")):
            if r.get(k):
                d[ck] = r[k]
        if r.get("arxiv"):
            d["number"] = "arXiv:" + r["arxiv"]
        d["language"] = "zh-CN" if r.get("lang") == "zh" else "en"
        out.append(d)
    return out
