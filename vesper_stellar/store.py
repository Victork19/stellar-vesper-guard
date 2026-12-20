"""Persistent failure memory + signed decision receipts (SQLite, stdlib only).

Adapted from Vesper's core store: every guard decision issues an
HMAC-SHA256-signed receipt; the receipt id's hash is anchored on-chain
as the Stellar transaction memo hash, so any payment can be traced back
to the exact policy decision that allowed it.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
import uuid

SECRET = os.environ.get("VESPER_SECRET", "vesper-dev-secret-change-me").encode()


def fingerprint(destination: str, asset_code: str) -> str:
    material = json.dumps({"destination": destination, "asset": asset_code}, sort_keys=True)
    return hashlib.sha256(material.encode()).hexdigest()[:24]


def sign(payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True).encode()
    return hmac.new(SECRET, body, hashlib.sha256).hexdigest()


def memo_hash_for(receipt_id: str) -> bytes:
    """32-byte hash suitable for a Stellar memo_hash."""
    return hashlib.sha256(f"vesper-receipt:{receipt_id}".encode()).digest()


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS failures (
                id TEXT PRIMARY KEY, fingerprint TEXT, destination TEXT,
                asset_code TEXT, summary TEXT, severity TEXT, created_at REAL
            );
            CREATE TABLE IF NOT EXISTS receipts (
                id TEXT PRIMARY KEY, fingerprint TEXT, destination TEXT,
                asset_code TEXT, amount REAL, decision TEXT, reasons TEXT,
                recalled TEXT, signature TEXT, tx_hash TEXT, created_at REAL
            );
            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY, destination TEXT, asset_code TEXT,
                amount REAL, tx_hash TEXT, created_at REAL
            );
            """
        )

    # -- failure memory -------------------------------------------------
    def record_failure(self, destination: str, asset_code: str, summary: str,
                       severity: str = "high") -> dict:
        row = {"id": uuid.uuid4().hex[:12],
               "fingerprint": fingerprint(destination, asset_code),
               "destination": destination, "asset_code": asset_code,
               "summary": summary, "severity": severity, "created_at": time.time()}
        self.db.execute(
            "INSERT INTO failures VALUES (:id,:fingerprint,:destination,:asset_code,"
            ":summary,:severity,:created_at)", row)
        self.db.commit()
        return row

    def recall(self, destination: str, asset_code: str) -> list[dict]:
        fp = fingerprint(destination, asset_code)
        rows = self.db.execute(
            "SELECT * FROM failures WHERE fingerprint=? OR destination=? "
            "ORDER BY created_at DESC", (fp, destination)).fetchall()
        return [dict(r) for r in rows]

    # -- receipts -------------------------------------------------------
    def issue_receipt(self, destination: str, asset_code: str, amount: float,
                      decision: str, reasons: list[str], recalled: list[dict]) -> dict:
        fp = fingerprint(destination, asset_code)
        payload = {"fingerprint": fp, "destination": destination,
                   "asset_code": asset_code, "amount": amount,
                   "decision": decision, "reasons": reasons,
                   "recalled_failure_ids": [r["id"] for r in recalled]}
        receipt = {"id": uuid.uuid4().hex[:12], **payload,
                   "signature": sign(payload), "tx_hash": "", "created_at": time.time()}
        self.db.execute(
            "INSERT INTO receipts VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (receipt["id"], fp, destination, asset_code, amount, decision,
             json.dumps(reasons), json.dumps(payload["recalled_failure_ids"]),
             receipt["signature"], "", receipt["created_at"]))
        self.db.commit()
        return receipt

    def attach_tx(self, receipt_id: str, tx_hash: str) -> None:
        self.db.execute("UPDATE receipts SET tx_hash=? WHERE id=?", (tx_hash, receipt_id))
        self.db.commit()

    def verify_receipt(self, receipt_id: str) -> dict:
        row = self.db.execute("SELECT * FROM receipts WHERE id=?", (receipt_id,)).fetchone()
        if not row:
            return {"found": False}
        payload = {"fingerprint": row["fingerprint"], "destination": row["destination"],
                   "asset_code": row["asset_code"], "amount": row["amount"],
                   "decision": row["decision"], "reasons": json.loads(row["reasons"]),
                   "recalled_failure_ids": json.loads(row["recalled"])}
        return {"found": True,
                "valid": hmac.compare_digest(sign(payload), row["signature"]),
                "receipt": dict(row)}

    # -- payment ledger (daily cap + known destinations) -----------------
    def record_payment(self, destination: str, asset_code: str, amount: float,
                       tx_hash: str) -> None:
        self.db.execute(
            "INSERT INTO payments VALUES (?,?,?,?,?,?)",
            (uuid.uuid4().hex[:12], destination, asset_code, amount, tx_hash, time.time()))
        self.db.commit()

    def day_spent(self, asset_code: str = "XLM") -> float:
        since = time.time() - 86400
        row = self.db.execute(
            "SELECT COALESCE(SUM(amount),0) AS s FROM payments "
            "WHERE asset_code=? AND created_at>=?", (asset_code, since)).fetchone()
        return float(row["s"])

    def known_destination(self, destination: str) -> bool:
        row = self.db.execute(
            "SELECT COUNT(*) AS c FROM payments WHERE destination=?",
            (destination,)).fetchone()
        return int(row["c"]) > 0
