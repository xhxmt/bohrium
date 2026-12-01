"""Manuscript model: blocks (headings, paragraphs, captions, reference-list items), sentences, citation markers.

Supported inputs: Markdown / plain text, LaTeX (.tex), Word (.docx, read and written in place with zipfile + XML:
untouched paragraphs and runs keep their formatting; superscript runs are read as ^[..]^).
Every block keeps its exact span in the source so edits are applied in place.
"""
from __future__ import annotations

import copy
import io
import os
import re
import zipfile
import xml.etree.ElementTree as ET

CJK = re.compile(r"[\u3400-\u9fff]")
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
WQ = "{%s}" % W
REF_HEAD = re.compile(r"^\s*(?:\d+[.\s]*)?(references?|bibliography|works cited|literature cited|reference list|参考文献|参 考 文 献|引用文献|文献)\s*[:：]?\s*$", re.I)
APPX_HEAD = re.compile(r"^\s*(appendix|appendices|附录|supplementary|acknowledg|致谢|作者贡献|author contributions|funding|基金)", re.I)
CAPTION = re.compile(r"^\s*(\*\*)?(fig\.?|figure|table|tab\.|图|表)\s*[\dA-Z]+", re.I)

# ---------------------------------------------------------------- citation markers
NUM_BODY = r"\d{1,4}(?:\s*[-–—~～]\s*\d{1,4})?(?:\s*[,，、;；]\s*\d{1,4}(?:\s*[-–—~～]\s*\d{1,4})?)*"
RX_SUP_BR = re.compile(r"\^\[(%s)\]\^|<sup>\s*\[(%s)\]\s*</sup>|\^(%s)\^|<sup>\s*(%s)\s*</sup>" % (NUM_BODY, NUM_BODY, NUM_BODY, NUM_BODY))
RX_BR = re.compile(r"(?<![\]!\\])\[(%s)\](?![(:])|［(%s)］" % (NUM_BODY, NUM_BODY))
RX_TEX = re.compile(r"\\(cite|citep|citet|parencite|textcite|autocite|citeauthor|citeyear|supercite|footcite|nocite)\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}")
NAME = r"(?:[A-Z][A-Za-z'’\-]+|[A-Z]{2,})"
AY_ONE = r"(?:%s(?:\s+(?:et al\.?|and|&)\s*(?:%s)?)?|[\u3400-\u9fff]{1,4}(?:等|和[\u3400-\u9fff]{1,4})?)\s*[,，]?\s*(?:\d{4}[a-z]?|n\.d\.)" % (NAME, NAME)
RX_AY_PAREN = re.compile(r"[（(]((?:(?:see|e\.g\.,?|cf\.|参见)\s*)?%s(?:\s*[;；]\s*%s)*)[)）]" % (AY_ONE, AY_ONE))
RX_AY_NARR = re.compile(r"(%s(?:\s+(?:et al\.?|and|&)\s*(?:%s)?)?|[\u3400-\u9fff]{1,4}(?:等|和[\u3400-\u9fff]{1,4})?)\s*[（(](\d{4}[a-z]?)[)）]" % (NAME, NAME))


ZH_NOT_NAME = re.compile(r"文献|研究|标准|方法|模型|数据|结果|报告|年度|规划|政策|版本|指南|学习|网络|算法|系统|技术|理论|实验|计划|会议|发布|统计|调查|年鉴")


def is_sup_citation(text, s, e, bracketed_sup=False):
    """Bare superscript digits (^2^ from a Word superscript run) are a citation only after a word, not after a number,
    a unit or a one/two-letter symbol, and not when an equation follows (R^2^ = 0.98)."""
    pre = re.search(r"([A-Za-z\u3400-\u9fff]+|\d|[)\]])?\s*$", text[max(0, s - 30):s])
    tok = pre.group(1) or "" if pre else ""
    after = text[e:e + 4]
    if re.match(r"\s*[=+\-−/×·*]", after) or re.match(r"[\d)\]]", tok):
        return False
    if re.fullmatch(r"[A-Za-z]{1,2}|cm|mm|km|nm|μm|mol|kg|mg", tok):
        return False
    return True


