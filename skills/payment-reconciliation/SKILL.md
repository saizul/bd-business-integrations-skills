---
name: payment-reconciliation
description: Reconcile payment gateway settlement reports (bKash merchant, Nagad, SSLCommerz, card acquirers, aamarPay, ShurjoPay and similar) with your orders and bank deposits - match by transaction id then order id, catch double charges, amount and currency mismatches, wrong fees (MDR) against the contract rate, net != gross - fee, refunds and chargebacks that do not match order records, paid orders missing from the report, orders still pending although money arrived, and the bank deposit difference. Includes an offline CSV reconciliation script with auto-detected columns, JSON/CSV output and CI-friendly exit codes. Use when the user does month-end or daily reconciliation, asks "why is the bKash settlement less than our sales", finds duplicate payments, needs a finance report of fees and refunds, or wants to automate matching gateway reports to WooCommerce/Shopify/ERP orders.
license: MIT
compatibility: Python 3.8+ standard library only. Offline; works on exported CSV reports.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Payment reconciliation (gateway reports vs orders)

Goal: every taka the gateway reports maps to exactly one order event (payment, refund,
chargeback), every paid order appears in a report, and the bank deposit equals the
report's net. Differences become a short, actionable list.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Report formats per gateway and the investigation playbook are in
[references/playbook.md](references/playbook.md).

## When to use

- Daily/weekly/monthly reconciliation of bKash, Nagad, SSLCommerz or card settlements
- Settlement lower than sales; unexplained fees; double charges; refund disputes
- Automating finance checks in CI or a cron job on exported reports

## When not to use

- Courier cash-on-delivery payouts: `courier-apis` (`cod_reconcile.py`), then come back
  here for the bank side
- Fixing the payment integration itself: `bkash-integration`, `nagad-integration`,
  `sslcommerz-integration`
- Accounting entries and VAT: your accounting system; `vat-invoice-bd` for invoices

## Workflow

1. **Get the inputs** (files, not credentials): the gateway settlement or transaction
   report for the period (CSV export from the merchant panel), an orders export for a
   slightly wider window (payments settle T+1 or later), the bank/wallet deposit amount,
   and the contract fee rate(s). Reports contain customer data: keep them local, quote
   only what is needed.
2. **Prepare the orders export** with `order_id`, `amount`, `status`, and if available
   `gateway_txn_id` and `refunded_amount`. One gateway per run (filter orders by
   payment method) to avoid false "missing" findings.
3. **Run the reconciliation**:
   ```bash
   python3 scripts/settlement_reconcile.py --orders orders.csv --settlement bkash-2026-11.csv \
     --fee-rate 0.015 --currency BDT --bank-deposit 452310.75
   python3 scripts/settlement_reconcile.py --orders orders.csv --settlement sslcz.csv \
     --col order="Tran ID" --json --out-csv findings.csv
   ```
   Check the detected `columns` in the JSON once per new report format; add `--col`
   overrides when needed. Refund rows are recognised by a type column (refund, reversal,
   chargeback) or a negative amount.
4. **Triage by code** (playbook has details):
   - `duplicate_payment` -> customer charged twice: refund one after confirming with the gateway.
   - `status_mismatch` (money in, order pending) -> integration missed a callback/IPN:
     fix the order and the integration (see the gateway skill).
   - `amount_mismatch`, `currency_mismatch` -> possible tampering or a bug in amount
     calculation; investigate before shipping more orders.
   - `fee_mismatch`, `net_math` -> raise with the gateway with line numbers.
   - `refund_mismatch` -> refund recorded in one system only.
   - `missing_settlement` -> usually settles in the next report; re-check next cycle.
   - `deposit_mismatch` -> settlement batched across days, bank charges, or withheld funds.
5. **Report**: totals (payments, refunds, fees, expected deposit, bank difference), the
   findings grouped by action owner, and the list of orders to fix. Do not change orders
   or issue refunds yourself; give the user the exact list and wait for confirmation.
6. **Automate** once the column mapping is stable: run nightly on the downloaded report,
   exit code 1 alerts finance, `--out-csv` attaches the findings.

## Output

```
bKash settlement 2026-11-01..30: 3,412 rows, payments 48,22,150.00, refunds 41,200.00, fees 72,332.25
Expected deposit 47,08,617.75, bank 47,08,617.75 (diff 0.00)
ERROR duplicate_payment   3 orders  -> refund customers (A1005, ...)
ERROR status_mismatch     5 orders  -> paid at bKash, pending in shop: callback failures on 11-14
WARN  fee_mismatch        12 rows   -> fee 2.0% instead of contract 1.5% since 11-21: ask bKash
WARN  missing_settlement  9 orders  -> paid 11-30 late evening, expect in next report
```
