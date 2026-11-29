"""Polishing rules: invariants that an edit must keep, hints for errors to fix, register and terminology checks.

Everything here is deterministic and explainable; each finding names the rule that produced it.
"""
from __future__ import annotations

import difflib
import re
from collections import Counter, OrderedDict

CJK = re.compile(r"[㐀-鿿]")

# ---------------------------------------------------------------- invariants (must survive an edit)
NUM = re.compile(r"(?<![A-Za-z\d.])[-−+±]?\d+(?:[,，]\d{3})*(?:\.\d+)?(?:\s?%)?")
CITE = re.compile(r"\[\s*\d+(?:\s*[,–\-—;]\s*\d+)*\s*\]|\^\[[\d,\-–]+\]\^|\\cite[pt]?\*?\{[^}]*\}|\([A-Z][A-Za-z\-']+(?: et al\.?| and [A-Z][A-Za-z\-']+)?,? \d{4}[a-z]?(?:; [^)]+)?\)")
LABEL = re.compile(r"\b(Table|Tab\.|Figure|Fig\.|Figs\.|Equation|Eq\.|Eqs\.|Section|Sec\.|Appendix|Algorithm|Supplementary (?:Fig\.|Figure|Table))\s*~?\(?([A-Z]?\d+(?:\.\d+)*[a-z]?)\)?|"
                   r"(表|图|式|公式|附录|算法)\s*[(（]?\s*([A-Z]?\d+(?:[.-]\d+)*[a-z]?)", re.I)
MATH = re.compile(r"\$[^$]+\$|\\\([^)]*\\\)|\\\[[^\]]*\\\]|\\(ref|eqref|label)\{[^}]*\}")
UNIT = re.compile(r"(?<=\d)\s?(mS/cm|S/cm|mAh/g|GPa|MPa|kPa|Pa|nm|μm|µm|mm|cm|km|mg|μg|kg|mL|μL|mM|μM|nM|mol/L|mol|kJ|kcal|eV|meV|keV|"
                  r"Hz|kHz|MHz|GHz|kW|mW|W|°C|K|ppm|wt%|vol%|rpm|min|h|s|ms|μs|ns|GB|MB|TB|FLOPs|dB|V|mV|mA|A)(?![A-Za-z])")
IDENT = re.compile(r"(?<![\w\-])(?:[A-Za-z]+[\-]?\d[\w\-.]*|\d+[A-Za-z][\w\-]*|[A-Z]{2,}[A-Za-z0-9\-]*|[A-Z][a-z]+[A-Z][\w\-]*)(?![\w])")
NEG_EN = re.compile(r"\b(not|no|never|none|neither|nor|without|cannot|can't|don't|doesn't|didn't|isn't|aren't|wasn't|weren't|won't|"
                    r"hardly|barely|fail(?:s|ed)? to|unable|lack(?:s|ed|ing)?|absence|absent|unlike|non-?\w+)\b", re.I)
NEG_ZH = re.compile(r"(?<!并)(?:不(?!断|同|仅|久|但|管|论|少|足以)|未(?!来|知数)|无(?!论|机|穷|线|人|关)|没|非(?!常|线性|晶|金属|极性)|否(?!则)|勿|毋)|缺乏|缺少|难以|并非|免于")
HEDGE_EN = re.compile(r"\b(may|might|could|can|possibly|perhaps|likely|unlikely|probably|presumably|potentially|plausibly|suggest(?:s|ed|ing)?|"
                      r"indicate(?:s|d)?|appear(?:s|ed)? to|seem(?:s|ed)? to|tend(?:s|ed)? to|partly|partially|to some extent|in part)\b", re.I)
HEDGE_ZH = re.compile(r"可能|或许|也许|大概|似乎|看来|有望|表明|提示|暗示|推测|估计|或可|潜在|未必|一定程度|部分")
STRONG_EN = re.compile(r"\b(prove[sdn]?|proof|demonstrate[sd]?|establish(?:es|ed)?|confirm(?:s|ed)?|clearly|obviously|undoubtedly|certainly|"
                       r"definitely|always|never|all|every|completely|fully|significantly|significant|dramatically|remarkably|substantially|"
                       r"must|guarantee[sd]?|first|novel|unprecedented|best|state-of-the-art|superior)\b", re.I)
