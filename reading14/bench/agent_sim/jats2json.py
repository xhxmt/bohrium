#!/usr/bin/env python3
"""JATS XML -> {doi,title,authors,license,paragraphs[{paragraph_id, section, text}]} (mock of the organiser's material)."""
import json, re, sys, hashlib
import xml.etree.ElementTree as ET


def text_of(el):
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def convert(path):
    raw = open(path, "rb").read()
    root = ET.fromstring(raw)
    meta = root.find(".//article-meta")
    doi = next((x.text for x in meta.iter("article-id") if x.get("pub-id-type") == "doi"), None)
    title = text_of(meta.find(".//article-title"))
    authors = []
    for c in meta.iter("contrib"):
        if c.get("contrib-type", "author") == "author":
            n = c.find(".//name")
            if n is not None:
                authors.append(("%s %s" % (text_of(n.find("given-names")) if n.find("given-names") is not None else "",
                                           text_of(n.find("surname")))).strip())
    m = re.search(rb"https?://creativecommons\.org/licenses/[a-z\-]+/[0-9.]+/?", raw)
    lic = m.group(0).decode() if m else None
    paras = []
    ab = meta.find("abstract")
    if ab is not None:
        for i, p in enumerate(ab.iter("p"), 1):
            paras.append({"paragraph_id": "abs-p%d" % i, "section": "Abstract", "text": text_of(p)})
    body = root.find(".//body")

    def walk(sec, path, sid):
        t = sec.find("title")
        name = path + ([text_of(t)] if t is not None else [])
        k = 0
        for ch in sec:
            if ch.tag == "p":
                k += 1
                paras.append({"paragraph_id": "%s-p%d" % (sid, k), "section": " > ".join(name), "text": text_of(ch)})
            elif ch.tag in ("table-wrap", "fig"):
                cap = ch.find("caption")
                lab = ch.find("label")
                if cap is not None:
                    paras.append({"paragraph_id": ch.get("id") or "%s-%s%d" % (sid, ch.tag, k), "section": " > ".join(name),
                                  "kind": "caption", "text": ((text_of(lab) + " ") if lab is not None else "") + text_of(cap)})
            elif ch.tag == "sec":
                walk(ch, name, ch.get("id") or sid + "-s")
    for s in body.findall("sec"):
        walk(s, [], s.get("id") or "sec")
    return {"doi": doi, "title": title, "authors": authors, "license": lic,
            "sha256": hashlib.sha256(raw).hexdigest(), "paragraphs": paras}


if __name__ == "__main__":
    d = convert(sys.argv[1])
    print(json.dumps({k: (v if k != "paragraphs" else len(v)) for k, v in d.items()}, ensure_ascii=False))
    print([(p["paragraph_id"], p["section"][:40], p["text"][:60]) for p in d["paragraphs"][:6]])
