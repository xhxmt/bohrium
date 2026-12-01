#!/usr/bin/env python3
"""introkit.py - Introduction / Related Work writing grounded in evidence cards of the cited works and the paper's own results.

  introkit.py load  [--input /input] [--case /input/case.json]   library + full texts + notes -> evidence cards; own materials -> facts
  introkit.py read  [--cards [KEYS]] [--own] [--find WORDS] [--part N]
  introkit.py build                                              render citations, verify claims/numbers/gap/contributions, export

State in /app/work/intro/, outputs in /app/output/. Stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ilib import bibio as B  # noqa: E402
from ilib import caseio as C  # noqa: E402
from ilib import dedup as D  # noqa: E402
from ilib import manuscript as M  # noqa: E402
from ilib import styles as S  # noqa: E402

WORK = "/app/work"
drafts = []
OUT = "/app/output"
CJK = re.compile(r"[\u3400-\u9fff]")
CITE_MD = re.compile(r"\[(@[^\]]+)\]|\\cite[pt]?\*?(?:\[[^\]]*\])?\{([^}]+)\}")
ANCHOR = re.compile(r"\{\{\s*([\w.:\-]+#[a-z]?\w+|JUDGE|判断)\s*\}\}")
MULTI = re.compile(r"\{\{\s*([^{}]+?[;,，；][^{}]+?)\s*\}\}")


def normalize_anchors(t):
    """{{a#1; b#2}} -> {{a#1}} {{b#2}}; anchors written after the full stop move before it."""
    t = MULTI.sub(lambda m: " ".join("{{%s}}" % x.strip() for x in re.split(r"[;,，；]", m.group(1)) if x.strip()), t)
    t = re.sub(r"([.。!?！？])((?:[ \t]*\{\{(?!\s*(?:MATRIX|TABLE|比较表)\s*\}\})[^{}]+\}\})+)", lambda m: m.group(2) + m.group(1), t)
    return t
NUM = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s?%)?")
LIMIT = re.compile(r"\b(however|but|limit\w*|only|cannot|can not|fail\w*|does not|do not|not (?:yet )?(?:address|consider|scale|handle|support|generalize)|"
                   r"restricted|assum\w+|requir\w+|expensive|costly|quadratic\w*|(?:must|has to|have to|need to|needs to) be (?:chosen|set|tuned|specified|selected)|per[- ]task|for each task|hand-?(?:crafted|designed|tuned)|manual\w*|"
                   r"fixed (?:pattern|length|maximum|window|size)|(?:is|are) fixed|does not adapt|not adapt\w*|approximation error|error-prone|sensitive|unstable|lack\w*|remain\w* (?:open|unclear|challenging)|"
                   r"drawback|weakness|bottleneck|struggle\w*|degrad\w+|suffer\w*|ignore\w*|neglect\w*)\b|局限|不足|无法|难以|仅|只能|只研究|只考虑|仅研究|依赖|代价|未能|尚未|未涉及|缺乏|瓶颈|下降|超过.{0,6}时", re.I)
METHOD = re.compile(r"\b(we (?:propose|present|introduce|develop|design)|this (?:paper|work) (?:proposes|presents|introduces)|our (?:method|approach|model))\b|本文提出|我们提出", re.I)
RESULT = re.compile(r"\b(outperform\w*|achiev\w+|improv\w+|reduc\w+|state-of-the-art|accuracy|speed-?up|faster|better than|surpass\w*)\b|提升|优于|达到|降低", re.I)
OWN = re.compile(r"\b(we|our|ours|this (?:paper|work|study))\b|本文|我们|本研究", re.I)
BOILER = re.compile(r"(has (?:attracted|received|gained) (?:much|increasing|considerable|wide|great) attention|in recent years,? .{0,40}(?:has|have) (?:become|attracted)|"
                    r"plays? an? (?:important|vital|key|crucial) role|with the (?:rapid )?development of|is a hot (?:topic|research)|is of great (?:significance|importance)|"
                    r"受到了?(?:越来越多|广泛|学术界)的?关注|近年来.{0,20}(?:成为|受到)|具有重要(?:的)?(?:意义|价值)|研究热点)", re.I)
PARTS = OrderedDict([("background", r"introduction|background|motivation|引言|背景|研究背景"), ("related", r"related work|prior work|literature|相关工作|研究现状|文献综述"),
                     ("gap", r"gap|challenge|limitation|problem statement|open problem|研究空白|不足|挑战|问题"), ("contributions", r"contribution|our work|this paper|贡献|本文工作|主要工作")])
LIB_EXT = (".bib", ".ris", ".enw", ".nbib", ".csl", ".json", ".jsonl", ".txt", ".md", ".xml", ".csv")


def wd():
    return os.path.join(WORK, "intro")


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


def sents(text):
    if text and re.search(r"^\s*#{1,6}\s", text, re.M):  # Markdown headings are their own units, not glued to the next sentence
        out, buf = [], []
        for line in text.split("\n"):
            hm = re.match(r"^\s*#{1,6}\s+(.*)", line)
            if hm:
                out += sents("\n".join(buf))
                buf = []
                if hm.group(1).strip():
                    out.append(hm.group(1).strip())
            else:
                buf.append(re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line))
        return out + sents("\n".join(buf))
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    mk = M.find_markers(text)
    return [text[a:b].strip() for a, b in M.split_sentences(text, mk) if text[a:b].strip()]


def pdf_text(path):
    try:
        import fitz  # type: ignore
        return "\n".join(p.get_text() for p in fitz.open(path))
    except Exception:
        pass
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", "replace")
    return ""


def doc_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return pdf_text(path)
    if ext == ".docx":
        try:
            return "\n".join(b["text"] for b in M.Docx(path).blocks())
        except Exception:
            return ""
    return M.read_text_file(path)


def json_items(path):
    """Related-work JSON (list of papers with any keys) -> [(record, extra card text {field: text})]"""
    try:
        d = json.loads(M.read_text_file(path))
    except Exception:
        return []
    items = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list) and v and isinstance(v[0], dict)), []) if isinstance(d, dict) else []
    out = []
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        r = B.rec_from_json(it, os.path.basename(path), i)
        if not r:
            continue
        extra = OrderedDict()
        for k, v in it.items():
            if isinstance(v, str) and len(v) > (6 if CJK.search(v) else 25) and k.lower() not in ("title", "abstract", "url", "doi", "journal", "venue", "container-title", "id", "key"):
                extra[k] = v
            elif isinstance(v, list) and v and all(isinstance(x, str) for x in v) and k.lower() not in ("author", "authors", "keywords"):
                extra[k] = " ".join(x if x.rstrip().endswith((".", "。")) else x + "." for x in v)
        out.append((r, extra))
    return out


