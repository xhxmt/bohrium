"""Case input discovery, output-contract handling and result.json assembly."""
from __future__ import annotations

import glob
import json
import os
import re
import time
import unicodedata

TASK_KEYS = ("task", "tasks", "instruction", "instructions", "prompt", "question", "questions", "query", "queries",
             "requirement", "requirements", "goal", "objective", "description", "request", "subtasks", "items")
# searched in this order; the first key found anywhere in case.json wins
CONTRACT_KEYS_STRONG = ("output_contract", "outputContract", "output_schema", "outputSchema", "result_schema",
                        "resultSchema", "required_fields", "requiredFields", "required_outputs", "expected_output",
                        "expectedOutput", "response_format", "deliverables")
# generic names: only accepted when the value really describes fields (not a path like "/app/output")
CONTRACT_KEYS_WEAK = ("outputs", "output")
FILE_RE = re.compile(r"^[\w\-./]+\.(jsonl|ndjson|json|md|markdown|csv|tsv|html?|txt|png|jpe?g|svg|pdf|tex|bib|ris|enw|nbib|rtf|doc|docx|xlsx|pptx|xml|yaml|yml|graphml|gexf|ttl|nt|rdf|owl|cypher)$",
                     re.I)
TYPE_WORDS = {"string": "string", "str": "string", "text": "string", "markdown": "string",
              "integer": "integer", "int": "integer", "number": "number", "float": "number",
              "boolean": "boolean", "bool": "boolean",
              "array": "array", "list": "array", "object": "object", "dict": "object", "map": "object"}


# --------------------------------------------------------------------------
# reading the case
# --------------------------------------------------------------------------