def expand_nums(body):
    out = []
    for part in re.split(r"\s*[,，、;；]\s*", body.strip()):
        m = re.match(r"^(\d+)\s*[-–—~～]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < b - a < 200:
                out.extend(range(a, b + 1))
            else:
                out.extend([a, b])
        elif part.strip().isdigit():
            out.append(int(part))
    return out


def find_markers(text, mode="auto"):
    """List of markers {start,end,kind,nums|keys|ay,raw,superscript}. kind: num | tex | ay."""
    out, taken = [], []

    def free(s, e):
        return all(e <= a or s >= b for a, b in taken)
    for m in RX_TEX.finditer(text):
        keys = [k.strip() for k in m.group(2).split(",") if k.strip()]
        out.append({"start": m.start(), "end": m.end(), "kind": "tex", "cmd": m.group(1), "keys": keys, "raw": m.group(0)})
        taken.append((m.start(), m.end()))
    bracketed_sup = bool(re.search(r"\^\[\d|<sup>\s*\[", text))
    for m in RX_SUP_BR.finditer(text):
        body = next(g for g in m.groups() if g)
        bare = m.group(3) or m.group(4)
        if bare and not is_sup_citation(text, m.start(), m.end(), bracketed_sup):
            continue  # m^2^, 10^5^, R^2^ = ..., x^2^: a power, not a citation
        if free(m.start(), m.end()):
            out.append({"start": m.start(), "end": m.end(), "kind": "num", "nums": expand_nums(body), "raw": m.group(0), "superscript": True})
            taken.append((m.start(), m.end()))
    for m in RX_BR.finditer(text):
        body = m.group(1) or m.group(2)
        nums = expand_nums(body)
        if 0 in nums or len(nums) != len(set(nums)) or re.search(r"(?:shape|size|dim\w*|range|interval|=|∈|between|区间|范围)\s*$", text[max(0, m.start() - 14):m.start()], re.I):
            continue  # [0, 1], [1, 3, 224, 224], x ∈ [2, 5]: an interval / tensor shape, not a citation
        if free(m.start(), m.end()):
            out.append({"start": m.start(), "end": m.end(), "kind": "num", "nums": expand_nums(body), "raw": m.group(0), "superscript": False})
            taken.append((m.start(), m.end()))
    if mode in ("auto", "ay"):
        for m in RX_AY_PAREN.finditer(text):
            if free(m.start(), m.end()):
                items = [x.strip() for x in re.split(r"\s*[;；]\s*", m.group(1)) if x.strip()]
                ay = [parse_ay(x) for x in items]
                ay = [x for x in ay if x]
                if ay:
                    out.append({"start": m.start(), "end": m.end(), "kind": "ay", "ay": ay, "raw": m.group(0), "narrative": False})
                    taken.append((m.start(), m.end()))
        for m in RX_AY_NARR.finditer(text):
            if free(m.start(), m.end()):
                name = m.group(1)
                if name.lower() in ("table", "figure", "fig", "eq", "section", "in", "the", "since", "until", "from", "by"):
                    continue
                if re.match(r"[\u3400-\u9fff]", name) and not re.search(r"等|和", name) and (len(name) > 3 or ZH_NOT_NAME.search(name)):
                    continue  # 深度学习（2015）, 国家标准（2015）: a noun and a year, not 张三（2020）
                ay = parse_ay("%s, %s" % (name, m.group(2)))
                if ay:
                    out.append({"start": m.start(), "end": m.end(), "kind": "ay", "ay": [ay], "raw": m.group(0), "narrative": True})
                    taken.append((m.start(), m.end()))
    out.sort(key=lambda x: x["start"])
    return out


def parse_ay(s):
    s = re.sub(r"^(see|e\.g\.,?|cf\.|参见)\s*", "", s.strip())
    m = re.match(r"^(.+?)\s*[,，]?\s*(\d{4})([a-z])?$", s) or re.match(r"^(.+?)\s*[,，]?\s*(n\.d\.)()$", s)
    if not m:
        return None
    names = m.group(1).strip().rstrip(",，")
    etal = bool(re.search(r"et al|等", names))
    first = re.split(r"\s+(?:et al\.?|and|&)\s*|等|和", names)[0].strip()
    second = None
    m2 = re.search(r"(?:\band\b|&|和)\s*(\S+)$", names)
    if m2:
        second = m2.group(1).strip()
    return {"first": first, "second": second, "etal": etal, "year": m.group(2), "suffix": m.group(3) or "", "text": s}


# ---------------------------------------------------------------- sentences
ABBR = re.compile(r"(?:\b(?:et al|e\.g|i\.e|cf|vs|Fig|Figs|Eq|Eqs|Ref|Refs|No|Nos|Sec|Tab|approx|ca|Dr|Mr|Ms|Prof|resp|Vol|pp|Inc|Ltd|Co|St|Jr|al)\.)$", re.I)


def split_sentences(text, markers=None):
    """[(start,end)] spans covering the text; trailing citation markers stay with their sentence."""
    spans, start, i, n = [], 0, 0, len(text)
    mk = sorted((m["start"], m["end"]) for m in (markers or []) if not m.get("narrative"))

    def skip_markers(p):
        moved = True
        while moved:
            moved = False
            q = p
            while q < n and text[q] in " \u00a0":
                q += 1
            for a, b in mk:
                if a == q or (a == p):
                    p = b
                    moved = True
                    break
        return p
    while i < n:
        c = text[i]
        end = None
        if c in "。！？!?；" and not (c == "；"):
            end = i + 1
        elif c == "." and (i + 1 == n or text[i + 1] in " \n\u00a0\"'”’)]^<["):
            if ABBR.search(text[max(0, i - 8):i + 1]) or re.search(r"\b[A-Z]\.$", text[max(0, i - 2):i + 1]) or re.search(r"\d\.$", text[max(0, i - 1):i + 1]) and i + 1 < n and text[i + 1].isdigit():
                end = None
            else:
                j = i + 1
                while j < n and text[j] in "\"'”’)":
                    j += 1
                end = j
        if end is not None:
            # absorb markers immediately after the end ('…results.[3] Next' / '…结果。^[2]^')
            e2 = skip_markers(end)
            while e2 < n and text[e2] in "\"'”’)":
                e2 += 1
            # next sentence must start with capital/CJK/quote/digit/marker or end
            k = e2
            while k < n and text[k] in " \u00a0\n":
                k += 1
            if k >= n or text[k].isupper() or CJK.search(text[k]) or text[k] in "\"'“‘([0123456789\\" or c in "。！？":
                spans.append((start, e2))
                start = k
                i = k
                continue
        i += 1
    if start < n and text[start:].strip():
        spans.append((start, n))
    return [(a, b) for a, b in spans if text[a:b].strip()]


# ---------------------------------------------------------------- readers
def _blk(bid, kind, text, span, level=0, **kw):
    d = {"id": bid, "kind": kind, "text": text, "span": list(span), "level": level}
    d.update(kw)
    return d


def read_markdown(src):
    blocks, pos, n = [], 0, 0
    lines = src.split("\n")
    offs, o = [], 0
    for ln in lines:
        offs.append(o)
        o += len(ln) + 1
    i = 0
    in_code = False
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            n += 1
            blocks.append(_blk("P%d" % n, "code", "\n".join(lines[i:j + 1]), (offs[i], offs[min(j, len(lines) - 1)] + len(lines[min(j, len(lines) - 1)]))))
            i = j + 1
            continue
        if not ln.strip():
            i += 1
            continue
        hm = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", ln)
        if hm:
            n += 1
            st = offs[i] + ln.index(hm.group(2)) if hm.group(2) else offs[i]
            blocks.append(_blk("P%d" % n, "heading", hm.group(2), (st, st + len(hm.group(2))), level=len(hm.group(1))))
            i += 1
            continue
        if i + 1 < len(lines) and re.match(r"^(=+|-+)\s*$", lines[i + 1]) and ln.strip() and not re.match(r"^\s*[-*+]\s", ln):
            n += 1
            blocks.append(_blk("P%d" % n, "heading", ln.strip(), (offs[i], offs[i] + len(ln)), level=1 if lines[i + 1].startswith("=") else 2))
            i += 2
            continue
        # list items and reference items are separate blocks; paragraphs run to the next blank line
        j = i
        if re.match(r"^\s*([-*+]\s|\d{1,4}[.)]\s|\[\d{1,4}\]|［\d{1,4}］)", ln):
            j = i + 1
            while j < len(lines) and lines[j].strip() and not re.match(r"^\s*([-*+]\s|\d{1,4}[.)]\s|\[\d{1,4}\]|［\d{1,4}］|#)", lines[j]):
                j += 1
        else:
            while j < len(lines) and lines[j].strip() and not re.match(r"^#{1,6}\s", lines[j]) and not lines[j].strip().startswith("```"):
                j += 1
                if j < len(lines) and re.match(r"^\s*(\[\d{1,4}\]|［\d{1,4}］)", lines[j]):
                    break
        text = "\n".join(lines[i:j])
        n += 1
        kind = "table" if text.lstrip().startswith("|") else ("caption" if CAPTION.match(text) else "para")
        if re.match(r"^\s*(\$\$|\\\[|\\begin\{equation)", text):
            kind = "equation"
        blocks.append(_blk("P%d" % n, kind, text, (offs[i], offs[i] + len(text))))
        i = max(j, i + 1)
    return blocks


TEX_SKIP_ENV = ("equation", "align", "figure", "table", "tabular", "verbatim", "lstlisting", "thebibliography", "tikzpicture", "algorithm")


def read_tex(src):
    blocks, n = [], 0
    bstart = src.find("\\begin{document}")
    body_from = bstart + len("\\begin{document}") if bstart >= 0 else 0
    endd = src.find("\\end{document}")
    body_to = endd if endd >= 0 else len(src)
    pos = body_from
    # sectioning and bibliography first
    rx = re.compile(r"\\(part|chapter|section|subsection|subsubsection|paragraph)\*?\{([^}]*)\}|\\begin\{thebibliography\}|\\bibliography\{[^}]*\}|\\printbibliography|\\begin\{(%s)\*?\}|\\caption\{|\n\s*\n" % "|".join(TEX_SKIP_ENV))
    seg_start = pos

    def add_para(a, b):
        nonlocal n
        t = src[a:b]
        if t.strip() and not re.fullmatch(r"\s*(\\[a-zA-Z]+(\[[^\]]*\])?(\{[^}]*\})*\s*)+", t):
            lead = len(t) - len(t.lstrip())
            tail = len(t.rstrip())
            n += 1
            blocks.append(_blk("P%d" % n, "para", t.strip(), (a + lead, a + tail)))
    while pos < body_to:
        m = rx.search(src, pos, body_to)
        if not m:
            add_para(seg_start, body_to)
            break
        g = m.group(0)
        if g.strip() == "":
            add_para(seg_start, m.start())
            seg_start = pos = m.end()
            continue
        add_para(seg_start, m.start())
        if m.group(1):
            n += 1
            lvl = {"part": 0, "chapter": 1, "section": 1, "subsection": 2, "subsubsection": 3, "paragraph": 4}[m.group(1)]
            blocks.append(_blk("P%d" % n, "heading", m.group(2), (m.start(2), m.end(2)), level=lvl))
            seg_start = pos = m.end()
        elif g.startswith("\\begin{thebibliography}"):
            e = src.find("\\end{thebibliography}", m.end())
            e = e if e >= 0 else body_to
            n += 1
            blocks.append(_blk("P%d" % n, "refhead", "References", (m.start(), m.start()), level=1, tex="thebibliography"))
            for bm in re.finditer(r"\\bibitem(?:\[[^\]]*\])?\{([^}]*)\}(.*?)(?=\\bibitem|\Z)", src[m.end():e], re.S):
                n += 1
                a = m.end() + bm.start()
                b = m.end() + bm.end()
                blocks.append(_blk("P%d" % n, "ref", bm.group(2).strip(), (a, b), texkey=bm.group(1)))
            seg_start = pos = e + len("\\end{thebibliography}")
        elif g.startswith("\\bibliography") or g.startswith("\\printbibliography"):
            n += 1
            blocks.append(_blk("P%d" % n, "refhead", "References", (m.start(), m.end()), level=1, tex="bibtex", cmd=g))
            seg_start = pos = m.end()
        elif m.group(3):
            env = m.group(3)
            e = src.find("\\end{%s" % env, m.end())
            e = e if e >= 0 else body_to
            close = src.find("}", e) + 1 if e < body_to else body_to
            inner = src[m.start():close]
            n += 1
            kind = "figure" if env in ("figure", "table", "tabular") else "equation" if env in ("equation", "align") else "code"
            blocks.append(_blk("P%d" % n, kind, inner, (m.start(), close)))
            for cm in re.finditer(r"\\caption\{", inner):
                d, k = 1, cm.end()
                while k < len(inner) and d:
                    d += 1 if inner[k] == "{" else -1 if inner[k] == "}" else 0
                    k += 1
                n += 1
                blocks.append(_blk("P%d" % n, "caption", inner[cm.end():k - 1], (m.start() + cm.end(), m.start() + k - 1)))
            seg_start = pos = close
        else:
            pos = m.end()
    return blocks


def _register_ns(data):
    for ev, (pfx, uri) in ET.iterparse(io.BytesIO(data), events=("start-ns",)):
        try:
            ET.register_namespace(pfx, uri)
        except Exception:
            pass


def _run_text(r):
    t = ""
    for c in r:
        if c.tag == WQ + "t":
            t += c.text or ""
        elif c.tag == WQ + "tab":
            t += "\t"
        elif c.tag in (WQ + "br", WQ + "cr"):
            t += "\n"
    return t


def _is_sup(r):
    rpr = r.find(WQ + "rPr")
    if rpr is None:
        return False
    va = rpr.find(WQ + "vertAlign")
    return va is not None and va.get(WQ + "val") == "superscript"


class Docx:
    """In-place docx editor: paragraphs -> text with superscript runs shown as ^...^."""

    def __init__(self, path):
        self.path = path
        with zipfile.ZipFile(path) as z:
            self.files = {n: z.read(n) for n in z.namelist()}
        data = self.files["word/document.xml"]
        _register_ns(data)
        self.root = ET.fromstring(data)
        self.paras = list(self.root.iter(WQ + "p"))
        styles = self.files.get("word/styles.xml", b"").decode("utf-8", "replace")
        self.heading_styles = {}
        for m in re.finditer(r'<w:style [^>]*w:styleId="([^"]+)"[^>]*>.*?<w:name w:val="([^"]+)"', styles, re.S):
            nm = m.group(2).lower()
            hm = re.match(r"(heading|标题)\s*(\d)", nm)
            if hm:
                self.heading_styles[m.group(1)] = int(hm.group(2))
            elif nm in ("title",):
                self.heading_styles[m.group(1)] = 0

    def runs(self, p):
        return [r for r in p.iter(WQ + "r") if r.find(WQ + "t") is not None or r.find(WQ + "tab") is not None]

    def para_text(self, p):
        """(text, segments[(run, start, end, sup)])"""
        segs, t = [], ""
        prev_sup = False
        for r in self.runs(p):
            rt = _run_text(r)
            sup = _is_sup(r)
            if sup and not prev_sup:
                t += "^"
            if not sup and prev_sup:
                t += "^"
            s = len(t)
            t += rt
            segs.append((r, s, len(t), sup))
            prev_sup = sup
        if prev_sup:
            t += "^"
        return t, segs

    def style_of(self, p):
        ppr = p.find(WQ + "pPr")
        if ppr is not None:
            ps = ppr.find(WQ + "pStyle")
            if ps is not None:
                return ps.get(WQ + "val")
            ol = ppr.find(WQ + "outlineLvl")
            if ol is not None:
                return "outline" + ol.get(WQ + "val", "0")
        return None

    def blocks(self):
        out, n = [], 0
        for i, p in enumerate(self.paras):
            t, _ = self.para_text(p)
            if not t.strip():
                continue
            st = self.style_of(p)
            lvl = self.heading_styles.get(st) if st else None
            if lvl is None and st and st.startswith("outline"):
                lvl = int(st[7:]) + 1
            n += 1
            if lvl is not None:
                out.append(_blk("P%d" % n, "heading", t.strip(), (i, i), level=max(1, lvl), pidx=i))
            else:
                in_tbl = False
                kind = "caption" if CAPTION.match(t) or (st and "caption" in st.lower()) else "para"
                out.append(_blk("P%d" % n, kind, t, (i, i), pidx=i, style=st))
        return out

    def replace_ranges(self, pidx, edits):
        """edits: [(start, end, newtext, superscript)] on para_text coordinates; applied right-to-left."""
        p = self.paras[pidx]
        for start, end, new, sup in sorted(edits, key=lambda e: -e[0]):
            t, segs = self.para_text(p)
            # map text offsets (which include ^ markers) to runs
            cover = [(r, s, e, sp) for r, s, e, sp in segs if e > start and s < end] if end > start else []
            anchor = None
            for r, s, e, sp in segs:
                if s <= start <= e:
                    anchor = (r, s, e, sp)
                    if start < e:
                        break
            if anchor is None and segs:
                anchor = segs[-1] if start >= segs[-1][2] else segs[0]
            for r, s, e, sp in cover:
                rt = _run_text(r)
                a, b = max(start, s) - s, min(end, e) - s
                self._set_text(r, rt[:a] + rt[b:])
                if not (rt[:a] + rt[b:]) and r is not (anchor[0] if anchor else None):
                    self._parent(r).remove(r)
            if not new:
                continue
            if anchor is None:
                r = ET.SubElement(p, WQ + "r")
                self._set_text(r, new)
                continue
            r0, s0, e0, sp0 = anchor
            if sp0 == bool(sup):
                rt = _run_text(r0)
                k = min(max(start - s0, 0), len(rt))
                self._set_text(r0, rt[:k] + new + rt[k:])
            else:
                rt = _run_text(r0)
                k = min(max(start - s0, 0), len(rt))
                parent = self._parent(r0)
                idx = list(parent).index(r0)
                if 0 < k < len(rt):
                    tail = copy.deepcopy(r0)
                    self._set_text(r0, rt[:k])
                    self._set_text(tail, rt[k:])
                    parent.insert(idx + 1, tail)
                nr = copy.deepcopy(r0)
                self._set_sup(nr, sup)
                self._set_text(nr, new)
                parent.insert(idx + (1 if k > 0 else 0), nr)

    def _parent(self, el):
        for par in self.root.iter():
            for c in par:
                if c is el:
                    return par
        return self.root

    def _set_text(self, r, text):
        for c in list(r):
            if c.tag in (WQ + "t", WQ + "tab", WQ + "br", WQ + "cr"):
                r.remove(c)
        t = ET.SubElement(r, WQ + "t")
        t.text = text
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")

    def _set_sup(self, r, sup):
        rpr = r.find(WQ + "rPr")
        if rpr is None:
            rpr = ET.Element(WQ + "rPr")
            r.insert(0, rpr)
        va = rpr.find(WQ + "vertAlign")
        if sup:
            if va is None:
                va = ET.SubElement(rpr, WQ + "vertAlign")
            va.set(WQ + "val", "superscript")
        elif va is not None:
            rpr.remove(va)

    def _set_italic(self, r, on):
        rpr = r.find(WQ + "rPr")
        if rpr is None:
            rpr = ET.Element(WQ + "rPr")
            r.insert(0, rpr)
        it = rpr.find(WQ + "i")
        if on and it is None:
            ET.SubElement(rpr, WQ + "i")
        elif not on and it is not None:
            rpr.remove(it)

    def set_para_text(self, pidx, text):
        """Replace a paragraph's text with runs (keeps pPr and the first run's rPr); ^..^ -> superscript, *..* -> italic."""
        p = self.paras[pidx]
        runs = self.runs(p)
        tmpl = copy.deepcopy(runs[0]) if runs else ET.Element(WQ + "r")
        for r in runs:
            par = self._parent(r)
            par.remove(r)
        for piece, sup, it in rich_pieces(text):
            r = copy.deepcopy(tmpl)
            self._set_sup(r, sup)
            self._set_italic(r, it)
            self._set_text(r, piece)
            p.append(r)

    def insert_para_after(self, pidx, text, template_pidx=None):
        tp = self.paras[template_pidx if template_pidx is not None else pidx]
        newp = copy.deepcopy(tp)
        par = self._parent(self.paras[pidx])
        idx = list(par).index(self.paras[pidx])
        par.insert(idx + 1, newp)
        self.paras.insert(pidx + 1, newp)
        self.set_para_text(pidx + 1, text)
        return pidx + 1

    def remove_para(self, pidx):
        p = self.paras[pidx]
        par = self._parent(p)
        par.remove(p)
        self.paras[pidx] = ET.Element(WQ + "p")  # keep indices stable

    def save(self, path):
        self.files["word/document.xml"] = ET.tostring(self.root, xml_declaration=True, encoding="UTF-8", standalone=True) \
            if hasattr(ET, "indent") and False else b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(self.root, encoding="utf-8")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in self.files.items():
                z.writestr(n, d)


def rich_pieces(text):
    """'a ^[1]^ *Nature* **bold**' -> [(text, superscript, italic)] ; bold is returned as italic=False with a marker
    via rich_pieces3. '*' only toggles when it brackets non-space text."""
    return [(t, sp, it) for t, sp, it, _b in rich_pieces3(text)]


def rich_pieces3(text):
    out, cur, sup, it, bold = [], "", False, False, False
    i = 0
    while i < len(text):
        c = text[i]
        if text.startswith("**", i) and ("**" in text[i + 2:] or bold):
            if cur:
                out.append((cur, sup, it, bold))
            cur, bold = "", not bold
            i += 2
            continue
        if c == "^":
            if cur:
                out.append((cur, sup, it, bold))
            cur, sup = "", not sup
        elif c == "*" and ((not it and i + 1 < len(text) and not text[i + 1].isspace() and "*" in text[i + 1:]) or (it and i > 0 and not text[i - 1].isspace())):
            if cur:
                out.append((cur, sup, it, bold))
            cur, it = "", not it
        else:
            cur += c
        i += 1
    if cur:
        out.append((cur, sup, it, bold))
    return out


def md_to_blocks(text):
    """Markdown -> [(kind, text_or_rows, level)] for write_min_docx: headings, tables, list items and paragraphs,
    line by line (a heading directly followed by text keeps the text)."""
    blocks, para, table = [], [], []

    def flush_para():
        if para:
            blocks.append(("para", " ".join(x.strip() for x in para), 0))
            para.clear()

    def flush_table():
        if table:
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in table if not re.match(r"^\|?\s*:?-{2,}", r.strip())]
            if rows:
                blocks.append(("table", rows, 0))
            table.clear()
    for line in text.replace("\r", "").split("\n"):
        s = line.rstrip()
        if s.strip().startswith("|"):
            flush_para()
            table.append(s)
            continue
        flush_table()
        hm = re.match(r"^(#{1,6})\s+(.*)", s)
        if hm:
            flush_para()
            blocks.append(("heading", hm.group(2).strip(), len(hm.group(1))))
        elif not s.strip():
            flush_para()
        elif re.match(r"^\s*([-*+]|\d+[.)]|\[\d+\])\s+", s):
            flush_para()
            para.append(s.strip())
        else:
            para.append(s)
    flush_para()
    flush_table()
    return blocks


