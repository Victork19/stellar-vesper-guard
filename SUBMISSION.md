# DoraHacks submission draft — Stellar Hacks: Full Orbit

**Project name:** Vesper Stellar Guard

**Tagline:** Pre-signing guardrails for agent payments on Stellar — policy
checks, failure memory and signed receipts before any agent payment is signed.

**Description (paste-ready):**

2026 gave Stellar agents wallets: x402 and MPP payments are live on
mainnet. But an agent with a signing key can pay the wrong address,
exceed its budget, or pay a merchant that already failed to deliver —
and every one of those payments is final.

Vesper Stellar Guard is the safety layer between an agent and its key.
Every payment intent is evaluated before signing: asset and destination
allowlists, per-payment and daily caps, memo attribution, first-payment
warnings, and persistent failure memory — a destination that previously
failed is blocked, even in a fresh session. Each decision produces an
HMAC-signed receipt, and allowed payments anchor that receipt's hash
on-chain as the transaction memo hash, so any payment can be traced back
to the exact policy decision that permitted it. Blocked payments are
never signed; over-cap payments wait for human approval.

Working product: 9 passing unit tests and a live testnet demo (five
scenarios: warn→submitted, allow→submitted, over-cap→held, retry after
non-delivery→blocked, receipt verification). Testnet transactions:
6288d73d592993520425c5e8e0fd2771346d1716b4983ba8f658d8cdee40a5a5 and
3a4c9d501bfc4f3a9a8c16082adee5ff2ced70aed79c8bfea9b185a389dadbcf.
Agent account GAYMG7TXH4E7RSL3PRKHW5KSMDTJHFR6FOBNSOWZZZRHSXGYJJTBLOAS.

Who it's for: anyone deploying payment agents on Stellar — x402 sellers
and buyers, agent frameworks, and businesses giving agents budgets.
Next: a Soroban policy contract enforcing caps on-chain, USDC
path-payments, and a receipt explorer.

**Links:** [GitHub repo URL — Victor to add] · Demo video optional.

**Victor-only steps to submit:**
1. Push this folder to a public GitHub repo (e.g. `Victork19/vesper-stellar-guard`) — needs the GitHub sign-in already pending.
2. Create a DoraHacks account, register for Stellar Hacks: Full Orbit, submit before **29 Dec 2026, 20:00 UTC** with the repo link + tx hashes above.
3. Optional: 60-second screen recording of `demo_testnet.py` running.
