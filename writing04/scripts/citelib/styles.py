"""Reference-list and in-text formatters: GB/T 7714-2015 (numeric / author-year), APA 7, IEEE, Vancouver.

Each formatter returns (text, missing_fields) so the caller can report what the style needs but the record lacks.
Nothing is invented: a missing field is left out and reported.
"""
from __future__ import annotations

import re

from .bibio import CJK
B_CJK = CJK

STYLES = {
    "gbt7714-numeric": "GB/T 7714-2015 顺序编码制", "gbt7714-authoryear": "GB/T 7714-2015 著者-出版年制",
    "apa7": "APA 7th", "ieee": "IEEE", "vancouver": "Vancouver (ICMJE)",
}
NUMERIC = {"gbt7714-numeric", "ieee", "vancouver"}
GB_CODE = {"article": "J", "conference": "C", "proceedings": "C", "book": "M", "chapter": "M", "thesis": "D", "report": "R",
           "patent": "P", "standard": "S", "newspaper": "N", "web": "EB/OL", "dataset": "DS", "software": "CP",
           "preprint": "J/OL", "misc": "Z"}
REQUIRED = {"article": ["authors", "title", "container", "year", "volume", "pages"],
            "conference": ["authors", "title", "container", "year", "pages"],
            "book": ["authors", "title", "publisher", "year"], "chapter": ["authors", "title", "container", "publisher", "year"],
            "thesis": ["authors", "title", "container", "year"], "report": ["authors", "title", "year"],
            "preprint": ["authors", "title", "year"], "web": ["title", "url"], "misc": ["title"], "patent": ["title", "year"],
            "standard": ["title", "year"], "dataset": ["title", "year"], "software": ["title"], "proceedings": ["title", "year"],
            "newspaper": ["title", "container", "year"]}


STYLE_RX = [("gbt7714-authoryear", r"(gb\s*/?\s*t\s*7714[^。.;；\n]{0,20})?(著者.?出版年|author.?year|作者.?年)"),
            ("gbt7714-numeric", r"(gb\s*/?\s*t\s*7714[^。.;；\n]{0,20})?(顺序编码|numeric|numbered)|gb\s*/?\s*t\s*7714|国标|gb7714"),
            ("apa7", r"\bapa\b"), ("ieee", r"\bieee\b"), ("vancouver", r"vancouver|icmje|nlm")]
TARGET_VERB = r"(改为|改成|转为|转换为|转换成|换成|统一为|统一成|采用|按照?|使用|符合|遵循|convert(?:ed|ing)?\s+(?:\w+\s+){0,4}?(?:to|into)|reformat(?:ted)?\s+(?:\w+\s+){0,3}?(?:to|in|as)|change(?:d)?\s+(?:\w+\s+){0,3}?to|switch(?:ed)?\s+to|follow(?:ing)?|use|in)\s*(?:the\s+)?"


STRONG_VERB = r"(改为|改成|转为|转换为|转换成|换成|统一为|统一成|convert(?:ed|ing)?\s+(?:[\w/\-]+\s+){0,8}?(?:to|into)|reformat(?:ted)?\s+(?:\w+\s+){0,3}?(?:to|in|as)|change(?:d)?\s+(?:\w+\s+){0,3}?to|switch(?:ed)?\s+to)\s*(?:the\s+)?"


def guess_style(text):
    """Target style: a style named right after a conversion verb ('改为', 'convert ... to') wins over one after a weak verb
    ('采用', 'use', 'in' -- often the CURRENT style: '目前采用顺序编码制，请改为著者-出版年制'); among equals the last mention wins."""
    t = (text or "").lower()
    for verbs in (STRONG_VERB, TARGET_VERB):
        best = None
        for name, rx in STYLE_RX:
            for m in re.finditer(verbs + "(?:" + rx + ")", t):
                if best is None or m.start() > best[0]:
                    best = (m.start(), name)
        if best:
            return best[1]
    return _first_style(t)


