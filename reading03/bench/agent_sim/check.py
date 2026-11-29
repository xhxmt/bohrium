#!/usr/bin/env python3
"""Content checks for the 阅读03 mock cases (own ground truth, not the official whiteboard).
Translated content is recognised by context: a citation/number counts only when Chinese text precedes it on the same
line (en->zh), so the source text echoed in a bilingual file does not count as a translation.
  python3 check.py runs/<tag>
"""
import json, os, re, sys
from collections import defaultdict


def blob(run):
    out = os.path.join(run, "output")
    parts = []
    for dp, dn, fn in os.walk(out):
        if os.path.relpath(dp, out).startswith("parsed"):
            continue
        for f in fn:
            if f.endswith((".md", ".json", ".jsonl", ".csv", ".txt")) and f != "result_details.json":
                parts.append(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()[:600000])
    s = "\n".join(parts)
    s = s.replace("\\n", "\n")
    return s


def zh_ctx(b, pat, span=120):
    return re.search(r"[一-鿿][^\n]{0,%d}?%s" % (span, pat), b) is not None


def en_line(b, pat):
    for line in b.splitlines():
        if re.search(pat, line, re.I) and not re.search(r"[一-鿿]", line):
            return True
    return False


def res(run):
    p = os.path.join(run, "output", "result.json")
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


CITES_A = [r"\[13\]", r"\[7\]", r"\[35, ?2, ?5\]", r"\[38, ?24, ?15\]", r"\[21\]", r"\[32\]", r"\[2, ?19\]", r"\[27\]", r"\[16\]",
           r"\[18\]", r"\[9\]", r"\[12\]", r"\[34\]", r"\[17, ?18\]", r"\[5, ?2, ?35\]", r"\[10\]", r"\[11\]", r"\[1\]"]
CITES_C = [r"\[41\]", r"\[22, ?21\]", r"\[21, ?50, ?40\]", r"\[41, ?44\]", r"\[41, ?44, ?13, ?16\]", r"\[36\]", r"\[16\]",
           r"\[8, ?12, ?7, ?32, ?27\]", r"\[1, ?9\]", r"\[23, ?9, ?37, ?13\]", r"\[11, ?42\]", r"\[2, ?34, ?49\]", r"\[19\]",
           r"\[20\]", r"\[18\]", r"\[30\]", r"\[4, ?48\]", r"\[17\]", r"\[45, ?46\]", r"\[44, ?24\]", r"\[39, ?38, ?31, ?47\]",
           r"\[42, ?43\]", r"\[15\]", r"\[28\]", r"\[29\]", r"\[13\]", r"\[14\]"]