STRONG_ZH = re.compile(r"证明|证实|显著|明显|必然|一定|完全|彻底|所有|总是|始终|首次|首创|最优|最佳|远超|大幅|革命性|颠覆")
QUANT_EN = re.compile(r"\b(all|most|many|some|several|few|a few|none|each|every|both|majority|minority|half|any|only|solely|merely|exclusively|"
                      r"at least|at most|up to|more than|less than|fewer than|over|under|approximately|about|around|roughly|nearly|almost)\b", re.I)
QUANT_ZH = re.compile(r"所有|全部|大多数|多数|大部分|许多|一些|部分|少数|个别|每个|均|都|仅|只|至少|至多|最多|超过|多于|少于|低于|高于|约|大约|左右|近|几乎")
CORREL = re.compile(r"\b(associated with|correlat\w+|related to|linked to|relationship|association|coincid\w+|accompan\w+)\b|相关|关联|伴随", re.I)
CAUSAL = re.compile(r"\b(caus\w+|lead(?:s|ing)? to|led to|result(?:s|ed)? in|due to|because|drive[sn]?|driving|induc\w+|determin\w+|"
                    r"responsible for|attribut\w+ to|owing to|thereby|therefore)\b|导致|引起|造成|使得|决定|由于|因此|归因", re.I)
CONDITION = re.compile(r"\b(if|unless|when|whenever|provided that|only if|under|assuming|given that)\b|如果|若|当|只要|除非|在.{0,8}条件下|假设", re.I)


def multiset(rx, t, norm=lambda x: x):
    out = Counter()
    for m in rx.finditer(t or ""):
        out[norm(m.group(0))] += 1
    return out


def nnum(x):
    return x.replace(",", "").replace("，", "").replace("−", "-").replace(" ", "")


def nspace(x):
    return re.sub(r"\s+", "", x).replace("–", "-").replace("—", "-")