def _first_style(t):
    if re.search(r"gb\s*/?\s*t\s*7714|国标|gb7714", t):
        if re.search(r"著者.?出版年|author.?year|作者.?年", t):
            return "gbt7714-authoryear"
        return "gbt7714-numeric"
    if re.search(r"\bapa\b", t):
        return "apa7"
    if re.search(r"\bieee\b", t):
        return "ieee"
    if re.search(r"vancouver|icmje|nlm", t):
        return "vancouver"
    if re.search(r"顺序编码|numeric|numbered", t):
        return "gbt7714-numeric"
    if re.search(r"著者.?出版年|author.?year|harvard", t):
        return "gbt7714-authoryear"
    return None


def missing(r):
    need = REQUIRED.get(r.get("type") or "misc", ["title"])
    miss = []
    for k in need:
        v = r.get(k)
        if not v or (k == "authors" and not [a for a in v if a != "others"]):
            miss.append(k)
    return miss


def _initials(given, dots=False, space=""):
    if dots and "-" in given and not re.search(r"\s", given.strip()):  # APA/IEEE: Ming-Wei -> M.-W.
        return "-".join(_initials(p, dots=True) for p in given.split("-") if p)
    parts = re.split(r"[\s\-]+", given.strip())
    out = []
    for p in parts:
        p = p.strip(".")
        if not p:
            continue
        if re.fullmatch(r"[A-Z]{2,3}", p):  # already initials 'KM'
            out.extend(list(p))
        else:
            out.append(p[0].upper())
    return (("." + space).join(out) + ".") if dots and out else "".join(out) if not space else space.join(out)


def _split(a):
    if "," in a:
        f, g = a.split(",", 1)
        return f.strip(), g.strip()
    return a.strip(), ""


def gb_name(a):
    if a.startswith("{") and a.endswith("}"):
        return a[1:-1]  # institutional author, as written
    if a == "others" or CJK.search(a):
        return a
    f, g = _split(a)
    ini = " ".join(_initials(g)) if g else ""
    return ("%s %s" % (f.upper(), ini)).strip()


def gb_authors(r):
    au = [a for a in r.get("authors") or []]
    zh = r.get("lang") == "zh"
    etal = "等" if zh else "et al"
    if "others" in au:
        au = [a for a in au if a != "others"]
        if len(au) > 3:
            au = au[:3]
        return ", ".join(gb_name(a) for a in au) + ", " + etal if au else ""
    if len(au) > 3:
        return ", ".join(gb_name(a) for a in au[:3]) + ", " + etal
    return ", ".join(gb_name(a) for a in au)


def _pages(p, dash="-"):
    return (p or "").replace("-", dash)


