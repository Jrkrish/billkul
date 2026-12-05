"""Property tests for the read side of billkul.memory. Offline; fixed seeds, 100 iterations each.

Feature: approved-purchase-memory. Each test names its property; a failure prints the seed to replay."""
from __future__ import annotations

import json
import random
import unittest
from unittest import mock

from billkul import decide as Dm
from billkul import memory
from billkul.decide import decide
from memory_kit import MemoryCase, ServerCase, csv_text, decision, history_row, line, matcher, money, papers, seed_rows

N = 100
SKUS = ["SKU-DET-125", "SKU-MAG-12", "SKU-TSL-1K", "SKU-PAR-50", "SKU-SUR-1K"]
SOURCES = [{"kind": "chat_deal"}, {"kind": "voice_note"}, {"kind": "answer", "question": "voice_rate:SKU", "asked": "owner"},
           {"kind": "history", "source": "seed_history", "bill_no": "GT/2026/0988", "date": "2026-11-10"}]


class ReadSideProperties(MemoryCase):
    def test_property_1_approved_rows_are_the_approved_lines_at_the_agreed_rate(self):
        """Feature: approved-purchase-memory, Property 1: rows are exactly the approved lines, at the agreed rate."""
        for seed in range(N):
            rnd = random.Random(seed)
            lines, expected = [], []
            for i in range(rnd.randint(0, 8)):
                agreed = rnd.choice([None, float(rnd.randint(100, 2000))])
                billed = rnd.choice([None, "above", "equal", "below", "within"])
                rate = None
                if billed is not None:
                    base = agreed if agreed is not None else float(rnd.randint(100, 2000))
                    rate = {"above": base + rnd.randint(1, 50), "equal": base, "below": base - rnd.randint(1, 50),
                            "within": base + 0.5}[billed]
                not_ordered = rnd.random() < 0.3
                src = rnd.choice(SOURCES)
                sku = f"{rnd.choice(SKUS)}-{i}"
                lines.append(line(sku, billed_rate=rate, agreed_rate=agreed, qty=float(rnd.randint(1, 40)), not_ordered=not_ordered,
                                  rate_source=src))
                if rate is not None and agreed is not None and not not_ordered:
                    expected.append((sku, agreed, src))
            d = decision(lines, bill_no=f"GT/2026/{rnd.randint(1000, 9999)}", date_read=f"2026-12-{rnd.randint(1, 28):02d}",
                         days=rnd.choice([15, 30, 45]))
            rows = memory.approved_lines(f"wa_t{seed}", d, "2026-12-05T10:00:00")
            msg = f"seed {seed}"
            self.assertEqual([(r["sku"], r["rate"], json.loads(r["rate_source"])) for r in rows], expected, msg)
            for r in rows:
                self.assertEqual(r["invoice_no"], d["invoice"]["no"], msg)
                self.assertEqual(r["date"], d["invoice"]["date_read"], msg)
                self.assertEqual(r["case"], f"wa_t{seed}", msg)
                self.assertEqual(r["source"], "approved_bill", msg)
                self.assertEqual(r["credit_days"], d["payment_voucher"]["credit_days_used"], msg)
                self.assertEqual(set(r), set(memory.HISTORY_COLS), msg)

    def test_property_3_the_live_store_is_the_seed_then_the_valid_approved_rows(self):
        """Feature: approved-purchase-memory, Property 3: seed rows, then exactly the valid approved rows in file order."""
        seed = seed_rows()
        for s in range(N):
            rnd = random.Random(s)
            rows, valid = [], []
            for i in range(rnd.randint(0, 12)):
                row = history_row(sku=rnd.choice(SKUS), rate=str(rnd.randint(100, 2000)), invoice_no=f"GT/2026/{i}", case=f"wa_t{i}")
                bad = rnd.choice([None, "date", "rate", "supplier_id", "sku", "invoice_no"])
                if bad == "date":
                    row["date"] = rnd.choice(["", "05-12-2026", "yesterday", "2026-13-40"])
                elif bad == "rate":
                    row["rate"] = rnd.choice(["", "abc", "Rs 830", "nan", "inf", "-5", "0"])
                elif bad:
                    row[bad] = rnd.choice(["", "  "])
                rows.append(row)
                if bad is None:
                    valid.append({**row, "source": "approved_bill"})
            self.history_file.write_text(csv_text(rows), encoding="utf-8")
            got = memory.history_rows()
            self.assertEqual(got[:len(seed)], seed, f"seed {s}")
            self.assertEqual(got[len(seed):], valid, f"seed {s}")

    def test_property_4_seed_only_mode_ignores_the_history_file(self):
        """Feature: approved-purchase-memory, Property 4 (history half): seed-only history_rows() is the seed rows."""
        seed = seed_rows()
        for s in range(N):
            rnd = random.Random(s)
            rows = [history_row(rate=str(rnd.randint(100, 2000)), invoice_no=f"GT/2026/{i}") for i in range(rnd.randint(0, 6))]
            self.history_file.write_text(csv_text(rows), encoding="utf-8")
            memory.use_seed_only()
            self.assertEqual(memory.history_rows(), seed, f"seed {s}")
            memory.use_live(self.tmp)

    def test_a_missing_history_file_reads_as_seed_only(self):
        self.assertFalse(self.history_file.exists())
        self.assertEqual(memory.history_rows(), seed_rows())

    def test_use_live_creates_no_file_and_seed_only_is_the_default_state(self):
        self.assertTrue(memory.live())
        self.assertEqual(list(self.tmp.iterdir()), [])
        memory.use_seed_only()
        self.assertFalse(memory.live())


