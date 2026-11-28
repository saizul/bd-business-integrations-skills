# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [Unreleased]

### Added

- `sms-gateways`: `sms_segments.py --var NAME=LEN[:bn]` fills `{NAME}` and `{{NAME}}`
  template placeholders with worst-case filler (GSM-7 or Bangla) before counting, and
  lists placeholders that were left unfilled; `--recipients` with `--price-per-part`
  adds a campaign cost estimate to text and JSON output.

## [0.1.0] - 2026-11-27

### Added

- `bkash-integration`: Tokenized Checkout workflow (token grant/refresh, create, callback,
  execute, query fallback, refund), API summary, go-live checklist and
  `bkash_callback_check.py` (callback status, paymentID, trxID reuse, amount, currency,
  invoice and intent checks).
- `nagad-integration`: initialize/complete/verify flow, RSA and signature notes, failure
  table and `nagad_payload_check.py` (required fields, Dhaka datetime and skew, orderId,
  challenge echo, currency code 050, amount decimals, RSA-2048 size, callback + verify).
- `sslcommerz-integration`: session init, IPN, validation API, risk handling, checklist and
  `sslcz_ipn_verify.py` (verify_sign/verify_key hash as in the official library, status,
  tran_id, amount, currency, risk, validation response, test signing).
- `courier-apis`: Pathao, Steadfast and RedX API overview, status mapping and
  `cod_reconcile.py` (COD settlement vs orders with auto-detected columns).
- `sms-gateways`: OTP design, masking/non-masking, BD SMS notes and `sms_segments.py`
  (GSM-7/UCS-2 segment calculator with Bangla and look-alike character hints).
- `bd-phone-and-address`: `bd_phone.py` (+880 normalisation, operator by prefix, CSV) and
  `bd_district.py` (64 districts in English/Bangla with old spellings, upazila CSV matching).
- `vat-invoice-bd`: Mushak-6.3 field reference, `mushak_check.py` (fields, BIN format,
  SD/VAT math, totals) and `amount_words.py` (Bangla/English amount in words, lakh/crore).
- `payment-reconciliation`: playbook and `settlement_reconcile.py` (gateway report vs
  orders: duplicates, mismatches, fees, refunds, missing settlements, bank deposit).
- Claude Code plugin marketplace manifest, `tools/validate_skills.py`, CI and release workflows.

[Unreleased]: https://github.com/saizul/bd-business-integrations-skills/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/saizul/bd-business-integrations-skills/releases/tag/v0.1.0
