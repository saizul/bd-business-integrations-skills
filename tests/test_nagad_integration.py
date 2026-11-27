import json
from datetime import datetime, timezone

from conftest import fixture, load_script, run_script

SKILL = "nagad-integration"
SCRIPT = "nagad_payload_check.py"
mod = load_script(SKILL, SCRIPT)
NOW = datetime(2026, 11, 20, 9, 5, 0, tzinfo=timezone.utc)  # 15:05 in Dhaka
CH = "0f1e2d3c4b5a69788796a5b4c3d2e1f0"
REF = "MTEyMDE1MDQwNTAwMDAwMDAwMDAwMDAwMDA="
CB = f"https://shop.example.com/nagad/cb?merchant=000000000000000&order_id=ORD1001A1&payment_ref_id={REF}&status=Success&status_code=00_0000_000&message=Successful"


def load(name):
    return json.loads(fixture("nagad", name).read_text())


def codes(findings):
    return {f["code"] for f in findings}


def test_rsa_limit():
    assert mod.rsa_max_plaintext(2048) == 245
    assert mod.rsa_max_plaintext(4096) == 501


def test_initialize_good():
    assert mod.check_sensitive(load("init-good.json"), "initialize", NOW) == []


def test_initialize_bad():
    got = codes(mod.check_sensitive(load("init-bad.json"), "initialize", NOW))
    assert {"merchant_id.format", "order_id.format", "order_id.length", "challenge.weak", "datetime.format"} <= got


def test_utc_instead_of_dhaka_hint():
    data = {**load("init-good.json"), "datetime": "20261120090405"}
    findings = mod.check_sensitive(data, "initialize", NOW)
    msg = next(f["message"] for f in findings if f["code"] == "datetime.skew")
    assert "UTC" in msg


def test_complete_good_and_bad():
    assert mod.check_sensitive(load("complete-good.json"), "complete", init_challenge=CH, amount="500") == []
    got = codes(mod.check_sensitive(load("complete-bad.json"), "complete", init_challenge=CH, amount="500"))
    assert {"currency.code", "amount.decimals", "challenge.mismatch", "sensitive.type", "amount.mismatch"} <= got


def test_missing_fields_and_bad_amount():
    got = codes(mod.check_sensitive({"merchantId": "1", "amount": "-5"}, "complete"))
    assert "sensitive.missing" in got and "amount.invalid" in got


def test_too_large_for_rsa():
    data = {**load("init-good.json"), "challenge": "x" * 300}
    assert "rsa.too_large" in codes(mod.check_sensitive(data, "initialize", NOW))
    assert "rsa.too_large" not in codes(mod.check_sensitive(data, "initialize", NOW, key_bits=4096))


def test_callback_and_verify():
    cb = mod.parse_query(CB)
    assert cb["payment_ref_id"] == REF
    assert mod.check_callback(cb, load("verify-success.json"), "ORD1001A1", "500") == []
    assert codes(mod.check_callback(cb, None, "ORD1001A1", "500")) == {"verify.missing"}
    bad = {**load("verify-success.json"), "status": "Aborted", "amount": "5.00", "paymentRefId": "other"}
    got = codes(mod.check_callback(cb, bad, "ORD9", "500"))
    assert {"verify.status", "verify.amount", "verify.payment_ref_id", "verify.order_id", "callback.order_id"} <= got
    got = codes(mod.check_callback(mod.parse_query("?status=Aborted&order_id=X"), None, None, None))
    assert {"callback.status", "callback.payment_ref_id"} <= got
    assert "verify.amount" in codes(mod.check_callback(cb, {"status": "Success"}, None, "500"))


def test_cli():
    r = run_script(
        SKILL,
        SCRIPT,
        "--sensitive",
        str(fixture("nagad", "init-good.json")),
        "--step",
        "initialize",
        "--now",
        "2026-11-20T15:05:00",
    )
    assert r.returncode == 0 and "OK" in r.stdout
    r = run_script(
        SKILL, SCRIPT, "--sensitive", str(fixture("nagad", "complete-bad.json")), "--step", "complete", "--json"
    )
    assert r.returncode == 1 and json.loads(r.stdout)["ok"] is False
    r = run_script(
        SKILL,
        SCRIPT,
        "--callback",
        CB,
        "--verify",
        str(fixture("nagad", "verify-success.json")),
        "--order-id",
        "ORD1001A1",
        "--amount",
        "500.00",
    )
    assert r.returncode == 0


def test_cli_errors():
    assert run_script(SKILL, SCRIPT).returncode == 2
    assert run_script(SKILL, SCRIPT, "--sensitive", "x.json").returncode == 2
    assert run_script(SKILL, SCRIPT, "--sensitive", "missing.json", "--step", "complete").returncode == 2
    assert run_script(SKILL, SCRIPT, "--sensitive", "-", "--step", "complete", stdin="[]").returncode == 2
    assert run_script(SKILL, SCRIPT, "--callback", "status=Success", "--now", "not-a-date").returncode == 2
    assert run_script(SKILL, SCRIPT, "--help").returncode == 0
