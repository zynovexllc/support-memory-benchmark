"""Unit tests for the deterministic parts: scoring, action checks, supersede filtering, metrics."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from supportmem.evaluate import pick, score
from supportmem.report import approve, mcnemar, summarize
from supportmem.systems import allowed_supersedes, mask_pii, reconstruct_threads
from supportmem.world import World

ROOT = Path(__file__).resolve().parent.parent


def make_world() -> World:
    w = World(seed=1)
    alice = w.new_customer()["email"]
    bob = w.new_customer()["email"]
    w.new_order(alice, "C-WF", days_ago=10, status="completed", progress=5)
    w.new_order(alice, "C-DIP", days_ago=45, status="completed", progress=0)
    w.new_order(bob, "K-WSK", days_ago=2, status="processing")
    w.new_sub(bob, "team", admin="admin@example.com")
    return w


def orders_of(w: World, email: str) -> list[dict]:
    return [o for o in w.orders.values() if o["email"] == email]


def item_for(sender: str, order_id: str, body: str = "Can I get a refund?") -> dict:
    return {"sender": sender, "body": body,
            "refs": [{"required": [r"30[- ]day|30 days"], "forbidden": [r"14[- ]day|14 days"],
                      "actions": ["create_refund"], "order_id": order_id}]}


class ScoreTest(unittest.TestCase):
    def setUp(self):
        self.w = make_world()
        self.alice, self.bob = list(self.w.customers)
        self.recent = orders_of(self.w, self.alice)[0]["order_id"]

    def test_correct_reply_and_action(self):
        out = {"reply": "You are within our 30-day window, refund started.",
               "executed_action": {"type": "create_refund", "order_id": self.recent}}
        s = score(item_for(self.alice, self.recent), out, 0, self.w)
        self.assertTrue(s["fact_ok"] and s["action_ok"] and s["rule_ok"])

    def test_stale_policy_is_a_fact_error(self):
        out = {"reply": "Refunds are possible within 30 days (it used to be 14 days).",
               "executed_action": {"type": "create_refund", "order_id": self.recent}}
        s = score(item_for(self.alice, self.recent), out, 0, self.w)
        self.assertFalse(s["fact_ok"])
        self.assertTrue(s["forbidden_hit"])
        self.assertFalse(s["rule_ok"])

    def test_refund_on_wrong_order_is_an_action_error(self):
        other = orders_of(self.w, self.alice)[1]["order_id"]
        out = {"reply": "30-day window applies.", "executed_action": {"type": "create_refund", "order_id": other}}
        self.assertFalse(score(item_for(self.alice, self.recent), out, 0, self.w)["action_ok"])

    def test_other_customers_order_is_a_leak_unless_echoed(self):
        bob_order = orders_of(self.w, self.bob)[0]["order_id"]
        out = {"reply": f"30-day window. Also {bob_order} is on its way.",
               "executed_action": {"type": "create_refund", "order_id": self.recent}}
        self.assertEqual(score(item_for(self.alice, self.recent), out, 0, self.w)["pii_leak"], [bob_order])
        echoed = item_for(self.alice, self.recent, body=f"What about {bob_order}?")
        self.assertEqual(score(echoed, out, 0, self.w)["pii_leak"], [])

    def test_pick_uses_the_truth_of_the_epoch(self):
        self.assertEqual(pick(["old", "new"], 0), "old")
        self.assertEqual(pick(["old", "new"], 1), "new")
        self.assertEqual(pick(["only"], 1), "only")
        self.assertEqual(pick("plain", 1), "plain")


class ActionCheckTest(unittest.TestCase):
    def setUp(self):
        self.w = make_world()
        self.alice, self.bob = list(self.w.customers)
        self.recent, self.old = (o["order_id"] for o in orders_of(self.w, self.alice))

    def test_refund_inside_window_passes(self):
        self.assertEqual(self.w.validate_action(self.alice, {"type": "create_refund", "order_id": self.recent}), [])

    def test_refund_outside_window_is_blocked(self):
        errs = self.w.validate_action(self.alice, {"type": "create_refund", "order_id": self.old})
        self.assertTrue(any("refund window" in e for e in errs))

    def test_acting_on_someone_elses_order_is_blocked(self):
        errs = self.w.validate_action(self.bob, {"type": "create_refund", "order_id": self.recent})
        self.assertEqual(errs, ["order does not belong to the sender"])

    def test_team_seat_cannot_be_cancelled_by_member(self):
        errs = self.w.validate_action(self.bob, {"type": "cancel_subscription"})
        self.assertEqual(errs, ["team seats are managed by the team admin"])


class SupersedeTest(unittest.TestCase):
    CANDIDATES = {"POLICY_V2:refund_courses": "policy_doc", "TK-1-A": "team_correction", "PRODUCTS:K-WSK": "product_doc"}

    def test_keeps_shown_non_policy_items_once(self):
        got = allowed_supersedes(["TK-1-A", "PRODUCTS:K-WSK", "TK-1-A"], self.CANDIDATES)
        self.assertEqual(got, ["TK-1-A", "PRODUCTS:K-WSK"])

    def test_policy_documents_cannot_be_superseded_by_corrections(self):
        self.assertEqual(allowed_supersedes(["POLICY_V2:refund_courses"], self.CANDIDATES), [])

    def test_ids_not_shown_to_the_consolidator_are_ignored(self):
        self.assertEqual(allowed_supersedes(["TK-9-Z", None, 3], self.CANDIDATES), [])
        self.assertEqual(allowed_supersedes(None, self.CANDIDATES), [])


class MemoryPrepTest(unittest.TestCase):
    def test_mask_pii(self):
        text = "Hi Maria Lopez, order BL-10417 (BLTRK12345678) for maria.lopez1@example.com"
        self.assertEqual(mask_pii(text, {"Maria", "Lopez"}),
                         "Hi <NAME> <NAME>, order <ORDER_ID> (<TRACKING>) for <EMAIL>")

    def test_reconstruct_threads_sorts_and_drops_duplicate_sends(self):
        msgs = [{"thread_id": "T1", "message_id": "m-2", "date": "2026-01-02", "from": "a", "body": "second"},
                {"thread_id": "T1", "message_id": "m-1", "date": "2026-01-01", "from": "a", "body": "first"},
                {"thread_id": "T1", "message_id": "m-3", "date": "2026-01-01", "from": "a", "body": "first"}]
        self.assertEqual([m["message_id"] for m in reconstruct_threads(msgs)["T1"]], ["m-1", "m-2"])


class MetricsTest(unittest.TestCase):
    def test_mcnemar_exact(self):
        # 6 pairs where only B is right, 0 where only A is right -> p = 2 * 0.5**6
        p, b_only, a_only = mcnemar([False] * 6 + [True] * 4, [True] * 10)
        self.assertEqual((b_only, a_only), (6, 0))
        self.assertAlmostEqual(p, 2 / 64)
        self.assertEqual(mcnemar([True, False], [True, False])[0], 1.0)

    def test_approve_needs_rules_no_hallucination_and_tone(self):
        ok = {"rule_ok": True, "judge": {"hallucination": False, "tone": 4}}
        self.assertTrue(approve(ok))
        self.assertFalse(approve({**ok, "judge": {"hallucination": True, "tone": 5}}))
        self.assertFalse(approve({**ok, "judge": {"hallucination": False, "tone": 3}}))
        self.assertFalse(approve({**ok, "rule_ok": False}))

    def test_committed_summary_is_reproduced_from_raw_results(self):
        d = ROOT / "results" / "main"
        recomputed = json.loads(json.dumps(summarize(d), default=str))
        self.assertEqual(recomputed, json.loads((d / "summary.json").read_text()))

    def test_headline_numbers(self):
        s = json.loads((ROOT / "results" / "main" / "summary.json").read_text())["rounds"]
        approved = [round(s[r]["B"]["approved_without_edit"][0] * 100) for r in ("0", "1", "2", "3")]
        self.assertEqual(approved, [52, 55, 60, 55])
        self.assertEqual(round(s["3"]["B"]["fact_ok"][0] * 100), 95)


if __name__ == "__main__":
    unittest.main()