def write_min_docx(path, blocks):
    """Minimal docx from (kind, text, level) blocks; ^..^ -> superscript. Used for md/txt previews."""
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    def runs_of(text):
        runs = []
        for piece, sup, it, bold in rich_pieces3(text):
            rpr = "".join(x for x, on in (("<w:b/>", bold), ("<w:i/>", it), ('<w:vertAlign w:val="superscript"/>', sup)) if on)
            runs.append('<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % ("<w:rPr>%s</w:rPr>" % rpr if rpr else "", esc(piece)))
        return "".join(runs)
    body = []
    for kind, text, level in blocks:
        if kind == "table":  # text = list of rows (list of cell strings); first row is the header
            bd = '<w:tblBorders>' + "".join('<w:%s w:val="single" w:sz="4" w:space="0" w:color="auto"/>' % e for e in ("top", "left", "bottom", "right", "insideH", "insideV")) + '</w:tblBorders>'
            rows = []
            for ri, row in enumerate(text):
                cells = "".join('<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr><w:p>%s</w:p></w:tc>' % runs_of(("**%s**" % c) if ri == 0 and c.strip() else c) for c in row)
                rows.append("<w:tr>%s</w:tr>" % cells)
            body.append('<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/>%s</w:tblPr>%s</w:tbl><w:p/>' % (bd, "".join(rows)))
            continue
        ppr = '<w:pPr><w:pStyle w:val="Heading%d"/></w:pPr>' % max(1, min(level, 6)) if kind == "heading" else ""
        body.append("<w:p>%s%s</w:p>" % (ppr, runs_of(text)))
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document xmlns:w="%s"><w:body>%s<w:sectPr/></w:body></w:document>' % (W, "".join(body)))
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:styles xmlns:w="%s">' % W +
              "".join('<w:style w:type="paragraph" w:styleId="Heading%d"><w:name w:val="heading %d"/><w:pPr><w:outlineLvl w:val="%d"/></w:pPr><w:rPr><w:b/><w:sz w:val="%d"/></w:rPr></w:style>' % (i, i, i - 1, 34 - 3 * i) for i in range(1, 7)) +
              "</w:styles>")
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/_rels/document.xml.rels", drels)


