"""Approved purchase memory: decision-level tests. Offline: a fake matcher, hand-built papers, a temp folder.

Live mode points at a temp folder for each test, so the developer's runs/ folder is never read. The three Risk tests pin
what Billkul does today in a known weak spot. They are not behavior anyone wants."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
import unittest
from unittest import mock

from billkul import decide as Dm
from billkul import memory
from billkul.decide import decide
from memory_kit import MemoryCase, ServerCase, csv_text, decision, history_row, line, matcher, matcher_for, money, papers, seed_rows

DET = "SKU-DET-125"
AT = "2026-12-05T10:00:00"


def result(d: dict, sku: str = DET) -> dict:
    return next(L for L in d["lines"] if L["sku"] == sku)["result"]


class DecisionTests(MemoryCase):
    def put_rows(self, *rows: dict) -> None:
        self.history_file.write_text(csv_text(list(rows)), encoding="utf-8", newline="")

    def approve(self, case_id: str, d: dict) -> None:
        """What approving a bill leaves in the history file (the rows only)."""
        rows = memory._read_history_raw()
        self.history_file.write_text(csv_text(rows + memory.approved_lines(case_id, d, AT)), encoding="utf-8", newline="")

    # ---- agreed rate and rate source on each line
    def test_chat_deal_records_the_agreed_rate_and_source(self):
        d = decide(papers(830.0, source="deal.txt"), "SUP-GUPTA", {}, matcher=matcher)
        r = result(d)
        self.assertEqual((r["agreed_rate"], r["rate_source"], r["not_ordered"]), (830.0, {"kind": "chat_deal"}, False))
        self.assertEqual(d["status"], "hold_and_claim")
        self.assertEqual(d["invoice"]["date_read"], "2026-12-05")

    def test_voice_deal_confirmed_by_the_bill(self):
        d = decide(papers(850.0), "SUP-GUPTA", {}, matcher=matcher)
        r = result(d)
        self.assertEqual(r["agreed_rate"], 850.0)
        self.assertEqual(r["rate_source"], {"kind": "voice_note", "confirmed_by": {"source": "bill", "bill_no": "GT/2026/3001"}})
        self.assertEqual(d["status"], "pay")

    def test_voice_deal_answered_by_the_owner(self):
        d = decide(papers(12.0), "SUP-GUPTA", {f"voice_rate:{DET}": "830"}, matcher=matcher)
        r = result(d)
        self.assertEqual(r["agreed_rate"], 830.0)
        self.assertEqual(r["rate_source"], {"kind": "answer", "question": f"voice_rate:{DET}", "asked": "owner"})

    def test_deal_rate_answer_is_recorded_as_an_answer(self):
        d = decide(papers(None), "SUP-GUPTA", {f"deal_rate:{DET}": "830"}, matcher=matcher)
        self.assertEqual(result(d)["rate_source"], {"kind": "answer", "question": f"deal_rate:{DET}", "asked": "owner"})

    def test_bill_rate_accepted_when_the_rate_is_to_be_told_later(self):
        d = decide(papers(None, source="deal.txt", basis="to_be_told_later"), "SUP-GUPTA", {f"rate_later:{DET}": "accept"}, matcher=matcher)
        r = result(d)
        self.assertEqual((r["agreed_rate"], r["rate_source"]), (850.0, {"kind": "bill_rate_accepted", "question": f"rate_later:{DET}"}))
        rej = decide(papers(None, source="deal.txt", basis="to_be_told_later"), "SUP-GUPTA", {f"rate_later:{DET}": "reject"}, matcher=matcher)
        self.assertEqual((result(rej)["agreed_rate"], result(rej)["rate_source"], result(rej)["not_ordered"]), (None, None, True))

    def test_supplier_answer_is_recorded_with_who_was_asked(self):
        d = decide(papers(None, source="deal.txt", basis="same_as_last_time"), "SUP-GUPTA", {f"rate:{DET}": "830"}, matcher=matcher)
        self.assertEqual(result(d)["rate_source"], {"kind": "answer", "question": f"rate:{DET}", "asked": "supplier"})

    def test_an_unreadable_invoice_date_is_none_and_the_engine_still_decides(self):
        p = papers(850.0)
        p["invoice"]["date"] = None
        d = decide(p, "SUP-GUPTA", {}, matcher=matcher)
        self.assertIsNone(d["invoice"]["date_read"])
        self.assertEqual(d["status"], "pay")
        p["invoice"].pop("date")
        self.assertIsNone(decide(p, "SUP-GUPTA", {}, matcher=matcher)["invoice"]["date_read"])

    # ---- same as last time, reading approved rows
    def test_same_as_last_time_resolves_to_an_approved_row(self):
        self.put_rows(history_row(rate="830.0", invoice_no="GT/2026/3999", date="2026-12-01"))
        d = decide(papers(None, source="deal.txt", basis="same_as_last_time"), "SUP-GUPTA", {}, matcher=matcher)
        r = result(d)
        self.assertEqual(r["agreed_rate"], 830.0)
        self.assertEqual(r["rate_source"], {"kind": "history", "source": "approved_bill", "bill_no": "GT/2026/3999", "date": "2026-12-01"})
        self.assertEqual(d["status"], "hold_and_claim")

    def test_an_approved_row_older_than_the_window_is_ignored(self):
        self.put_rows(history_row(rate="830.0", date="2026-11-03"))   # 32 days before the bill
        d = decide(papers(None, source="deal.txt", basis="same_as_last_time"), "SUP-GUPTA", {}, matcher=matcher)
        self.assertEqual([q["id"] for q in d["questions"]], [f"rate:{DET}"])
        self.put_rows(history_row(rate="830.0", date="2026-11-05"))   # 30 days: inside
        d = decide(papers(None, source="deal.txt", basis="same_as_last_time"), "SUP-GUPTA", {}, matcher=matcher)
        self.assertFalse(d["questions"])

    # ---- a bill never confirms itself
    def test_an_approved_bill_does_not_confirm_itself_when_re_decided(self):
        """Bill 1: heard 830, bill 850, the owner answered 830, approved. Re-deciding it must ask again."""
        d1 = decide(papers(830.0, bill_no="GT/2026/3001"), "SUP-GUPTA", {f"voice_rate:{DET}": "830"}, matcher=matcher)
        self.approve("wa_t1", d1)
        self.assertEqual(len(history_rows_for("wa_t1")), 1)
        again = decide(papers(830.0, bill_no="GT/2026/3001"), "SUP-GUPTA", {}, matcher=matcher, case_id="wa_t1")
        self.assertEqual([q["id"] for q in again["questions"]], [f"voice_rate:{DET}"])
        self.assertEqual(again["status"], "needs_answer")
        # a copy of the same bill in another case (same supplier and bill number) is dropped too
        copy = decide(papers(830.0, bill_no="GT/2026/3001"), "SUP-GUPTA", {}, matcher=matcher, case_id="wa_t2")
        self.assertEqual(money(copy), money(again))
        # the next bill (new bill number) may use it
        nxt = decide(papers(830.0, bill_no="GT/2026/3002", date="08-12-2026"), "SUP-GUPTA", {}, matcher=matcher, case_id="wa_t3")
        self.assertFalse(nxt["questions"])
        self.assertEqual(nxt["status"], "hold_and_claim")
        self.assertAlmostEqual(nxt["payment_voucher"]["withheld"], 6 * 20 * 1.18, places=2)

    def test_without_a_case_id_seed_rows_are_all_kept(self):
        """Tata salt, 'same as last time': the seed has two recent rates (255 and 265), so the supplier is asked."""
        tata = matcher_for("SKU-TSL-1K", "Tata Salt 1kg", 0.0)
        p = papers(None, source="deal.txt", basis="same_as_last_time", date="15-11-2026", bill_rate=265.0)
        memory.use_seed_only()
        d = decide(p, "SUP-GUPTA", {}, matcher=tata)
        q = d["questions"][0]
        self.assertEqual((q["id"], q["options"]), ("rate:SKU-TSL-1K", ["255", "265"]))
        self.assertEqual(money(decide(p, "SUP-GUPTA", {}, matcher=tata, case_id="wa_x")), money(d))
        answered = decide(p, "SUP-GUPTA", {"rate:SKU-TSL-1K": "255"}, matcher=tata)
        self.assertEqual(result(answered, "SKU-TSL-1K")["rate_source"], {"kind": "answer", "question": "rate:SKU-TSL-1K", "asked": "supplier"})

    def test_without_a_case_id_the_simulated_row_of_the_eval_still_counts(self):
        """The all_sets 'one earlier bill' column swaps in a 4-argument last_rates that returns a row with no case key."""
        sim = lambda s, k, before, w: [{"date": "2026-11-20", "supplier_id": s, "sku": k, "qty": "6", "unit": "", "rate": "830",  # noqa: E731
                                        "credit_days": "", "freight": "", "invoice_no": "SIM/1", "note": ""}]
        memory.use_seed_only()
        with mock.patch.object(Dm, "last_rates", sim):
            d = decide(papers(830.0), "SUP-GUPTA", {}, matcher=matcher)
        self.assertEqual(d["questions"], [])
        self.assertEqual(d["payment_voucher"]["withheld"], round(6 * 20 * 1.18, 2))
        self.assertEqual(result(d)["rate_source"]["confirmed_by"], {"source": "seed_history", "bill_no": "SIM/1", "date": "2026-11-20"})

    # ---- known limits, pinned
    def test_risk_a_a_mishearing_that_lands_on_the_old_approved_rate_passes(self):
        """Pins a known limit, not a wanted behavior. Approved 420; the deal was truly 430 but heard as 420; bill 430.
        The heard rate matches the approved row, so no question: Rs 10 a unit is held and the bill is not asked about."""
        self.put_rows(history_row(rate="420.0", invoice_no="GT/2026/3999", date="2026-12-01"))
        d = decide(papers(420.0, bill_rate=430.0), "SUP-GUPTA", {}, matcher=matcher)
        self.assertEqual(d["questions"], [])
        self.assertEqual(d["status"], "hold_and_claim")
        self.assertAlmostEqual(d["payment_voucher"]["withheld"], 6 * 10 * 1.18, places=2)
        self.assertEqual(result(d)["rate_source"]["confirmed_by"], {"source": "approved_bill", "bill_no": "GT/2026/3999", "date": "2026-12-01"})

    def test_risk_b_a_rate_confirmed_only_by_the_bill_confirms_the_next_one(self):
        """Pins a known limit, not a wanted behavior. Bill 1: heard 850, bill 850, pay, approved. Bill 2: heard 850,
        bill 870. Bill 1's row now confirms the heard rate, so bill 2 is held without a question."""
        d1 = decide(papers(850.0, bill_no="GT/2026/3001", date="30-11-2026"), "SUP-GUPTA", {}, matcher=matcher)
        self.assertEqual(d1["status"], "pay")
        self.assertEqual(result(d1)["rate_source"]["confirmed_by"]["source"], "bill")
        self.approve("wa_t1", d1)
        d2 = decide(papers(850.0, bill_rate=870.0, bill_no="GT/2026/3002", date="05-12-2026"), "SUP-GUPTA", {}, matcher=matcher, case_id="wa_t2")
        self.assertEqual(d2["questions"], [])
        self.assertEqual(d2["status"], "hold_and_claim")
        self.assertAlmostEqual(d2["payment_voucher"]["withheld"], 6 * 20 * 1.18, places=2)
        self.assertEqual(result(d2)["rate_source"]["confirmed_by"], {"source": "approved_bill", "bill_no": "GT/2026/3001", "date": "2026-11-30"})
        stored = [json.loads(r["rate_source"]) for r in memory.history_rows() if r.get("case") == "wa_t1"]
        self.assertEqual(stored[0]["confirmed_by"], {"source": "bill", "bill_no": "GT/2026/3001"})

    def test_risk_c_an_approved_rate_can_hide_an_overpay(self):
        """Pins a known limit, not a wanted behavior. Approved at 430; the deal was truly 420 but heard as 430; bill 425.
        With no history the owner is asked. With the approved row the heard rate matches it, so Rs 425 a unit is paid
        with no question (Rs 5 a unit over the true deal)."""
        self.put_rows(history_row(rate="430.0", invoice_no="GT/2026/3999", date="2026-12-01"))
        p = papers(430.0, bill_rate=425.0)
        memory.use_seed_only()
        asked = decide(p, "SUP-GUPTA", {}, matcher=matcher)
        self.assertEqual([q["id"] for q in asked["questions"]], [f"voice_rate:{DET}"])
        self.assertEqual(asked["status"], "needs_answer")
        memory.use_live(self.tmp)
        d = decide(p, "SUP-GUPTA", {}, matcher=matcher)
        self.assertEqual(d["questions"], [])
        self.assertEqual(d["status"], "pay")
        self.assertAlmostEqual(d["payment_voucher"]["amount"], 6 * 425 * 1.18, places=2)
        self.assertEqual(result(d)["rate_source"]["confirmed_by"], {"source": "approved_bill", "bill_no": "GT/2026/3999", "date": "2026-12-01"})


