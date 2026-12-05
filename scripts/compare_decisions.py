"""Compare two folders of eval output and say whether any money decision changed.

Usage: uv run python scripts/compare_decisions.py BEFORE_DIR AFTER_DIR

Every .json file under either folder is paired by its path relative to that folder (so eval/setB/results.json and
eval/setC/results.json stay apart). Two kinds of record are compared:
  decisions     every object that has "status" and "withheld" or "withhold": status, amount, question ids
  outcome rows  files shaped {"set": ..., "rows": [...]}: per row id, "outcome", every "sim_*" field and "real"
Exit code 0 when nothing differs, 1 on any difference, count mismatch, missing file or nothing compared.
Reads files only; it never calls a model.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SET_ROWS = {"A": 26, "B": 16, "C": 16, "D": 24, "E": 12, "F": 12}


def _decisions(obj, path=""):
    """Yield (json path, object) for every decision-shaped object, at any depth."""
    if isinstance(obj, dict):
        if "status" in obj and ("withheld" in obj or "withhold" in obj):
            yield path, obj
        for k, v in obj.items():
            yield from _decisions(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _decisions(v, f"{path}/{i}")


def _qids(d: dict) -> list:
    out = []
    for q in d.get("questions") or []:
        out.append(q.get("id") if isinstance(q, dict) else q)
    return out


def _amount(d: dict):
    v = d["withheld"] if "withheld" in d else d.get("withhold")
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return v


def _brief(d) -> dict:
    return {"status": d.get("status"), "amount": _amount(d), "questions": _qids(d)} if isinstance(d, dict) else d


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p for p in sorted(root.rglob("*.json")) if p.is_file()}


def compare_file(rel: str, a, b, diffs: list) -> tuple[int, int, dict]:
    """Compare one file pair. Returns (decisions compared, rows compared, {set letter: rows after})."""
    da, db = dict(_decisions(a)), dict(_decisions(b))
    for p in sorted(set(da) | set(db)):
        if p not in da or p not in db:
            diffs.append(f"{rel}: decision {p} only on the {'before' if p in da else 'after'} side")
        elif _brief(da[p]) != _brief(db[p]):
            diffs.append(f"{rel}: decision {p}: {_brief(da[p])} -> {_brief(db[p])}")
    rows, counts = 0, {}
    if isinstance(a, dict) and isinstance(b, dict) and isinstance(a.get("rows"), list) and "set" in a:
        ra = {r.get("id"): r for r in a["rows"] if isinstance(r, dict)}
        rb = {r.get("id"): r for r in b.get("rows", []) if isinstance(r, dict)}
        counts[str(a["set"]).upper()] = len(rb)
        for i in sorted(set(ra) | set(rb), key=str):
            if i not in ra or i not in rb:
                diffs.append(f"{rel}: row {i} only on the {'before' if i in ra else 'after'} side")
                continue
            rows += 1
            x, y = ra[i], rb[i]
            keys = ["outcome"] + sorted(k for k in set(x) | set(y) if str(k).startswith("sim_"))
            for k in keys:
                if x.get(k) != y.get(k):
                    diffs.append(f"{rel}: row {i} {k}: {x.get(k)!r} -> {y.get(k)!r}")
            if _brief(x.get("real")) != _brief(y.get("real")):
                diffs.append(f"{rel}: row {i} real: {_brief(x.get('real'))} -> {_brief(y.get('real'))}")
    return len(da), rows, counts


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 1
    before, after = Path(argv[0]), Path(argv[1])
    fb, fa = _files(before), _files(after)
    diffs: list[str] = []
    for rel in sorted(set(fb) | set(fa)):
        if rel not in fb or rel not in fa:
            diffs.append(f"{rel}: only on the {'before' if rel in fb else 'after'} side")
    compared, counts = 0, {}
    for rel in sorted(set(fb) & set(fa)):
        try:
            a, b = _load(fb[rel]), _load(fa[rel])
        except (OSError, ValueError) as e:
            diffs.append(f"{rel}: cannot read ({e})")
            continue
        n, rows, c = compare_file(rel, a, b, diffs)
        compared += 1
        counts.update(c if Path(rel).parent.name == "all_sets" else {})
        print(f"{rel}: {n} decisions, {rows} rows compared")
        if Path(rel).name == "results.json" and n == 0:
            diffs.append(f"{rel}: no decisions found in a results file")
    if not compared:
        diffs.append("no file was compared")
    in_sets = any(Path(r).parent.name == "all_sets" for r in fb)
    if in_sets:
        for s, want in SET_ROWS.items():
            got = counts.get(s)
            print(f"all_sets {s}: {got} rows (expected {want})")
            if got != want:
                diffs.append(f"all_sets {s}: {got} rows, expected {want}")
    for d in diffs:
        print("DIFF", d)
    print(f"{len(diffs)} differences")
    return 1 if diffs else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
