# SSLCommerz go-live checklist

## Configuration

- [ ] `store_id` / `store_passwd` from env or secret manager; sandbox and live switched together
- [ ] IPN URL set in the merchant panel and reachable from the internet over HTTPS
- [ ] IPN endpoint exempt from CSRF/login, not blocked by WAF or bot protection
- [ ] Logs redact `store_passwd` and card data

## Initiation

- [ ] `total_amount` computed on the server; currency explicit
- [ ] New `tran_id` per attempt, stored on the order before redirect
- [ ] `status == "SUCCESS"` checked before redirecting to `GatewayPageURL`
- [ ] Required customer, shipping and product fields filled (missing ones fail initiation)

## Verification (IPN and success URL)

- [ ] `verify_sign` checked (`sslcz_ipn_verify.py` agrees with your implementation)
- [ ] Order Validation API called with `val_id`; `VALID` or `VALIDATED` required
- [ ] `tran_id`, amount (Decimal), currency compared with the order
- [ ] `risk_level == 1` -> manual review queue
- [ ] Idempotent: unique `tran_id` / `bank_tran_id`, pending -> paid only
- [ ] IPN answered with HTTP 200 quickly; slow work queued

## Scenarios (sandbox)

- [ ] Card success, mobile banking success
- [ ] Failed payment, cancelled payment, expired session
- [ ] Customer closes the tab after paying (IPN alone must complete the order)
- [ ] IPN delivered twice
- [ ] Forged success POST (wrong hash / changed amount) is rejected
- [ ] Refund, partial refund, refund status query

## Operations

- [ ] Daily reconciliation of the SSLCommerz settlement report (`payment-reconciliation`)
- [ ] Alert on orders pending > 30 minutes with a VALID transaction at SSLCommerz
- [ ] Refund actions restricted and logged
