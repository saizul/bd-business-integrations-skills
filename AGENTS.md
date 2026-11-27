# AGENTS.md

Guidance for Codex CLI and other coding agents that use or work on this repository.

## Using the skills

The skills live in `skills/<name>/SKILL.md` and follow the Agent Skills format. Codex
discovers them when they are copied to `~/.agents/skills/` or `.agents/skills/` (see
README "Install"). If you are reading this file inside the repository instead:

1. Pick the skill whose `description` matches the user's request:

   | Request is about | Skill |
   | --- | --- |
   | bKash checkout, paymentID, trxID, bKash callbacks or refunds | `bkash-integration` |
   | Nagad checkout, sensitiveData, RSA keys, Nagad callbacks | `nagad-integration` |
   | SSLCommerz init, IPN, verify_sign, val_id validation | `sslcommerz-integration` |
   | Pathao / Steadfast / RedX booking, tracking, COD payouts | `courier-apis` |
   | SMS providers, OTP, masking, Bangla SMS length and cost | `sms-gateways` |
   | +880 phone validation, district / upazila names, address forms | `bd-phone-and-address` |
   | Mushak-6.3 invoices, BIN, SD/VAT math, amount in words | `vat-invoice-bd` |
   | gateway settlement reports vs orders, fees, refunds, deposits | `payment-reconciliation` |

2. Read that `SKILL.md` completely and follow its Workflow section in order.
3. Paths such as `scripts/x.py` and `references/y.md` are relative to the skill folder.
   `${CLAUDE_SKILL_DIR}` in the text means that folder; Codex does not expand it.
4. Read files in `references/` only when a workflow step points to them.

## Safety rules (apply to every skill)

- Never ask for, print, paste or commit merchant credentials: bKash username/password/
  app key/app secret, tokens, Nagad private keys, SSLCommerz store passwords, courier API
  keys, SMS API keys. Use environment variables or a secret manager. If the user pastes
  one, tell them to rotate it.
- The scripts are offline. Do not call live payment, refund, courier or SMS endpoints on
  the user's behalf; show the exact request and let the user run it, sandbox first.
- Never mark orders as paid, issue refunds, cancel parcels or send SMS from the agent
  session without the user's explicit confirmation of the exact list.
- Use only clearly fake values in examples and tests (`example.com`, `SBX...` ids,
  `01700000000`-style numbers, `000000001-0101` BINs).
- Settlement reports and order exports contain personal data. Work on them locally and
  quote only what is needed.
- API and legal details in the references are summaries; tell the user to confirm them
  in the official docs linked there. Do not present VAT guidance as tax advice.

## Working on this repository

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python tools/validate_skills.py   # frontmatter, sections, links, marketplace listing
ruff check . && ruff format --check .
pytest
```

- Scripts: Python 3.8+ standard library only, `#!/usr/bin/env python3`, `argparse` with
  `--help`, `--json` where output is structured, exit 0/1/2 (ok / findings / error).
- Scripts must stay standalone (one file each, no shared module) so a single skill folder
  can be copied on its own.
- Every script needs tests in `tests/test_<skill_with_underscores>.py` with fixtures in
  `tests/fixtures/<area>/`. Build fake secrets from pieces in test code so secret scanners
  do not match them.
- Keep each `SKILL.md` under 400 lines; move detail to `references/`.
- A new skill must be added to `.claude-plugin/marketplace.json` (`plugins[0].skills`), the
  README table, the table above, the bug report dropdown and `CHANGELOG.md`. The validator
  enforces the manifest.