def fmt_gb(r, authoryear=False):
    code = GB_CODE.get(r.get("type") or "misc", "Z")
    au = gb_authors(r)
    title = (r.get("title") or "").rstrip(".")
    cont = r.get("container") or ""
    y = (r.get("year") or "") + ((r.get("year_suffix") or "") if authoryear else "")
    vol, iss, pg = r.get("volume") or "", r.get("issue") or "", r.get("pages") or ""
    t = r.get("type")
    if authoryear:
        head = "%s. %s. %s[%s]" % (au or "佚名" if r.get("lang") == "zh" else au or "Anon", y, title, code)
        y_in_tail = False
    else:
        head = ("%s. %s[%s]" % (au, title, code)) if au else "%s[%s]" % (title, code)
        y_in_tail = True
    if t in ("article", "newspaper"):
        tail = cont
        if y_in_tail and y:
            tail += ", %s" % y
        if vol:
            tail += ", %s" % vol
        if iss:
            tail += "(%s)" % iss
        if pg:
            tail += ": %s" % pg
    elif t in ("conference", "chapter"):
        tail = "//%s" % cont if cont else ""
        pub = ", ".join(x for x in (r.get("place"), r.get("publisher")) if x)
        if r.get("publisher"):
            tail += ". %s%s" % ((r.get("place") + ": ") if r.get("place") else "", r["publisher"])
        if y_in_tail and y:
            tail += ", %s" % y if pub else (". %s" % y if tail else y)
        if pg:
            tail += ": %s" % pg
        s = "%s%s" % (head, tail)
        if r.get("doi"):
            s += ". DOI:%s" % r["doi"]
        s = re.sub(r"\.\s*\.", ".", s).strip()
        return (s if s.endswith(".") else s + "."), missing(r)
    elif t in ("book", "report", "standard", "proceedings"):
        tail = ""
        if r.get("edition"):
            tail += "%s. " % r["edition"]
        place, pub = r.get("place"), r.get("publisher") or (cont if t == "report" else "")
        if pub:
            tail += "%s%s" % ((place + ": ") if place else "", pub)
        if y_in_tail and y:
            tail += (", %s" % y) if pub else y
        if pg:
            tail += ": %s" % pg
    elif t == "thesis":
        tail = "%s%s" % ((r.get("place") + ": ") if r.get("place") else "", cont)
        if y_in_tail and y:
            tail += ", %s" % y
    elif t == "preprint":
        if r.get("arxiv"):
            tail = "arXiv preprint arXiv:%s" % r["arxiv"]
        else:
            tail = cont or "Preprint"
        if y_in_tail and y:
            tail += ", %s" % y
    elif t == "web":
        tail = "(%s)" % y if y and y_in_tail else ""
        if r.get("urldate"):
            tail += "[%s]" % r["urldate"]
        tail += ". %s" % r.get("url", "") if r.get("url") else ""
        tail = tail.lstrip(". ")
    else:
        tail = ", ".join(x for x in (cont, y if y_in_tail else "") if x)
    s = "%s. %s" % (head, tail) if tail else head
    if r.get("url") and t not in ("web",) and not r.get("doi") and code.endswith("OL"):
        s += ". %s" % r["url"]
    if r.get("doi"):
        s += ". DOI:%s" % r["doi"]
    s = re.sub(r"\.\s*\.", ".", s).strip()
    return (s if s.endswith(".") else s + "."), missing(r)


def apa_name(a):
    if a.startswith("{") and a.endswith("}"):
        return a[1:-1]  # institutional author, as written
    if a == "others" or CJK.search(a):
        return a
    f, g = _split(a)
    return "%s, %s" % (f, _initials(g, dots=True, space=" ")) if g else f


SMALL_KEEP = re.compile(r"^([A-Z]{2,}[\w\-]*|[A-Za-z]*[a-z][A-Z][\w\-]*|[A-Z]\d[\w\-]*|\w*\d\w*|[A-Z]\.)$")


def sentence_case(t):
    """APA 7 article/chapter titles: capitalise the first word, the first word after a colon, keep acronyms (BERT),
    mixed-case names (ImageNet, U-Net) and words with digits; lower-case the rest."""
    if not t or B_CJK.search(t):
        return t
    out, cap_next = [], True
    for tok in re.split(r"(\s+)", t):
        if not tok.strip():
            out.append(tok)
            continue
        core = tok.strip("\"'([{")
        if cap_next:
            out.append(tok[:1].upper() + tok[1:] if not SMALL_KEEP.match(core) else tok)
        elif SMALL_KEEP.match(core) or ("-" in core and core.split("-")[0].isupper() and core.split("-")[0].isalpha()):
            out.append(tok)
        else:
            out.append(tok.lower())
        cap_next = tok.endswith((":", "?", "!", "—", "–"))
    return "".join(out)