def classify_inputs(inp, case_path):
    lib, pdfs, own, notes = [], [], [], []
    global drafts
    drafts = []
    for root, _d, fs in os.walk(inp):
        for f in sorted(fs):
            p = os.path.join(root, f)
            if os.path.abspath(p) == os.path.abspath(case_path or "") or f == "task.md" or f.startswith("."):
                continue
            b = f.lower()
            ext = os.path.splitext(b)[1]
            if re.search(r"draft|草稿|初稿|待修改", b) and ext in (".md", ".txt", ".tex", ".docx"):
                own.append(p)
                drafts.append(p)
                continue
            if ext == ".pdf":
                (own if re.search(r"own|our|draft|manuscript|本文|我们|稿", b) else pdfs).append(p)
            elif ext in (".bib", ".ris", ".enw", ".nbib", ".csl"):
                lib.append(p)
            elif re.search(r"related|librar|refer|corpus|papers|literature|bib|cited|文献|参考|相关", b):
                lib.append(p)
            elif re.search(r"note|summar|review|reading|笔记|摘记", b) and not re.search(r"own|our|本文|我们", b):
                notes.append(p)
            else:
                own.append(p)
    return lib, pdfs, own, notes


def target_lang(task):
    """Language of the text to write: an explicit instruction ('用英文撰写', 'in Chinese') wins over the language of the task text."""
    t = task or ""
    en = re.search(r"(?:用|以|使用|写成|撰写|输出|语言[:：为]?\s*)\s*(?:英文|英语)|(?:英文|英语)(?:撰写|写作|稿|引言|论文|版本)|in English|English (?:introduction|text|manuscript|version)|language\W{0,3}(?:en|english)\b", t, re.I)
    zh = re.search(r"(?:用|以|使用|写成|撰写|输出|语言[:：为]?\s*)\s*(?:中文|汉语)|(?:中文)(?:撰写|写作|稿|引言|论文|版本)|[（(]中文[)）]|in Chinese|Chinese (?:introduction|text|manuscript|version)|language\W{0,3}(?:zh|chinese)\b", t, re.I)
    if en and not zh:
        return "en"
    if zh and not en:
        return "zh"
    return "zh" if len(CJK.findall(t)) > 20 else "en"


def target_style(task, lang):
    """Citation style from the task; a bare 'numeric' / 'author-year' follows the target language (IEEE / APA for English)."""
    t = task or ""
    sty = S.guess_style(t)
    if sty == "gbt7714-numeric" and re.search(r"numeric (?:result|value|data)", t, re.I) and not re.search(r"gb\s*/?\s*t|国标|顺序编码|numbered|numeric (?:citation|style|reference)", t, re.I):
        sty = None
    if sty and sty.startswith("gbt7714") and lang == "en" and not re.search(r"gb\s*/?\s*t\s*7714|国标|gb7714|顺序编码|著者.?出版年", t, re.I):
        sty = "ieee" if sty.endswith("numeric") else "apa7"
    if not sty and re.search(r"author.?year|著者.?出版年|作者.?年|harvard", t, re.I):
        sty = "gbt7714-authoryear" if lang == "zh" else "apa7"
    return sty or ("gbt7714-numeric" if lang == "zh" else "ieee")


