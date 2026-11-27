# OTP design checklist

| Item | Recommendation |
| --- | --- |
| Code | 6 digits from a cryptographically secure generator (`secrets.randbelow(10**6)`, `crypto.randomInt(0, 1e6)`, `random_int()` in PHP); zero-pad |
| Storage | Hash (HMAC-SHA256 with a server key, or bcrypt) + phone + purpose + expiry + attempts; never store or log the plain code |
| Expiry | 2-5 minutes; tell the user the time in the SMS |
| Single use | Delete or mark used on success; one active code per phone + purpose |
| Attempts | 3-5 wrong attempts -> invalidate the code |
| Resend | 30-60 s cooldown, growing; new code on resend (invalidate old) |
| Caps | per phone (e.g. 5/day), per IP, per device/session, global per minute; alert on spikes |
| Bot protection | CAPTCHA / challenge before first send to an unseen number, or after N sends |
| Errors | Same response whether or not the number has an account ("If this number is registered, we sent a code") |
| Comparison | Constant-time compare (`hmac.compare_digest`, `crypto.timingSafeEqual`, `hash_equals`) |
| Message | Code first, brand, validity, "do not share"; no links in OTP SMS |
| Purpose binding | Code for login cannot be used for password reset or payment confirmation |
| Android autofill | If you use the SMS Retriever API, append the app hash exactly as Google documents |
| Logging | Log send events and provider message ids, not codes |

## SMS pumping (toll fraud)

Attackers trigger OTPs to premium or foreign numbers to earn revenue share. Mitigate with:
allow only `+8801XXXXXXXXX` unless you serve other countries, caps above, CAPTCHA,
anomaly alerts on send volume per prefix, and a daily budget at the provider.

## Example templates

English (GSM-7, one part):

```
482913 is your ExampleShop code. Valid for 3 minutes. Never share it with anyone.
```

Bangla (UCS-2; check with `sms_segments.py`, aim for <= 70 units):

```
ExampleShop কোড: 482913। ৩ মিনিট বৈধ। কাউকে জানাবেন না।
```

ASCII digits in Bangla text are fine and easier to type into the app than Bangla digits.