def _file_bytes(path):
    return path.read_bytes() if path.exists() else None


def _state(mem_case):
    """Parsed rows and claims, for comparing the live files before and after."""
    return memory._read_history_raw(), memory._read_claims()


def _random_decision(rnd, supplier="SUP-GUPTA", bill_no=None, date_read="2026-12-04"):
    lines = [line(f"{rnd.choice(SKUS)}-{i}", billed_rate=float(rnd.randint(100, 2000)), agreed_rate=float(rnd.randint(100, 2000)),
                  rate_source=rnd.choice(SOURCES)) for i in range(rnd.randint(1, 4))]
    return decision(lines, supplier=supplier, bill_no=bill_no if bill_no is not None else f"GT/2026/{rnd.randint(1000, 9999)}",
                    date_read=date_read, claim=rnd.choice([None, float(rnd.randint(10, 3000))]))


def _approve(rnd, case_id, supplier="SUP-GUPTA"):
    """A random approval through the public call; the voucher number is given when there is a debit note."""
    d = _random_decision(rnd, supplier=supplier)
    return memory.record_approval(case_id, d, f"DN-{case_id}" if d.get("debit_note") else None, "2026-12-05T10:00:00"), d


class WriteSideProperties(MemoryCase):
    def _case_dir(self, case_id):
        out = self.tmp / "cases" / case_id / "out"
        out.mkdir(parents=True, exist_ok=True)
        return out.parent

    def _approved_case(self, case_id):
        case = self._case_dir(case_id)
        (case / "out" / "approval.json").write_text(json.dumps({"action": "approve"}), encoding="utf-8")
        return case

    def test_property_2_only_live_bills_with_a_number_and_a_date_write_rows(self):
        """Feature: approved-purchase-memory, Property 2: rows only for wa_ ids with a bill number and a read date."""
        for s in range(N):
            rnd = random.Random(s)
            for f in (self.history_file, self.claims_file):
                f.unlink(missing_ok=True)
            memory.record_approval("wa_before", _random_decision(rnd, bill_no="GT/2026/1"), "DN-before", "2026-12-05T09:00:00")
            hist0, claims0 = _file_bytes(self.history_file), _file_bytes(self.claims_file)
            case_id = rnd.choice(["wa_x", "wa_gupta_20261206_101500", "case_t1", "case01", "x_wa_1", ""])
            bill = rnd.choice(["GT/2026/77", "", "   ", "\t"])
            date = rnd.choice(["2026-12-04", None])
            d = _random_decision(rnd, bill_no=bill, date_read=date)
            res = memory.record_approval(case_id, d, "DN-x" if d.get("debit_note") else None, "2026-12-05T10:00:00")
            msg = f"seed {s}"
            self.assertIsNone(res["error"], msg)
            writes = case_id.startswith("wa_") and bill.strip() and date
            if writes:
                self.assertEqual(res["history_rows"], len(d["lines"]), msg)
                self.assertEqual(sum(r["case"] == case_id for r in memory._read_history_raw()), len(d["lines"]), msg)
            else:
                self.assertEqual(res["history_rows"], 0, msg)
                self.assertEqual(_file_bytes(self.history_file), hist0, msg)
                if not case_id.startswith("wa_"):
                    self.assertEqual(_file_bytes(self.claims_file), claims0, msg)
                    self.assertFalse(res["claim"], msg)
                else:
                    self.assertEqual(res["claim"], bool(d.get("debit_note")), msg)

    def test_property_4_seed_only_mode_has_no_claims(self):
        """Feature: approved-purchase-memory, Property 4 (claims half): seed-only open_claims() is empty."""
        for s in range(N):
            rnd = random.Random(s)
            self.claims_file.unlink(missing_ok=True)
            for i in range(rnd.randint(0, 5)):
                _approve(rnd, f"wa_t{i}")
            memory.use_seed_only()
            self.assertEqual(memory.open_claims("SUP-GUPTA", "wa_none"), [], f"seed {s}")
            memory.use_live(self.tmp)

    def test_property_7_approve_then_undo_restores_the_files(self):
        """Feature: approved-purchase-memory, Property 7: approve then undo restores rows and claims; undo of nothing changes nothing."""
        for s in range(N):
            rnd = random.Random(s)
            for f in (self.history_file, self.claims_file):
                f.unlink(missing_ok=True)
            for i in range(rnd.randint(0, 5)):
                _approve(rnd, f"wa_o{i}", supplier=rnd.choice(["SUP-GUPTA", "SUP-SHARMA"]))
            before = _state(self)
            msg = f"seed {s}"
            case = self._approved_case("wa_x")
            res, _ = _approve(rnd, "wa_x")
            self.assertIsNone(res["error"], msg)
            self.assertIsNotNone(memory.withdraw(case), msg)
            self.assertEqual(_state(self), before, msg)
            self.assertFalse((case / "out" / "approval.json").exists(), msg)
            # a case with no approval: both files stay byte for byte
            hist, claims = _file_bytes(self.history_file), _file_bytes(self.claims_file)
            self.assertIsNone(memory.withdraw(self._case_dir("wa_never")), msg)
            self.assertEqual((_file_bytes(self.history_file), _file_bytes(self.claims_file)), (hist, claims), msg)

    def test_property_8_approving_again_holds_one_set(self):
        """Feature: approved-purchase-memory, Property 8: k approvals of one case hold the rows and claim of a single approval."""
        for s in range(N):
            rnd = random.Random(s)
            for f in (self.history_file, self.claims_file):
                f.unlink(missing_ok=True)
            for i in range(rnd.randint(0, 3)):
                _approve(rnd, f"wa_o{i}")
            case = self._approved_case("wa_x")
            d = _random_decision(rnd)
            voucher = "DN-wa_x" if d.get("debit_note") else None
            for _ in range(rnd.randint(1, 4)):
                memory.record_approval("wa_x", d, voucher, "2026-12-05T10:00:00")
                memory.withdraw(case)
                (case / "out" / "approval.json").write_text("{}", encoding="utf-8")
            memory.record_approval("wa_x", d, voucher, "2026-12-05T10:00:00")
            rows, claims = _state(self)
            mine = [r for r in rows if r["case"] == "wa_x"]
            self.assertEqual(len(mine), len(d["lines"]), f"seed {s}")
            self.assertEqual(len([c for c in claims if c["case"] == "wa_x"]), 1 if voucher else 0, f"seed {s}")
            # the same approval made twice in a row (no undo) also holds one set
            memory.record_approval("wa_x", d, voucher, "2026-12-05T10:00:00")
            self.assertEqual(_state(self), (rows, claims), f"seed {s}")


