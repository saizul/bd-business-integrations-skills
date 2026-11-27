# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | yes |

## What counts as a vulnerability

These skills guide AI agents through payment, courier and messaging integrations, so
unsafe guidance is treated like a code vulnerability:

- A script that prints a secret (store password, token, API key, private key) or writes it
  to a file
- A script that makes network calls, writes outside the output path it was given, or can
  be made to execute code through crafted JSON, query strings or CSV files
- A verification check that accepts a forged or altered payment: for example a callback,
  IPN or response that passes `bkash_callback_check.py`, `sslcz_ipn_verify.py` or
  `nagad_payload_check.py` although the amount, invoice, status or hash is wrong
- A `SKILL.md` workflow that tells the agent to mark orders paid from a redirect, call
  live refund/payment endpoints, or handle merchant credentials without asking the user
- Integration advice that is wrong in a way that lets attackers obtain goods without
  paying or abuse OTP/SMS sending

A check that misses a data-quality problem (false negative in reconciliation, an
unrecognised district spelling) is a normal bug: please open an issue.

## Reporting

Please **do not** open a public issue. Use
[GitHub private vulnerability reporting](https://github.com/saizul/bd-business-integrations-skills/security/advisories/new)
with the affected skill, version, impact and steps to reproduce. Remove real credentials,
customer data and transaction ids from examples.

You will get an answer within 5 working days. Fixes are released as soon as possible and
credited in the changelog unless you prefer otherwise.

Vulnerabilities in bKash, Nagad, SSLCommerz, couriers or SMS providers themselves should
be reported to those companies, not here.