def fmt_apa(r):
    au = [a for a in r.get("authors") or [] if a != "others"]
    names = [apa_name(a) for a in au]
    if len(names) > 20:
        names = names[:19] + ["...", names[-1]]
        a_s = ", ".join(names[:19]) + ", . . . " + names[-1]
    elif len(names) >= 2:
        a_s = ", ".join(names[:-1]) + ", & " + names[-1]
    else:
        a_s = names[0] if names else ""
    if "others" in (r.get("authors") or []):
        a_s += ", et al."
    y = (r.get("year") or "n.d.") + (r.get("year_suffix") or "")
    t = r.get("type")
    title = (r.get("title") or "").rstrip(".")
    title = sentence_case(title)
    if t in ("book", "report", "thesis"):
        title = "*%s*" % title
    s = "%s (%s). %s." % (a_s, y, title) if a_s else "%s. (%s)." % (title, y)
    cont = r.get("container")
    if t in ("article", "newspaper"):
        if cont:
            s += " *%s*" % cont
            if r.get("volume"):
                s += ", *%s*" % r["volume"]
            if r.get("issue"):
                s += "(%s)" % r["issue"]
            if r.get("pages"):
                s += ", %s" % _pages(r["pages"], "–")
            s += "."
    elif t in ("conference", "chapter"):
        if cont:
            s += " In *%s*" % cont
            vp = ", ".join(x for x in (("Vol. %s" % r["volume"]) if r.get("volume") else "", ("pp. %s" % _pages(r["pages"], "–")) if r.get("pages") else "") if x)
            if vp:
                s += " (%s)" % vp
            s += "."
        if r.get("publisher"):
            s += " %s." % r["publisher"]
    elif t in ("book", "report", "thesis", "standard"):
        if t == "thesis" and cont:
            s += " [%s thesis, %s]." % ("Doctoral dissertation" if r.get("thesis_kind") != "master" else "Master's", cont)
        elif r.get("publisher") or cont:
            s += " %s." % (r.get("publisher") or cont)
    elif t == "preprint":
        s += " *%s*." % ("arXiv" if r.get("arxiv") else (cont or "Preprint"))
        if r.get("arxiv") and not r.get("doi"):
            s += " https://doi.org/10.48550/arXiv.%s" % r["arxiv"]
    elif cont:
        s += " %s." % cont
    if r.get("doi"):
        s += " https://doi.org/%s" % r["doi"]
    elif r.get("url") and t != "preprint":
        s += " %s" % r["url"]
    return re.sub(r"\.\.", ".", s), missing(r)


def ieee_name(a):
    if a.startswith("{") and a.endswith("}"):
        return a[1:-1]  # institutional author, as written
    if a == "others" or CJK.search(a):
        return a
    f, g = _split(a)
    return ("%s %s" % (_initials(g, dots=True, space=" "), f)).strip() if g else f


def fmt_ieee(r):
    au = [ieee_name(a) for a in r.get("authors") or [] if a != "others"]
    etal = "others" in (r.get("authors") or []) or len(au) > 6
    if len(au) > 6:
        au = au[:1]
    a_s = (au[0] + " et al.") if etal and au else (", ".join(au[:-1]) + (", and " if len(au) > 2 else " and ") + au[-1]) if len(au) >= 2 else (au[0] if au else "")
    title = (r.get("title") or "").rstrip(".")
    t = r.get("type")
    s = "%s, “%s,”" % (a_s, title) if a_s else "“%s,”" % title
    parts = []
    cont = r.get("container")
    if t in ("conference", "chapter"):
        if cont:
            parts.append("in *%s*" % cont)
    elif t == "preprint" and r.get("arxiv"):
        parts.append("arXiv:%s" % r["arxiv"])
    elif cont:
        parts.append("*%s*" % cont)
    if t in ("book", "report") and r.get("publisher"):
        parts.append(("%s: %s" % (r["place"], r["publisher"])) if r.get("place") else r["publisher"])
    if r.get("volume"):
        parts.append("vol. %s" % r["volume"])
    if r.get("issue"):
        parts.append("no. %s" % r["issue"])
    if r.get("pages"):
        parts.append(("pp. %s" if "-" in r["pages"] else "p. %s") % _pages(r["pages"], "–"))
    if r.get("year"):
        parts.append(r["year"])
    s += " " + ", ".join(parts) if parts else ""
    if r.get("doi"):
        s += ", doi: %s" % r["doi"]
    return s.rstrip(",") + ".", missing(r)


def van_name(a):
    if a.startswith("{") and a.endswith("}"):
        return a[1:-1]  # institutional author, as written
    if a == "others" or CJK.search(a):
        return a
    f, g = _split(a)
    return ("%s %s" % (f, _initials(g))).strip()


