#!/usr/bin/env python3
"""Self-test for scripts/nanopub.py on small synthetic materials (no network, no LLM).

  python3 bench/np_selftest.py [--pdf some.pdf] [--keep DIR]
Builds a two-paper corpus (Markdown + JSON with organiser ids), writes assertion files that exercise every
rule in docs/QUALITY_RULES.md and checks the outcome. With rdflib installed it also parses TriG/N-Quads/JSON-LD.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NP = os.path.join(HERE, "..", "scripts", "nanopub.py")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import nanopub as N  # noqa: E402

PAPER_A = """# Rigid thiol passivation for perovskite cells

doi: 10.9999/example.2025.001

## Abstract

[abs-p1] We introduce compound X as a surface modifier. Devices treated with compound X achieve a power conversion efficiency (PCE) of 23.9% with an open-circuit voltage of 1.165 V and a fill factor of 83.4%, compared with 23.5% for the control device. The improvement may be due to reduced trap density.

## Results

[res-p1] The treated devices retain over 95% of their initial PCE after 400 h of maximum power point tracking, while control devices retain approximately 90%. Compound X did not change the band gap of the film (1.55 eV in both cases).

[res-p2] Previous studies reported that thiols bind to Pb2+ [12]. In this work, XPS shows a 0.3 eV shift of the Pb 4f peak after treatment.
"""

PAPER_B = {"doi": "10.9999/example.2025.002", "title": "A second unrelated study of model Y", "authors": ["A. Author", "B. Author"],
           "year": "2024",
           "paragraphs": [{"paragraph_id": "b-p1", "section": "Results", "text": "Model Y reaches 41.8 BLEU on the test set after 3.5 days of training on eight GPUs."},
                          {"paragraph_id": "b-p2", "section": "Results", "text": "Model Y outperforms the baseline Z by 2.1 BLEU, although the difference on the small dev set was not significant."}]}

CLAIMS = {"assertions": [
    # ok, atomic, verbatim
    {"id": "A1", "st": "Compound X-treated devices achieve a PCE of 23.9%.", "s": "compound X-treated devices", "p": "achieves", "o": "PCE",
     "v": "23.9", "u": "%", "e": ["paperA/abs-p1|achieve a power conversion efficiency (PCE) of 23.9%"]},
    # compound -> CHECK (respectively / many numbers)
    {"id": "A2", "st": "Treated devices reach 23.9%, 1.165 V and 83.4%, respectively, versus 23.5% for control.", "s": "treated devices",
     "p": "has_value", "v": "23.9", "e": ["paperA/abs-p1"]},
    # hedged quote with et direct -> FIXED hypothesis
    {"id": "A3", "st": "The improvement is due to reduced trap density.", "s": "reduced trap density", "p": "causes", "o": "PCE improvement",
     "et": "direct", "e": ["paperA/abs-p1|The improvement may be due to reduced trap density"]},
    # number not in paragraph -> CHECK
    {"id": "A4", "st": "Treated devices retain 99% of initial PCE.", "s": "treated devices", "p": "has_value", "o": "retained PCE", "v": "99%",
     "e": ["paperA/res-p1"]},
    # wrong paragraph id but quote elsewhere -> relocated
    {"id": "A5", "st": "Compound X did not change the film band gap.", "s": "compound X", "p": "no_effect_on", "o": "band gap", "et": "negative",
     "e": ["paperA/abs-p1|Compound X did not change the band gap of the film"]},
    # duplicate of A1 -> merged
    {"id": "A6", "st": "Compound X devices reach 23.9% PCE.", "s": "Compound X-treated devices", "p": "has_value", "o": "PCE", "v": "23.9", "u": "%",
     "e": ["paperA/abs-p1"]},
    # cited evidence with direct type -> REVIEW
    {"id": "A7", "st": "Thiols bind to Pb2+.", "s": "thiols", "p": "binds", "o": "Pb2+", "e": ["paperA/res-p2|thiols bind to Pb2+ [12]"]},
    # quote missing the value -> extended to the sentence
    {"id": "A8", "st": "XPS shows a 0.3 eV shift of the Pb 4f peak after treatment.", "s": "XPS", "p": "measured_by", "o": "Pb 4f peak shift",
     "v": "0.3 eV", "et": "direct", "e": ["paperA/res-p2|shift of the Pb 4f peak"]},
    # cross-paper evidence without x -> CHECK
    {"id": "A9", "st": "Model Y and compound X both improve performance.", "s": "model Y", "p": "increases", "o": "performance",
     "e": ["paperB/b-p1", "paperA/abs-p1"]},
    # second paper ok; conditions numbers
    {"id": "A10", "st": "Model Y reaches 41.8 BLEU on the test set after 3.5 days of training on eight GPUs.", "s": "Model Y", "p": "has_value",
     "o": "BLEU", "v": "41.8", "c": ["test set", "3.5 days on eight GPUs"], "e": ["paperB/b-p1|41.8 BLEU"]},
    # polarity: evidence says not significant -> REVIEW
    {"id": "A11", "st": "Model Y outperforms baseline Z by 2.1 BLEU.", "s": "Model Y", "p": "outperforms", "o": "baseline Z", "v": "2.1 BLEU",
     "e": ["paperB/b-p2|Model Y outperforms the baseline Z by 2.1 BLEU, although the difference on the small dev set was not significant"]},
    # verification: not found without evidence is fine
    {"id": "C1", "given": "Model Y was trained on TPUs.", "st": "Model Y was trained on TPUs.", "s": "Model Y", "p": "uses", "o": "TPUs",
     "vd": "not_found", "n": "searched b-p1, b-p2: only GPUs are mentioned"},
    # unresolvable paragraph -> CHECK
    {"id": "A12", "st": "Something.", "s": "x", "p": "uses", "o": "y", "e": ["paperA/nope-p9"]},
],
    "source_metadata": {"paperA": {"year": "2031", "evidence": "paperA/abs-p1"}},
    "not_reported": ["device area"], "target_paragraphs": ["paperA/res-p1"]}


def run(args, **kw):
    r = subprocess.run([sys.executable, NP] + args, capture_output=True, text=True, **kw)
    return r.returncode, r.stdout + r.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--keep", default=None)
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix="npst-")
    inp, work, out = (os.path.join(tmp, x) for x in ("input", "work", "output"))
    for d in (inp, work, out):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    open(os.path.join(inp, "paperA.md"), "w").write(PAPER_A)
    json.dump(dict(PAPER_B, source_id="paperB"), open(os.path.join(inp, "paperB.json"), "w"))
    json.dump({"case_id": "selftest", "task": "decompose", "materials": [{"path": "/input/paperA.md"}, {"path": "/input/paperB.json"}],
               "output_contract": {"fields": ["case_id", "status", "assertions", "evidence", "source_metadata", "quality_checks",
                                              "claim_verdicts", "not_reported", "uncertainties", "exports"], "files": ["np.trig", "claims.csv"]}},
              open(os.path.join(inp, "case.json"), "w"))
    results = []

    def ok(name, cond, info=""):
        results.append((name, bool(cond)))
        print("%s %s%s" % ("PASS" if cond else "FAIL", name, ("  -- " + info) if (info and not cond) else ""))

    # unit tests
    ok("find_span exact", N.find_span("abc Def ghi", "Def") == (4, 7))
    ok("find_span folded (dash/space/case)", N.find_span("WMT 2014 Englishto-German task", "english-to-german") is not None)
    ok("find_span subscript", N.find_span("CH₃NH₃PbI₃ films", "CH3NH3PbI3") is not None)
    ok("sentence_spans offsets", all(t[0:0] == "" and "X. Y" for t in ["x"]) and
       [s for _, _, s in N.sentence_spans("First one. Second one here.")] == ["First one.", "Second one here."])
    ok("predicate synonyms", N.SYN["improves"] == "increases" and N.SYN["优于"] == "outperforms" and N.SYN["achieves"] == "has_value")
    rc, o = run(["--work", work, "--out", out, "load", "--input", inp, "--case", os.path.join(inp, "case.json")])
    ok("load rc", rc == 0, o[-400:])
    ok("load two sources", "CORPUS: 2 source(s)" in o, o[:300])
    ok("load metadata doi paperA", "10.9999/example.2025.001" in o)
    ok("load candidates listed", "CLAIM-CANDIDATE SENTENCES" in o and "abs-p1#s2" in o, o[-1500:])
    rc, o = run(["--work", work, "--out", out, "read", "--source", "paperA", "--paragraph", "abs-p1"])
    ok("read --paragraph numbers sentences", "{s1" in o and "{s3" in o, o[:400])
    os.makedirs(os.path.join(work, "np"), exist_ok=True)
    json.dump(CLAIMS, open(os.path.join(work, "np", "claims-paperA-1.json"), "w"))
    rc, o = run(["--work", work, "--out", out, "build", "--case", os.path.join(inp, "case.json")])
    ok("build rc", rc == 0, o[-600:])
    q = json.load(open(os.path.join(out, "nanopub", "quality.json")))
    chk, rev, fix = " ".join(q["checks"]), " ".join(q["reviews"]), " ".join(q["auto_fixes"])
    rows = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(out, "nanopub", "assertions.jsonl"))}
    ok("A1 high confidence, verbatim", rows["A1"]["confidence"] == "high" and rows["A1"]["evidence"][0]["quote_method"].startswith("agent quote, verbatim"),
       json.dumps(rows["A1"])[:400])
    ok("A1 locator + offsets", rows["A1"]["evidence"][0]["locator"] == "S1/abs-p1#s2" and rows["A1"]["evidence"][0]["char_end"] > rows["A1"]["evidence"][0]["char_start"])
    ok("A1 predicate mapped achieves->has_value", rows["A1"]["predicate"] == "has_value" and rows["A1"].get("predicate_original") == "achieves")
    ok("A2 compound CHECK", "assertion A2: not atomic" in chk, chk[:300])
    ok("A3 hedged -> hypothesis", rows["A3"]["evidence_type"] == "hypothesis" and rows["A3"]["confidence"] == "low")
    ok("A4 missing number CHECK", "assertion A4: number(s) 99" in chk)
    ok("A5 relocated to res-p1", rows["A5"]["evidence"][0]["paragraph"] == "res-p1" and "relocated" in fix)
    ok("A6 merged into A1", "A6" not in rows and "A6" in rows["A1"].get("merged_duplicates", []))
    ok("A7 cited REVIEW + custom predicate", "assertion A7: the evidence cites other work" in rev and "not in the controlled vocabulary" in rev)
    ok("A8 quote extended to carry 0.3", "0.3" in rows["A8"]["evidence"][0]["quote"] and "extended" in rows["A8"]["evidence"][0]["quote_method"])
    ok("A9 cross-paper CHECK", "assertion A9: evidence from" in chk)
    ok("A10 condition numbers keep sentence", "3.5 days" in rows["A10"]["evidence"][0]["quote"])
    ok("A11 polarity REVIEW", "assertion A11: polarity differs" in rev)
    ok("C1 not_found allowed without evidence", "C1" in rows and "assertion C1: no evidence" not in chk)
    ok("A12 unresolved CHECK", "assertion A12 evidence 1: evidence 'paperA/nope-p9' not found" in chk)
    ok("source_metadata unverified CHECK", "source_metadata S1.year='2031'" in chk)
    ok("coverage target paragraph", "target paragraph sentence(s) without an assertion" in rev or q["coverage"]["S1"].get("target_uncovered") == [])
    res = json.load(open(os.path.join(out, "result.json")))
    ok("result has all contract fields", all(k in res for k in ["case_id", "status", "assertions", "evidence", "source_metadata", "quality_checks",
                                                                 "claim_verdicts", "not_reported", "uncertainties", "exports"]))
    ok("status partial with checks", res["status"] == "partial")
    ok("paperB metadata year 2024 from material", any(s.get("year") == "2024" for s in res["source_metadata"]))
    ok("no page numbers for non-PDF", not re.search(r'"page"\s*:', json.dumps(res["evidence"])))
    ok("contract files copied", os.path.exists(os.path.join(out, "np.trig")) and os.path.exists(os.path.join(out, "claims.csv")))
    ok("verdicts field", any(v["id"] == "C1" and v["verdict"] == "not_found" for v in res["claim_verdicts"]))
    n, bad = N.validate_nq(os.path.join(out, "nanopub", "nanopubs.nq"))
    ok("N-Quads well-formed", n > 50 and not bad, str(bad[:3]))
    try:
        import rdflib
        cnt = []
        for f, fmt in (("nanopubs.trig", "trig"), ("nanopubs.nq", "nquads"), ("nanopubs.jsonld", "json-ld")):
            d = rdflib.Dataset()
            d.parse(os.path.join(out, "nanopub", f), format=fmt)
            cnt.append(len(list(d.quads())))
        ok("rdflib: TriG == N-Quads == JSON-LD quads", len(set(cnt)) == 1 and cnt[0] == n, str(cnt))
    except ImportError:
        print("SKIP rdflib checks (rdflib not installed)")
    # fixed claims -> success
    fixed = json.loads(json.dumps(CLAIMS))
    fixed["assertions"] = [x for x in fixed["assertions"] if x["id"] not in ("A2", "A4", "A9", "A12")]
    del fixed["source_metadata"]
    json.dump(fixed, open(os.path.join(work, "np", "claims-paperA-1.json"), "w"))
    rc, o = run(["--work", work, "--out", out, "build", "--case", os.path.join(inp, "case.json")])
    res = json.load(open(os.path.join(out, "result.json")))
    ok("clean build -> success", res["status"] == "success", o[-800:])
    if a.pdf:
        pin = os.path.join(tmp, "pdfin")
        shutil.rmtree(pin, ignore_errors=True)
        os.makedirs(pin)
        shutil.copy(a.pdf, os.path.join(pin, "paper.pdf"))
        rc, o = run(["--work", os.path.join(tmp, "pw"), "--out", os.path.join(tmp, "po"), "load", "--input", pin, "--case", "/nonexistent"])
        ok("pdf load", rc == 0 and "pdf page + block id" in o, o[-500:])
        ok("pdf table rows", "table_rows" in open(os.path.join(tmp, "pw", "np", "corpus.json")).read())
    npass = sum(1 for _, x in results if x)
    print("\n%d/%d passed (%s)" % (npass, len(results), tmp))
    if not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if npass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
