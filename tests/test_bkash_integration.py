import json

from conftest import fixture, load_script, run_script

SKILL = "bkash-integration"
SCRIPT = "bkash_callback_check.py"
mod = load_script(SKILL, SCRIPT)
PID = "TR0011SANDBOX0000000000001"
CB_OK = f"https://shop.example.com/bkash/callback?paymentID={PID}&status=success"


def load(name):
    return json.loads(fixture("bkash", name).read_text())


def codes(findings):
    return {f["code"] for f in findings}


def test_parse_callback_variants():
    assert mod.parse_callback(CB_OK) == {"paymentID": PID, "status": "success"}
    assert mod.parse_callback(f"?paymentID={PID}&status=cancel")["status"] == "cancel"
    assert mod.parse_callback("paymentID=X&status=failure&signature=")["signature"] == ""


def test_success_passes():
    order = load("order.json")
    cb = mod.parse_callback(CB_OK)
    assert mod.check(cb, load("execute-success.json"), order) == []


def test_amount_decimal_equivalence():
    order = {"invoice": "INV-1001", "amount": "1,250.0"}
    assert mod.check(None, load("execute-success.json"), order) == []


def test_wrong_amount_and_invoice():
    got = codes(mod.check(mod.parse_callback(CB_OK), load("execute-wrong-amount.json"), load("order.json")))
    assert {"amount.mismatch", "invoice.mismatch"} <= got


def test_callback_without_response_is_not_proof():
    got = codes(mod.check(mod.parse_callback(CB_OK), None, load("order.json")))
    assert got == {"response.missing"}


def test_cancel_and_unknown_status():
    cb = mod.parse_callback(f"paymentID={PID}&status=cancel")
    assert "callback.not_success" in codes(mod.check(cb, None, load("order.json")))
    cb = mod.parse_callback(f"paymentID={PID}&status=paid")
    assert "callback.status" in codes(mod.check(cb, None, load("order.json")))
    assert "callback.payment_id" in codes(mod.check({"status": "success"}, None, {"amount": "1"}))


def test_tampered_payment_id():
    cb = mod.parse_callback("paymentID=TR0011OTHER&status=success")
    got = codes(mod.check(cb, load("execute-success.json"), load("order.json")))
    assert "callback.payment_id_mismatch" in got


def test_response_pid_mismatch_without_order_pid():
    cb = mod.parse_callback("paymentID=TR0011OTHER&status=success")
    order = {"invoice": "INV-1001", "amount": "1250"}
    assert "response.payment_id_mismatch" in codes(mod.check(cb, load("execute-success.json"), order))


def test_query_initiated_not_completed():
    got = codes(mod.check(None, load("query-initiated.json"), load("order.json")))
    assert "response.transaction_status" in got and "response.trx_id" in got
    assert "invoice.mismatch" not in got  # merchantInvoice alias accepted


def test_error_and_status_code():
    resp = {"statusCode": "2062", "statusMessage": "The payment has already been completed"}
    got = codes(mod.check(None, resp, {"amount": "10"}))
    assert {"response.status_code", "response.transaction_status", "response.amount"} <= got
    got = codes(mod.check(None, {"errorCode": "2056", "errorMessage": "Invalid Payment State"}, {"amount": "1"}))
    assert "response.error" in got


def test_trx_reuse_currency_intent_order_amount():
    resp = {**load("execute-success.json"), "currency": "USD", "intent": "authorization"}
    findings = mod.check(None, resp, {"amount": "abc"}, {"SBX00TEST1"})
    got = codes(findings)
    assert {"response.trx_reused", "currency.mismatch", "response.intent", "order.amount"} <= got
    assert next(f for f in findings if f["code"] == "response.intent")["severity"] == "warning"


def test_cli_ok_and_findings():
    args = ["--callback", CB_OK, "--response", str(fixture("bkash", "execute-success.json"))]
    r = run_script(SKILL, SCRIPT, *args, "--order", str(fixture("bkash", "order.json")))
    assert r.returncode == 0 and "OK to mark paid" in r.stdout
    r = run_script(SKILL, SCRIPT, *args, "--invoice", "INV-1001", "--amount", "1250.00", "--json")
    assert r.returncode == 0 and json.loads(r.stdout)["ok"] is True
    r = run_script(
        SKILL,
        SCRIPT,
        *args,
        "--order",
        str(fixture("bkash", "order.json")),
        "--seen-trx",
        str(fixture("bkash", "seen-trx.txt")),
        "--json",
    )
    assert r.returncode == 1 and "response.trx_reused" in r.stdout
    r = run_script(SKILL, SCRIPT, "--response", "-", "--amount", "1250", stdin="{}")
    assert r.returncode == 1 and "DO NOT FULFIL" in r.stdout


def test_cli_errors():
    assert run_script(SKILL, SCRIPT).returncode == 2
    assert run_script(SKILL, SCRIPT, "--response", "missing.json").returncode == 2
    assert run_script(SKILL, SCRIPT, "--response", "-", stdin="[1]").returncode == 2
    assert run_script(SKILL, SCRIPT, "--help").returncode == 0