def history_rows_for(case_id: str) -> list[dict]:
    return [r for r in memory.history_rows() if r.get("case") == case_id]


class ServerTests(ServerCase):
    """The approval server's functions, called directly (no HTTP). Case ids wa_t1, wa_t2 and case_t1 live in a temp folder."""

    def first_bill(self, cid="wa_t1", **kw):
        """Bill 1: heard 830 in a voice note, billed 850, the owner answers 830."""
        return self.make_case(cid, papers(830.0, bill_no="GT/2026/3001", date="30-11-2026", **kw), answers={f"voice_rate:{DET}": "830"})

    def second_bill(self, cid="wa_t2", **kw):
        """Bill 2: a new bill number five days later, heard 830 again, billed 850."""
        return self.make_case(cid, papers(830.0, bill_no="GT/2026/3002", date="05-12-2026", **kw))

    def hold_bill(self, cid, bill_no="GT/2026/3001", date="30-11-2026"):
        """A chat deal at 830 against a bill at 850: held, no question, a debit note."""
        return self.make_case(cid, papers(830.0, source="deal.txt", bill_no=bill_no, date=date))

    def approval(self, case) -> dict:
        return json.loads((case / "out" / "approval.json").read_text(encoding="utf-8"))

    def test_next_bill_uses_the_approved_rate_and_undo_takes_it_back(self):
        c2_before = money(decision_of(self.second_bill("wa_t0")))   # no memory yet: the owner is asked
        self.assertEqual(c2_before[0], "needs_answer")
        c1 = self.first_bill()
        self.assertEqual(self.decision_of(c1)["status"], "hold_and_claim")
        self.approve(c1)
        rows = [r for r in memory.history_rows() if r.get("case") == "wa_t1"]
        self.assertEqual([(r["rate"], json.loads(r["rate_source"])["kind"]) for r in rows], [("830.0", "answer")])   # not the billed 850
        c2 = self.second_bill()
        d2 = self.decision_of(c2)
        self.assertEqual(d2["questions"], [])
        self.assertEqual(d2["status"], "hold_and_claim")
        self.assertAlmostEqual(d2["payment_voucher"]["withheld"], 6 * 20 * 1.18, places=2)
        self.assertEqual(result(d2)["rate_source"]["confirmed_by"], {"source": "approved_bill", "bill_no": "GT/2026/3001", "date": "2026-11-30"})
        # undo bill 1: its rows and claim go, and bill 2 is asked again with the Money_Decision it had before
        self.server.reset_bill(c1)
        self.assertEqual([r for r in memory.history_rows() if r.get("case") == "wa_t1"], [])
        self.assertEqual(memory._read_claims(), [])
        self.pipeline.redecide(c2, {})
        self.assertEqual(money(self.decision_of(c2)), c2_before)

    def test_an_open_claim_is_listed_on_the_next_bill_and_changes_no_amount(self):
        c1 = self.hold_bill("wa_t1")
        self.approve(c1)
        claims = memory.open_claims("SUP-GUPTA", "wa_t2")
        self.assertEqual(len(claims), 1)
        c2 = self.hold_bill("wa_t2", bill_no="GT/2026/3002", date="05-12-2026")
        view = self.server._load_view(c2)
        got = view["open_claims"][0]
        self.assertEqual((got["bill_no"], got["voucher_no"], got["total"], got["approved_at"]),
                         ("GT/2026/3001", f"DN-WA_T1-{dt_today()}", self.decision_of(c1)["debit_note"]["total"], claims[0]["approved_at"]))
        with mock.patch.object(memory, "open_claims", lambda *a: []):
            plain = self.server._load_view(c2)
        for k in ("amount", "withheld"):
            self.assertEqual(view["decision"]["payment_voucher"][k], plain["decision"]["payment_voucher"][k])
        self.assertEqual(view["decision"]["debit_note"], plain["decision"]["debit_note"])
        self.assertEqual(self.server._load_view(c1)["open_claims"], [])   # a decided bill carries none

    def test_close_claim(self):
        c1, c2 = self.hold_bill("wa_t1"), self.hold_bill("wa_t2", bill_no="GT/2026/3002", date="05-12-2026")
        self.approve(c1)
        code, view = self.server.close_claim_bill("wa_t1", {"note": "CN-7", "from_case": "wa_t2"})
        self.assertEqual(code, 200)
        self.assertEqual(view["open_claims"], [])
        saved = memory._read_claims()
        self.assertEqual((len(saved), saved[0]["status"], saved[0]["close_note"]), (1, "closed", "CN-7"))
        self.assertTrue(saved[0]["closed_at"])
        self.assertEqual(self.server.close_claim_bill("wa_t1", {"from_case": "wa_t2"}), (409, {"error": "This claim is not open."}))
        self.assertEqual(self.server.close_claim_bill("wa_nope", {"from_case": "wa_t2"})[0], 404)
        self.assertEqual(self.server.close_claim_bill("wa_t1", {"from_case": "wa_nope"})[0], 404)
        self.assertEqual(self.server.close_claim_bill("wa_t1", {})[0], 404)
        self.assertEqual(memory._read_claims(), saved)

    def test_undo_notice_follows_what_reached_the_outside(self):
        for i, (sent, shows) in enumerate([({"status": "sent", "at": "t"}, True), ({"status": "already_sent"}, True),
                                           ({"status": "not_sent"}, False), (None, False)]):
            cid = f"wa_t{i + 1}"
            case = self.make_case(cid, papers(850.0, bill_no=f"GT/2026/31{i}", date="30-11-2026"))
            self.sent = sent
            self.approve(case)
            self.assertIsNone(self.server._load_view(case)["undo_notice"])   # approved: nothing to show
            self.assertIsNotNone(memory.withdraw(case))
            note = self.server._load_view(case)["undo_notice"]
            self.assertEqual(note is not None, shows, cid)
            if shows:
                self.assertTrue(note["message_sent"])
                self.approve(case)                                           # approving again removes it
                self.assertFalse((case / "out" / "undo_notice.json").exists())
                self.assertIsNone(self.server._load_view(case)["undo_notice"])

    def test_undo_notice_for_a_tally_post(self):
        case = self.hold_bill("wa_t1")
        self.approve(case)
        rec = self.approval(case)
        rec["tally"] = {"ok": True}
        (case / "out" / "approval.json").write_text(json.dumps(rec), encoding="utf-8")
        memory.withdraw(case)
        note = self.server._load_view(case)["undo_notice"]
        self.assertEqual((note["message_sent"], note["tally_voucher"]), (False, f"DN-WA_T1-{dt_today()}"))

    def test_the_bill_list_needs_neither_the_scan_nor_the_claims(self):
        self.approve(self.hold_bill("wa_t1"))
        self.hold_bill("wa_t2", bill_no="GT/2026/3002", date="05-12-2026")
        boom = mock.Mock(side_effect=AssertionError("the list must not scan"))
        with mock.patch.object(self.server, "_duplicates", boom), mock.patch.object(memory, "open_claims", boom):
            rows = [self.server._summary(c) for c in sorted(self.cases.iterdir())]
        self.assertEqual([r["case"] for r in rows], ["wa_t1", "wa_t2"])
        boom.assert_not_called()

    def test_the_seed_file_is_never_written(self):
        before = hashlib.sha256(memory.SEED_FILE.read_bytes()).hexdigest()
        c1 = self.first_bill()
        self.approve(c1)
        self.server.reset_bill(c1)
        self.assertEqual(hashlib.sha256(memory.SEED_FILE.read_bytes()).hexdigest(), before)

    def test_what_is_not_remembered_gives_its_reason(self):
        sample = self.hold_bill("case_t1")
        self.assertEqual((self.approve(sample)["approval"]["memory"]["history_rows"], self.approval(sample)["memory"]["skipped"]), (0, "sample bill"))
        blank = self.make_case("wa_t1", papers(830.0, source="deal.txt", bill_no="", date="30-11-2026"))
        self.approve(blank)
        self.assertEqual((self.approval(blank)["memory"]["history_rows"], self.approval(blank)["memory"]["skipped"]), (0, "no bill number"))
        p = papers(830.0, source="deal.txt", bill_no="GT/2026/3005")
        p["invoice"]["date"] = None
        nodate = self.make_case("wa_t2", p)
        self.approve(nodate)
        self.assertEqual((self.approval(nodate)["memory"]["history_rows"], self.approval(nodate)["memory"]["skipped"]), (0, "bill date not read"))
        self.assertTrue(self.approval(nodate)["memory"]["claim"])   # the claim is still recorded
        self.assertFalse(self.history_file.exists())

    def test_reject_remembers_nothing(self):
        case = self.hold_bill("wa_t1")
        code, view = self.server.decide_bill(case, {"action": "reject"})
        self.assertEqual(code, 200)
        self.assertEqual(view["approval"]["action"], "reject")
        self.assertNotIn("memory", view["approval"])
        self.assertFalse(self.history_file.exists() or self.claims_file.exists())

    def test_a_second_decision_is_refused(self):
        case = self.hold_bill("wa_t1")
        self.approve(case)
        self.assertEqual(self.server.decide_bill(case, {"action": "approve"})[0], 409)
        self.assertEqual(len(memory._read_claims()), 1)

    def test_a_possible_duplicate_is_shown_and_changes_nothing(self):
        c1 = self.hold_bill("wa_t1")
        self.approve(c1)
        c2 = self.hold_bill("wa_t2")   # same supplier, same bill number
        view = self.server._load_view(c2)
        self.assertEqual(view["possible_duplicates"], [{"case": "wa_t1", "at": self.approval(c1)["at"]}])
        with mock.patch.object(self.server, "_duplicates", lambda *a: []):
            plain = self.server._load_view(c2)
        self.assertEqual(money(view["decision"]), money(plain["decision"]))
        self.assertEqual(view["decision"]["payment_voucher"], plain["decision"]["payment_voucher"])
        # an approval written before supplier_id existed matches on the supplier name; another supplier does not
        rec = self.approval(c1)
        rec.pop("supplier_id")
        (c1 / "out" / "approval.json").write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(len(self.server._load_view(c2)["possible_duplicates"]), 1)
        rec["supplier"] = "Someone Else"
        (c1 / "out" / "approval.json").write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(self.server._load_view(c2)["possible_duplicates"], [])
        (c1 / "out" / "approval.json").write_text("{not json", encoding="utf-8")   # unreadable: skipped
        self.assertEqual(self.server._load_view(c2)["possible_duplicates"], [])

    def test_a_blank_bill_number_never_matches(self):
        a = self.make_case("wa_t1", papers(830.0, source="deal.txt", bill_no="", date="30-11-2026"))
        self.approve(a)
        b = self.make_case("wa_t2", papers(830.0, source="deal.txt", bill_no="  ", date="30-11-2026"))
        self.assertEqual(self.server._load_view(b)["possible_duplicates"], [])

    def test_a_missing_history_file_reads_as_seed_only_and_a_failed_write_keeps_the_approval(self):
        self.assertFalse(self.history_file.exists())
        self.assertEqual(memory.history_rows(), seed_rows())
        case = self.hold_bill("wa_t1")
        with mock.patch.object(memory, "_write_atomic", mock.Mock(side_effect=OSError("disk full"))):
            view = self.approve(case)
        self.assertEqual(view["approval"]["action"], "approve")
        self.assertIn("disk full", view["approval"]["memory"]["error"])
        self.assertEqual(view["approval"]["memory"]["history_rows"], 0)
        self.assertFalse(self.history_file.exists())

    def test_seed_only_reads_no_claims(self):
        c1 = self.hold_bill("wa_t1")
        self.approve(c1)
        self.assertTrue(self.claims_file.exists())
        memory.use_seed_only()
        c2 = self.hold_bill("wa_t2", bill_no="GT/2026/3002", date="05-12-2026")
        self.assertEqual(self.server._load_view(c2)["open_claims"], [])
        self.assertEqual(memory.history_rows(), seed_rows())

    def test_setup_turns_live_mode_on(self):
        memory.use_seed_only()
        with mock.patch.object(self.server, "ROOT", self.tmp):
            self.server._setup()
        self.assertTrue(memory.live())
        self.assertEqual(memory._history_file, self.tmp / "runs" / "approved_history.csv")
        self.assertEqual(memory._claims_file, self.tmp / "runs" / "claims.json")
        self.assertFalse((self.tmp / "runs").exists())   # switching on creates nothing

    def test_the_first_approval_creates_a_missing_runs_folder(self):
        memory.use_live(self.tmp / "runs")
        self.approve(self.hold_bill("wa_t1"))
        self.assertTrue((self.tmp / "runs" / "approved_history.csv").exists())
        self.assertTrue((self.tmp / "runs" / "claims.json").exists())

    def test_a_supplier_answer_path_withdraw_and_the_screen_answer_path_agree(self):
        """Both paths call memory.withdraw: after an answer, the approval, its rows and its claim are gone."""
        c1 = self.hold_bill("wa_t1")
        self.approve(c1)
        self.server.answer_bill(c1, {"id": f"rate_later:{DET}", "value": "accept"})
        self.assertFalse((c1 / "out" / "approval.json").exists())
        self.assertEqual(memory._read_claims(), [])
        self.assertEqual([r for r in memory.history_rows() if r.get("case") == "wa_t1"], [])


