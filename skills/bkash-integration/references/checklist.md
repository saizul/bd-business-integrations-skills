# bKash go-live checklist

Tick every item in sandbox first. Keep logs (request + response, with tokens and
credentials redacted) of each scenario: bKash usually asks for them before issuing live
credentials.

## Credentials and configuration

- [ ] username, password, app_key, app_secret in env vars / secret manager, not in the repo
- [ ] One switch selects sandbox or live; base URL and credentials change together
- [ ] Logs never contain `id_token`, `refresh_token`, `app_secret` or password
- [ ] `id_token` cached server-side and refreshed before expiry; no grant per request

## Payment creation

- [ ] Amount sent as a string with 2 decimals, computed on the server from the cart
- [ ] `merchantInvoiceNumber` unique per attempt and traceable to the order
- [ ] `paymentID` stored on the order before the redirect
- [ ] `callbackURL` is HTTPS on your domain

## Callback and execution

- [ ] `status=failure` and `status=cancel` never call Execute
- [ ] Order looked up by stored `paymentID`; unknown IDs rejected
- [ ] Execute called server-side once; Query Payment on timeout, 5xx or "already completed"
- [ ] `transactionStatus == "Completed"` and `statusCode == "0000"` required
- [ ] Amount, currency and invoice compared exactly (`bkash_callback_check.py` passes)
- [ ] `trxID` stored with a unique constraint; second callback is a no-op
- [ ] Order update is a single transaction: pending -> paid only

## Scenarios to test in sandbox

- [ ] Successful payment
- [ ] Customer cancels on the bKash page
- [ ] Wrong OTP / wrong PIN (failure)
- [ ] Insufficient balance
- [ ] Callback opened twice / browser refresh
- [ ] Execute timeout followed by Query
- [ ] Tampered callback (different paymentID, status=success without paying)
- [ ] Full refund and partial refund; refund larger than paid is rejected by your code

## Operations

- [ ] Daily reconciliation against the bKash merchant settlement report (`payment-reconciliation`)
- [ ] Alert when a payment is `Completed` at bKash but the order is still pending
- [ ] Refunds require an admin role and are logged with reason
- [ ] Customer-facing receipt shows trxID
