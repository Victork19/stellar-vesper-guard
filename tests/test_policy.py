"""Offline unit tests for the Stellar payment guardrail (no chain needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from vesper_stellar.guard import StellarGuard
from vesper_stellar.policy import PaymentIntent, Policy
from vesper_stellar.store import Store, memo_hash_for

MERCHANT = "G" + "A" * 55
OTHER = "G" + "B" * 55


def make_guard(**policy_kwargs) -> StellarGuard:
    return StellarGuard(policy=Policy(**policy_kwargs), store=Store(":memory:"))


class TestPolicy(unittest.TestCase):
    def test_small_payment_to_known_destination_allowed(self):
        guard = make_guard()
        guard.store.record_payment(MERCHANT, "XLM", 1.0, "seedtx")
        verdict = guard.check(PaymentIntent(MERCHANT, 5.0, memo="invoice-1"))
        self.assertEqual(verdict["decision"], "allow")

    def test_new_destination_warns(self):
        guard = make_guard()
        verdict = guard.check(PaymentIntent(OTHER, 5.0, memo="first"))
        self.assertEqual(verdict["decision"], "warn")

    def test_over_cap_requires_approval(self):
        guard = make_guard(max_per_tx=50.0)
        verdict = guard.check(PaymentIntent(MERCHANT, 500.0, memo="big"))
        self.assertEqual(verdict["decision"], "require_approval")

    def test_daily_cap_requires_approval(self):
        guard = make_guard(max_daily=10.0)
        guard.store.record_payment(MERCHANT, "XLM", 9.0, "seedtx")
        verdict = guard.check(PaymentIntent(MERCHANT, 5.0, memo="x"))
        self.assertEqual(verdict["decision"], "require_approval")

    def test_non_allowlisted_asset_blocked(self):
        guard = make_guard()
        verdict = guard.check(PaymentIntent(MERCHANT, 1.0, asset_code="DOGE", memo="x"))
        self.assertEqual(verdict["decision"], "block")

    def test_blocklisted_destination_blocked(self):
        guard = make_guard(blocked_destinations={MERCHANT})
        verdict = guard.check(PaymentIntent(MERCHANT, 1.0, memo="x"))
        self.assertEqual(verdict["decision"], "block")

    def test_repeat_failure_blocked_even_in_fresh_guard(self):
        store = Store(":memory:")
        intent = PaymentIntent(MERCHANT, 5.0, memo="retry")
        StellarGuard(store=store).record_outcome(intent, False, "merchant never delivered")
        verdict = StellarGuard(store=store).check(intent)
        self.assertEqual(verdict["decision"], "block")
        self.assertTrue(verdict["recalled_failures"])

    def test_blocked_payment_is_never_submitted(self):
        guard = make_guard(blocked_destinations={MERCHANT})
        result = guard.pay("S" + "A" * 55, PaymentIntent(MERCHANT, 1.0, memo="x"))
        self.assertFalse(result["submitted"])

    def test_receipt_verifies_and_memo_hash_is_32_bytes(self):
        guard = make_guard()
        verdict = guard.check(PaymentIntent(MERCHANT, 5.0, memo="audit"))
        check = guard.store.verify_receipt(verdict["receipt"]["id"])
        self.assertTrue(check["found"] and check["valid"])
        self.assertEqual(len(memo_hash_for(verdict["receipt"]["id"])), 32)


if __name__ == "__main__":
    unittest.main()