def load_case(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    txt = raw.decode("utf-8", "replace")
    try:
        return json.loads(txt), None
    except Exception as e:
        return {"_raw_text": txt}, "case.json is not valid JSON (%s); treated as plain text" % e


def _walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            for x in _walk(v, path + "/" + str(k)):
                yield x
    elif isinstance(o, list):
        for i, v in enumerate(o):
            for x in _walk(v, path + "[%d]" % i):
                yield x
    else:
        yield path, o


def find_key(o, names):
    """First value whose key matches one of names (case-insensitive), depth-first."""
    low = [n.lower() for n in names]
    if isinstance(o, dict):
        for k, v in o.items():
            if str(k).lower() in low:
                return k, v
        for v in o.values():
            r = find_key(v, names)
            if r:
                return r
    elif isinstance(o, list):
        for v in o:
            r = find_key(v, names)
            if r:
                return r
    return None


def find_all_keys(o, name, path=""):
    """Every (path, key, value) whose key equals name (case-insensitive)."""
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            if str(k).lower() == name.lower():
                out.append((path + "/" + str(k), k, v))
            out += find_all_keys(v, name, path + "/" + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out += find_all_keys(v, name, path + "[%d]" % i)
    return out


def case_id(case, path):
    if isinstance(case, dict):
        for k in ("case_id", "caseId", "case", "id", "uid", "name"):
            for kk, v in case.items():
                if str(kk).lower() == k.lower() and isinstance(v, (str, int)) and str(v).strip():
                    return str(v)
        for k in ("case_id", "caseId"):
            r = find_key(case, [k])
            if r and isinstance(r[1], (str, int)) and str(r[1]).strip():
                return str(r[1])
    stem = os.path.splitext(os.path.basename(path))[0]
    if stem and stem.lower() not in ("case", "input"):
        return stem
    return os.path.basename(os.path.dirname(os.path.abspath(path))) or "case"


def _in_contract(path):
    keys = [k.lower() for k in re.findall(r"/([^/\[\]]+)", path)]
    return any(k in [c.lower() for c in CONTRACT_KEYS_STRONG + CONTRACT_KEYS_WEAK] for k in keys)


# --------------------------------------------------------------------------
# output contract
# --------------------------------------------------------------------------

def _describes_fields(v):
    """True when a generic "output"/"outputs" value lists result fields (not e.g. a directory path)."""
    if isinstance(v, (dict, list)):
        return bool(v)
    if isinstance(v, str):
        s = v.strip()
        if s.startswith(("/", "./", "~")) or FILE_RE.match(s):
            return False
        return bool(re.search(r"`[A-Za-z_][\w.]*`", s)) or len(re.findall(r"\b[a-z]+_[a-z_]+\b", s)) >= 2
    return False


def find_contract(case):
    """(contract dict {key: value} or None, required field names)."""
    for k in CONTRACT_KEYS_STRONG:
        r = find_key(case, [k])
        if r and r[1] not in (None, "", [], {}):
            return {r[0]: r[1]}, contract_fields(r[1])
    for k in CONTRACT_KEYS_WEAK:
        for _p, key, v in find_all_keys(case, k):
            if _describes_fields(v):
                return {key: v}, contract_fields(v)
    return None, []


SCHEMA_META = ("description", "format", "type", "notes", "note", "title", "$schema", "$id", "required",
               "additionalProperties", "examples", "definitions", "$defs")


def _is_meta_key(d, k):
    """Keys of a contract dict that describe the contract itself rather than a result field.
    A flat contract ({"case_id": "string", "title": "string", "notes": "..."}) keeps "title",
    "notes", "description" as fields; they are meta keys only in a JSON-Schema-like dict."""
    v = d[k]
    if k in ("$schema", "$id"):
        return True
    if FILE_RE.match(str(k)):
        return True
    if k in ("file", "path", "filename") and isinstance(v, str) and FILE_RE.match(v.strip()):
        return True
    if k == "files" and isinstance(v, list) and all(isinstance(x, str) for x in v):
        return True
    schema_like = d.get("type") in ("object", "array") or "required" in d or "additionalProperties" in d \
        or "$schema" in d
    return schema_like and k in SCHEMA_META


def contract_fields(val):
    """Field names required by an output contract in any common shape."""
    fields = []
    if isinstance(val, dict):
        props = val.get("properties") if isinstance(val.get("properties"), dict) else None
        req = val.get("required") if isinstance(val.get("required"), list) else None
        flds = None
        flat = any(x in val for x in ("case_id", "caseId", "status"))  # {"case_id": ..., "status": ..., "result": "..."} lists fields itself
        for k in ("fields", "required_fields", "keys", "result_fields", "result.json", "result_json", "result",
                  "schema"):
            if k in val:
                v = val[k]
                if flat and k in ("result", "schema", "result.json", "result_json", "keys"):
                    continue
                if isinstance(v, str) and k not in ("fields", "required_fields", "result_fields"):
                    continue  # a description of one field, not a field list
                if isinstance(v, dict) and set(v) <= {"type", "description", "items", "desc", "example", "format", "enum"}:
                    continue
                flds = v
                break
        if props:
            fields = list(props.keys())
            if req:
                fields = list(dict.fromkeys(list(req) + fields))
        elif req:
            fields = list(req)
        elif flds is not None:
            fields = contract_fields(flds)
        else:
            fields = [k for k in val.keys() if not _is_meta_key(val, k)]
    elif isinstance(val, list):
        for x in val:
            if isinstance(x, str):
                f = x.split(":")[0].strip()
                if not FILE_RE.match(f):
                    fields.append(f)
            elif isinstance(x, dict):
                n = x.get("name") or x.get("field") or x.get("key") or x.get("id")
                if n:
                    fields.append(str(n))
    elif isinstance(val, str):
        fields = re.findall(r"`([A-Za-z_][\w.]*)`", val) or re.findall(r"\b([a-z]+_[a-z_]+)\b", val)
        fields = [f for f in fields if not FILE_RE.match(f)]
    out = []
    for f in fields:
        f = str(f).strip()
        if f and f not in out and len(f) <= 80:
            out.append(f)
    return out


def contract_files(contract):
    """File names (other than result.json) that the contract asks for."""
    out = []
    if not contract:
        return out

    def add(s):
        s = s.strip()
        if FILE_RE.match(s) and os.path.basename(s) != "result.json" and s not in out:
            out.append(s)
    for p, v in _walk(contract):
        for part in re.split(r"[/\[\]]", p):
            if part:
                add(part)
        if isinstance(v, str):
            for m in re.findall(r"`([^`\s]+)`", v):
                add(m)
            if FILE_RE.match(v.strip()):
                add(v)
    return out


def _type_of(spec):
    """Expected JSON type of a contract field spec, or None if not stated."""
    if isinstance(spec, dict):
        t = spec.get("type")
        if isinstance(t, list):
            t = next((x for x in t if x != "null"), None)
        if isinstance(t, str) and t.lower() in TYPE_WORDS:
            return TYPE_WORDS[t.lower()]
        if "items" in spec:
            return "array"
        if "properties" in spec:
            return "object"
        return None
    if isinstance(spec, list):
        return "array"
    if isinstance(spec, str):
        s = spec.strip().lower()
        m = re.match(r"^(list|array|\[)", s)
        if m:
            return "array"
        m = re.match(r"^(dict|object|map|\{)", s)
        if m:
            return "object"
        w = re.match(r"^([a-z]+)\b", s)
        if w and w.group(1) in TYPE_WORDS and (len(s.split()) <= 3 or re.match(r"^[a-z]+\s*[(:,\-—]", s)):
            return TYPE_WORDS[w.group(1)]
    return None


def _items_of(spec):
    """Item type of a list spec given as text: "list of strings", "array[string]", "list[str]"."""
    if isinstance(spec, str):
        m = re.match(r"^\s*(?:list|array)\s*(?:of\s+|\[|<)\s*([a-z]+)", spec.strip().lower())
        if m:
            w = m.group(1).rstrip("s") if m.group(1) not in ("bools",) else "bool"
            return TYPE_WORDS.get(m.group(1)) or TYPE_WORDS.get(w)
    if isinstance(spec, list) and spec and all(isinstance(x, str) for x in spec):
        return None
    return None


def contract_specs(contract):
    """{field: {"type": json type or None, "description": str or None}} from the contract."""
    if not contract:
        return {}
    val = list(contract.values())[0]
    specs = {}

    def from_dict(d):
        props = d.get("properties") if isinstance(d.get("properties"), dict) else None
        if props:
            for k, v in props.items():
                specs[k] = {"type": _type_of(v), "description": v.get("description") if isinstance(v, dict) else None}
                if isinstance(v, dict) and isinstance(v.get("items"), dict):
                    specs[k]["items"] = _type_of(v["items"])
            return
        for k in ("fields", "required_fields", "keys", "result_fields", "result.json", "result_json", "result", "schema"):
            if k in d:
                walk(d[k])
                return
        for k, v in d.items():
            if _is_meta_key(d, k):
                continue
            specs[k] = {"type": _type_of(v), "description": v if isinstance(v, str) else (
                v.get("description") if isinstance(v, dict) else None), "items": _items_of(v)}
            if isinstance(v, dict) and isinstance(v.get("items"), dict):
                specs[k]["items"] = _type_of(v["items"])

    def walk(v):
        if isinstance(v, dict):
            from_dict(v)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, dict):
                    n = x.get("name") or x.get("field") or x.get("key") or x.get("id")
                    if n:
                        specs[str(n)] = {"type": _type_of(x), "description": x.get("description")}
                elif isinstance(x, str) and ":" in x:
                    n, desc = x.split(":", 1)
                    specs[n.strip()] = {"type": _type_of(desc), "description": desc.strip(), "items": _items_of(desc)}
    walk(val)
    return specs


GENERIC_TASK_MD_RE = re.compile(r"SKILL\.md|/app/submission|评分维度|Skill authoring task|交付要求")


def task_text(case, task_md_path=None, limit=16000, display=False):
    """Task wording from case.json (task keys first, then every other top-level key such as
    constraints / evidence scope / target language) plus task.md.

    display=True: what run_case prints. A task.md that is the generic topic statement for Skill
    authors (it mentions SKILL.md, /app/submission, the scoring table ...) is shortened to its
    opening lines when case.json has its own task, so it does not crowd every later turn."""
    parts = []
    nc = {k: v for k, v in case.items() if not _in_contract("/" + str(k))} if isinstance(case, dict) else case
    seen = set()
    for k in TASK_KEYS:
        r = find_key(nc, [k])
        if r:
            v = r[1]
            seen.add(str(r[0]).split("/")[-1].split(".")[-1])
            parts.append("%s: %s" % (r[0], v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)))
    has_task = bool(parts)
    if isinstance(nc, dict):
        extra = {k: v for k, v in nc.items() if k not in seen and k not in TASK_KEYS and not str(k).startswith("_")
                 and k not in ("case_id", "caseId", "id")}
        if extra:
            ej = json.dumps(extra, ensure_ascii=False)
            parts.append("other case.json fields (constraints, materials, scope ...): " +
                         (ej if len(ej) <= 4000 else ej[:4000] + " ...[read case.json for the rest]"))
    if "_raw_text" in case:
        parts.append(case["_raw_text"])
    if task_md_path and os.path.isfile(task_md_path):
        with open(task_md_path, encoding="utf-8", errors="replace") as fh:
            md = fh.read()
        if display and has_task and len(md) > 1500 and GENERIC_TASK_MD_RE.search(md):
            parts.append("task.md (%d chars) is the general topic statement written for Skill authors; the case "
                         "task is the case.json text above. Opening lines:\n%s\n...[full text: %s - its "
                         "'create SKILL.md / submit to /app/submission' parts are not this case's job]" % (
                             len(md), md[:900].rstrip(), task_md_path))
        else:
            parts.append("task.md:\n" + md)
    t = "\n".join(parts)
    if len(t) > limit:
        return t[:limit] + "\n...[TRUNCATED at %d characters: read %s and case.json in full before answering]" % (
            limit, task_md_path or "task.md")
    return t