CHECKS = {
    "sim-a-attention-en2zh": [
        ("abstract 28.4/41.8 translated", lambda b, r, d: zh_ctx(b, r"28\.4") and zh_ctx(b, r"41\.8")),
        ("citations kept >=15/18", lambda b, r, d: sum(zh_ctx(b, c) for c in CITES_A) >= 15),
        ("glossary 自注意力/多头注意力/编码器", lambda b, r, d: all(x in b for x in ("自注意力", "多头注意力", "编码器", "解码器"))),
        ("3.2.1 heading translated", lambda b, r, d: re.search(r"3\.2\.1 ?缩放点积", b) is not None),
        ("3.5 positional encoding translated", lambda b, r, d: re.search(r"3\.5 ?位置编码", b) is not None),
        ("N = 6 / dmodel = 512 in zh", lambda b, r, d: zh_ctx(b, r"N ?= ?6") and zh_ctx(b, r"512")),
        ("negation without RNN", lambda b, r, d: re.search(r"(不使用|无需|不用|而不|未使用|不依赖)[^\n]{0,30}(RNN|循环)", b) is not None),
        ("figure/table captions zh", lambda b, r, d: re.search(r"图 ?1[：:]", b) is not None and re.search(r"表 ?1[：:]", b) is not None),
        ("locators >=30", lambda b, r, d: len(set(re.findall(r"p\d+-b\d+", b))) >= 30),
        ("bilingual.md", lambda b, r, d: os.path.exists(os.path.join(d, "output", "bilingual.md"))),
    ],
    "sim-b-spe-zh2en": [
        ("title en", lambda b, r, d: re.search(r"(crosslink|cross-link)", json.dumps(r.get("translated_title", ""), ensure_ascii=False), re.I) is not None),
        ("0.12 mS/cm + 92.3%", lambda b, r, d: en_line(b, r"0\.12 ?mS/cm") and en_line(b, r"92\.3 ?%")),
        ("LiFePO4 + 500 cycles", lambda b, r, d: en_line(b, r"LiFePO4.*500|500.*LiFePO4")),
        ("EIS + 1 Hz", lambda b, r, d: en_line(b, r"EIS") and en_line(b, r"1 ?Hz")),
        ("negation 尚未评估", lambda b, r, d: en_line(b, r"(not (yet )?(been )?(evaluated|assessed|examined|studied)|remains? (un|to be))")),
        ("only below 60", lambda b, r, d: en_line(b, r"only.{0,40}(below|under) 60|(below|under) 60.{0,10}only")),
        ("table header en", lambda b, r, d: en_line(b, r"tensile strength")),
        ("12 samples", lambda b, r, d: en_line(b, r"\b12\b.{0,20}(groups|samples|sets)|twelve")),
        ("locators >=12", lambda b, r, d: len(set(re.findall(r"p\d+-b\d+", b))) >= 12),
    ],
    "sim-c-resnet-long": [
        ("abstract 3.57% / 152 layers zh", lambda b, r, d: zh_ctx(b, r"3\.57 ?%") and zh_ctx(b, r"152")),
        ("citations kept >=22/27", lambda b, r, d: sum(zh_ctx(b, c) for c in CITES_C) >= 22),
        ("残差/恒等映射", lambda b, r, d: "残差" in b and re.search(r"恒等映射|恒等快捷", b) is not None),
        ("3.3 heading zh", lambda b, r, d: re.search(r"3\.3\.? ?网络(架构|结构|体系)", b) is not None),
        ("3.4 implementation details", lambda b, r, d: zh_ctx(b, r"224") and zh_ctx(b, r"0\.1") and zh_ctx(b, r"256")),
        ("8x deeper / 3.6 billion", lambda b, r, d: zh_ctx(b, r"8 ?(×|x|倍)") or zh_ctx(b, r"3\.6")),
        ("figure captions zh", lambda b, r, d: re.search(r"图 ?2 ?[：:.．]", b) is not None),
        ("translation_zh.md", lambda b, r, d: os.path.exists(os.path.join(d, "output", "translation_zh.md"))),
        ("locators >=40", lambda b, r, d: len(set(re.findall(r"p\d+-b\d+", b))) >= 40),
    ],
}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "runs"
    rows = []
    for dp, dn, fn in os.walk(root):
        if "summary.json" in fn:
            s = json.load(open(os.path.join(dp, "summary.json")))
            b, r = blob(dp), res(dp)
            ok = []
            for n, f in CHECKS.get(s["case_id"], []):
                try:
                    if b and f(b, r, dp):
                        ok.append(n)
                except Exception:
                    pass
            rows.append((dp, s, ok, [n for n, _ in CHECKS.get(s["case_id"], []) if n not in ok]))
    agg = defaultdict(list)
    for dp, s, ok, bad in sorted(rows):
        rr = s["result"]
        print(f"{os.path.relpath(dp, root):34s} {s['condition']:5s} end={s['end_reason'][:15]:15s} req={s['requests']:2d} "
              f"t={s['wall_seconds']:6.1f}s json={'ok' if rr.get('valid_json') else 'NO'} missing={rr.get('missing_fields')} "
              f"status={rr.get('status')} checks={len(ok)}/{len(ok) + len(bad)}")
        if bad:
            print(f"{'':34s} failed: {', '.join(bad)}")
        agg[(s["case_id"], s["condition"])].append((len(ok) / max(1, len(ok) + len(bad)), s["requests"], s["wall_seconds"]))
    print("\n== averages")
    for (cid, cond), v in sorted(agg.items()):
        n = len(v)
        print(f"{cid:24s} {cond:5s} n={n} checks={sum(x[0] for x in v) / n:.0%} req={sum(x[1] for x in v) / n:.1f} "
              f"t={sum(x[2] for x in v) / n:.0f}s")


if __name__ == "__main__":
    main()
