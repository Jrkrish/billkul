"""Model bake-off: Billkul's decision path with one SIE model swapped. The rule is in eval/BAKEOFF_RULE.md.

  uv run python eval/bakeoff.py run --set A --swap extract=Qwen/Qwen3.5-4B [--fresh]
  uv run python eval/bakeoff.py run --set B --swap none --fresh      today's models, cache off (run-to-run variation)
  uv run python eval/bakeoff.py warm --swap extract=Qwen/Qwen3.5-4B  one tiny call; its seconds are the cold start
  uv run python eval/bakeoff.py report                               eval/BAKEOFF.md from eval/bakeoff/*.json

Steps: extract (billkul.extract.LLM), rerank (billkul.match.RERANK), ocr (billkul.readers.MODELS["ocr"]).
Voice sets D, E and F take only the extract swap. The sets are run by eval/all_sets.py (its logic is reused, not
copied); this file only swaps one model, records credits and time per deal, and writes eval/bakeoff/ and eval/BAKEOFF.md.
Nothing in billkul/ changes: every swap is a patch that is undone when the run ends.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import threading
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
OUT = ROOT / "eval" / "bakeoff"
REPORT = ROOT / "eval" / "BAKEOFF.md"
ALL_SETS = ROOT / "eval" / "all_sets"
STEPS = ("extract", "rerank", "ocr")
SETS = "ABCDEF"
TEXT = "ABC"
VOICE = "DEF"
SELECTION = {"extract": "ABDEF", "rerank": "AB", "ocr": "AB"}   # set C only confirms
_here = threading.local()                                      # the deal the current thread is working on
_lock = threading.Lock()


# ---------- the swap ----------
def parse_swap(text: str) -> tuple[str | None, str | None]:
    """'none' -> (None, None); 'STEP=MODEL' -> (step, model)."""
    if text == "none":
        return None, None
    step, sep, model = text.partition("=")
    if not sep or step not in STEPS or not model.strip():
        raise ValueError(f"--swap must be 'none' or STEP=MODEL with STEP one of {', '.join(STEPS)} (got {text!r})")
    return step, model.strip()


def check_allowed(set_letter: str, step: str | None) -> None:
    if set_letter not in SETS:
        raise ValueError(f"unknown set {set_letter!r}; use one of {', '.join(SETS)}")
    if set_letter in VOICE and step in ("rerank", "ocr"):
        raise ValueError(f"voice set {set_letter} takes only --swap extract=... or --swap none, not {step}: "
                         "voice sets use the stored transcripts, so the rerank and OCR steps are not part of them")


def today() -> dict[str, str]:
    """The model each step uses now, read from the code."""
    from billkul import extract, match, readers
    return {"extract": extract.LLM, "rerank": match.RERANK, "ocr": readers.MODELS["ocr"]}


class Patches:
    """Constants changed for one run, all put back by restore()."""

    def __init__(self) -> None:
        self._undo: list = []

    def attr(self, obj, name: str, value) -> None:
        self._undo.append((lambda o=obj, n=name, v=getattr(obj, name): setattr(o, n, v)))
        setattr(obj, name, value)

    def item(self, mapping: dict, key: str, value) -> None:
        self._undo.append((lambda m=mapping, k=key, v=mapping[key]: m.__setitem__(k, v)))
        mapping[key] = value

    def env(self, name: str, value: str) -> None:
        old = os.environ.get(name)
        self._undo.append((lambda n=name, v=old: os.environ.pop(n, None) if v is None else os.environ.__setitem__(n, v)))
        os.environ[name] = value

    def restore(self) -> None:
        while self._undo:
            self._undo.pop()()


ADAPTER_NOTE = "schema type arrays rewritten as anyOf (same meaning)"
_STRING_KEYS = ("minLength", "maxLength", "pattern", "format")
_NUMBER_KEYS = ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf")
_ARRAY_KEYS = ("items", "prefixItems", "additionalItems", "contains", "minContains", "maxContains",
               "minItems", "maxItems", "uniqueItems")
_OBJECT_KEYS = ("properties", "required", "additionalProperties", "patternProperties", "propertyNames",
                "minProperties", "maxProperties", "dependentRequired")
_KEYS_OF = {"string": _STRING_KEYS, "number": _NUMBER_KEYS, "integer": _NUMBER_KEYS, "array": _ARRAY_KEYS,
            "object": _OBJECT_KEYS, "boolean": (), "null": ()}
_SCHEMA_MAPS = ("properties", "patternProperties", "$defs", "definitions", "dependentSchemas")   # key -> schema
_SCHEMA_ONE = ("items", "additionalItems", "additionalProperties", "contains", "propertyNames", "not", "if", "then", "else")
_SCHEMA_LISTS = ("anyOf", "oneOf", "allOf", "prefixItems")


def _value_fits(value, t: str) -> bool:
    """Whether a JSON value is of JSON Schema type t (a bool is never a number)."""
    if t == "null":
        return value is None
    if t == "boolean":
        return isinstance(value, bool)
    if t == "string":
        return isinstance(value, str)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "integer":
        return (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, float) and value.is_integer())
    return isinstance(value, list) if t == "array" else isinstance(value, dict) if t == "object" else False


def to_anyof(schema):
    """A deep copy of a JSON Schema in which every {"type": [t1, t2], ...} becomes {"anyOf": [{"type": t1, ...},
    {"type": t2, ...}]}. Each keyword goes only into the branch whose type it belongs to; enum and const values go to the
    branch of their own type. Keywords that apply to every type (description, nested anyOf and the like) stay outside.
    A plain string "type" is left as it is."""
    import copy
    if isinstance(schema, list):
        return [to_anyof(x) for x in schema]
    if not isinstance(schema, dict):
        return copy.deepcopy(schema)
    node = {}
    for key, value in schema.items():
        if key in _SCHEMA_MAPS and isinstance(value, dict):
            node[key] = {k: to_anyof(v) for k, v in value.items()}
        elif key in _SCHEMA_ONE or key in _SCHEMA_LISTS:
            node[key] = to_anyof(value)
        else:
            node[key] = copy.deepcopy(value)
    types = node.get("type")
    if not isinstance(types, list):
        return node
    types = list(dict.fromkeys(types))
    taken = {"type"}
    branches = []
    for t in types:
        branch = {"type": t}
        for k in _KEYS_OF.get(t, ()):
            if k in node:
                branch[k] = node[k]
        branches.append(branch)
    taken.update(k for keys in _KEYS_OF.values() for k in keys)   # a keyword of a type not listed has no effect
    for key in ("enum", "const"):
        if key not in node:
            continue
        taken.add(key)
        values = node[key] if key == "enum" else [node[key]]
        placed = [[] for _ in types]
        for v in values:
            for i, t in enumerate(types):
                if _value_fits(v, t):
                    placed[i].append(v)
                    break
        keep = [(b, vs) for b, vs in zip(branches, placed) if vs]
        branches = []
        for b, vs in keep:
            b["enum"] = vs
            branches.append(b)
        if not branches:
            branches = [{"type": types[0], "enum": []}]   # nothing can match, as before
    out = {k: v for k, v in node.items() if k not in taken}
    out["anyOf"] = branches
    return out


def adapter_needed(step: str | None, model: str | None) -> bool:
    """True when the extract model is not today's one: its backend refuses type arrays in a JSON Schema."""
    if step != "extract":
        return False
    from billkul import extract
    return model != extract.LLM


