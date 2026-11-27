---
name: sslcommerz-integration
description: Integrate the SSLCommerz payment gateway (cards, bKash, Nagad, Rocket, internet banking via one hosted page) - session initiation (gwprocess v4), success/fail/cancel redirects, IPN listener, verify_sign / verify_key hash check, the mandatory Order Validation API call with val_id, risk_level handling, refunds and sandbox vs live. Includes a checklist and an offline script that verifies an IPN payload's hash per the algorithm in the official SSLCommerz library and matches status, tran_id, amount, currency and risk against your order and the validation response. Use when the user adds SSLCommerz, mentions store_id / store_passwd, IPN, val_id, verify_sign, tran_id, GatewayPageURL, "VALID vs VALIDATED", sandbox.sslcommerz.com, or orders paid but not confirmed.
license: MIT
compatibility: Python 3.8+ standard library only. Offline; the store password is read from an environment variable and never printed.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# SSLCommerz integration

Goal: fulfil an order only after the server has (1) verified the IPN hash, (2) called the
Order Validation API with `val_id`, and (3) matched `tran_id`, amount, currency and status
to the order. The browser redirect to your success URL proves nothing.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Endpoint and field summaries are in [references/api-flow.md](references/api-flow.md);
verify them against the official developer docs (https://developer.sslcommerz.com) for
the API version enabled on the store.

## When to use

- Adding SSLCommerz checkout (hosted page or EasyCheckout popup) to a site or app
- Writing or reviewing the IPN listener and success/fail/cancel handlers
- "Customer paid but the order is pending", duplicate fulfilment, hash mismatch errors

## When not to use

- Direct bKash or Nagad merchant integrations: `bkash-integration`, `nagad-integration`
- Matching SSLCommerz settlement reports to orders: `payment-reconciliation`
- Generating the VAT invoice for the order: `vat-invoice-bd`

## Workflow

1. **Environment and secrets.** Ask for sandbox `store_id` only as a reference name; the
   store password (`store_passwd`) belongs in an env var or secret manager. Sandbox
   stores are created at the SSLCommerz developer site. If real credentials are pasted
   into chat or code, tell the user to rotate them. Sandbox host
   `sandbox.sslcommerz.com`, live host `securepay.sslcommerz.com`; switch both host and
   credentials through one config flag.
2. **Initiate a session (server).** POST form fields to `/gwprocess/v4/api.php`:
   `store_id`, `store_passwd`, `total_amount` (server-computed), `currency` (`BDT`),
   unique `tran_id`, `success_url`, `fail_url`, `cancel_url`, `ipn_url`, customer fields
   (`cus_name`, `cus_email`, `cus_phone`, address), `shipping_method`, `product_name`,
   `product_category`, `product_profile`, optional `value_a`..`value_d`. Save `tran_id`
   and the amount on the order as `pending`, then redirect to `GatewayPageURL` from the
   response (check `status == "SUCCESS"` first).
3. **IPN listener** (`ipn_url`, POST, server to server). It is the reliable signal:
   customers close the tab before the success redirect.
   - Read the raw form fields; do not trust anything until checked.
   - Verify the hash (algorithm in the script docstring and the reference):
     ```bash
     export SSLCZ_STORE_PASSWD='...'   # the user sets this; never echo it
     python3 scripts/sslcz_ipn_verify.py ipn.txt --tran-id ORD-1001 --amount 1500.00
     ```
   - Call the **Order Validation API**
     `/validator/api/validationserverAPI.php?val_id=...&store_id=...&store_passwd=...&v=1&format=json`
     and require `status` `VALID` or `VALIDATED` (`VALIDATED` = already validated
     before; treat as success but make fulfilment idempotent).
   - Check both together:
     ```bash
     python3 scripts/sslcz_ipn_verify.py ipn.txt --validation validation.json \
       --tran-id ORD-1001 --amount 1500.00 --json
     ```
   - Answer HTTP 200 quickly; do slow work (emails, courier booking) in a job.
4. **Decide on risk.** `risk_level` `1` means SSLCommerz flagged the payment; hold the
   order for manual review (call the customer, check card holder) instead of shipping.
5. **Success / fail / cancel URLs.** These are browser redirects with POSTed fields. On
   success, run the same verification (or show "payment processing" until the IPN has
   updated the order). Fail/cancel: show a retry option with a new `tran_id`.
6. **Idempotent order update.** One transaction, pending -> paid only, unique index on
   `tran_id` and `bank_tran_id`, keep the raw IPN for audit. Amount comparison uses
   decimals, not floats.
7. **Refunds.** Use the refund API with `bank_tran_id` and refund amount, then poll the
   refund status. Ask the user before calling live refund endpoints.
8. **Go-live checklist.** Walk through [references/checklist.md](references/checklist.md).

## Output

```
SSLCommerz review: Django shop
- success_url marks order paid from POST fields without validation API   (CRITICAL)
- IPN listener missing -> customers who close the tab stay "pending"      (fix)
- Hash check present but compares float(amount)                          (fix: Decimal)
Script: sslcz_ipn_verify.py ipn.txt --validation validation.json -> verified
Next: risk_level 1 -> hold queue; refund endpoint behind admin role
```