def cmd_load(a):
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    task = C.case_task(case) if case_path else ""
    _tm = getattr(a, "task_md", None) or os.path.join(a.input, "task.md")
    task_md_extra = ""
    if os.path.isfile(_tm):  # a case-specific task.md (not the generic topic statement for Skill authors) is part of the task
        _md = open(_tm, encoding="utf-8", errors="replace").read()
        if _md.strip() and not C.GENERIC_TASK_MD_RE.search(_md):
            task_md_extra = _md[:6000]
            task = (task + "\n" + task_md_extra).strip()
    lib_files, pdfs, own_files, note_files = classify_inputs(a.input, case_path)
    problems, recs, extras = [], [], {}
    for p in lib_files:
        if p.lower().endswith((".json", ".jsonl")):
            items = json_items(p)
            if items:
                for r, ex in items:
                    recs.append(r)
                    extras[id(r)] = ex
                continue
        try:
            kind, rr = B.parse_file(p)
            if not rr:
                problems.append("PROBLEM %s: no records recognised" % os.path.relpath(p, a.input))
                own_files.append(p)
            recs += rr
        except Exception as e:
            problems.append("PROBLEM %s unreadable (%s)" % (p, e))
    used = set()
    for r in recs:
        k = re.sub(r"[^\w\-:.]", "", r.get("key") or "")
        if not k or k in used:
            fa = re.sub(r"[^a-z]", "", B.fold(B.surname((r.get("authors") or ["ref"])[0]))) or "ref"
            k0, n = "%s%s" % (fa, r.get("year") or ""), 1
            k = k0
            while k in used:
                n += 1
                k = "%s_%d" % (k0, n)
        r["id"] = k
        used.add(k)
    groups, log, reviews = D.find_duplicates([dict(r) for r in recs]) if recs else ([], [], [])
    gmap = {}
    for g in groups:
        for x in g:
            gmap[x] = g[0] if len(g) == 1 else D.canonical_of([r for r in recs if r["id"] in g])["id"]
    cards = OrderedDict()
    for r in recs:
        cid = gmap.get(r["id"], r["id"])
        c = cards.setdefault(cid, {"key": cid, "aliases": [], "record": None, "ev": OrderedDict()})
        if r["id"] != cid:
            c["aliases"].append(r["id"])
        if r["id"] == cid or c["record"] is None:
            c["record"] = {k: v for k, v in r.items() if k not in ("raw",)}
        for i, s in enumerate(sents(r.get("abstract")), 1):
            c["ev"]["%s#a%d" % (cid, i)] = {"text": s, "src": "abstract", "kind": kind_of(s)}
        for fi, (fld, txt) in enumerate((extras.get(id(r)) or {}).items()):
            pre = field_prefix(fld, fi)
            for i, s in enumerate(sents(txt), 1):
                c["ev"]["%s#%s%d" % (cid, pre, i)] = {"text": s, "src": fld, "kind": kind_of(s, fld)}
    # full texts and notes -> attach to cards by DOI / title / key mention
    def attach(path, kind_prefix):
        t = doc_text(path)
        if not t.strip():
            problems.append("NOTE %s has no text layer" % os.path.relpath(path, a.input))
            return None
        head = t[:6000].lower()
        best, bs = None, 0
        for cid, c in cards.items():
            r = c["record"]
            sc = 0
            if r.get("doi") and r["doi"].lower() in head:
                sc = 3
            elif cid.lower() in os.path.basename(path).lower() or any(x.lower() in os.path.basename(path).lower() for x in c["aliases"]):
                sc = 2.5
            elif r.get("title") and D.ntitle(r["title"])[:50] and D.ntitle(r["title"])[:50] in D.ntitle(head):
                sc = 2
            if sc > bs:
                best, bs = cid, sc
        if not best:
            return None
        ss = sents(t)
        picked = []
        for s in ss:
            if 30 < len(s) < 400 and (LIMIT.search(s) or METHOD.search(s) or RESULT.search(s) and NUM.search(s)):
                picked.append(s)
        if kind_prefix == "n":
            picked = [s for s in ss if len(s) > 15][:60]
        for i, s in enumerate(picked[:40], 1):
            cards[best]["ev"]["%s#%s%d" % (best, kind_prefix, i)] = {"text": s, "src": os.path.relpath(path, a.input), "kind": kind_of(s)}
        cards[best].setdefault("files", []).append(os.path.relpath(path, a.input))
        return best
    unmatched = []
    if not cards and pdfs:  # no library file: every related-work PDF becomes its own card
        for p in pdfs:
            t = doc_text(p)
            head = [l.strip() for l in t.splitlines() if len(l.strip()) > 8][:12]
            title = next((l for l in head if not re.search(r"arxiv|doi|journal|proceedings|vol\.|©|copyright|http", l, re.I)), os.path.basename(p))
            ym = re.search(r"(19|20)\d\d", t[:3000])
            key = re.sub(r"[^\w]", "", os.path.splitext(os.path.basename(p))[0])[:40] or "pdf%d" % len(cards)
            cards[key] = {"key": key, "aliases": [], "record": {"id": key, "key": key, "title": title[:250], "authors": [], "year": ym.group(0) if ym else "",
                                                               "type": "article", "note": "metadata guessed from the PDF first page - check"}, "ev": OrderedDict()}
            problems.append("NOTE no bibliography file: card %s built from %s (title/year guessed from the first page)" % (key, os.path.relpath(p, a.input)))
    for p in pdfs:
        if not attach(p, "f"):
            unmatched.append(p)
    for p in note_files:
        t = doc_text(p)
        # a notes file may cover several papers: split by headings naming a key or a title
        chunks = re.split(r"\n(?=#+\s|\[?@?[A-Za-z]+\d{4})", t)
        hit = False
        for ch in chunks:
            for cid, c in cards.items():
                names = [cid] + c["aliases"] + ([D.ntitle(c["record"].get("title"))[:40]] if c["record"].get("title") else [])
                if any(n and (n.lower() in ch[:300].lower() or n in D.ntitle(ch[:300])) for n in names):
                    n0 = sum(1 for k in c["ev"] if "#n" in k)
                    for i, s in enumerate([s for s in sents(ch) if len(s) > 15][:30], n0 + 1):
                        c["ev"]["%s#n%d" % (cid, i)] = {"text": s, "src": os.path.relpath(p, a.input), "kind": kind_of(s)}
                    hit = True
                    break
        if not hit:
            own_files.append(p)
    own_files += unmatched
    own = OrderedDict()
    for fi, p in enumerate(own_files, 1):
        t = doc_text(p)
        if p.lower().endswith(".json"):
            try:
                t = flat_json(json.loads(t))
            except Exception:
                pass
        if p.lower().endswith(".csv"):
            t = "\n".join(", ".join(r) + "." for r in csv.reader(M.read_text_file(p).splitlines()))
        isdraft = p in drafts
        for i, s in enumerate([s for s in sents(t) if len(s) > 8], 1):
            own["O%d#s%d" % (fi, i)] = {"text": s, "src": os.path.relpath(p, a.input), "kind": "draft" if isdraft else kind_of(s)}
    st = {"case_path": case_path, "input": a.input, "task": task, "problems": problems, "cards": cards, "own": own,
          "own_files": [os.path.relpath(p, a.input) for p in own_files],
          "drafts": [{"file": os.path.relpath(p, a.input), "text": doc_text(p)} for p in drafts], "library_files": [os.path.relpath(p, a.input) for p in lib_files],
          "dedup": [x for x in log if x["decision"] == "merge"], "dedup_reviews": reviews,
          "lang": target_lang(task)}
    st["style"] = target_style(task, st["lang"])
    jdump(st, os.path.join(wd(), "state.json"))
    print("CASE: %s" % (C.case_id(case, case_path) if case_path else "?"))
    print(("TASK (case.json + case-specific task.md):\n" if task_md_extra else "TASK (from case.json, in full; /input/task.md is the general topic statement):\n") + ((task or "")[:4000]))
    print("OUTPUT CONTRACT:\n" + "\n".join(C.contract_summary(C.find_contract(case)[0] if case else None)))
    for p in problems:
        print(p)
    print("LIBRARY %s -> %d works (%d merged duplicates) | full texts: %d | notes: %d | own materials: %s" % (
        ", ".join(st["library_files"]) or "none", len(cards), len(st["dedup"]), len(pdfs), len(note_files), ", ".join(st["own_files"]) or "none"))
    print("STYLE %s (%s)" % (st["style"], S.STYLES.get(st["style"])))
    for cid, c in cards.items():
        r = c["record"]
        kinds = Counter(v["kind"] for v in c["ev"].values())
        print("  CARD %s: %s %s. %s | evidence %d (%s)%s" % (cid, B.surname((r.get("authors") or ["?"])[0]), r.get("year") or "n.d.", (r.get("title") or "")[:70],
                                                          len(c["ev"]), ", ".join("%s %d" % kv for kv in kinds.items()), "" if c["ev"] else "  <- title only: claims about it cannot be verified"))
    ok = Counter(v["kind"] for v in own.values())
    print("OWN facts: %d sentences (%s); numbers: %d" % (len(own), ", ".join("%s %d" % kv for kv in ok.items()), sum(len(NUM.findall(v["text"])) for v in own.values())))
    print("\nNEXT: introkit.py read --cards (evidence ids KEY#a1 …), read --own (O1#s3 …), then write %s/intro.md and run introkit.py build" % wd())
    _c, fields = C.find_contract(case) if case else (None, [])
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", "partial"), ("status_reason", "draft from introkit.py load")])
    for f in fields:
        res.setdefault(f, None)
    jdump(res, os.path.join(OUT, "result.json"))
    return 0


ZH_FIELD = (("局限", "lim"), ("不足", "lim"), ("缺点", "lim"), ("结论", "fin"), ("发现", "fin"), ("贡献", "con"), ("方法", "met"),
            ("结果", "res"), ("摘要", "abs"), ("背景", "bac"), ("数据", "dat"), ("评价", "eva"))


def field_prefix(fld, idx):
    f = str(fld)
    for zh, p in ZH_FIELD:
        if zh in f:
            return p
    a = re.sub(r"[^a-z]", "", f.lower())[:3]
    return a if a else "x%d" % (idx + 1)


def flat_json(o, pre=""):
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            out.append(flat_json(v, "%s%s: " % (pre, k)))
    elif isinstance(o, list):
        for v in o:
            out.append(flat_json(v, pre))
    else:
        s = str(o)
        out.append(pre + s + ("" if s.endswith(".") else "."))
    return "\n".join(x for x in out if x)