class WriteSideExamples(MemoryCase):
    def test_summary_fields_and_claim_record(self):
        d = decision([line("SKU-DET-125", 850.0, 830.0)], claim=236.0)
        res = memory.record_approval("wa_t1", d, "DN-WA_T1", "2026-12-05T10:00:00")
        self.assertEqual(res, {"history_rows": 1, "claim": True, "skipped": None, "error": None})
        claim = memory.open_claims("SUP-GUPTA", "wa_other")[0]
        self.assertEqual((claim["case"], claim["bill_no"], claim["voucher_no"], claim["total"], claim["status"]),
                         ("wa_t1", "GT/2026/4001", "DN-WA_T1", 236.0, "open"))
        self.assertEqual(memory.open_claims("SUP-GUPTA", "wa_t1"), [])
        self.assertEqual(memory.open_claims("SUP-OTHER", "wa_other"), [])

    def test_skip_reasons_and_a_claim_without_rows(self):
        d = decision([line("SKU-DET-125", 850.0, 830.0)], bill_no="  ", claim=100.0)
        res = memory.record_approval("wa_t1", d, "DN-1", "t")
        self.assertEqual((res["history_rows"], res["skipped"], res["claim"]), (0, "no bill number", True))
        d = decision([line("SKU-DET-125", 850.0, 830.0)], date_read=None)
        self.assertEqual(memory.record_approval("wa_t2", d, None, "t")["skipped"], "bill date not read")
        self.assertEqual(memory.record_approval("case_t1", d, None, "t")["skipped"], "sample bill")

    def test_seed_only_writes_nothing_and_says_so(self):
        memory.use_seed_only()
        res = memory.record_approval("wa_t1", decision([line("SKU-DET-125", 850.0, 830.0)]), None, "t")
        self.assertIn("not live", res["error"])
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_an_unreadable_claims_file_is_reported_and_not_overwritten(self):
        self.claims_file.write_text("{not json", encoding="utf-8")
        res = memory.record_approval("wa_t1", decision([line("SKU-DET-125", 850.0, 830.0)], claim=5.0), "DN-1", "t")
        self.assertTrue(res["error"])
        self.assertEqual(self.claims_file.read_text(encoding="utf-8"), "{not json")
        self.assertFalse(self.history_file.exists())
        self.assertEqual(memory.open_claims("SUP-GUPTA", "x"), [])

    def test_close_claim_keeps_the_record_and_rejects_a_second_close(self):
        memory.record_approval("wa_t1", decision([line("SKU-DET-125", 850.0, 830.0)], claim=236.0), "DN-1", "t")
        done = memory.close_claim("wa_t1", "credit note CN-7")
        self.assertEqual((done["status"], done["close_note"]), ("closed", "credit note CN-7"))
        self.assertTrue(done["closed_at"])
        self.assertEqual(memory.open_claims("SUP-GUPTA", "x"), [])
        self.assertEqual(len(memory._read_claims()), 1)
        with self.assertRaises(memory.ClaimNotOpen):
            memory.close_claim("wa_t1")
        with self.assertRaises(memory.ClaimNotOpen):
            memory.close_claim("wa_unknown")

    def test_undo_notice_only_when_something_reached_the_outside(self):
        self.assertIsNone(memory.undo_notice({}))
        self.assertIsNone(memory.undo_notice({"whatsapp": {"status": "failed"}, "tally": {"ok": False}}))
        for status in ("sent", "already_sent"):
            n = memory.undo_notice({"whatsapp": {"status": status}})
            self.assertEqual((n["message_sent"], n["tally_voucher"]), (True, None))
        n = memory.undo_notice({"tally": {"ok": True}, "voucher_no": "DN-1"})
        self.assertEqual((n["message_sent"], n["tally_voucher"]), (False, "DN-1"))

    def test_withdraw_saves_and_clears_the_notice(self):
        case = self.tmp / "cases" / "wa_t1"
        (case / "out").mkdir(parents=True)
        memory.record_approval("wa_t1", decision([line("SKU-DET-125", 850.0, 830.0)], claim=236.0), "DN-WA_T1", "t")
        (case / "out" / "approval.json").write_text(json.dumps({"whatsapp": {"status": "sent"}, "tally": {"ok": True}}), encoding="utf-8")
        removed = memory.withdraw(case)
        self.assertEqual(removed["whatsapp"]["status"], "sent")
        note = json.loads((case / "out" / "undo_notice.json").read_text(encoding="utf-8"))
        self.assertEqual((note["message_sent"], note["tally_voucher"]), (True, "DN-WA_T1"))
        self.assertEqual(memory._read_claims(), [])
        memory.clear_undo_notice(case)
        self.assertFalse((case / "out" / "undo_notice.json").exists())

    def test_withdraw_in_seed_only_mode_touches_no_runs_file(self):
        case = self.tmp / "cases" / "wa_t1"
        (case / "out").mkdir(parents=True)
        (case / "out" / "approval.json").write_text(json.dumps({"whatsapp": {"status": "sent"}}), encoding="utf-8")
        memory.use_seed_only()
        self.assertIsNotNone(memory.withdraw(case))
        self.assertFalse((case / "out" / "approval.json").exists())
        self.assertTrue((case / "out" / "undo_notice.json").exists())
        self.assertFalse(self.history_file.exists() or self.claims_file.exists())


