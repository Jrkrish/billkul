"""Pre-warming the slow models: offline checks with a fake client, no models, no network.

The worker warms one model at a time, skips a repeat inside the throttle window, never raises, is off until the
approval server calls enable(), and is switched off by BILLKUL_PREWARM=0 or a missing key. pipeline.run and the
WhatsApp loop queue the right models."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from billkul import extract, pipeline, reply, warm, whatsapp
from billkul.readers import MODELS


class FakeClient:
    """Records the models it was asked to wake; can sleep or raise for chosen models."""

    def __init__(self, sleep: float = 0.0, fail: tuple[str, ...] = ()):
        self.calls: list[str] = []
        self.sleep, self.fail = sleep, fail
        self.running = self.max_running = 0
        self._lock = threading.Lock()

    def call_for(self, model: str):
        def call():
            with self._lock:
                self.running += 1
                self.max_running = max(self.max_running, self.running)
                self.calls.append(model)
            try:
                if self.sleep:
                    time.sleep(self.sleep)
                if model in self.fail:
                    raise RuntimeError(f"cold start failed for {model}")
            finally:
                with self._lock:
                    self.running -= 1
        return call


class WarmBase(unittest.TestCase):
    def setUp(self):
        self._orig = (warm.CALLS, warm._clock, warm._configured, os.environ.get("BILLKUL_PREWARM"),
                      os.environ.get("BILLKUL_WARM_EVERY"))
        self.client = FakeClient()
        self.now = 1000.0
        warm.CALLS = {m: self.client.call_for(m) for m in warm.CALLS}
        warm._clock = lambda: self.now
        warm._configured = lambda: True
        os.environ.pop("BILLKUL_PREWARM", None)
        os.environ.pop("BILLKUL_WARM_EVERY", None)
        warm._last.clear()
        warm._status.clear()
        warm.enable()

    def tearDown(self):
        warm.wait(5)
        warm.disable()
        warm.CALLS, warm._clock, warm._configured, prewarm, every = self._orig
        for k, v in (("BILLKUL_PREWARM", prewarm), ("BILLKUL_WARM_EVERY", every)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        warm._last.clear()
        warm._status.clear()


class WorkerTest(WarmBase):
    def test_models_are_warmed_one_at_a_time_in_queue_order(self):
        self.client.sleep = 0.02
        order = [MODELS["ocr"], warm.MT_FALLBACK, warm.GUARD, MODELS["asr"]]
        warm.warm(order, "test")
        self.assertTrue(warm.wait(5))
        self.assertEqual(self.client.calls, order)
        self.assertEqual(self.client.max_running, 1)

    def test_warm_returns_at_once(self):
        self.client.sleep = 0.3
        t0 = time.perf_counter()
        warm.warm([MODELS["ocr"], warm.GUARD], "test")
        self.assertLess(time.perf_counter() - t0, 0.2)
        self.assertTrue(warm.wait(5))

    def test_a_repeat_inside_the_window_is_skipped_and_warms_again_after_it(self):
        warm.warm([MODELS["ocr"]], "first")
        warm.wait(5)
        self.now += 119
        warm.warm([MODELS["ocr"]], "too soon")
        warm.wait(5)
        self.assertEqual(self.client.calls, [MODELS["ocr"]])
        self.now += 2
        warm.warm([MODELS["ocr"]], "after the window")
        warm.wait(5)
        self.assertEqual(self.client.calls, [MODELS["ocr"], MODELS["ocr"]])
        self.assertEqual(warm.status()[MODELS["ocr"]]["reason"], "after the window")

    def test_the_window_comes_from_the_environment(self):
        os.environ["BILLKUL_WARM_EVERY"] = "10"
        warm.warm([warm.GUARD], "a")
        warm.wait(5)
        self.now += 11
        warm.warm([warm.GUARD], "b")
        warm.wait(5)
        self.assertEqual(self.client.calls, [warm.GUARD, warm.GUARD])

    def test_a_model_listed_twice_in_one_call_is_warmed_once(self):
        warm.warm([warm.GUARD, warm.GUARD], "test")
        warm.wait(5)
        self.assertEqual(self.client.calls, [warm.GUARD])

    def test_off_switch_means_no_calls(self):
        os.environ["BILLKUL_PREWARM"] = "0"
        warm.warm(warm.PAPER_MODELS, "test")
        warm.wait(5)
        self.assertEqual(self.client.calls, [])
        self.assertEqual(warm.status(), {})

    def test_a_missing_key_means_no_calls(self):
        warm._configured = lambda: False
        warm.warm(warm.PAPER_MODELS, "test")
        warm.wait(5)
        self.assertEqual(self.client.calls, [])

    def test_configured_follows_the_environment_and_the_env_file(self):
        saved = {k: os.environ.pop(k, None) for k in ("SIE_API_KEY", "SIE_BASE_URL")}
        orig_env_file = warm.sie._env_file
        try:
            warm._configured = self._orig[2]
            warm.sie._env_file = lambda: (_ for _ in ()).throw(RuntimeError("no .env"))
            self.assertFalse(warm._configured())
            os.environ["SIE_BASE_URL"] = "http://example.invalid"
            self.assertTrue(warm._configured())
        finally:
            warm.sie._env_file = orig_env_file
            for k in ("SIE_API_KEY", "SIE_BASE_URL"):
                os.environ.pop(k, None)
                if saved[k] is not None:
                    os.environ[k] = saved[k]

    def test_a_failing_call_is_recorded_and_the_worker_goes_on(self):
        self.client.fail = (MODELS["ocr"],)
        warm.warm([MODELS["ocr"], warm.GUARD], "test")
        self.assertTrue(warm.wait(5))
        st = warm.status()
        self.assertFalse(st[MODELS["ocr"]]["ok"])
        self.assertIn("RuntimeError", st[MODELS["ocr"]]["error"])
        self.assertTrue(st[warm.GUARD]["ok"])
        self.assertIsNone(st[warm.GUARD]["error"])
        self.assertEqual(self.client.calls, [MODELS["ocr"], warm.GUARD])

    def test_the_record_has_every_field(self):
        warm.warm([warm.GUARD], "why")
        warm.wait(5)
        rec = warm.status()[warm.GUARD]
        self.assertEqual(set(rec), {"model", "reason", "started", "seconds", "ok", "error"})
        self.assertEqual((rec["model"], rec["reason"], rec["started"]), (warm.GUARD, "why", 1000.0))

    def test_warm_never_raises(self):
        warm._clock = lambda: (_ for _ in ()).throw(RuntimeError("clock broke"))
        warm.warm([warm.GUARD], "test")  # no exception

    def test_model_groups(self):
        self.assertEqual(warm.PAPER_MODELS, [MODELS["asr"], MODELS["ocr"], MODELS["pdf"]])
        self.assertEqual(warm.REPLY_MODELS, [reply.MT_FALLBACK, reply.GUARD, extract.LLM])


class OptInTest(WarmBase):
    def setUp(self):
        super().setUp()
        warm.disable()

    def test_it_is_off_at_import(self):
        import subprocess
        import sys
        env = {k: v for k, v in os.environ.items() if k != "BILLKUL_PREWARM"}
        out = subprocess.run([sys.executable, "-c", "from billkul import warm; print(warm.enabled(), warm._on)"],
                             capture_output=True, text=True, env=env, cwd=str(warm.ROOT))
        self.assertEqual(out.stdout.split(), ["False", "False"])

    def test_with_no_enable_a_configured_key_still_makes_no_calls(self):
        self.assertFalse(warm.enabled())
        warm.warm(warm.PAPER_MODELS + warm.REPLY_MODELS, "test")
        warm.wait(5)
        self.assertEqual(self.client.calls, [])
        self.assertEqual(warm.status(), {})

    def test_enable_and_disable_switch_it(self):
        warm.enable()
        self.assertTrue(warm.enabled())
        os.environ["BILLKUL_PREWARM"] = "0"
        self.assertFalse(warm.enabled())
        os.environ.pop("BILLKUL_PREWARM")
        warm._configured = lambda: False
        self.assertFalse(warm.enabled())
        warm._configured = lambda: True
        warm.disable()
        self.assertFalse(warm.enabled())

    def test_server_setup_turns_it_on(self):
        from billkul import memory, server
        orig = memory.use_live
        memory.use_live = lambda runs_dir: None
        try:
            self.assertFalse(warm.enabled())
            server._setup()
        finally:
            memory.use_live = orig
        self.assertTrue(warm.enabled())
        warm.warm([warm.GUARD], "test")
        self.assertTrue(warm.wait(5))
        self.assertEqual(self.client.calls, [warm.GUARD])


class HookTest(WarmBase):
    def setUp(self):
        super().setUp()
        self.queued: list[tuple[list[str], str]] = []
        self._warm = warm.warm
        warm.warm = lambda models, reason: self.queued.append((list(models), reason))
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        warm.warm = self._warm
        super().tearDown()

    def test_pipeline_run_queues_the_reply_models_before_the_reads(self):
        case = self.tmp / "case_x"
        case.mkdir()
        (case / "meta.yaml").write_text("supplier_id: SUP-GUPTA\nbuyer: Sharma Kirana Stores\n", encoding="utf-8")
        (case / "agreement.txt").write_text("deal", encoding="utf-8")
        (case / "challan.jpg").write_bytes(b"x")
        (case / "invoice.pdf").write_bytes(b"x")
        events: list[str] = []
        orig = (pipeline.read_any, pipeline.extract_agreement, pipeline.extract_challan, pipeline.extract_invoice,
                pipeline.decide, pipeline.build_reply)
        pipeline.warm.warm = lambda models, reason: events.append(f"warm {reason}") or self.queued.append((list(models), reason))
        pipeline.read_any = lambda p: events.append(f"read {p.name}") or {"kind": "text", "text": "x"}
        pipeline.extract_agreement = lambda *a: {}
        pipeline.extract_challan = lambda *a: {}
        pipeline.extract_invoice = lambda *a: {}
        pipeline.decide = lambda *a, **k: {"status": "pay"}
        pipeline.build_reply = lambda d: {"status": "ok"}
        try:
            pipeline.run(case)
        finally:
            (pipeline.read_any, pipeline.extract_agreement, pipeline.extract_challan, pipeline.extract_invoice,
             pipeline.decide, pipeline.build_reply) = orig
        self.assertEqual(self.queued, [(warm.REPLY_MODELS, "bill check started")])
        self.assertEqual(events[0], "warm bill check started")
        self.assertEqual(len(events), 4)
        self.assertTrue(all(e.startswith("read ") for e in events[1:]))
        self.assertTrue((case / "out" / "result.json").exists())

    def test_a_saved_paper_queues_the_paper_models_and_the_back_translation_model(self):
        orig = (whatsapp.cfg, whatsapp._save_media, whatsapp._after_paper, whatsapp.CASES, whatsapp.RUNS)
        whatsapp.cfg = lambda: {"WA_CONTACTS": "919000000001=SUP-GUPTA"}

        def save_media(case, msg, name):
            (case / name).write_bytes(b"x")
            return case / name

        whatsapp._save_media = save_media
        whatsapp._after_paper = lambda *a: None
        whatsapp.CASES, whatsapp.RUNS = self.tmp, self.tmp / "runs"
        try:
            whatsapp.handle({"from": "919000000001", "id": "m1", "type": "image", "image": {"id": "i1", "mime_type": "image/jpeg"}})
        finally:
            whatsapp.cfg, whatsapp._save_media, whatsapp._after_paper, whatsapp.CASES, whatsapp.RUNS = orig
        self.assertEqual(self.queued, [(warm.PAPER_MODELS + [reply.MT_FALLBACK], "paper arrived")])

    def test_a_supplier_answer_queues_the_back_translation_and_guard_models_before_redecide(self):
        from billkul import memory

        class Stop(Exception):
            pass

        case = self.tmp / "wa_gupta_x"
        (case / "out").mkdir(parents=True)
        (case / "wa.json").write_text(json.dumps({"supplier_id": "SUP-GUPTA", "state": "waiting_supplier", "messages": [],
                                                  "asked": {"q1": {"options": ["255", "265"]}}}), encoding="utf-8")
        seen: list = []

        def fake_redecide(c, answers, background_reply=False):
            seen.append(list(self.queued))
            raise Stop

        orig = (whatsapp.send_text, whatsapp._parse_answer, memory.withdraw, pipeline.redecide)
        whatsapp.send_text = lambda *a, **k: {"status": "sent", "at": "now"}
        whatsapp._parse_answer = lambda q, text: {"value": 255, "quote": "255"}
        memory.withdraw = lambda c: None
        pipeline.redecide = fake_redecide
        try:
            with self.assertRaises(Stop):
                whatsapp._answer_from_supplier(case, {"from": "919000000001", "type": "text", "text": {"body": "255"}}, {})
        finally:
            whatsapp.send_text, whatsapp._parse_answer, memory.withdraw, pipeline.redecide = orig
        self.assertEqual(seen, [[([reply.MT_FALLBACK, reply.GUARD], "supplier answered")]])


class WarmupScriptTest(unittest.TestCase):
    def test_the_table_has_one_entry_per_model(self):
        from scripts import warmup
        calls = warmup.calls()
        self.assertEqual(len(calls), 8)
        self.assertEqual(set(calls), set(warm.LABELS.values()))
        self.assertEqual(set(warm.CALLS), set(warm.LABELS))
        for model in warm.PAPER_MODELS + warm.REPLY_MODELS:
            self.assertIn(model, warm.CALLS)


if __name__ == "__main__":
    unittest.main()
