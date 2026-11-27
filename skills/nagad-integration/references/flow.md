# Nagad checkout: flow, cryptography and failures

> Orientation from Nagad's merchant integration material and widely used open-source
> SDKs, as of late 2026. Endpoint paths, header values and field names differ between
> API versions; use the document and sample code Nagad provided to the merchant as the
> source of truth.

## Endpoints (verify)

| Step | Method + path |
| --- | --- |
| Initialize | POST `{base}/api/dfs/check-out/initialize/{merchantId}/{orderId}` |
| Complete | POST `{base}/api/dfs/check-out/complete/{paymentReferenceId}` |
| Verify | GET `{base}/api/dfs/verify/payment/{paymentReferenceId}` |

Sandbox and live base URLs are given during onboarding (open-source SDKs commonly use a
`sandbox.mynagad.com` host for sandbox and `api.mynagad.com` for live; confirm yours).

Headers commonly required: `Content-Type: application/json`, `X-KM-Api-Version`
(e.g. `v-0.2.0`), `X-KM-IP-V4` (client IP), `X-KM-Client-Type` (`PC_WEB`,
`MOBILE_WEB`, `MOBILE_APP`, ...).

## Request bodies

Initialize body: `accountNumber` (optional, payer), `dateTime`, `sensitiveData`, `signature`.

Complete body: `sensitiveData`, `signature`, `merchantCallbackURL`,
`additionalMerchantInfo` (optional object).

## Cryptography

| Item | Algorithm |
| --- | --- |
| `sensitiveData` you send | RSA encrypt with **Nagad public key**, PKCS#1 v1.5 padding, base64 |
| `signature` you send | SHA256withRSA (RSASSA-PKCS1-v1_5) with **merchant private key**, base64 |
| `sensitiveData` you receive | RSA decrypt with **merchant private key** |
| `signature` you receive | verify with **Nagad public key** |

Size: RSA-2048 with PKCS#1 v1.5 encrypts at most 245 bytes. Keep the JSON compact
(`json.dumps(obj, separators=(",", ":"))`, `JSON.stringify(obj)`), use short order ids.

Key formats: keys are often delivered as a bare base64 string. Wrap it in PEM headers
(`-----BEGIN PUBLIC KEY-----` / `-----BEGIN PRIVATE KEY-----`, 64-char lines) or load
it as DER, depending on the library. PKCS#1 (`BEGIN RSA PRIVATE KEY`) vs PKCS#8
(`BEGIN PRIVATE KEY`) matters for some libraries.

Python example (application code, `cryptography` package, not part of this repo's scripts):

```python
import base64, json
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

payload = json.dumps(data, separators=(",", ":")).encode()
nagad_pub = serialization.load_pem_public_key(NAGAD_PUBLIC_PEM)
merchant_priv = serialization.load_pem_private_key(MERCHANT_PRIVATE_PEM, password=None)
sensitive = base64.b64encode(nagad_pub.encrypt(payload, padding.PKCS1v15())).decode()
signature = base64.b64encode(merchant_priv.sign(payload, padding.PKCS1v15(), hashes.SHA256())).decode()
```

## Common failures

| Symptom | Usual cause |
| --- | --- |
| Invalid signature | Signed different bytes than encrypted (pretty-printed vs compact JSON), wrong key, SHA1 instead of SHA256 |
| Decryption failed at Nagad | Encrypted with your own public key instead of Nagad's; OAEP instead of PKCS#1 v1.5; payload over 245 bytes |
| Cannot decrypt Nagad's response | Wrong private key, PKCS#1/PKCS#8 loading mismatch, base64 with line breaks |
| Invalid datetime / request expired | UTC or local server time instead of Asia/Dhaka; format not `yyyyMMddHHmmss`; server clock drift (use NTP) |
| Duplicate / invalid order | orderId reused across attempts, or contains characters Nagad rejects |
| Works in sandbox, fails live | Live merchant ID / keys not switched together with the base URL; server IP not whitelisted |
| Customer paid, order pending | Callback URL unreachable, or handler waits for the redirect instead of calling verify |
| Amount mismatch | Floats; amount computed in the browser |

## Callback

Callback parameters typically include `merchant`, `order_id`, `payment_ref_id`, `status`
(`Success`, `Aborted`, `Cancelled`, ...), `status_code`, `message`, `payment_dt`,
`issuer_payment_ref`. Always verify with the verify endpoint before fulfilment.