# --------------------------------------------------------------------------
# automatic values for contract fields
# --------------------------------------------------------------------------


def field_tokens(field):
    f = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(field))
    toks = re.findall(r"[a-z]+|\d+|[一-鿿]+", f.lower())
    return toks


# Field names that ask for the agent's own work on the paper (translation, summary, knowledge
# structure, comparison, verification ...). The parse holds only the original text, so such a
# field is never filled automatically: "translated_title" must not receive the English title.


def json_type(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    return "object"


def to_markdown(v, depth=0):
    """Readable text for any JSON value (tables for uniform lists of dicts)."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, (int, float, bool)):
        return str(v)
    if isinstance(v, list):
        if not v:
            return ""
        if all(isinstance(x, dict) for x in v):
            keys = []
            for x in v:
                for k in x:
                    if k not in keys and not isinstance(x[k], (dict, list)) or (k not in keys and isinstance(x[k], list) and all(isinstance(y, str) for y in x[k])):
                        keys.append(k)
            keys = keys[:8]
            if keys:
                cell = lambda y: (", ".join(y) if isinstance(y, list) else str(y if y is not None else "")).replace("|", "\\|").replace("\n", " ")[:300]  # noqa: E731
                rows = ["| " + " | ".join(keys) + " |", "|" + "-|" * len(keys)]
                rows += ["| " + " | ".join(cell(x.get(k)) for k in keys) + " |" for x in v]
                return "\n".join(rows)
        return "\n".join("- " + to_markdown(x, depth + 1).replace("\n", "\n  ") for x in v)
    if isinstance(v, dict):
        if isinstance(v.get("text"), str) and len(v) <= 3:
            return v["text"]
        return "\n".join("- **%s**: %s" % (k, to_markdown(x, depth + 1).replace("\n", "\n  ")) for k, x in v.items())
    return json.dumps(v, ensure_ascii=False)


def type_ok(v, expected):
    if not expected or v is None:
        return True
    t = json_type(v)
    return t == expected or (expected == "number" and t == "integer")


def coerce(v, expected):
    """Fit an automatic value to the contract's declared JSON type. Never returns None for a non-empty value:
    lists/objects become readable Markdown for string fields, wrappers for array/object fields."""
    if v is None or type_ok(v, expected):
        return v
    t = json_type(v)
    if expected == "string":
        return to_markdown(v)
    if expected == "array":
        return [v]
    if expected in ("integer", "number"):
        if t == "string" and re.fullmatch(r"-?\d+(\.\d+)?", v.strip()):
            return int(v) if expected == "integer" and "." not in v else float(v)
        if t == "array":
            return len(v)
        if t == "object" and isinstance(v.get("count"), (int, float)):
            return v["count"]
        return v
    if expected == "object":
        if t == "array":
            return {"items": v, "count": len(v)}
        return {"value": v}
    if expected == "boolean":
        return bool(v)
    return v


def case_task(case):
    """The case's own task wording (case.json only, no generic task.md) - use this for language/style detection."""
    return task_text(case, None, limit=20000) if case else ""


def contract_summary(contract):
    """Lines describing required fields (with declared types) and files."""
    if not contract:
        return ["(no output_contract in case.json)"]
    specs = contract_specs(contract)
    fields = contract_fields(list(contract.values())[0])
    out = []
    for f in fields:
        sp = specs.get(f) or {}
        out.append("  field %-28s %s%s" % (f, sp.get("type") or "", (" - " + str(sp.get("description"))[:120]) if sp.get("description") else ""))
    for fn in contract_files(contract):
        out.append("  file  %s" % fn)
    return out


def best_key(field, rules, broad=()):
    """Pick the mapping rule whose pattern matches the most field tokens (specific rules before broad ones)."""
    f = str(field)
    toks = [t for t in field_tokens(f)] + [f]
    toks += [f[i:i + 2] for i in range(len(f) - 1) if re.match(r"[\u3400-\u9fff]{2}", f[i:i + 2])]
    best, bs = None, 0
    for i, (rx, k) in enumerate(rules):
        n = sum(1 for t in toks if re.search(rx, t, re.I))
        if not n:
            continue
        score = n * 10 - (5 if k in broad else 0) - i * 0.01
        if score > bs:
            best, bs = k, score
    return best


def list_outputs(out_dir):
    """Every file under out_dir (relative path -> bytes), for result.json 'outputs'."""
    res = {}
    for root, _d, fs in os.walk(out_dir):
        for f in sorted(fs):
            p = os.path.join(root, f)
            res[os.path.relpath(p, out_dir)] = os.path.getsize(p)
    return res


def png_preview(pdf, out_dir, pages=2):
    """Render the first pages of a PDF to PNG (pdftoppm or PyMuPDF); returns the PNG paths."""
    import shutil
    import subprocess
    if not pdf or not os.path.exists(pdf):
        return []
    stem = os.path.join(out_dir, os.path.splitext(os.path.basename(pdf))[0] + "_preview")
    made = []
    if shutil.which("pdftoppm"):
        try:
            subprocess.run(["pdftoppm", "-png", "-r", "80", "-f", "1", "-l", str(pages), pdf, stem], capture_output=True, timeout=120)
        except Exception:
            pass
        made = sorted(glob.glob(stem + "*.png"))
    if not made:
        try:
            import fitz  # type: ignore
            d = fitz.open(pdf)
            for i in range(min(pages, len(d))):
                p = "%s-%d.png" % (stem, i + 1)
                d[i].get_pixmap(dpi=80).save(p)
                made.append(p)
        except Exception:
            pass
    return made


def split_uncertainties(items):
    """Sort free-text uncertainty lines into the three groups the task asks to report separately."""
    gaps, undet, fails = [], [], []
    for x in items or []:
        t = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
        if re.search(r"PROBLEM|fail|error|crash|timeout|TIMEOUT|not installed|unavailable|could not be read|unreadable|no TeX|open check|无法读取|运行失败|报错", t, re.I):
            fails.append(x)
        elif re.search(r"gap|missing|not in the|no source|not provided|not given|lacks|absent|title only|缺失|缺少|未提供|未给出|材料中没有|没有记录", t, re.I):
            gaps.append(x)
        else:
            undet.append(x)
    return limits_block(gaps, undet, fails)


def limits_block(material_gaps=(), cannot_determine=(), run_failures=()):
    """Task requirement: missing material, undeterminable items and run failures reported separately."""
    return {"material_gaps": list(material_gaps), "cannot_determine": list(cannot_determine), "run_failures": list(run_failures)}


# --------------------------------------------------------------------------
# quote verification
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# result assembly
# --------------------------------------------------------------------------

def strict_schema(contract):
    val = list(contract.values())[0] if isinstance(contract, dict) and contract else None
    return isinstance(val, dict) and val.get("additionalProperties") is False


