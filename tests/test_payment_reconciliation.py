import csv
import json
from decimal import Decimal

import pytest

from conftest import fixture, load_script, run_script

SKILL = "payment-reconciliation"
SCRIPT = "settlement_reconcile.py"
mod = load_script(SKILL, SCRIPT)
ORDERS = fixture("reconciliation", "orders.csv")
SETTLEMENT = fixture("reconciliation", "settlement.csv")
CLEAN_O = fixture("reconciliation", "orders-clean.csv")
CLEAN_S = fixture("reconciliation", "settlement-clean.csv")


def run(orders=ORDERS, settlement=SETTLEMENT, **kw):
    of, orows = mod.read_csv(str(orders))
    sf, srows = mod.read_csv(str(settlement))
    return mod.reconcile(
        orows, mod.detect(of, mod.ORDER_ALIASES, {}), srows, mod.detect(sf, mod.SETTLEMENT_ALIASES, {}), **kw
    )


def test_detection():
    sf, _ = mod.read_csv(str(SETTLEMENT))
    m = mod.detect(sf, mod.SETTLEMENT_ALIASES, {})
    assert m["txn"] == "Trx ID" and m["order"] == "Merchant Invoice Number" and m["gross"] == "Amount"
    sf, _ = mod.read_csv(str(CLEAN_S))
    m = mod.detect(sf, mod.SETTLEMENT_ALIASES, {})
    assert m["order"] == "tran_id" and m["txn"] == "bank_tran_id" and m["net"] == "store_amount"


def test_money():
    assert mod.money("(1,500.00)") == Decimal("-1500.00")
    assert mod.money("৳১০০") == Decimal("100")
    assert mod.money("n/a") is None


def test_findings():
    findings, summary = run(fee_rate=Decimal("0.015"), currency="BDT")
    got = {(f["code"], f["order"]) for f in findings}
    assert got == {
        ("amount_mismatch", "A1002"),
        ("status_mismatch", "A1004"),
        ("fee_mismatch", "A1005"),
        ("duplicate_payment", "A1005"),
        ("unmatched_transaction", "A9999"),
        ("net_math", "A9999"),
        ("currency_mismatch", "A9999"),
        ("duplicate_transaction", "A1001"),
        ("refund_mismatch", "A1007"),
        ("missing_settlement", "A1006"),
    }
    assert summary["refunds"] == "1600.00"
    assert summary["rows"] == 11


def test_clean_report_and_deposit():
    findings, summary = run(CLEAN_O, CLEAN_S, fee_rate=None)
    assert findings == [] and summary["expected_deposit"] == "2925.00"
    findings, summary = run(CLEAN_O, CLEAN_S, bank_deposit=Decimal("2900"))
    assert [f["code"] for f in findings] == ["deposit_mismatch"] and summary["deposit_difference"] == "-25.00"


def test_refunded_without_refund_row():
    orders = [{"order_id": "C1", "amount": "10", "status": "refunded"}]
    findings, _ = mod.reconcile(
        orders, {"order": "order_id", "amount": "amount", "status": "status"}, [], {"order": "o", "gross": "g"}
    )
    assert [(f["code"], f["severity"]) for f in findings] == [("status_mismatch", "warning")]


def test_required_columns():
    with pytest.raises(ValueError):
        mod.reconcile([], {"order": "x"}, [], {"order": "o", "gross": "g"})
    with pytest.raises(ValueError):
        mod.reconcile([], {"order": "x", "amount": "a"}, [], {"order": "o"})
    with pytest.raises(ValueError):
        mod.detect(["a"], mod.ORDER_ALIASES, {"order": "missing"})
    with pytest.raises(ValueError):
        mod.parse_cols(["nope"])


def test_cli(tmp_path):
    out = tmp_path / "f.csv"
    r = run_script(
        SKILL,
        SCRIPT,
        "--orders",
        str(ORDERS),
        "--settlement",
        str(SETTLEMENT),
        "--fee-rate",
        "0.015",
        "--json",
        "--out-csv",
        str(out),
    )
    data = json.loads(r.stdout)
    assert r.returncode == 1 and not data["ok"]
    assert "duplicate_payment" in {row["code"] for row in csv.DictReader(out.open())}
    r = run_script(SKILL, SCRIPT, "--orders", str(CLEAN_O), "--settlement", str(CLEAN_S), "--bank-deposit", "2925")
    assert r.returncode == 0 and "expected deposit 2925.00" in r.stdout and "diff 0.00" in r.stdout
    r = run_script(
        SKILL, SCRIPT, "--orders", str(CLEAN_O), "--settlement", str(CLEAN_S), "--order-col", "amount=status"
    )
    assert r.returncode == 1


def test_cli_errors():
    base = ["--orders", str(ORDERS), "--settlement", str(SETTLEMENT)]
    assert run_script(SKILL, SCRIPT, "--orders", "nope.csv", "--settlement", str(SETTLEMENT)).returncode == 2
    assert run_script(SKILL, SCRIPT, *base, "--fee-rate", "x").returncode == 2
    assert run_script(SKILL, SCRIPT, *base, "--col", "order=Nope").returncode == 2
    assert run_script(SKILL, SCRIPT, "--help").returncode == 0