def read_text_file(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def load(path):
    """-> dict(format, path, text (md/tex/txt) or docx object, blocks)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        d = Docx(path)
        return {"format": "docx", "path": path, "docx": d, "blocks": d.blocks()}
    src = read_text_file(path)
    if ext in (".tex", ".ltx"):
        return {"format": "tex", "path": path, "text": src, "blocks": read_tex(src)}
    return {"format": "md" if ext in (".md", ".markdown") else "txt", "path": path, "text": src, "blocks": read_markdown(src)}


def mark_sections(blocks):
    """Assign section ids, find the reference list, appendix and captions."""
    sec, sec_title, in_refs, in_appx = "S0", "", False, False
    k = 0
    ref_level = None
    for b in blocks:
        if b["kind"] == "para" and len(b["text"].strip().strip("*#").strip()) < 40 and \
                (REF_HEAD.match(b["text"].strip().strip("*").strip()) or (in_refs and APPX_HEAD.match(b["text"].strip().strip("*").strip()))):
            b["kind"] = "heading"  # '参考文献' / 'References' / '附录' typed as a plain (bold) paragraph in .docx/.txt manuscripts
            b.setdefault("level", ref_level or 1)
        if b["kind"] in ("heading", "refhead"):
            if b["kind"] == "refhead" or REF_HEAD.match(b["text"].strip().strip("*").strip()):
                b["kind"] = "refhead"
                in_refs = True
                ref_level = b.get("level") or 1
            elif in_refs and (b.get("level") or 1) <= (ref_level or 1):
                in_refs = False
            if APPX_HEAD.match(b["text"]):
                in_appx = True
            k += 1
            sec, sec_title = "S%d" % k, b["text"]
        elif in_refs and b["kind"] in ("para", "caption"):
            b["kind"] = "ref"
        if b["kind"] == "para" and CAPTION.match(b["text"]) and len(b["text"]) < 400:
            b["kind"] = "caption"
        b["section"], b["section_title"] = sec, sec_title
        b["appendix"] = in_appx
    # a plain-text manuscript without a heading: trailing run of [n] lines is the list
    if not any(b["kind"] == "refhead" for b in blocks):
        tail = []
        for b in reversed(blocks):
            if b["kind"] == "para" and re.match(r"^\s*(\[\d{1,4}\]|［\d{1,4}］)", b["text"]):
                tail.append(b)
            else:
                break
        if len(tail) >= 2:
            for b in tail:
                b["kind"] = "ref"
    return blocks


def write_preview_pdf(pdf_path, blocks, docx_path=None):
    """Rendered PDF of the same blocks for visual inspection: LibreOffice (converts the .docx) when installed,
    otherwise PyMuPDF's HTML layout (CJK via MuPDF's built-in fallback font). Returns the path or None."""
    import shutil
    import subprocess
    out_dir = os.path.dirname(pdf_path) or "."
    if docx_path and os.path.exists(docx_path) and (shutil.which("soffice") or shutil.which("libreoffice")):
        try:
            subprocess.run([shutil.which("soffice") or shutil.which("libreoffice"), "--headless", "--convert-to", "pdf",
                            "--outdir", out_dir, docx_path], capture_output=True, timeout=120)
            made = os.path.join(out_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
            if os.path.exists(made):
                if made != pdf_path:
                    os.replace(made, pdf_path)
                return pdf_path
        except Exception:
            pass
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
    except ImportError:
        return None

    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def inline(text):
        out = []
        for piece, sup, it, bold in rich_pieces3(text):
            h = esc(piece)
            if sup:
                h = "<sup>%s</sup>" % h
            if it:
                h = "<i>%s</i>" % h
            if bold:
                h = "<b>%s</b>" % h
            out.append(h)
        return "".join(out)
    html = []
    for kind, text, level in blocks:
        if kind == "heading":
            html.append("<h%d>%s</h%d>" % (min(max(level, 1), 4), inline(text), min(max(level, 1), 4)))
        elif kind == "table":
            rows = []
            for ri, row in enumerate(text):
                tag = "th" if ri == 0 else "td"
                rows.append("<tr>%s</tr>" % "".join("<%s>%s</%s>" % (tag, inline(c), tag) for c in row))
            html.append("<table>%s</table>" % "".join(rows))
        else:
            html.append("<p>%s</p>" % inline(re.sub(r"^[-*+]\s+", "• ", text)))
    css = ("body{font-family:sans-serif;font-size:10.5pt;line-height:1.45} h1{font-size:15pt} h2{font-size:13pt} "
           "h3,h4{font-size:11.5pt} p{margin:0 0 6pt 0;text-align:left} table{border-collapse:collapse;margin:4pt 0 8pt 0} "
           "td,th{border:1px solid #444;padding:2px 4px;font-size:9pt}")
    try:
        story = fitz.Story(html="".join(html), user_css=css)
        writer = fitz.DocumentWriter(pdf_path)
        page = fitz.paper_rect("a4")
        where = page + (56, 56, -56, -56)
        more = 1
        while more:
            dev = writer.begin_page(page)
            more, _ = story.place(where)
            story.draw(dev)
            writer.end_page()
        writer.close()
        return pdf_path
    except Exception:
        return None
