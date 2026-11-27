#!/usr/bin/env python3
"""Normalise Bangladesh district (zila) names, and optionally upazila/thana names.

Maps the spellings customers and old databases use (Chittagong, Comilla, Jessore, Bogra,
Barisal, "Coxs bazar", "ঢাকা জেলা", "Dhaka District") to one canonical English name, the
Bangla name and the division. All 64 districts and 8 divisions are built in. Unknown
input gets "did you mean" suggestions instead of a silent guess.

Upazila / thana lists are long and change (new upazilas are created), so they are not
built in: pass a CSV with --upazila-file (columns: district,upazila[,aliases] where
aliases are separated by "|"), built from an official source such as the Bangladesh
National Portal or BBS geocodes, or from your courier's area list.

Examples:
  bd_district.py Chittagong "coxs bazar" যশোর Bogra
  bd_district.py --csv orders.csv --column district --out orders-clean.csv
  bd_district.py --upazila-file upazilas.csv --district Dhaka --upazila "Savar Upazila"

Exit codes: 0 = all matched, 1 = unmatched or ambiguous input, 2 = input error.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sys
import unicodedata

# (canonical English, Bangla, division, extra aliases)
DISTRICTS = [
    # Barishal division
    ("Barguna", "বরগুনা", "Barishal", []),
    ("Barishal", "বরিশাল", "Barishal", ["Barisal"]),
    ("Bhola", "ভোলা", "Barishal", []),
    ("Jhalokati", "ঝালকাঠি", "Barishal", ["Jhalakati", "Jhalokathi", "Jhalkathi"]),
    ("Patuakhali", "পটুয়াখালী", "Barishal", []),
    ("Pirojpur", "পিরোজপুর", "Barishal", []),
    # Chattogram division
    ("Bandarban", "বান্দরবান", "Chattogram", []),
    ("Brahmanbaria", "ব্রাহ্মণবাড়িয়া", "Chattogram", ["B.Baria", "Brahmonbaria"]),
    ("Chandpur", "চাঁদপুর", "Chattogram", []),
    ("Chattogram", "চট্টগ্রাম", "Chattogram", ["Chittagong", "Ctg", "Chottogram"]),
    ("Cumilla", "কুমিল্লা", "Chattogram", ["Comilla", "Kumilla"]),
    ("Cox's Bazar", "কক্সবাজার", "Chattogram", ["Coxs Bazar", "Coxsbazar", "Cox Bazar"]),
    ("Feni", "ফেনী", "Chattogram", []),
    ("Khagrachhari", "খাগড়াছড়ি", "Chattogram", ["Khagrachari", "Khagrachori"]),
    ("Lakshmipur", "লক্ষ্মীপুর", "Chattogram", ["Laxmipur", "Lakshipur"]),
    ("Noakhali", "নোয়াখালী", "Chattogram", []),
    ("Rangamati", "রাঙ্গামাটি", "Chattogram", ["Rangamati Hill District"]),
    # Dhaka division
    ("Dhaka", "ঢাকা", "Dhaka", ["Dacca"]),
    ("Faridpur", "ফরিদপুর", "Dhaka", []),
    ("Gazipur", "গাজীপুর", "Dhaka", []),
    ("Gopalganj", "গোপালগঞ্জ", "Dhaka", []),
    ("Kishoreganj", "কিশোরগঞ্জ", "Dhaka", ["Kishorganj"]),
    ("Madaripur", "মাদারীপুর", "Dhaka", []),
    ("Manikganj", "মানিকগঞ্জ", "Dhaka", []),
    ("Munshiganj", "মুন্সিগঞ্জ", "Dhaka", ["Munshigonj"]),
    ("Narayanganj", "নারায়ণগঞ্জ", "Dhaka", ["Narayangonj", "N.Ganj"]),
    ("Narsingdi", "নরসিংদী", "Dhaka", ["Narshingdi", "Norsingdi"]),
    ("Rajbari", "রাজবাড়ী", "Dhaka", []),
    ("Shariatpur", "শরীয়তপুর", "Dhaka", []),
    ("Tangail", "টাঙ্গাইল", "Dhaka", []),
    # Khulna division
    ("Bagerhat", "বাগেরহাট", "Khulna", []),
    ("Chuadanga", "চুয়াডাঙ্গা", "Khulna", []),
    ("Jashore", "যশোর", "Khulna", ["Jessore", "Josshore"]),
    ("Jhenaidah", "ঝিনাইদহ", "Khulna", ["Jhenaidaha", "Jhenidah"]),
    ("Khulna", "খুলনা", "Khulna", []),
    ("Kushtia", "কুষ্টিয়া", "Khulna", []),
    ("Magura", "মাগুরা", "Khulna", []),
    ("Meherpur", "মেহেরপুর", "Khulna", []),
    ("Narail", "নড়াইল", "Khulna", []),
    ("Satkhira", "সাতক্ষীরা", "Khulna", []),
    # Mymensingh division
    ("Jamalpur", "জামালপুর", "Mymensingh", []),
    ("Mymensingh", "ময়মনসিংহ", "Mymensingh", ["Mymenshingh", "Moymonsingh"]),
    ("Netrokona", "নেত্রকোণা", "Mymensingh", ["Netrakona"]),
    ("Sherpur", "শেরপুর", "Mymensingh", []),
    # Rajshahi division
    ("Bogura", "বগুড়া", "Rajshahi", ["Bogra"]),
    ("Chapainawabganj", "চাঁপাইনবাবগঞ্জ", "Rajshahi", ["Chapai Nawabganj", "Chapai"]),
    ("Joypurhat", "জয়পুরহাট", "Rajshahi", ["Jaipurhat"]),
    ("Naogaon", "নওগাঁ", "Rajshahi", []),
    ("Natore", "নাটোর", "Rajshahi", []),
    ("Pabna", "পাবনা", "Rajshahi", []),
    ("Rajshahi", "রাজশাহী", "Rajshahi", []),
    ("Sirajganj", "সিরাজগঞ্জ", "Rajshahi", ["Sirajgonj"]),
    # Rangpur division
    ("Dinajpur", "দিনাজপুর", "Rangpur", []),
    ("Gaibandha", "গাইবান্ধা", "Rangpur", []),
    ("Kurigram", "কুড়িগ্রাম", "Rangpur", []),
    ("Lalmonirhat", "লালমনিরহাট", "Rangpur", []),
    ("Nilphamari", "নীলফামারী", "Rangpur", []),
    ("Panchagarh", "পঞ্চগড়", "Rangpur", ["Panchagar"]),
    ("Rangpur", "রংপুর", "Rangpur", []),
    ("Thakurgaon", "ঠাকুরগাঁও", "Rangpur", []),
    # Sylhet division
    ("Habiganj", "হবিগঞ্জ", "Sylhet", ["Hobiganj"]),
    ("Moulvibazar", "মৌলভীবাজার", "Sylhet", ["Maulvibazar", "Moulvi Bazar"]),
    ("Sunamganj", "সুনামগঞ্জ", "Sylhet", []),
    ("Sylhet", "সিলেট", "Sylhet", []),
]
DIVISIONS = {
    "Barishal": "বরিশাল",
    "Chattogram": "চট্টগ্রাম",
    "Dhaka": "ঢাকা",
    "Khulna": "খুলনা",
    "Mymensingh": "ময়মনসিংহ",
    "Rajshahi": "রাজশাহী",
    "Rangpur": "রংপুর",
    "Sylhet": "সিলেট",
}
SUFFIX_RE = re.compile(
    r"(\bdistrict\b|\bzila\b|\bzilla\b|\bjela\b|\bupazila\b|\bupazilla\b|\bthana\b|\bsadar\b|জেলা|উপজেলা|থানা|সদর)",
    re.I,
)


def key(text: str) -> str:
    """Comparable key: NFC, no suffix words, lowercase ASCII letters/digits or Bangla letters only."""
    text = unicodedata.normalize("NFC", str(text))
    text = SUFFIX_RE.sub(" ", text)
    text = text.lower().replace("'", "").replace("’", "")
    # Keep letters, digits and combining marks (Bangla vowel signs, virama, nukta).
    return "".join(c for c in text if unicodedata.category(c)[0] in "LNM")


def build_index() -> dict[str, tuple]:
    index: dict[str, tuple] = {}
    for row in DISTRICTS:
        en, bn, _div, aliases = row
        for name in (en, bn, *aliases):
            index[key(name)] = row
    return index


INDEX = build_index()


def match_district(raw: str) -> dict:
    k = key(raw)
    result = {"input": raw, "match": None, "bangla": None, "division": None, "suggestions": []}
    if not k:
        result["reason"] = "empty"
        return result
    row = INDEX.get(k)
    if row:
        en, bn, div, _ = row
        result.update(match=en, bangla=bn, division=div)
        return result
    close = difflib.get_close_matches(k, INDEX.keys(), n=3, cutoff=0.75)
    result["suggestions"] = sorted({INDEX[c][0] for c in close})
    result["reason"] = "no exact match" + (" (see suggestions)" if result["suggestions"] else "")
    return result


def load_upazilas(path: str) -> dict[str, dict[str, str]]:
    """Return {district_canonical: {upazila_key: canonical_upazila}}."""
    table: dict[str, dict[str, str]] = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or not {"district", "upazila"} <= set(reader.fieldnames):
            raise ValueError(f"{path}: needs columns district,upazila[,aliases]")
        for i, row in enumerate(reader, start=2):
            d = match_district(row["district"])
            if not d["match"]:
                raise ValueError(f"{path}:{i}: unknown district {row['district']!r}")
            names = [row["upazila"], *(a for a in (row.get("aliases") or "").split("|") if a.strip())]
            bucket = table.setdefault(d["match"], {})
            for n in names:
                bucket[key(n)] = row["upazila"].strip()
    return table


def match_upazila(table: dict, district: str, raw: str) -> dict:
    d = match_district(district)
    result = {"input": raw, "district": d["match"], "match": None, "suggestions": []}
    if not d["match"]:
        result["reason"] = f"unknown district {district!r}"
        return result
    bucket = table.get(d["match"], {})
    k = key(raw)
    if k in bucket:
        result["match"] = bucket[k]
        return result
    close = difflib.get_close_matches(k, bucket.keys(), n=3, cutoff=0.75)
    result["suggestions"] = sorted({bucket[c] for c in close})
    result["reason"] = "not in upazila file for this district"
    return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Normalise Bangladesh district (and optionally upazila) names.",
        epilog="Exit 0 = all matched, 1 = unmatched input, 2 = error.",
    )
    p.add_argument("names", nargs="*", help="district names to normalise")
    p.add_argument("--csv", help="CSV file to normalise instead")
    p.add_argument("--column", default="district", help="CSV column with the district (default district)")
    p.add_argument("--out", help="write the CSV with added _canonical, _bn, _division columns")
    p.add_argument("--upazila-file", help="CSV with district,upazila[,aliases] for upazila matching")
    p.add_argument("--district", help="district for --upazila")
    p.add_argument("--upazila", action="append", default=[], help="upazila/thana to match (repeatable)")
    p.add_argument("--list", action="store_true", help="print all districts with Bangla name and division")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)

    if args.list:
        rows = [{"district": en, "bangla": bn, "division": div} for en, bn, div, _ in DISTRICTS]
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for r in rows:
                print(f"{r['district']}\t{r['bangla']}\t{r['division']}")
        return 0
    try:
        if args.upazila:
            if not args.upazila_file or not args.district:
                print("error: --upazila needs --upazila-file and --district", file=sys.stderr)
                return 2
            table = load_upazilas(args.upazila_file)
            results = [match_upazila(table, args.district, u) for u in args.upazila]
        elif args.csv:
            with open(args.csv, newline="", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                if not reader.fieldnames or args.column not in reader.fieldnames:
                    raise ValueError(f"column {args.column!r} not found in {args.csv}")
                rows = list(reader)
                fields = list(reader.fieldnames)
            results = []
            for i, row in enumerate(rows, start=2):
                r = match_district(row.get(args.column) or "")
                r["line"] = i
                results.append(r)
                row[f"{args.column}_canonical"] = r["match"] or ""
                row[f"{args.column}_bn"] = r["bangla"] or ""
                row[f"{args.column}_division"] = r["division"] or ""
            if args.out:
                extra = [f"{args.column}_canonical", f"{args.column}_bn", f"{args.column}_division"]
                with open(args.out, "w", newline="", encoding="utf-8") as fh:
                    w = csv.DictWriter(fh, fieldnames=[*fields, *extra])
                    w.writeheader()
                    w.writerows(rows)
        elif args.names:
            results = [match_district(n) for n in args.names]
        else:
            p.print_usage(sys.stderr)
            print("error: give names, --csv, --upazila or --list", file=sys.stderr)
            return 2
    except (OSError, ValueError, csv.Error, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    unmatched = [r for r in results if not r["match"]]
    if args.json:
        print(
            json.dumps(
                {"total": len(results), "unmatched": len(unmatched), "results": results}, ensure_ascii=False, indent=2
            )
        )
    else:
        for r in results:
            where = f"line {r['line']}: " if "line" in r else ""
            if r["match"]:
                extra = f"  {r.get('bangla')}  ({r.get('division')} division)" if r.get("bangla") else ""
                print(f"OK   {where}{r['input']!r} -> {r['match']}{extra}")
            else:
                hint = f"  did you mean: {', '.join(r['suggestions'])}" if r["suggestions"] else ""
                print(f"FAIL {where}{r['input']!r}: {r['reason']}{hint}")
        print(f"\n{len(results) - len(unmatched)}/{len(results)} matched")
    return 1 if unmatched else 0


if __name__ == "__main__":
    sys.exit(main())
