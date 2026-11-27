# Mushak-6.3 tax invoice: fields and calculation

> Summary of the tax invoice (কর চালানপত্র) prescribed under the Value Added Tax and
> Supplementary Duty Act 2012 and the VAT and SD Rules 2016, as commonly implemented in
> 2026. Forms, rates and exemptions are amended by NBR orders and the yearly Finance
> Act. Check the current form on https://nbr.gov.bd / https://vat.gov.bd and with a VAT
> professional before relying on this list.

## Fields

| Block | Field | JSON key used by `mushak_check.py` |
| --- | --- | --- |
| Header | Form name: মূসক-৬.৩ / Mushak-6.3, "কর চালানপত্র" | `form` (informational) |
| Seller | Registered person's name | `seller.name` |
| Seller | BIN (13 digits) | `seller.bin` |
| Seller | Address of the issuing unit / branch | `seller.address` |
| Buyer | Name | `buyer.name` |
| Buyer | BIN (when the buyer is VAT-registered) | `buyer.bin`, `buyer.registered` |
| Buyer | Address / delivery destination | `buyer.address`, `delivery.address` |
| Delivery | Vehicle type and number (goods) | `delivery.vehicle` |
| Invoice | Serial number (unbroken sequence per issuing unit) | `invoice_no` |
| Invoice | Date and time of issue | `issue_date` (YYYY-MM-DD), `issue_time` (HH:MM) |
| Line | Serial, description of goods/service | `items[].description` |
| Line | Unit of supply | `items[].unit` |
| Line | Quantity | `items[].quantity` |
| Line | Unit price (excluding taxes), Taka | `items[].unit_price` |
| Line | Total value | `items[].value` |
| Line | SD rate and amount | `items[].sd_rate`, `items[].sd_amount` |
| Line | VAT rate (or specific tax) and amount | `items[].vat_rate`, `items[].vat_amount` |
| Line | Total including all duties and taxes | `items[].total` |
| Footer | Totals | `totals.value`, `totals.sd`, `totals.vat`, `totals.grand_total` |
| Footer | Authorised person's name, designation, signature | `authorized_person.name`, `.designation` |

Practical additions most businesses print: amount in words, payment method, order or PO
number, seller TIN (optional), "This is a computer-generated invoice" when no wet
signature is used (confirm whether your VAT office accepts that).

## Calculation

```
value      = quantity x unit_price
SD         = value x SD rate                (only for goods/services that carry SD)
VAT        = (value + SD) x VAT rate        (VAT base includes SD)
line total = value + SD + VAT
```

- Use decimal arithmetic and round each amount half-up to 2 decimals; sum rounded lines.
- Standard VAT rate is 15%; reduced rates (for example 5%, 7.5%, 10%) apply to listed
  goods/services and change with Finance Acts. Zero-rated exports and exempt supplies
  show 0.
- Prices shown to consumers are often VAT-inclusive. Back-calculate:
  `value = inclusive / (1 + vat_rate)` (and SD if any) then round, and make sure the
  printed lines still add up to the inclusive price; adjust the last line by the
  rounding difference if needed and document the rule.
- Specific (fixed amount) VAT/SD and truncated-value rules exist for some sectors; the
  checker only handles percentage rates.

## BIN

- Business Identification Number issued by NBR under the online VAT system; 13 digits,
  commonly written as 9 digits, a dash and 4 digits (`000123456-0101`).
- 11-digit BINs belong to the pre-2019 system and should have been re-registered.
- The format check cannot prove a BIN is real or active; NBR's VAT portal offers BIN
  verification.

## Related forms

| Form | Purpose |
| --- | --- |
| Mushak-6.3 | Tax invoice |
| Mushak-6.4 | Contractual production invoice |
| Mushak-6.5 | Transfer between branches/units |
| Mushak-6.6 | VAT deduction at source certificate |
| Mushak-6.7 | Credit note |
| Mushak-6.8 | Debit note |
| Mushak-9.1 | VAT return |

Check the current numbering with NBR; forms have been revised over time.
