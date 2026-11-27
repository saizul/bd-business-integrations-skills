# Bangladesh SMS notes

> These points summarise common practice and public guidance as of late 2026. BTRC
> (Bangladesh Telecommunication Regulatory Commission) directives and operator policies
> change; confirm current rules, sender-ID approval steps and pricing with your SMS
> provider and https://www.btrc.gov.bd before relying on them.

## Masking vs non-masking

| | Masking | Non-masking |
| --- | --- | --- |
| Sender shown | Brand name (alphanumeric, typically up to 11 characters) | A number assigned by the provider |
| Setup | Sender ID registration through the provider, with business documents; takes days to weeks | Usually immediate after account approval |
| Price | Usually higher per SMS | Usually lower |
| Replies | Customer cannot reply | Depends on the number type |
| Typical use | OTP, banking, order updates where brand trust matters | Early stage, internal alerts |

Sender IDs may be approved per operator; delivery to one operator can fail while another
works until all approvals are in place.

## Content and timing

- Promotional SMS is subject to restrictions (consent, opt-out, sending-time windows set
  by the regulator/operators). Transactional and OTP traffic is generally exempt from
  time windows but must not contain promotions; ask the provider how they classify routes.
- Avoid URL shorteners in transactional SMS; operators and users treat them as spam.
- Templates may need pre-approval for some routes; keep the variable parts small.

## Encoding

- Bangla script is in Unicode block U+0980-U+09FF and always needs UCS-2.
- The danda `।` is U+0964 (Devanagari block) and also forces UCS-2.
- Conjuncts (যুক্তবর্ণ) are several code points (consonant + virama U+09CD + consonant);
  each counts as one unit, so "ক্ষ" costs 3 units.
- Many provider APIs need an explicit Unicode flag or `type=unicode`; without it Bangla
  arrives as `?`. Some providers bill by their own counting (for example a flat 70 per part
  even for multi-part messages); check the invoice against `sms_segments.py` once.

## Provider integration checklist

- [ ] API key / password in env or secret manager; IP allowlist at the provider if offered
- [ ] Numbers normalised to the format the provider wants (`8801XXXXXXXXX` or `01XXXXXXXXX`)
- [ ] Timeouts (5-10 s), retries with backoff only for network/5xx errors
- [ ] Provider message id stored; DLR webhook or polling implemented
- [ ] Balance / credit monitoring with an alert threshold
- [ ] Second provider behind the same interface for failover
- [ ] Test on all four operators (Grameenphone, Robi/Airtel, Banglalink, Teletalk)