def invariants(orig, rev):
    """(checks, reviews) for one edited sentence."""
    ck, rv = [], []
    for name, rx, norm, level in (("number", NUM, nnum, "check"), ("citation", CITE, nspace, "check"), ("math/ref", MATH, nspace, "check"),
                                  ("label", LABEL, lambda x: re.sub(r"\s+|~", "", x).lower(), "check"), ("unit", UNIT, lambda x: x.strip(), "review")):
        a, b = multiset(rx, orig, norm), multiset(rx, rev, norm)
        lost = list((a - b).elements())
        added = list((b - a).elements())
        if name == "label":  # Fig. 2 -> Figure 2 is fine
            canon = lambda c: Counter(re.sub(r"^(figure|figs?\.?)", "fig", re.sub(r"^(table|tab\.?)", "tab", re.sub(r"^(equation|eqs?\.?)", "eq", re.sub(r"^(section|sec\.?)", "sec", k)))) for k in c.elements())  # noqa: E731
            lost = list((canon(a) - canon(b)).elements())
            added = list((canon(b) - canon(a)).elements())
        if name == "number":
            lost = [x for x in lost if x.rstrip("%") not in {y.rstrip("%") for y in added}]  # 5% -> 5 % etc.
        if lost:
            (ck if level == "check" else rv).append("%s(s) %s lost or changed" % (name, ", ".join(lost[:6])))
        if added and name in ("number", "citation", "math/ref"):
            ck.append("%s(s) %s added (not in the original)" % (name, ", ".join(added[:6])))
    ids_o = {m.group(0).rstrip(".-") for m in IDENT.finditer(orig)}
    miss = [x for x in ids_o if x not in rev and not re.fullmatch(r"\d+(st|nd|rd|th|s)", x, re.I) and len(x) > 1]
    if miss:
        rv.append("name/identifier %s not kept verbatim" % ", ".join(sorted(miss)[:5]))
    zh = bool(CJK.search(orig))
    neg = NEG_ZH if zh else NEG_EN
    if len(neg.findall(orig)) > len(neg.findall(rev)):
        ck.append("negation lost (%s) - check the scope of 'not/no/without'" % ", ".join(sorted({x if isinstance(x, str) else x[0] for x in neg.findall(orig)})[:4]))
    elif len(neg.findall(rev)) > len(neg.findall(orig)):
        rv.append("negation added - make sure the meaning did not flip")
    hedge, strong = (HEDGE_ZH, STRONG_ZH) if zh else (HEDGE_EN, STRONG_EN)
    ho, hr = Counter(x.lower() if isinstance(x, str) else x[0].lower() for x in hedge.findall(orig)), Counter(x.lower() if isinstance(x, str) else x[0].lower() for x in hedge.findall(rev))
    so, sr = Counter(x.lower() if isinstance(x, str) else x[0].lower() for x in strong.findall(orig)), Counter(x.lower() if isinstance(x, str) else x[0].lower() for x in strong.findall(rev))
    if sum(ho.values()) > sum(hr.values()):
        ck.append("hedge removed (%s) - the claim became stronger" % ", ".join(sorted((ho - hr).keys())[:4]))
    elif sum(hr.values()) > sum(ho.values()) and not (ho and hr.keys() <= ho.keys() | {"can", "may"}):
        rv.append("hedge added (%s) - the claim became weaker; keep the author's strength" % ", ".join(sorted((hr - ho).keys())[:4]))
    added_strong = sorted((sr - so).keys())
    if added_strong:
        rv.append("stronger wording added (%s) - only if the original supports it" % ", ".join(added_strong[:4]))
    quant = QUANT_ZH if zh else QUANT_EN
    qo = Counter(x.lower() for x in quant.findall(orig))
    qr = Counter(x.lower() for x in quant.findall(rev))
    if qo != qr and (qo - qr):
        rv.append("quantifier/limiter changed (%s -> %s)" % (", ".join(sorted((qo - qr).keys())[:4]), ", ".join(sorted((qr - qo).keys())[:4]) or "-"))
    if CORREL.search(orig) and not CORREL.search(rev) and CAUSAL.search(rev) and not CAUSAL.search(orig):
        ck.append("correlation turned into causation ('%s' -> '%s')" % (CORREL.search(orig).group(0), CAUSAL.search(rev).group(0)))
    elif CAUSAL.search(rev) and not CAUSAL.search(orig):
        rv.append("causal wording added ('%s')" % CAUSAL.search(rev).group(0))
    if len(CONDITION.findall(orig)) > len(CONDITION.findall(rev)):
        rv.append("condition dropped ('%s')" % CONDITION.search(orig).group(0))
    return ck, rv


def edit_ratio(orig, rev):
    """Share of changed words (0 = identical)."""
    a, b = re.findall(r"\w+|[^\w\s]", orig.lower()), re.findall(r"\w+|[^\w\s]", rev.lower())
    if CJK.search(orig):
        a, b = list(re.sub(r"\s", "", orig)), list(re.sub(r"\s", "", rev))
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return round(1 - sm.ratio(), 3)


def word_diff(orig, rev):
    a, b = re.findall(r"\S+|\s+", orig), re.findall(r"\S+|\s+", rev)
    if CJK.search(orig):
        a, b = list(orig), list(rev)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.append("".join(a[i1:i2]))
        elif tag == "delete":
            out.append("[-%s-]" % "".join(a[i1:i2]))
        elif tag == "insert":
            out.append("{+%s+}" % "".join(b[j1:j2]))
        else:
            out.append("[-%s-]{+%s+}" % ("".join(a[i1:i2]), "".join(b[j1:j2])))
    return "".join(out)


