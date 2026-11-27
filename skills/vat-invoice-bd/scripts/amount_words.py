#!/usr/bin/env python3
"""Write a Taka amount in words (Bangla and English) using lakh/crore, for invoices and cheques.

  1250.50  -> এক হাজার দুই শত পঞ্চাশ টাকা পঞ্চাশ পয়সা মাত্র
           -> One Thousand Two Hundred Fifty Taka and Fifty Paisa Only
  12345678 -> এক কোটি তেইশ লক্ষ পঁয়তাল্লিশ হাজার ছয় শত আটাত্তর টাকা মাত্র

Also formats the figure with South Asian grouping (12,34,567.00) in ASCII or Bangla
digits. Bangla spellings follow common formal usage; some words have accepted variants
(e.g. ষোলো/ষোল, উনিশ/ঊনিশ, শত/শো) - use --hundred sho for the colloquial "শো".

Examples:
  amount_words.py 1250.50
  amount_words.py "১,২৫,০০০" --json
  amount_words.py 99.999 --lang en

Exit codes: 0 = ok, 2 = invalid amount.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

BN_0_99 = (
    "শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় "
    "দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ "
    "বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আঠাশ ঊনত্রিশ "
    "ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ "
    "চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ "
    "পঞ্চাশ একান্ন বাহান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন ঊনষাট "
    "ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি ঊনসত্তর "
    "সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর ঊনআশি "
    "আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি অষ্টাশি ঊননব্বই "
    "নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই"
).split()
EN_0_19 = (
    "Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen "
    "Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen"
).split()
EN_TENS = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()
BN_DIGITS = "০১২৩৪৫৬৭৮৯"
TO_ASCII = str.maketrans(BN_DIGITS, "0123456789")
TO_BN = str.maketrans("0123456789", BN_DIGITS)
CURRENCY_RE = re.compile(r"(?i)(tk\.?|bdt|taka|৳|টাকা)")


def _en_0_99(n: int) -> str:
    if n < 20:
        return EN_0_19[n]
    tens, ones = divmod(n, 10)
    return EN_TENS[tens] + (f"-{EN_0_19[ones]}" if ones else "")


def _split_indian(n: int) -> tuple[int, int, int, int, int]:
    """crore (unbounded), lakh, thousand, hundred, rest (0-99)."""
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    hundred, rest = divmod(n, 100)
    return crore, lakh, thousand, hundred, rest


def bn_words(n: int, hundred_word: str = "শত") -> str:
    if n < 0:
        raise ValueError("negative")
    if n == 0:
        return BN_0_99[0]
    crore, lakh, thousand, hundred, rest = _split_indian(n)
    parts = []
    if crore:
        parts.append(f"{bn_words(crore, hundred_word)} কোটি")
    if lakh:
        parts.append(f"{BN_0_99[lakh]} লক্ষ")
    if thousand:
        parts.append(f"{BN_0_99[thousand]} হাজার")
    if hundred:
        parts.append(f"{BN_0_99[hundred]} {hundred_word}")
    if rest:
        parts.append(BN_0_99[rest])
    return " ".join(parts)


def en_words(n: int) -> str:
    if n < 0:
        raise ValueError("negative")
    if n == 0:
        return "Zero"
    crore, lakh, thousand, hundred, rest = _split_indian(n)
    parts = []
    if crore:
        parts.append(f"{en_words(crore)} Crore")
    if lakh:
        parts.append(f"{_en_0_99(lakh)} Lakh")
    if thousand:
        parts.append(f"{_en_0_99(thousand)} Thousand")
    if hundred:
        parts.append(f"{EN_0_19[hundred]} Hundred")
    if rest:
        parts.append(_en_0_99(rest))
    return " ".join(parts)


def parse_amount(text: str) -> Decimal:
    clean = CURRENCY_RE.sub("", str(text).translate(TO_ASCII)).replace(",", "").strip()
    try:
        value = Decimal(clean)
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {text!r}") from exc
    if not value.is_finite() or value < 0:
        raise ValueError(f"amount must be a non-negative number: {text!r}")
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def group_indian(value: Decimal) -> str:
    """12345678.5 -> '1,23,45,678.50'."""
    taka, paisa = divmod(int(value * 100), 100)
    s = str(taka)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join([*groups, tail])
    return f"{s}.{paisa:02d}"


def amount_in_words(value: Decimal, hundred_word: str = "শত") -> dict:
    taka, paisa = divmod(int(value * 100), 100)
    bn = f"{bn_words(taka, hundred_word)} টাকা"
    en = f"{en_words(taka)} Taka"
    if paisa:
        bn += f" {BN_0_99[paisa]} পয়সা"
        en += f" and {_en_0_99(paisa)} Paisa"
    figure = group_indian(value)
    return {
        "amount": f"{value:.2f}",
        "figure": figure,
        "figure_bn": figure.translate(TO_BN),
        "bn": bn + " মাত্র",
        "en": en + " Only",
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Taka amount in words (Bangla/English, lakh-crore) and grouped figures.",
        epilog="Exit 0 = ok, 2 = invalid amount.",
    )
    p.add_argument("amounts", nargs="+", help="amounts, e.g. 1250.50 or ১,২৫,০০০")
    p.add_argument("--lang", choices=["bn", "en", "both"], default="both", help="output language (default both)")
    p.add_argument("--hundred", choices=["shot", "sho"], default="shot", help="'শত' (formal, default) or 'শো'")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    hundred_word = "শত" if args.hundred == "shot" else "শো"
    results = []
    for raw in args.amounts:
        try:
            results.append(amount_in_words(parse_amount(raw), hundred_word))
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], ensure_ascii=False, indent=2))
        return 0
    for r in results:
        print(f"{r['figure']} / {r['figure_bn']}")
        if args.lang in ("bn", "both"):
            print(f"  {r['bn']}")
        if args.lang in ("en", "both"):
            print(f"  {r['en']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
