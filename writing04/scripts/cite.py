#!/usr/bin/env python3
"""cite.py - citation management with a traceable record of every change.

  cite.py load  [--input /input] [--case /input/case.json]      discover manuscript + library, parse, dedupe, map
  cite.py read  [--part N | --block P3,P4 | --library | --suggest | --ref KEY | --find WORDS]
  cite.py build [--plan /app/work/cite/plan.json]                apply decisions, renumber, format, verify, export
  cite.py check [--online]                                       re-verify the built outputs (optional DOI lookups)

State lives in /app/work/cite/, outputs in /app/output/. Stdlib only (LibreOffice / LaTeX used for previews when present).
"""
from __future__ import annotations

import argparse
import csv
import difflib
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from citelib import bibio as B  # noqa: E402
from citelib import caseio as C  # noqa: E402
from citelib import dedup as D  # noqa: E402
from citelib import manuscript as M  # noqa: E402
from citelib import styles as S  # noqa: E402

WORK = "/app/work"
OUT = "/app/output"
PH = re.compile("\ue000(\\d+)\ue001")
OWN = re.compile(r"\b(we|our|ours|us|this (paper|work|study|article|thesis)|here(in)?|in this (paper|work|study))\b|本文|我们|本研究|笔者|本课题", re.I)
CUE = re.compile(r"(studies have|has been (shown|reported|demonstrated|proposed|widely|extensively)|have been (shown|reported|proposed|developed|widely)|"
                 r"previous(ly)? (work|stud|research|report)|prior (work|stud)|it is (well[- ])?known|widely (used|adopted|applied|studied|recognized)|"
                 r"recent(ly)? (advances|work|stud|years|research)|state[- ]of[- ]the[- ]art|according to|reported (that|by|in)|"
                 r"(was|were|is|are) (first )?(proposed|introduced|developed|reported|found|shown|observed|demonstrated) (by|in)|"
                 r"(several|many|some|numerous|a number of|various|most) (studies|works|authors|researchers|methods|approaches)|"
                 r"(was|were) (proposed|introduced|developed) (to|for)|achieved state[- ]of[- ]the[- ]art|compared (with|to) (earlier|previous|existing|prior|traditional|conventional)|"
                 r"(earlier|previous|existing|prior|traditional|conventional) (methods|approaches|models|work)|has (attracted|received|gained)|have (attracted|received|gained)|in contrast to|compared (with|to) (previous|existing|prior)|"
                 r"研究(表明|发现|显示|指出)|被(提出|证明|报道|发现|广泛)|已有(研究|工作|文献)|有(研究|学者)|相关(研究|工作|文献)|据报道|被广泛|广泛(应用|使用|关注|研究)|近年来|已被证明|"
                 r"提出了|学者|文献\s*\[|普遍认为|大量研究|许多研究|已经证明|前人|现有(方法|研究|工作))", re.I)
NUMCLAIM = re.compile(r"\d+(\.\d+)?\s*(%|％|percent|倍|fold|times|mg|kg|nm|μm|um|mm|cm|km|°C|K\b|eV|mA|V\b|W\b|Hz|GHz|dB|ppm|s\b|ms|h\b|年|万|亿)", re.I)
STOPW = set("""a an the of and or for in on to with by from at via using as is are was were be been being this that these those it its
which who whom whose than then there their they them such into over under between within without about after before during can could may might
will would should shall also both each other more most less least very much many some any all not no nor only same so too has have had do does did
we our us i you he she his her based new use used approach method methods results result paper study work show shows shown propose proposed
model models data et al fig figure table tab eq section 的 了 和 与 及 在 是 对 为 中 等 并 将 其 该 本 一 种 了 而 以 及其 进行 研究 方法 结果""".split())


def wd():
    return os.path.join(WORK, "cite")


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


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def toks(s):
    s = B.fold(s or "")
    out = [w for w in re.findall(r"[a-z][a-z0-9\-]{1,}|\d+(?:\.\d+)?", s) if w not in STOPW and len(w) > 2 or re.match(r"\d", w)]
    for seg in re.findall(r"[\u3400-\u9fff]+", s):
        out += [seg[i:i + 2] for i in range(len(seg) - 1) if seg[i:i + 2] not in STOPW]
    return out


def stem(w):
    for suf in ("ations", "ation", "ings", "ing", "ers", "er", "ies", "es", "s", "ed", "al", "ly"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[:-len(suf)]
    return w


# ============================================================== discovery
MS_EXT = (".docx", ".tex", ".md", ".markdown", ".txt", ".ltx")
LIB_EXT = (".bib", ".bibtex", ".ris", ".enw", ".nbib", ".json", ".jsonl", ".txt", ".csl", ".xml")
ROLE_MS = re.compile(r"manuscript|draft|paper|article|稿|正文|论文|document|doc|text|tex|main|source", re.I)
ROLE_LIB = re.compile(r"librar|bib|ris|refer|citation|endnote|zotero|cnki|文献|题录|参考|database|export|records", re.I)


def list_inputs(inp, case_path):
    files = []
    for root, _dirs, fs in os.walk(inp):
        for f in sorted(fs):
            p = os.path.join(root, f)
            if os.path.abspath(p) == os.path.abspath(case_path or ""):
                continue
            if f.startswith(".") or f == "task.md":
                continue
            files.append(p)
    return files


def role_hints(case, case_path, inp):
    """{abs path: role words from the case.json key path}"""
    hints = {}
    base = os.path.dirname(os.path.abspath(case_path)) if case_path else inp

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, path + "/" + str(k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, path)
                if isinstance(v, dict):
                    nm = " ".join(str(v.get(k, "")) for k in ("role", "type", "kind", "name", "description", "label"))
                    p = v.get("path") or v.get("file") or v.get("filename")
                    if isinstance(p, str):
                        for cand in (p, os.path.join(base, p), os.path.join(inp, p), os.path.join(inp, os.path.basename(p))):
                            if os.path.isfile(cand):
                                hints[os.path.abspath(cand)] = hints.get(os.path.abspath(cand), "") + " " + nm + " " + path
        elif isinstance(o, str) and len(o) < 400:
            for cand in (o, os.path.join(base, o), os.path.join(inp, o), os.path.join(inp, os.path.basename(o))):
                if re.search(r"\.\w{2,6}$", o) and os.path.isfile(cand):
                    hints[os.path.abspath(cand)] = hints.get(os.path.abspath(cand), "") + " " + path
    if isinstance(case, dict):
        walk(case, "")
    return hints


def classify(files, hints):
    ms, libs, pdfs, other = [], [], [], []
    for p in files:
        ext = os.path.splitext(p)[1].lower()
        h = hints.get(os.path.abspath(p), "")
        if ext == ".pdf":
            pdfs.append(p)
            continue
        if ext in (".bib", ".bibtex", ".ris", ".enw", ".nbib", ".csl"):
            libs.append(p)
            continue
        if ext in (".docx", ".tex", ".ltx"):
            if ROLE_LIB.search(h) and not ROLE_MS.search(h) and ext != ".tex":
                libs.append(p)
            else:
                ms.append(p)
            continue
        if ext in (".json", ".jsonl"):
            libs.append(p)  # verified below by parsing
            continue
        if ext in (".md", ".markdown", ".txt", ".xml"):
            txt = M.read_text_file(p)[:200000]
            kind = B.sniff(p, txt)
            paras = [x for x in re.split(r"\n\s*\n", txt) if len(x.strip()) > 200 and not re.match(r"^\s*(\[\d+\]|\d+\.)", x)]
            if ROLE_MS.search(h) and not ROLE_LIB.search(h):
                ms.append(p)
            elif ROLE_LIB.search(h) and not ROLE_MS.search(h):
                libs.append(p)
            elif kind in ("ris", "enw", "nbib", "bib", "labeled"):
                libs.append(p)
            elif len(paras) >= 2 or re.search(r"^#{1,3}\s", txt, re.M):
                ms.append(p)
            else:
                libs.append(p)
            continue
        other.append(p)
    return ms, libs, pdfs, other


def pdf_text(path, limit=60000):
    try:
        import fitz  # type: ignore
        d = fitz.open(path)
        t = "\n".join(pg.get_text() for pg in d)
        return t[:limit]
    except Exception:
        pass
    if shutil.which("pdftotext"):
        try:
            r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60)
            return r.stdout.decode("utf-8", "replace")[:limit]
        except Exception:
            pass
    return ""


