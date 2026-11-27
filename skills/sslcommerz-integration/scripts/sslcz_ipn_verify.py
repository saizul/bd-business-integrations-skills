#!/usr/bin/env python3
"""Verify an SSLCommerz IPN / success POST: verify_sign hash, status, tran_id, amount, risk.

Hash algorithm (as implemented in the official SSLCommerz PHP library,
SslCommerzNotification::SSLCOMMERZ_hash_verify):

  1. split verify_key on "," -> list of field names
  2. take those fields from the POST (only the ones present)
  3. add store_passwd = md5(your store password)
  4. sort by key, join as key=value with "&"
  5. md5(that string) must equal verify_sign

A valid hash only proves the POST was built by someone who knows your store password.
You must still call the Order Validation API with val_id (server to server) before
fulfilling; pass its JSON with --validation to check it too.

The store password is read from an environment variable (default SSLCZ_STORE_PASSWD) and
is never printed. Offline: no network calls.

Examples:
  SSLCZ_STORE_PASSWD=... sslcz_ipn_verify.py ipn.txt --tran-id ORD-1001 --amount 1500.00
  sslcz_ipn_verify.py ipn.json --validation validation.json --tran-id ORD-1001 --amount 1500 --json
  SSLCZ_STORE_PASSWD=... sslcz_ipn_verify.py payload.json --sign   # build a test IPN (sandbox only)

Exit codes: 0 = verified, 1 = problems (do not fulfil), 2 = usage/input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

OK_STATUSES = {"VALID", "VALIDATED"}
DEFAULT_SIGNED_FIELDS = [
    "amount",
    "bank_tran_id",
    "base_fair",
    "card_brand",
    "card_issuer",
    "card_issuer_country",
    "card_issuer_country_code",
    "card_no",
    "card_type",
    "currency",
    "currency_amount",
    "currency_rate",
    "currency_type",
    "risk_level",
    "risk_title",
    "status",
    "store_amount",
    "store_id",
    "tran_date",
    "tran_id",
    "val_id",
    "value_a",
    "value_b",
    "value_c",
    "value_d",
]


def md5_hex(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()  # noqa: S324 - algorithm defined by SSLCommerz


def hash_string(data: dict, store_passwd: str) -> str | None:
    """Return the string SSLCommerz hashes, or None when verify_key is missing."""
    verify_key = data.get("verify_key")
    if not verify_key:
        return None
    fields = {}
    for key in str(verify_key).split(","):
        if key in data:
            fields[key] = data[key]
    fields["store_passwd"] = md5_hex(store_passwd)
    return "&".join(f"{k}={fields[k]}" for k in sorted(fields))


def verify_hash(data: dict, store_passwd: str) -> bool:
    s = hash_string(data, store_passwd)
    sign = data.get("verify_sign")
    if s is None or not sign:
        return False
    return md5_hex(s) == str(sign).lower()


def sign_payload(data: dict, store_passwd: str, fields: list[str] | None = None) -> dict:
    """Add verify_key and verify_sign to a test payload (for sandbox/unit tests only)."""
    data = {k: v for k, v in data.items() if k not in ("verify_key", "verify_sign")}
    keys = [k for k in (fields or DEFAULT_SIGNED_FIELDS) if k in data]
    data["verify_key"] = ",".join(keys)
    data["verify_sign"] = md5_hex(hash_string(data, store_passwd))
    return data


def to_decimal(value) -> Decimal | None:
    try:
        d = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, TypeError):
        return None
    return d if d.is_finite() else None


def finding(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def check_fields(data: dict, source: str, tran_id: str | None, amount: str | None, currency: str) -> list[dict]:
    """Status / tran_id / amount / risk checks shared by IPN and validation responses."""
    out = []
    status = str(data.get("status", "")).upper()
    if status not in OK_STATUSES:
        out.append(finding(f"{source}.status", "error", f"status {status or '-'!r} is not VALID/VALIDATED"))
    if tran_id is not None and str(data.get("tran_id", "")) != tran_id:
        out.append(finding(f"{source}.tran_id", "error", f"tran_id {data.get('tran_id')!r} != order {tran_id!r}"))
    if amount is not None:
        want = to_decimal(amount)
        # Payments in another currency carry the original amount in currency_amount.
        ctype = str(data.get("currency_type") or data.get("currency") or "BDT").upper()
        if ctype != currency:
            out.append(finding(f"{source}.currency", "error", f"currency {ctype}, order is {currency}"))
        got_raw = data.get("currency_amount") if ctype != "BDT" and data.get("currency_amount") else data.get("amount")
        got = to_decimal(got_raw)
        if want is None:
            out.append(finding("order.amount", "error", f"order amount {amount!r} is not a number"))
        elif got is None:
            out.append(finding(f"{source}.amount", "error", "amount missing or not a number"))
        elif got != want:
            out.append(finding(f"{source}.amount", "error", f"amount {got} != order {want}"))
    risk = str(data.get("risk_level", "0"))
    if risk == "1":
        out.append(
            finding(
                f"{source}.risk",
                "warning",
                f"risk_level 1 ({data.get('risk_title', 'risky')}): hold and review before shipping",
            )
        )
    return out


def verify(
    ipn: dict | None,
    store_passwd: str | None,
    validation: dict | None,
    tran_id: str | None,
    amount: str | None,
    currency: str = "BDT",
) -> list[dict]:
    out: list[dict] = []
    if ipn is not None:
        if store_passwd is None:
            out.append(finding("ipn.hash_skipped", "error", "store password env var not set; hash not verified"))
        elif not ipn.get("verify_sign") or not ipn.get("verify_key"):
            out.append(finding("ipn.hash_missing", "error", "verify_sign / verify_key missing"))
        elif not verify_hash(ipn, store_passwd):
            out.append(finding("ipn.hash_mismatch", "error", "verify_sign does not match: forged or altered POST"))
        else:
            signed = set(str(ipn["verify_key"]).split(","))
            for must in ("amount", "tran_id", "status", "val_id"):
                if must in ipn and must not in signed:
                    out.append(finding("ipn.unsigned_field", "warning", f"'{must}' is not covered by verify_key"))
        out += check_fields(ipn, "ipn", tran_id, amount, currency)
    if validation is not None:
        out += check_fields(validation, "validation", tran_id, amount, currency)
        if ipn is not None and ipn.get("val_id") and validation.get("val_id"):
            if str(ipn["val_id"]) != str(validation["val_id"]):
                out.append(finding("validation.val_id", "error", "validation val_id differs from the IPN val_id"))
    elif ipn is not None:
        out.append(
            finding(
                "validation.missing",
                "warning",
                "no Order Validation API response given: call it with val_id before fulfilling",
            )
        )
    return out


def load_payload(path: str) -> dict:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    text = text.strip()
    if text.startswith(("{", "[")):
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        return {k: "" if v is None else str(v) for k, v in data.items()}
    return dict(parse_qsl(text, keep_blank_values=True))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Verify an SSLCommerz IPN verify_sign hash and match it to an order (offline).",
        epilog="Exit 0 = verified, 1 = problems, 2 = error. The password is read from an env var only.",
    )
    p.add_argument("ipn", nargs="?", help="IPN POST body: JSON or x-www-form-urlencoded file, or - for stdin")
    p.add_argument("--validation", help="Order Validation API JSON response to check as well")
    p.add_argument("--tran-id", help="your order's tran_id")
    p.add_argument("--amount", help="your order's amount, e.g. 1500.00")
    p.add_argument("--currency", default="BDT", help="order currency (default BDT)")
    p.add_argument("--passwd-env", default="SSLCZ_STORE_PASSWD", help="env var with the store password")
    p.add_argument("--sign", action="store_true", help="print the payload with verify_key/verify_sign added (tests)")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    if not args.ipn and not args.validation:
        p.print_usage(sys.stderr)
        print("error: give an IPN payload and/or --validation", file=sys.stderr)
        return 2
    passwd = os.environ.get(args.passwd_env)
    try:
        ipn = load_payload(args.ipn) if args.ipn else None
        validation = load_payload(args.validation) if args.validation else None
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.sign:
        if ipn is None or passwd is None:
            print(f"error: --sign needs a payload and ${args.passwd_env}", file=sys.stderr)
            return 2
        signed = sign_payload(ipn, passwd)
        print(json.dumps(signed, indent=2) if args.json else urlencode(signed))
        return 0
    findings = verify(ipn, passwd, validation, args.tran_id, args.amount, args.currency.upper())
    errors = [f for f in findings if f["severity"] == "error"]
    verdict = "DO NOT FULFIL" if errors else "verified"
    if args.json:
        print(json.dumps({"ok": not errors, "verdict": verdict, "findings": findings}, indent=2))
    else:
        for f in findings:
            print(f"[{f['severity'].upper()}] {f['code']}: {f['message']}")
        print(f"\n{verdict}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