def fmt_van(r):
    au = [van_name(a) for a in r.get("authors") or [] if a != "others"]
    etal = "others" in (r.get("authors") or []) or len(au) > 6
    a_s = ", ".join(au[:6]) + (", et al" if etal else "")
    title = (r.get("title") or "").rstrip(".")
    s = "%s. %s." % (a_s, title) if a_s else "%s." % title
    t = r.get("type")
    if t in ("article", "newspaper"):
        s += " %s. %s" % (r.get("container") or "", r.get("year") or "")
        if r.get("volume"):
            s += ";%s" % r["volume"]
        if r.get("issue"):
            s += "(%s)" % r["issue"]
        if r.get("pages"):
            s += ":%s" % r["pages"]
        s += "."
    elif t in ("book", "report"):
        s += " %s%s; %s." % ((r.get("place") + ": ") if r.get("place") else "", r.get("publisher") or "", r.get("year") or "")
    elif t in ("conference", "chapter"):
        s += " In: %s; %s" % (r.get("container") or "", r.get("year") or "")
        if r.get("pages"):
            s += ". p. %s" % r["pages"]
        s += "."
    elif t == "preprint" and r.get("arxiv"):
        s += " arXiv:%s [Preprint]. %s." % (r["arxiv"], r.get("year") or "")
    else:
        s += " %s. %s." % (r.get("container") or "", r.get("year") or "")
    if r.get("doi"):
        s += " doi:%s" % r["doi"]
    return re.sub(r"\s+\.", ".", s), missing(r)


def format_ref(r, style):
    if style == "gbt7714-numeric":
        return fmt_gb(r)
    if style == "gbt7714-authoryear":
        return fmt_gb(r, authoryear=True)
    if style == "apa7":
        return fmt_apa(r)
    if style == "ieee":
        return fmt_ieee(r)
    if style == "vancouver":
        return fmt_van(r)
    return fmt_gb(r)


def compress(nums, dash="-", sep=","):
    nums = sorted(set(nums))
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            out.append("%d%s%d" % (nums[i], dash, nums[j]))
        else:
            out.extend(str(n) for n in nums[i:j + 1])
        i = j + 1
    return sep.join(out)


def authoryear_label(r, style, narrative=False):
    au = [a for a in r.get("authors") or [] if a != "others"]
    y = (r.get("year") or "n.d.") + (r.get("year_suffix") or "")
    zh = r.get("lang") == "zh" or (au and CJK.search(au[0] or ""))
    fams = [a if CJK.search(a) else a.split(",")[0].strip() for a in au]
    if style == "apa7":
        if not fams:
            n = '"%s"' % (r.get("title") or "")[:30]
        elif len(fams) == 1:
            n = fams[0]
        elif len(fams) == 2:
            n = "%s %s %s" % (fams[0], "and" if narrative else "&", fams[1])
        else:
            n = fams[0] + " et al."
    else:  # GB/T 7714 author-year: 1 author; 2 authors; 3+ -> 'X et al' / 'X等'
        if not fams:
            n = "佚名" if zh else "Anon"
        elif len(fams) == 1:
            n = fams[0] if zh else fams[0].upper()
        elif len(fams) == 2 and not zh:
            n = "%s and %s" % (fams[0].upper(), fams[1].upper())
        elif len(fams) == 2:
            n = "%s和%s" % (fams[0], fams[1])
        else:
            n = (fams[0] + "等") if zh else (fams[0].upper() + " et al.")
    return n, y


def intext(nums_or_recs, style, superscript=False, narrative=False):
    """In-text marker for one citation point."""
    if style in NUMERIC:
        body = compress(nums_or_recs)
        if style == "vancouver" and not superscript:
            return "(%s)" % body
        return ("^[%s]^" % body) if superscript else "[%s]" % body
    parts = []
    for r in nums_or_recs:
        n, y = authoryear_label(r, style, narrative)
        parts.append((n, y))
    if style == "apa7":
        parts.sort(key=lambda p: (p[0].lower(), p[1]))  # APA: several works in one parenthesis in alphabetical order
        return "(" + "; ".join("%s, %s" % p for p in parts) + ")"
    return "(" + "; ".join("%s, %s" % p for p in parts) + ")"