# ---------------------------------------------------------------- hints (likely errors in the original)
UNCOUNT = r"informations|researches|evidences|equipments|knowledges|softwares|feedbacks|advices|trainings|works(?= (?:have shown|show))|datas"
EN_HINTS = [
    ("grammar", r"\ba (?=[aeio][a-z])(?!one|use|uni|eu|uk)\w+|\ban (?=[bcdfgjklmnpqrstvwxz])(?!hour|honest|honor|heir|MS|MR|NMR|LED|SVM|RNN|FPGA|HMM|X)\w+", "article a/an before vowel/consonant sound"),
    ("grammar", r"\b(%s)\b" % UNCOUNT, "uncountable noun used in plural"),
    ("grammar", r"\b(\w+) \1\b", "repeated word"),
    ("grammar", r"\b(more|most) (better|worse|easier|faster|larger|smaller|higher|lower|best|worst)\b", "double comparative"),
    ("grammar", r"\b(the|a|an) (the|a|an)\b", "double article"),
    ("grammar", r"\b(data|criteria|phenomena) (is|was|has)\b", "plural noun with singular verb (or decide on 'data' as mass noun consistently)"),
    ("grammar", r"\b(each|every) \w+ (are|were|have)\b", "each/every with plural verb"),
    ("grammar", r"\b(?:the|these|those|our|their|existing|such|many|several|both|all|few|some|most|various|other|two|three|multiple)\s+(?:[\w\-]+\s+){0,2}?(?!analysis|basis|thesis|process|class|loss|mass|gas|bias|series|species|news|physics|mathematics|this|its)(\w{3,}[^s']s)\s+(needs|shows|has|requires|suggests|indicates|achieves|performs|uses|depends|remains|leads|suffers|exhibits|provides|contains|is|was|does)\b", "possible subject-verb agreement (plural subject, singular verb)"),
    ("grammar", r"\b(is|are|was|were) (consist|compose)\b|\bconsists of\b(?= of)", "wrong verb form"),
    ("grammar", r"\bcomprised of\b", "'comprise' does not take 'of'"),
    ("punctuation", r"\s+[,.;:](?!\d)|[,;:](?=[A-Za-z])|\(\s|\s\)", "spacing around punctuation"),
    ("punctuation", r"[，。；：（）](?=[A-Za-z0-9 ])|(?<=[A-Za-z0-9 ])[，。；：（）]", "full-width punctuation in English text"),
    ("chinglish", r"\b(with the (rapid )?development of|more and more|plays? an? (important|vital|key|crucial) role|in recent years,? .{0,40}(has|have) (attracted|received)|"
                  r"it is worth (noting|mentioning) that|in order to|so as to|make (a|an) \w+ (analysis|research|study)|"
                  r"do (a|an) (research|experiment|study)|research on .{0,20} is (very )?important|the (results|data) (show|shows) that .{0,20} is (very )?good)\b", "Chinglish / formulaic phrase"),
    ("register", r"\b(a lot of|lots of|tons of|really|very very|pretty (much|good)|kind of|sort of|stuff|things like|huge|amazing|awesome|incredible|"
                 r"basically|actually|totally|super|gonna|wanna|OK|okay|etc\.\.\.)\b|!|\b\w+n't\b|\b(it's|that's|we're|they're|let's)\b", "colloquial wording / contraction"),
    ("register", r"\b(revolutionary|groundbreaking|game[- ]changing|perfect(ly)?|unprecedented|paradigm[- ]shift|best[- ]ever|world[- ]class|"
                 r"extremely|tremendous(ly)?|undoubtedly|obviously|clearly prove)\b", "promotional / absolute wording"),
    ("register", r"\b(I|me|my|you|your)\b", "personal pronoun unusual in this register"),
    ("concision", r"\b(the fact that|due to the fact that|in spite of the fact that|it is (important|necessary|possible) to note that|"
                  r"in the process of|a large number of|a majority of|is able to|has the ability to|make use of|carry out (an? )?(analysis|experiment)|"
                  r"perform (an? )?(analysis|evaluation) of|is (an? )?(indication|reflection) of)\b", "wordy phrase"),
    ("concision", r"\b(\w+tion) of the (\w+tion)\b", "stacked nominalisation"),
]
ZH_HINTS = [
    ("register", r"非常|特别地?|超级|很多|大家|我们觉得|搞|弄|啥|咋|挺|蛮|没啥|一下子|老是|！", "口语化或感叹表达"),
    ("register", r"首次|首创|填补.{0,4}空白|国际领先|国内领先|世界一流|革命性|颠覆性|完美|彻底解决", "宣传化或绝对化表述（需有依据）"),
    ("punctuation", r"[,;:!?](?=[㐀-鿿])|(?<=[㐀-鿿])[,;:!?]", "中文语境中使用半角标点"),
    ("punctuation", r"(?<=[㐀-鿿])\(|\)(?=[㐀-鿿])", "中文语境中使用半角括号"),
    ("grammar", r"通过.{1,30}，使.{1,20}|在.{1,15}中，.{0,6}在|对于.{1,15}来说，对", "句式杂糅（缺主语或介词重复）"),
    ("grammar", r"的的|了了|是是", "重复字"),
    ("concision", r"进行了?(研究|分析|测试|实验|比较|处理|优化|探讨)", "“进行+动词”可直接用动词"),
    ("concision", r"(基本上|总的来说|一般来说|可以说|应该说)", "冗余插入语"),
]


