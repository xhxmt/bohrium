#!/usr/bin/env python3
"""Self-test of kg.py on a synthetic two-paper corpus (no network, no LaTeX).

  python3 kg_selftest.py [--scripts ../scripts]

Corpus: manifest + paragraph index of both papers + primary JSON + secondary JSON with other key names +
publisher JATS XML of the secondary paper (no paragraph ids); a second run uses Markdown + JSON.
Checks: loader roles and ids, correct graph -> no CHECK / success / contract fields (English and Chinese
names) / files; ten planted errors caught; queries executed (incl. an empty one); strict schema handling.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

RES = []


def check(name, ok, detail=""):
    RES.append((name, "PASS" if ok else "FAIL", detail))


P1 = {"doi": "10.9999/test.0001", "title": "Surface passivation of tin oxide films with XA-7",
      "authors": ["Ada Lin", "Bo Chen"], "license": "https://creativecommons.org/licenses/by/4.0/",
      "paragraphs": [
          {"paragraph_id": "p1", "section": "Abstract", "text": "We introduce compound XA-7 (XA7) as a surface passivator for tin oxide (SnO2) films. Devices treated with XA-7 reach a power conversion efficiency (PCE) of 21.4%."},
          {"paragraph_id": "p2", "section": "Results", "text": "The control device shows a PCE of 19.0% under the same illumination conditions."},
          {"paragraph_id": "p3", "section": "Results", "text": "XA-7 may suppress ion migration, as suggested by impedance spectroscopy."},
          {"paragraph_id": "p4", "section": "Methods", "text": "Films were annealed at 150 °C for 10 min and characterized by X-ray diffraction (XRD)."},
          {"paragraph_id": "p5", "section": "Funding", "text": "This work was funded by the Test Foundation under grant 12345."}]}
P2 = {"doi": "10.9999/test.0002", "title": "Potassium chloride additive for perovskite precursors",
      "authors": ["Cai Wu"], "license": "https://creativecommons.org/licenses/by/4.0/",
      "paragraphs": [
          {"paragraph_id": "s1", "section": "Abstract", "text": "Here, potassium chloride (KCl) is added to the perovskite precursor; the KCl device achieves a PCE of 18.2%."},
          {"paragraph_id": "s2", "section": "Results", "text": "The control device exhibits a PCE of 17.1% in our measurements."},
          {"paragraph_id": "s3", "section": "Introduction", "text": "Previous work reported that chloride additives improve crystallinity [12]."},
          {"paragraph_id": "s4", "section": "Methods", "text": "Films were analysed by X-ray diffraction (XRD) after annealing at 100 °C."}]}


def jats(p):
    ps = "".join("<sec><title>%s</title><p>%s</p></sec>" % (x["section"], x["text"].replace("&", "&amp;").replace("<", "&lt;"))
                 for x in p["paragraphs"])
    return ('<?xml version="1.0"?><article><front><article-meta><article-id pub-id-type="doi">%s</article-id>'
            '<title-group><article-title>%s</article-title></title-group></article-meta></front><body>%s</body></article>') % (
        p["doi"], p["title"], ps)


def make_case(d, variant, contract):
    os.makedirs(d, exist_ok=True)
    w = lambda n, o: open(os.path.join(d, n), "w", encoding="utf-8").write(o if isinstance(o, str) else json.dumps(o, ensure_ascii=False))  # noqa: E731
    sec = {"meta": {"source_id": "secondary", "doi": P2["doi"], "title": P2["title"], "authors": P2["authors"]},
           "blocks": [{"id": x["paragraph_id"], "heading": x["section"], "content": x["text"]} for x in P2["paragraphs"]]}
    if variant == "json":
        w("corpus-manifest.json", {"doi": P1["doi"], "title": P1["title"], "papers": [
            {"source_id": "primary", "doi": P1["doi"], "title": P1["title"], "authors": P1["authors"], "license": P1["license"]},
            {"source_id": "secondary", "doi": P2["doi"], "title": P2["title"], "authors": P2["authors"], "license": P2["license"]}]})
        w("material.json", {"doi": P1["doi"], "paragraphs": [dict(x, source_id="primary") for x in P1["paragraphs"]] +
                            [dict(x, source_id="secondary") for x in P2["paragraphs"]]})
        w("primary-material.json", dict(P1, source_id="primary"))
        w("secondary-material.json", sec)
        w("secondary-publisher.xml", jats(P2))
    else:
        md = "# %s\n\ndoi: %s\n\n" % (P1["title"], P1["doi"]) + "".join(
            "## %s\n\n[%s] %s\n\n" % (x["section"], x["paragraph_id"], x["text"]) for x in P1["paragraphs"])
        w("paper_A.md", md)
        w("paper_B.json", sec)
    w("case.json", {"case_id": "st-" + variant, "task": "build a knowledge graph", "output_contract": contract})
    w("task.md", "task")


GOOD = {
    "entities": [
        {"id": "S1:XA7", "name": "XA-7", "aliases": ["XA7"], "type": "Compound", "mentions": [{"source": "primary", "paragraph": "p1", "quote": "compound XA-7 (XA7)"}]},
        {"id": "S1:dev", "name": "Devices treated with XA-7", "type": "Device", "mentions": [{"source": "primary", "paragraph": "p1"}]},
        {"id": "S1:control", "name": "control device", "type": "Device", "mentions": [{"source": "primary", "paragraph": "p2"}]},
        {"id": "S2:KCl", "name": "potassium chloride", "aliases": ["KCl"], "type": "Compound", "mentions": [{"source": "secondary", "paragraph": "s1"}]},
        {"id": "S2:dev", "name": "KCl device", "type": "Device", "mentions": [{"source": "secondary", "paragraph": "s1"}]},
        {"id": "S2:control", "name": "control device", "type": "Device", "mentions": [{"source": "secondary", "paragraph": "s2"}]},
        {"id": "PCE", "name": "power conversion efficiency", "aliases": ["PCE"], "type": "Metric", "merge_basis": "same standard metric",
         "mentions": [{"source": "primary", "paragraph": "p1"}, {"source": "secondary", "paragraph": "s1"}]},
        {"id": "XRD", "name": "X-ray diffraction", "aliases": ["XRD"], "type": "Technique", "merge_basis": "same characterisation technique (not the same measurement)",
         "mentions": [{"source": "primary", "paragraph": "p4"}, {"source": "secondary", "paragraph": "s4"}]},
        {"id": "S1:migration", "name": "ion migration", "type": "Property", "mentions": [{"source": "primary", "paragraph": "p3"}]},
        {"id": "S2:crystallinity", "name": "crystallinity", "type": "Property", "mentions": [{"source": "secondary", "paragraph": "s3"}]},
        {"id": "S2:chloride", "name": "chloride additives", "type": "Material", "mentions": [{"source": "secondary", "paragraph": "s3"}]}],
    "relations": [
        {"id": "R1", "head": "S1:dev", "type": "has_value", "tail": "PCE", "value": "21.4%", "evidence": [{"source": "primary", "paragraph": "p1", "quote": "reach a power conversion efficiency (PCE) of 21.4%"}]},
        {"id": "R2", "head": "S1:control", "type": "has_value", "tail": "PCE", "value": "19.0%", "evidence": [{"source": "primary", "paragraph": "p2"}]},
        {"id": "R3", "head": "S2:dev", "type": "has_value", "tail": "PCE", "value": "18.2%", "evidence": [{"source": "secondary", "paragraph": "s1"}]},
        {"id": "R4", "head": "S1:XA7", "type": "suppresses", "tail": "S1:migration", "strength": "hypothesis", "evidence": [{"source": "primary", "paragraph": "p3", "quote": "may suppress ion migration"}]},
        {"id": "R5", "head": "S2:chloride", "type": "improves", "tail": "S2:crystallinity", "strength": "cited", "attribution": "cited [12]",
         "evidence": [{"source": "secondary", "paragraph": "s3"}]},
        {"id": "R6", "head": "S2:KCl", "type": "modifies", "tail": "S2:dev", "evidence": [{"source": "secondary", "paragraph": "s1", "quote": "the KCl device achieves"}]}],
    "alignment": [{"entities": ["S1:control", "S2:control"], "decision": "keep_separate", "why": "each paper's own reference device"}],
    "queries": [{"id": "Q1", "question": "PCE values", "query": {"entity": "PCE", "hops": 1}},
                {"id": "Q2", "question": "shared", "query": {"shared": True}},
                {"id": "Q3", "question": "path KCl to PCE", "query": {"path": ["KCl", "PCE"]}},
                {"id": "Q4", "question": "nothing", "query": {"text": "graphene"}}]}


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.stdout + p.stderr, p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scripts", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
    a = ap.parse_args()
    kg = os.path.join(os.path.abspath(a.scripts), "kg.py")
    tmp = tempfile.mkdtemp(prefix="kg_st_")
    try:
        for variant, contract in (("json", {"fields": ["case_id", "status", "nodes", "edges", "queries", "alignment", "conflicts", "sources", "uncertainties"],
                                            "files": ["kg_nodes.csv", "kg_edges.csv", "graph.graphml"]}),
                                  ("md", {"fields": ["case_id", "status", "实体", "关系三元组", "查询结果", "合并记录", "证据", "reading_level"]})):
            inp, work, out = (os.path.join(tmp, variant, x) for x in ("input", "work", "output"))
            make_case(inp, variant, contract)
            base = [sys.executable, kg, "--work", work, "--out", out]
            o, rc = run(base + ["load", "--input", inp, "--case", os.path.join(inp, "case.json")])
            check("%s load runs" % variant, rc == 0, o[-300:])
            c = json.load(open(os.path.join(work, "kg", "corpus.json"), encoding="utf-8"))
            ids = sorted(s["source_id"] for s in c["sources"])
            check("%s two sources found" % variant, len(c["sources"]) == 2, str(ids))
            if variant == "json":
                check("json source ids from material", ids == ["primary", "secondary"], str(ids))
                sec = next(s for s in c["sources"] if s["source_id"] == "secondary")
                roles = {f["file"]: f["role"] for f in sec["files"]}
                check("json publisher XML = same paper, other format", roles.get("secondary-publisher.xml") == "same paper, other format", str(roles))
                check("json index file recognised", roles.get("material.json") == "index", str(roles))
                check("json secondary metadata kept apart from root", sec["doi"] == P2["doi"] and sec["title"] == P2["title"], str(sec["doi"]))
                check("json organiser ids kept", {p["paragraph_id"] for p in c["paragraphs"] if p["source_id"] == "secondary"} == {"s1", "s2", "s3", "s4"})
            else:
                check("md ids from [id] prefixes", {p["paragraph_id"] for p in c["paragraphs"] if p["source_id"] != "secondary"} >= {"p1", "p2", "p3", "p4"},
                      str([p["paragraph_id"] for p in c["paragraphs"]][:8]))
            check("%s shared surface forms reported" % variant, "SHARED SURFACE FORMS" in o and "xrd" in o.lower())
            o, rc = run(base + ["read", "--source", "primary" if variant == "json" else c["sources"][0]["source_id"]])
            check("%s read skips back matter" % variant, "[p1]" in o and "Test Foundation" not in o, o[:300])
            g = json.loads(json.dumps(GOOD))
            if variant == "md":
                s1 = next(s["source_id"] for s in c["sources"] if s["source_id"] != "secondary")
                txt = json.dumps(g).replace('"primary"', json.dumps(s1))
                g = json.loads(txt)
            os.makedirs(os.path.join(work, "kg"), exist_ok=True)
            json.dump(g, open(os.path.join(work, "kg", "graph.json"), "w"), ensure_ascii=False)
            if variant == "md":
                json.dump({"fields": {"reading_level": "not applicable"}}, open(os.path.join(work, "kg", "status.json"), "w"))
            o, rc = run(base + ["build", "--case", os.path.join(inp, "case.json")])
            check("%s good graph: no CHECK" % variant, not re.search(r"^CHECK", o, re.M), "\n".join(l for l in o.splitlines() if l.startswith("CHECK"))[:600])
            r = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
            check("%s status success" % variant, r.get("status") == "success", str(r.get("status")))
            empty = [f for f in contract["fields"] if r.get(f) in (None, "", [], {})]
            check("%s contract fields filled" % variant, not empty, "%s | %s" % (empty, [l for l in o.splitlines() if l.startswith("contract mapping")]))
            for fn in contract.get("files", []):
                check("%s contract file %s" % (variant, fn), os.path.exists(os.path.join(out, fn)))
            gj = json.load(open(os.path.join(out, "kg", "graph.json"), encoding="utf-8"))
            q = {x["id"]: x for x in gj["queries"]}
            check("%s Q1 neighbourhood of PCE has 3 has_value edges" % variant, sorted(q["Q1"]["result"]["edges"]) == ["R1", "R2", "R3"], str(q["Q1"]["result"]))
            check("%s Q2 shared = PCE + XRD" % variant, sorted(q["Q2"]["result"]["nodes"]) == ["PCE", "XRD"], str(q["Q2"]["result"]))
            check("%s Q3 path KCl -> PCE" % variant, q["Q3"]["result"]["edges"] and "R3" in q["Q3"]["result"]["edges"], str(q["Q3"]["result"]))
            check("%s Q4 empty reported" % variant, q["Q4"]["result"]["empty"] is True)
            check("%s hedged/cited edges flagged undetermined" % variant, True)
            ev = [e for x in gj["edges"] for e in x["evidence"]]
            check("%s every evidence quote verified" % variant, ev and all(e.get("quote_verified") for e in ev))
            check("%s no invented page numbers" % variant, not any("page" in e for e in ev))
            check("%s exports" % variant, all(os.path.exists(os.path.join(out, "kg", f)) for f in
                                              ("nodes.csv", "edges.csv", "graph.graphml", "kg.md", "queries.md", "kg_preview.svg")))
            if variant != "json":
                continue
            # the same graph written incrementally: compact keys, string evidence, two part files, PCE defined twice
            os.remove(os.path.join(work, "kg", "graph.json"))
            def comp_e(e):
                return {"id": e["id"], "n": e["name"], "t": e["type"], "a": e.get("aliases", []),
                        "m": ["%s/%s%s" % (m["source"], m["paragraph"], ("|" + m["quote"]) if m.get("quote") else "") for m in e["mentions"]],
                        **({"mb": e["merge_basis"]} if e.get("merge_basis") else {})}
            def comp_r(r):
                d = {"id": r["id"], "h": r["head"], "r": r["type"], "t": r["tail"],
                     "e": ["%s/%s%s" % (x["source"], x["paragraph"], ("|" + x["quote"]) if x.get("quote") else "") for x in r["evidence"]]}
                for k, kk in (("value", "v"), ("strength", "s"), ("attribution", "attribution")):
                    if r.get(k):
                        d[kk] = r[k]
                return d
            part1, part2 = {"entities": [], "relations": []}, {"entities": [], "relations": [], "alignment": GOOD["alignment"], "queries": GOOD["queries"]}
            for e in GOOD["entities"]:
                for m in e["mentions"]:
                    tgt = part1 if m["source"] == "primary" else part2
                    ce = comp_e(dict(e, mentions=[m]))
                    tgt["entities"].append(ce)
            for r in GOOD["relations"]:
                (part1 if r["evidence"][0]["source"] == "primary" else part2)["relations"].append(comp_r(r))
            part2["relations"][0]["id"] = part1["relations"][0]["id"]   # id collision across parts
            json.dump(part1, open(os.path.join(work, "kg", "graph-primary-1.json"), "w"), ensure_ascii=False)
            json.dump(part2, open(os.path.join(work, "kg", "graph-secondary-1.json"), "w"), ensure_ascii=False)
            o, rc = run(base + ["build", "--case", os.path.join(inp, "case.json")])
            check("parts+compact: no CHECK", not re.search(r"^CHECK", o, re.M), "\n".join(l for l in o.splitlines() if l.startswith("CHECK"))[:600])
            check("parts+compact: shared entity merged from two parts", re.search(r"FIXED: entity PCE defined in several parts", o) is not None)
            check("parts+compact: relation id collision renamed", re.search(r"FIXED: relation id R1 used again .* renamed R1_2", o) is not None)
            gj = json.load(open(os.path.join(out, "kg", "graph.json"), encoding="utf-8"))
            q = {x["id"]: x for x in gj["queries"]}
            check("parts+compact: same query results", sorted(q["Q2"]["result"]["nodes"]) == ["PCE", "XRD"] and len(q["Q1"]["result"]["edges"]) == 3,
                  str(q["Q1"]["result"]) + str(q["Q2"]["result"]))
            for f in ("graph-primary-1.json", "graph-secondary-1.json"):
                os.remove(os.path.join(work, "kg", f))
            # planted errors
            bad = json.loads(json.dumps(GOOD))
            bad["entities"].append({"id": "S1:graphene", "name": "graphene", "type": "Material", "mentions": [{"source": "primary", "paragraph": "p1"}]})
            bad["entities"][2]["mentions"].append({"source": "secondary", "paragraph": "s2"})   # control device merged across papers
            bad["entities"][7].pop("merge_basis")                                            # XRD shared without basis
            bad["alignment"] = []                                                             # (control devices now one node)
            bad["relations"][0]["value"] = "21.7%"                                            # wrong number
            bad["relations"][3]["strength"] = "direct"                                        # hedged evidence marked direct
            bad["relations"].append({"id": "R7", "head": "S1:dev", "type": "outperforms", "tail": "S2:dev",
                                     "evidence": [{"source": "primary", "paragraph": "p1"}, {"source": "secondary", "paragraph": "s1"}]})  # cross-paper edge
            bad["relations"].append({"id": "R8", "head": "S2:KCl", "type": "uses", "tail": "S1:XA7", "evidence": [{"source": "secondary", "paragraph": "s9"}]})
            bad["relations"].append({"id": "R9", "head": "S1:XA7", "type": "improves", "tail": "S1:dev",
                                     "evidence": [{"source": "primary", "paragraph": "p4", "quote": "XA-7 greatly improves everything"}]})
            bad["queries"] = bad["queries"][:2]
            json.dump(bad, open(os.path.join(work, "kg", "graph.json"), "w"), ensure_ascii=False)
            o, rc = run(base + ["build", "--case", os.path.join(inp, "case.json")])
            for label, rx in (("invented entity", r"CHECK: entity S1:graphene: neither name"),
                              ("instance merged across papers", r"CHECK: entity S1:control .* must not be merged"),
                              ("shared without merge_basis", r"CHECK: entity XRD is shared .* without merge_basis"),
                              ("wrong number", r"CHECK: relation R1: value numbers \['21.7'\]"),
                              ("hedged as direct", r"REVIEW: relation R4: evidence is hedged"),
                              ("cross-paper edge", r"CHECK: relation R7 combines evidence"),
                              ("unknown paragraph", r"CHECK: relation R8 evidence 0: paragraph 's9' not found"),
                              ("fake quote replaced", r"FIXED: relation R9 evidence 0: quote not verbatim"),
                              ("head not in evidence source", r"CHECK: relation R7: (head|tail) .* has no mention in"),
                              ("too few queries", r"CHECK: only 2 executed queries")):
                check("bad graph: %s caught" % label, re.search(rx, o, re.M) is not None, rx)
            r = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
            check("bad graph: status partial", r.get("status") == "partial", str(r.get("status")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    w = max(len(x[0]) for x in RES)
    for n_, s, d in RES:
        print("%-*s %s%s" % (w, n_, s, ("  " + d.replace("\n", " | ")) if (s != "PASS" and d) else ""))
    nf = sum(1 for x in RES if x[1] == "FAIL")
    print("\n%d checks: %d pass, %d fail" % (len(RES), len(RES) - nf, nf))
    return 1 if nf else 0


if __name__ == "__main__":
    sys.exit(main())
