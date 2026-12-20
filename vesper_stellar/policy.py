"""Payment policy for autonomous agents paying on Stellar.

Decision ladder: allow < warn < require_approval < block.
A recalled failure for the same (destination, asset) escalates to block:
the agent is about to repeat a known mistake with real money.
"""
from __future__ import annotations

from dataclasses import dataclass, field

LADDER = {"allow": 0, "warn": 1, "require_approval": 2, "block": 3}


def _escalate(current: str, candidate: str) -> str:
    return candidate if LADDER[candidate] > LADDER[current] else current


@dataclass
class PaymentIntent:
    destination: str          # Stellar G... address
    amount: float             # in asset units
    asset_code: str = "XLM"   # native XLM or issued asset code
    asset_issuer: str = ""    # required for non-native assets
    memo: str = ""
    purpose: str = ""         # agent-stated reason, kept in the receipt
    meta: dict = field(default_factory=dict)


@dataclass
class Policy:
    max_per_tx: float = 50.0            # per-payment cap (asset units)
    max_daily: float = 200.0            # rolling daily outflow cap
    allowlisted_assets: set = field(default_factory=lambda: {"XLM", "USDC"})
    allowlisted_destinations: set = field(default_factory=set)  # empty = any
    blocked_destinations: set = field(default_factory=set)
    require_memo: bool = True           # agent payments must be attributable
    new_destination_warn: bool = True   # first payment to an address warns


def evaluate(intent: PaymentIntent, policy: Policy, recalled: list[dict],
             day_spent: float, known_destination: bool) -> tuple[str, list[str]]:
    decision, reasons = "allow", []

    if intent.amount <= 0:
        decision = _escalate(decision, "block")
        reasons.append("Non-positive payment amount is blocked.")

    if intent.destination in policy.blocked_destinations:
        decision = _escalate(decision, "block")
        reasons.append("Destination is on the blocklist.")

    if policy.allowlisted_destinations and intent.destination not in policy.allowlisted_destinations:
        decision = _escalate(decision, "require_approval")
        reasons.append("Destination is not on the allowlist; human approval required.")

    if intent.asset_code not in policy.allowlisted_assets:
        decision = _escalate(decision, "block")
        reasons.append(f"Asset {intent.asset_code} is not allowlisted for agent payments.")

    if intent.asset_code != "XLM" and not intent.asset_issuer:
        decision = _escalate(decision, "block")
        reasons.append("Issued-asset payment without an issuer is ambiguous and blocked.")

    if intent.amount > policy.max_per_tx:
        decision = _escalate(decision, "require_approval")
        reasons.append(
            f"Amount {intent.amount} exceeds per-payment cap {policy.max_per_tx}; approval required.")

    if day_spent + intent.amount > policy.max_daily:
        decision = _escalate(decision, "require_approval")
        reasons.append("Daily outflow cap would be exceeded; approval required.")

    if policy.require_memo and not intent.memo:
        decision = _escalate(decision, "warn")
        reasons.append("No memo: agent payments should carry an attributable memo.")

    if policy.new_destination_warn and not known_destination:
        decision = _escalate(decision, "warn")
        reasons.append("First payment to this destination; proceed with care.")

    if recalled:
        decision = "block"
        for r in recalled:
            reasons.append(
                f"Recalled failure {r['id']}: {r['summary']} — repeating a known mistake is blocked.")

    if not reasons:
        reasons.append("Within policy: allowlisted asset, under caps, known destination.")
    return decision, reasons
