#!/usr/bin/env python3
"""relabel self-test: draws a figure, (OCR if available), edits labels, checks exact typesetting, no change outside boxes."""
import json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "..", "scripts", "relabel.py")
EX = os.path.join(HERE, "..", "examples")
fails = 0
def check(name, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (" " + str(detail)[:300] if detail and not cond else ""))
    fails += 0 if cond else 1
def run(*a):
    return subprocess.run([sys.executable, R] + list(a), capture_output=True, text=True)
with tempfile.TemporaryDirectory() as d:
    img = os.path.join(d, "o.png")
    subprocess.run([sys.executable, os.path.join(EX, "make_example_figure.py"), img], capture_output=True)
    check("example figure drawn", os.path.exists(img))
    if shutil.which("tesseract"):
        run("ocr", img, "--out", os.path.join(d, "ocr.json"))
        r = run("find", img, "--text", "Feature extracton", "--ocr", os.path.join(d, "ocr.json"), "--top", "1")
        box = json.loads(r.stdout)["candidates"][0]["box"]
        check("find label by OCR", json.loads(r.stdout)["candidates"][0]["score"] > 0.8, r.stdout)
    else:
        box = [393, 182, 607, 214]
        print("SKIP OCR (no tesseract): using known box")
    spec = {"font": {"min_px": 11}, "uniform_size": False, "edits": [
        {"id": "L1", "old": "Feature extracton", "new": "Feature extraction", "box": box},
        {"id": "L2", "old": "Input image", "new": "输入图像\nInput image", "box": [86, 182, 254, 214], "layout": "two-line"}]}
    sp = os.path.join(d, "e.json"); json.dump(spec, open(sp, "w"), ensure_ascii=False)
    r = run("apply", img, "--spec", sp, "--out", os.path.join(d, "f.png"))
    rep = json.load(open(os.path.join(d, "f_edits.json")))
    check("both labels typeset and fit", all(e.get("fits") for e in rep["edits"]), rep["edits"])
    has_cjk_font = any(e.get("font") for e in rep["edits"] if e["id"] == "L2")
    r = run("verify", img, os.path.join(d, "f.png"), "--spec", sp, "--out", os.path.join(d, "lc.json"))
    lc = json.load(open(os.path.join(d, "lc.json")))
    outside = [c for c in lc["checks"] if c["check"].startswith("pixels changed outside")][0]
    check("no pixel changed outside edited boxes", outside["pass"], outside)
    check("exact strings typeset", [c for c in lc["checks"] if c["check"].startswith("every label typeset")][0]["pass"])
    if shutil.which("tesseract"):
        l1 = [l for l in lc["labels"] if l["id"] == "L1"][0]
        check("OCR read-back of corrected label", l1["pass"], l1)
    check("CJK font found for bilingual label", has_cjk_font, rep["edits"])
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
