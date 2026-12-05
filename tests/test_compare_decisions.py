"""Self-check of scripts/compare_decisions.py on temp copies of committed files. No models, nothing written outside
the temp folder, and the gate itself is not run."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "compare_decisions.py"
SETS = ROOT / "eval" / "all_sets"


def run(before: Path, after: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(SCRIPT), str(before), str(after)], capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    return p.returncode, p.stdout


def save(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def results(status="hold_and_claim", withheld=100.0, questions=None) -> dict:
    return {"results": [{"id": "x1", "billkul": {"status": status, "withhold": withheld, "questions": questions or []}}]}


class CompareAllSetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.before, self.after = self.tmp / "before", self.tmp / "after"
        for side in (self.before, self.after):
            (side / "all_sets").mkdir(parents=True)
            for f in SETS.glob("*.json"):
                shutil.copyfile(f, side / "all_sets" / f.name)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_identical_copies_pass_and_report_the_counts(self):
        code, out = run(self.before, self.after)
        self.assertEqual(code, 0, out)
        for line in ("A: 26 rows", "B: 16 rows", "C: 16 rows", "D: 24 rows", "E: 12 rows", "F: 12 rows"):
            self.assertIn(line, out)

    def test_one_changed_sim_value_fails(self):
        f = self.after / "all_sets" / "E.json"
        d = load(f)
        d["rows"][0]["sim_one_earlier_bill"] = "wrong" if d["rows"][0]["sim_one_earlier_bill"] != "wrong" else "right"
        save(f, d)
        code, out = run(self.before, self.after)
        self.assertEqual(code, 1)
        self.assertIn("sim_one_earlier_bill", out)

    def test_a_dropped_row_fails(self):
        f = self.after / "all_sets" / "C.json"
        d = load(f)
        d["rows"].pop()
        save(f, d)
        code, out = run(self.before, self.after)
        self.assertEqual(code, 1)
        self.assertIn("only on the before side", out)
        self.assertIn("expected 16", out)

    def test_a_changed_real_decision_fails(self):
        f = self.after / "all_sets" / "A.json"
        d = load(f)
        d["rows"][0]["real"]["withheld"] = float(d["rows"][0]["real"].get("withheld") or 0) + 5
        save(f, d)
        code, _ = run(self.before, self.after)
        self.assertEqual(code, 1)

    def test_a_file_missing_on_one_side_fails(self):
        (self.after / "all_sets" / "F.json").unlink()
        code, out = run(self.before, self.after)
        self.assertEqual(code, 1)
        self.assertIn("F.json: only on the before side", out)


class CompareResultsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.before, self.after = self.tmp / "before", self.tmp / "after"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, before, after, name="eval/setB/results.json"):
        save(self.before / name, before)
        save(self.after / name, after)
        return run(self.before, self.after)

    def test_same_files_pass(self):
        code, out = self.put(results(), results())
        self.assertEqual(code, 0, out)

    def test_changed_status_fails(self):
        self.assertEqual(self.put(results(), results(status="needs_answer"))[0], 1)

    def test_changed_amount_fails(self):
        self.assertEqual(self.put(results(), results(withheld=101.0))[0], 1)

    def test_changed_question_id_fails(self):
        self.assertEqual(self.put(results(questions=["voice_rate"]), results(questions=["item"]))[0], 1)
        self.assertEqual(self.put(results(questions=[{"id": "a"}]), results(questions=[{"id": "b"}]))[0], 1)

    def test_same_name_in_two_folders_is_not_mixed_up(self):
        save(self.before / "eval/setB/results.json", results(withheld=1.0))
        save(self.after / "eval/setB/results.json", results(withheld=1.0))
        save(self.before / "eval/setC/results.json", results(withheld=2.0))
        save(self.after / "eval/setC/results.json", results(withheld=3.0))
        code, out = run(self.before, self.after)
        self.assertEqual(code, 1)
        self.assertIn("eval/setC/results.json", out)

    def test_nothing_compared_fails(self):
        (self.before).mkdir(parents=True)
        (self.after).mkdir(parents=True)
        self.assertEqual(run(self.before, self.after)[0], 1)

    def test_results_file_without_decisions_fails(self):
        self.assertEqual(self.put({"results": []}, {"results": []})[0], 1)


if __name__ == "__main__":
    unittest.main()