class AtomicWrite(MemoryCase):
    def test_write_atomic_replaces_the_file_and_leaves_no_temp_file(self):
        target = self.tmp / "x.json"
        memory._write_atomic(target, "one")
        memory._write_atomic(target, "two")
        self.assertEqual(target.read_text(encoding="utf-8"), "two")
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["x.json"])


class ViewProperties(ServerCase):
    def test_property_6_claims_and_duplicate_warnings_are_never_netted(self):
        """Feature: approved-purchase-memory, Property 6: open claims and other approved bills with the same bill number
        change no voucher amount, withheld amount, debit note total or reply text."""
        case = self.make_case("wa_p6", papers(830.0, source="deal.txt", bill_no="GT/2026/6001", date="30-11-2026"))
        base = self.server._load_view(case)
        self.assertEqual((base["open_claims"], base["possible_duplicates"]), ([], []))
        self.assertTrue(base["decision"]["debit_note"])
        key = lambda v: (v["decision"]["payment_voucher"]["amount"], v["decision"]["payment_voucher"]["withheld"],  # noqa: E731
                         v["decision"]["debit_note"]["total"], v["reply"]["text_hi"], v["reply"]["text_en"])
        for seed in range(N):
            rnd = random.Random(seed)
            claims = [{"case": f"wa_c{i}", "supplier_id": "SUP-GUPTA", "bill_no": f"GT/2026/5{i:03d}", "voucher_no": f"DN-{i}",
                       "total": float(rnd.randint(1, 5000)), "approved_at": "2026-12-01T10:00:00", "status": "open",
                       "closed_at": None, "close_note": None} for i in range(rnd.randint(1, 5))]
            self.claims_file.write_text(json.dumps({"claims": claims}), encoding="utf-8")
            others = []
            for i in range(rnd.randint(1, 3)):
                o = self.cases / f"wa_o{i}" / "out"
                o.mkdir(parents=True, exist_ok=True)
                (o / "approval.json").write_text(json.dumps({"action": "approve", "at": "2026-12-01T10:00:00", "supplier_id": "SUP-GUPTA",
                                                            "invoice": "GT/2026/6001"}), encoding="utf-8")
                others.append(f"wa_o{i}")
            view = self.server._load_view(case)
            msg = f"seed {seed}"
            self.assertEqual(len(view["open_claims"]), len(claims), msg)
            self.assertEqual(sorted(x["case"] for x in view["possible_duplicates"]), sorted(others), msg)
            self.assertEqual(key(view), key(base), msg)
            for c in others:
                (self.cases / c / "out" / "approval.json").unlink()


