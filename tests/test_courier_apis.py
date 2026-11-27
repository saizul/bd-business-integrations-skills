import csv
import json
from decimal import Decimal

import pytest

from conftest import fixture, load_script, run_script

SKILL = "courier-apis"
SCRIPT = "cod_reconcile.py"
mod = load_script(SKILL, SCRIPT)
ORDERS = fixture("courier", "orders.csv")
SETTLEMENT = fixture("courier", "settlement.csv")


def run(orders=ORDERS, settlement=SETTLEMENT, rate=None, scol=None, ocol=None):
    ofields, orows = mod.read_csv(str(orders))
    sfields, srows = mod.read_csv(str(settlement))
    omap = mod.detect(ofields, mod.ORDER_ALIASES, ocol or {})
    smap = mod.detect(sfields, mod.SETTLEMENT_ALIASES, scol or {})
    return mod.reconcile(orows, omap, srows, smap, rate)


def test_header_detection():
    fields, _ = mod.read_csv(str(SETTLEMENT))
    m = mod.detect(fields, mod.SETTLEMENT_ALIASES, {})
    assert m == {
        "order": "Invoice",
        "consignment": "Consignment ID",
        "status": "Status",
        "collected": "Collected Amount",
        "delivery_charge": "Delivery Charge",
        "cod_charge": "COD Charge",
        "payout": "Payout",
    }


def test_money_parsing():
    assert mod.money("1,500.00") == Decimal("1500.00")
    assert mod.money("৳ ১২০০") == Decimal("1200")
    assert mod.money("-60") == Decimal("-60")
    assert mod.money("") is None and mod.money(None) is None


def test_findings():
    findings, summary = run(rate=Decimal("0.01"))
    got = {(f["code"], f["order"]) for f in findings}
    assert got == {
        ("cod_mismatch", "1002"),
        ("partial_delivery", "1003"),
        ("return_charge", "1004"),
        ("payout_math", "1005"),
        ("duplicate", "1005"),
        ("unknown_order", "1999"),
        ("missing_in_settlement", "1006"),
    }
    assert summary["rows"] == 8
    assert summary["collected"] == "6300.00"


def test_returned_with_cash_and_cod_fee():
    fields, orows = mod.read_csv(str(ORDERS))
    omap = mod.detect(fields, mod.ORDER_ALIASES, {})
    smap = {"order": "o", "status": "s", "collected": "c", "cod_charge": "f", "delivery_charge": "d"}
    rows = [
        {"o": "1004", "s": "Returned", "c": "990", "f": "0", "d": "60"},
        {"o": "1001", "s": "delivered", "c": "1500", "f": "30", "d": "100"},
    ]
    got = {(f["code"], f["order"]) for f in mod.reconcile(orows, omap, rows, smap, Decimal("0.01"))[0]}
    assert ("returned_with_cash", "1004") in got
    assert ("cod_fee_mismatch", "1001") in got
    assert ("delivery_charge_mismatch", "1001") in got


def test_clean_alias_headers():
    findings, summary = run(fixture("courier", "orders-clean.csv"), fixture("courier", "settlement-clean.csv"))
    assert findings == []
    assert summary["expected_payout"] == summary["payout"] == "1365"


def test_override_and_missing_columns():
    with pytest.raises(ValueError):
        run(scol={"order": "Nope"})
    ofields, orows = mod.read_csv(str(ORDERS))
    with pytest.raises(ValueError):
        mod.reconcile(orows, {"order": "order_id"}, [], {"order": "x", "collected": "y"})
    with pytest.raises(ValueError):
        mod.reconcile(orows, {"order": "order_id", "cod": "cod_amount"}, [], {"order": "x"})
    with pytest.raises(ValueError):
        mod.parse_cols(["order"])


def test_cli(tmp_path):
    out = tmp_path / "recon.csv"
    r = run_script(
        SKILL, SCRIPT, "--orders", str(ORDERS), "--settlement", str(SETTLEMENT), "--json", "--out-csv", str(out)
    )
    data = json.loads(r.stdout)
    assert r.returncode == 1 and data["ok"] is False and data["columns"]["order"] == "Invoice"
    rows = list(csv.DictReader(out.open()))
    assert {row["code"] for row in rows} >= {"duplicate", "unknown_order"}
    r = run_script(
        SKILL,
        SCRIPT,
        "--orders",
        str(fixture("courier", "orders-clean.csv")),
        "--settlement",
        str(fixture("courier", "settlement-clean.csv")),
    )
    assert r.returncode == 0 and "2 settlement rows" in r.stdout
    r = run_script(
        SKILL, SCRIPT, "--orders", str(ORDERS), "--settlement", str(SETTLEMENT), "--col", "order=Consignment ID"
    )
    assert r.returncode == 1 and "unknown_order" in r.stdout


def test_cli_errors(tmp_path):
    assert run_script(SKILL, SCRIPT, "--orders", "x.csv", "--settlement", str(SETTLEMENT)).returncode == 2
    empty = tmp_path / "e.csv"
    empty.write_text("")
    assert run_script(SKILL, SCRIPT, "--orders", str(empty), "--settlement", str(SETTLEMENT)).returncode == 2
    args = ["--orders", str(ORDERS), "--settlement", str(SETTLEMENT)]
    assert run_script(SKILL, SCRIPT, *args, "--cod-fee-rate", "abc").returncode == 2
    assert run_script(SKILL, SCRIPT, *args, "--col", "bad").returncode == 2
    assert run_script(SKILL, SCRIPT, "--help").returncode == 0
