# SSLCommerz API flow summary

> Orientation only, from the public developer docs and the official PHP library as of
> late 2026. Confirm hosts, paths, field names and refund endpoints at
> https://developer.sslcommerz.com for your store's API version.

## Hosts

| Environment | Host |
| --- | --- |
| Sandbox | `https://sandbox.sslcommerz.com` |
| Live | `https://securepay.sslcommerz.com` |

## Calls

| Purpose | Path | Notes |
| --- | --- | --- |
| Create session | POST `/gwprocess/v4/api.php` | form-encoded; response `status`, `sessionkey`, `GatewayPageURL`, `failedreason` |
| Order validation | GET `/validator/api/validationserverAPI.php?val_id=&store_id=&store_passwd=&v=1&format=json` | `status` `VALID` / `VALIDATED` / `INVALID_TRANSACTION` |
| Transaction query by session / tran_id | `/validator/api/merchantTransIDvalidationAPI.php` | use for "did this tran_id get paid?" checks |
| Refund + refund status | `/validator/api/merchantTransIDvalidationAPI.php` with refund parameters | needs `bank_tran_id`, `refund_amount`, `refund_remarks`; check docs |

## IPN / success POST fields (common)

`status` (`VALID`, `FAILED`, `CANCELLED`, `UNATTEMPTED`, `EXPIRED`), `tran_id`, `val_id`,
`amount`, `store_amount` (after fees), `currency`, `bank_tran_id`, `card_type`,
`card_no` (masked), `card_issuer`, `card_brand`, `card_issuer_country`,
`currency_type`, `currency_amount`, `currency_rate`, `risk_level`, `risk_title`,
`value_a`..`value_d`, `tran_date`, `verify_sign`, `verify_key`.

## Hash verification

From `SslCommerzNotification::SSLCOMMERZ_hash_verify` in the official PHP library:

```
keys = verify_key.split(",")
data = {k: post[k] for k in keys if k in post}
data["store_passwd"] = md5(store_passwd)
s = "&".join(f"{k}={data[k]}" for k in sorted(data))
valid = md5(s) == verify_sign
```

Notes:

- Use the raw POST values (strings) exactly as received; do not reformat amounts.
- The hash is MD5, so it is an integrity check bound to your store password, not strong
  cryptography; that is why the validation API call is mandatory.
- If `amount`, `tran_id` or `status` is not listed in `verify_key`, do not trust those
  fields from the POST; take them from the validation API response.

## Amount checks

- BDT orders: compare `amount` with the order total.
- Multi-currency (store initiated in USD etc.): compare `currency_type` and
  `currency_amount` with what you initiated; `amount` is then the converted BDT value.
- `store_amount` is what you receive after the gateway fee; use it in reconciliation.

## Common mistakes

- Marking paid on the success redirect only
- Re-using `tran_id` for retries (use a new one per attempt, link to the order)
- No IPN URL configured in the merchant panel (or it points at a staging host)
- IPN endpoint behind login, CSRF protection or a WAF rule that blocks the POST
- Comparing amounts as floats; ignoring `risk_level`
- Logging the whole POST including `store_passwd` from the init request
