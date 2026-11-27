#!/usr/bin/env python3
"""Pre-flight and callback checks for a Nagad Payment Gateway (merchant checkout) integration.

Most Nagad integration failures happen before the request ever reaches Nagad: a datetime
in the wrong format or time zone, a sensitive-data JSON too large for RSA encryption, a
wrong currency code, a reused orderId, or a callback treated as proof of payment. This
script checks the *plaintext* JSON you are about to encrypt and sign (no keys needed),
and the callback query / verify response you got back. Offline, no network, no keys.

Modes:
  --sensitive FILE --step initialize|complete   plaintext sensitiveData before encryption
  --callback URL_OR_QUERY [--verify FILE]       callback redirect (+ verify API response)

Examples:
  nagad_payload_check.py --sensitive init.json --step initialize
  nagad_payload_check.py --sensitive complete.json --step complete --init-challenge "$CH" --amount 500.00
  nagad_payload_check.py --callback "$QUERY" --verify verify.json --order-id ORD1001 --amount 500 --json

Exit codes: 0 = ok, 1 = problems found, 2 = usage/input error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

DHAKA = timezone(timedelta(hours=6))  # Asia/Dhaka, no daylight saving
REQUIRED = {
    "initialize": ["merchantId", "datetime", "orderId", "challenge"],
    "complete": ["merchantId", "orderId", "currencyCode", "amount", "challenge"],
}
ORDER_ID_RE = re.compile(r"^[A-Za-z0-9]+$")


def rsa_max_plaintext(key_bits: int) -> int:
    """PKCS#1 v1.5 encryption limit: k - 11 bytes."""
    return key_bits // 8 - 11


def finding(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def to_decimal(value) -> Decimal | None:
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, TypeError):
        return None
    return d if d.is_finite() else None


