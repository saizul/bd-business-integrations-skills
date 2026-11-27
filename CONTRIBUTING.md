# Contributing to bd-business-integrations-skills

Thank you for helping! API updates, new checks, new skills, redacted fixtures from real
integrations and clearer docs are all welcome.

- [Ways to contribute](#ways-to-contribute)
- [Good first issues](#good-first-issues)
- [Development setup](#development-setup)
- [Repository layout](#repository-layout)
- [Write a new skill](#write-a-new-skill)
- [Quality bar](#quality-bar)
- [Pull request process](#pull-request-process)

## Ways to contribute

| Size | Idea |
| --- | --- |
| 10 minutes | Fix a typo, update an endpoint that changed (with a link to the official docs) |
| 30 minutes | Add a fixture that triggers a false positive or a missed finding |
| 1-2 hours | Add a check or an option to an existing script |
| Half a day | Write a new skill from the template |

Comment on an issue before you start so nobody else picks the same one.

## Good first issues

Each of these is self-contained and touches one script and its test file.

1. **bkash-integration: refund response check.** Add `--refund` mode to
   `bkash_callback_check.py` that checks a refund response (`refundTrxID`, status,
   amount <= paid minus earlier refunds from a `--refunded` value).
2. **sslcommerz-integration: init response check.** Validate a session-init response
   (`status == "SUCCESS"`, `GatewayPageURL` on the expected host for sandbox/live).
3. **nagad-integration: callback status codes.** Map known `status_code` values from the
   official docs to readable messages in `nagad_payload_check.py`.
4. **courier-apis: status map file.** Accept `--status-map statuses.json` so couriers'
   raw statuses can be mapped without editing the script.
5. **courier-apis: per-zone delivery charges.** Compare delivery charge with a rate table
   CSV (`zone,weight_kg,charge`) instead of a single expected value.
6. **sms-gateways: CSV of templates.** Accept a CSV (`name,text`) and report parts per
   template, failing CI when any exceeds `--max-parts`.
7. **bd-phone-and-address: postcode check.** Add a `--postcode` validator (4 digits, Bangla
   digits converted) with tests.
8. **bd-phone-and-address: division filter.** `bd_district.py --list --division Sylhet`.
9. **vat-invoice-bd: VAT-inclusive prices.** Option to back-calculate value, SD and VAT
   from inclusive prices and report rounding adjustments.
10. **vat-invoice-bd: credit note check.** Validate a Mushak-6.7 style credit note JSON
    referencing the original invoice number and date.
11. **payment-reconciliation: date window.** `--since/--until` to suppress
    `missing_settlement` for orders outside the report window.
12. **New skill: `rocket-upay-integration`** (see the roadmap in the README).

## Development setup

```bash
git clone https://github.com/saizul/bd-business-integrations-skills.git
cd bd-business-integrations-skills
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt

python tools/validate_skills.py   # SKILL.md frontmatter, sections, links, marketplace listing
ruff check . && ruff format --check .
pytest
```

To try your changes in Claude Code, either copy a skill to `~/.claude/skills/` or add your
checkout as a local marketplace:

```bash
claude plugin marketplace add ./bd-business-integrations-skills
claude plugin install bd-business-integrations-skills@bd-business-integrations-skills
```

For Codex, copy the skill folder to `~/.agents/skills/`.

## Repository layout

```
.claude-plugin/
  marketplace.json      marketplace + plugin entry listing every skill
  plugin.json           plugin manifest (name, version, author)
skills/<name>/
  SKILL.md              frontmatter + workflow (the part agents read)
  scripts/*.py          standalone helpers, Python 3.8+ stdlib only
  references/*.md       API summaries, checklists, playbooks loaded on demand
templates/skill/        copy this to start a new skill
tests/
  test_<skill>.py       one test module per skill
  fixtures/<area>/      fake responses, payloads, CSV reports
tools/validate_skills.py
```

## Write a new skill

1. Open a "New skill proposal" issue first, with links to the official sources.
2. Copy the template:
   ```bash
   cp -r templates/skill skills/my-skill
   mv skills/my-skill/scripts/your_script.py skills/my-skill/scripts/my_check.py
   ```
3. Edit `SKILL.md`:
   - `name` equals the folder name: lowercase letters, digits, single hyphens, max 64 chars.
   - `description` (max 1024 chars) says **what** it does with concrete keywords and **when**
     to use it, starting the second part with "Use when ...". List the provider names,
     field names and error messages users actually type.
   - Required sections: `## When to use`, `## When not to use`, `## Workflow`, `## Output`.
   - Workflow steps are imperative and numbered, with exact commands, decision points and
     the point where the agent must ask before anything touches money or customers.
   - Keep it under 400 lines; move API tables and checklists to `references/`, and say at
     the top of each reference what must be verified in the official docs.
4. Write the script: `argparse` with a useful `--help`, `--json` output, exit codes
   0 (ok) / 1 (findings) / 2 (error), offline, no credentials (or read from an env var and
   never printed), decimals for money.
5. Add `tests/test_my_skill.py` with fixtures in `tests/fixtures/<area>/`. Cover a bad
   input, a good input with no findings, edge cases and the CLI exit codes.
6. Add the skill to `.claude-plugin/marketplace.json` (`plugins[0].skills`), the README
   skills table, the table in `AGENTS.md`, the bug report dropdown and `CHANGELOG.md`
   under "Unreleased".
7. Run the validator, ruff and pytest.

## Quality bar

- **Grounded in official sources.** Endpoints, field names, status values and legal rules
  must come from the provider's or regulator's documentation. Link it. If you could not
  confirm something, write "verify" next to it instead of guessing.
- **Money-safe.** Never treat a browser redirect as proof of payment. Compare amounts with
  `Decimal`. Make order updates idempotent.
- **Safety first.** A skill must never tell the agent to call live payment, refund,
  courier or SMS endpoints, or to handle credentials, without the user confirming.
- **Fake data only.** No real merchant credentials, customer names, phone numbers,
  transaction ids or BINs in fixtures. Use `SBX`-prefixed ids, `example.com` and
  placeholder numbers; build fake secrets from pieces so scanners do not match them.
- **Low false positives.** If a check is often wrong, make it a warning or drop it.

## Pull request process

1. Fork, create a branch, make focused commits.
2. Make sure CI passes locally (validator, ruff, pytest).
3. Fill in the pull request template.
4. A maintainer reviews within a few days. Small, focused pull requests are merged fastest.

By contributing you agree that your contributions are licensed under the MIT License.
