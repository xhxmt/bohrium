#!/usr/bin/env python3
"""svgseries self-test on the EXAMPLE series (no binary fixtures)."""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.join(HERE, "..", "scripts", "svgseries.py"); EX = os.path.join(HERE, "..", "examples")
fails = 0
def check(n, c, d=""):
    global fails
    print(("PASS " if c else "FAIL ") + n + (" " + str(d)[:300] if d and not c else "")); fails += 0 if c else 1
with tempfile.TemporaryDirectory() as d:
    a, b = os.path.join(EX, "series_a.svg"), os.path.join(EX, "series_b.svg")
    r = subprocess.run([sys.executable, S, "unify", a, b, "--style", os.path.join(EX, "style.json"), "--assets", os.path.join(EX, "assets_map.json"), "--terms", os.path.join(EX, "terms.csv"), "--outdir", d], capture_output=True, text=True)
    cfg = json.load(open(os.path.join(d, "series_config.json")))
    used = {}
    for f in cfg["files"]:
        for k, v in f["assets_used"].items(): used[k] = used.get(k, 0) + v
    check("sample tube replaced in both figures", used.get("sample tube") == 2, used)
    subprocess.run([sys.executable, S, "check", os.path.join(d, "series_a.svg"), os.path.join(d, "series_b.svg"), "--config", os.path.join(d, "series_config.json"), "--orig", a, b, "--out", os.path.join(d, "c.json")], capture_output=True)
    c = json.load(open(os.path.join(d, "c.json")))
    check("consistency all_pass", c["all_pass"], [x for x in c["checks"] if not x["pass"]])
    txt = open(os.path.join(d, "series_a.svg"), encoding="utf-8").read()
    check("term normalised (Specimen -> Sample)", ">Sample<" in txt and "Specimen" not in txt)
    check("scientific text preserved (37 °C, 24 h)", "37 °C, 24 h" in txt)
print("FAILURES:", fails); sys.exit(1 if fails else 0)