class OwnRowProperties(MemoryCase):
    def test_property_5_a_bill_never_confirms_itself_and_a_missing_case_id_drops_nothing(self):
        """Feature: approved-purchase-memory, Property 5: rows of this case, or of this supplier's same bill no., change
        no Money_Decision; with no case id, seed-style rows without a case key are all kept."""
        for seed in range(N):
            rnd = random.Random(seed)
            heard = float(rnd.randint(100, 2000))
            billed = rnd.choice([heard, heard + rnd.randint(1, 50), heard - rnd.randint(1, 50)])
            qty = rnd.randint(1, 40)
            same_as_last = rnd.random() < 0.4
            answers = {}
            if same_as_last:
                p = papers(None, source="deal.txt", basis="same_as_last_time", qty=qty, bill_rate=billed, bill_no="GT/2026/7001")
                if rnd.random() < 0.5:
                    answers = {"rate:SKU-DET-125": str(heard)}
            else:
                p = papers(heard, qty=qty, bill_rate=billed, bill_no="GT/2026/7001")
                if rnd.random() < 0.5:
                    answers = {"voice_rate:SKU-DET-125": str(heard)}
            case_id = f"wa_p{seed}"
            msg = f"seed {seed}"
            base = money(decide(p, "SUP-GUPTA", answers, matcher=matcher, case_id=case_id))
            own = []
            for i in range(rnd.randint(1, 4)):
                rate = str(rnd.choice([heard, heard + 5, float(rnd.randint(100, 2000))]))
                if rnd.random() < 0.5:   # this case's own row, under another bill number
                    own.append(history_row(case=case_id, rate=rate, invoice_no=f"GT/2026/80{i}", date="2026-12-01"))
                else:                    # another case, but the same supplier and bill number
                    own.append(history_row(case=f"wa_other{i}", rate=rate, invoice_no="GT/2026/7001", date="2026-12-02"))
            self.history_file.write_text(csv_text(own), encoding="utf-8", newline="")
            self.assertEqual(money(decide(p, "SUP-GUPTA", answers, matcher=matcher, case_id=case_id)), base, msg)
            self.history_file.unlink()

            # no case id: seed-style rows (no case key, any bill number, even this bill's) are all kept
            rows = [{"date": "2026-12-01", "supplier_id": "SUP-GUPTA", "sku": "SKU-DET-125", "qty": "6", "unit": "peti",
                     "rate": str(heard), "credit_days": "30", "freight": "", "invoice_no": rnd.choice(["GT/2026/7001", "GT/2026/6001"]),
                     "note": "", "source": "seed_history"} for _ in range(rnd.randint(1, 3))]
            q = papers(None, source="deal.txt", basis="same_as_last_time", qty=qty, bill_rate=billed, bill_no="GT/2026/7001")
            with mock.patch.object(Dm, "history", lambda: rows):
                d = decide(q, "SUP-GUPTA", {}, matcher=matcher, case_id=None)
            res = d["lines"][0]["result"]
            self.assertEqual(res["agreed_rate"], heard, msg)
            self.assertEqual(res["rate_source"]["kind"], "history", msg)
            self.assertEqual(d["questions"], [], msg)


if __name__ == "__main__":
    unittest.main()
