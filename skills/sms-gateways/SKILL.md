---
name: sms-gateways
description: Send transactional and OTP SMS in Bangladesh through local gateways (SSL Wireless, BulkSMSBD, Alpha SMS, MiM, Banglalink/GP/Robi enterprise APIs, and others) - masking vs non-masking sender IDs and registration, OTP design (length, expiry, attempt limits, rate limits, hashing, resend cooldown), Bangla Unicode messages and cost, delivery reports, provider failover and template hygiene. Includes a segment calculator script for GSM-7 vs UCS-2 (160/153 and 70/67 rules, extension characters, emoji, Bangla code points) that explains which characters force Unicode and suggests GSM-7 replacements, sizes templates with worst-case placeholder values and estimates campaign cost. Use when the user adds SMS or OTP login, picks a BD SMS provider, asks "how many SMS will this Bangla message cost", sees messages split or garbled Bangla, or asks about masking SMS / sender ID.
license: MIT
compatibility: Python 3.8+ standard library only. The script is offline and never sends SMS.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# SMS gateways and OTP in Bangladesh

Two goals: OTPs that cannot be brute-forced or abused for SMS pumping, and messages
whose length and encoding (cost) are known before they are sent.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).
Regulatory and provider details (BTRC sender-ID rules, masking approval, promotional
time windows, prices) change; [references/bd-sms-notes.md](references/bd-sms-notes.md)
summarises them with pointers, and the user must confirm with their provider.

## When to use

- Adding OTP / 2FA / phone verification, order status SMS, delivery notifications
- Choosing or switching a BD SMS provider; failover between two providers
- Bangla SMS templates: cost, splitting, garbled characters
- "Masking" (brand sender ID) vs "non-masking" (numeric sender) questions

## When not to use

- Normalising the phone numbers themselves: `bd-phone-and-address` (run it before sending)
- Marketing campaign strategy and consent copy beyond the technical rules
- WhatsApp / Viber business messaging (different APIs and rules)

## Workflow

1. **Classify the traffic.** OTP/transactional vs promotional. They often need different
   routes, sender IDs and approval at the provider; promotional SMS has extra
   restrictions. Ask which provider and account type the user has.
2. **Sender ID.** Masking = alphanumeric brand name (e.g. `EXAMPLESHOP`), registered
   through the provider with documents; non-masking = numeric sender, quicker to start.
   Plan the lead time for masking approval; do not hard-code the sender ID.
3. **Measure every template** (with realistic placeholder values):
   ```bash
   python3 scripts/sms_segments.py "Your ExampleShop OTP is 482913. Valid 5 min. Do not share."
   python3 scripts/sms_segments.py --file templates/otp_bn.txt --max-parts 2 --json
   python3 scripts/sms_segments.py "Hi {name}, order {order} is on the way" \
     --var name=25:bn --var order=12 --recipients 20000 --price-per-part 0.35
   ```
   - Templates: `--var NAME=LEN` fills `{NAME}` / `{{NAME}}` with the longest realistic
     value (`:bn` = Bangla, which also flips an English template to UCS-2). Placeholders
     without `--var` are counted as written and listed, so size them all.
   - `--recipients` with `--price-per-part` prints the campaign cost (parts x recipients x
     price, in the provider's currency).
   - Bangla (or any curly quote, en dash, emoji) -> UCS-2: 70 units, 67 per part.
   - Keep OTP SMS to one part where possible: English OTP in GSM-7, or a short Bangla
     text. The script lists offending characters and a GSM-7 alternative.
   - Use `--max-parts` in CI to stop templates from silently growing.
4. **Design the OTP** (details in [references/otp.md](references/otp.md)):
   6 digits from a CSPRNG (`secrets.randbelow`, `crypto.randomInt`), store only a hash
   plus expiry (2-5 minutes), single use, max 3-5 verification attempts, resend cooldown
   (30-60 s) and per-number / per-IP / per-device daily caps, generic error messages.
   Put the code early in the text and name the brand; add "do not share".
5. **Integrate the provider API.** API keys in env / secret manager; send from a
   background job with timeouts and retries on network errors only (not on "invalid
   number"); store the provider message id; consume delivery reports (DLR) via webhook or
   polling. Set the provider's Unicode/`type` parameter when the script says UCS-2,
   otherwise Bangla arrives as `????`.
6. **Abuse protection.** CAPTCHA or proof-of-work before sending to new numbers, block
   non-BD numbers unless needed, alert on spikes (SMS pumping), cap spend per day at the
   provider.
7. **Failover.** A second provider behind the same interface; switch on provider errors
   or DLR failure rates, never send the same OTP twice through both without reason.
8. **Verify**: send to test numbers on each operator (GP, Robi/Airtel, Banglalink,
   Teletalk), check sender ID, Unicode rendering, delivery time, DLR status.

## Output

```
SMS plan: ExampleShop OTP + order updates (provider: <user's provider>, non-masking now, masking applied)
Templates
  otp_en      GSM-7  1 part  (62/160)
  otp_bn      UCS-2  2 parts (76 units) -> shortened to 1 part (64/70)
  shipped_bn  UCS-2  2 parts; curly apostrophe removed from English variant -> GSM-7 1 part
OTP: 6 digits, hashed, 3 min expiry, 5 attempts, 60 s resend, 5/day per number, CAPTCHA after 2
Risks: no DLR handling yet; no daily spend cap at provider
```
