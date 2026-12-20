"""Live Stellar testnet demo for Vesper Stellar Guard.

Generates two fresh testnet accounts (agent + merchant), funds them via
Friendbot (free testnet XLM), then runs five scenarios:

  1. Small payment to a new merchant      -> warn, submitted (real tx hash)
  2. Same merchant again                  -> allow, submitted
  3. Over-cap payment                     -> require_approval, NOT signed
  4. Merchant fails to deliver; agent retries -> block (failure memory)
  5. Receipt verification                 -> signature valid, memo hash anchored

Writes demo_output.json with public keys + tx hashes for the submission.
Secret keys are generated in-memory only and never written to disk.
"""
import json
import sys
import urllib.request

from stellar_sdk import Keypair

from vesper_stellar.guard import StellarGuard
from vesper_stellar.policy import PaymentIntent, Policy
from vesper_stellar.store import Store


def friendbot(public_key: str) -> None:
    """Fund a testnet account, retrying through Friendbot's rate limits."""
    import time
    url = f"https://friendbot.stellar.org/?addr={public_key}"
    last = None
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "vesper-stellar-guard/0.1"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                resp.read()
            return
        except Exception as exc:  # 403 / disconnects are common under load
            last = exc
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Friendbot failed for {public_key}: {last}")


def wait_visible(server, public_key: str) -> None:
    import time
    for _ in range(20):
        try:
            server.load_account(public_key)
            return
        except Exception:
            time.sleep(3)
    raise RuntimeError(f"Account {public_key} never appeared on Horizon")


def main() -> int:
    agent = Keypair.random()
    merchant = Keypair.random()
    print(f"Agent account:    {agent.public_key}")
    print(f"Merchant account: {merchant.public_key}")
    print("Funding the agent via Friendbot (testnet)...")
    friendbot(agent.public_key)
    from stellar_sdk import Network, Server, TransactionBuilder
    server = Server("https://horizon-testnet.stellar.org")
    wait_visible(server, agent.public_key)
    # Friendbot rate-limits repeat calls from one IP, so the agent creates
    # the merchant account itself with a create_account operation.
    print("Agent creates the merchant account on-chain...")
    agent_account = server.load_account(agent.public_key)
    create_tx = (
        TransactionBuilder(agent_account, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
        .append_create_account_op(merchant.public_key, "100")
        .set_timeout(60)
        .build()
    )
    create_tx.sign(agent)
    server.submit_transaction(create_tx)
    wait_visible(server, merchant.public_key)
    print("Both accounts live on testnet.")

    guard = StellarGuard(
        policy=Policy(max_per_tx=50.0, max_daily=200.0),
        store=Store("vesper_stellar_demo.db"),
    )
    out = {"network": "stellar-testnet",
           "agent_account": agent.public_key,
           "merchant_account": merchant.public_key,
           "scenarios": []}

    def run(name, intent, **kwargs):
        result = guard.pay(agent.secret, intent, **kwargs)
        entry = {"scenario": name, "decision": result["decision"],
                 "reasons": result["reasons"], "submitted": result["submitted"],
                 "tx_hash": result["tx_hash"], "receipt_id": result["receipt"]["id"]}
        out["scenarios"].append(entry)
        print(f"\n[{name}] decision={result['decision']} submitted={result['submitted']}")
        for r in result["reasons"]:
            print(f"   - {r}")
        if result["tx_hash"]:
            print(f"   tx: https://stellar.expert/explorer/testnet/tx/{result['tx_hash']}")
        return result

    run("1. First payment to new merchant (5 XLM)",
        PaymentIntent(merchant.public_key, 5.0, memo="invoice-001",
                      purpose="pay for API credits"))
    run("2. Second payment, now a known merchant (5 XLM)",
        PaymentIntent(merchant.public_key, 5.0, memo="invoice-002"))
    run("3. Over-cap payment (500 XLM)",
        PaymentIntent(merchant.public_key, 500.0, memo="invoice-003"))

    guard.record_outcome(
        PaymentIntent(merchant.public_key, 5.0), False,
        "merchant took payment for invoice-002 and never delivered the credits")
    print("\n(recorded outcome: merchant failed to deliver on invoice-002)")

    run("4. Agent retries the failed merchant (5 XLM)",
        PaymentIntent(merchant.public_key, 5.0, memo="invoice-004"))

    first_receipt = out["scenarios"][0]["receipt_id"]
    check = guard.store.verify_receipt(first_receipt)
    out["receipt_verification"] = {"receipt_id": first_receipt,
                                   "found": check["found"], "valid": check["valid"],
                                   "tx_hash": check["receipt"]["tx_hash"]}
    print(f"\n[5. Receipt check] id={first_receipt} valid={check['valid']} "
          f"tx={check['receipt']['tx_hash']}")

    with open("demo_output.json", "w") as fh:
        json.dump(out, fh, indent=2)
    print("\nWrote demo_output.json")
    ok = (out["scenarios"][0]["submitted"] and out["scenarios"][1]["submitted"]
          and not out["scenarios"][2]["submitted"]
          and out["scenarios"][3]["decision"] == "block"
          and check["valid"])
    print("DEMO RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
