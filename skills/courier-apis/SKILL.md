---
name: courier-apis
description: Integrate Bangladeshi courier merchant APIs (Pathao Courier, Steadfast, RedX, and the same pattern for Paperfly, eCourier, Carrybee) into an e-commerce backend - authentication, store and area/zone lookup, create parcel / bulk order, COD amount, tracking and status webhooks, status mapping to your order states, returns and partial delivery, and COD settlement reconciliation. Includes an offline script that reconciles a courier COD settlement CSV against your orders CSV (unknown and duplicate parcels, COD mismatches, partial deliveries, returns with cash, payout = collected - delivery - COD charge, contract COD fee rate, missing parcels). Use when the user books parcels from WooCommerce/Shopify/Laravel/Node, mentions Pathao, Steadfast, packzy, RedX, consignment_id, tracking code, cash on delivery, COD payout, "courier paid less than expected", or courier webhooks.
license: MIT
compatibility: Python 3.8+ standard library only. The script is offline and never calls courier APIs.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Bangladesh courier APIs and COD reconciliation

Goal: parcels are booked from the order with clean data, status updates flow back
automatically, and every COD payout is matched to orders so missing money is noticed in
days, not months.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Per-courier endpoints and fields are summarised in
[references/couriers.md](references/couriers.md). Courier APIs change without much
notice and each merchant panel shows the current docs: confirm base URLs, field names,
status values and webhook formats there before writing code.

## When to use

- Booking parcels automatically from orders (single or bulk), printing labels
- Receiving tracking/status webhooks and updating orders
- Reconciling COD settlement reports or invoices from couriers
- Comparing couriers' integration effort for a new shop

## When not to use

- Cleaning phone numbers and district names before booking: `bd-phone-and-address`
- Online payment gateways (bKash, Nagad, SSLCommerz) and their settlements:
  `payment-reconciliation` and the gateway skills
- Choosing a courier on price/coverage: ask the couriers for rate cards

## Workflow

1. **Collect facts**: which couriers, sandbox availability (Pathao and RedX publish
   sandbox hosts; Steadfast is usually tested on the live account with small parcels),
   merchant store IDs, and where API keys live (env/secret manager, never the repo).
2. **Normalise input before booking.** Phone to the format the courier wants (most want
   `01XXXXXXXXX`), address line, district/area; run `bd-phone-and-address` scripts on
   bulk uploads. For Pathao/RedX, map to their city/zone/area IDs from the area APIs and
   cache them; let staff fix unmatched areas instead of guessing.
3. **Create the parcel** from a background job after the order is confirmed:
   your order id as `invoice` / `merchant_order_id` (unique, used for reconciliation),
   COD amount = amount still due (0 for prepaid), weight, item description, notes.
   Store the returned consignment id / tracking code on the order. Make the job
   idempotent: before retrying, look the parcel up by invoice to avoid double booking.
4. **Track.** Prefer webhooks (configure the URL in the merchant panel; protect it with
   the secret/token the courier supports, or a long random path plus IP allowlist if
   nothing else is available), and poll status by consignment/invoice as a fallback for
   parcels without updates for 48 h. Map courier statuses to a small set of your own
   (`booked`, `picked`, `in_transit`, `delivered`, `partial`, `returned`, `cancelled`,
   `hold`), keep the raw status too.
5. **Reconcile COD payouts** each cycle (couriers pay weekly or more often):
   ```bash
   python3 scripts/cod_reconcile.py --orders orders.csv --settlement steadfast-2026-11-20.csv
   python3 scripts/cod_reconcile.py --orders orders.csv --settlement pathao.csv \
     --col order="Merchant Order ID" --cod-fee-rate 0.01 --out-csv recon.csv --json
   ```
   Export orders with `order_id`, `cod_amount`, `status`, optional `delivery_charge`.
   Columns are auto-detected; use `--col logical=Header` when a header is not
   recognised (the JSON output shows the mapping used). Put the contract COD charge in
   `--cod-fee-rate` (ask the user; rates differ per contract and area).
6. **Act on findings**: `cod_mismatch` and `returned_with_cash` -> raise a ticket with
   the courier using the consignment id; `partial_delivery` -> confirm returned items
   arrived back; `missing_in_settlement` -> usually next cycle, escalate after 2 cycles;
   `unknown_order`/`duplicate` -> data problem or another merchant's parcel.
7. **Bank deposit check**: the computed payout total must equal the bank / bKash
   deposit for the cycle. Hand off to `payment-reconciliation` for the cash side.

## Output

```
Steadfast settlement 2026-11-20: 412 rows
  collected 6,48,200  delivery 24,960  COD charge 6,482  payout 6,16,758 (matches computed)
  ERROR cod_mismatch 7 orders (-3,150 total)      -> ticket with consignment ids attached
  ERROR duplicate 1 (order 1005 paid twice)       -> report, deduct next cycle
  WARN  partial_delivery 4, missing_in_settlement 9 (shipped 11-18..11-19, next cycle)
Integration: webhook not verified -> add token check; booking job not idempotent -> lookup by invoice first
```