# ============================================================== load
def cmd_load(a):
    case_path = a.case if os.path.isfile(a.case) else None
    case = C.load_case(case_path)[0] if case_path else {}
    task = C.case_task(case) if case_path else ""
    files = list_inputs(a.input, case_path)
    hints = role_hints(case, case_path, a.input)
    ms_files, lib_files, pdfs, other = classify(files, hints)
    problems = []
    # manuscript: the largest candidate wins; others are reported
    ms_files.sort(key=lambda p: (-(os.path.splitext(p)[1].lower() in (".docx", ".tex")), -os.path.getsize(p)))
    ms = None
    if a.manuscript:
        ms_files = [a.manuscript] + [x for x in ms_files if x != a.manuscript]
    for p in ms_files:
        try:
            ms = M.load(p)
            break
        except Exception as e:
            problems.append("PROBLEM manuscript %s could not be parsed (%s)" % (p, e))
    if ms is None:
        problems.append("PROBLEM no manuscript found under %s (looked for .docx/.tex/.md/.txt)" % a.input)
    blocks = M.mark_sections(ms["blocks"]) if ms else []
    # library
    recs, lib_info = [], []
    for p in lib_files:
        try:
            kind, rr = B.parse_file(p)
        except Exception as e:
            problems.append("PROBLEM library %s unreadable (%s)" % (p, e))
            continue
        if not rr:
            if p.endswith((".json", ".jsonl", ".xml")):
                other.append(p)
                continue
            problems.append("PROBLEM library %s: no records recognised (format %s)" % (os.path.basename(p), kind))
        lib_info.append({"file": os.path.relpath(p, a.input), "format": kind, "records": len(rr), "sha256_16": sha(p)})
        for r in rr:
            r["origin"] = "library"
        recs += rr
    # manuscript reference list -> records M<n>
    ref_blocks = [b for b in blocks if b["kind"] == "ref"]
    list_recs = []
    for i, b in enumerate(ref_blocks, 1):
        t = b.get("text", "")
        if ms and ms["format"] == "tex" and b.get("texkey"):
            r = B.parse_reftext_entry(B.delatex(t))
            r["key"] = b["texkey"]
        else:
            m0 = M.REF_ITEM if hasattr(M, "REF_ITEM") else None
            mm = B.REF_ITEM.match(t)
            r = B.parse_reftext_entry(mm.group(4) if mm else t)
            if mm:
                r["list_no"] = int(mm.group(1) or mm.group(2) or mm.group(3))
        r.setdefault("list_no", i)
        r["src"] = "%s:%s" % (os.path.basename(ms["path"]), b["id"])
        r["origin"] = "manuscript-list"
        r["block"] = b["id"]
        list_recs.append(r)
    # ids
    used = set()
    explicit = Counter(re.sub(r"[^\w\-:.]", "", r.get("key") or "") for r in recs if r.get("key"))
    reserved = {k for k in explicit if k}
    for r in sorted(recs, key=lambda r: 0 if r.get("key") else 1):
        k = re.sub(r"[^\w\-:.]", "", r.get("key") or "")
        if not r.get("key") and k in reserved:
            k = ""
        if not k or k in used:
            fa = B.fold(B.surname((r.get("authors") or ["x"])[0]) or "ref")
            fa = re.sub(r"[^a-z]", "", fa) or ("cnki" if r.get("fmt") == "cnki" else "zh" if r.get("lang") == "zh" else "ref")
            k0 = "%s%s" % (fa, r.get("year") or "")
            k, n = k0, 1
            while k in used or k in reserved or not k:
                n += 1
                k = "%s_%d" % (k0, n)
        r["id"] = k
        used.add(k)
    for r in list_recs:
        r["id"] = "M%d" % r["list_no"]
        if r["id"] in used:
            r["id"] = "M%d_%d" % (r["list_no"], len(used))
        used.add(r["id"])
    allrecs = recs + list_recs
    for r in allrecs:
        r["lang"] = r.get("lang") or B.lang_of(r)
    # full texts of cited works (optional)
    fulltexts = {}
    for p in pdfs:
        t = pdf_text(p)
        if not t.strip():
            problems.append("NOTE pdf %s has no text layer (scanned?) - not used for claim checks" % os.path.basename(p))
            continue
        head = t[:4000]
        best, bs = None, 0
        for r in recs:
            sc = 0
            if r.get("doi") and r["doi"] in head.lower():
                sc = 2
            elif r.get("title") and D.title_sim(r["title"], " ".join(head.split()[:40])) > 0.5:
                sc = 1
            elif r.get("title") and D.ntitle(r["title"])[:60] in D.ntitle(head):
                sc = 1.5
            if sc > bs:
                best, bs = r, sc
        fid = os.path.relpath(p, a.input)
        fulltexts[fid] = {"file": fid, "record": best["id"] if best else None, "chars": len(t)}
        os.makedirs(os.path.join(wd(), "fulltext"), exist_ok=True)
        with open(os.path.join(wd(), "fulltext", re.sub(r"[^\w.\-]", "_", fid) + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(t)
        if best:
            best["fulltext"] = fid
    st = {"case_path": case_path, "input": a.input, "task": task, "lib_files": lib_info, "problems": problems,
          "manuscript": {"path": ms["path"], "format": ms["format"], "sha256_16": sha(ms["path"])} if ms else None,
          "blocks": blocks, "records": allrecs, "fulltexts": fulltexts,
          "other_files": [os.path.relpath(p, a.input) for p in other]}
    body = " ".join(b["text"] for b in blocks if b["kind"] == "para")[:20000]
    st["lang"] = "zh" if len(B.CJK.findall(body)) > 0.15 * max(1, len(body)) else "en"
    st["space_before_marker"] = None
    analyse(st)
    sp = [b["text"][m["start"] - 1] == " " for b in blocks for m in b.get("markers") or [] if m["start"] > 0 and m["kind"] == "num"]
    st["space_before_marker"] = (sum(sp) > len(sp) / 2) if sp else (st["lang"] == "en")
    jdump(st, os.path.join(wd(), "state.json"))
    print_load(st, case, case_path)
    # draft result so a timeout still leaves something
    write_draft_result(st, case, case_path)
    return 0


def analyse(st, force_merge=(), force_split=()):
    recs = st["records"]
    groups, log, reviews = D.find_duplicates(recs, force_merge, force_split)
    byid = {r["id"]: r for r in recs}
    gmap, ginfo = {}, {}
    for g in groups:
        members = [byid[x] for x in g]
        lib_members = [r for r in members if r.get("origin") == "library"]
        pref = next((st.get("canonical_pref", {}).get(x) for x in g if st.get("canonical_pref", {}).get(x)), None)
        canon, filled, conflicts = D.merge_group(lib_members or members, st.get("lang"), pref)
        if lib_members:  # fields the library lacks may come from the manuscript's own list entry (recorded)
            for r in members:
                if r.get("origin") != "manuscript-list":
                    continue
                for k in ("place", "publisher", "volume", "issue", "pages", "container", "edition"):
                    if r.get(k) and not canon.get(k) and not (k == "container" and canon.get("type") in ("book",)):
                        if k in ("volume", "issue", "pages") and D.is_preprint(canon):
                            continue
                        canon[k] = r[k]
                        filled.append({"field": k, "value": r[k], "from": r["id"] + " (manuscript reference list)"})
        gid = canon["id"]
        for x in g:
            gmap[x] = gid
        ginfo[gid] = {"id": gid, "members": g, "canonical": canon, "filled": filled, "conflicts": conflicts,
                      "in_library": bool(lib_members), "list_members": [r["id"] for r in members if r.get("origin") == "manuscript-list"]}
    st["groups"] = ginfo
    st["gmap"] = gmap
    st["pair_log"] = [x for x in log if x["decision"] != "distinct" or x["rule"] in ("N1", "USER")]
    st["reviews"] = reviews
    # list entry vs library metadata
    mism = []
    for gid, g in ginfo.items():
        if not g["in_library"]:
            continue
        lib = g["canonical"]
        for mid in g["list_members"]:
            m = byid[mid]
            for k in ("year", "volume", "issue", "pages", "doi"):
                if m.get(k) and lib.get(k) and B.norm_pages(str(m[k])).lower() != B.norm_pages(str(lib[k])).lower():
                    mism.append({"list_entry": mid, "record": gid, "field": k, "manuscript": m[k], "library": lib[k]})
            if m.get("title") and lib.get("title") and D.title_sim(m["title"], lib["title"]) < 0.9 and \
                    D.title_sim(m["title"], lib.get("title_alt") or "") < 0.9:
                mism.append({"list_entry": mid, "record": gid, "field": "title", "manuscript": m["title"], "library": lib["title"]})
            if m.get("authors") and lib.get("authors") and D.first_sur(m) and D.first_sur(lib) and D.first_sur(m) != D.first_sur(lib):
                mism.append({"list_entry": mid, "record": gid, "field": "first_author", "manuscript": m["authors"][0], "library": lib["authors"][0]})
    st["mismatches"] = mism
    # markers and sentences
    fmt = (st.get("manuscript") or {}).get("format")
    list_by_no = {}
    for r in recs:
        if r.get("origin") == "manuscript-list":
            list_by_no[r["list_no"]] = r["id"]
    key_to_id = {r.get("key"): r["id"] for r in recs if r.get("key")}
    key_to_id.update({r["id"]: r["id"] for r in recs})
    markers, n_mk = [], 0
    for b in st["blocks"]:
        if b["kind"] in ("ref", "refhead", "code", "equation", "heading"):
            b["markers"], b["sents"] = [], []
            continue
        mk = M.find_markers(b["text"])
        for m in mk:
            n_mk += 1
            m["mid"] = "C%d" % n_mk
            m["block"] = b["id"]
            res, bad = [], []
            if m["kind"] == "num":
                for n in m["nums"]:
                    rid = list_by_no.get(n)
                    (res if rid else bad).append(rid or "[%d]" % n)
            elif m["kind"] == "tex":
                for k in m["keys"]:
                    rid = key_to_id.get(k)
                    (res if rid else bad).append(rid or k)
            else:
                for ay in m["ay"]:
                    rid = match_ay(ay, recs)
                    (res if rid else bad).append(rid or ay["text"])
            m["resolved"] = [gmap.get(x, x) for x in res]
            m["unresolved"] = bad
        b["markers"] = mk
        spans = M.split_sentences(b["text"], mk)
        sents = []
        for k, (s, e) in enumerate(spans, 1):
            sid = "%s#s%d" % (b["id"], k)
            smk = [m for m in mk if s <= m["start"] < e]
            for m in smk:
                m["sentence"] = sid
            sents.append({"id": sid, "span": [s, e], "markers": [m["mid"] for m in smk]})
        b["sents"] = sents
        markers += mk
    st["markers"] = markers
    # claims needing support
    cands = []
    for b in st["blocks"]:
        if b["kind"] not in ("para", "caption"):
            continue
        for s in b["sents"]:
            t = b["text"][s["span"][0]:s["span"][1]]
            plain = strip_markers(t)
            score, why = 0, []
            if CUE.search(plain):
                score += 2
                why.append("attribution cue '%s'" % CUE.search(plain).group(0))
            if NUMCLAIM.search(plain) and not OWN.search(plain):
                score += 1
                why.append("quantitative claim")
            if re.search(r"\b[A-Z][A-Za-z]*[A-Z][A-Za-z0-9\-]*\b", plain) and not OWN.search(plain):
                score += 0.5
                why.append("named method/resource")
            if OWN.search(plain) and not re.search(r"previous|prior|existing|前人|已有|现有", plain, re.I):
                score -= 1.5
                why.append("own-work wording")
            if b["kind"] == "caption":
                score -= 0.5
            cited = bool(s["markers"])
            if score >= 1.5 or (cited and score >= 0):
                cands.append({"sentence": s["id"], "score": round(score, 1), "cited": cited, "why": why})
    st["claims"] = cands
    # suggestions (lexical overlap between sentence and record title/abstract/keywords)
    idx = build_index(st)
    have = {c["sentence"] for c in cands}
    # sentences that name a specific work/method in a library title (U-Net, BERT, LSTM...) also need a source
    for b in st["blocks"]:
        if b["kind"] != "para":
            continue
        for s in b["sents"]:
            if s["id"] in have or s["markers"]:
                continue
            plain = strip_markers(b["text"][s["span"][0]:s["span"][1]])
            if OWN.search(plain):
                continue
            words = re.findall(r"\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*\b", plain)
            names = [w for w in words if (re.search(r"[A-Z].*[A-Z]", w) or w.isupper()) and len(w) >= 3]
            hyph = [w for w in words if "-" in w and len(w) >= 5]
            caps = [w for w in words if re.fullmatch(r"[A-Z][a-z]{4,}", w)]
            hit = []
            for gid, (tt, nm, r) in idx["docs"].items():
                title = r.get("title") or ""
                head = title.split(":")[0].strip() if ":" in title else ""
                for w in names:
                    if re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(w), title):
                        hit.append((gid, w))
                for w in hyph:
                    if re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(w), title, re.I):
                        hit.append((gid, w))
                for w in caps:
                    if head and head.lower() == w.lower():
                        hit.append((gid, w))
            if hit:
                cands.append({"sentence": s["id"], "score": 2.0, "cited": False, "why": ["names '%s' (title of %s)" % (hit[0][1], hit[0][0])]})
    for c in cands:
        if c["cited"]:
            continue
        c["suggest"] = suggest(st, idx, sentence_text(st, c["sentence"]))[:3]


def build_index(st):
    docs = {}
    df = Counter()
    for gid, g in st["groups"].items():
        r = g["canonical"]
        text = " ".join(str(r.get(k) or "") for k in ("title", "title_alt", "abstract", "keywords", "container"))
        tt = Counter(stem(w) for w in toks(text))
        names = {B.fold(B.surname(x)) for x in r.get("authors") or [] if x != "others"}
        docs[gid] = (tt, names, r)
        df.update(set(tt))
    return {"docs": docs, "df": df, "n": max(1, len(docs))}


def suggest(st, idx, text):
    import math
    q = [stem(w) for w in toks(strip_markers(text))]
    names = {B.fold(w) for w in re.findall(r"[A-Z][a-z]+", text)}
    out = []
    for gid, (tt, nm, r) in idx["docs"].items():
        sc, hits = 0.0, []
        for w in set(q):
            if w in tt:
                sc += math.log(1 + idx["n"] / (1 + idx["df"][w]))
                hits.append(w)
        if names & nm:
            sc += 3
            hits.append("author:" + ",".join(sorted(names & nm)))
        if sc > 0:
            out.append({"ref": gid, "score": round(sc, 2), "overlap": hits[:6]})
    out.sort(key=lambda x: -x["score"])
    return out


def match_ay(ay, recs):
    first = B.fold(ay["first"])
    cands = []
    for r in recs:
        if r.get("year") != ay["year"]:
            continue
        sur = B.fold(B.surname((r.get("authors") or [""])[0]))
        if not sur:
            continue
        if sur == first or (B.CJK.search(first) and (r.get("authors") or [""])[0].startswith(ay["first"])):
            if ay.get("second") and len(r.get("authors") or []) > 1:
                s2 = B.fold(B.surname(r["authors"][1]))
                if s2 and s2 != B.fold(ay["second"]) and not B.CJK.search(s2):
                    continue
            cands.append(r)
    lib = [r for r in cands if r.get("origin") == "library"]
    cands = lib or cands
    if not cands:
        return None
    if len(cands) > 1 and ay.get("suffix"):
        cands.sort(key=lambda r: D.ntitle(r.get("title")))
        i = ord(ay["suffix"]) - ord("a")
        if 0 <= i < len(cands):
            return cands[i]["id"]
    return cands[0]["id"]


def strip_markers(t):
    t = M.RX_TEX.sub("", t)
    t = M.RX_SUP_BR.sub("", t)
    t = M.RX_BR.sub("", t)
    t = M.RX_AY_PAREN.sub("", t)
    return re.sub(r"\s+", " ", t).strip()


def block_by_id(st, bid):
    for b in st["blocks"]:
        if b["id"] == bid:
            return b
    return None


def sentence_text(st, sid):
    bid = sid.split("#")[0]
    b = block_by_id(st, bid)
    if not b:
        return ""
    for s in b.get("sents") or []:
        if s["id"] == sid:
            return b["text"][s["span"][0]:s["span"][1]]
    return ""


def rec_line(r, n=110):
    au = [a for a in r.get("authors") or [] if a != "others"]
    a0 = (B.surname(au[0]) if au else "?") + (" et al." if len(au) > 2 else (" & " + B.surname(au[1]) if len(au) == 2 else ""))
    s = "%s %s. %s" % (a0, r.get("year") or "n.d.", (r.get("title") or "")[:n])
    if r.get("container"):
        s += " | %s" % r["container"][:50]
    for k in ("volume", "issue", "pages"):
        if r.get(k):
            s += " %s=%s" % (k[:3], r[k])
    if r.get("doi"):
        s += " | doi:%s" % r["doi"]
    if r.get("arxiv"):
        s += " | arXiv:%s" % r["arxiv"]
    return s


def detect_style(st):
    mk = st["markers"]
    kinds = Counter(m["kind"] for m in mk)
    sup = sum(1 for m in mk if m.get("superscript"))
    if not mk:
        return "none", False
    k = kinds.most_common(1)[0][0]
    return {"num": "numeric", "tex": "latex-cite", "ay": "author-year"}[k], sup > len(mk) / 2


