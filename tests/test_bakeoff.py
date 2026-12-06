"""Offline tests for eval/bakeoff.py: swaps, restores, credit capture, summary arithmetic and the report.

No test calls SIE: billkul.sie.client is replaced by a function that raises.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import all_sets  # noqa: E402
import bakeoff  # noqa: E402
from billkul import extract, match, readers, sie  # noqa: E402


def _no_network(*a, **k):
    raise AssertionError("a test tried to call SIE")


def _summary(n, right, asked=0, wrong=0, overpaid=0.0, credits=None):
    return {"n": n, "right": right, "asked": asked, "wrong": wrong, "error": 0, "overpaid": overpaid, "overheld": 0.0,
            "paid_should_ask": 0, "credits_per_deal": credits, "fresh_calls": 0}


def _write_run(folder: Path, set_letter, step, model, summary, fresh=False, started="2026-12-06T10:00:00"):
    d = {"set": set_letter, "step": step, "model": model, "fresh": fresh, "started": started, "seconds": 1.0,
         "rows": [], "summary": summary}
    (folder / bakeoff.out_name(set_letter, None if step == "none" else step, None if model == "none" else model, fresh)).write_text(
        json.dumps(d), encoding="utf-8")


class BakeoffBase(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(sie, "client", _no_network)
        p.start()
        self.addCleanup(p.stop)


class SwapTests(BakeoffBase):
    def test_parse_swap(self):
        self.assertEqual(bakeoff.parse_swap("none"), (None, None))
        self.assertEqual(bakeoff.parse_swap("extract=Qwen/Qwen3.5-4B"), ("extract", "Qwen/Qwen3.5-4B"))
        for bad in ("extract", "extract=", "speech=x", "=x"):
            with self.assertRaises(ValueError):
                bakeoff.parse_swap(bad)

    def test_file_names(self):
        self.assertEqual(bakeoff.out_name("A", "extract", "Qwen/Qwen3.5-4B", False), "A__extract__Qwen_Qwen3.5-4B.json")
        self.assertEqual(bakeoff.out_name("B", None, None, True), "B__none__none__fresh.json")

    def _seen_during_run(self, set_letter, step, model, fresh=False):
        seen = {}

        def fake(*a, **k):
            seen.update(llm=extract.LLM, rerank=match.RERANK, ocr=readers.MODELS["ocr"],
                        cache=os.environ.get("BILLKUL_CACHE"), traced_is_original=all_sets.traced is original_traced)
            return []
        original_traced = all_sets.traced
        with mock.patch.object(all_sets, "run_text", fake), mock.patch.object(all_sets, "run_voice", fake):
            bakeoff.execute(set_letter, step, model, fresh)
        return seen

    def test_each_step_patches_its_own_constant(self):
        was = (extract.LLM, match.RERANK, readers.MODELS["ocr"])
        for step, idx in (("extract", 0), ("rerank", 1), ("ocr", 2)):
            seen = self._seen_during_run("A", step, "x/swapped")
            got = (seen["llm"], seen["rerank"], seen["ocr"])
            want = list(was)
            want[idx] = "x/swapped"
            self.assertEqual(got, tuple(want), step)
            self.assertFalse(seen["traced_is_original"])
        self.assertEqual((extract.LLM, match.RERANK, readers.MODELS["ocr"]), was)

    def test_none_patches_no_model(self):
        seen = self._seen_during_run("B", None, None)
        self.assertEqual((seen["llm"], seen["rerank"], seen["ocr"]), (extract.LLM, match.RERANK, readers.MODELS["ocr"]))

    def test_fresh_turns_cache_off_and_restores_it(self):
        before = os.environ.get("BILLKUL_CACHE")
        self.assertEqual(self._seen_during_run("A", None, None, fresh=True)["cache"], "off")
        self.assertEqual(os.environ.get("BILLKUL_CACHE"), before)
        self.assertEqual(self._seen_during_run("A", None, None, fresh=False)["cache"], before)

    def test_everything_restored_when_the_run_raises(self):
        def boom(*a, **k):
            raise RuntimeError("model fell over")
        before = (extract.LLM, match.RERANK, readers.MODELS["ocr"], all_sets.traced, all_sets.SET, readers.read_any,
                  readers.read_voice, os.environ.get("BILLKUL_CACHE"), os.environ.get("VOICE_SET"))
        for set_letter, step in (("A", "extract"), ("A", "rerank"), ("A", "ocr"), ("D", "extract")):
            with mock.patch.object(all_sets, "run_text", boom), mock.patch.object(all_sets, "run_voice", boom):
                with self.assertRaises(RuntimeError):
                    bakeoff.execute(set_letter, step, "x/swapped", True)
            after = (extract.LLM, match.RERANK, readers.MODELS["ocr"], all_sets.traced, all_sets.SET, readers.read_any,
                     readers.read_voice, os.environ.get("BILLKUL_CACHE"), os.environ.get("VOICE_SET"))
            self.assertEqual(before, after, (set_letter, step))

    def test_voice_sets_refuse_rerank_and_ocr(self):
        ran = []
        with mock.patch.object(all_sets, "run_voice", lambda: ran.append(1) or []):
            for s in "DEF":
                for step in ("rerank", "ocr"):
                    with self.assertRaises(ValueError) as cm:
                        bakeoff.execute(s, step, "x/m", False)
                    self.assertIn("voice set", str(cm.exception))
            self.assertEqual(ran, [])
            for s in "DEF":
                bakeoff.execute(s, "extract", "x/m", False)
                bakeoff.execute(s, None, None, False)
            self.assertEqual(len(ran), 6)

    def test_voice_run_binds_its_set(self):
        seen = {}

        def fake():
            seen.update(set=all_sets.SET, env=os.environ.get("VOICE_SET"))
            return []
        with mock.patch.object(all_sets, "run_voice", fake):
            bakeoff.execute("F", "extract", "x/m", False)
        self.assertEqual(seen, {"set": "F", "env": "F"})

    def test_text_set_gets_its_folder(self):
        got = []
        with mock.patch.object(all_sets, "run_text", lambda d: got.append(d) or []):
            for s in "ABC":
                bakeoff.execute(s, None, None, False)
        self.assertEqual(got, [all_sets.TEXT_SETS[s] for s in "ABC"])


class CreditTests(BakeoffBase):
    def _fake_text(self, ids, with_error=()):
        def fake(setdir):
            def one(i):
                def work():
                    readers.read_any(Path("deals") / i / "agreement.txt")
                    tr = sie.current_trace.get()
                    n = int(i[1:])
                    time.sleep(0.002 * (n % 4))
                    tr["calls"] += [
                        {"step": "chat", "op": "chat", "model": "m/big", "start_ms": 0, "ms": 100 + n, "credits": 10.0 * n + 1, "cached": False},
                        {"step": "score", "op": "score", "model": "m/rank", "start_ms": 1, "ms": None, "credits": 2.0, "cached": True},
                        {"step": "ocr", "op": "ocr", "model": "m/ocr", "start_ms": 2, "ms": 50, "credits": 3.0, "cached": False}]
                    if i in with_error:
                        raise ValueError("bad deal")
                    return n
                row = {"id": i, "kind": "text"}
                try:
                    value, fresh = all_sets.traced(work)
                    row.update(outcome="right", fresh_calls=fresh, value=value)
                except ValueError:
                    row.update(outcome="error")
                return row
            with ThreadPoolExecutor(max_workers=4) as pool:
                return list(pool.map(one, ids))
        return fake

    def test_credits_land_on_the_right_rows_with_threads(self):
        ids = [f"D{n:02d}" for n in range(1, 25)]
        with mock.patch.object(readers, "read_any", lambda path, *a, **k: {}), \
                mock.patch.object(all_sets, "run_text", self._fake_text(ids, with_error=("D05",))):
            rows = bakeoff.execute("A", None, None, False)
        self.assertEqual([r["id"] for r in rows], ids)
        for r in rows:
            n = int(r["id"][1:])
            self.assertEqual(r["credits"], round(10.0 * n + 1 + 2.0 + 3.0, 1), r["id"])
            self.assertEqual(r["credits_by_model"], {"m/big": 10.0 * n + 1, "m/rank": 2.0, "m/ocr": 3.0}, r["id"])
            self.assertEqual(r["fresh_ms_by_model"], {"m/big": 100 + n, "m/ocr": 50}, r["id"])
        ok = [r for r in rows if r["outcome"] == "right"]
        self.assertTrue(all(r["fresh_calls"] == 2 and r["value"] == int(r["id"][1:]) for r in ok))

    def test_failed_deal_keeps_its_credits(self):
        ids = ["D04", "D05"]
        with mock.patch.object(readers, "read_any", lambda path, *a, **k: {}), \
                mock.patch.object(all_sets, "run_text", self._fake_text(ids, with_error=("D05",))):
            rows = bakeoff.execute("A", None, None, False)
        bad = rows[1]
        self.assertEqual(bad["outcome"], "error")
        self.assertEqual(bad["credits"], 56.0)

    def test_voice_rows_are_matched_by_recording(self):
        def fake():
            def one(n):
                def work():
                    readers.read_voice(Path("audio") / f"{n:02d}.m4a")
                    sie.current_trace.get()["calls"].append(
                        {"step": "asr", "op": "asr", "model": "m/asr", "start_ms": 0, "ms": 10 * n, "credits": float(n), "cached": False})
                value, fresh = all_sets.traced(work)
                return {"id": f"N{n:02d}", "recording": f"{n:02d}.m4a", "kind": "voice", "outcome": "right", "fresh_calls": fresh}
            with ThreadPoolExecutor(max_workers=3) as pool:
                return list(pool.map(one, range(1, 10)))
        with mock.patch.object(readers, "read_voice", lambda path, *a, **k: {}), mock.patch.object(all_sets, "run_voice", fake):
            rows = bakeoff.execute("E", "extract", "x/m", False)
        for r in rows:
            n = int(r["recording"][:2])
            self.assertEqual((r["credits"], r["fresh_ms_by_model"], r["fresh_calls"]), (float(n), {"m/asr": 10 * n}, 1))

    def test_traced_returns_value_and_fresh_count_and_clears_the_trace(self):
        meter = bakeoff.Meter()
        traced = meter.wrapper()

        def work():
            sie.current_trace.get()["calls"] += [
                {"step": "a", "op": "a", "model": "m", "start_ms": 0, "ms": 5, "credits": 1.0, "cached": False},
                {"step": "b", "op": "b", "model": "m", "start_ms": 1, "ms": None, "credits": 1.0, "cached": True}]
            return "v"
        self.assertEqual(traced(work), ("v", 1))
        self.assertIsNone(sie.current_trace.get())

    def test_run_one_writes_the_file(self):
        rows = [{"id": "X1", "kind": "text", "outcome": "right"}]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bakeoff, "execute", lambda *a: rows):
            path = bakeoff.run_one("A", "rerank=x/y", True, Path(tmp))
            self.assertEqual(path.name, "A__rerank__x_y__fresh.json")
            d = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((d["set"], d["step"], d["model"], d["fresh"]), ("A", "rerank", "x/y", True))
        self.assertEqual(d["summary"]["right"], 1)
        self.assertIn("started", d)
        self.assertIn("seconds", d)

    def test_run_one_refuses_before_running(self):
        with mock.patch.object(bakeoff, "execute", side_effect=AssertionError("must not run")):
            with self.assertRaises(ValueError):
                bakeoff.run_one("E", "ocr=x/y", False, Path(tempfile.gettempdir()))


class SummaryTests(unittest.TestCase):
    def test_counts_and_sums(self):
        rows = [
            {"kind": "text", "outcome": "right", "overpaid": 0.0, "overheld": 0.0, "credits": 10.0, "fresh_calls": 2,
             "bill": [{"ok": True}, {"ok": True}], "deal": [{"ok": True}], "challan": [{"ok": False}]},
            {"kind": "text", "outcome": "wrong", "overpaid": 120.5, "overheld": 0.0, "credits": 20.0, "fresh_calls": 3,
             "bill": [{"ok": False}], "deal": [{"ok": False}, {"ok": True}], "challan": []},
            {"kind": "text", "outcome": "asked", "overheld": 40.0, "credits": 30.0, "fresh_calls": 0, "bill": [], "deal": [], "challan": []},
            {"kind": "text", "outcome": "wrong", "paid_should_ask": True, "credits": None, "bill": [], "deal": [], "challan": []},
            {"kind": "text", "outcome": "error", "credits": 0.0},
        ]
        s = bakeoff.summarize(rows)
        self.assertEqual((s["n"], s["right"], s["asked"], s["wrong"], s["error"]), (5, 1, 1, 2, 1))
        self.assertEqual((s["overpaid"], s["overheld"], s["paid_should_ask"], s["fresh_calls"]), (120.5, 40.0, 1, 5))
        self.assertEqual((s["bill_lines_ok"], s["bill_lines_n"]), (2, 3))
        self.assertEqual((s["deal_fields_ok"], s["deal_fields_n"]), (2, 3))
        self.assertEqual((s["challan_ok"], s["challan_n"]), (0, 1))
        self.assertEqual(s["credits_per_deal"], 15.0)

    def test_voice_rows_have_no_text_fields(self):
        s = bakeoff.summarize([{"kind": "voice", "outcome": "asked", "credits": 4.0}])
        self.assertNotIn("bill_lines_ok", s)
        self.assertEqual(s["credits_per_deal"], 4.0)

    def test_no_credits_gives_none(self):
        self.assertIsNone(bakeoff.summarize([{"kind": "text", "outcome": "right"}])["credits_per_deal"])


class ReportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "bakeoff"
        self.out.mkdir()
        self.fallback = Path(self._tmp.name) / "all_sets"
        self.fallback.mkdir()
        self.now = bakeoff.today()

    def _baseline(self, credits_a=100.0, credits_b=100.0, fresh=True):
        _write_run(self.out, "A", "none", "none", _summary(26, 20, 5, 1, 50.0, credits_a))
        _write_run(self.out, "B", "none", "none", _summary(16, 12, 3, 1, 10.0, credits_b))
        _write_run(self.out, "C", "none", "none", _summary(16, 14, 2, 0, 0.0, 100.0))
        if fresh:   # today's models run with the cache off, the figures rule 3 compares with
            _write_run(self.out, "A", "none", "none", _summary(26, 20, 5, 1, 50.0, credits_a), fresh=True)
            _write_run(self.out, "B", "none", "none", _summary(16, 12, 3, 1, 10.0, credits_b), fresh=True)

    def _swap(self, step, model, a, b, c=None):
        _write_run(self.out, "A", step, model, a)
        _write_run(self.out, "B", step, model, b)
        if c:
            _write_run(self.out, "C", step, model, c)

    def test_candidate_when_all_three_hold(self):
        self._baseline()
        self._swap("rerank", "x/small", _summary(26, 20, 6, 0, 50.0, 40.0), _summary(16, 12, 4, 0, 10.0, 40.0), _summary(16, 15, 1, 0, 0.0, 40.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/small`: **candidate**.", md)
        self.assertNotIn("**not a candidate**", md.split("## ocr")[0].split("## rerank")[1])

    def test_each_failed_condition_blocks(self):
        self._baseline()
        cases = {
            "x/fewer": (_summary(26, 19, 7, 0, 50.0, 40.0), _summary(16, 12, 4, 0, 10.0, 40.0)),     # right lower
            "x/loses": (_summary(26, 20, 6, 0, 50.0, 40.0), _summary(16, 12, 4, 0, 10.01, 40.0)),   # overpaid higher
            "x/dear": (_summary(26, 20, 6, 0, 50.0, 100.0), _summary(16, 12, 4, 0, 10.0, 100.0)),   # credits equal, not lower
        }
        for model, (a, b) in cases.items():
            self._swap("rerank", model, a, b)
        md = bakeoff.build_report(self.out, self.fallback)
        for model in cases:
            self.assertIn(f"- `{model}`: **not a candidate**.", md, model)
        self.assertNotIn(": **candidate**", md)
        self.assertIn("right 31/42 against 32/42 (fails)", md)

    def test_ties_on_right_and_overpaid_pass(self):
        self._baseline()
        self._swap("ocr", "x/ocr", _summary(26, 20, 5, 1, 50.0, 99.9), _summary(16, 12, 3, 1, 10.0, 99.9))
        self.assertIn("- `x/ocr`: **candidate**.", bakeoff.build_report(self.out, self.fallback))

    def test_selection_sets_are_combined(self):
        self._baseline()
        # worse on A, better on B, equal in total: right 19 + 13 = 32 = 20 + 12
        self._swap("rerank", "x/mix", _summary(26, 19, 6, 1, 50.0, 40.0), _summary(16, 13, 3, 0, 10.0, 40.0))
        self.assertIn("- `x/mix`: **candidate**.", bakeoff.build_report(self.out, self.fallback))

    def test_set_c_is_confirmation_only(self):
        self._baseline()
        # fails the rule on A and B, but is perfect on C: still not a candidate
        self._swap("rerank", "x/c", _summary(26, 10, 10, 6, 500.0, 40.0), _summary(16, 5, 5, 6, 90.0, 40.0), _summary(16, 16, 0, 0, 0.0, 10.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/c`: **not a candidate**.", md)
        self.assertIn("Set C, confirmation (does not select): right 16/16 against 14/16", md)

    def test_swap_without_all_selection_sets_is_not_judged(self):
        self._baseline()
        _write_run(self.out, "A", "rerank", "x/half", _summary(26, 26, 0, 0, 0.0, 1.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/half`: **not judged**. no run yet on set B", md)
        self.assertIn("Set C, confirmation (does not select): not run.", md)

    def test_extract_needs_the_voice_sets_too(self):
        self._baseline()
        for s in "DEF":
            _write_run(self.out, s, "none", "none", _summary(10, 5, 4, 1, 20.0, 100.0))
        self._swap("extract", "x/4b", _summary(26, 20, 6, 0, 50.0, 10.0), _summary(16, 12, 4, 0, 10.0, 10.0))
        self.assertIn("**not judged**. no run yet on set D, E, F", bakeoff.build_report(self.out, self.fallback))
        for s in "DEF":
            _write_run(self.out, s, "extract", "x/4b", _summary(10, 5, 5, 0, 20.0, 10.0))
        self.assertIn("- `x/4b`: **candidate**.", bakeoff.build_report(self.out, self.fallback))

    def test_table_rows_and_columns(self):
        self._baseline()
        s = _summary(26, 21, 4, 1, 12.5, 33.3)
        s.update(bill_lines_ok=50, bill_lines_n=52, deal_fields_ok=40, deal_fields_n=41, challan_ok=30, challan_n=31)
        _write_run(self.out, "A", "rerank", "x/t", s)
        (self.out / "warm.json").write_text(json.dumps([{"step": "rerank", "model": "x/t", "seconds": 47.5, "when": "t"}]), encoding="utf-8")
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("| model | set | deals | right | asked | wrong | Rs overpaid | bill lines right | deal fields right | challan right | credits per deal | cold start (s) |", md)
        self.assertIn("| x/t | A | 26 | 21 | 4 | 1 | Rs 12.50 | 50/52 | 40/41 | 30/31 | 33.3 | 47.5 |", md)
        self.assertIn("| x/t | B | not run |", md)
        sec = md.split("## rerank")[1].split("## ocr")[0]
        self.assertLess(sec.index(f"| {self.now['rerank']} (today) | A |"), sec.index("| x/t | A |"))
        self.assertIn(f"## extract\n\nToday: `{self.now['extract']}`", md)

    def test_fallback_to_committed_all_sets_run(self):
        rows = [{"id": "a", "kind": "text", "outcome": "right", "bill": [{"ok": True}], "deal": [], "challan": []},
                {"id": "b", "kind": "text", "outcome": "wrong", "overpaid": 7.0, "bill": [{"ok": False}], "deal": [], "challan": []}]
        for s in "ABC":
            (self.fallback / f"{s}.json").write_text(json.dumps({"set": s, "rows": rows}), encoding="utf-8")
        self._swap("rerank", "x/new", _summary(26, 26, 0, 0, 0.0, 5.0), _summary(16, 16, 0, 0, 0.0, 5.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn(f"| {self.now['rerank']} (today) | A | 2 | 1 | 0 | 1 | Rs 7.00 | 1/2 | 0/0 | 0/0 | — | — |", md)
        self.assertIn("read from the committed run in `eval/all_sets/`", md)
        # no credits for today's models, so rule 3 cannot be shown to hold
        self.assertIn("- `x/new`: **not a candidate**.", md)
        self.assertIn("cannot be compared", md)

    def test_bakeoff_run_wins_over_the_fallback(self):
        self._baseline()
        (self.fallback / "A.json").write_text(json.dumps({"set": "A", "rows": []}), encoding="utf-8")
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn(f"| {self.now['ocr']} (today) | A | 26 | 20 |", md)
        self.assertNotIn("committed run", md)

    def test_run_to_run_variation(self):
        self._baseline()
        _write_run(self.out, "B", "none", "none", _summary(16, 11, 4, 1, 25.0, 90.0), fresh=True, started="2026-12-06T12:00:00")
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("## Run-to-run variation", md)
        self.assertIn("right 11 against 12", md)
        self.assertIn("overpaid Rs 25.00 against Rs 10.00", md)
        self.assertIn("credits per deal 90.0 against 100.0", md)
        # the cache-off run is not a table row
        self.assertNotIn("| none |", md)

    def test_no_fresh_run_says_so(self):
        self._baseline(fresh=False)
        self.assertIn("Not run yet", bakeoff.build_report(self.out, self.fallback))

    # ----- rule 3 compares fresh against fresh -----
    def _cached_dear(self):
        """Today's models: 100 credits per deal from cache, 60 fresh. A swap at 80 beats the cached figure only."""
        _write_run(self.out, "A", "none", "none", _summary(26, 20, 5, 1, 50.0, 100.0))
        _write_run(self.out, "B", "none", "none", _summary(16, 12, 3, 1, 10.0, 100.0))
        _write_run(self.out, "A", "none", "none", _summary(26, 20, 5, 1, 50.0, 60.0), fresh=True)
        _write_run(self.out, "B", "none", "none", _summary(16, 12, 3, 1, 10.0, 60.0), fresh=True)

    def test_credits_are_compared_with_the_fresh_baseline_not_the_cached_one(self):
        self._cached_dear()
        self._swap("ocr", "x/o", _summary(26, 20, 5, 1, 50.0, 80.0), _summary(16, 12, 3, 1, 10.0, 80.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/o`: **not a candidate**.", md)
        self.assertIn("credits per deal 80.0 against 60.0 fresh on set A, B (fails)", md)

    def test_swap_below_the_fresh_baseline_is_a_candidate(self):
        self._cached_dear()
        self._swap("ocr", "x/o", _summary(26, 20, 5, 1, 50.0, 50.0), _summary(16, 12, 3, 1, 10.0, 50.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/o`: **candidate**.", md)
        self.assertIn("credits per deal 50.0 against 60.0 fresh on set A, B (ok)", md)

    def test_a_fresh_swap_run_is_used_when_it_exists(self):
        self._cached_dear()
        # the normal run looks cheap (cached calls), the fresh run is dear and also loses a deal
        self._swap("ocr", "x/o", _summary(26, 20, 5, 1, 50.0, 30.0), _summary(16, 12, 3, 1, 10.0, 30.0))
        _write_run(self.out, "A", "ocr", "x/o", _summary(26, 19, 6, 1, 50.0, 90.0), fresh=True)
        _write_run(self.out, "B", "ocr", "x/o", _summary(16, 12, 3, 1, 10.0, 90.0), fresh=True)
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/o`: **not a candidate**.", md)
        self.assertIn("right 31/42 against 32/42 (fails)", md)          # rule 1 uses the fresh swap run too
        self.assertIn("credits per deal 90.0 against 60.0 fresh", md)

    def test_normal_swap_run_is_used_when_there_is_no_fresh_one(self):
        self._cached_dear()
        self._swap("rerank", "x/r", _summary(26, 20, 5, 1, 50.0, 40.0), _summary(16, 12, 3, 1, 10.0, 40.0))
        self.assertIn("- `x/r`: **candidate**.", bakeoff.build_report(self.out, self.fallback))

    def test_fresh_runs_are_their_own_labelled_rows(self):
        self._cached_dear()
        self._swap("ocr", "x/o", _summary(26, 20, 5, 1, 50.0, 80.0), _summary(16, 12, 3, 1, 10.0, 80.0))
        _write_run(self.out, "A", "ocr", "x/o", _summary(26, 18, 7, 1, 50.0, 70.0), fresh=True)
        sec = bakeoff.build_report(self.out, self.fallback).split("## ocr")[1].split("## Run-to-run")[0]
        self.assertIn(f"| {self.now['ocr']} (today) | A | 26 | 20 | 5 | 1 | Rs 50.00 | — | — | — | 100.0 |", sec)
        self.assertIn(f"| {self.now['ocr']} (today) (fresh) | A | 26 | 20 | 5 | 1 | Rs 50.00 | — | — | — | 60.0 |", sec)
        self.assertIn("| x/o | A | 26 | 20 |", sec)
        self.assertIn("| x/o (fresh) | A | 26 | 18 | 7 | 1 | Rs 50.00 | — | — | — | 70.0 |", sec)
        self.assertNotIn("| x/o (fresh) | B |", sec)

    def test_set_without_a_fresh_baseline_is_not_comparable_and_the_rest_decides(self):
        self._cached_dear()
        (self.out / bakeoff.out_name("B", None, None, True)).unlink()   # no fresh baseline on B
        self._swap("ocr", "x/o", _summary(26, 20, 5, 1, 50.0, 50.0), _summary(16, 12, 3, 1, 10.0, 500.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/o`: **candidate**.", md)       # B's dear credits are not held against it
        self.assertIn("credits per deal 50.0 against 60.0 fresh on set A (ok); not comparable on set B", md)

    def test_no_fresh_baseline_anywhere_means_rule_3_cannot_be_compared(self):
        self._baseline(fresh=False)
        self._swap("rerank", "x/r", _summary(26, 20, 5, 1, 50.0, 1.0), _summary(16, 12, 3, 1, 10.0, 1.0))
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn("- `x/r`: **not a candidate**.", md)
        self.assertIn("not comparable on any selection set", md)

    def test_the_note_under_run_to_run_variation(self):
        self._baseline()
        md = bakeoff.build_report(self.out, self.fallback)
        note = md.split("## Run-to-run variation")[1]
        for text in ("did not say whether credits come from fresh or cached runs",
                     "not comparable with fresh runs",
                     "Rule 3", "`<set>__none__none__fresh.json`", "otherwise its normal run",
                     "reported as not comparable for rule 3",
                     "Rules 1 and 2", "today's cached run",
                     "labelled \"(fresh)\"",
                     "OCR swap's first verdict (\"candidate\")", "cached figures for today's models and was wrong"):
            self.assertIn(text, note)

    def test_report_writes_the_file(self):
        self._baseline()
        target = Path(self._tmp.name) / "BAKEOFF.md"
        bakeoff.report(self.out, target, self.fallback)
        self.assertTrue(target.read_text(encoding="utf-8").startswith("# Model bake-off"))

    def test_report_reads_a_real_run_file_end_to_end(self):
        rows = [{"id": "a", "kind": "text", "outcome": "right", "credits": 8.0, "bill": [], "deal": [], "challan": []}]
        with mock.patch.object(bakeoff, "execute", lambda *a: rows):
            bakeoff.run_one("A", "none", False, self.out)
        md = bakeoff.build_report(self.out, self.fallback)
        self.assertIn(f"| {self.now['extract']} (today) | A | 1 | 1 | 0 | 0 | Rs 0.00 | 0/0 | 0/0 | 0/0 | 8.0 | — |", md)


class PatchesTests(unittest.TestCase):
    def test_patches_restore_in_reverse_order(self):
        class O:
            x = 1
        p = bakeoff.Patches()
        p.attr(O, "x", 2)
        p.attr(O, "x", 3)
        d = {"k": "a"}
        p.item(d, "k", "b")
        p.restore()
        self.assertEqual((O.x, d["k"]), (1, "a"))


def _types_anywhere(node):
    """Every value of a "type" keyword found anywhere in a schema."""
    found = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "type":
                found.append(v)
            if k in ("properties", "patternProperties"):
                for sub in v.values():
                    found += _types_anywhere(sub)
            else:
                found += _types_anywhere(v)
    elif isinstance(node, list):
        for x in node:
            found += _types_anywhere(x)
    return found


def _is_type(value, t):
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


def valid(value, schema) -> bool:
    """A tiny validator for the JSON Schema subset Billkul's schemas use: type (string or list), anyOf, enum,
    properties, required, additionalProperties false, items."""
    if "anyOf" in schema and not any(valid(value, s) for s in schema["anyOf"]):
        return False
    t = schema.get("type")
    if t is not None and not any(_is_type(value, x) for x in (t if isinstance(t, list) else [t])):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        props = schema.get("properties", {})
        if any(r not in value for r in schema.get("required", [])):
            return False
        if schema.get("additionalProperties") is False and any(k not in props for k in value):
            return False
        if any(k in props and not valid(v, props[k]) for k, v in value.items()):
            return False
    if isinstance(value, list) and "items" in schema:
        return all(valid(v, schema["items"]) for v in value)
    return True


def _agreement_line(**over):
    line = {"item_text": "maggi", "item_text_roman": "Maggi", "qty": 40, "unit": "peti", "rate": 420.5,
            "rate_basis": "stated", "offers": [440, 420.5], "evidence": "40 peti 420"}
    line.update(over)
    return line


def _agreement(**over):
    rec = {"supplier_mention": "Gupta ji", "lines": [_agreement_line()], "credit_days": 30, "freight_by": "supplier",
           "gst": "extra", "evidence": "30 din"}
    rec.update(over)
    return rec


def _challan(**over):
    rec = {"supplier_mention": "Gupta", "date": "02/12/2026", "notes": "2 peti kam",
           "lines": [{"item_text": "maggi", "qty": 38, "unit": "peti", "evidence": "maggi 38"}]}
    rec.update(over)
    return rec


def _invoice_line(**over):
    line = {"desc": "MAGGI 12S", "hsn": "1902", "qty": 38, "unit": "BOX", "rate": 440.0, "gst_rate": 12, "amount": 16720.0}
    line.update(over)
    return line


def _invoice(**over):
    rec = {"supplier_name": "Gupta Traders", "supplier_gstin": "07ABCDE1234F1Z5", "invoice_no": "INV-9", "date": "02/12/2026",
           "credit_days": 15, "lines": [_invoice_line()], "freight": 0, "taxable": 16720.0, "tax": 2006.4, "total": 18726.4}
    rec.update(over)
    return rec


class ToAnyofTests(unittest.TestCase):
    SCHEMAS = {"agreement": extract.AGREEMENT_SCHEMA, "challan": extract.CHALLAN_SCHEMA, "invoice": extract.INVOICE_SCHEMA}
    GOOD = {
        "agreement": [_agreement(),
                      _agreement(lines=[], credit_days=None, freight_by="not_mentioned", gst="included"),
                      _agreement(lines=[_agreement_line(qty=None, unit=None, rate=None, rate_basis="same_as_last_time", offers=[])]),
                      _agreement(lines=[_agreement_line(rate_basis="to_be_told_later", rate=None, qty=2.5)], credit_days=0)],
        "challan": [_challan(),
                    _challan(supplier_mention=None, date=None, notes=None, lines=[]),
                    _challan(lines=[{"item_text": "tel", "qty": None, "unit": None, "evidence": "tel"}]),
                    _challan(notes="")],
        "invoice": [_invoice(),
                    _invoice(supplier_name=None, supplier_gstin=None, invoice_no=None, date=None, credit_days=None, freight=None,
                             taxable=None, tax=None, total=None, lines=[]),
                    _invoice(lines=[_invoice_line(hsn=None, qty=None, unit=None, rate=None, gst_rate=None, amount=None)]),
                    _invoice(freight=500.5, credit_days=0)],
    }
    BAD = {
        "agreement": [_agreement(credit_days="30"), _agreement(credit_days=7.5), _agreement(freight_by=None),
                      _agreement(gst="maybe"), _agreement(lines=[_agreement_line(rate_basis="bogus")]),
                      _agreement(lines=[_agreement_line(qty="40")]), _agreement(lines=[_agreement_line(offers=[None])]),
                      _agreement(lines=[_agreement_line(item_text=None)]), _agreement(extra=1),
                      {k: v for k, v in _agreement().items() if k != "gst"}],
        "challan": [_challan(notes=5), _challan(date=20261202), _challan(lines=[{"item_text": None, "qty": 1, "unit": "x", "evidence": "e"}]),
                    _challan(lines=[{"item_text": "a", "qty": "3", "unit": None, "evidence": "e"}]),
                    _challan(lines=[{"item_text": "a", "qty": 3, "unit": None}]), _challan(extra=1),
                    {k: v for k, v in _challan().items() if k != "notes"}],
        "invoice": [_invoice(credit_days=15.5), _invoice(credit_days="15"), _invoice(total="18726.4"), _invoice(freight=True),
                    _invoice(lines=[_invoice_line(desc=None)]), _invoice(lines=[_invoice_line(hsn=1902)]),
                    _invoice(extra=1), {k: v for k, v in _invoice().items() if k != "freight"}],
    }

    def test_no_type_array_is_left(self):
        for name, schema in self.SCHEMAS.items():
            self.assertTrue(any(isinstance(t, list) for t in _types_anywhere(schema)), name)   # the input does have them
            after = _types_anywhere(bakeoff.to_anyof(schema))
            self.assertTrue(after, name)
            self.assertFalse(any(isinstance(t, list) for t in after), name)

    def test_same_records_pass_and_fail(self):
        for name, schema in self.SCHEMAS.items():
            new = bakeoff.to_anyof(schema)
            for rec in self.GOOD[name]:
                self.assertTrue(valid(rec, schema), (name, "original", rec))
                self.assertTrue(valid(rec, new), (name, "converted", rec))
            for rec in self.BAD[name]:
                self.assertFalse(valid(rec, schema), (name, "original", rec))
                self.assertFalse(valid(rec, new), (name, "converted", rec))

    def test_the_input_is_not_changed(self):
        import copy
        for schema in self.SCHEMAS.values():
            before = copy.deepcopy(schema)
            new = bakeoff.to_anyof(schema)
            self.assertEqual(schema, before)
            self.assertIsNot(new, schema)

    def test_plain_type_is_unchanged(self):
        s = {"type": "object", "required": ["a"], "properties": {"a": {"type": "string", "enum": ["x", "y"]},
                                                                   "b": {"type": "array", "items": {"type": "number"}}}}
        self.assertEqual(bakeoff.to_anyof(s), s)
        self.assertIsNot(bakeoff.to_anyof(s), s)

    def test_null_branch_and_description(self):
        out = bakeoff.to_anyof({"type": ["number", "null"], "description": "d"})
        self.assertEqual(out, {"description": "d", "anyOf": [{"type": "number"}, {"type": "null"}]})

    def test_keywords_go_to_their_own_branch(self):
        s = {"type": ["string", "integer", "array", "object", "null"], "minLength": 2, "minimum": 3, "items": {"type": ["string", "null"]},
             "minItems": 1, "properties": {"p": {"type": ["boolean", "null"]}}, "required": ["p"], "additionalProperties": False}
        out = bakeoff.to_anyof(s)
        by_type = {b["type"]: b for b in out["anyOf"]}
        self.assertEqual(by_type["string"], {"type": "string", "minLength": 2})
        self.assertEqual(by_type["integer"], {"type": "integer", "minimum": 3})
        self.assertEqual(by_type["null"], {"type": "null"})
        self.assertEqual(by_type["array"], {"type": "array", "items": {"anyOf": [{"type": "string"}, {"type": "null"}]}, "minItems": 1})
        self.assertEqual(by_type["object"], {"type": "object", "required": ["p"], "additionalProperties": False,
                                             "properties": {"p": {"anyOf": [{"type": "boolean"}, {"type": "null"}]}}})
        self.assertEqual(set(out), {"anyOf"})

    def test_mixed_enum_values_go_to_their_type(self):
        s = {"type": ["string", "null", "integer"], "enum": ["a", "b", None, 3]}
        out = bakeoff.to_anyof(s)
        self.assertEqual(out, {"anyOf": [{"type": "string", "enum": ["a", "b"]}, {"type": "null", "enum": [None]},
                                         {"type": "integer", "enum": [3]}]})
        for v in ("a", "b", None, 3):
            self.assertTrue(valid(v, s) and valid(v, out), v)
        for v in ("c", 4, 3.5, True, [], {}):
            self.assertFalse(valid(v, s) or valid(v, out), v)

    def test_enum_with_no_value_of_a_type_drops_that_branch(self):
        out = bakeoff.to_anyof({"type": ["string", "null"], "enum": ["a", "b"]})
        self.assertEqual(out, {"anyOf": [{"type": "string", "enum": ["a", "b"]}]})

    def test_it_recurses_into_anyof_oneof_allof(self):
        s = {"anyOf": [{"type": ["string", "null"]}], "oneOf": [{"type": ["number", "null"]}],
             "allOf": [{"properties": {"x": {"type": ["integer", "null"]}}}]}
        out = bakeoff.to_anyof(s)
        self.assertFalse(any(isinstance(t, list) for t in _types_anywhere(out)))
        self.assertEqual(out["anyOf"], [{"anyOf": [{"type": "string"}, {"type": "null"}]}])
        self.assertEqual(out["oneOf"], [{"anyOf": [{"type": "number"}, {"type": "null"}]}])
        self.assertEqual(out["allOf"][0]["properties"]["x"], {"anyOf": [{"type": "integer"}, {"type": "null"}]})


class SchemaAdapterTests(BakeoffBase):
    def _run_and_record(self, set_letter, step, model):
        """Run with extract._llm_json replaced by a recorder; return what it saw from inside the run."""
        calls, seen = [], {}
        schema = {"type": "object", "properties": {"q": {"type": ["number", "null"]}}}

        def recorder(task, text, sch, max_tokens=900):
            calls.append((task, text, sch, max_tokens))
            return {"ok": True}

        def fake(*a, **k):
            seen["fn"] = extract._llm_json
            seen["out"] = extract._llm_json("task", "text", schema, 123)
            return []
        with mock.patch.object(extract, "_llm_json", recorder):
            with mock.patch.object(all_sets, "run_text", fake), mock.patch.object(all_sets, "run_voice", fake):
                bakeoff.execute(set_letter, step, model, False)
            seen["restored"] = extract._llm_json is recorder
        return calls, seen, schema

    def test_extract_swap_rewrites_the_schema_and_passes_the_rest_through(self):
        for s in "AD":
            calls, seen, schema = self._run_and_record(s, "extract", "x/other")
            self.assertEqual(seen["out"], {"ok": True})
            self.assertEqual(len(calls), 1)
            task, text, sent, max_tokens = calls[0]
            self.assertEqual((task, text, max_tokens), ("task", "text", 123))
            self.assertEqual(sent, bakeoff.to_anyof(schema))
            self.assertFalse(any(isinstance(t, list) for t in _types_anywhere(sent)))
            self.assertTrue(any(isinstance(t, list) for t in _types_anywhere(schema)))   # the caller's schema is untouched
            self.assertTrue(seen["restored"])

    def test_no_patch_for_other_steps_none_or_todays_model(self):
        for step, model in (("rerank", "x/r"), ("ocr", "x/o"), (None, None), ("extract", extract.LLM)):
            calls, seen, schema = self._run_and_record("A", step, model)
            self.assertIs(calls[0][2], schema, (step, model))
            self.assertTrue(seen["restored"])
            self.assertFalse(bakeoff.adapter_needed(step, model), (step, model))
        self.assertTrue(bakeoff.adapter_needed("extract", "x/other"))

    def test_restored_when_the_run_raises(self):
        original = extract._llm_json

        def boom(*a, **k):
            raise RuntimeError("model fell over")
        with mock.patch.object(all_sets, "run_text", boom):
            with self.assertRaises(RuntimeError):
                bakeoff.execute("A", "extract", "x/other", False)
        self.assertIs(extract._llm_json, original)

    def test_output_json_records_the_adapter(self):
        rows = [{"id": "X1", "kind": "text", "outcome": "right"}]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bakeoff, "execute", lambda *a: rows):
            tmp = Path(tmp)
            on = json.loads(bakeoff.run_one("A", "extract=x/other", False, tmp).read_text(encoding="utf-8"))
            self.assertEqual(on["adapter"], "schema type arrays rewritten as anyOf (same meaning)")
            for swap in ("none", "rerank=x/r", "ocr=x/o", f"extract={extract.LLM}"):
                d = json.loads(bakeoff.run_one("B", swap, False, tmp).read_text(encoding="utf-8"))
                self.assertNotIn("adapter", d, swap)

    def test_report_prints_the_note_under_the_extract_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bakeoff"
            out.mkdir()
            _write_run(out, "A", "extract", "x/other", _summary(26, 20))
            _write_run(out, "A", "extract", "x/plain", _summary(26, 20))
            f = out / bakeoff.out_name("A", "extract", "x/other", False)
            d = json.loads(f.read_text(encoding="utf-8"))
            d["adapter"] = bakeoff.ADAPTER_NOTE
            f.write_text(json.dumps(d), encoding="utf-8")
            md = bakeoff.build_report(out, Path(tmp) / "none")
        sec = md.split("## extract")[1].split("## rerank")[0]
        self.assertIn("Adapter for `x/other`: schema type arrays rewritten as anyOf (same meaning).", sec)
        self.assertNotIn("Adapter for `x/plain`", sec)
        self.assertNotIn("Adapter for", md.split("## rerank")[1])


if __name__ == "__main__":
    unittest.main()