def apply_swap(p: Patches, step: str | None, model: str | None) -> None:
    from billkul import extract, match, readers
    if step == "extract":
        if adapter_needed(step, model):
            original = extract._llm_json

            def adapted(task, text, schema, *a, **k):
                return original(task, text, to_anyof(schema), *a, **k)
            p.attr(extract, "_llm_json", adapted)
        p.attr(extract, "LLM", model)
    elif step == "rerank":
        p.attr(match, "RERANK", model)
    elif step == "ocr":
        p.item(readers.MODELS, "ocr", model)


# ---------- credits and time per deal ----------
class Meter:
    """Per-deal credits and fresh-call time. A deal is named by the first paper its thread reads (a folder name for
    text sets, the recording file for voice sets), so it stays right when run_text works on four deals at once."""

    def __init__(self) -> None:
        self.by_deal: dict[str, dict] = {}
        self.unnamed = 0

    def traced(self, fn):
        from billkul import sie
        _here.key = None
        tok = sie.current_trace.set(sie.new_trace())
        stats: dict = {}
        try:
            return fn(), stats
        finally:
            tr = sie.current_trace.get()
            sie.current_trace.reset(tok)
            stats.update(self._keep(getattr(_here, "key", None), tr["calls"]))

    def _keep(self, key, calls: list) -> dict:
        by_model: dict[str, float] = {}
        ms_by_model: dict[str, int] = {}
        for c in calls:
            by_model[c["model"]] = by_model.get(c["model"], 0.0) + c["credits"]
            if not c["cached"]:
                ms_by_model[c["model"]] = ms_by_model.get(c["model"], 0) + (c["ms"] or 0)
        stats = {"credits": round(sum(c["credits"] for c in calls), 1),
                 "credits_by_model": {m: round(v, 1) for m, v in by_model.items()},
                 "fresh_ms_by_model": ms_by_model, "fresh": sum(1 for c in calls if not c["cached"])}
        with _lock:
            if key is None:
                self.unnamed += 1
            else:
                self.by_deal[key] = stats
        return stats

    def wrapper(self):
        """Replacement for all_sets.traced: same return value, (value, fresh call count)."""
        def traced(fn):
            value, stats = self.traced(fn)
            return value, stats["fresh"]
        return traced

    def attach(self, rows: list[dict]) -> None:
        for r in rows:
            s = self.by_deal.get(r.get("recording") or r["id"])
            r["credits"] = s["credits"] if s else None
            r["credits_by_model"] = dict(s["credits_by_model"]) if s else {}
            r["fresh_ms_by_model"] = dict(s["fresh_ms_by_model"]) if s else {}


