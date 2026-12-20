# Run instructions (for judges)

```bash
pip install -r requirements.txt
python -m unittest discover tests   # offline, 9 tests, no network needed
python demo_testnet.py               # live Stellar testnet demo
```

- No secrets or env vars required. Optional: `VESPER_SECRET` sets the
  receipt-signing key (a dev default is used otherwise).
- The demo needs internet access to `friendbot.stellar.org` and
  `horizon-testnet.stellar.org`. Friendbot occasionally rate-limits;
  the script retries automatically. Runtime ~30–60 seconds.
- Expected output ends with `DEMO RESULT: PASS` and writes
  `demo_output.json` with the fresh testnet accounts and tx hashes.
- Pre-recorded proof from the author's run is in `demo_output.json`
  (committed) and the README's "Live testnet proof" table.
