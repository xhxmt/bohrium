#!/usr/bin/env python3
"""export_artwork self-test: exports the EXAMPLE figure to TIFF/PDF/EPS and checks preflight structure and key measurements."""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); X = os.path.join(HERE, "..", "export_artwork.py"); EX = os.path.join(HERE, "..", "examples")
fails = 0
def check(n, c, d=""):
    global fails
    print(("PASS " if c else "FAIL ") + n + (" " + str(d)[:300] if d and not c else "")); fails += 0 if c else 1
try:
    import matplotlib  # noqa
except Exception:
    print("SKIP: matplotlib not installed"); sys.exit(0)
with tempfile.TemporaryDirectory() as d:
    for fmt in ("tiff", "pdf", "eps"):
        o = os.path.join(d, fmt)
        subprocess.run([sys.executable, X, os.path.join(EX, "example_req_%s.json" % fmt), os.path.join(EX, "example_plot.py"), o], capture_output=True)
        pf = json.load(open(os.path.join(o, "preflight.json")))
        check("%s: preflight has required/measured/pass + all_pass" % fmt, "all_pass" in pf and all({"required", "measured", "pass"} <= set(c) for c in pf.get("checks", [])) and pf.get("checks"))
        check("%s: physical size measured from file passes" % fmt, pf.get("physical_size", {}).get("pass"), pf.get("physical_size"))
        if fmt == "tiff":
            check("tiff: dpi + CMYK + LZW", pf["resolution_dpi"]["pass"] and pf["color_mode"]["pass"] and pf["compression"]["pass"], [pf["resolution_dpi"], pf["color_mode"], pf["compression"]])
        if fmt == "pdf":
            check("pdf: fonts embedded + min line width from stream", pf["fonts_embedded"]["pass"] and pf["min_line_width_pt"]["pass"], [pf["fonts_embedded"], pf["min_line_width_pt"]])
print("FAILURES:", fails); sys.exit(1 if fails else 0)
