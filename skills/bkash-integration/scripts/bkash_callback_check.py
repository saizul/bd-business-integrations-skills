#!/usr/bin/env python3
"""Check a bKash Tokenized Checkout callback + execute/query response against your order.

The callback redirect (``?paymentID=...&status=success``) proves nothing on its own:
anyone can open that URL. Payment is confirmed only by the server-to-server Execute
Payment (or Query Payment) response. This script cross-checks the three pieces you have
on your server - callback query, bKash response JSON, your order - and reports every
mismatch before you mark the order as paid. Offline: no network calls, no credentials.

Examples:
  bkash_callback_check.py --callback 'https://shop.example.com/bkash/cb?paymentID=TR0011x&status=success' \
      --response execute.json --invoice INV-1001 --amount 1250.00
  bkash_callback_check.py --callback 'paymentID=TR0011x&status=cancel' --order order.json --json

Exit codes: 0 = safe to fulfil, 1 = problems found (do not fulfil), 2 = usage/input error.
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

CALLBACK_STATUSES = {"success", "failure", "cancel"}


def parse_callback(value: str) -> dict:
    """Accept a full URL, a query string with or without '?', and return single values."""
    value = value.strip()
    query = urlsplit(value).query if "://" in value else value.lstrip("?")
    return {k: v[0] for k, v in parse_qs(query, keep_blank_values=True).items()}


def to_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        d = Decimal(str(value).replace(",", "").strip())
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def finding(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def check(
    callback: dict | None,
    response: dict | None,
    order: dict,
    seen_trx: set[str] | None = None,
) -> list[dict]:
    """Return findings; an empty list means every check passed."""
    out: list[dict] = []
    seen_trx = seen_trx or set()
    expected_amount = to_decimal(order.get("amount"))
    if expected_amount is None:
        out.append(finding("order.amount", "error", "order amount missing or not a number"))
    currency = str(order.get("currency") or "BDT").upper()
    invoice = str(order.get("invoice") or "")
    payment_id = str(order.get("payment_id") or "")

    if callback is not None:
        status = callback.get("status", "")
        cb_pid = callback.get("paymentID", "")
        if not cb_pid:
            out.append(finding("callback.payment_id", "error", "callback has no paymentID"))
        if status not in CALLBACK_STATUSES:
            out.append(finding("callback.status", "error", f"unexpected callback status {status!r}"))
        elif status != "success":
            out.append(
                finding(
                    "callback.not_success",
                    "error",
                    f"callback status is {status!r}: do not call Execute, show the failure page",
                )
            )
        if payment_id and cb_pid and cb_pid != payment_id:
            out.append(
                finding(
                    "callback.payment_id_mismatch",
                    "error",
                    "callback paymentID differs from the paymentID stored when the payment was created",
                )
            )
        payment_id = payment_id or cb_pid

    if response is None:
        if callback is not None and callback.get("status") == "success":
            out.append(
                finding(
                    "response.missing",
                    "error",
                    "no Execute/Query response given: a success callback alone is not proof of payment",
                )
            )
        return out

    status_code = str(response.get("statusCode", ""))
    if status_code and status_code != "0000":
        msg = response.get("statusMessage") or response.get("errorMessage") or ""
        out.append(finding("response.status_code", "error", f"statusCode {status_code} {msg}".strip()))
    if "errorCode" in response:
        out.append(
            finding(
                "response.error",
                "error",
                f"errorCode {response.get('errorCode')}: {response.get('errorMessage', '')}".strip(),
            )
        )
    tx_status = response.get("transactionStatus")
    if tx_status != "Completed":
        out.append(
            finding(
                "response.transaction_status",
                "error",
                f"transactionStatus is {tx_status!r}, expected 'Completed'",
            )
        )
    trx = str(response.get("trxID") or "")
    if not trx:
        out.append(finding("response.trx_id", "error", "no trxID in response"))
    elif trx in seen_trx:
        out.append(finding("response.trx_reused", "error", f"trxID {trx} was already used for another order"))
    resp_pid = str(response.get("paymentID") or "")
    if payment_id and resp_pid and resp_pid != payment_id:
        out.append(finding("response.payment_id_mismatch", "error", "response paymentID differs from callback/order"))
    if not resp_pid:
        out.append(finding("response.payment_id", "warning", "response has no paymentID"))

    got_amount = to_decimal(response.get("amount"))
    if got_amount is None:
        out.append(finding("response.amount", "error", "response amount missing or not a number"))
    elif expected_amount is not None and got_amount != expected_amount:
        out.append(
            finding(
                "amount.mismatch",
                "error",
                f"paid {got_amount} but order total is {expected_amount}",
            )
        )
    resp_currency = str(response.get("currency") or "").upper()
    if resp_currency and resp_currency != currency:
        out.append(finding("currency.mismatch", "error", f"currency {resp_currency}, expected {currency}"))
    # Execute returns merchantInvoiceNumber; some Query responses name it merchantInvoice.
    resp_invoice = str(response.get("merchantInvoiceNumber") or response.get("merchantInvoice") or "")
    if invoice and resp_invoice != invoice:
        out.append(
            finding(
                "invoice.mismatch",
                "error",
                f"merchantInvoiceNumber {resp_invoice!r} does not match order {invoice!r}",
            )
        )
    intent = response.get("intent")
    if intent and intent != "sale":
        out.append(
            finding(
                "response.intent",
                "warning",
                f"intent is {intent!r}: an authorization must be captured before fulfilment",
            )
        )
    return out


def load_json(path: str) -> dict:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Cross-check a bKash callback and Execute/Query response against an order (offline).",
        epilog="Exit 0 = safe to fulfil, 1 = problems (do not fulfil), 2 = error.",
    )
    p.add_argument("--callback", help="callback URL or query string (paymentID, status)")
    p.add_argument("--response", help="Execute or Query Payment response JSON file, or - for stdin")
    p.add_argument("--order", help="order JSON with invoice, amount, currency, payment_id")
    p.add_argument("--invoice", help="expected merchantInvoiceNumber (overrides --order)")
    p.add_argument("--amount", help="expected amount, e.g. 1250.00 (overrides --order)")
    p.add_argument("--currency", help="expected currency (default BDT)")
    p.add_argument("--payment-id", help="paymentID stored when you called Create Payment")
    p.add_argument("--seen-trx", help="file with one already-used trxID per line (replay check)")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)

    if not args.callback and not args.response:
        p.print_usage(sys.stderr)
        print("error: give --callback and/or --response", file=sys.stderr)
        return 2
    try:
        order = load_json(args.order) if args.order else {}
        response = load_json(args.response) if args.response else None
        seen = set()
        if args.seen_trx:
            seen = {ln.strip() for ln in Path(args.seen_trx).read_text(encoding="utf-8").splitlines() if ln.strip()}
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for key, val in (
        ("invoice", args.invoice),
        ("amount", args.amount),
        ("currency", args.currency),
        ("payment_id", args.payment_id),
    ):
        if val is not None:
            order[key] = val
    callback = parse_callback(args.callback) if args.callback else None
    findings = check(callback, response, order, seen)
    errors = [f for f in findings if f["severity"] == "error"]
    verdict = "DO NOT FULFIL" if errors else "OK to mark paid"
    if args.json:
        print(json.dumps({"ok": not errors, "verdict": verdict, "findings": findings}, indent=2))
    else:
        for f in findings:
            print(f"[{f['severity'].upper()}] {f['code']}: {f['message']}")
        trx = (response or {}).get("trxID", "-")
        print(f"\n{verdict} (trxID {trx})")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
