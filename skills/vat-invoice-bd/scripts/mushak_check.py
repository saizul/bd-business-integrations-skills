#!/usr/bin/env python3
"""Check a Mushak-6.3 style tax invoice (JSON) and BIN formats before it is printed or sent.

Checks:
  * seller and buyer blocks, invoice number, issue date and time, line items present
  * BIN format (13 digits, usually written 000000000-0000); 11-digit legacy BINs flagged
  * per line: value = quantity x unit price, SD = value x SD rate,
    VAT = (value + SD) x VAT rate, line total = value + SD + VAT
  * invoice totals equal the sum of the lines
  * VAT rates outside the commonly used set (0, 5, 7.5, 10, 15) are flagged for review

This is a format and arithmetic check, not legal advice. Field requirements, rates and
the treatment of specific goods/services come from the VAT and SD Act 2012, VAT and SD
Rules 2016 and yearly Finance Acts; confirm with NBR (nbr.gov.bd, vat.gov.bd) or a VAT
consultant. A BIN with a valid format can still be unregistered: verify it on the NBR
portal.

Examples:
  mushak_check.py invoice.json
  mushak_check.py invoice.json --json --tolerance 0.01
  mushak_check.py --bin 000123456-0101 12345678901

Exit codes: 0 = ok, 1 = problems found, 2 = input error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

COMMON_VAT_RATES = {Decimal("0"), Decimal("5"), Decimal("7.5"), Decimal("10"), Decimal("15")}
TWO = Decimal("0.01")
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def check_bin(value: str) -> dict:
    raw = str(value)
    digits = re.sub(r"[\s\-]", "", raw.translate(BN_DIGITS))
    out = {"input": raw, "valid": False, "normalized": None, "reason": None}
    if not digits:
        out["reason"] = "empty"
    elif not digits.isdigit():
        out["reason"] = "BIN must contain only digits (and an optional dash)"
    elif set(digits) == {"0"}:
        out["reason"] = "all zeros is a placeholder, not a BIN"
    elif len(digits) == 13:
        out.update(valid=True, normalized=f"{digits[:9]}-{digits[9:]}")
    elif len(digits) == 11:
        out["reason"] = "11 digits looks like a pre-2019 BIN; current BINs have 13 digits (re-registration)"
    else:
        out["reason"] = f"{len(digits)} digits; a BIN has 13 digits"
    return out


def dec(value, field: str, problems: list, where: str) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        d = Decimal(str(value).replace(",", "").translate(BN_DIGITS))
    except InvalidOperation:
        problems.append(problem("number", "error", f"{where}: {field} {value!r} is not a number"))
        return None
    return d if d.is_finite() else None


def money(d: Decimal) -> Decimal:
    return d.quantize(TWO, rounding=ROUND_HALF_UP)


def problem(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def check_invoice(inv: dict, tolerance: Decimal = TWO) -> tuple[list[dict], dict]:
    out: list[dict] = []
    seller = inv.get("seller") or {}
    buyer = inv.get("buyer") or {}
    for field in ("name", "bin", "address"):
        if not seller.get(field):
            out.append(problem("seller.missing", "error", f"seller {field} is required"))
    if seller.get("bin"):
        b = check_bin(seller["bin"])
        if not b["valid"]:
            out.append(problem("seller.bin", "error", f"seller BIN {b['input']!r}: {b['reason']}"))
    for field in ("name", "address"):
        if not buyer.get(field):
            out.append(problem("buyer.missing", "warning", f"buyer {field} is missing"))
    if buyer.get("bin"):
        b = check_bin(buyer["bin"])
        if not b["valid"]:
            out.append(problem("buyer.bin", "error", f"buyer BIN {b['input']!r}: {b['reason']}"))
    elif buyer.get("registered"):
        out.append(problem("buyer.bin_missing", "error", "buyer is VAT-registered but no buyer BIN is given"))
    if not inv.get("invoice_no"):
        out.append(problem("invoice.number", "error", "invoice_no (serial number) is required"))
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(inv.get("issue_date", ""))):
        out.append(problem("invoice.date", "error", "issue_date must be YYYY-MM-DD"))
    if not re.match(r"^\d{2}:\d{2}(:\d{2})?$", str(inv.get("issue_time", ""))):
        out.append(problem("invoice.time", "error", "issue_time (HH:MM) is required on the tax invoice"))
    delivery = inv.get("delivery") or {}
    if inv.get("supply_type", "goods") == "goods" and delivery and not delivery.get("vehicle"):
        out.append(problem("delivery.vehicle", "info", "goods delivered by vehicle: record vehicle type and number"))

    items = inv.get("items") or []
    if not items:
        out.append(problem("items.missing", "error", "invoice has no line items"))
    sums = {k: Decimal(0) for k in ("value", "sd", "vat", "total")}
    for i, item in enumerate(items, 1):
        where = f"line {i}"
        for field in ("description", "unit"):
            if not item.get(field):
                out.append(problem("item.missing", "error", f"{where}: {field} is required"))
        qty = dec(item.get("quantity"), "quantity", out, where)
        price = dec(item.get("unit_price"), "unit_price", out, where)
        sd_rate = dec(item.get("sd_rate", 0), "sd_rate", out, where) or Decimal(0)
        vat_rate = dec(item.get("vat_rate"), "vat_rate", out, where)
        if qty is None or price is None:
            out.append(problem("item.missing", "error", f"{where}: quantity and unit_price are required"))
            continue
        if vat_rate is None:
            out.append(
                problem("item.vat_rate", "error", f"{where}: vat_rate is required (use 0 for exempt/zero-rated)")
            )
            vat_rate = Decimal(0)
        elif vat_rate not in COMMON_VAT_RATES:
            out.append(
                problem("item.vat_rate_unusual", "warning", f"{where}: VAT rate {vat_rate}% - confirm it for this item")
            )
        value = money(qty * price)
        sd = money(value * sd_rate / 100)
        vat = money((value + sd) * vat_rate / 100)
        total = value + sd + vat
        for field, expected in (("value", value), ("sd_amount", sd), ("vat_amount", vat), ("total", total)):
            given = dec(item.get(field), field, out, where)
            if given is not None and abs(given - expected) > tolerance:
                hint = " (VAT is charged on value + SD)" if field == "vat_amount" and sd else ""
                out.append(problem("item.math", "error", f"{where}: {field} {given} but expected {expected}{hint}"))
        sums["value"] += value
        sums["sd"] += sd
        sums["vat"] += vat
        sums["total"] += total

    totals = inv.get("totals") or {}
    for field, key in (("value", "value"), ("sd", "sd"), ("vat", "vat"), ("grand_total", "total")):
        given = dec(totals.get(field), field, out, "totals")
        if given is None:
            out.append(problem("totals.missing", "warning", f"totals.{field} is missing"))
        elif abs(given - sums[key]) > tolerance:
            out.append(problem("totals.math", "error", f"totals.{field} {given} but lines add up to {sums[key]}"))
    if not (inv.get("authorized_person") or {}).get("name"):
        out.append(problem("signatory.missing", "warning", "name/designation of the authorised person is missing"))
    computed = {k: str(v) for k, v in sums.items()}
    return out, computed


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Check a Mushak-6.3 style invoice JSON (fields, BIN, SD/VAT math) or BIN formats.",
        epilog="Exit 0 = ok, 1 = problems, 2 = error. Format/arithmetic check only; confirm rules with NBR.",
    )
    p.add_argument("invoice", nargs="?", help="invoice JSON file, or - for stdin")
    p.add_argument("--bin", nargs="+", metavar="BIN", help="only validate these BIN values")
    p.add_argument("--tolerance", default="0.01", help="allowed rounding difference in Taka (default 0.01)")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)

    if args.bin:
        results = [check_bin(b) for b in args.bin]
        bad = [r for r in results if not r["valid"]]
        if args.json:
            print(json.dumps({"ok": not bad, "results": results}, indent=2))
        else:
            for r in results:
                print(f"OK   {r['input']} -> {r['normalized']}" if r["valid"] else f"FAIL {r['input']}: {r['reason']}")
        return 1 if bad else 0
    if not args.invoice:
        p.print_usage(sys.stderr)
        print("error: give an invoice JSON or --bin", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if args.invoice == "-" else Path(args.invoice).read_text(encoding="utf-8")
        inv = json.loads(text)
        if not isinstance(inv, dict):
            raise ValueError("expected a JSON object")
        tolerance = Decimal(args.tolerance)
    except (OSError, ValueError, InvalidOperation) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    problems, computed = check_invoice(inv, tolerance)
    errors = [x for x in problems if x["severity"] == "error"]
    if args.json:
        print(json.dumps({"ok": not errors, "problems": problems, "computed_totals": computed}, indent=2))
    else:
        for x in problems:
            print(f"[{x['severity'].upper()}] {x['code']}: {x['message']}")
        print(
            f"\nComputed: value {computed['value']}, SD {computed['sd']}, VAT {computed['vat']}, "
            f"total {computed['total']} -> {'OK' if not errors else f'{len(errors)} error(s)'}"
        )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