UK_RX = re.compile(r"\b(\w+?)(is(?:e|ed|es|ing|ation|ations|er|ers)|our(?:s|ed|ing|able)?|lling|lled|ller|tre(?:s)?|ogue(?:s)?|ence(?=\b)|yse(?:d|s)?)\b", re.I)
UK_WORDS = {"optimise": "optimize", "organise": "organize", "realise": "realize", "normalise": "normalize", "regularise": "regularize",
            "generalise": "generalize", "minimise": "minimize", "maximise": "maximize", "characterise": "characterize", "utilise": "utilize",
            "recognise": "recognize", "summarise": "summarize", "visualise": "visualize", "initialise": "initialize", "parameterise": "parameterize",
            "stabilise": "stabilize", "emphasise": "emphasize", "analyse": "analyze", "catalyse": "catalyze", "behaviour": "behavior", "colour": "color",
            "favour": "favor", "labour": "labor", "neighbour": "neighbor", "honour": "honor", "modelling": "modeling", "modelled": "modeled",
            "labelling": "labeling", "labelled": "labeled", "travelled": "traveled", "cancelled": "canceled", "signalling": "signaling",
            "centre": "center", "fibre": "fiber", "litre": "liter", "metre": "meter", "catalogue": "catalog", "defence": "defense",
            "programme": "program", "grey": "gray", "ageing": "aging", "aluminium": "aluminum", "sulphur": "sulfur", "tumour": "tumor",
            "oestrogen": "estrogen", "haemoglobin": "hemoglobin", "anaemia": "anemia", "paediatric": "pediatric", "learnt": "learned"}
US_WORDS = {v: k for k, v in UK_WORDS.items()}


def spelling_hits(text, target):
    """British forms when the target is American (and vice versa)."""
    out = []
    table = UK_WORDS if target == "us" else US_WORDS if target == "uk" else {}
    if not table:
        return out
    for m in re.finditer(r"[A-Za-z]+", text):
        w = m.group(0)
        lw = w.lower()
        stem = None
        for k in table:
            if lw == k or (lw.startswith(k[:-1]) and lw[len(k) - 1:] in ("e", "es", "ed", "ing", "er", "ers", "ation", "ations", "s", "") and len(k) > 5 and k.endswith("e")):
                stem = k
                break
            if lw in (k + "s", k + "ed", k + "ing", k + "r", k + "rs"):
                stem = k
                break
        if stem:
            rep = table[stem]
            if lw != stem:
                base_len = len(stem) - 1 if stem.endswith("e") and not lw.startswith(stem) else len(stem)
                rep = (rep[:-1] if stem.endswith("e") and not lw.startswith(stem) else rep) + lw[base_len:]
            out.append({"type": "spelling", "match": w, "why": "%s spelling; use '%s' (%s English)" % ("British" if target == "us" else "American", rep, "American" if target == "us" else "British")})
    return out


def mask_markup(text):
    t = MATH.sub(lambda m: "X" * len(m.group(0)), text)
    t = re.sub(r"\\[A-Za-z]+\*?(\[[^\]]*\])?(\{[^}]*\})?|~", lambda m: "X" * len(m.group(0)), t)
    return t


def hints(text, spelling=None):
    zh = bool(CJK.search(text)) and len(CJK.findall(text)) > len(re.findall(r"[A-Za-z]", text)) / 3
    out = spelling_hits(text, spelling) if not zh else []
    text = mask_markup(text)
    for typ, rx, why in (ZH_HINTS if zh else EN_HINTS):
        for m in re.finditer(rx, text, 0 if zh else re.I):
            tok = m.group(0)
            if typ == "grammar" and why == "repeated word" and (tok.lower().split()[0] in ("that", "had", "is") or re.match(r"\d", tok)):
                continue
            if typ == "register" and why.startswith("personal") and not re.search(r"\b(I|me|my|you|your)\b", tok):
                continue
            if why.startswith("personal") and tok == "I" and re.search(r"\b(Type|Phase|Class|Stage|Section|Table|Figure|Fig\.|Appendix|Grade|Part) I\b", text):
                continue
            out.append({"type": typ, "match": tok.strip(), "why": why})
    return out


