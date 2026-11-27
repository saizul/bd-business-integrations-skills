# bKash Tokenized Checkout: API flow summary

> Summary from public documentation and widely used open-source integrations, current
> as of late 2026. bKash versions its API (`v1.2.0-beta` is the common path) and the
> exact URLs, headers and fields are in the documents bKash provides with your
> credentials. Treat this page as orientation and **verify every value** at
> https://developer.bka.sh before you ship.

## Base URLs

| Environment | Base URL (verify) |
| --- | --- |
| Sandbox | `https://tokenized.sandbox.bka.sh/v1.2.0-beta` |
| Live | `https://tokenized.pay.bka.sh/v1.2.0-beta` |

Keep base URL, username, password, app key and app secret in one configuration block so
sandbox and live can never be mixed (live credentials against sandbox URL fail, and the
reverse is worse: tests against production).

## Calls

| Step | Method + path | Key request fields | Key response fields |
| --- | --- | --- | --- |
| Grant token | POST `/tokenized/checkout/token/grant` (headers `username`, `password`) | `app_key`, `app_secret` | `id_token`, `refresh_token`, `expires_in`, `token_type` |
| Refresh token | POST `/tokenized/checkout/token/refresh` (headers `username`, `password`) | `app_key`, `app_secret`, `refresh_token` | new `id_token` |
| Create payment | POST `/tokenized/checkout/create` | `mode` ("0011"), `payerReference`, `callbackURL`, `amount`, `currency` ("BDT"), `intent` ("sale"), `merchantInvoiceNumber` | `paymentID`, `bkashURL`, `successCallbackURL`, `failureCallbackURL`, `cancelledCallbackURL`, `statusCode` |
| Execute payment | POST `/tokenized/checkout/execute` | `paymentID` | `trxID`, `transactionStatus`, `amount`, `currency`, `merchantInvoiceNumber`, `customerMsisdn`, `statusCode` |
| Query payment | POST `/tokenized/checkout/payment/status` | `paymentID` | `transactionStatus` (`Initiated`, `Completed`, ...), `trxID` when completed |
| Search transaction | POST `/tokenized/checkout/general/searchTransaction` | `trxID` | transaction details |
| Refund | POST `/tokenized/checkout/payment/refund` (newer docs also describe a v2 refund path) | `paymentID`, `trxID`, `amount`, `sku`, `reason` | `refundTrxID`, `transactionStatus` |

Headers after the grant: `Authorization: <id_token>` (no `Bearer` prefix in the classic
docs), `X-App-Key: <app_key>`, `Content-Type: application/json`, `Accept: application/json`.

## Status codes worth handling explicitly

bKash returns HTTP 200 with `statusCode` / `statusMessage` (or `errorCode` /
`errorMessage`) in the body, so check the body, not only the HTTP status. `0000` means
success. Handle at least: insufficient balance, payer declined / OTP or PIN failures,
"payment already completed" (query instead of executing again), invalid or expired
paymentID (create a new payment), and duplicate invoice. Map the full code list from the
official error-code table rather than from memory.

## Timing

- `id_token` lives about one hour; refresh tokens last much longer (check the docs).
- A created payment that the customer does not complete expires; create a new one on retry
  with a new `merchantInvoiceNumber` suffix.
- Execute right after the success callback; delays can make the payment expire.

## Sandbox

bKash publishes sandbox test wallet numbers, OTP and PIN in its docs and sends sandbox
API credentials on request. Use only those; never test with a real customer wallet. Do
not paste sandbox credentials into public issues either.

## Callback hardening

- Callback URL on your own domain over HTTPS; no secrets or order totals in it.
- Look up by the stored `paymentID`; reject unknown IDs.
- The redirect can be replayed or forged; only Execute/Query results count.
- Rate-limit the callback endpoint and make it idempotent.
- Some integrations receive a `signature` parameter on the callback. Unless your bKash
  documentation tells you how to verify it, do not rely on it; rely on Execute/Query.
