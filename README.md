# bd-business-integrations-skills

[![CI](https://github.com/saizul/bd-business-integrations-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/saizul/bd-business-integrations-skills/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/saizul/bd-business-integrations-skills?sort=semver)](https://github.com/saizul/bd-business-integrations-skills/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Stars](https://img.shields.io/github/stars/saizul/bd-business-integrations-skills?style=social)](https://github.com/saizul/bd-business-integrations-skills/stargazers)

**Agent Skills that help Claude Code and Codex integrate Bangladeshi business services - bKash, Nagad, SSLCommerz, Pathao/Steadfast/RedX, SMS gateways, VAT invoices - with tested offline scripts for the checks that cost money when they go wrong.**

Eight skills for the integrations every Bangladeshi website and app ends up building:
taking payments without marking unpaid orders as paid, booking couriers and getting COD
money back in full, sending OTPs that are cheap and hard to abuse, cleaning +880 numbers
and district names, printing Mushak-6.3 invoices, and reconciling settlements. Every
skill ships a standard-library-only Python script.

- **Verification first.** The payment skills treat callbacks and redirects as untrusted
  and check Execute/Query, IPN hashes and validation responses against your order
  (amount, currency, invoice, reused transaction ids) before fulfilment.
- **Safe by default.** Scripts are offline, never call a gateway, never need merchant
  credentials, and read secrets (the SSLCommerz store password for hash checks) only from
  environment variables without printing them. Fixtures use obviously fake sandbox values.
- **Honest about sources.** Provider APIs and VAT rules change. Every skill links the
  official documentation and marks details that must be confirmed there.
- **Tested.** 170+ tests with fixtures (bKash execute/query responses, signed SSLCommerz
  IPNs, Nagad payloads, courier settlements, gateway reports, Bangla SMS, invoices), run
  on Python 3.11-3.13 in CI.

## Skills

| Skill | What it does | Try asking |
| --- | --- | --- |
| [bkash-integration](skills/bkash-integration/SKILL.md) | Tokenized Checkout: grant/refresh token, create, callback, execute, query on timeout, refund, sandbox vs live, go-live checklist; script cross-checks callback + Execute/Query response + order (status, paymentID, trxID reuse, amount, invoice) | "Add bKash payment to my Laravel checkout" |
| [nagad-integration](skills/nagad-integration/SKILL.md) | Initialize -> complete -> callback -> verify, RSA encryption and SHA256withRSA signatures, Dhaka datetime, key formats, failure table; pre-flight script for sensitiveData (fields, datetime skew, challenge echo, RSA-2048 size) and callbacks | "Nagad says invalid signature - what is wrong?" |
| [sslcommerz-integration](skills/sslcommerz-integration/SKILL.md) | Session init, IPN listener, `verify_sign`/`verify_key` hash per the official library, Order Validation API, risk_level, refunds; script verifies an IPN and validation response against the order | "Write a secure SSLCommerz IPN handler in Node" |
| [courier-apis](skills/courier-apis/SKILL.md) | Pathao, Steadfast, RedX: auth, area lookup, create parcel, tracking webhooks, status mapping; script reconciles a COD settlement CSV against orders (mismatches, duplicates, partial, returns, payout math, COD fee) | "Steadfast paid us less this week - find which parcels" |
| [sms-gateways](skills/sms-gateways/SKILL.md) | OTP design, masking vs non-masking, Bangla Unicode cost, DLR, failover, SMS pumping; GSM-7/UCS-2 segment calculator (160/153, 70/67, extension chars, emoji) with GSM-7 suggestions, worst-case template variables and campaign cost | "How many SMS does this Bangla OTP template cost?" |
| [bd-phone-and-address](skills/bd-phone-and-address/SKILL.md) | +880 normalisation from any typed form (Bangla digits too), operator by prefix with MNP caveat, all 64 districts in English/Bangla with old spellings, upazila matching from CSV | "Clean the phone and district columns in orders.csv" |
| [vat-invoice-bd](skills/vat-invoice-bd/SKILL.md) | Mushak-6.3 field checklist, SD-then-VAT calculation, credit/debit notes, BIN format check; invoice JSON checker and amount in words (Bangla and English, lakh/crore) | "Generate a Mushak-6.3 invoice template with amount in words" |
| [payment-reconciliation](skills/payment-reconciliation/SKILL.md) | Match gateway settlement reports to orders: double charges, amount/currency mismatches, fees vs contract rate, refunds, pending-but-paid orders, bank deposit difference | "Reconcile the bKash November settlement with our orders" |

## Install

### Claude Code: plugin marketplace (recommended)

```text
/plugin marketplace add saizul/bd-business-integrations-skills
/plugin install bd-business-integrations-skills@bd-business-integrations-skills
```

Or from your shell:

```bash
claude plugin marketplace add saizul/bd-business-integrations-skills
claude plugin install bd-business-integrations-skills@bd-business-integrations-skills
```

Plugin skills are namespaced, e.g. `/bd-business-integrations-skills:bkash-integration`.
Claude also picks them up automatically when your request matches a skill's description.
Update later with `/plugin marketplace update bd-business-integrations-skills`.

### Claude Code: copy the skills

```bash
git clone https://github.com/saizul/bd-business-integrations-skills.git
# all projects (personal skills)
mkdir -p ~/.claude/skills && cp -r bd-business-integrations-skills/skills/* ~/.claude/skills/
# or just one project
mkdir -p .claude/skills && cp -r bd-business-integrations-skills/skills/bkash-integration .claude/skills/
```

Each release also has one zip per skill and an all-skills zip under
[Releases](https://github.com/saizul/bd-business-integrations-skills/releases).

### Codex CLI

Codex reads skills from `~/.agents/skills` (all repositories) and `.agents/skills` in a
repository (from the current directory up to the repository root):

```bash
git clone https://github.com/saizul/bd-business-integrations-skills.git
mkdir -p ~/.agents/skills && cp -r bd-business-integrations-skills/skills/* ~/.agents/skills/
# or per repository
mkdir -p .agents/skills && cp -r bd-business-integrations-skills/skills/sslcommerz-integration .agents/skills/
```

Codex also ships a `$skill-installer` skill that can install skills from a GitHub
repository; ask it to install from `saizul/bd-business-integrations-skills`. Skill
locations and the installer are described in the
[Codex skills documentation](https://developers.openai.com/codex/skills); check it if your
Codex version behaves differently. [AGENTS.md](AGENTS.md) explains how Codex and other
agents should use these skills.

### Any other agent

The skills follow the open [Agent Skills format](https://agentskills.io/specification):
a folder with `SKILL.md` (YAML frontmatter + instructions), `scripts/` and `references/`.
Point your agent at the folder, or run the scripts yourself; every script has `--help`.

## Usage examples

```text
> Customers say they paid with bKash but orders stay "pending". Here is our callback controller.
  (Finds the controller trusts ?status=success, adds server-side Execute with a Query
   fallback, idempotent update with a unique trxID index, and runs bkash_callback_check.py
   on the saved sandbox response to prove the amount/invoice checks.)

> Write the SSLCommerz IPN endpoint for our Django shop.
  (Hash check exactly as the official library computes it, Order Validation API call,
   risk_level hold queue; sslcz_ipn_verify.py confirms the implementation on a signed
   sandbox IPN.)

> Our OTP SMS costs 2 credits in Bangla. Can we make it 1?
  (sms_segments.py shows 76 UCS-2 units; suggests a 64-unit version, or GSM-7 English.)
```

Run the scripts directly too:

```bash
python3 skills/bkash-integration/scripts/bkash_callback_check.py --callback "$CALLBACK_URL" --response execute.json --invoice INV-1001 --amount 1250.00
SSLCZ_STORE_PASSWD=... python3 skills/sslcommerz-integration/scripts/sslcz_ipn_verify.py ipn.txt --tran-id ORD-1001 --amount 1500
python3 skills/nagad-integration/scripts/nagad_payload_check.py --sensitive init.json --step initialize
python3 skills/courier-apis/scripts/cod_reconcile.py --orders orders.csv --settlement steadfast.csv --cod-fee-rate 0.01
python3 skills/sms-gateways/scripts/sms_segments.py "আপনার ওটিপি 482913"
python3 skills/bd-phone-and-address/scripts/bd_phone.py --csv orders.csv --column phone --out clean.csv
python3 skills/bd-phone-and-address/scripts/bd_district.py Chittagong Comilla যশোর
python3 skills/vat-invoice-bd/scripts/mushak_check.py invoice.json
python3 skills/vat-invoice-bd/scripts/amount_words.py 125000.50
python3 skills/payment-reconciliation/scripts/settlement_reconcile.py --orders orders.csv --settlement bkash.csv --fee-rate 0.015
```

## How skills work

At startup the agent loads only each skill's `name` and `description` (about 100 tokens
each). When your request matches a description, it reads that skill's `SKILL.md`: the
workflow, decision points and safety rules. Longer material (API summaries, checklists,
playbooks) lives in `references/` and is read only when a step needs it. Scripts run as
normal commands, so their output is exact and repeatable.

```
skills/<skill-name>/
  SKILL.md          frontmatter (name, description) + workflow
  scripts/          standalone Python 3 helpers (stdlib only, --help, --json)
  references/       API summaries, checklists, playbooks
```

## FAQ

**Do the scripts call bKash, Nagad, SSLCommerz or the couriers?**
No. They work on responses, payloads and CSV reports you saved. Nothing is sent
anywhere; no telemetry. Your application makes the API calls.

**Do I need to give the agent my merchant credentials?**
No, and you should not. Keep them in environment variables or a secret manager. The only
script that needs a secret is the SSLCommerz hash check, which reads the store password
from `SSLCZ_STORE_PASSWD` and never prints it. If a credential ends up in chat or a
repository, rotate it.

**Are the API details official?**
They are summaries of public documentation and widely used open-source integrations,
written in late 2026, and every reference page says which parts to verify. The official
docs and the documents your provider sends with your credentials win.

**Is the VAT skill tax advice?**
No. It checks invoice fields and arithmetic against the Mushak-6.3 layout. Rates and
treatment come from NBR and the yearly Finance Act; confirm with a VAT professional.

**Can I use the scripts in CI or cron?**
Yes: every script supports `--json` and exits 1 on findings, 2 on input errors.

## Roadmap

Ideas for new skills (great first contributions; see [CONTRIBUTING.md](CONTRIBUTING.md)):

- `rocket-upay-integration` - Rocket (DBBL) and Upay merchant payments
- `aamarpay-shurjopay-integration` - other aggregators: init, IPN/verify, refunds
- `bkash-agreement-payments` - saved-wallet (agreement) flows and subscriptions
- `bd-payroll-and-tax` - salary sheets, TDS on salary, e-TIN format checks
- `ecourier-paperfly-carrybee` - more courier APIs with the same reconciliation model
- `bangla-pdf-invoices` - Bangla fonts, shaping and PDF generation pitfalls
- `bd-ecommerce-compliance` - Digital Commerce Operation Guidelines checklist (delivery times, refunds, escrow)
- `bd-holidays-and-business-days` - settlement date calculation with Bangladeshi holidays

## Contributing

Contributions are welcome: API updates with links to official docs, new checks, new
skills, redacted fixtures from real integrations, fixes and better docs. Read
[CONTRIBUTING.md](CONTRIBUTING.md) for the skill template, the quality bar and how to run
the validator and tests:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python tools/validate_skills.py && ruff check . && ruff format --check . && pytest
```

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md) and report security issues
privately as described in [SECURITY.md](SECURITY.md).

bKash, Nagad, SSLCommerz, Pathao, Steadfast, RedX and other names are trademarks of their
owners. This project is independent and not affiliated with or endorsed by any of them.

## License

[MIT](LICENSE) (c) Saizul Amin