# ---------------------------------------------------------------- terminology
def term_variants(sentences):
    """Spelling variants of the same term across the text: case, hyphen/space/joined, British/American, singular/plural."""
    words = Counter()
    for _sid, t in sentences:
        toks = re.findall(r"[A-Za-z][A-Za-z\-]*", t)
        for i in range(len(toks) - 1):
            words[toks[i] + " " + toks[i + 1]] += 1
    singles = Counter()
    for _sid, t in sentences:
        for m in re.finditer(r"\b[A-Za-z][A-Za-z\-]{2,}\b", t):
            singles[m.group(0)] += 1
    groups = {}

    def key(w):
        k = w.lower().replace("-", "").replace(" ", "")
        k = re.sub(r"(is|iz)(e|ed|es|ing|ation|ations)$", r"iz\2", k)
        k = re.sub(r"our$", "or", k)
        k = re.sub(r"(?<=[a-z])re$", "er", k) if k.endswith(("centre", "metre", "litre", "fibre")) else k
        return k
    for w, n in singles.items():
        if len(w) < 4:
            continue
        groups.setdefault(key(w), Counter())[w] += n
    # two-word forms ('data set' vs 'dataset', 'pre training')
    for w, n in words.items():
        if " " in w and len(w) >= 6:
            k = key(w)
            if k in groups:
                groups[k][w] += n
    out = []
    for k, c in groups.items():
        forms = [f for f in c if not (f[0].isupper() and f.lower() in {x.lower() for x in c} and sum(1 for x in c if x.lower() == f.lower()) > 1 and f.istitle() and False)]
        lowered = {f.lower() for f in forms}
        if len(forms) < 2:
            continue
        # sentence-initial capitalisation is not a variant
        non_initial = [f for f in forms]
        distinct = {f.lower().replace("-", "").replace(" ", "") for f in forms}
        if len(lowered) == 1 and all(f[:1].isupper() == forms[0][:1].isupper() for f in forms):
            continue
        if len(lowered) == 1:
            # only case differs: ignore if the capitalised form occurs only sentence-initially (checked by caller)
            pass
        out.append({"key": k, "forms": dict(c.most_common()), "preferred": c.most_common(1)[0][0]})
    return out


def sentence_initial(word, sentences):
    for _sid, t in sentences:
        for m in re.finditer(r"\b%s\b" % re.escape(word), t):
            pre = t[:m.start()].rstrip()
            if pre and not re.search(r"[.!?:]\s*$|^\W*$", pre):
                return False
    return True


ABBR_DEF = re.compile(r"([A-Za-z][A-Za-z\- ]{3,80}?)\s*\(\s*([A-Z][A-Za-z0-9\-]*[A-Z0-9][A-Za-z0-9\-]*s?)\s*\)")


def abbreviations(sentences):
    """{abbr: {defined_at, expansion, first_use, uses, redefined}}"""
    out = OrderedDict()
    for sid, t in sentences:
        for m in ABBR_DEF.finditer(t):
            ab = m.group(2)
            if len(ab) < 2 or re.fullmatch(r"\d+", ab):
                continue
            letters = [w[0].lower() for w in re.findall(r"[A-Za-z]+", m.group(1))]
            if ab[0].lower() not in letters:
                continue
            d = out.setdefault(ab, {"defined_at": [], "expansion": [], "first_use": None, "uses": 0})
            d["defined_at"].append(sid)
            d["expansion"].append(" ".join(m.group(1).split()[-len(ab.rstrip("s")) - 2:]))
    for sid, t in sentences:
        for ab, d in out.items():
            for m in re.finditer(r"(?<![\w\-])%s(?![\w\-])" % re.escape(ab), t):
                d["uses"] += 1
                if d["first_use"] is None:
                    d["first_use"] = sid
    return out
