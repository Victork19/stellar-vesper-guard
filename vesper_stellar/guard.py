"""StellarGuard: check an agent's payment intent against policy and failure
memory BEFORE signing. Only allowed (or explicitly approved) payments are
signed and submitted; the decision receipt's hash rides on-chain as the
transaction memo hash.
"""
from __future__ import annotations

from .policy import PaymentIntent, Policy, evaluate
from .store import Store, memo_hash_for


class StellarGuard:
    def __init__(self, policy: Policy | None = None, store: Store | None = None,
                 horizon_url: str = "https://horizon-testnet.stellar.org",
                 network_passphrase: str | None = None):
        self.policy = policy or Policy()
        self.store = store or Store()
        self.horizon_url = horizon_url
        if network_passphrase is None:
            from stellar_sdk import Network
            network_passphrase = Network.TESTNET_NETWORK_PASSPHRASE
        self.network_passphrase = network_passphrase

    # -- decision only (no chain interaction) ----------------------------
    def check(self, intent: PaymentIntent) -> dict:
        recalled = self.store.recall(intent.destination, intent.asset_code)
        decision, reasons = evaluate(
            intent, self.policy, recalled,
            day_spent=self.store.day_spent(intent.asset_code),
            known_destination=self.store.known_destination(intent.destination))
        receipt = self.store.issue_receipt(
            intent.destination, intent.asset_code, intent.amount,
            decision, reasons, recalled)
        return {"decision": decision, "reasons": reasons,
                "recalled_failures": recalled, "receipt": receipt}

    # -- checked payment --------------------------------------------------
    def pay(self, source_secret: str, intent: PaymentIntent,
            human_approved: bool = False) -> dict:
        """Run the guard, then sign+submit only if the decision permits.

        allow            -> submit
        warn             -> submit (warning recorded in receipt)
        require_approval -> submit only if human_approved=True
        block            -> never submit
        """
        verdict = self.check(intent)
        decision = verdict["decision"]
        if decision == "block":
            return {**verdict, "submitted": False, "tx_hash": ""}
        if decision == "require_approval" and not human_approved:
            return {**verdict, "submitted": False, "tx_hash": "",
                    "note": "Awaiting human approval; nothing was signed."}

        from stellar_sdk import Asset, Keypair, Server, TransactionBuilder

        server = Server(self.horizon_url)
        source_kp = Keypair.from_secret(source_secret)
        source_account = server.load_account(source_kp.public_key)

        if intent.asset_code == "XLM":
            asset = Asset.native()
        else:
            asset = Asset(intent.asset_code, intent.asset_issuer)

        tx = (
            TransactionBuilder(source_account, self.network_passphrase, base_fee=100)
            .add_hash_memo(memo_hash_for(verdict["receipt"]["id"]))
            .append_payment_op(intent.destination, asset, str(intent.amount))
            .set_timeout(60)
            .build()
        )
        tx.sign(source_kp)
        try:
            response = server.submit_transaction(tx)
        except Exception as exc:  # chain rejected it: remember, so repeats block
            detail = ""
            extras = getattr(exc, "extras", None)
            if extras:
                detail = str(extras.get("result_codes", extras))[:300]
            self.store.record_failure(
                intent.destination, intent.asset_code,
                f"Stellar submission failed: {exc.__class__.__name__} {detail}".strip())
            return {**verdict, "submitted": False, "tx_hash": "",
                    "error": f"{exc} {detail}".strip()}

        tx_hash = response["hash"]
        self.store.attach_tx(verdict["receipt"]["id"], tx_hash)
        self.store.record_payment(intent.destination, intent.asset_code,
                                  intent.amount, tx_hash)
        return {**verdict, "submitted": True, "tx_hash": tx_hash,
                "ledger": response.get("ledger")}

    # -- outcome memory ---------------------------------------------------
    def record_outcome(self, intent: PaymentIntent, success: bool, note: str = "") -> None:
        if not success:
            self.store.record_failure(intent.destination, intent.asset_code,
                                      note or "payment outcome reported as failed")
