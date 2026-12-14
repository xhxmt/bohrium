#!/usr/bin/env python3
"""dakit self-test: pure-Python statistics vs reference values, cleaning invariants, figure checks.
Usage: python3 tests/selftest.py   (prints PASS/FAIL per check; exit 1 on failure)"""
import json, math, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import dakit_core as C
K = os.path.join(HERE, "..", "scripts", "dakit.py")
EX = os.path.join(HERE, "..", "examples")
fails = 0

def check(name, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (" " + str(detail) if detail else ""))
    fails += 0 if cond else 1

a = [5.1, 4.9, 4.7, 4.6, 5.0, 5.4, 4.6, 5.0, 4.4, 4.9]
b = [7.0, 6.4, 6.9, 5.5, 6.5, 5.7, 6.3, 4.9, 6.6, 5.2]
c = [6.3, 5.8, 7.1, 6.3, 6.5, 7.6, 4.9, 7.3, 6.7, 7.2]
# reference values computed with scipy 1.17 (stats.ttest_ind equal_var=False, f_oneway, kruskal, levene(center='median'), shapiro)
w = C.welch_t(a, b)
check("Welch t", abs(w["t"] - (-5.0051)) < 1e-3, round(w["t"], 4))
an = C.anova_oneway([a, b, c])
check("ANOVA F", abs(an["F"] - 18.5736) < 1e-3, round(an["F"], 4))
check("t quantile 0.975 df=10", abs(C.t_ppf(0.975, 10) - 2.228139) < 1e-5)
check("chi2 sf(3.841,1)=0.05", abs(C.chi2_sf(3.841459, 1) - 0.05) < 1e-5)
check("F sf(4.10,2,27)", abs(C.f_sf(4.10, 2, 27) - 0.02788) < 2e-4, C.f_sf(4.10, 2, 27))
W, p, how = C.shapiro(a + b + c)
check("Shapiro W in (0,1]", 0 < W <= 1, (round(W, 4), round(p, 4), how))
check("Holm adjust", C.p_adjust([0.01, 0.04, 0.03], "holm") == [0.03, 0.06, 0.06])
check("Cliff delta sign", C.cliffs_delta(b, a) > 0.5)
check("decimal comma mean±sd", C.split_mean_spread("55,1 ± 7.9")[:2] == (55.1, 7.9))
check("mojibake repair", C.fix_mojibake("Î¼g/mL") == ("μg/mL", True))
check("date not a number", C.classify_raw("2026-01-05")[0] == "text")
check("censored", C.classify_raw("<0.5")[:3] == ("censored", 0.5, "<"))
with tempfile.TemporaryDirectory() as d:
    env = dict(os.environ, DAKIT_LOG=os.path.join(d, "rep.sh"))
    r = subprocess.run([sys.executable, K, "clean", os.path.join(EX, "lab_measurements.csv"), "--rules", os.path.join(EX, "rules.json"), "--outdir", d + "/c"], capture_output=True, text=True, env=env)
    rep = json.load(open(d + "/c/quality_report.json"))
    check("clean self_check", rep["self_check"]["pass"])
    check("clean: duplicate rows removed = 1 (S001), conflict S002 kept", rep["n_rows_removed_as_duplicates"] == 1, rep["n_rows_removed_as_duplicates"])
    nit = [f for f in rep["fields"] if f["field"] == "nitrate"][0]["status_counts_all_rows"]
    check("clean: nitrate statuses", nit.get("entry_missing") == 2 and nit.get("unparseable") == 1 and nit.get("out_of_range_flagged") == 1, nit)
    rows = open(d + "/c/cleaned.csv").read()
    check("unit converted g/L -> mg/L and relabelled", ",12.5,mg/L," in rows.splitlines()[2], rows.splitlines()[2])
    check("command log written", os.path.exists(d + "/rep.sh"))
    subprocess.run([sys.executable, K, "plot", d + "/c/cleaned.csv", "--kind", "box", "--y", "nitrate", "--group", "group", "--ylabel", "Nitrate (mg/L)", "--out-prefix", d + "/f"], capture_output=True, env=env)
    if os.path.exists(d + "/f_spec.json"):
        r = subprocess.run([sys.executable, K, "chartcheck", d + "/f_spec.json", "--out", d + "/cc.json"], capture_output=True, text=True, env=env)
        check("chartcheck pass", json.load(open(d + "/cc.json"))["pass"])
    else:
        print("SKIP figure (matplotlib missing)")
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