def _naming(orig, name_of):
    def read(path, *a, **k):
        _here.key = name_of(Path(path))
        return orig(path, *a, **k)
    return read


# ---------- running a set ----------
def execute(set_letter: str, step: str | None, model: str | None, fresh: bool) -> list[dict]:
    """Run one set with one swap; return the rows with credits and times added. Everything patched is restored."""
    check_allowed(set_letter, step)
    import all_sets
    from billkul import readers
    meter = Meter()
    p = Patches()
    try:
        apply_swap(p, step, model)
        if fresh:
            p.env("BILLKUL_CACHE", "off")
        p.attr(all_sets, "traced", meter.wrapper())
        p.attr(readers, "read_any", _naming(readers.read_any, lambda path: path.parent.name))
        p.attr(readers, "read_voice", _naming(readers.read_voice, lambda path: path.name))
        p.attr(all_sets, "SET", set_letter)
        if set_letter in VOICE:
            p.env("VOICE_SET", set_letter)
            rows = all_sets.run_voice()
        else:
            rows = all_sets.run_text(all_sets.TEXT_SETS[set_letter])
    finally:
        p.restore()
    if meter.unnamed:
        print(f"warning: {meter.unnamed} deal(s) could not be matched to a row; their credits are missing", file=sys.stderr)
    meter.attach(rows)
    return rows


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    s = {"n": n}
    for o in ("right", "asked", "wrong", "error"):
        s[o] = sum(r.get("outcome") == o for r in rows)
    s["overpaid"] = round(sum(r.get("overpaid", 0) for r in rows), 2)
    s["overheld"] = round(sum(r.get("overheld", 0) for r in rows), 2)
    s["paid_should_ask"] = sum(1 for r in rows if r.get("paid_should_ask"))
    if rows and all(r.get("kind") == "text" for r in rows):
        for key, field in (("bill_lines", "bill"), ("deal_fields", "deal"), ("challan", "challan")):
            items = [x for r in rows for x in r.get(field, [])]
            s[f"{key}_ok"] = sum(1 for x in items if x.get("ok"))
            s[f"{key}_n"] = len(items)
    cr = [r["credits"] for r in rows if r.get("credits") is not None]
    s["credits_per_deal"] = round(sum(cr) / len(cr), 2) if cr else None
    s["fresh_calls"] = sum(r.get("fresh_calls", 0) for r in rows)
    return s


def out_name(set_letter: str, step: str | None, model: str | None, fresh: bool) -> str:
    m = (model or "none").replace("/", "_").replace("\\", "_")
    return f"{set_letter}__{step or 'none'}__{m}" + ("__fresh" if fresh else "") + ".json"


