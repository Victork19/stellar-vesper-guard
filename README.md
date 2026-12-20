# Vesper Stellar Guard — pre-signing guardrails for agent payments on Stellar

AI agents now hold Stellar wallets and pay for APIs, data and services
(x402/MPP went live on mainnet in 2026). But nothing stops an agent from
paying the wrong address, blowing past its budget, or paying a merchant
that already failed to deliver. **Vesper Stellar Guard sits between the
agent and the signing key**: every payment intent is checked against
policy and persistent failure memory *before* anything is signed.

## How it works

1. The agent proposes a `PaymentIntent` (destination, amount, asset, memo, purpose).
2. The guard evaluates it: asset/destination allowlists, per-payment and
   daily caps, memo attribution, first-payment warnings, and **failure
   memory** — a destination that previously failed is blocked, even in a
   fresh session.
3. The decision (`allow` / `warn` / `require_approval` / `block`) is
   recorded as an **HMAC-signed receipt**. Blocked payments are never
   signed; over-cap payments wait for human approval.
4. Allowed payments are built with `stellar-sdk`, carry the receipt's
   hash as the transaction **memo hash** (so the on-chain payment traces
   back to the exact policy decision), signed, and submitted.
5. Outcomes feed back into failure memory: a merchant that takes payment
   and doesn't deliver is blocked next time.

## Live testnet proof

Run on Stellar testnet, 20 Dec 2026 (`demo_output.json`):

| Scenario | Decision | Result |
|---|---|---|
| First payment to new merchant (5 XLM) | warn | submitted — tx `6288d73d…40a5a5` |
| Second payment, known merchant (5 XLM) | allow | submitted — tx `3a4c9d50…dadbcf` |
| Over-cap payment (500 XLM) | require_approval | **not signed** |
| Retry after merchant failed to deliver | block | **not signed** (failure recalled) |
| Receipt verification | — | signature valid, memo hash anchored |

- Agent account: `GAYMG7TXH4E7RSL3PRKHW5KSMDTJHFR6FOBNSOWZZZRHSXGYJJTBLOAS`
- Merchant account: `GDFVPURPJOXEU3TGTYQ3VBYWKTHVVQFZWIMWQHFY6R7NU57FRAAYTCKT`
- Explorer: https://stellar.expert/explorer/testnet/tx/6288d73d592993520425c5e8e0fd2771346d1716b4983ba8f658d8cdee40a5a5

## How to run

```bash
pip install -r requirements.txt
python -m unittest discover tests        # 9 offline policy tests
python demo_testnet.py                    # live testnet demo (free, ~30s)
```

The demo generates fresh testnet keypairs in memory (secrets are never
written to disk), funds the agent via Friendbot, creates the merchant
account on-chain, and runs the five scenarios above.

## Layout

- `vesper_stellar/policy.py` — payment policy + decision ladder
- `vesper_stellar/store.py` — SQLite failure memory, signed receipts, payment ledger
- `vesper_stellar/guard.py` — `StellarGuard.check()` / `.pay()` (check → sign → submit)
- `tests/test_policy.py` — 9 unit tests
- `demo_testnet.py` — end-to-end testnet demo

## Roadmap

- Soroban policy contract so caps/allowlists are enforced on-chain, not just in the SDK
- USDC path-payment support + x402 facilitator integration
- Receipt explorer: paste a tx hash, see the policy decision that allowed it

Built by Victor Uko (Vesper / Dropimus). Apache-2.0.
