---
name: vat-invoice-bd
description: Generate and check Bangladesh VAT tax invoices in the Mushak-6.3 (কর চালানপত্র) style from an app or e-commerce backend - required fields (seller name, address and BIN, buyer name, address and BIN, invoice serial, issue date and time, vehicle for goods, line description, unit, quantity, unit price, SD and VAT rate and amount, totals, authorised signatory), SD-then-VAT calculation, rounding, credit/debit notes (Mushak-6.7/6.8), BIN format validation (13 digits, legacy 11) and amount in words in Bangla and English with lakh/crore. Includes an invoice JSON checker and an amount-to-words script. Use when the user builds invoices or receipts for Bangladesh, mentions Mushak, Musak 6.3, BIN, NBR, VAT 15%, supplementary duty, "amount in words", "টাকা কথায়", or a Bangla invoice template.
license: MIT
compatibility: Python 3.8+ standard library only. Offline. Not legal or tax advice.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Bangladesh VAT invoice (Mushak-6.3 style)

Goal: invoices that carry every field the tax invoice needs, with SD and VAT computed
in the right order and amounts in words that read correctly in Bangla and English.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Field list and calculation rules are in
[references/mushak-6-3.md](references/mushak-6-3.md). VAT law changes every year through
the Finance Act (rates, exemptions, special cases such as truncated-value or turnover-tax
regimes). Tell the user to confirm the rates and form version with NBR
(https://nbr.gov.bd, https://vat.gov.bd) or their VAT consultant; this skill covers the
software side.

## When to use

- Generating invoices / receipts / bills in a Bangladeshi app, POS or e-commerce site
- Reviewing an invoice template against the Mushak-6.3 field list
- Validating BIN inputs; printing "amount in words" in Bangla or English

## When not to use

- Deciding the legal VAT treatment of a product (rate, exemption, rebate eligibility):
  that is a tax question for a professional
- Filing VAT returns (Mushak-9.1) or online submission: use the NBR VAT online system
- Payment collection: the payment skills in this repository

## Workflow

1. **Ask about the seller's VAT status**: VAT-registered with a 13-digit BIN (standard
   15% or reduced rates), turnover-tax enlisted (different invoice rules), or not
   registered (do not issue a tax invoice). Ask which rates apply to which products;
   do not guess rates.
2. **Model the data** (see the reference): seller block, buyer block (BIN when the buyer
   is registered), serial invoice number per issuing unit, issue date **and time**,
   delivery address and vehicle (goods), line items with unit, quantity, unit price
   excluding VAT, SD rate, VAT rate, and computed amounts.
3. **Compute in this order per line**, with `Decimal` and half-up rounding to paisa:
   `value = qty x unit_price`, `SD = value x sd_rate`, `VAT = (value + SD) x vat_rate`,
   `line_total = value + SD + VAT`. Totals are sums of the rounded lines.
4. **Check the invoice JSON** your code produces:
   ```bash
   python3 scripts/mushak_check.py invoice.json
   python3 scripts/mushak_check.py invoice.json --json --tolerance 0.01
   python3 scripts/mushak_check.py --bin 000123456-0101 12345678901
   ```
   Fix every `error`; review `warning`s (unusual VAT rate, missing signatory) with the user.
   A BIN with a valid format can still be wrong: offer the NBR BIN verification page.
5. **Amount in words** for the grand total:
   ```bash
   python3 scripts/amount_words.py 4715.00
   python3 scripts/amount_words.py 125000 --json     # bn, en, figure 1,25,000.00, figure_bn
   ```
   Port the logic (tables are in the script) or call it in a build step; keep the
   "টাকা ... মাত্র" / "Taka ... Only" convention and lakh/crore grouping.
6. **Template.** Bilingual headings (Bangla first is common), the form name
   "মূসক-৬.৩" / "Mushak-6.3", print-friendly A4/A5 layout, invoice number and BIN near
   the top, Bangla font embedded in PDFs (e.g. Noto Sans Bengali / Kalpurush / SolaimanLipi)
   and shaping tested (conjuncts must render; check with a real PDF viewer).
7. **Changes after issue**: never edit an issued invoice. Issue a credit note
   (Mushak-6.7) or debit note (Mushak-6.8) referencing the original invoice. Keep the
   serial unbroken and store issued invoices immutably.
8. **Verify**: generate three sample invoices (standard 15%, SD + VAT, zero-rated or
   exempt line) and run the checker on each.

## Output

```
Invoice template review: ExampleShop (Laravel, dompdf)
- Missing: issue time, buyer BIN field, vehicle number for delivered goods         (fix)
- VAT computed on value only for SD items (expected VAT on value + SD)              (fix)
- Totals summed from unrounded lines -> 0.01 drift on 3/50 samples                  (fix)
- Amount in words: added bn + en via amount_words logic
mushak_check.py samples/*.json -> 3/3 OK
Confirm with your VAT consultant: rates for item categories "beverage", "service fee"
```
