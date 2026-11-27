---
name: bkash-integration
description: Integrate bKash Tokenized Checkout into a website or app - grant and refresh tokens, Create Payment, redirect to bkashURL, handle the callback, Execute Payment, Query Payment on timeouts, Search Transaction and Refund, sandbox vs live base URLs, token caching and idempotent order updates. Includes a go-live checklist and an offline script that cross-checks the callback, the Execute/Query response and your order (status, paymentID, trxID reuse, amount, currency, merchantInvoiceNumber) before an order is marked paid. Use when the user adds bKash payments, mentions bKash PGW, tokenized checkout, id_token, paymentID, trxID, bkashURL, callbackURL, statusCode 2062 / 2056, "bKash payment success but order not updated", or is preparing bKash go-live.
license: MIT
compatibility: Python 3.8+ standard library only. The script is offline; it never calls bKash and needs no credentials.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# bKash Tokenized Checkout integration

Goal: an order is marked paid only after **your server** has executed (or queried) the
payment with bKash and the amount, currency and invoice match the order. The browser
callback is untrusted input.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Endpoint paths and versions are summarised in
[references/api-flow.md](references/api-flow.md); bKash changes them between API
versions, so confirm every URL and field against the official developer portal
(https://developer.bka.sh) and the documents bKash sends with your sandbox credentials.

## When to use

- Adding bKash as a payment method (web checkout, mobile app via web view, WooCommerce/Laravel/Node/Django backend)
- Debugging "customer paid but the order is still pending", duplicate payments, refunds
- Reviewing an existing bKash integration before going live

## When not to use

- Nagad or SSLCommerz: use `nagad-integration` / `sslcommerz-integration` (SSLCommerz can also route bKash payments)
- Matching bKash settlement reports to orders after the fact: `payment-reconciliation`
- bKash Agreement / subscription (saved wallet) and payout/disbursement APIs: the flow
  differs; read the official docs for those products

## Workflow

1. **Confirm the product and environment.** Ask which bKash product the merchant account
   is enabled for (Tokenized Checkout without agreement is the common case; "Checkout
   (URL based)" and older iframe Checkout are different) and whether they have sandbox
   credentials. Credentials are four values: `username`, `password`, `app_key`,
   `app_secret`. They go into environment variables or a secret manager, never into code,
   the repo, logs or this chat. If the user pastes real ones, tell them to rotate them.
2. **Token management (server only).**
   - Grant token: POST `.../tokenized/checkout/token/grant` with headers `username`,
     `password` and body `app_key`, `app_secret`. Response: `id_token` (about 1 hour),
     `refresh_token`, `expires_in`.
   - Cache `id_token` server-side (DB/Redis) and refresh it before expiry with
     `.../token/refresh`; do not grant a new token on every request (bKash may rate-limit
     grant calls).
   - Every later call sends `Authorization: <id_token>` and `X-App-Key: <app_key>`.
3. **Create Payment** when the customer clicks "Pay with bKash":
   - Body: `mode: "0011"`, `payerReference` (your customer ref or phone), `callbackURL`
     (HTTPS, your domain), `amount` as a string with 2 decimals, `currency: "BDT"`,
     `intent: "sale"`, `merchantInvoiceNumber` (unique per attempt, your order id plus
     attempt suffix).
   - Store `paymentID` against the order **before** redirecting, then redirect the
     customer to `bkashURL`.
4. **Handle the callback.** bKash redirects to `callbackURL?paymentID=...&status=success|failure|cancel`.
   - `failure` / `cancel`: show a retry page; do not execute.
   - `success`: look up the order by stored `paymentID` (never by a query parameter you
     did not issue), then call **Execute Payment** with that `paymentID` from the server.
5. **Execute, then Query on doubt.** Execute returns `trxID`, `transactionStatus`,
   `amount`, `merchantInvoiceNumber`, `statusCode`. If Execute times out, returns a 5xx,
   or returns an "already completed" style error, call **Query Payment** with the
   `paymentID` and use its `transactionStatus`. Never execute twice blindly.
6. **Verify before fulfilment** (save the response JSON first):
   ```bash
   python3 scripts/bkash_callback_check.py \
     --callback 'https://shop.example.com/bkash/callback?paymentID=TR0011...&status=success' \
     --response execute.json --order order.json --seen-trx used-trx.txt
   python3 scripts/bkash_callback_check.py --callback "$QS" --response query.json \
     --invoice INV-1001 --amount 1250.00 --json
   ```
   Exit 0 means status `Completed`, `statusCode` `0000`, matching paymentID, unused
   `trxID`, exact amount and currency, matching invoice. Port the same checks into the
   application's callback handler; the script is the reference and a debugging tool.
7. **Update the order idempotently.** In one DB transaction: mark paid only if still
   pending, store `trxID` with a unique index, record the raw response. A second callback
   or a page refresh must be a no-op.
8. **Refunds.** Use the refund endpoint with `paymentID`, `trxID`, `amount` (partial
   allowed), `sku`, `reason`; store the `refundTrxID`; refund at most the paid amount in
   total. Ask the user before running any refund against live.
9. **Go-live.** Walk through [references/checklist.md](references/checklist.md) with the
   user. bKash typically asks for sandbox test evidence (API logs of each call) before
   issuing live credentials; switch base URL and credentials together via configuration.

## Output

```
bKash review: shop checkout (Laravel)
- Token: granted per request -> cache id_token, refresh at 55 min       (fix)
- Callback marks order paid on status=success without Execute           (CRITICAL)
- Amount not compared; merchantInvoiceNumber reused on retry            (fix)
- Added: Query Payment fallback on Execute timeout, unique index on trx_id
Script: bkash_callback_check.py execute.json -> OK to mark paid (trxID SBX00TEST1)
Next: sandbox test cases in references/checklist.md, then request live credentials
```
