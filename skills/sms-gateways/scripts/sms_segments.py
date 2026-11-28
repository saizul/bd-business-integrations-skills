#!/usr/bin/env python3
"""Count SMS segments for English and Bangla messages (GSM-7 vs UCS-2).

Rules (3GPP TS 23.038 / 23.040):
  * GSM-7: 160 septets in one SMS; 153 per part when concatenated. Characters from the
    extension table (^ { } \\ [ ] ~ | EUR and form feed) cost 2 septets and are never
    split across parts.
  * UCS-2 (any character outside GSM-7, e.g. all Bangla text): 70 UTF-16 units in one
    SMS; 67 per part. Characters outside the BMP (most emoji) take 2 units and are never
    split across parts.

A single Bangla letter, a curly quote or an emoji switches the whole message to UCS-2,
which more than doubles the cost. The script lists the characters that caused it and
suggests GSM-7 replacements for common look-alikes.

Examples:
  sms_segments.py "Your OTP is 482913. Valid for 5 minutes."
  sms_segments.py --file template.txt --max-parts 2 --json
  echo "আপনার ওটিপি 482913" | sms_segments.py - --split
  sms_segments.py "Hi {name}, order {order} shipped" --var name=20 --var order=10
  sms_segments.py "প্রিয় {name}" --var name=15:bn --recipients 5000 --price-per-part 0.35

Templates: {name} and {{name}} placeholders are filled with --var NAME=LEN worst-case
filler (X, or a Bangla letter with NAME=LEN:bn) before counting. Placeholders without
--var are counted as written and reported.

Exit codes: 0 = ok, 1 = more parts than --max-parts, 2 = input error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

GSM7_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM7_EXT = set("\f^{}\\[]~|€")
LOOKALIKES = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2026": "...",
    "\u00a0": " ",
    "\u2022": "-",
    "\u09f3": "Tk",  # Bengali rupee/taka sign
    "\u200b": "",
    "\u200c": "",
    "\u200d": "",
    "\t": " ",
}
LIMITS = {"GSM-7": (160, 153), "UCS-2": (70, 67)}
PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][\w.-]*)\s*\}\}|\{([A-Za-z_][\w.-]*)\}")
FILLERS = {"gsm": "X", "bn": "\u0985"}  # X costs 1 septet; U+0985 (Bangla A) forces UCS-2


def parse_var(spec: str) -> tuple[str, int, str]:
    """Parse NAME=LEN or NAME=LEN:bn into (name, length, filler kind)."""
    name, sep, rest = spec.partition("=")
    length, _, kind = rest.partition(":")
    kind = kind or "gsm"
    if not sep or not name or not length.isdigit() or kind not in FILLERS:
        raise ValueError(f"bad --var {spec!r}; use NAME=LEN or NAME=LEN:bn")
    return name, int(length), kind


def fill_template(text: str, variables: dict[str, tuple[int, str]]) -> tuple[str, list[str]]:
    """Replace placeholders with worst-case filler; return (text, names left unfilled)."""
    missing: list[str] = []

    def sub(m: re.Match) -> str:
        name = m.group(1) or m.group(2)
        if name not in variables:
            if name not in missing:
                missing.append(name)
            return m.group(0)
        length, kind = variables[name]
        return FILLERS[kind] * length

    return PLACEHOLDER_RE.sub(sub, text), missing


def estimate_cost(parts: int, recipients: int, price: float) -> dict:
    return {
        "recipients": recipients,
        "price_per_part": price,
        "total_parts": parts * recipients,
        "total_cost": round(parts * recipients * price, 2),
    }


def is_gsm7(text: str) -> bool:
    return all(c in GSM7_BASIC or c in GSM7_EXT for c in text)


def char_cost(c: str, encoding: str) -> int:
    if encoding == "GSM-7":
        return 2 if c in GSM7_EXT else 1
    return 2 if ord(c) > 0xFFFF else 1


def split_parts(text: str, encoding: str) -> list[str]:
    single, multi = LIMITS[encoding]
    total = sum(char_cost(c, encoding) for c in text)
    if total <= single:
        return [text] if text else []
    parts, current, used = [], [], 0
    for c in text:
        cost = char_cost(c, encoding)
        if used + cost > multi:
            parts.append("".join(current))
            current, used = [], 0
        current.append(c)
        used += cost
    if current:
        parts.append("".join(current))
    return parts


def analyse(text: str) -> dict:
    encoding = "GSM-7" if is_gsm7(text) else "UCS-2"
    units = sum(char_cost(c, encoding) for c in text)
    parts = split_parts(text, encoding)
    single, multi = LIMITS[encoding]
    per_part = single if len(parts) <= 1 else multi
    last_used = sum(char_cost(c, encoding) for c in parts[-1]) if parts else 0
    offenders: dict[str, int] = {}
    if encoding == "UCS-2":
        for c in text:
            if c not in GSM7_BASIC and c not in GSM7_EXT:
                offenders[c] = offenders.get(c, 0) + 1
    suggestions = []
    for c in offenders:
        if c in LOOKALIKES:
            suggestions.append({"char": c, "name": _name(c), "replace_with": LOOKALIKES[c]})
    fixable = bool(offenders) and all(c in LOOKALIKES for c in offenders)
    result = {
        "encoding": encoding,
        "characters": len(text),
        "units": units,
        "unit_name": "septets" if encoding == "GSM-7" else "UTF-16 code units",
        "parts": len(parts),
        "per_part_limit": per_part,
        "remaining_in_last_part": (per_part - last_used) if parts else single,
        "bengali_code_points": sum(1 for c in text if 0x0980 <= ord(c) <= 0x09FF),
        "non_gsm_characters": [{"char": c, "name": _name(c), "count": n} for c, n in offenders.items()],
        "suggestions": suggestions,
    }
    if fixable:
        fixed = "".join(LOOKALIKES.get(c, c) for c in text)
        result["gsm7_alternative"] = {"text": fixed, "parts": len(split_parts(fixed, "GSM-7"))}
    return result


def _name(c: str) -> str:
    return unicodedata.name(c, f"U+{ord(c):04X}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Count SMS parts for a message (GSM-7 160/153, UCS-2 70/67).",
        epilog="Exit 0 = ok, 1 = exceeds --max-parts, 2 = input error.",
    )
    p.add_argument("text", nargs="?", help="message text, or - to read stdin")
    p.add_argument("--file", help="read the message from a UTF-8 file")
    p.add_argument("--max-parts", type=int, help="fail (exit 1) when the message needs more parts")
    p.add_argument("--split", action="store_true", help="print each part")
    p.add_argument("--keep-newline", action="store_true", help="keep a trailing newline from file/stdin")
    p.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="NAME=LEN[:bn]",
        help="fill {NAME} with LEN worst-case characters (:bn = Bangla); repeatable",
    )
    p.add_argument("--recipients", type=int, help="number of recipients for a cost estimate")
    p.add_argument("--price-per-part", type=float, help="price of one SMS part (any currency) for a cost estimate")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    try:
        variables = {name: (length, kind) for name, length, kind in map(parse_var, args.var)}
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if (args.recipients is None) != (args.price_per_part is None):
        print("error: --recipients and --price-per-part go together", file=sys.stderr)
        return 2
    if (args.recipients is not None and args.recipients < 0) or (args.price_per_part or 0) < 0:
        print("error: --recipients and --price-per-part must not be negative", file=sys.stderr)
        return 2
    try:
        if args.file:
            text = Path(args.file).read_text(encoding="utf-8")
        elif args.text == "-":
            text = sys.stdin.read()
        elif args.text is not None:
            text = args.text
        else:
            p.print_usage(sys.stderr)
            print("error: give TEXT, - or --file", file=sys.stderr)
            return 2
    except (OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if (args.file or args.text == "-") and not args.keep_newline:
        text = text.rstrip("\r\n")
    template = text
    text, unfilled = fill_template(text, variables) if variables else (text, [])
    if not variables:
        unfilled = list(dict.fromkeys(m.group(1) or m.group(2) for m in PLACEHOLDER_RE.finditer(text)))
    result = analyse(text)
    if variables:
        result["template"] = template
        result["variables"] = {k: {"length": n, "filler": kind} for k, (n, kind) in variables.items()}
    if unfilled:
        result["unfilled_placeholders"] = unfilled
    if args.recipients is not None:
        result["cost"] = estimate_cost(result["parts"], args.recipients, args.price_per_part)
    over = args.max_parts is not None and result["parts"] > args.max_parts
    if args.split:
        result["part_texts"] = split_parts(text, result["encoding"])
    if args.json:
        print(json.dumps({**result, "over_limit": over}, ensure_ascii=False, indent=2))
    else:
        print(
            f"{result['encoding']}: {result['characters']} chars, {result['units']} {result['unit_name']}, "
            f"{result['parts']} part(s), {result['remaining_in_last_part']} left in last part"
        )
        if result["bengali_code_points"]:
            print(f"Bangla text: {result['bengali_code_points']} code points (conjuncts count each part)")
        others = [d for d in result["non_gsm_characters"] if not 0x0980 <= ord(d["char"]) <= 0x09FF]
        if others:
            label = "Other non-GSM characters" if result["bengali_code_points"] else "UCS-2 because of"
            shown = ", ".join(f"{d['char']!r} {d['name']}" for d in others[:8])
            print(f"{label}: {shown}")
        for s in result["suggestions"]:
            print(f"  replace {s['char']!r} ({s['name']}) with {s['replace_with']!r}")
        if "gsm7_alternative" in result:
            print(f"With replacements: GSM-7, {result['gsm7_alternative']['parts']} part(s)")
        if variables:
            filled = ", ".join(f"{k}={n}{':bn' if kind == 'bn' else ''}" for k, (n, kind) in variables.items())
            print(f"Template filled with worst-case values: {filled}")
        if unfilled:
            print(f"Placeholders counted as written (add --var NAME=LEN): {', '.join(unfilled)}")
        if "cost" in result:
            c = result["cost"]
            print(f"Cost: {c['total_parts']} parts x {c['price_per_part']} = {c['total_cost']:.2f}")
        for i, part in enumerate(result.get("part_texts", []), 1):
            print(f"--- part {i} ---\n{part}")
        if over:
            print(f"FAIL: {result['parts']} parts > --max-parts {args.max_parts}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