def print_load(st, case, case_path):
    ms = st["manuscript"]
    print("CASE: %s" % (C.case_id(case, case_path) if case_path else "?"))
    print("TASK (from case.json, in full; /input/task.md is the general topic statement):\n" + ((st["task"] or "")[:4000]))
    print("OUTPUT CONTRACT:\n" + "\n".join(C.contract_summary(C.find_contract(case)[0] if case else None)))
    for p in st["problems"]:
        print(p)
    if ms:
        nb = Counter(b["kind"] for b in st["blocks"])
        style, sup = detect_style(st)
        print("MANUSCRIPT %s [%s] blocks: %s | sections %d | in-text citations: %s%s, %d markers" % (
            os.path.relpath(ms["path"], st["input"]), ms["format"], dict(nb), len({b["section"] for b in st["blocks"]}),
            style, " (superscript)" if sup else "", len(st["markers"])))
    for li in st["lib_files"]:
        print("LIBRARY %s [%s] %d records" % (li["file"], li["format"], li["records"]))
    nlist = sum(1 for r in st["records"] if r.get("origin") == "manuscript-list")
    print("REFERENCE LIST in manuscript: %d entries" % nlist)
    if st["fulltexts"]:
        print("FULL TEXTS: " + ", ".join("%s->%s" % (k, v["record"]) for k, v in st["fulltexts"].items()))
    target = S.guess_style(st["task"] or "")
    print("TARGET STYLE (from task): %s" % (target or "not stated -> keep the manuscript's system (set \"style\" in plan.json)"))
    G = st["groups"]
    dups = [g for g in G.values() if len(g["members"]) > 1]
    print("\nRECORDS: %d library + %d list entries -> %d works (%d merged groups, %d pair(s) to review)" % (
        sum(1 for r in st["records"] if r.get("origin") == "library"), nlist, len(G), len(dups), len(st["reviews"])))
    byid = {r["id"]: r for r in st["records"]}
    for g in dups:
        rules = [x for x in st["pair_log"] if x["decision"] == "merge" and x["a"] in g["members"] and x["b"] in g["members"]]
        print("  MERGED %s <- %s | %s" % (g["id"], ", ".join(m for m in g["members"] if m != g["id"]),
                                         "; ".join(dict.fromkeys("%s %s" % (x["rule"], x["basis"]) for x in rules))))
    for rv in st["reviews"][:20]:
        print("  REVIEW %s ~ %s: %s %s" % (rv["a"], rv["b"], rv["rule"], rv["basis"]))
    for x in [x for x in st["pair_log"] if x["rule"] == "N1"][:5]:
        print("  KEPT APART %s / %s: %s" % (x["a"], x["b"], x["basis"]))
    # mapping problems
    dang = [m for m in st["markers"] if m["unresolved"]]
    keys = [r.get("key") or r["id"] for r in st["records"] if r.get("origin") == "library"]
    for m in dang[:15]:
        near = []
        for u in m["unresolved"]:
            near += difflib.get_close_matches(u, keys, n=2, cutoff=0.6) + [k for k in keys if k.startswith(u) and k != u][:2]
        print("  DANGLING %s at %s: %s -> no reference entry%s" % (m["raw"], m.get("sentence"), ", ".join(m["unresolved"]),
                                                                  ("; close keys: " + ", ".join(dict.fromkeys(near))) if near else ""))
    cited = set(x for m in st["markers"] for x in m["resolved"])
    for gid, g in G.items():
        if g["list_members"] and gid not in cited:
            print("  UNCITED list entry %s (%s)" % (",".join(g["list_members"]), rec_line(g["canonical"], 60)))
        if g["list_members"] and not g["in_library"]:
            print("  NOT IN LIBRARY %s: %s" % (",".join(g["list_members"]), rec_line(g["canonical"], 70)))
    for mm in st["mismatches"][:20]:
        print("  MISMATCH %s vs %s %s: manuscript '%s' / library '%s'" % (mm["list_entry"], mm["record"], mm["field"], str(mm["manuscript"])[:60], str(mm["library"])[:60]))
    nums = [n for m in st["markers"] if m["kind"] == "num" for n in m["nums"]]
    first = []
    for n in nums:
        if n not in first:
            first.append(n)
    if first and first != sorted(first):
        print("  ORDER numeric citations not in first-appearance order: %s" % first[:25])
    # paragraph-end clustering
    for b in st["blocks"]:
        if b["kind"] != "para" or len(b.get("sents") or []) < 3:
            continue
        with_mk = [s for s in b["sents"] if s["markers"]]
        if len(with_mk) == 1 and with_mk[0] is b["sents"][-1]:
            mk = [m for m in st["markers"] if m["mid"] in with_mk[0]["markers"]]
            if sum(len(m["resolved"]) for m in mk) >= 2:
                print("  CLUSTER %s: all %d citations at the paragraph end - attach each to the sentence it supports" % (
                    b["id"], sum(len(m["resolved"]) for m in mk)))
    for b in st["blocks"]:
        if b["kind"] == "caption" and b.get("markers"):
            print("  CAPTION %s cites %s (check it is also cited in the text)" % (b["id"], ", ".join(x for m in b["markers"] for x in m["resolved"])))
    unc = [c for c in st["claims"] if not c["cited"]]
    print("\nCLAIM SENTENCES without citation: %d (score>=1.5) | cited sentences: %d" % (len(unc), sum(1 for c in st["claims"] if c["cited"])))
    for c in unc[:12]:
        sg = "; ".join("%s(%.1f)" % (x["ref"], x["score"]) for x in c.get("suggest") or [])
        print("  %s [%s] %s%s" % (c["sentence"], ",".join(c["why"]), strip_markers(sentence_text(st, c["sentence"]))[:110],
                                 ("  -> candidates: " + sg) if sg else ""))
    if len(unc) > 12:
        print("  ... %d more: cite.py read --suggest" % (len(unc) - 12))
    print("\nNEXT: cite.py read (manuscript with sentence ids + markers), cite.py read --library, then write %s/plan.json and run cite.py build" % wd())