def check_sensitive(
    data: dict,
    step: str,
    now: datetime | None = None,
    key_bits: int = 2048,
    init_challenge: str | None = None,
    amount: str | None = None,
    max_skew_minutes: int = 5,
) -> list[dict]:
    out: list[dict] = []
    for key in REQUIRED[step]:
        if key not in data or data[key] in (None, ""):
            out.append(finding("sensitive.missing", "error", f"missing '{key}' for {step}"))
    for key, val in data.items():
        if not isinstance(val, str):
            out.append(finding("sensitive.type", "warning", f"'{key}' is {type(val).__name__}; send strings"))

    mid = str(data.get("merchantId", ""))
    if mid and not mid.isdigit():
        out.append(finding("merchant_id.format", "warning", "merchantId is usually numeric; check your Nagad sheet"))
    oid = str(data.get("orderId", ""))
    if oid and not ORDER_ID_RE.match(oid):
        out.append(
            finding("order_id.format", "warning", "orderId has non-alphanumeric characters; keep it [A-Za-z0-9]")
        )
    if len(oid) > 20:
        out.append(finding("order_id.length", "warning", f"orderId is {len(oid)} chars; keep it short (<= 20)"))

    ch = str(data.get("challenge", ""))
    if ch and len(ch) < 16:
        out.append(finding("challenge.weak", "warning", "challenge should be a random string of 16+ chars"))
    if step == "complete" and init_challenge is not None and ch != init_challenge:
        out.append(
            finding(
                "challenge.mismatch",
                "error",
                "complete must echo the challenge returned (decrypted) by initialize",
            )
        )

    if step == "initialize" and data.get("datetime"):
        try:
            dt = datetime.strptime(str(data["datetime"]), "%Y%m%d%H%M%S").replace(tzinfo=DHAKA)
        except ValueError:
            out.append(finding("datetime.format", "error", "datetime must be yyyyMMddHHmmss (Asia/Dhaka time)"))
        else:
            ref = (now or datetime.now(timezone.utc)).astimezone(DHAKA)
            skew = abs((dt - ref).total_seconds()) / 60
            if skew > max_skew_minutes:
                hint = " (looks like UTC instead of Asia/Dhaka)" if abs(skew - 360) < max_skew_minutes else ""
                out.append(
                    finding(
                        "datetime.skew",
                        "error",
                        f"datetime is {skew:.0f} min away from Dhaka time{hint}",
                    )
                )

    if step == "complete":
        cc = str(data.get("currencyCode", ""))
        if cc and cc != "050":
            out.append(finding("currency.code", "error", f"currencyCode {cc!r}; BDT is ISO 4217 numeric '050'"))
        amt_raw = data.get("amount")
        amt = to_decimal(amt_raw)
        if amt_raw not in (None, ""):
            if amt is None or amt <= 0:
                out.append(finding("amount.invalid", "error", f"amount {amt_raw!r} is not a positive number"))
            elif amt.as_tuple().exponent < -2:
                out.append(finding("amount.decimals", "error", "amount has more than 2 decimal places"))
            if amount is not None and amt is not None and to_decimal(amount) != amt:
                out.append(finding("amount.mismatch", "error", f"amount {amt} differs from order {amount}"))

    size = len(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    limit = rsa_max_plaintext(key_bits)
    if size > limit:
        out.append(
            finding(
                "rsa.too_large",
                "error",
                f"compact JSON is {size} bytes; RSA-{key_bits} PKCS#1 v1.5 can encrypt at most {limit}",
            )
        )
    return out


def parse_query(value: str) -> dict:
    value = value.strip()
    query = urlsplit(value).query if "://" in value else value.lstrip("?")
    return {k: v[0] for k, v in parse_qs(query, keep_blank_values=True).items()}


def check_callback(cb: dict, verify: dict | None, order_id: str | None, amount: str | None) -> list[dict]:
    out: list[dict] = []
    status = cb.get("status", "")
    if status != "Success":
        out.append(finding("callback.status", "error", f"callback status {status!r}: do not fulfil"))
    if not cb.get("payment_ref_id"):
        out.append(finding("callback.payment_ref_id", "error", "callback has no payment_ref_id"))
    if order_id is not None and cb.get("order_id") != order_id:
        out.append(finding("callback.order_id", "error", f"order_id {cb.get('order_id')!r} != {order_id!r}"))
    if verify is None:
        out.append(
            finding(
                "verify.missing",
                "error" if status == "Success" else "info",
                "call the verify payment API with payment_ref_id; the redirect alone is not proof",
            )
        )
        return out
    vstatus = verify.get("status")
    if vstatus != "Success":
        out.append(finding("verify.status", "error", f"verify status {vstatus!r}, expected 'Success'"))
    vref = verify.get("paymentRefId")
    if vref and cb.get("payment_ref_id") and vref != cb["payment_ref_id"]:
        out.append(finding("verify.payment_ref_id", "error", "verify paymentRefId differs from callback"))
    voi = verify.get("orderId")
    if order_id is not None and voi is not None and str(voi) != order_id:
        out.append(finding("verify.order_id", "error", f"verify orderId {voi!r} != {order_id!r}"))
    if amount is not None:
        got = to_decimal(verify.get("amount"))
        if got is None:
            out.append(finding("verify.amount", "error", "verify response has no numeric amount"))
        elif got != to_decimal(amount):
            out.append(finding("verify.amount", "error", f"paid {got}, order total {amount}"))
    return out


def load_json(path: str) -> dict:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Check Nagad sensitiveData before encryption, and callbacks/verify responses (offline).",
        epilog="Exit 0 = ok, 1 = problems, 2 = error. Never pass private keys to this script; it needs none.",
    )
    p.add_argument("--sensitive", help="plaintext sensitiveData JSON (before RSA encryption), or - for stdin")
    p.add_argument("--step", choices=sorted(REQUIRED), help="which call the sensitiveData is for")
    p.add_argument("--init-challenge", help="challenge decrypted from the initialize response (complete step)")
    p.add_argument("--key-bits", type=int, default=2048, help="Nagad public key size (default 2048)")
    p.add_argument("--now", help="reference time ISO 8601 for the skew check (default: now)")
    p.add_argument("--callback", help="callback URL or query string")
    p.add_argument("--verify", help="verify payment API response JSON")
    p.add_argument("--order-id", help="expected orderId")
    p.add_argument("--amount", help="expected amount")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    if not args.sensitive and not args.callback:
        p.print_usage(sys.stderr)
        print("error: give --sensitive (with --step) or --callback", file=sys.stderr)
        return 2
    if args.sensitive and not args.step:
        print("error: --sensitive needs --step initialize|complete", file=sys.stderr)
        return 2
    try:
        now = datetime.fromisoformat(args.now) if args.now else None
        if now is not None and now.tzinfo is None:
            now = now.replace(tzinfo=DHAKA)
        findings: list[dict] = []
        if args.sensitive:
            findings += check_sensitive(
                load_json(args.sensitive), args.step, now, args.key_bits, args.init_challenge, args.amount
            )
        if args.callback:
            verify = load_json(args.verify) if args.verify else None
            findings += check_callback(parse_query(args.callback), verify, args.order_id, args.amount)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    errors = [f for f in findings if f["severity"] == "error"]
    if args.json:
        print(json.dumps({"ok": not errors, "findings": findings}, indent=2))
    else:
        for f in findings:
            print(f"[{f['severity'].upper()}] {f['code']}: {f['message']}")
        print("\nOK" if not errors else f"\n{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
