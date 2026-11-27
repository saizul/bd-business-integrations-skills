#!/usr/bin/env python3
"""Validate and normalise Bangladeshi mobile numbers (+880 1X XXXX XXXX).

Accepts what customers actually type: 01712-345678, +88 017 1234 5678, 8801712345678,
0088 01712345678, Bangla digits (০১৭১২৩৪৫৬৭৮), spaces, dots, dashes, brackets.
Outputs E.164 (+8801712345678), the 11-digit national form (01712345678) and the
operator that originally owned the prefix.

Operator by prefix is only a hint: with Mobile Number Portability (MNP, launched in
Bangladesh in 2018) a number can move to another operator while keeping its prefix.

Examples:
  bd_phone.py "+88 01712-345678" ০১৮১২৩৪৫৬৭৮ 01512345678
  bd_phone.py --csv customers.csv --column phone --out customers-clean.csv
  bd_phone.py 01112345678 --json

Exit codes: 0 = all valid, 1 = at least one invalid number, 2 = input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
OPERATORS = {
    "013": "Grameenphone",
    "017": "Grameenphone",
    "014": "Banglalink",
    "019": "Banglalink",
    "016": "Robi (Airtel brand)",
    "018": "Robi",
    "015": "Teletalk",
}
NATIONAL_RE = re.compile(r"^01\d{9}$")
STRIP_RE = re.compile("[\\s\\-.()\u200b\u200c\u200d/]")


def normalize(raw: str) -> dict:
    """Return a dict with valid, e164, national, operator and reason."""
    text = STRIP_RE.sub("", str(raw).translate(BN_DIGITS))
    result = {"input": raw, "valid": False, "e164": None, "national": None, "operator": None, "reason": None}
    if not text:
        result["reason"] = "empty"
        return result
    plus = text.startswith("+")
    digits = text.lstrip("+")
    if not digits.isdigit():
        result["reason"] = "contains characters other than digits"
        return result
    if digits.startswith("00"):
        digits = digits[2:]
        plus = True
    national = None
    if digits.startswith("880"):
        # "+880 1712..." and the common local form "+88 01712..." both land here.
        rest = digits[3:]
        if len(rest) == 10 and rest.startswith("1"):
            national = "0" + rest
        elif len(rest) == 11 and rest.startswith("01"):
            national = rest  # "+880 01712..." - extra trunk zero
    elif not plus and len(digits) == 11 and digits.startswith("01"):
        national = digits
    elif not plus and len(digits) == 10 and digits.startswith("1"):
        national = "0" + digits
    if national is None:
        if plus and not digits.startswith("88"):
            result["reason"] = "not a Bangladesh (+880) number"
        elif digits.startswith("8802") or (digits.startswith("0") and not digits.startswith("01")):
            result["reason"] = "looks like a landline or short number, not a mobile"
        else:
            result["reason"] = f"wrong length or prefix ({len(digits)} digits)"
        return result
    if not NATIONAL_RE.match(national):
        result["reason"] = "not an 11-digit 01XXXXXXXXX number"
        return result
    prefix = national[:3]
    if prefix not in OPERATORS:
        result["reason"] = f"prefix {prefix} is not an assigned mobile operator prefix"
        return result
    result.update(
        valid=True,
        e164="+88" + national,
        national=national,
        operator=OPERATORS[prefix],
    )
    return result


def run_csv(path: str, column: str, out_path: str | None) -> tuple[list[dict], int]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None or column not in reader.fieldnames:
            raise ValueError(f"column {column!r} not found in {path}")
        rows = list(reader)
        fields = list(reader.fieldnames)
    results, seen, dupes = [], {}, 0
    for i, row in enumerate(rows, start=2):
        r = normalize(row.get(column) or "")
        r["line"] = i
        if r["valid"]:
            if r["e164"] in seen:
                r["duplicate_of_line"] = seen[r["e164"]]
                dupes += 1
            else:
                seen[r["e164"]] = i
        results.append(r)
        row[f"{column}_e164"] = r["e164"] or ""
        row[f"{column}_operator"] = r["operator"] or ""
        row[f"{column}_error"] = r["reason"] or ""
    if out_path:
        with open(out_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=[*fields, f"{column}_e164", f"{column}_operator", f"{column}_error"])
            writer.writeheader()
            writer.writerows(rows)
    return results, dupes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Validate and normalise Bangladeshi mobile numbers.",
        epilog="Exit 0 = all valid, 1 = invalid numbers found, 2 = error.",
    )
    p.add_argument("numbers", nargs="*", help="numbers to check")
    p.add_argument("--csv", help="CSV file to check instead")
    p.add_argument("--column", default="phone", help="CSV column with the number (default phone)")
    p.add_argument("--out", help="write the CSV with added _e164, _operator, _error columns")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    if not args.numbers and not args.csv:
        p.print_usage(sys.stderr)
        print("error: give numbers or --csv", file=sys.stderr)
        return 2
    dupes = 0
    try:
        if args.csv:
            results, dupes = run_csv(args.csv, args.column, args.out)
        else:
            results = [normalize(n) for n in args.numbers]
    except (OSError, ValueError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    invalid = [r for r in results if not r["valid"]]
    if args.json:
        print(
            json.dumps(
                {"total": len(results), "invalid": len(invalid), "duplicates": dupes, "results": results},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for r in results:
            where = f"line {r['line']}: " if "line" in r else ""
            if r["valid"]:
                extra = f"  (duplicate of line {r['duplicate_of_line']})" if "duplicate_of_line" in r else ""
                print(f"OK   {where}{r['input']!s} -> {r['e164']}  {r['operator']}{extra}")
            else:
                print(f"FAIL {where}{r['input']!s}: {r['reason']}")
        print(f"\n{len(results) - len(invalid)}/{len(results)} valid, {dupes} duplicate(s)")
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main())