# ============================================================== read
def cmd_read(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run cite.py load first")
        return 1
    G = st["groups"]
    mk = {m["mid"]: m for m in st["markers"]}
    if a.library:
        cited = Counter(x for m in st["markers"] for x in m["resolved"])
        for gid, g in G.items():
            r = g["canonical"]
            tag = []
            if g["list_members"]:
                tag.append("list " + ",".join(g["list_members"]))
            if not g["in_library"]:
                tag.append("NOT IN LIBRARY")
            if len(g["members"]) > 1:
                tag.append("merged " + ",".join(x for x in g["members"] if x != gid))
            tag.append("cited x%d" % cited[gid] if cited[gid] else "uncited")
            print("%s [%s] %s {%s}" % (gid, r.get("type"), rec_line(r), "; ".join(tag)))
            if a.abstracts and r.get("abstract"):
                print("    abstract: %s" % r["abstract"][:a.abstract_chars])
            if r.get("keywords"):
                print("    keywords: %s" % r["keywords"][:150])
        return 0
    if a.ref:
        for key in a.ref.split(","):
            gid = st["gmap"].get(key, key)
            g = G.get(gid)
            if not g:
                print("unknown record %s" % key)
                continue
            r = g["canonical"]
            print("== %s (members %s)\n%s" % (gid, ", ".join(g["members"]), json.dumps({k: v for k, v in r.items() if k not in ("raw",)}, ensure_ascii=False, indent=1)[:3000]))
            ft = r.get("fulltext")
            if ft:
                p = os.path.join(wd(), "fulltext", re.sub(r"[^\w.\-]", "_", ft) + ".txt")
                t = open(p, encoding="utf-8").read()
                part = max(1, a.part or 1)
                print("-- full text %s part %d/%d --" % (ft, part, (len(t) - 1) // 9000 + 1))
                print(t[(part - 1) * 9000: part * 9000])
            for gm in g["members"]:
                rr = next((x for x in st["records"] if x["id"] == gm), None)
                if rr and rr.get("raw"):
                    print("-- source %s (%s) --\n%s" % (gm, rr.get("src"), rr["raw"][:800]))
        return 0
    if a.find:
        words = [w.lower() for w in a.find.split()]
        for gid, g in G.items():
            r = g["canonical"]
            blob = " ".join(str(r.get(k) or "") for k in ("title", "title_alt", "abstract", "keywords")).lower()
            hits = [w for w in words if w in blob]
            if hits:
                print("%s (%d/%d) %s" % (gid, len(hits), len(words), rec_line(r, 80)))
        for fid, info in st["fulltexts"].items():
            p = os.path.join(wd(), "fulltext", re.sub(r"[^\w.\-]", "_", fid) + ".txt")
            t = open(p, encoding="utf-8").read()
            for w in words[:3]:
                for m in list(re.finditer(re.escape(w), t, re.I))[:3]:
                    print("  %s [%s] ...%s..." % (info["record"], fid, " ".join(t[max(0, m.start() - 120):m.end() + 120].split())))
        return 0
    if a.suggest:
        idx = build_index(st)
        for c in st["claims"]:
            if c["cited"]:
                continue
            sg = suggest(st, idx, sentence_text(st, c["sentence"]))[:4]
            print("%s [%s] %s" % (c["sentence"], ",".join(c["why"]), strip_markers(sentence_text(st, c["sentence"]))))
            for x in sg:
                print("    %s %.1f overlap=%s | %s" % (x["ref"], x["score"], ",".join(x["overlap"]), rec_line(G[x["ref"]]["canonical"], 70)))
        return 0
    # manuscript view
    blocks = [b for b in st["blocks"] if b["kind"] not in ("ref",)]
    if a.block:
        want = set(a.block.split(","))
        blocks = [b for b in blocks if b["id"] in want or b["section"] in want]
    claims = {c["sentence"]: c for c in st["claims"]}
    out, size, parts = [], 0, [[]]
    for b in blocks:
        lines = []
        if b["kind"] in ("heading", "refhead"):
            lines.append("\n%s %s [%s %s]" % ("#" * max(1, b.get("level") or 1), b["text"], b["id"], b["section"]))
        elif b["kind"] in ("code", "equation", "table", "figure"):
            lines.append("%s [%s] %s" % (b["id"], b["kind"], b["text"][:120].replace("\n", " ")))
        else:
            lines.append("%s%s" % (b["id"], " [caption]" if b["kind"] == "caption" else ""))
            for s in b.get("sents") or []:
                t = b["text"][s["span"][0]:s["span"][1]]
                for mid in s["markers"]:
                    m = mk[mid]
                    lab = "{%s=%s%s}" % (m["raw"], ",".join(m["resolved"]), (" UNRESOLVED " + ",".join(m["unresolved"])) if m["unresolved"] else "")
                    t = t.replace(m["raw"], lab, 1)
                flag = ""
                c = claims.get(s["id"])
                if c and not c["cited"]:
                    flag = " <needs-source? %s>" % ",".join(c["why"])
                lines.append("  {%s} %s%s" % (s["id"].split("#")[1], " ".join(t.split()), flag))
        txt = "\n".join(lines)
        if size + len(txt) > a.part_chars and parts[-1]:
            parts.append([])
            size = 0
        parts[-1].append(txt)
        size += len(txt)
    p = max(1, min(a.part or 1, len(parts)))
    print("== manuscript part %d/%d (sentence ids: <block>#s<k>) ==" % (p, len(parts)))
    print("\n".join(parts[p - 1]))
    if p < len(parts):
        print("\n-- next: cite.py read --part %d" % (p + 1))
    return 0


# ============================================================== build
def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


class Doc:
    """Editable sentence model: block -> sentences with placeholders for citation points."""

    def __init__(self, st):
        self.st = st
        self.points = {}
        self.order = []
        self.blocks = {}
        self.n = 0
        self.log = []
        mk = {m["mid"]: m for m in st["markers"]}
        for b in st["blocks"]:
            self.order.append(b["id"])
            if b["kind"] in ("para", "caption", "table") and b.get("sents"):
                sents = []
                text = b["text"]
                prev = 0
                for i, s in enumerate(b["sents"]):
                    a0, e0 = s["span"]
                    lead = text[prev:a0]
                    if i == len(b["sents"]) - 1:
                        e0 = len(text)
                    t = text[a0:e0]
                    off = a0
                    for mid in sorted(s["markers"], key=lambda x: -mk[x]["start"]):
                        m = mk[mid]
                        pid = self.new_point(m["resolved"], kind=m["kind"], raw=m["raw"], unresolved=m["unresolved"],
                                             superscript=m.get("superscript"), narrative=m.get("narrative"), cmd=m.get("cmd"),
                                             origin="existing", mid=mid, ay=m.get("ay"))
                        ls, le = m["start"] - off, m["end"] - off
                        t = t[:ls] + "\ue000%d\ue001" % pid + t[le:]
                    sents.append({"id": s["id"], "lead": lead, "text": t})
                    prev = e0
                self.blocks[b["id"]] = {"kind": b["kind"], "sents": sents, "tail": "", "changed_text": False, "orig": b}
            else:
                self.blocks[b["id"]] = {"kind": b["kind"], "orig": b, "sents": None}

    def new_point(self, groups, **kw):
        self.n += 1
        d = {"pid": self.n, "groups": list(dict.fromkeys(groups)), "added": [], "removed": []}
        d.update(kw)
        self.points[self.n] = d
        return self.n

    def find_sent(self, sid):
        bid = sid.split("#")[0]
        b = self.blocks.get(bid)
        if not b or not b["sents"]:
            return None, None
        for s in b["sents"]:
            if s["id"] == sid:
                return b, s
        return b, None

    def sent_points(self, s):
        return [int(x) for x in PH.findall(s["text"])]

    def cite(self, sid, groups, after=None, basis=None, verdict=None, new_point=False):
        b, s = self.find_sent(sid)
        if not s:
            return "unknown sentence %s" % sid
        pts = self.sent_points(s)
        if after:
            plain = s["text"]
            k = plain.find(after)
            if k < 0:
                k2 = plain.lower().find(after.lower())
                k = k2
            if k < 0:
                return "phrase '%s' not found in %s" % (after[:40], sid)
            pos = k + len(after)
            # merge with a point right there
            m = re.match(r"\s*\ue000(\d+)\ue001", plain[pos:])
            if m and not new_point:
                p = self.points[int(m.group(1))]
                for g in groups:
                    if g not in p["groups"]:
                        p["groups"].append(g)
                        p["added"].append(g)
                p.setdefault("basis", []).append(basis)
                return None
            pid = self.new_point([], kind="new", origin="inserted", basis=[basis], verdict=verdict)
            self.points[pid]["groups"] = list(groups)
            self.points[pid]["added"] = list(groups)
            gap = " " if self.st.get("space_before_marker") and pos > 0 and re.match(r"[\w)%]", plain[pos - 1]) and not B.CJK.match(plain[pos - 1]) else ""
            s["text"] = plain[:pos] + gap + "\ue000%d\ue001" % pid + plain[pos:]
            b["changed"] = True
            return None
        # default: the sentence-final point, else insert before final punctuation
        t = s["text"]
        m = re.search(r"\ue000(\d+)\ue001\s*([.。!?！？;；:：\"”’)]*)\s*$", t) or re.search(r"([.。!?！？;；:：]?)\s*\ue000(\d+)\ue001\s*$", t)
        if m and not new_point:
            pid = int(m.group(1) if m.group(1) and m.group(1).isdigit() else m.group(2))
            p = self.points[pid]
            for g in groups:
                if g not in p["groups"]:
                    p["groups"].append(g)
                    p["added"].append(g)
            p.setdefault("basis", []).append(basis)
            b["changed"] = True
            return None
        pid = self.new_point([], kind="new", origin="inserted", basis=[basis], verdict=verdict)
        self.points[pid]["groups"] = list(groups)
        self.points[pid]["added"] = list(groups)
        mm = re.search(r"([.。!?！？;；:：]+[\"”’)]*)(\s*)$", t)
        k = mm.start() if mm else len(t.rstrip())
        gap = " " if self.st.get("space_before_marker") and k > 0 and re.match(r"[\w)%]", t[k - 1]) and not B.CJK.match(t[k - 1]) else ""
        t = t[:k] + gap + "\ue000%d\ue001" % pid + t[k:]
        s["text"] = t
        b["changed"] = True
        return None

    def uncite(self, sid, groups=None, marker=None):
        b, s = self.find_sent(sid)
        if not s:
            return "unknown sentence %s" % sid
        hit = False
        for pid in self.sent_points(s):
            p = self.points[pid]
            if marker and re.sub(r"[\s^]|</?sup>", "", p.get("raw") or "") != re.sub(r"[\s^]|</?sup>", "", marker):
                continue
            if p.get("unresolved") and (marker or not groups or set(groups) & set(p["unresolved"])):
                p["removed_unresolved"] = p["unresolved"]
                p["unresolved"] = [] if (marker or not groups) else [x for x in p["unresolved"] if x not in groups]
                hit = True
            gs = groups or list(p["groups"])
            for g in gs:
                if g in p["groups"]:
                    p["groups"].remove(g)
                    p["removed"].append(g)
                    hit = True
        b["changed"] = True
        return None if hit else "nothing to remove at %s (%s)" % (sid, groups or marker)

    def replace(self, sid, old, new):
        if "#" not in (sid or "") and sid in self.blocks and not self.blocks[sid].get("sents"):
            b = self.blocks[sid]
            cur = b.get("new_text", b["orig"]["text"])
            if old not in cur:
                return "text '%s' not in %s" % (old[:40], sid)
            b["new_text"] = cur.replace(old, new, 1)
            return None
        b, s = self.find_sent(sid)
        if not s:
            return "unknown sentence %s" % sid
        if old not in s["text"]:
            return "text '%s' not in %s" % (old[:40], sid)
        s["text"] = s["text"].replace(old, new, 1)
        b["changed"] = b["changed_text"] = True
        return None

    def delete_sentence(self, sid):
        b, s = self.find_sent(sid)
        if not s:
            return "unknown sentence %s" % sid
        for pid in self.sent_points(s):
            p = self.points[pid]
            p["removed"] += p["groups"]
            p["groups"] = []
            p["deleted"] = True
        s["text"] = ""
        s["lead"] = s["lead"] if b["sents"].index(s) == 0 else ""
        b["changed"] = b["changed_text"] = True
        return None

    def insert_sentence(self, after, text, groups=(), basis=None):
        b, s = self.find_sent(after)
        if not s:
            return "unknown sentence %s" % after
        i = b["sents"].index(s)
        new = {"id": "%s+%d" % (after, len(b["sents"])), "lead": "" if B.CJK.search(text[:1]) else " ", "text": text.strip()}
        b["sents"].insert(i + 1, new)
        b["changed"] = b["changed_text"] = True
        if groups:
            self.cite(new["id"], list(groups), basis=basis)
        return new["id"]

    def delete_block(self, bid):
        if bid not in self.blocks:
            return "unknown block %s" % bid
        ids = [bid]
        ob = self.blocks[bid]["orig"]
        if ob["kind"] == "heading":  # a heading takes its whole section with it
            lvl = ob.get("level") or 1
            i = self.order.index(bid) + 1
            while i < len(self.order):
                nb = self.blocks[self.order[i]]["orig"]
                if nb["kind"] in ("heading", "refhead") and (nb.get("level") or 1) <= lvl:
                    break
                ids.append(self.order[i])
                i += 1
        for x in ids:
            b = self.blocks[x]
            for s in b.get("sents") or []:
                self.delete_sentence(s["id"])
            b["deleted"] = True
        return None

    def move_block(self, bid, after):
        if bid not in self.order or after not in self.order:
            return "unknown block %s / %s" % (bid, after)
        ids = [bid]
        ob = self.blocks[bid]["orig"]
        if ob["kind"] == "heading":  # move the whole section
            lvl = ob.get("level") or 1
            i = self.order.index(bid) + 1
            while i < len(self.order):
                nb = self.blocks[self.order[i]]["orig"]
                if nb["kind"] in ("heading", "refhead") and (nb.get("level") or 1) <= lvl:
                    break
                ids.append(self.order[i])
                i += 1
            # 'after' a heading means after its whole section
            ab = self.blocks[after]["orig"]
            if ab["kind"] == "heading":
                al = ab.get("level") or 1
                j = self.order.index(after) + 1
                while j < len(self.order):
                    nb = self.blocks[self.order[j]]["orig"]
                    if nb["kind"] in ("heading", "refhead") and (nb.get("level") or 1) <= al:
                        break
                    j += 1
                after = self.order[j - 1]
        if after in ids:
            return "cannot move %s after itself" % bid
        for x in ids:
            self.order.remove(x)
        k = self.order.index(after) + 1
        self.order[k:k] = ids
        for x in ids:
            self.blocks[x]["moved"] = True
        return None

    def block_text(self, bid, render):
        b = self.blocks[bid]
        if not b.get("sents"):
            return b.get("new_text", b["orig"]["text"])
        parts = []
        for s in b["sents"]:
            if not s["text"].strip():
                continue
            parts.append((s["lead"] if parts or s["lead"].strip() else s["lead"]) + s["text"])
        t = "".join(parts)
        t = PH.sub(lambda m: render(int(m.group(1))), t)
        t = re.sub(r"[ \t]+([.,;:。，；：])", r"\1", t) if True else t
        return re.sub(r"  +", " ", t)


def load_plan(path):
    raw = {}
    files = sorted(glob.glob(os.path.join(os.path.dirname(path), "plan*.json"))) if os.path.basename(path) == "plan.json" else [path]
    if os.path.exists(path) and path not in files:
        files.insert(0, path)
    errs = []
    for f in files:
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception as e:
            errs.append("CHECK %s is not valid JSON (%s)" % (os.path.basename(f), e))
            continue
        for k, v in d.items():
            if isinstance(v, list):
                raw.setdefault(k, []).extend(v)
            elif isinstance(v, dict) and isinstance(raw.get(k), dict):
                raw[k].update(v)
            else:
                raw[k] = v
    return raw, files, errs


def cmd_build(a):
    st = jload(os.path.join(wd(), "state.json"))
    if not st:
        print("run cite.py load first")
        return 1
    plan, files, errs = load_plan(a.plan)
    checks, reviews, fixed = list(errs), [], []
    case_path = st.get("case_path")
    case = C.load_case(case_path)[0] if case_path else {}
    # 1. dedupe overrides
    fm = [as_list(x.get("ids") if isinstance(x, dict) else x) for x in as_list(plan.get("merge"))]
    st["canonical_pref"] = {}
    for x in as_list(plan.get("merge")):
        if isinstance(x, dict) and x.get("canonical"):
            for k in as_list(x.get("ids")):
                st["canonical_pref"][k] = x["canonical"]
    fs = [as_list(x.get("ids") if isinstance(x, dict) else x) for x in as_list(plan.get("keep_separate"))]
    fs = [x for x in fs if len(x) == 2]
    known = {r["id"] for r in st["records"]} | set(st["gmap"])
    for x in fm + fs:
        for k in x:
            if k not in known:
                checks.append("CHECK merge/keep_separate: unknown record id '%s'" % k)
    if fm or fs:
        old = st["gmap"]
        fm2 = [[k for k in x if k in {r["id"] for r in st["records"]}] for x in fm]
        analyse(st, fm2, fs)
    G, gmap = st["groups"], st["gmap"]
    byid = {r["id"]: r for r in st["records"]}
    why = {}
    for key in ("merge", "keep_separate"):
        for x in as_list(plan.get(key)):
            if isinstance(x, dict) and (x.get("basis") or x.get("reason")):
                ids = as_list(x.get("ids"))
                for i in ids:
                    for j in ids:
                        if i != j:
                            why[(key, i, j)] = str(x.get("basis") or x.get("reason"))
    for x in st["pair_log"]:
        if x.get("rule") == "USER":
            r = why.get(("merge" if x["decision"] == "merge" else "keep_separate", x["a"], x["b"]))
            if r:
                x["basis"] = ("merged by agent decision: " if x["decision"] == "merge" else "kept separate by agent decision: ") + r
    # 2. metadata fixes
    meta_changes = []
    for key, fx in (plan.get("fix") or plan.get("fixes") or {}).items() if isinstance(plan.get("fix") or plan.get("fixes"), dict) else []:
        gid = gmap.get(key, key)
        if gid not in G:
            checks.append("CHECK fix: unknown record '%s'" % key)
            continue
        basis = fx.get("basis") or fx.get("reason") or ""
        if not basis:
            reviews.append("REVIEW fix %s has no basis - say where the corrected value comes from" % key)
        for f, v in fx.items():
            if f in ("basis", "reason"):
                continue
            old = G[gid]["canonical"].get(f)
            G[gid]["canonical"][f] = v
            meta_changes.append({"record": gid, "field": f, "old": old, "new": v, "basis": basis, "by": "agent"})
    # list-entry vs library mismatches: library value wins, logged
    for mm in st["mismatches"]:
        meta_changes.append({"record": mm["record"], "field": mm["field"], "old": mm["manuscript"], "new": mm["library"],
                             "basis": "manuscript list entry %s differs from library record; library value used" % mm["list_entry"], "by": "script"})
    # 3. citation edits
    doc = Doc(st)
    for m in st["markers"]:
        if m["unresolved"]:
            pass
    style = plan.get("style") or S.guess_style(st.get("task") or "") or None
    in_style, in_sup = detect_style(st)
    if not style:
        style = {"numeric": "gbt7714-numeric", "author-year": "gbt7714-authoryear", "latex-cite": "gbt7714-numeric"}.get(in_style, "gbt7714-numeric")
    if style not in S.STYLES:
        checks.append("CHECK unknown style '%s' (use one of %s)" % (style, ", ".join(S.STYLES)))
        style = "gbt7714-numeric"
    sup = plan.get("superscript")
    if sup is None:
        sup = in_sup if in_style == "numeric" else False
    ops = 0

    def res(keys):
        out, bad = [], []
        for k in as_list(keys):
            k = str(k).strip()
            g = gmap.get(k) or (gmap.get("M" + k.strip("[]")) if re.fullmatch(r"\[?\d+\]?", k) else None)
            (out if g else bad).append(g or k)
        return out, bad
    remap = plan.get("remap") or {}
    if isinstance(remap, list):
        remap = {str(x.get("from")): x.get("to") for x in remap if isinstance(x, dict)}
    for p in doc.points.values():
        for u in list(p.get("unresolved") or []):
            key = u.strip("[]")
            tgt = remap.get(u) or remap.get(key) or remap.get("[%s]" % key)
            if not tgt:
                continue
            gs, bad = res(tgt)
            if bad:
                checks.append("CHECK remap %s -> %s: unknown record" % (u, tgt))
                continue
            p["unresolved"].remove(u)
            for g in gs:
                if g not in p["groups"]:
                    p["groups"].append(g)
                    p["added"].append(g)
            p.setdefault("basis", []).append("remapped broken reference %s -> %s" % (u, ",".join(gs)))
            ops += 1
    for e in as_list(plan.get("edits")):
        op = e.get("op")
        r = None
        if op == "replace":
            r = doc.replace(e.get("at"), e.get("old", ""), e.get("new", ""))
        elif op == "delete_sentence":
            r = doc.delete_sentence(e.get("at"))
        elif op == "insert_sentence":
            gs, bad = res(e.get("refs"))
            if bad:
                checks.append("CHECK insert_sentence refs not found: %s" % bad)
            r = doc.insert_sentence(e.get("after"), e.get("text", ""), gs, e.get("basis"))
            r = None if r and r.startswith(e.get("after", "")) else r
        elif op in ("delete_block", "delete_section"):
            r = doc.delete_block(e.get("target"))
        elif op in ("move_block", "move_section"):
            r = doc.move_block(e.get("target"), e.get("after"))
        else:
            r = "unknown edit op '%s'" % op
        if r:
            checks.append("CHECK edit %s: %s" % (op, r))
        else:
            ops += 1
    for x in as_list(plan.get("uncite")):
        gs, bad = res(x.get("refs")) if x.get("refs") else (None, [])
        r = doc.uncite(x.get("at"), gs, x.get("marker"))
        if r:
            checks.append("CHECK uncite: %s" % r)
        ops += 1
    for x in as_list(plan.get("move")):
        gs, bad = res(x.get("refs"))
        r = doc.uncite(x.get("from"), gs) or doc.cite(x.get("to"), gs, x.get("after"), x.get("basis"), x.get("verdict"))
        if r:
            checks.append("CHECK move: %s" % r)
        ops += 1
    for x in as_list(plan.get("cite")):
        gs, bad = res(x.get("refs") or x.get("ref"))
        if bad:
            checks.append("CHECK cite at %s: unknown record(s) %s - only records from the library can be cited" % (x.get("at"), bad))
        if not gs:
            continue
        if not (x.get("basis") or x.get("why")):
            reviews.append("REVIEW cite at %s: no basis given (why does %s support this sentence?)" % (x.get("at"), ",".join(gs)))
        r = doc.cite(x.get("at"), gs, x.get("after"), x.get("basis") or x.get("why"), x.get("verdict"), bool(x.get("separate")))
        if r:
            checks.append("CHECK cite: %s" % r)
        ops += 1
    # 4. resolve and number
    for p in doc.points.values():
        if p.get("unresolved") and not p.get("deleted"):
            checks.append("CHECK dangling citation %s (%s) has no reference entry - map it (cite/uncite) or list it in uncertainties" % (
                p.get("raw"), ",".join(p["unresolved"])))
    numbering, order_seen = {}, []
    live_blocks = [bid for bid in doc.order if not doc.blocks[bid].get("deleted") and doc.blocks[bid]["kind"] not in ("ref", "refhead")]
    for bid in live_blocks:
        b = doc.blocks[bid]
        for s in b.get("sents") or []:
            for pid in doc.sent_points(s):
                for g in doc.points[pid]["groups"]:
                    if g not in numbering:
                        numbering[g] = len(numbering) + 1
                        order_seen.append(g)
    keep_unc = [gmap.get(k, k) for k in as_list(plan.get("keep_uncited"))]
    numeric = style in S.NUMERIC
    listed = list(order_seen)
    for k in keep_unc:
        if k in G and k not in listed:
            listed.append(k)
            if numeric:
                numbering[k] = len(numbering) + 1
    # author-year: suffixes for same label+year
    if not numeric:
        lab = {}
        for g in listed:
            r = G[g]["canonical"]
            n, y = S.authoryear_label(dict(r, year_suffix=""), style)
            lab.setdefault((n, y), []).append(g)
        for (n, y), gs in lab.items():
            if len(gs) > 1:
                gs.sort(key=lambda g: D.ntitle(G[g]["canonical"].get("title")))
                for i, g in enumerate(gs):
                    G[g]["canonical"]["year_suffix"] = chr(ord("a") + i)
                    fixed.append("FIXED %s: author-year label '%s %s' shared by %d works -> suffix '%s'" % (g, n, y, len(gs), chr(ord("a") + i)))
        listed.sort(key=lambda g: (0 if G[g]["canonical"].get("lang") == "zh" else 1,
                                   B.fold(B.surname((G[g]["canonical"].get("authors") or ["~"])[0])), G[g]["canonical"].get("year") or "",
                                   G[g]["canonical"].get("year_suffix") or ""))
    fmt = st["manuscript"]["format"] if st.get("manuscript") else "md"

    def render(pid, for_fmt=fmt):
        p = doc.points[pid]
        gs = p["groups"]
        if not gs:
            return ""
        if for_fmt == "tex" and (p.get("kind") == "tex" or plan.get("tex_cite", True)):
            cmd = p.get("cmd") or ("supercite" if sup and False else "cite")
            return "\\%s{%s}" % (cmd, ",".join(G[g]["canonical"]["id"] for g in gs))
        if numeric:
            nums = [numbering[g] for g in gs]
            s = S.intext(nums, style, superscript=bool(sup))
            if p.get("narrative") and p.get("ay"):
                # 'Smith et al. (2020)' -> 'Smith et al.[3]'
                return p["raw"].split("(")[0].split("（")[0].rstrip() + s
            return s
        recs = [G[g]["canonical"] for g in gs]
        if p.get("narrative") and len(recs) == 1:
            n, y = S.authoryear_label(recs[0], style, narrative=True)
            return "%s (%s)" % (n, y)
        return S.intext(recs, style)
    # sentence-level space before bracket markers in English text
    def render_spaced(pid):
        r = render(pid)
        return r
    # 5. reference list
    ref_lines, ref_missing = [], {}
    for g in listed:
        r = G[g]["canonical"]
        txt, miss = S.format_ref(r, style)
        if miss:
            ref_missing[g] = miss
        ref_lines.append((g, ("[%d] " % numbering[g]) if numeric else "", txt))
    # 6. verification records
    idx = build_index(st)
    verdicts = {}
    for v in as_list(plan.get("verify")):
        at = v.get("at")
        for k in as_list(v.get("ref") or v.get("refs")):
            g = gmap.get(k, k)
            verdicts[(at, g)] = {"verdict": v.get("verdict"), "basis": v.get("basis") or v.get("evidence") or v.get("reason")}
            if v.get("verdict") not in ("supports", "partially_supports", "does_not_support", "unrelated", "cannot_verify", "contradicts"):
                reviews.append("REVIEW verify %s/%s: verdict '%s' (use supports|partially_supports|does_not_support|contradicts|unrelated|cannot_verify)" % (at, k, v.get("verdict")))
    no_need = {x.get("at"): x.get("reason") for x in as_list(plan.get("no_cite_needed")) if isinstance(x, dict)}
    insufficient = {x.get("at"): x.get("reason") for x in as_list(plan.get("evidence_insufficient")) if isinstance(x, dict)}
    cmap = []
    for bid in live_blocks:
        b = doc.blocks[bid]
        for s in b.get("sents") or []:
            plain = strip_markers(PH.sub("", s["text"]))
            for pid in doc.sent_points(s):
                p = doc.points[pid]
                for g in p["groups"] + p["removed"]:
                    r = G.get(g, {}).get("canonical", {})
                    vd = verdicts.get((s["id"], g)) or {}
                    if not vd and g in p["added"] and [x for x in as_list(p.get("basis")) if x]:
                        vd = {"verdict": p.get("verdict") or "supports", "basis": "; ".join(x for x in as_list(p.get("basis")) if x)}
                    auto = None
                    if not vd and g in p["groups"]:
                        sg = {x["ref"]: x for x in suggest(st, idx, plain)}
                        ov = sg.get(g)
                        auto = {"overlap_score": ov["score"] if ov else 0, "overlap_terms": ov["overlap"] if ov else []}
                    status = "removed" if g in p["removed"] and g not in p["groups"] else ("inserted" if g in p["added"] else "kept")
                    edited = bool(b.get("changed_text")) and any(e.get("at") == s["id"] for e in as_list(plan.get("edits")) if isinstance(e, dict))
                    cmap.append(OrderedDict([
                        ("point", "C%d" % pid), ("sentence", s["id"]), ("section", b["orig"].get("section_title")),
                        ("sentence_text", plain[:400]), ("record", g), ("number", numbering.get(g) if numeric else None),
                        ("label", None if numeric else " ".join(S.authoryear_label(r, style)) if r else None),
                        ("old_marker", p.get("raw")), ("change", status), ("in_library", G.get(g, {}).get("in_library")),
                        ("record_summary", rec_line(r, 90) if r else None),
                        ("verdict", vd.get("verdict") or ("not_checked" if status != "removed" else None)),
                        ("basis", vd.get("basis") or "; ".join(x for x in as_list(p.get("basis")) if x) or None),
                        ("auto_topic_overlap", auto), ("sentence_edited", edited)]))
    for row in cmap:
        if row["change"] == "removed":
            continue
        if row["verdict"] in ("does_not_support", "unrelated", "contradicts") and not row.get("sentence_edited"):
            reviews.append("REVIEW %s cites %s but verdict is %s - remove/replace it (uncite) or explain" % (row["sentence"], row["record"], row["verdict"]))
        cross = B.CJK.search(row["sentence_text"] or "") and G.get(row["record"], {}).get("canonical", {}).get("lang") != "zh"
        if row["auto_topic_overlap"] is not None and row["auto_topic_overlap"]["overlap_score"] == 0 and row["verdict"] == "not_checked" and not cross:
            reviews.append("REVIEW %s -> %s: no topical overlap between sentence and record title/abstract; verify (plan 'verify')" % (row["sentence"], row["record"]))
        if row["in_library"] is False:
            reviews.append("REVIEW %s cites %s which is not in the provided library (existence unverified)" % (row["sentence"], row["record"]))
    # claim coverage
    cited_sents = {row["sentence"] for row in cmap if row["change"] != "removed"}
    uncovered = []
    for c in st["claims"]:
        sid = c["sentence"]
        b, s = doc.find_sent(sid)
        if not s or not s["text"].strip() or sid in cited_sents:
            continue
        if sid in no_need or sid in insufficient:
            continue
        if c["score"] >= 2:
            uncovered.append(sid)
    if uncovered:
        reviews.append("REVIEW %d claim sentence(s) still without citation: %s -- cite them, or list in 'no_cite_needed' / 'evidence_insufficient' with a reason" % (
            len(uncovered), ", ".join(uncovered[:15])))
    for g, miss in ref_missing.items():
        reviews.append("REVIEW %s lacks %s required by %s (left blank, not invented)" % (g, ", ".join(miss), S.STYLES[style]))
    for g in listed:
        d = G[g]["canonical"].get("doi")
        if d and not re.match(r"^10\.\d{4,9}/\S+$", d):
            checks.append("CHECK %s DOI '%s' is malformed" % (g, d))
        y = G[g]["canonical"].get("year")
        if y and not (1500 <= (D.yint(y) or 0) <= 2027) and not re.search(r"press|forthcoming|待刊|印刷中", str(y), re.I):
            checks.append("CHECK %s implausible year %s" % (g, y))
    for g in G.values():
        for cf in g["conflicts"]:
            reviews.append("REVIEW merged %s: %s differs (%s kept, %s in %s)" % (g["id"], cf["field"], cf["kept"], cf["other"], cf["other_record"]))
    uncited = [g for g in G if g not in listed and G[g]["in_library"]]
    dropped_list = [g for g in G if G[g]["list_members"] and g not in listed]
    for rv in st["reviews"]:
        ga, gb = gmap.get(rv["a"], rv["a"]), gmap.get(rv["b"], rv["b"])
        if ga == gb:
            continue
        if not any({ga, gb} <= {gmap.get(k, k) for k in x} for x in fs):
            reviews.append("REVIEW possible duplicate %s ~ %s (%s) - add to merge or keep_separate" % (rv["a"], rv["b"], rv["basis"]))
    # 7. render outputs
    od = OUT
    os.makedirs(od, exist_ok=True)
    lib_out = []
    for g in listed + [x for x in uncited if x not in listed]:
        r = dict(G[g]["canonical"])
        r["key"] = r["id"]
        lib_out.append(r)
    cited_lib = [x for x in lib_out if x["id"] in listed]
    with open(os.path.join(od, "references.bib"), "w", encoding="utf-8") as fh:
        fh.write(B.to_bibtex(cited_lib))
    with open(os.path.join(od, "references.ris"), "w", encoding="utf-8") as fh:
        fh.write(B.to_ris(cited_lib))
    jdump(B.to_csl(cited_lib), os.path.join(od, "references.csl.json"))
    with open(os.path.join(od, "library_dedup.bib"), "w", encoding="utf-8") as fh:
        fh.write(B.to_bibtex(lib_out))
    out_files = write_manuscript(st, doc, live_blocks, render, ref_lines, numeric, style, sup, od, fmt, G)
    render_info = {k: v for k, v in out_files.items() if not (isinstance(v, str) and os.path.exists(v))}
    out_files = {k: v for k, v in out_files.items() if isinstance(v, str) and os.path.exists(v)}
    for k in render_info.get("latex_undefined") or []:
        checks.append("CHECK LaTeX: citation '%s' undefined after compiling" % k)
    for e in render_info.get("latex_errors") or []:
        reviews.append("REVIEW LaTeX error: %s" % e)
    if render_info.get("bst_changed"):
        fixed.append("FIXED \\bibliographystyle %s (target style %s)" % (render_info["bst_changed"], style))
    with open(os.path.join(od, "references_%s.txt" % style), "w", encoding="utf-8") as fh:
        fh.write("\n".join("%s%s" % (n, t) for _g, n, t in ref_lines) + "\n")
    # citation map
    with open(os.path.join(od, "citation_map.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        cols = ["point", "sentence", "section", "record", "number", "label", "old_marker", "change", "verdict", "basis", "in_library", "record_summary", "sentence_text"]
        w.writerow(cols)
        for row in cmap:
            w.writerow([row.get(c) if not isinstance(row.get(c), (list, dict)) else json.dumps(row.get(c), ensure_ascii=False) for c in cols])
    with open(os.path.join(od, "citation_map.jsonl"), "w", encoding="utf-8") as fh:
        for row in cmap:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    # numbering map old -> new
    old_num = {}
    for r in st["records"]:
        if r.get("origin") == "manuscript-list":
            old_num.setdefault(gmap.get(r["id"]), []).append(r["list_no"])
    renum = [OrderedDict([("record", g), ("old_numbers", old_num.get(g, [])), ("new_number", numbering.get(g) if numeric else None),
                          ("label", None if numeric else " ".join(S.authoryear_label(G[g]["canonical"], style))),
                          ("reference", t)]) for g, _n, t in ref_lines]
    for g in dropped_list:
        renum.append(OrderedDict([("record", g), ("old_numbers", old_num.get(g, [])), ("new_number", None), ("label", None),
                                  ("reference", "REMOVED from list: no longer cited")]))
    dedup = [OrderedDict([("canonical", g["id"]), ("members", g["members"]),
                          ("rules", uniq_rules([x for x in st["pair_log"] if x["decision"] == "merge" and x["a"] in g["members"] and x["b"] in g["members"]])),
                          ("fields_filled", g["filled"]), ("field_conflicts", g["conflicts"]),
                          ("sources", [byid[m].get("src") for m in g["members"] if m in byid])])
             for g in G.values() if len(g["members"]) > 1]
    _sep = {frozenset((x["a"], x["b"])) for x in st["pair_log"] if x["rule"] == "USER"}
    kept_apart = [x for x in st["pair_log"] if x["rule"] in ("N1", "USER") and x["decision"] == "distinct"] + \
                 [dict(x, decision="review") for x in st["reviews"]
                  if gmap.get(x["a"], x["a"]) != gmap.get(x["b"], x["b"]) and frozenset((x["a"], x["b"])) not in _sep]
    # 8. self-check of the rendered manuscript
    verify_out = self_check(out_files.get("manuscript"), fmt, numeric, len([1 for _ in ref_lines]), style)
    for c in verify_out["checks"]:
        checks.append("CHECK output: " + c)
    quality = OrderedDict([
        ("style", style), ("style_name", S.STYLES[style]), ("superscript", bool(sup)),
        ("input_citation_system", in_style), ("citation_points", sum(1 for p in doc.points.values() if p["groups"])),
        ("references_listed", len(ref_lines)), ("records_in_library", sum(1 for r in st["records"] if r.get("origin") == "library")),
        ("works_after_dedup", len(G)), ("duplicate_groups", len(dedup)), ("inserted", sum(1 for r in cmap if r["change"] == "inserted")),
        ("removed", sum(1 for r in cmap if r["change"] == "removed")), ("kept", sum(1 for r in cmap if r["change"] == "kept")),
        ("verified", Counter(r["verdict"] for r in cmap if r["change"] != "removed")),
        ("claim_sentences_uncovered", uncovered), ("no_cite_needed", no_need), ("evidence_insufficient", insufficient),
        ("uncited_library_records", uncited), ("dropped_list_entries", dropped_list),
        ("not_in_library", [g for g in listed if not G[g]["in_library"]]),
        ("missing_fields", ref_missing), ("output_self_check", verify_out), ("render", render_info), ("checks", checks), ("reviews", reviews), ("fixed", fixed)])
    jdump(quality, os.path.join(od, "quality.json"))
    jdump({"dedup_groups": dedup, "kept_apart_or_review": kept_apart}, os.path.join(od, "dedup_report.json"))
    jdump(renum, os.path.join(od, "numbering_map.json"))
    changes = change_records(st, doc, plan, meta_changes, renum, dedup, out_files, style, files)
    jdump(changes, os.path.join(od, "change_log.json"))
    # 9. result.json (first: report.md lists the same open items)
    status, reason = write_result(st, case, case_path, plan, quality, cmap, ref_lines, dedup, kept_apart, renum, meta_changes,
                                  changes, out_files, checks, G, style)
    write_report(st, quality, cmap, ref_lines, dedup, kept_apart, renum, meta_changes, out_files, os.path.join(od, "report.md"), G, style,
                 open_items=st.get("_open_items"))
    # console summary
    print("plan files: %s | ops applied: %d" % (", ".join(os.path.basename(f) for f in files) or "(none)", ops))
    print("style: %s%s | citation points %d | references %d | inserted %d removed %d | works %d (%d duplicate groups) | uncited library records %d" % (
        S.STYLES[style], " superscript" if sup else "", quality["citation_points"], len(ref_lines), quality["inserted"], quality["removed"],
        len(G), len(dedup), len(uncited)))
    print("verification: %s" % dict(quality["verified"]))
    for x in fixed[:10]:
        print(x)
    for x in checks:
        print(x)
    for x in reviews[:25]:
        print(x)
    if len(reviews) > 25:
        print("... %d more REVIEW lines in %s/quality.json" % (len(reviews) - 25, od))
    print("outputs: %s" % ", ".join(sorted(os.path.relpath(p, od) for p in out_files.values() if p)))
    print("result.json -> %s | status=%s (%s)" % (os.path.join(od, "result.json"), status, reason))
    return 0


def self_check(path, fmt, numeric, nrefs, style):
    out = {"checks": [], "first_appearance_order_ok": None, "all_numbers_listed": None}
    if not path or not os.path.exists(path) or fmt == "tex" or not numeric:
        return out
    try:
        ms = M.load(path)
    except Exception as e:
        out["checks"].append("re-reading the output failed: %s" % e)
        return out
    blocks = M.mark_sections(ms["blocks"])
    seen, nums_all = [], set()
    for b in blocks:
        if b["kind"] not in ("para", "caption", "table"):
            continue
        for m in M.find_markers(b["text"], mode="num"):
            if m["kind"] != "num":
                continue
            for n in m["nums"]:
                nums_all.add(n)
                if n not in seen:
                    seen.append(n)
    refs = [b for b in blocks if b["kind"] == "ref"]
    out["first_appearance_order_ok"] = seen == list(range(1, len(seen) + 1))
    out["all_numbers_listed"] = all(1 <= n <= nrefs for n in nums_all)
    out["numbers_cited"] = len(seen)
    out["list_entries_in_output"] = len(refs)
    if not out["first_appearance_order_ok"]:
        out["checks"].append("numbers not in first-appearance order: %s" % seen[:20])
    if not out["all_numbers_listed"]:
        out["checks"].append("cited numbers outside 1..%d" % nrefs)
    if refs and len(refs) != nrefs:
        out["checks"].append("reference list has %d entries, expected %d" % (len(refs), nrefs))
    return out


def write_manuscript(st, doc, live_blocks, render, ref_lines, numeric, style, sup, od, fmt, G):
    ms = st["manuscript"]
    files = {}
    if not ms:
        return files
    base = os.path.splitext(os.path.basename(ms["path"]))[0]
    ext = os.path.splitext(ms["path"])[1]
    out_path = os.path.join(od, "%s_revised%s" % (base, ext))
    ref_texts = ["%s%s" % (n, t) for _g, n, t in ref_lines]
    blocks = {b["id"]: b for b in st["blocks"]}
    ref_ids = [b["id"] for b in st["blocks"] if b["kind"] == "ref"]
    refhead = next((b for b in st["blocks"] if b["kind"] == "refhead"), None)
    if fmt in ("md", "txt", "tex"):
        src = M.read_text_file(ms["path"])
        if fmt == "md" and sup:
            pass
        # in-place splice when no block was moved/deleted; else rebuild in the new order
        moved = any(doc.blocks[b].get("moved") or doc.blocks[b].get("deleted") for b in doc.order)
        edits = []
        for bid, b in doc.blocks.items():
            if b.get("new_text") is not None and not b.get("deleted"):
                edits.append((blocks[bid]["span"][0], blocks[bid]["span"][1], b["new_text"]))
                continue
            if b.get("sents") and b.get("changed") is not None or (b.get("sents") and any(PH.search(s["text"]) for s in b["sents"])):
                new = doc.block_text(bid, render)
                ob = blocks[bid]
                if new != ob["text"] and not b.get("deleted"):
                    edits.append((ob["span"][0], ob["span"][1], new))
        # reference list
        if fmt == "tex" and refhead and refhead.get("tex") == "thebibliography":
            items = []
            for g, n, t in ref_lines:
                items.append("\\bibitem{%s} %s" % (G[g]["canonical"]["id"], tex_escape(t)))
            if ref_ids:
                a0 = blocks[ref_ids[0]]["span"][0]
                e0 = blocks[ref_ids[-1]]["span"][1]
                edits.append((a0, e0, "\n".join(items) + "\n"))
        elif fmt == "tex" and refhead and refhead.get("tex") == "bibtex":
            cmd = refhead.get("cmd", "")
            if cmd.startswith("\\bibliography{"):
                edits.append((refhead["span"][0], refhead["span"][1], "\\bibliography{references}"))
            bm = re.search(r"\\bibliographystyle\{([^}]*)\}", src)
            bst = pick_bst(style)
            if bm and bst and bm.group(1) != bst:
                edits.append((bm.start(), bm.end(), "\\bibliographystyle{%s}" % bst))
                files["bst_changed"] = "%s -> %s" % (bm.group(1), bst)
        elif fmt != "tex":
            if ref_ids:
                a0 = blocks[ref_ids[0]]["span"][0]
                e0 = blocks[ref_ids[-1]]["span"][1]
                sep = "\n"
                if len(ref_ids) > 1:
                    gap = src[blocks[ref_ids[0]]["span"][1]:blocks[ref_ids[1]]["span"][0]]
                    sep = gap if gap.strip() == "" and gap else "\n"
                edits.append((a0, e0, sep.join(ref_texts)))
            elif ref_texts:
                head = "\n\n## 参考文献\n\n" if any(B.CJK.search(b["text"]) for b in st["blocks"][:20]) else "\n\n## References\n\n"
                edits.append((len(src), len(src), head + "\n".join(ref_texts) + "\n"))
        if not moved:
            out = src
            for a0, e0, new in sorted(edits, key=lambda x: -x[0]):
                out = out[:a0] + new + out[e0:]
        else:
            # rebuild: header + blocks in new order (headings keep their '#' prefix) + reference list
            first = min(b["span"][0] for b in st["blocks"]) if st["blocks"] else 0
            parts = [src[:line_start(src, first)]]
            ed = {a0: (e0, new) for a0, e0, new in edits}
            for bid in doc.order:
                b = doc.blocks[bid]
                if b.get("deleted"):
                    continue
                ob = blocks[bid]
                if ob["kind"] == "ref":
                    continue
                ls = line_start(src, ob["span"][0])
                le = ob["span"][1]
                txt = src[ls:le]
                if ob["span"][0] in ed:
                    e0, new = ed[ob["span"][0]]
                    txt = src[ls:ob["span"][0]] + new
                parts.append(txt.strip("\n") + "\n\n")
                if ob["kind"] == "refhead":
                    parts.append("\n".join(ref_texts) + "\n\n")
            if ref_texts and not refhead:
                parts.append(("## 参考文献" if any(B.CJK.search(b["text"]) for b in st["blocks"][:20]) else "## References") + "\n\n" + "\n".join(ref_texts) + "\n")
            out = "".join(parts).rstrip() + "\n"
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(out)
        files["manuscript"] = out_path
        if fmt == "tex":
            if refhead and refhead.get("tex") == "bibtex":
                shutil.copyfile(os.path.join(od, "references.bib") if os.path.exists(os.path.join(od, "references.bib")) else out_path,
                                os.path.join(od, "references.bib")) if False else None
            files.update(compile_tex(out_path, od, os.path.join(od, "references.bib")))
        if fmt in ("md", "txt"):
            # Word copy + PDF preview of the revised manuscript
            expanded = M.md_to_blocks(out)
            dpath = os.path.join(od, "%s_revised.docx" % base)
            M.write_min_docx(dpath, expanded)
            files["manuscript_docx"] = dpath
            files.update(render_pdf(dpath, od, expanded))
    elif fmt == "docx":
        d = M.Docx(ms["path"])
        for bid, b in doc.blocks.items():
            ob = blocks[bid]
            if b.get("deleted") and "pidx" in ob and ob["kind"] != "ref":
                d.remove_para(ob["pidx"])
                continue
            if b.get("new_text") is not None and "pidx" in ob:
                d.set_para_text(ob["pidx"], b["new_text"])
                continue
            if ob["kind"] == "ref" or not b.get("sents"):
                continue
            new = doc.block_text(bid, render)
            if b.get("deleted"):
                d.remove_para(ob["pidx"])
                continue
            old = ob["text"]
            if new == old:
                continue
            if b.get("changed_text"):
                d.set_para_text(ob["pidx"], new)
            else:
                apply_diff_docx(d, ob["pidx"], old, new)
        # moves
        for bid in doc.order:
            if doc.blocks[bid].get("moved"):
                pass
        if any(doc.blocks[b].get("moved") for b in doc.order):
            reorder_docx(d, doc, blocks)
        if ref_ids:
            first = blocks[ref_ids[0]]["pidx"]
            d.set_para_text(first, ref_texts[0] if ref_texts else "")
            for bid in ref_ids[1:]:
                d.remove_para(blocks[bid]["pidx"])
            cur = first
            for t in ref_texts[1:]:
                cur = d.insert_para_after(cur, t, first)
        elif ref_texts:
            last = max(b["pidx"] for b in st["blocks"] if "pidx" in b)
            cur = d.insert_para_after(last, "参考文献" if any(B.CJK.search(b["text"]) for b in st["blocks"][:20]) else "References")
            for t in ref_texts:
                cur = d.insert_para_after(cur, t)
        d.save(out_path)
        files["manuscript"] = out_path
        try:
            d2 = M.Docx(out_path)
            dblocks = [("para", d2.para_text(p)[0], 0) for p in d2.paras]
            dblocks = [b for b in dblocks if b[1].strip()]
        except Exception:
            dblocks = None
        files.update(render_pdf(out_path, od, dblocks))
    return files


def line_start(src, pos):
    k = src.rfind("\n", 0, pos)
    return k + 1


def tex_escape(s):
    return s.replace("&", "\\&").replace("%", "\\%").replace("#", "\\#").replace("_", "\\_")


TOK = re.compile(r"\s+|[A-Za-z0-9\u00c0-\u024f]+|[\u3400-\u9fff]|.", re.S)


def tokenize(text):
    """Tokens with citation markers kept atomic: [(start, end, token, is_marker)]."""
    mk = sorted((m["start"], m["end"]) for m in M.find_markers(text))
    out, i = [], 0
    for a, b in mk + [(len(text), len(text))]:
        for m in TOK.finditer(text, i, a):
            out.append((m.start(), m.end(), m.group(0), False))
        if b > a:
            out.append((a, b, text[a:b], True))
        i = b
    return out


def apply_diff_docx(d, pidx, old, new):
    """Apply old->new as minimal run edits; markers are atomic, ^..^ in new text = superscript."""
    to, tn = tokenize(old), tokenize(new)
    sm = difflib.SequenceMatcher(None, [t[2] for t in to], [t[2] for t in tn], autojunk=False)
    edits = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        a0 = to[i1][0] if i1 < len(to) else len(old)
        e0 = to[i2 - 1][1] if i2 > i1 else a0
        pieces = []
        for _s, _e, tok, is_mk in tn[j1:j2]:
            for txt, sup, _it in M.rich_pieces(tok) if "^" in tok else [(tok.replace("*", ""), False, False)]:
                if pieces and pieces[-1][1] == sup:
                    pieces[-1] = (pieces[-1][0] + txt, sup)
                else:
                    pieces.append((txt, sup))
        edits.append((a0, e0, pieces))
    for a0, e0, pieces in sorted(edits, key=lambda x: -x[0]):
        if not pieces:
            d.replace_ranges(pidx, [(a0, e0, "", False)])
            continue
        # insert pieces right-to-left at the same point so they end up in order
        d.replace_ranges(pidx, [(a0, e0, pieces[-1][0], pieces[-1][1])])
        for txt, sup in reversed(pieces[:-1]):
            d.replace_ranges(pidx, [(a0, a0, txt, sup)])


def reorder_docx(d, doc, blocks):
    els = []
    for bid in doc.order:
        ob = blocks[bid]
        if "pidx" in ob and not doc.blocks[bid].get("deleted"):
            els.append(d.paras[ob["pidx"]])
    if not els:
        return
    parent = d._parent(els[0])
    els = [e for e in els if d._parent(e) is parent]  # paragraphs inside tables stay where they are
    pos = min(list(parent).index(e) for e in els if e in list(parent))
    for e in els:
        if e in list(parent):
            parent.remove(e)
    for i, e in enumerate(els):
        parent.insert(pos + i, e)


def render_pdf(path, od, blocks=None):
    """LibreOffice rendering of the output; without LibreOffice a PyMuPDF text-layout preview of the same content."""
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        if blocks:
            pdf = M.write_preview_pdf(os.path.splitext(os.path.join(od, os.path.basename(path)))[0] + "_preview.pdf", blocks)
            if pdf:
                return {"preview_pdf": pdf}
        return {"preview_note": None}
    try:
        subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", od, path], capture_output=True, timeout=120)
        pdf = os.path.splitext(os.path.join(od, os.path.basename(path)))[0] + ".pdf"
        if os.path.exists(pdf):
            return {"preview_pdf": pdf}
    except Exception:
        pass
    return {}


BST = {"ieee": ["IEEEtran", "ieeetr"], "apa7": ["apalike", "plainnat"], "gbt7714-numeric": ["gbt7714-numerical", "unsrt"],
       "gbt7714-authoryear": ["gbt7714-author-year", "plainnat"], "vancouver": ["vancouver", "unsrt"]}


def pick_bst(style):
    for b in BST.get(style, []):
        if shutil.which("kpsewhich"):
            r = subprocess.run(["kpsewhich", b + ".bst"], capture_output=True, text=True)
            if r.stdout.strip():
                return b
    return None


def compile_tex(path, od, bib=None):
    """Compile a copy under /app/work/cite/latex; copy back the PDF and the log."""
    eng = None
    src = M.read_text_file(path)
    if B.CJK.search(src) or "xeCJK" in src or "ctex" in src:
        eng = shutil.which("xelatex")
    eng = eng or shutil.which("pdflatex") or shutil.which("xelatex")
    if not eng:
        return {}
    d = os.path.join(wd(), "latex")
    os.makedirs(d, exist_ok=True)
    name = os.path.splitext(os.path.basename(path))[0]
    shutil.copyfile(path, os.path.join(d, os.path.basename(path)))
    if bib and os.path.exists(bib):
        shutil.copyfile(bib, os.path.join(d, os.path.basename(bib)))
    inp = st_input_dir()
    for f in glob.glob(os.path.join(inp, "**", "*"), recursive=True):  # figures, .sty, .cls, .bst next to the source
        if os.path.isfile(f) and os.path.splitext(f)[1].lower() in (".png", ".jpg", ".jpeg", ".pdf", ".eps", ".sty", ".cls", ".bst", ".tex") \
                and not os.path.exists(os.path.join(d, os.path.basename(f))):
            shutil.copyfile(f, os.path.join(d, os.path.basename(f)))
    try:
        exe = shutil.which("latexmk")
        if exe:
            subprocess.run([exe, "-xelatex" if eng.endswith("xelatex") else "-pdf", "-interaction=nonstopmode", "-f", os.path.basename(path)],
                           cwd=d, capture_output=True, timeout=240)
        else:
            subprocess.run([eng, "-interaction=nonstopmode", os.path.basename(path)], cwd=d, capture_output=True, timeout=120)
            if shutil.which("bibtex"):
                subprocess.run(["bibtex", name], cwd=d, capture_output=True, timeout=60)
            for _ in range(2):
                subprocess.run([eng, "-interaction=nonstopmode", os.path.basename(path)], cwd=d, capture_output=True, timeout=120)
    except Exception as e:
        return {"latex_error": str(e)[:200]}
    out = {}
    for ext, key in ((".pdf", "preview_pdf"), (".log", "latex_log"), (".bbl", "latex_bbl")):
        f = os.path.join(d, name + ext)
        if os.path.exists(f):
            shutil.copyfile(f, os.path.join(od, name + ext))
            out[key] = os.path.join(od, name + ext)
    log = M.read_text_file(os.path.join(d, name + ".log")) if os.path.exists(os.path.join(d, name + ".log")) else ""
    out["latex_undefined"] = sorted(set(re.findall(r"Citation `([^']+)'[^\n]*undefined", log)))
    out["latex_errors"] = re.findall(r"^! .*$", log, re.M)[:5]
    return out


def st_input_dir():
    st = jload(os.path.join(wd(), "state.json"), {}) or {}
    return st.get("input") or "/input"


def change_records(st, doc, plan, meta_changes, renum, dedup, out_files, style, files):
    recs = []
    for p in doc.points.values():
        if p.get("added"):
            recs.append({"type": "citation_inserted", "point": "C%d" % p["pid"], "records": p["added"], "basis": [x for x in as_list(p.get("basis")) if x]})
        if p.get("removed"):
            recs.append({"type": "citation_removed", "point": "C%d" % p["pid"], "records": p["removed"], "old_marker": p.get("raw")})
    for e in as_list(plan.get("edits")):
        recs.append({"type": "text_edit", "op": e.get("op"), "detail": {k: v for k, v in e.items() if k != "op"}})
    for x in renum:
        if x["old_numbers"] and x["new_number"] and x["old_numbers"] != [x["new_number"]]:
            recs.append({"type": "renumbered", "record": x["record"], "old": x["old_numbers"], "new": x["new_number"]})
        elif x["new_number"] is None and x["reference"].startswith("REMOVED"):
            recs.append({"type": "list_entry_removed", "record": x["record"], "old": x["old_numbers"]})
    for g in dedup:
        recs.append({"type": "merged_duplicates", "canonical": g["canonical"], "members": g["members"], "rules": [r["rule"] for r in g["rules"]]})
    for m in meta_changes:
        recs.append(dict(type="metadata_corrected", **m))
    recs.append({"type": "reformatted", "style": style, "outputs": sorted(os.path.basename(v) for v in out_files.values() if v)})
    return recs


def md_cell(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def uniq_rules(xs):
    out, seen = [], set()
    for x in xs:
        k = x["rule"]
        if k not in seen:
            seen.add(k)
            out.append(OrderedDict([("a", x["a"]), ("b", x["b"]), ("rule", x["rule"]), ("basis", x["basis"])]))
    return out


def uniq(xs):
    out = []
    for x in xs:
        if x not in out:
            out.append(x)
    return out


def write_report(st, q, cmap, ref_lines, dedup, kept_apart, renum, meta, out_files, path, G, style, open_items=None):
    L = ["# Citation management report", "",
         "Manuscript: `%s` (%s, sha256 %s). Library: %s." % (
             os.path.relpath(st["manuscript"]["path"], st["input"]) if st.get("manuscript") else "-", (st.get("manuscript") or {}).get("format"),
             (st.get("manuscript") or {}).get("sha256_16"), ", ".join("`%s` (%s, %d records)" % (x["file"], x["format"], x["records"]) for x in st["lib_files"]) or "none"),
         "", "Target style: **%s**%s. Citation points: %d; references listed: %d; inserted %d, removed %d, kept %d." % (
             S.STYLES[style], " (superscript)" if q["superscript"] else "", q["citation_points"], q["references_listed"], q["inserted"], q["removed"], q["kept"]),
         "", "## Open items", ""]
    oi = open_items or {}
    sec = [("Checks (must fix)", q["checks"]),
           ("Claims without a supporting record in the library (citation needed - author to supply a source or soften/delete the claim)",
            ["%s: \"%s\" - %s" % (sid, strip_markers(sentence_text(st, sid) or "")[:160], why) for sid, why in q["evidence_insufficient"].items()]),
           ("Entries that could not be verified against the library", oi.get("unverified") or []),
           ("To confirm by the author", uniq(list(q["reviews"]) + list(oi.get("manual") or []))),
           ("Other uncertainties", oi.get("other") or [])]
    if not any(v for _k, v in sec):
        L.append("- none")
    for title, items in sec:
        if items:
            L += ["**%s**" % title, ""] + ["- %s" % x for x in items] + [""]
    L += ["", "## Citation points (sentence -> record -> basis)", "", "| point | sentence id | sentence | record | no./label | change | verdict | basis |", "|-|-|-|-|-|-|-|-|"]
    for r in cmap:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (r["point"], r["sentence"], md_cell((r.get("sentence_text") or "")[:140]), r["record"], r["number"] or r["label"] or "",
                                                       r["change"], r["verdict"] or "", md_cell((r["basis"] or "")[:160])))
    L += ["", "## Reference list (%s)" % S.STYLES[style], ""]
    for g, n, t in ref_lines:
        L.append("- %s%s  `%s`" % (n, t, g))
    L += ["", "## Numbering (old -> new)", "", "| record | old | new |", "|-|-|-|"]
    for x in renum:
        L.append("| %s | %s | %s |" % (x["record"], ",".join(map(str, x["old_numbers"])) or "-", x["new_number"] or x["label"] or "removed"))
    L += ["", "## Duplicates merged", ""]
    for g in dedup:
        L.append("- **%s** <- %s: %s" % (g["canonical"], ", ".join(m for m in g["members"] if m != g["canonical"]), "; ".join("%s %s" % (r["rule"], r["basis"]) for r in g["rules"])))
    if kept_apart:
        L += ["", "Kept apart / to review:", ""]
        for x in kept_apart:
            L.append("- %s / %s: %s %s" % (x["a"], x["b"], x.get("rule"), x.get("basis")))
    L += ["", "## Metadata corrections", ""]
    for m in meta:
        L.append("- %s.%s: '%s' -> '%s' (%s)" % (m["record"], m["field"], m["old"], m["new"], m["basis"]))
    desc = {"citation_map": "every citation point: sentence, record, number, old marker, change, verdict, basis", "numbering_map": "old -> new numbers",
            "dedup_report": "merged groups, rules and evidence", "change_log": "all changes", "references": "reference list / exports", "quality": "checks",
            "library_dedup": "deduplicated library", "_revised": "revised manuscript", "_preview": "rendered preview"}
    L += ["", "## Outputs", ""] + ["- `%s` %s" % (f, next((v for k, v in desc.items() if k in f), "")) for f in sorted(C.list_outputs(OUT)) if f != "report.md"]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


FIELD_MAP = [
    (r"unverif|fabricat|invalid|dangling|orphan|hallucinat|not_?found|not_?in_?lib|missing_ref|problem_ref|未核验|无法核验|虚构|编造|悬空|无效|不存在|查不到", "problem_refs"),
    (r"(manuscript|revised|paper|document|稿件|修订).*(path|file|文件)$|^(output|revised|result)_?(path|file)$", "manuscript_path"),
    (r"^(deliverables?|artifacts?|outputs?|output_files|files|产物|交付物?)$", "outputs"),
    (r"(^|_)(bib|bibtex|ris|csl|endnote|zotero)($|_)", "formats"),
    (r"manuscript|revised|draft|document|稿件|正文|修订|成品|target|artifact|deliverable|产物|output_file|edited|(^|_)(tex|latex|docx|word|paper)($|_)", "manuscript"),
    (r"reference_list|references|bibliograph|参考文献|文献表|ref_list|reflist|formatted", "references"),
    (r"citation_map|mapping|citations|引用|citation_points|in_text|marker|anchor|claim", "citations"),
    (r"dedup|duplicate|merge|去重|合并|归并", "dedup"),
    (r"renumber|numbering|编号|order", "numbering"),
    (r"verif|check|核验|validation|consisten|一致|quality|issues|problems|问题|错误|error", "verification"),
    (r"format|convert|style|格式|转换|bibtex|ris|export", "formats"),
    (r"change|diff|修改|改动|log|history|record|版本|version", "changes"),
    (r"source|provenance|来源|evidence|证据|trace|library|文献库", "sources"),
    (r"manual|human|人工|confirm|确认|todo|pending", "manual"),
    (r"uncertain|不确定|limitation|gap|缺口|风险|risk|boundary|边界", "uncertainties"),
    (r"metadata|元数据|field|字段", "metadata"),
    (r"summary|stat|统计|overview|概要|report", "summary"),
]


def field_key(f):
    k = C.best_key(f, FIELD_MAP, broad=("formats",))
    if k == "manuscript" and re.search(r"(path|file|文件)$", str(f), re.I):
        return "manuscript_path"  # revised_manuscript_path: a path string, not the manuscript record
    if k == "references" and re.search(r"bibtex|(^|_)bib($|_)|\.bib$", str(f), re.I):
        return "formats"  # bibliography_bibtex: the BibTeX export, not the formatted list
    return k


def write_draft_result(st, case, case_path):
    contract, fields = C.find_contract(case) if case else (None, [])
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", "partial"),
                       ("status_reason", "draft written by cite.py load before any decisions; run cite.py build")])
    for f in fields:
        res.setdefault(f, None)
    res["sources"] = {"manuscript": st.get("manuscript"), "library": st["lib_files"]}
    res["uncertainties"] = st["problems"]
    jdump(res, os.path.join(OUT, "result.json"))


def write_result(st, case, case_path, plan, q, cmap, ref_lines, dedup, kept_apart, renum, meta, changes, out_files, checks, G, style):
    contract, fields = C.find_contract(case) if case else (None, [])
    specs = C.contract_specs(contract) if contract else {}
    sf = jload(os.path.join(wd(), "status.json"), {}) or {}
    user = dict(plan.get("fields") or {})
    user.update(sf.get("fields") or {})
    rel = lambda p: os.path.relpath(p, OUT) if p else None  # noqa: E731
    manual = [x for x in q["reviews"]] + ["%s: %s" % (k, v) for k, v in q["evidence_insufficient"].items()] + as_list(plan.get("manual_confirmation"))
    for gid, g in G.items():
        for f in g["filled"]:
            if "manuscript reference list" in str(f.get("from")) and gid in {x["record"] for x in cmap}:
                manual.append("confirm %s.%s = '%s' (taken from the manuscript's own reference list; the library record lacks it)" % (gid, f["field"], f["value"]))
    nc = [r for r in cmap if r["verdict"] == "not_checked" and r["change"] != "removed"]
    if nc:
        manual.append("%d citation point(s) kept without a claim-level check (verdict not_checked): %s" % (
            len(nc), ", ".join("%s->%s" % (r["sentence"], r["record"]) for r in nc[:12])))
    uncert = as_list(plan.get("uncertainties")) + ["open check: " + c for c in checks] + st["problems"]
    if not shutil.which("soffice") and not shutil.which("libreoffice") and (st.get("manuscript") or {}).get("format") in ("docx", "md", "txt"):
        uncert.append("LibreOffice not available: the PDF/PNG preview is a text rendering of the revised manuscript, not a Word layout"
                      if out_files.get("preview_pdf") else "LibreOffice not available: no PDF preview rendered")
    if q["not_in_library"]:
        uncert.append("references not in the provided library (existence not verifiable offline): %s" % ", ".join(q["not_in_library"]))
    for g in q["dropped_list_entries"]:
        gg = G.get(g, {})
        if not gg.get("in_library"):
            uncert.append("list entry %s (%s) is not in the library and could not be verified; it is no longer cited and was removed from the list" % (
                ",".join(gg.get("list_members") or [g]), rec_line(gg.get("canonical") or {}, 70)))
        else:
            uncert.append("list entry %s (%s) is no longer cited and was removed from the list" % (",".join(gg.get("list_members") or [g]), g))
    for sid, why in q["evidence_insufficient"].items():
        uncert.append("claim %s has no supporting record in the library: %s" % (sid, why))
    uncert, manual = uniq(uncert), uniq(manual)
    _unv = [u for u in uncert if re.search(r"not in the (provided )?library|could not be verified", u)]
    for x in as_list(plan.get("keep_separate")):
        uncert.append("records %s kept separate (similar but not the same version/work) - confirm if the task expects one entry" % " / ".join(as_list(x.get("ids") if isinstance(x, dict) else x)))
    _ei = ["%s: %s" % (k, v) for k, v in q["evidence_insufficient"].items()]
    st["_open_items"] = {"unverified": _unv, "manual": [m for m in manual if m not in q["reviews"] and m not in _ei],
                         "other": [u for u in uncert if u not in _unv and not u.startswith("claim ") and not u.startswith("open check: ")]}
    vals = {
        "manuscript": OrderedDict([("file", rel(out_files.get("manuscript"))), ("word_copy", rel(out_files.get("manuscript_docx"))),
                                   ("preview_pdf", rel(out_files.get("preview_pdf"))), ("format", (st.get("manuscript") or {}).get("format")),
                                   ("original", os.path.relpath(st["manuscript"]["path"], st["input"]) if st.get("manuscript") else None)]),
        "references": [OrderedDict([("number", n.strip(" []") or None), ("record", g), ("text", t)]) for g, n, t in ref_lines],
        "citations": cmap, "dedup": {"groups": dedup, "kept_apart_or_review": kept_apart}, "numbering": renum,
        "verification": OrderedDict([("verdicts", q["verified"]), ("checks", checks), ("reviews", q["reviews"]),
                                     ("claim_sentences_uncovered", q["claim_sentences_uncovered"]), ("not_in_library", q["not_in_library"]),
                                     ("missing_fields", q["missing_fields"]), ("output_self_check", q["output_self_check"]),
                                     ("metadata_mismatches", st["mismatches"])]),
        "formats": OrderedDict([("style", style), ("style_name", S.STYLES[style]), ("bibtex", "references.bib"), ("ris", "references.ris"),
                                ("csl_json", "references.csl.json"), ("formatted", "references_%s.txt" % style), ("library_dedup", "library_dedup.bib")]),
        "changes": changes, "sources": OrderedDict([("manuscript", st.get("manuscript")), ("library_files", st["lib_files"]),
                                                    ("full_texts", st["fulltexts"])]),
        "manual": uniq(manual), "uncertainties": uniq(uncert), "metadata": meta,
        "problem_refs": OrderedDict([("not_in_library", q["not_in_library"]),
                                     ("removed_citations", [r for r in cmap if r.get("change") == "removed"]),
                                     ("dropped_list_entries", q["dropped_list_entries"]),
                                     ("claims_without_support", q["evidence_insufficient"])]),
        "manuscript_path": rel(out_files.get("manuscript")),
        "outputs": C.list_outputs(OUT),
        "summary": OrderedDict((k, q[k]) for k in ("style", "citation_points", "references_listed", "inserted", "removed", "kept",
                                                   "works_after_dedup", "duplicate_groups")),
    }
    status = sf.get("status") or plan.get("status")
    auto = "success" if not checks else "partial"
    if status not in ("success", "partial", "cannot_determine", "failed", "refused") or (status == "success" and checks):
        status = auto
    reason = sf.get("status_reason") or plan.get("status_reason") or (
        "revised manuscript + synchronised %s reference list; %d citation points traced to library records" % (S.STYLES[style], q["citation_points"])
        if status == "success" else "%d open check(s) (see report.md)" % len(checks))
    res = OrderedDict([("case_id", C.case_id(case, case_path) if case_path else "unknown"), ("status", status), ("status_reason", reason)])
    mapping = []
    for f in fields:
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
            mapping.append("%s <- NOT MAPPED (give it in plan.json \"fields\")" % f)
            continue
        exp = (specs.get(f) or {}).get("type")
        if exp and not C.type_ok(v, exp):
            v = C.coerce(v, exp)
        res[f] = v
        mapping.append("%s <- %s" % (f, k))
    for f, v in user.items():
        res.setdefault(f, v)
    strict = C.strict_schema(contract) if contract else False
    for _pdf in glob.glob(os.path.join(OUT, "*.pdf")):
        if not glob.glob(os.path.splitext(_pdf)[0] + "_preview*.png"):
            C.png_preview(_pdf, OUT)
    _unc = [v for k, v in res.items() if re.search(r"uncertain|不确定", str(k))]
    _unc = _unc[0] if _unc and isinstance(_unc[0], list) else (locals().get("uncert") or [])
    _limits = C.split_uncertainties(_unc)

    extra = OrderedDict([("all_outputs", C.list_outputs(OUT)), ("limits", _limits), ("outputs", {k: rel(v) for k, v in out_files.items() if v}), ("summary", vals["summary"]),
                         ("sources", vals["sources"]), ("change_records", changes), ("manual_confirmation", manual),
                         ("uncertainties", uncert)])
    if strict:
        jdump(extra, os.path.join(OUT, "result_details.json"))
    else:
        for k, v in extra.items():
            res.setdefault(k, v)
    jdump(res, os.path.join(OUT, "result.json"))
    copied = []
    for fn in C.contract_files(contract) if contract else []:
        base = os.path.basename(fn).lower()
        ext = os.path.splitext(base)[1]
        src = None
        if ext == ".bib":
            src = os.path.join(OUT, "references.bib")
        elif ext == ".ris":
            src = os.path.join(OUT, "references.ris")
        elif ext in (".docx", ".tex", ".md", ".txt") and re.search(r"manus|draft|revis|paper|稿|正文|main|article|output", base) and out_files.get("manuscript"):
            src = out_files.get("manuscript") if out_files["manuscript"].endswith(ext) else out_files.get("manuscript_docx") if ext == ".docx" else None
        elif ext in (".txt", ".md") and re.search(r"ref|bib|文献", base):
            src = os.path.join(OUT, "references_%s.txt" % style)
        elif ext == ".csv" and re.search(r"cit|map|引用", base):
            src = os.path.join(OUT, "citation_map.csv")
        elif ext in (".json", ".jsonl") and re.search(r"cit|map", base):
            src = os.path.join(OUT, "citation_map.jsonl")
        elif ext == ".json" and re.search(r"dedup|dup|merge", base):
            src = os.path.join(OUT, "dedup_report.json")
        elif ext == ".json" and re.search(r"change|log", base):
            src = os.path.join(OUT, "change_log.json")
        elif ext == ".md" and re.search(r"report|change|log|qa", base):
            src = os.path.join(OUT, "report.md")
        elif ext == ".pdf" and out_files.get("preview_pdf"):
            src = out_files["preview_pdf"]
        dst = fn if os.path.isabs(fn) else os.path.join(OUT, fn)
        if src and os.path.exists(src) and os.path.abspath(src) != os.path.abspath(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            copied.append(os.path.relpath(dst, OUT))
        elif not src:
            mapping.append("contract file %s: NOT PRODUCED (no matching output)" % fn)
    for mline in mapping:
        print("contract: " + mline)
    if copied:
        print("contract files: " + ", ".join(copied))
    return status, reason


# ============================================================== check (optional online DOI lookups)
def cmd_check(a):
    st = jload(os.path.join(wd(), "state.json"))
    q = jload(os.path.join(OUT, "quality.json"), {})
    if not st:
        print("run load/build first")
        return 1
    print("self-check: %s" % json.dumps(q.get("output_self_check"), ensure_ascii=False))
    if not a.online:
        print("offline: DOIs checked for syntax only (use --online to query doi.org / Crossref, 5 s timeout each)")
        return 0
    import urllib.request
    res = []
    for gid, g in st["groups"].items():
        d = g["canonical"].get("doi")
        if not d:
            continue
        url = "https://api.crossref.org/works/" + d
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "cite-skill/1.0"})
            with urllib.request.urlopen(req, timeout=5) as r:
                msg = json.loads(r.read().decode("utf-8")).get("message", {})
            t = (msg.get("title") or [""])[0]
            y = str(((msg.get("issued") or {}).get("date-parts") or [[None]])[0][0])
            sim = D.title_sim(t, g["canonical"].get("title"))
            res.append({"record": gid, "doi": d, "resolved": True, "crossref_title": t, "crossref_year": y, "title_similarity": round(sim, 2),
                        "year_match": y == g["canonical"].get("year")})
            print("%s doi %s -> '%s' (%s) sim %.2f%s" % (gid, d, t[:70], y, sim, "" if sim > 0.85 and y == g["canonical"].get("year") else "  <- MISMATCH"))
        except Exception as e:
            res.append({"record": gid, "doi": d, "resolved": False, "error": str(e)[:120]})
            print("%s doi %s -> not resolved (%s)" % (gid, d, str(e)[:80]))
            if "timed out" in str(e) or "Name or service" in str(e) or "Network" in str(e):
                print("network unavailable - stopping online checks")
                break
    jdump(res, os.path.join(OUT, "doi_check.json"))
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
    p.add_argument("--task-md", default="/input/task.md")
    p.add_argument("--manuscript", default=None)
    p = sub.add_parser("read")
    p.add_argument("--part", type=int, default=1)
    p.add_argument("--part-chars", type=int, default=12000)
    p.add_argument("--block", default=None)
    p.add_argument("--library", action="store_true")
    p.add_argument("--abstracts", action="store_true")
    p.add_argument("--abstract-chars", type=int, default=800)
    p.add_argument("--suggest", action="store_true")
    p.add_argument("--ref", default=None)
    p.add_argument("--find", default=None)
    p = sub.add_parser("build")
    p.add_argument("--plan", default=None)
    p = sub.add_parser("check")
    p.add_argument("--online", action="store_true")
    a = ap.parse_args(argv)
    WORK, OUT = a.work, a.out
    if a.cmd == "build" and not a.plan:
        a.plan = os.path.join(wd(), "plan.json")
    fn = {"load": cmd_load, "read": cmd_read, "build": cmd_build, "check": cmd_check}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 1
    return fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
