---
name: bd-phone-and-address
description: Validate and normalise Bangladeshi customer contact data for checkout forms, CRMs, SMS and courier booking - mobile numbers in every typed form (+880, +88 01, 0088, Bangla digits, dashes) to E.164 and 11-digit national format with operator-by-prefix (Grameenphone 013/017, Banglalink 014/019, Robi 016/018, Teletalk 015; MNP caveat), plus district names (all 64 districts, 8 divisions, English and Bangla, old spellings such as Chittagong/Comilla/Jessore/Bogra/Barisal) and upazila/thana matching from a CSV. Includes two scripts with CSV in/out, duplicate detection and did-you-mean suggestions. Use when the user builds a BD address form, cleans an orders/customers CSV, sees courier bookings rejected for bad phone or area, asks for a BD phone regex, or needs Bangla district names or a division dropdown.
license: MIT
compatibility: Python 3.8+ standard library only. Offline.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Bangladesh phone numbers and addresses

Clean contact data is what makes OTP delivery, courier booking and COD calls work.
Normalise at input time, store one canonical form, keep the customer's original text.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Address background (divisions, districts, upazilas, city corporations, postcodes,
courier zones) is in [references/address-model.md](references/address-model.md).

## When to use

- Checkout / signup forms for Bangladeshi customers: phone field, district dropdown
- Cleaning an orders or customers CSV before SMS campaigns or courier bulk upload
- "Courier API says invalid phone / area", "SMS not delivered to some numbers"
- Need a regex, operator lookup or Bangla district names

## When not to use

- Sending SMS or OTP design: `sms-gateways` (use this skill first to clean numbers)
- Courier area/zone IDs: they come from each courier's area API; see `courier-apis`
- International numbers in general: use a full library such as libphonenumber

## Workflow

1. **Phones: decide the stored format.** Store E.164 (`+8801712345678`); show and send
   the 11-digit national form (`01712345678`) when an API wants it. Validation rule:
   after cleanup the number must be `01[3-9]` + 8 digits, i.e. regex
   `^(?:\+?88)?01[3-9]\d{8}$` on digits-only input. The script is stricter: it rejects
   unassigned prefixes (`010`, `011`, `012`).
2. **Check numbers** (single values or a CSV column):
   ```bash
   python3 scripts/bd_phone.py "+88 01712-345678" ০১৮১২৩৪৫৬৭৮
   python3 scripts/bd_phone.py --csv orders.csv --column phone --out orders-clean.csv --json
   ```
   Report invalid lines and duplicates; never "fix" a number by guessing digits.
   Operator is the original owner of the prefix; with Mobile Number Portability the
   real operator can differ, so do not route or price on it without the provider's
   lookup.
3. **Districts.** Offer a dropdown of the 64 districts (English + Bangla) grouped by
   division instead of free text; get the list with:
   ```bash
   python3 scripts/bd_district.py --list --json
   ```
   For existing data, normalise the free-text column:
   ```bash
   python3 scripts/bd_district.py --csv orders.csv --column district --out orders-clean.csv
   ```
   Review every `FAIL` row with its suggestions; ask the user before bulk-accepting
   suggestions.
4. **Upazila / thana.** Do not embed a hand-made list. Build a CSV
   (`district,upazila,aliases`) from an official source (Bangladesh National Portal,
   BBS geocodes) or from the courier's area list, then:
   ```bash
   python3 scripts/bd_district.py --upazila-file upazilas.csv --district Dhaka --upazila "Savar Upazila"
   ```
   Inside Dhaka and Chattogram cities, customers think in areas/thanas (Mirpur,
   Dhanmondi, Agrabad), not upazilas; courier zones follow that model.
5. **Form design** (see the reference): fields `name`, `phone`, `district`, `area`
   (upazila/thana or courier zone), `address_line` (house, road, landmark), optional
   `postcode` (4 digits). Accept Bangla and English, keep the raw text, NFC-normalise
   Unicode before storing or comparing.
6. **Verify**: re-run the scripts on the cleaned CSV; exit code 0 means every row passed.

## Output

```
orders.csv: 1,240 rows
Phones: 1,198 valid, 31 invalid (wrong length 22, prefix 011 6, landline 3), 11 duplicates
Districts: 1,207 matched, 33 unmatched -> 29 with one suggestion (Comila -> Cumilla ...), 4 need manual review
Wrote orders-clean.csv with phone_e164, phone_operator, district_canonical, district_bn, district_division
```
