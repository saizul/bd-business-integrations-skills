# Reconciliation playbook

## Report sources

| Gateway | Where the report comes from | Typical join key |
| --- | --- | --- |
| bKash (merchant / PGW) | Merchant portal transaction and settlement reports; Search Transaction API for single checks | `trxID`, `merchantInvoiceNumber` |
| Nagad | Merchant portal reports | `issuerPaymentRefNo` / `paymentRefId`, `orderId` |
| SSLCommerz | Merchant panel transaction report; transaction query API | `tran_id` (your id), `bank_tran_id`, `val_id`; `store_amount` = net |
| Card acquirer / bank PGW | Bank settlement file | RRN / auth code, merchant reference |
| aamarPay, ShurjoPay, others | Merchant panel exports | Their transaction id + your order id |

Report layouts change and differ by account type; column names in this table are
indicative. Map them once with `--col` and keep the mapping in your runbook.

## Matching rules

1. Match by gateway transaction id when your orders store it (most reliable).
2. Fall back to your order/invoice id passed to the gateway.
3. Never match on amount + date alone without manual review.
4. One payment per order; extra payments are duplicates until proven otherwise
   (retries with new invoice suffixes should map back to one order).
5. Refunds and chargebacks are separate rows, usually negative; sum them per order.

## Timing windows

- Gateways settle T+1 to T+3 working days, sometimes in batches; Bangladeshi bank
  holidays and weekends (Friday-Saturday) shift deposits.
- Use an orders window a few days wider than the report window, and treat
  `missing_settlement` near the edges as "expected next cycle".
- Late-night transactions can fall into the next day's report (time zone Asia/Dhaka).

## Fees

- MDR / service charge is usually a percentage, sometimes with a fixed part or VAT on
  the fee; pass `--fee-rate` and `--fee-fixed` from the contract.
- Different payment methods inside one aggregator (cards vs mobile banking) can have
  different rates: run per method, or expect `fee_mismatch` warnings for the other methods.

## Investigation checklist per finding

| Code | Ask |
| --- | --- |
| duplicate_payment | Same customer, same amount within minutes? Did the integration create two payments for one order? Refund one via the gateway panel after confirmation. |
| status_mismatch | Did the callback/IPN reach the server (access logs)? Was Execute/validation called? Fix the order, then the integration. |
| amount_mismatch | Was the amount computed in the browser? Was a coupon applied after payment creation? Partial payment? |
| unmatched_transaction | Another shop on the same merchant account? Manual payment link? Test transaction in live? |
| refund_mismatch | Refund done in the gateway panel but not recorded in the shop, or the reverse? |
| fee_mismatch | Contract rate changed? Different payment method? Ask the gateway for the fee breakdown. |
| net_math | Rounding (more than 0.01 suggests an adjustment line), withheld amount, VAT on fee. |
| deposit_mismatch | Batch spans several reports? Bank charges? Reserve/hold by the gateway? |

## Controls

- Unique constraints on gateway transaction ids in the orders database.
- Daily automated run with alerts; monthly sign-off by finance.
- Keep reports and findings for audit (VAT and income tax records are usually kept for
  several years; ask the accountant for the retention period).
- Restrict who can refund; log refund reasons.