def run_one(set_letter: str, swap: str, fresh: bool, out_dir: Path = OUT) -> Path:
    step, model = parse_swap(swap)
    check_allowed(set_letter, step)
    adapted = adapter_needed(step, model)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    t0 = time.perf_counter()
    rows = execute(set_letter, step, model, fresh)
    result = {"set": set_letter, "step": step or "none", "model": model or "none", "fresh": fresh, "started": started,
              "seconds": round(time.perf_counter() - t0, 1), "rows": rows, "summary": summarize(rows)}
    if adapted:
        result["adapter"] = ADAPTER_NOTE
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / out_name(set_letter, step, model, fresh)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    s = result["summary"]
    print(f"{set_letter} {result['step']} {result['model']}: n={s['n']} right={s['right']} asked={s['asked']} wrong={s['wrong']} "
          f"error={s['error']} overpaid={s['overpaid']} credits/deal={s['credits_per_deal']} -> {path.name}")
    return path


# ---------- warm ----------
def _tiny_png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    w = h = 32
    raw = b"".join(b"\x00" + b"\xff" * (3 * w) for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def warm(swap: str, out_dir: Path = OUT) -> float:
    """One tiny, uncached call to the model; the seconds it takes (cold start included) are saved in warm.json."""
    step, model = parse_swap(swap)
    if step is None:
        raise ValueError("warm needs --swap STEP=MODEL")
    from sie_sdk.types import Item
    from billkul import match, sie
    c = sie.client()
    t0 = time.perf_counter()
    if step == "extract":
        c.chat_completions(model, [{"role": "user", "content": "Reply with the word ok."}], max_tokens=4, temperature=0.0,
                           provision_timeout_s=sie.WAIT_S)
    elif step == "rerank":
        c.score(model, Item(text="rice"), [Item(text="basmati rice 1kg")], instruction=match.INSTRUCTION, provision_timeout_s=sie.WAIT_S)
    else:
        c.extract(model, Item(id="warm.png", images=[_tiny_png()]), provision_timeout_s=sie.WAIT_S)
    seconds = round(time.perf_counter() - t0, 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    f = out_dir / "warm.json"
    entries = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    entries = [e for e in entries if not (e["step"] == step and e["model"] == model)]
    entries.append({"step": step, "model": model, "seconds": seconds, "when": time.strftime("%Y-%m-%dT%H:%M:%S")})
    f.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"warm {step} {model}: {seconds} s")
    return seconds


# ---------- report ----------
def load_runs(out_dir: Path) -> tuple[list[dict], dict[str, float]]:
    runs = []
    for f in sorted(out_dir.glob("*.json")):
        if f.name == "warm.json":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if "summary" in d and "set" in d:
            runs.append(d)
    f = out_dir / "warm.json"
    cold = {e["model"]: e["seconds"] for e in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}
    return runs, cold


def _latest(runs: list[dict], **want) -> dict | None:
    hit = [r for r in runs if all(r.get(k) == v for k, v in want.items())]
    return max(hit, key=lambda r: r.get("started", "")) if hit else None


def baseline(runs: list[dict], set_letter: str, all_sets_dir: Path) -> tuple[dict | None, str]:
    """Today's models on one set: this harness's run if there is one, else the committed all_sets run."""
    r = _latest(runs, set=set_letter, step="none", fresh=False)
    if r:
        return r["summary"], "bakeoff run"
    f = all_sets_dir / f"{set_letter}.json"
    if f.exists():
        return summarize(json.loads(f.read_text(encoding="utf-8"))["rows"]), "committed run (eval/all_sets), no credits"
    return None, ""


def _rs(x) -> str:
    return "—" if x is None else f"Rs {float(x):,.2f}"


def _of(s: dict, key: str) -> str:
    return f"{s[key + '_ok']}/{s[key + '_n']}" if s.get(key + "_n") is not None else "—"


def _row(model: str, set_letter: str, s: dict | None, cold: dict, note: str = "") -> str:
    if s is None:
        return f"| {model} | {set_letter} | not run | | | | | | | | | |"
    cr = "—" if s.get("credits_per_deal") is None else f"{s['credits_per_deal']:,.1f}"
    cs = cold.get(model)
    return (f"| {model}{note} | {set_letter} | {s['n']} | {s['right']} | {s['asked']} | {s['wrong']} | {_rs(s['overpaid'])} | "
            f"{_of(s, 'bill_lines')} | {_of(s, 'deal_fields')} | {_of(s, 'challan')} | {cr} | {'—' if cs is None else cs} |")


def _combine(sums: list[dict]) -> dict:
    cr = [s["credits_per_deal"] * s["n"] for s in sums if s.get("credits_per_deal") is not None]
    n = sum(s["n"] for s in sums)
    return {"n": n, "right": sum(s["right"] for s in sums), "overpaid": round(sum(s["overpaid"] for s in sums), 2),
            "credits": round(sum(cr) / n, 2) if n and len(cr) == len(sums) else None}


def _swap_run(runs: list[dict], set_letter: str, step: str, model: str) -> dict | None:
    """The swap's run on one set: its fresh run if there is one, otherwise its normal run."""
    return (_latest(runs, set=set_letter, step=step, model=model, fresh=True)
            or _latest(runs, set=set_letter, step=step, model=model, fresh=False))


def judge(swap: dict[str, dict], base: dict[str, dict | None], sets: str,
          fresh_base: dict[str, dict | None] | None = None) -> tuple[str, str]:
    """The rule on the selection sets combined: right >= today's, overpaid <= today's (today's cached run, the frozen
    decisions), and credits per deal lower than today's models run fresh. Rule 3 is judged only on the sets where today's
    models have a fresh run with credits; the other sets are named as not comparable."""
    fresh_base = fresh_base or {}
    missing = [s for s in sets if s not in swap]
    if missing:
        return "not judged", f"no run yet on set {', '.join(missing)}"
    nobase = [s for s in sets if base.get(s) is None]
    if nobase:
        return "not judged", f"no run of today's models on set {', '.join(nobase)}"
    a, b = _combine([swap[s] for s in sets]), _combine([base[s] for s in sets])
    ok1, ok2 = a["right"] >= b["right"], a["overpaid"] <= b["overpaid"]
    usable = [s for s in sets if (fresh_base.get(s) or {}).get("credits_per_deal") is not None
              and swap[s].get("credits_per_deal") is not None]
    skipped = [s for s in sets if s not in usable]
    if usable:
        ca, cb = _combine([swap[s] for s in usable]), _combine([fresh_base[s] for s in usable])
        ok3 = ca["credits"] < cb["credits"]
        cr = f"{ca['credits']:,.1f} against {cb['credits']:,.1f} fresh on set {', '.join(usable)} ({'ok' if ok3 else 'fails'})"
    else:
        ok3 = False
        cr = "not comparable on any selection set: no fresh run of today's models with credits (cannot be compared)"
    if usable and skipped:
        cr += f"; not comparable on set {', '.join(skipped)} (no fresh run of today's models or no credits)"
    why = (f"right {a['right']}/{a['n']} against {b['right']}/{b['n']} ({'ok' if ok1 else 'fails'}); "
           f"overpaid {_rs(a['overpaid'])} against {_rs(b['overpaid'])} ({'ok' if ok2 else 'fails'}); "
           f"credits per deal {cr}")
    return ("candidate" if ok1 and ok2 and ok3 else "not a candidate"), why


def build_report(out_dir: Path = OUT, all_sets_dir: Path = ALL_SETS) -> str:
    runs, cold = load_runs(out_dir)
    now = today()
    md = ["# Model bake-off", "",
          "Rule: `eval/BAKEOFF_RULE.md` (written before any run). Every swap changes one model; the rest is the code at `bd69230`. "
          "Today's model comes first in each table. Credits per deal count cached calls at their original cost. "
          "Cold start is the seconds of the first small call to the model (`warm`).", ""]
    for step in STEPS:
        sel = SELECTION[step]
        models = sorted({r["model"] for r in runs if r["step"] == step})
        md += [f"## {step}", "", f"Today: `{now[step]}`. Selection sets: {', '.join(sel)}. Set C confirms only.", "",
               "| model | set | deals | right | asked | wrong | Rs overpaid | bill lines right | deal fields right | challan right | credits per deal | cold start (s) |",
               "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        sets_here = [s for s in SETS if s in (sel + "C")]
        base: dict[str, dict | None] = {}
        fbase: dict[str, dict | None] = {}
        from_file = []
        for s in sets_here:
            base[s], src = baseline(runs, s, all_sets_dir)
            if src.startswith("committed"):
                from_file.append(s)
            md.append(_row(now[step], s, base[s], cold, " (today)"))
            fb = _latest(runs, set=s, step="none", fresh=True)
            fbase[s] = fb["summary"] if fb else None
            if fb:
                md.append(_row(now[step], s, fb["summary"], cold, " (today) (fresh)"))
        for m in models:
            for s in sets_here:
                normal = _latest(runs, set=s, step=step, model=m, fresh=False)
                fr = _latest(runs, set=s, step=step, model=m, fresh=True)
                if not normal and not fr:
                    md.append(_row(m, s, None, cold))
                if normal:
                    md.append(_row(m, s, normal["summary"], cold))
                if fr:
                    md.append(_row(m, s, fr["summary"], cold, " (fresh)"))
        for m in models:
            if any(r.get("adapter") for r in runs if r["step"] == step and r["model"] == m):
                md += ["", f"Adapter for `{m}`: {ADAPTER_NOTE}."]
        if from_file:
            md += ["", f"Today's model on set {', '.join(from_file)}: read from the committed run in `eval/all_sets/` (no credits or times were recorded there)."]
        for m in models:
            swap = {s: r["summary"] for s in sel if (r := _swap_run(runs, s, step, m))}
            verdict, why = judge(swap, base, sel, fbase)
            md += ["", f"- `{m}`: **{verdict}**. {why}."]
            c = _swap_run(runs, "C", step, m)
            if c and base.get("C"):
                a, b = c["summary"], base["C"]
                md.append(f"  - Set C, confirmation (does not select): right {a['right']}/{a['n']} against {b['right']}/{b['n']}; "
                          f"overpaid {_rs(a['overpaid'])} against {_rs(b['overpaid'])}.")
            else:
                md.append("  - Set C, confirmation (does not select): not run.")
        md.append("")
    md += ["## Run-to-run variation", ""]
    fresh = _latest(runs, set="B", step="none", fresh=True)
    b, _ = baseline(runs, "B", all_sets_dir)
    if fresh and b:
        f = fresh["summary"]
        md.append("Today's models on set B, cache off, against the cached baseline: "
                  f"right {f['right']} against {b['right']}; asked {f['asked']} against {b['asked']}; wrong {f['wrong']} against {b['wrong']}; "
                  f"error {f['error']} against {b['error']}; overpaid {_rs(f['overpaid'])} against {_rs(b['overpaid'])}; "
                  f"credits per deal {'—' if f.get('credits_per_deal') is None else f['credits_per_deal']} against "
                  f"{'—' if b.get('credits_per_deal') is None else b['credits_per_deal']}.")
    else:
        md.append("Not run yet (`run --set B --swap none --fresh`).")
    md += ["", "Which runs each rule used:",
           "- The written rule did not say whether credits come from fresh or cached runs. Cached credits for today's models "
           "come from older runs and were found not comparable with fresh runs, so rule 3 compares fresh against fresh.",
           "- Rule 3 (credits per deal): today's fresh run (`<set>__none__none__fresh.json`) on each selection set where it exists, "
           "against the swap's own fresh run when it exists, otherwise its normal run. A selection set with no fresh run of "
           "today's models is reported as not comparable for rule 3, and the rule is judged on the sets that have one.",
           "- Rules 1 and 2 (right, overpaid): the swap's fresh run when it exists, otherwise its normal run, against today's "
           "cached run (the frozen decisions).",
           "- Fresh runs are their own table rows, labelled \"(fresh)\".",
           "- The OCR swap's first verdict (\"candidate\") compared its credits with cached figures for today's models and was wrong."]
    return "\n".join(md) + "\n"


def report(out_dir: Path = OUT, md_path: Path = REPORT, all_sets_dir: Path = ALL_SETS) -> Path:
    md_path.write_text(build_report(out_dir, all_sets_dir), encoding="utf-8")
    print("wrote", md_path)
    return md_path


# ---------- command line ----------
def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run one set with one swap")
    r.add_argument("--set", required=True, choices=list(SETS))
    r.add_argument("--swap", required=True, help="STEP=MODEL (step: extract, rerank, ocr) or none")
    r.add_argument("--fresh", action="store_true", help="cache off for this run")
    w = sub.add_parser("warm", help="one tiny call to a model; saves its seconds")
    w.add_argument("--swap", required=True, help="STEP=MODEL")
    sub.add_parser("report", help="write eval/BAKEOFF.md from eval/bakeoff/*.json")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "run":
            run_one(a.set, a.swap, a.fresh)
        elif a.cmd == "warm":
            warm(a.swap)
        else:
            report()
    except ValueError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