def kind_of(s, field=""):
    f = field.lower()
    if re.search(r"limit|weak|drawback|gap|局限|不足", f) or LIMIT.search(s):
        return "limitation"
    if re.search(r"result|finding|结果|结论", f) or (RESULT.search(s) and NUM.search(s)):
        return "result"
    if re.search(r"method|approach|方法", f) or METHOD.search(s):
        return "method"
    return "context"


def cmd_read(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run introkit.py load first")
        return 1
    lines = []
    if a.own:
        for k, v in st["own"].items():
            lines.append("{%s} [%s] %s  <- %s" % (k, v["kind"], v["text"][:700], v["src"]))
    elif a.find:
        ws = [w.lower() for w in a.find.split()]
        for cid, c in st["cards"].items():
            for k, v in c["ev"].items():
                if all(w in v["text"].lower() for w in ws):
                    lines.append("{%s} %s" % (k, v["text"][:700]))
        for k, v in st["own"].items():
            if all(w in v["text"].lower() for w in ws):
                lines.append("{%s} %s" % (k, v["text"][:700]))
    else:
        want = set(a.cards.split(",")) if isinstance(a.cards, str) and a.cards not in ("", "all") else None
        for cid, c in st["cards"].items():
            if want and cid not in want and not (set(c["aliases"]) & want):
                continue
            r = c["record"]
            lines.append("\n== %s%s | %s | %s %s%s" % (cid, (" (= %s)" % ", ".join(c["aliases"])) if c["aliases"] else "", "; ".join((r.get("authors") or [])[:3]),
                                                     r.get("container") or "", r.get("year") or "", (" | doi:" + r["doi"]) if r.get("doi") else ""))
            lines.append("   title: %s" % r.get("title"))
            for k, v in c["ev"].items():
                lines.append("   {%s} [%s] %s" % (k, v["kind"], v["text"][:700]))
    per = a.part_lines
    part = max(1, a.part)
    chunk = lines[(part - 1) * per: part * per]
    print("\n".join(chunk))
    if len(lines) > part * per:
        print("\n-- next: read ... --part %d" % (part + 1))
    return 0


# ============================================================== build
def cite_keys(m):
    if m.group(1):
        return [k.strip().lstrip("@").split(",")[0].strip() for k in re.split(r"[;,]\s*", m.group(1)) if k.strip()]
    return [k.strip() for k in m.group(2).split(",") if k.strip()]


def cmd_build(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run introkit.py load first")
        return 1
    case_path = st.get("case_path")
    case = C.load_case(case_path)[0] if case_path else {}
    plan = jload(os.path.join(wd(), "plan.json"), {}) or {}
    parts = sorted(glob.glob(os.path.join(wd(), "intro*.md")))
    checks, reviews = [], []
    if not parts:
        checks.append("CHECK no %s/intro.md" % wd())
    src = normalize_anchors("\n\n".join(open(p, encoding="utf-8").read().strip() for p in parts))
    cards = st["cards"]
    alias = {}
    for cid, c in cards.items():
        alias[cid] = cid
        for x in c["aliases"]:
            alias[x] = cid
    ev = {}
    for cid, c in cards.items():
        for k, v in c["ev"].items():
            ev[k] = dict(v, work=cid)
    for k, v in st["own"].items():
        ev[k] = dict(v, work="OWN")
    style = plan.get("style") or st["style"]
    if style not in S.STYLES:
        style = "ieee"
    numeric = style in S.NUMERIC
    # sections by heading
    section = "background"
    sec_of = []
    blocks = re.split(r"\n\s*\n", src)
    emap, order, cited_all = [], [], []
    part_seen = Counter()
    levels = [len(m.group(1)) for m in re.finditer(r"^(#{1,4})\s", src, re.M)]
    top = min(levels) if levels else 1
    if levels.count(top) == 1 and any(l > top for l in levels):  # '# 引言' title over '## 3 研究空白' parts
        top = min(l for l in levels if l > top)
    matrix_at = None
    for bi, blk in enumerate(blocks):
        if MATRIX_PH.fullmatch(blk.strip()):
            matrix_at = matrix_at or section
            continue
        hm = re.match(r"^(#{1,4})\s+(.*)", blk.strip())
        if hm:
            title = hm.group(2)
            sub = len(hm.group(1)) > top  # a sub-heading ('### Limitations of hashing') must not move the text into another part
            for p, rx in PARTS.items():
                if re.search(rx, title, re.I) and not (sub and p in ("gap", "background")):
                    section = p
                    break
            part_seen[section] += 1
            continue
        part_seen[section] += 0
        items = [re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", x) for x in re.split(r"\n(?=\s*(?:[-*+]|\d+[.)])\s)", blk.strip())]
        for s in [y for x in items for y in sents(x)] if not blk.strip().startswith("|") else []:
            keys = []
            for m in CITE_MD.finditer(s):
                keys += cite_keys(m)
            anchors = [m.group(1) for m in ANCHOR.finditer(s)]
            plain = re.sub(r"\s+([.,;:!?，。；：！？）)])", r"\1", re.sub(r"[ \t]{2,}", " ", ANCHOR.sub("", CITE_MD.sub("", s)))).strip()
            bad = [k for k in keys if k not in alias]
            for k in bad:
                checks.append("CHECK unknown citation key '%s' in: \"%s\" (only library works can be cited)" % (k, plain[:90]))
            works = [alias[k] for k in keys if k in alias]
            for k in works:
                if k not in order:
                    order.append(k)
            cited_all += works
            badanch = [x for x in anchors if x not in ev and x not in ("JUDGE", "判断")]
            for x in badanch:
                checks.append("CHECK unknown evidence id {{%s}}" % x)
            for x in anchors:
                if x in ev and ev[x]["work"] == "OWN" and ev[x]["kind"] == "draft":
                    checks.append("CHECK {{%s}} is a sentence of the draft being revised, not evidence" % x)
            own_anch = [x for x in anchors if x in ev and ev[x]["work"] == "OWN" and ev[x]["kind"] != "draft"]
            work_anch = [x for x in anchors if x in ev and ev[x]["work"] != "OWN"]
            judge = any(x in ("JUDGE", "判断") for x in anchors)
            row = OrderedDict([("section", section), ("sentence", plain), ("cites", works), ("evidence", [OrderedDict([("id", x), ("work", ev[x]["work"]), ("quote", ev[x]["text"]), ("source", ev[x]["src"])]) for x in anchors if x in ev]),
                               ("author_judgment", judge), ("issues", [])])
            if works and not work_anch and not judge:
                row["issues"].append("claim about cited work(s) without evidence")
                reviews.append("REVIEW claim about %s has no evidence anchor (add {{%s#a1}}-style ids from read --cards, or {{JUDGE}} for your own assessment): \"%s\"" % (
                    ", ".join(works), works[0], plain[:100]))
            for x in work_anch:
                if ev[x]["work"] not in works:
                    row["issues"].append("evidence %s belongs to %s, not cited here" % (x, ev[x]["work"]))
                    reviews.append("REVIEW evidence {{%s}} is from %s, which this sentence does not cite: \"%s\"" % (x, ev[x]["work"], plain[:80]))
            _np = re.sub(r"(?:Table|Tab\.|Figure|Fig\.|Section|Sec\.|Eq\.|Equation|Appendix|图|表|式|第)\s*\(?\d+(?:\.\d+)?\)?|(?<=[A-Za-z]-)\d+|\b[A-Z][A-Za-z]*\d+[A-Za-z\d]*\b", " ", plain)
            nums = [t for t in NUM.findall(_np) if not re.fullmatch(r"(19|20)\d\d", t) and not re.fullmatch(r"[0-3]", re.sub(r"[,%\s]", "", t))]
            _own = bool(OWN.search(plain) or own_anch or section == "contributions")
            if nums and works and _own:  # comparison of this paper with cited work: either source may hold the number
                pool = " ".join(v["text"] for k, v in ev.items() if v["work"] in works or (v["work"] == "OWN" and v["kind"] != "draft"))
                for t in [t for t in nums if not num_in(t, pool)]:
                    checks.append("CHECK number %s is neither in the cited evidence nor in the paper's own materials: \"%s\"" % (t, plain[:100]))
                    row["issues"].append("number %s without source" % t)
            elif nums:
                if works and not _own:
                    pool = " ".join(v["text"] for k, v in ev.items() if v["work"] in works) + " " + " ".join(json.dumps({k2: v2 for k2, v2 in cards[w]["record"].items() if k2 in ("title", "year", "container", "note")}, ensure_ascii=False) for w in works)
                    miss = [t for t in nums if not num_in(t, pool)]
                    for t in miss:
                        checks.append("CHECK number %s is not in the evidence of %s: \"%s\"" % (t, ", ".join(works), plain[:100]))
                        row["issues"].append("number %s not in cited evidence" % t)
                else:
                    pool = " ".join(v["text"] for v in st["own"].values() if v["kind"] != "draft")
                    miss = [t for t in nums if not num_in(t, pool)]
                    for t in miss:
                        checks.append("CHECK number %s is not in the paper's own materials: \"%s\"" % (t, plain[:100]))
                        row["issues"].append("number %s not in own materials" % t)
            if section == "contributions" and OWN.search(plain) and not own_anch and not works and len(plain) > 30:
                reviews.append("REVIEW contribution without evidence from the paper's own materials (add {{O1#s3}}-style ids): \"%s\"" % plain[:100])
                row["issues"].append("contribution without own evidence")
            if section == "gap" and not (work_anch and any(ev[x]["kind"] == "limitation" for x in work_anch)) and not judge and len(plain) > 30:
                row["issues"].append("gap sentence not derived from a cited limitation")
            if BOILER.search(plain):
                reviews.append("REVIEW boilerplate background ('%s') - state the concrete problem and constraint instead" % BOILER.search(plain).group(0))
            emap.append(row)
    task = st.get("task") or ""
    want = [p for p, rx in (("background", r"introduction|background|引言|背景"), ("related", r"related work|相关工作|研究现状"),
                            ("gap", r"\bgap\b|空白|不足"), ("contributions", r"contribution|贡献")) if re.search(rx, task, re.I)]
    if re.search(r"introduction|引言", task, re.I) and not re.search(r"related work only|只写相关工作", task, re.I):
        want = ["background", "related", "gap", "contributions"]
    for p in plan.get("parts") or want or ["background", "related", "gap", "contributions"]:
        if p not in part_seen:
            reviews.append("REVIEW part '%s' missing (no heading matching %s)" % (p, PARTS[p]))
    gap_rows = [r for r in emap if r["section"] == "gap"]
    if gap_rows and all("gap sentence not derived from a cited limitation" in r["issues"] for r in gap_rows):
        reviews.append("REVIEW the research gap is not tied to a limitation of a cited work - anchor it to limitation evidence (kind=limitation) of the works you cite")
    rel = [r for r in emap if r["section"] == "related"]
    if rel:
        single = sum(1 for r in rel if len(set(r["cites"])) == 1)
        starts = sum(1 for r in rel if re.match(r"^[A-Z][a-z]+ (?:et al\.|and [A-Z])", r["sentence"]))
        if starts >= 3 and starts >= 0.6 * len(rel):
            reviews.append("REVIEW related work reads as a paper-by-paper list (%d of %d sentences start with an author name) - group by problem/method and compare on shared dimensions" % (starts, len(rel)))
        groups = plan.get("groups") or []
        if not groups:
            reviews.append("REVIEW no grouping given: add plan.json 'groups' [{name, dimension, works, basis}] so the related-work organisation is explicit")
        for g in groups:
            gw = [alias.get(k, k) for k in g.get("works", [])]
            if len(gw) < 2:
                reviews.append("REVIEW group '%s' has fewer than 2 works" % g.get("name"))
            missing = [k for k in gw if k not in cited_all]
            if missing:
                reviews.append("REVIEW group '%s' lists works not cited in the text: %s" % (g.get("name"), ", ".join(missing)))
    uncited = [k for k in cards if k not in cited_all]
    if uncited and plan.get("coverage", True):
        reviews.append("REVIEW %d library work(s) not cited: %s -- cite them or list them in plan.json 'not_cited' with a reason" % (len(uncited), ", ".join(uncited[:12]))) if not set(uncited) <= set((plan.get("not_cited") or {}).keys() if isinstance(plan.get("not_cited"), dict) else plan.get("not_cited") or []) else None
    # render
    num = {k: i for i, k in enumerate(order, 1)}
    recs = {k: dict(cards[k]["record"], id=k, key=k) for k in order}
    if not numeric:
        lab = {}
        for k in order:
            n, y = S.authoryear_label(recs[k], style)
            lab.setdefault((n, y), []).append(k)
        for (_n, _y), ks in lab.items():
            if len(ks) > 1:
                for i, k in enumerate(sorted(ks, key=lambda k: D.ntitle(recs[k].get("title")))):
                    recs[k]["year_suffix"] = chr(97 + i)

    def render_cite(m, tex=False):
        ks = [alias[k] for k in cite_keys(m) if k in alias]
        if not ks:
            return m.group(0)
        if tex:
            return "\\cite{%s}" % ",".join(ks)
        if numeric:
            return S.intext([num[k] for k in ks], style)
        return S.intext([recs[k] for k in ks], style)
    body = ANCHOR.sub("", src)
    if matrix_at:
        tbl, tmiss = matrix_table(plan, alias, order, cards, st.get("lang"))
        body = MATRIX_PH.sub(lambda _m: tbl, body, count=1)
        body = MATRIX_PH.sub("", body)
        if tmiss:
            reviews.append("REVIEW comparison table: matrix rows for works not cited in the text were left out: %s" % ", ".join(tmiss))
    elif (plan.get("matrix") or {}).get("rows") and any(r["section"] == "related" for r in emap) and not re.search(r"^\s*\|.*\|\s*$", src, re.M):
        reviews.append("REVIEW related work has no comparison table in the text: put a line {{MATRIX}} where Table 1 should appear (built from plan.json 'matrix')")
    md = CITE_MD.sub(lambda m: render_cite(m), body)
    md = re.sub(r"[ \t]+([.,;:])", r"\1", md)
    md = re.sub(r"  +", " ", md)
    reflist = []
    keys_sorted = order if numeric else sorted(order, key=lambda k: (0 if recs[k].get("lang") == "zh" else 1, B.fold(B.surname((recs[k].get("authors") or ["~"])[0])), recs[k].get("year") or ""))
    for k in keys_sorted:
        txt, miss = S.format_ref(recs[k], style)
        if miss:
            reviews.append("REVIEW reference %s lacks %s (left blank, not invented)" % (k, ", ".join(miss)))
        reflist.append((k, ("[%d] " % num[k]) if numeric else "", txt))
    head = "参考文献" if st.get("lang") == "zh" else "References"
    md_full = md.strip() + "\n\n## %s\n\n" % head + "\n".join("%s%s" % (n, t) for _k, n, t in reflist) + "\n"
    os.makedirs(OUT, exist_ok=True)
    name = plan.get("output_name") or "introduction"
    out_files = {}
    p = os.path.join(OUT, name + ".md")
    open(p, "w", encoding="utf-8").write(md_full)
    out_files["md"] = p
    bl = M.md_to_blocks(md_full)
    M.write_min_docx(os.path.join(OUT, name + ".docx"), bl)
    out_files["docx"] = os.path.join(OUT, name + ".docx")
    _pdf = M.write_preview_pdf(os.path.join(OUT, name + ".pdf"), bl, out_files["docx"])
    if _pdf:
        out_files["pdf"] = _pdf
        _png = C.png_preview(_pdf, OUT)
        if _png:
            out_files["preview_png"] = _png[0]
    if plan.get("latex") or re.search(r"latex|\.tex|overleaf", st.get("task") or "", re.I):
        tex = CITE_MD.sub(lambda m: render_cite(m, tex=True), body)
        tex = re.sub(r"^###\s+(.*)$", r"\\subsection{\1}", tex, flags=re.M)
        tex = re.sub(r"^##?\s+(.*)$", r"\\section{\1}", tex, flags=re.M)
        open(os.path.join(OUT, name + ".tex"), "w", encoding="utf-8").write(tex.replace("%", "\\%") + "\n")
        open(os.path.join(OUT, "references.bib"), "w", encoding="utf-8").write(B.to_bibtex([recs[k] for k in order]))
        out_files["tex"] = os.path.join(OUT, name + ".tex")
    open(os.path.join(OUT, "references_%s.txt" % style), "w", encoding="utf-8").write("\n".join("%s%s" % (n, t) for _k, n, t in reflist) + "\n")
    with open(os.path.join(OUT, "evidence_map.jsonl"), "w", encoding="utf-8") as fh:
        for r in emap:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    # related-work matrix
    mx = plan.get("matrix") or {}
    dims = mx.get("dimensions") or sorted({g.get("dimension") for g in plan.get("groups") or [] if g.get("dimension")})
    rows = mx.get("rows") or {}
    with open(os.path.join(OUT, "related_work_matrix.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["work", "reference", "group"] + list(dims) + ["evidence_used"])
        for k in order:
            grp = ", ".join(g.get("name", "") for g in plan.get("groups") or [] if k in [alias.get(x, x) for x in g.get("works", [])])
            evu = sorted({e["id"] for r in emap for e in r["evidence"] if e["work"] == k})
            w.writerow([k, S.format_ref(recs[k], style)[0], grp] + [(rows.get(k) or {}).get(d, "") for d in dims] + ["; ".join(evu)])
    draft_cmp = []
    for d in st.get("drafts") or []:
        dk = []
        for m in CITE_MD.finditer(d["text"]):
            dk += cite_keys(m)
        removed = sorted(set(dk) - set(cited_all) - {k for k in dk if alias.get(k) in cited_all})
        added = sorted(set(cited_all) - {alias.get(k, k) for k in dk})
        not_in_lib = sorted(k for k in set(dk) if k not in alias)
        import difflib
        a_s = [x for x in sents(ANCHOR.sub("", d["text"])) if not x.startswith("#")]
        b_s = [r["sentence"] for r in emap]
        ops = []
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a_s, b_s, autojunk=False).get_opcodes():
            if tag != "equal":
                ops.append(OrderedDict([("type", tag), ("draft", " ".join(a_s[i1:i2])[:800]), ("revised", " ".join(b_s[j1:j2])[:800])]))
        draft_cmp.append(OrderedDict([("draft", d["file"]), ("citations_removed", removed), ("citations_added", added), ("draft_citations_not_in_library", not_in_lib), ("edits", ops)]))
        for k in not_in_lib:
            if k in [x for r in emap for x in r["cites"]]:
                checks.append("CHECK draft citation %s is not in the library but still cited" % k)
    if draft_cmp:
        jdump(draft_cmp, os.path.join(OUT, "changes_vs_draft.json"))
        with open(os.path.join(OUT, "changes_vs_draft.md"), "w", encoding="utf-8") as fh:
            for d in draft_cmp:
                fh.write("# Changes vs `%s`\n\n- citations removed: %s\n- citations added: %s\n- draft citations not in the library: %s\n\n" % (
                    d["draft"], ", ".join(d["citations_removed"]) or "none", ", ".join(d["citations_added"]) or "none", ", ".join(d["draft_citations_not_in_library"]) or "none"))
                for i, e in enumerate(d["edits"], 1):
                    fh.write("%d. **%s**\n   - draft: %s\n   - revised: %s\n" % (i, e["type"], e["draft"] or "(none)", e["revised"] or "(removed)"))
        out_files["changes_vs_draft"] = os.path.join(OUT, "changes_vs_draft.md")
    plan["_draft_cmp"] = draft_cmp
    with open(os.path.join(OUT, "verification.md"), "w", encoding="utf-8") as fh:
        zh = st.get("lang") == "zh"
        fh.write("# %s\n\n" % ("核对表：每句的引用与证据" if zh else "Verification: every sentence, its citations and the evidence behind it"))
        fh.write("| %s | %s | %s | %s | %s |\n|-|-|-|-|-|\n" % (("部分", "句子", "引用", "证据原句（来源）", "问题") if zh else ("part", "sentence", "cites", "evidence (source)", "issues")))
        cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ")  # noqa: E731
        for r in emap:
            evs = "<br>".join("%s: \"%s\" (%s)" % (e["id"], cell(e["quote"])[:200], e["source"]) for e in r["evidence"]) or ("author judgment" if r["author_judgment"] else "")
            fh.write("| %s | %s | %s | %s | %s |\n" % (r["section"], cell(r["sentence"])[:300], ", ".join(r["cites"]), evs, "; ".join(r["issues"])))
        gaps = [r for r in emap if r["section"] == "gap"]
        cons = [r for r in emap if r["section"] == "contributions"]
        if gaps or cons:
            fh.write("\n## %s\n\n" % ("空白 ← 已引工作的局限；贡献 ← 本文证据" if zh else "Gap <- limitations of cited work; contributions <- own evidence"))
            for r in gaps:
                fh.write("- GAP: %s\n  - from: %s\n" % (r["sentence"], "; ".join("%s \"%s\"" % (e["id"], e["quote"][:160]) for e in r["evidence"] if e["work"] != "OWN") or "(no limitation evidence)"))
            for r in cons:
                fh.write("- CONTRIBUTION: %s\n  - evidence: %s\n" % (r["sentence"], "; ".join("%s \"%s\" (%s)" % (e["id"], e["quote"][:160], e["source"]) for e in r["evidence"] if e["work"] == "OWN") or "(none)"))
    out_files["verification"] = os.path.join(OUT, "verification.md")
    contrib = [r for r in emap if r["section"] == "contributions"]
    jdump([OrderedDict([("contribution", r["sentence"]), ("evidence", [e for e in r["evidence"] if e["work"] == "OWN"]), ("issues", r["issues"])]) for r in contrib],
          os.path.join(OUT, "contribution_map.json"))
    quality = OrderedDict([("sentences", len(emap)), ("cited_works", len(order)), ("library_works", len(cards)), ("uncited", uncited),
                           ("claims_with_evidence", sum(1 for r in emap if r["cites"] and any(e["work"] in r["cites"] for e in r["evidence"]))),
                           ("claims_about_works", sum(1 for r in emap if r["cites"])), ("parts", dict(part_seen)), ("checks", checks), ("reviews", [x for x in reviews if x])])
    jdump(quality, os.path.join(OUT, "quality.json"))
    reviews = [x for x in reviews if x]
    status, reason = write_result(st, case, case_path, plan, md_full, reflist, emap, quality, out_files, checks, reviews, style)
    print("sections: %s | sentences %d | cited %d of %d library works | claims with evidence %d/%d" % (
        dict(part_seen), len(emap), len(order), len(cards), quality["claims_with_evidence"], quality["claims_about_works"]))
    for x in checks:
        print(x)
    for x in reviews[:25]:
        print(x)
    print("outputs: %s, references_%s.txt, evidence_map.jsonl, related_work_matrix.csv, contribution_map.json, quality.json" % (", ".join(os.path.relpath(v, OUT) for v in out_files.values()), style))
    print("result.json -> %s | status=%s (%s)" % (os.path.join(OUT, "result.json"), status, reason))
    return 0


POINTER = re.compile(r"^\s*(见|参见|详见|请见|see\b|refer to\b|cf\.)", re.I)
MATRIX_PH = re.compile(r"\{\{\s*(?:MATRIX|TABLE|比较表)\s*\}\}")


def matrix_table(plan, alias, order, cards, lang):
    """plan.json 'matrix' -> Markdown comparison table (cited works only, in citation order) + caption."""
    zh = lang == "zh"
    mx = plan.get("matrix") or {}
    groups = plan.get("groups") or []
    dims = list(mx.get("dimensions") or []) or [d for d in OrderedDict((g.get("dimension"), 1) for g in groups if g.get("dimension"))]
    rows = OrderedDict()
    own = None
    for k, v in (mx.get("rows") or {}).items():
        if re.fullmatch(r"(?i)this[ _-]?(work|paper)|ours?|own|本文(工作|方法)?", str(k).strip()):
            own = (k, v or {})
        else:
            rows[alias.get(k, k)] = v or {}
    missing = [k for k in rows if k not in order]
    keys = [k for k in order if k in rows]
    gname = lambda k: "; ".join(g.get("name", "") for g in groups if k in [alias.get(x, x) for x in g.get("works", [])])  # noqa: E731
    with_group = any(gname(k) for k in keys) and not any(re.search(r"group|分组|类别|路线", d, re.I) for d in dims)
    na = "未报告" if zh else "not reported"
    cell = lambda x: (re.sub(r"\s+", " ", str(x)).replace("|", "/").strip() or na) if x not in (None, "") else na  # noqa: E731

    def label(k):
        v = rows.get(k) or {}
        name = v.get("name") or v.get("method") or v.get("名称")
        if not name:
            au = (cards[k]["record"].get("authors") or [""])[0]
            sur = B.surname(au) if au else k
            name = sur + ("等" if zh else " et al.") if len(cards[k]["record"].get("authors") or []) > 1 else sur
        return "%s [@%s]" % (cell(name), k)
    dims = [d for d in dims if d not in ("name", "method", "名称")] or ["—"]
    head = ["工作" if zh else "Work"] + (["分组" if zh else "Group"] if with_group else []) + dims
    lines = ["| " + " | ".join(cell(h) for h in head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for k in keys:
        lines.append("| " + " | ".join([label(k)] + ([cell(gname(k))] if with_group else []) + [cell(rows[k].get(d)) for d in dims]) + " |")
    if own:
        lines.append("| " + " | ".join([cell(own[1].get("name") or ("本文" if zh else "This work"))] + ([""] if with_group else []) + [cell(own[1].get(d)) for d in dims]) + " |")
    cap = mx.get("caption") or (("**表 1** 相关工作在%s上的比较（各单元格依据所引文献的证据；“%s”表示来源材料中没有该信息）" % ("、".join(dims), na)) if zh else
                                ("**Table 1.** Comparison of related work on %s. Entries follow the evidence of the cited works; \"%s\" means the source material does not state it." % (", ".join(dims), na)))
    return cap + "\n\n" + "\n".join(lines), missing


def num_in(tok, pool):
    t = re.sub(r"[,\s]", "", tok).rstrip("%")
    pool2 = re.sub(r"(?<=\d),(?=\d{3})", "", pool)
    return re.search(r"(?<![\d.])%s(?![\d])" % re.escape(t), pool2) is not None


FIELD_MAP = [
    (r"intro|related|section|text|draft|manuscript|引言|相关工作|章节|正文|成稿|稿件|output|产物", "text"),
    (r"refer|bibliograph|参考文献|cite|citation|引用", "references"),
    (r"group|matrix|compar|分组|比较|对比|organ", "matrix"),
    (r"gap|空白|不足|limitation", "gap"),
    (r"contribution|贡献", "contributions"),
    (r"evidence|source|trace|map|provenance|证据|来源|对照|溯源", "evidence"),
    (r"correct|change|diff|revis|修改|更正|改动", "corrections"),
    (r"check|verif|quality|核对|检查|质量|issue", "quality"),
    (r"uncertain|不确定|manual|confirm|人工|确认|risk", "uncertainties"),
    (r"summary|stat|概要|统计", "summary"),
]


def field_key(f):
    return C.best_key(f, FIELD_MAP, broad=(FIELD_MAP[0][1],))


def write_result(st, case, case_path, plan, md_full, reflist, emap, q, out_files, checks, reviews, style):
    contract, fields = C.find_contract(case) if case else (None, [])
    specs = C.contract_specs(contract) if contract else {}
    user = dict(plan.get("fields") or {})
    rel = lambda p: os.path.relpath(p, OUT) if p else None  # noqa: E731
    uncert = list(plan.get("uncertainties") or []) + ["open check: " + c for c in checks] + st["problems"] + ["left for the author: " + r.replace("REVIEW ", "", 1) for r in reviews]
    title_only = [k for k, c in st["cards"].items() if not c["ev"] and k in [x for r in emap for x in r["cites"]]]
    if title_only:
        uncert.append("cited works with title/metadata only (no abstract or full text): %s - claims about them rest on metadata" % ", ".join(title_only))
    if not uncert:
        uncert.append("no open issue found by the checks (citation keys, evidence anchors, numbers, parts, gap, contributions)")
    vals = {"text": OrderedDict([("files", {k: rel(v) for k, v in out_files.items()}), ("text", md_full)]),
            "references": [OrderedDict([("key", k), ("number", n.strip(" []") or None), ("text", t)]) for k, n, t in reflist],
            "evidence": emap, "matrix": OrderedDict([("groups", plan.get("groups") or []), ("matrix", plan.get("matrix") or {}), ("file", "related_work_matrix.csv")]),
            "gap": [r for r in emap if r["section"] == "gap"] + list(plan.get("gap") or []),
            "contributions": [r for r in emap if r["section"] == "contributions"] + list(plan.get("contributions") or []),
            "quality": q, "uncertainties": uncert, "corrections": (plan.get("corrections") or []) + (plan.get("_draft_cmp") or []),
            "summary": OrderedDict((k, q[k]) for k in ("sentences", "cited_works", "library_works", "claims_with_evidence", "claims_about_works"))}
    status = plan.get("status")
    auto = "success" if not checks else "partial"
    if not st["cards"] and re.search(r"related work|citation|cite|reference|相关工作|引用|文献", st.get("task") or "", re.I):
        auto = "partial"
        uncert.append("material gap: the related-work library is empty, so no prior work could be cited or compared")
    if status not in ("success", "partial", "cannot_determine", "failed", "refused") or (status == "success" and auto != "success"):
        status = auto
    reason = plan.get("status_reason") or ("introduction written; %d cited works, %d/%d claims tied to evidence" % (q["cited_works"], q["claims_with_evidence"], q["claims_about_works"])
                                          if status == "success" else "%d open check(s)" % len(checks))
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", status), ("status_reason", reason)])
    for f in fields:
        if f in ("case_id", "status", "status_reason"):
            continue
        k = field_key(f)
        v = vals.get(k) if k else None
        if f in user:
            # a bare pointer ("见 evidence_map.jsonl", "see verification.md") must not replace content the build can fill itself
            if not (v not in (None, "", [], {}) and isinstance(user[f], str) and POINTER.match(user[f])):
                res[f] = user[f]
                continue
            res.setdefault("field_notes", OrderedDict())[f] = user[f]
        if v is None:
            res[f] = None
            print("contract: %s <- NOT MAPPED (give it in plan.json \"fields\")" % f)
            continue
        exp = (specs.get(f) or {}).get("type")
        if exp and not C.type_ok(v, exp):
            v = C.coerce(v, exp)
        res[f] = v
    for f, v in user.items():
        res.setdefault(f, v)
    for _pdf in glob.glob(os.path.join(OUT, "*.pdf")):
        if not glob.glob(os.path.splitext(_pdf)[0] + "_preview*.png"):
            C.png_preview(_pdf, OUT)
    _unc = [v for k, v in res.items() if re.search(r"uncertain|不确定", str(k))]
    _unc = _unc[0] if _unc and isinstance(_unc[0], list) else (locals().get("uncert") or [])
    _limits = C.split_uncertainties(_unc)

    extra = OrderedDict([("all_outputs", C.list_outputs(OUT)), ("limits", _limits), ("outputs", {k: rel(v) for k, v in out_files.items()}), ("summary", vals["summary"]), ("uncertainties", uncert),
                         ("sources", OrderedDict([("library", st["library_files"]), ("own_materials", st["own_files"])]))])
    if C.strict_schema(contract) if contract else False:
        jdump(extra, os.path.join(OUT, "result_details.json"))
    else:
        for k, v in extra.items():
            res.setdefault(k, v)
    jdump(res, os.path.join(OUT, "result.json"))
    for fn in C.contract_files(contract) if contract else []:
        ext = os.path.splitext(fn)[1].lower()
        b = os.path.basename(fn).lower()
        src = out_files.get({".md": "md", ".docx": "docx", ".tex": "tex"}.get(ext, ""), None)
        named = [(r"contribution|贡献", "contribution_map.json"), (r"matrix|compar|group|矩阵|比较|分组", "related_work_matrix.csv"),
                 (r"change|draft|diff|correct|修改|更正", "changes_vs_draft.md"), (r"verif|check|quality|核对|检查", "verification.md"),
                 (r"evidence|source|trace|map|证据|来源|对照", "evidence_map.jsonl"), (r"refer|bib|cite|文献", "references_%s.txt" % style)]
        okext = {".json": (".json", ".jsonl"), ".jsonl": (".json", ".jsonl"), ".csv": (".csv",), ".md": (".md",), ".txt": (".txt", ".md", ".csv")}
        for rx, cand in named:
            if ext in okext and os.path.splitext(cand)[1] not in okext[ext]:
                continue
            if re.search(rx, b) and os.path.exists(os.path.join(OUT, cand)):
                src = os.path.join(OUT, cand)
                break
        if ext == ".bib":
            src = os.path.join(OUT, "references.bib") if os.path.exists(os.path.join(OUT, "references.bib")) else None
        if ext == ".json" and src and src.endswith(".jsonl"):  # JSON requested: write a real JSON array
            dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
            jdump([json.loads(x) for x in open(src, encoding="utf-8") if x.strip()], dst)
            print("contract file: %s" % fn)
            continue
        if ext in (".csv", ".txt") and not src:
            src = os.path.join(OUT, "related_work_matrix.csv" if ext == ".csv" else "references_%s.txt" % style)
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
    p = sub.add_parser("read")
    p.add_argument("--cards", nargs="?", const="all", default=None)
    p.add_argument("--own", action="store_true")
    p.add_argument("--find", default=None)
    p.add_argument("--part", type=int, default=1)
    p.add_argument("--part-lines", type=int, default=150)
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
