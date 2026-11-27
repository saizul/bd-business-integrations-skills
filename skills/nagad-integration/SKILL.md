---
name: nagad-integration
description: Integrate the Nagad Payment Gateway (merchant online checkout) - the initialize -> complete -> redirect -> callback -> verify flow, RSA encryption of sensitiveData with the Nagad public key, SHA256withRSA signatures with the merchant private key, X-KM headers, Asia/Dhaka datetime, currency code 050, key handling and the common reasons requests fail. Includes an offline pre-flight script that checks the plaintext sensitiveData before encryption (required fields, yyyyMMddHHmmss in Dhaka time, orderId format, challenge echo, amount decimals, RSA-2048 size limit) and the callback plus verify response against the order. Use when the user integrates Nagad, mentions mynagad, sensitiveData, paymentReferenceId, challenge, merchantCallbackURL, X-KM-Api-Version, "Invalid signature", "decryption failed", or Nagad callbacks.
license: MIT
compatibility: Python 3.8+ standard library only. The script never touches keys; RSA work stays in your application (OpenSSL, phpseclib, Node crypto, Java, Python cryptography).
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Nagad Payment Gateway integration

Nagad's merchant API wraps every request in RSA: you encrypt a small JSON with Nagad's
public key and sign it with your private key, and you decrypt Nagad's responses with your
private key. Get the cryptography and timing right, then treat the callback like any
other: unverified until the server-side verify call says `Success`.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Nagad's documentation is shared with merchants during onboarding and changes between
versions; the summary in [references/flow.md](references/flow.md) is orientation. Confirm
URLs, headers, field names and status codes against the document and sample code Nagad
gave the merchant.

## When to use

- Building or debugging a Nagad checkout in PHP, Node, Python, Java or .NET
- Errors such as invalid signature, decryption failure, invalid datetime, duplicate order
- Reviewing key storage and callback handling before go-live

## When not to use

- Accepting Nagad through SSLCommerz or another aggregator: use `sslcommerz-integration`
  (the aggregator handles Nagad's cryptography)
- bKash: `bkash-integration`
- Settlement matching: `payment-reconciliation`

## Workflow

1. **Collect the onboarding facts** (not secrets): merchant ID, sandbox or live base URL,
   API version header value, whether the server IP must be whitelisted, key size. The
   merchant private key and Nagad public key are files the user keeps in a secret store;
   never ask for them in chat, never commit them, never log them. Generate the merchant
   key pair locally (`openssl genrsa -out merchant_private.pem 2048`, then
   `openssl rsa -in merchant_private.pem -pubout -out merchant_public.pem`) and share only
   the public key with Nagad, if the onboarding process asks for it.
2. **Initialize** (server):
   - Plaintext `{"merchantId", "datetime", "orderId", "challenge"}`. `datetime` is
     `yyyyMMddHHmmss` in **Asia/Dhaka** (UTC+6); `challenge` is a fresh random string.
   - Pre-flight it:
     ```bash
     python3 scripts/nagad_payload_check.py --sensitive init.json --step initialize
     ```
   - `sensitiveData` = base64(RSA-encrypt(compact JSON, Nagad public key, PKCS#1 v1.5));
     `signature` = base64(SHA256withRSA(compact JSON, merchant private key)). Sign the
     exact same bytes you encrypt.
   - POST to the initialize endpoint with `dateTime`, `sensitiveData`, `signature` and
     the `X-KM-*` headers. Decrypt the response `sensitiveData` with the merchant private
     key to get `paymentReferenceId` and Nagad's `challenge`; verify Nagad's signature
     with the Nagad public key when your document describes it.
3. **Complete**:
   - Plaintext `{"merchantId", "orderId", "currencyCode": "050", "amount", "challenge"}`,
     where `challenge` is the one **from the initialize response**, and `amount` is a
     string with at most 2 decimals computed on the server.
     ```bash
     python3 scripts/nagad_payload_check.py --sensitive complete.json --step complete \
       --init-challenge "$DECRYPTED_CHALLENGE" --amount 500.00
     ```
   - Encrypt + sign as before, POST with `merchantCallbackURL` (HTTPS) and optional
     `additionalMerchantInfo`. Redirect the customer to the returned `callBackUrl`.
4. **Callback + verify**:
   - Callback query includes `order_id`, `payment_ref_id`, `status`, `status_code`,
     `message`. Look up the order by your stored `orderId`; reject unknown ones.
   - Call the verify-payment endpoint with `payment_ref_id` server-side, save the JSON,
     then:
     ```bash
     python3 scripts/nagad_payload_check.py --callback "$QUERY_STRING" --verify verify.json \
       --order-id ORD1001A1 --amount 500.00
     ```
   - Mark paid only when verify says `Success`, and order id and amount match. Update
     idempotently (unique `issuerPaymentRefNo` / `paymentRefId`).
5. **Debug failures** with the table in [references/flow.md](references/flow.md#common-failures)
   (key formats, padding, time zone, IP whitelist, orderId reuse).
6. **Go-live**: new merchant ID and keys for live, base URL switched with them, server IP
   whitelisted if required, sandbox test evidence ready for Nagad.

## Output

```
Nagad review: Node/Express checkout
- datetime built with new Date().toISOString() -> UTC, wrong format       (fix: Dhaka yyyyMMddHHmmss)
- complete sends our own challenge, not the one from initialize           (fix)
- private key in repo config/keys/                                        (CRITICAL: remove, rotate with Nagad)
- callback marks paid on status=Success without verify call               (CRITICAL)
Pre-flight: init.json OK, complete.json OK (183 bytes < 245)
```