class ThreadedSmoke(MemoryCase):
    def test_four_threads_approve_and_undo_while_a_reader_parses_both_files(self):
        stop, errors = threading.Event(), []

        def reader():
            while not stop.is_set():
                try:
                    memory.history_rows()
                    memory.open_claims("SUP-GUPTA", "x")
                    memory._read_claims()
                except Exception as e:  # noqa: BLE001
                    errors.append(repr(e))

        def worker(n):
            case = self.tmp / "cases" / f"wa_w{n}"
            (case / "out").mkdir(parents=True)
            d = decision([line("SKU-DET-125", 850.0, 830.0)], bill_no=f"GT/2026/90{n}", claim=100.0 + n)
            try:
                for i in range(25):
                    memory.record_approval(case.name, d, f"DN-{n}", "2026-12-05T10:00:00")
                    (case / "out" / "approval.json").write_text("{}", encoding="utf-8")
                    if not (n % 2 == 0 and i == 24):   # even workers end approved, odd ones undone
                        memory.withdraw(case)
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))

        r = threading.Thread(target=reader)
        r.start()
        ws = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
        for w in ws:
            w.start()
        for w in ws:
            w.join()
        stop.set()
        r.join()
        self.assertEqual(errors, [])
        rows, claims = memory._read_history_raw(), memory._read_claims()
        self.assertEqual(sorted(r["case"] for r in rows), ["wa_w0", "wa_w2"])
        self.assertEqual(sorted(c["case"] for c in claims), ["wa_w0", "wa_w2"])


def decision_of(case) -> dict:
    return json.loads((case / "out" / "result.json").read_text(encoding="utf-8"))["decision"]


def dt_today() -> str:
    return dt.date.today().strftime("%Y%m%d")


if __name__ == "__main__":
    unittest.main()
