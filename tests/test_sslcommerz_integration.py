import hashlib
import json
import os
from urllib.parse import parse_qsl

from conftest import fixture, load_script, run_script

SKILL = "sslcommerz-integration"
SCRIPT = "sslcz_ipn_verify.py"
mod = load_script(SKILL, SCRIPT)
PASSWD = "sandbox-pass-" + "FAKE"
IPN = fixture("sslcommerz", "ipn-valid.txt")
VALIDATION = fixture("sslcommerz", "validation-valid.json")


def ipn():
    return dict(parse_qsl(IPN.read_text().strip(), keep_blank_values=True))


def reference_sign(data, passwd):
    """Independent re-implementation of the PHP library algorithm."""
    picked = {k: data[k] for k in data["verify_key"].split(",") if k in data}
    picked["store_passwd"] = hashlib.md5(passwd.encode()).hexdigest()
    s = "&".join(f"{k}={v}" for k, v in sorted(picked.items()))
    return hashlib.md5(s.encode()).hexdigest()


def codes(findings):
    return {f["code"] for f in findings}


def test_fixture_signature_matches_reference():
    data = ipn()
    assert data["verify_sign"] == reference_sign(data, PASSWD)
    assert mod.verify_hash(data, PASSWD)


def test_hash_string_shape():
    s = mod.hash_string({"verify_key": "tran_id,amount,missing", "tran_id": "T1", "amount": "10.00"}, "p")
    assert s == f"amount=10.00&store_passwd={hashlib.md5(b'p').hexdigest()}&tran_id=T1"
    assert mod.hash_string({"tran_id": "T1"}, "p") is None


def test_tampered_amount_or_password_fails():
    data = ipn()
    data["amount"] = "15.00"
    assert not mod.verify_hash(data, PASSWD)
    assert not mod.verify_hash(ipn(), "wrong-password")
    assert mod.verify_hash({**ipn(), "verify_sign": ipn()["verify_sign"].upper()}, PASSWD)


def test_full_verify_ok():
    validation = json.loads(VALIDATION.read_text())
    assert mod.verify(ipn(), PASSWD, validation, "ORD-1001", "1500") == []


def test_missing_validation_is_warning():
    findings = mod.verify(ipn(), PASSWD, None, "ORD-1001", "1500.00")
    assert codes(findings) == {"validation.missing"}
    assert findings[0]["severity"] == "warning"


def test_order_mismatches():
    got = codes(mod.verify(ipn(), PASSWD, None, "ORD-9999", "99.00"))
    assert {"ipn.tran_id", "ipn.amount"} <= got
    assert "order.amount" in codes(mod.verify(ipn(), PASSWD, None, None, "x"))


def test_status_risk_currency_and_missing_hash():
    data = mod.sign_payload({**ipn(), "status": "FAILED", "risk_level": "1"}, PASSWD)
    got = codes(mod.verify(data, PASSWD, None, "ORD-1001", "1500"))
    assert {"ipn.status", "ipn.risk"} <= got and "ipn.hash_mismatch" not in got
    usd = mod.sign_payload({**ipn(), "currency_type": "USD", "currency_amount": "12.50"}, PASSWD)
    assert codes(mod.verify(usd, PASSWD, None, None, "12.50", "USD")) == {"validation.missing"}
    assert "ipn.currency" in codes(mod.verify(usd, PASSWD, None, None, "12.50"))
    bare = {k: v for k, v in ipn().items() if k != "verify_sign"}
    assert "ipn.hash_missing" in codes(mod.verify(bare, PASSWD, None, None, None))
    assert "ipn.hash_skipped" in codes(mod.verify(ipn(), None, None, None, None))


def test_unsigned_field_warning():
    data = mod.sign_payload(ipn(), PASSWD, fields=["tran_id", "status", "val_id"])
    findings = mod.verify(data, PASSWD, None, "ORD-1001", "1500")
    assert ("ipn.unsigned_field", "warning") in {(f["code"], f["severity"]) for f in findings}


def test_validation_checks():
    bad = {"status": "INVALID_TRANSACTION", "tran_id": "ORD-1001", "amount": "1500.00", "val_id": "other"}
    got = codes(mod.verify(ipn(), PASSWD, bad, "ORD-1001", "1500"))
    assert {"validation.status", "validation.val_id"} <= got
    validated = {**json.loads(VALIDATION.read_text()), "status": "VALIDATED"}
    assert mod.verify(None, None, validated, "ORD-1001", "1500.00") == []


def test_cli():
    env = {**os.environ, "SSLCZ_STORE_PASSWD": PASSWD}
    r = run_script(
        SKILL, SCRIPT, str(IPN), "--validation", str(VALIDATION), "--tran-id", "ORD-1001", "--amount", "1500", env=env
    )
    assert r.returncode == 0 and "verified" in r.stdout
    assert PASSWD not in r.stdout + r.stderr
    r = run_script(SKILL, SCRIPT, str(IPN), "--amount", "1", "--json", env=env)
    assert r.returncode == 1 and json.loads(r.stdout)["ok"] is False
    no_pw = {k: v for k, v in os.environ.items() if k != "SSLCZ_STORE_PASSWD"}
    r = run_script(SKILL, SCRIPT, str(IPN), env=no_pw)
    assert r.returncode == 1 and "hash_skipped" in r.stdout
    base = fixture("sslcommerz", "ipn-base.json")
    r = run_script(SKILL, SCRIPT, str(base), "--sign", "--json", env=env)
    assert r.returncode == 0 and json.loads(r.stdout)["verify_sign"] == ipn()["verify_sign"]
    r = run_script(SKILL, SCRIPT, "-", "--sign", env=env, stdin=IPN.read_text())
    assert r.returncode == 0 and "verify_sign=" in r.stdout


def test_cli_errors():
    assert run_script(SKILL, SCRIPT).returncode == 2
    assert run_script(SKILL, SCRIPT, "nope.txt").returncode == 2
    assert run_script(SKILL, SCRIPT, "-", stdin="[1]").returncode == 2
    no_pw = {k: v for k, v in os.environ.items() if k != "SSLCZ_STORE_PASSWD"}
    assert run_script(SKILL, SCRIPT, str(IPN), "--sign", env=no_pw).returncode == 2
    assert run_script(SKILL, SCRIPT, "--help").returncode == 0
