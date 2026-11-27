import json
from decimal import Decimal

import pytest

from conftest import fixture, load_script, run_script

SKILL = "vat-invoice-bd"
WORDS = "amount_words.py"
CHECK = "mushak_check.py"
words = load_script(SKILL, WORDS)
check = load_script(SKILL, CHECK)
GOOD = fixture("vat", "invoice-good.json")
BAD = fixture("vat", "invoice-bad.json")


def test_word_table_complete():
    assert len(words.BN_0_99) == 100
    assert len(set(words.BN_0_99)) == 100


@pytest.mark.parametrize(
    "n,bn",
    [
        (0, "শূন্য"),
        (7, "সাত"),
        (19, "উনিশ"),
        (29, "ঊনত্রিশ"),
        (45, "পঁয়তাল্লিশ"),
        (99, "নিরানব্বই"),
        (100, "এক শত"),
        (101, "এক শত এক"),
        (1000, "এক হাজার"),
        (1250, "এক হাজার দুই শত পঞ্চাশ"),
        (100000, "এক লক্ষ"),
        (125000, "এক লক্ষ পঁচিশ হাজার"),
        (10000000, "এক কোটি"),
        (12345678, "এক কোটি তেইশ লক্ষ পঁয়তাল্লিশ হাজার ছয় শত আটাত্তর"),
        (1000000000, "এক শত কোটি"),
        (10_00_00_00_000, "এক হাজার কোটি"),
    ],
)
def test_bn_words(n, bn):
    assert words.bn_words(n) == bn


@pytest.mark.parametrize(
    "n,en",
    [
        (0, "Zero"),
        (15, "Fifteen"),
        (21, "Twenty-One"),
        (100, "One Hundred"),
        (1250, "One Thousand Two Hundred Fifty"),
        (125000, "One Lakh Twenty-Five Thousand"),
        (12345678, "One Crore Twenty-Three Lakh Forty-Five Thousand Six Hundred Seventy-Eight"),
    ],
)
def test_en_words(n, en):
    assert words.en_words(n) == en


def test_amount_with_paisa_and_rounding():
    r = words.amount_in_words(words.parse_amount("1250.50"))
    assert r["bn"] == "এক হাজার দুই শত পঞ্চাশ টাকা পঞ্চাশ পয়সা মাত্র"
    assert r["en"] == "One Thousand Two Hundred Fifty Taka and Fifty Paisa Only"
    assert words.parse_amount("99.995") == Decimal("100.00")
    assert words.amount_in_words(words.parse_amount("0.07"))["bn"] == "শূন্য টাকা সাত পয়সা মাত্র"
    assert words.amount_in_words(words.parse_amount("200"), "শো")["bn"] == "দুই শো টাকা মাত্র"


def test_parse_and_group():
    assert words.parse_amount("১,২৫,০০০") == Decimal("125000.00")
    assert words.parse_amount("Tk. 1,000") == Decimal("1000.00")
    assert words.parse_amount("৳ 50") == Decimal("50.00")
    assert words.group_indian(Decimal("12345678.5")) == "1,23,45,678.50"
    assert words.group_indian(Decimal("999")) == "999.00"
    assert words.group_indian(Decimal("1000")) == "1,000.00"
    assert words.amount_in_words(Decimal("125000"))["figure_bn"] == "১,২৫,০০০.০০"
    for bad in ("abc", "-5", "NaN"):
        with pytest.raises(ValueError):
            words.parse_amount(bad)
    with pytest.raises(ValueError):
        words.bn_words(-1)
    with pytest.raises(ValueError):
        words.en_words(-1)


def test_words_cli():
    r = run_script(SKILL, WORDS, "1250.50")
    assert r.returncode == 0 and "এক হাজার দুই শত পঞ্চাশ টাকা" in r.stdout and "Only" in r.stdout
    r = run_script(SKILL, WORDS, "100", "--lang", "en")
    assert "One Hundred Taka Only" in r.stdout and "টাকা" not in r.stdout.split("\n", 1)[1]
    assert json.loads(run_script(SKILL, WORDS, "5", "--json").stdout)["bn"] == "পাঁচ টাকা মাত্র"
    assert len(json.loads(run_script(SKILL, WORDS, "5", "6", "--json").stdout)) == 2
    assert run_script(SKILL, WORDS, "x").returncode == 2
    assert run_script(SKILL, WORDS, "--help").returncode == 0


@pytest.mark.parametrize(
    "value,valid,normalized",
    [
        ("000123456-0101", True, "000123456-0101"),
        ("0001234560101", True, "000123456-0101"),
        ("০০০১২৩৪৫৬-০১০১", True, "000123456-0101"),
        ("12345678901", False, None),
        ("1234567890", False, None),
        ("0000000000000", False, None),
        ("BIN123", False, None),
        ("", False, None),
    ],
)
def test_bin(value, valid, normalized):
    r = check.check_bin(value)
    assert (r["valid"], r["normalized"]) == (valid, normalized)


def test_legacy_bin_reason():
    assert "pre-2019" in check.check_bin("12345678901")["reason"]


def test_good_invoice():
    problems, computed = check.check_invoice(json.loads(GOOD.read_text()))
    assert problems == []
    assert computed == {"value": "4000.00", "sd": "100.00", "vat": "615.00", "total": "4715.00"}


def test_bad_invoice():
    problems, _ = check.check_invoice(json.loads(BAD.read_text()))
    got = {p["code"] for p in problems}
    assert {
        "seller.missing",
        "seller.bin",
        "buyer.bin_missing",
        "invoice.number",
        "invoice.date",
        "invoice.time",
        "delivery.vehicle",
        "item.math",
        "item.missing",
        "number",
        "signatory.missing",
    } <= got
    vat_msg = next(p["message"] for p in problems if "vat_amount" in p["message"])
    assert "expected 165.00" in vat_msg and "value + SD" in vat_msg


def test_unusual_rate_and_missing_rate():
    inv = json.loads(GOOD.read_text())
    inv["items"][0]["vat_rate"] = 12
    inv["items"][1].pop("vat_rate")
    got = {p["code"] for p in check.check_invoice(inv)[0]}
    assert {"item.vat_rate_unusual", "item.vat_rate", "totals.math"} <= got


def test_tolerance():
    inv = json.loads(GOOD.read_text())
    inv["totals"]["vat"] = "615.40"
    assert check.check_invoice(inv)[0]
    assert check.check_invoice(inv, Decimal("0.50"))[0] == []


def test_check_cli():
    assert run_script(SKILL, CHECK, str(GOOD)).returncode == 0
    r = run_script(SKILL, CHECK, str(BAD), "--json")
    assert r.returncode == 1 and json.loads(r.stdout)["ok"] is False
    r = run_script(SKILL, CHECK, "--bin", "000123456-0101", "12345678901")
    assert r.returncode == 1 and "OK   000123456-0101" in r.stdout and "FAIL 12345678901" in r.stdout
    r = run_script(SKILL, CHECK, "--bin", "0001234560101", "--json")
    assert r.returncode == 0 and json.loads(r.stdout)["results"][0]["normalized"] == "000123456-0101"
    assert run_script(SKILL, CHECK).returncode == 2
    assert run_script(SKILL, CHECK, "missing.json").returncode == 2
    assert run_script(SKILL, CHECK, "-", stdin="[]").returncode == 2
    assert run_script(SKILL, CHECK, str(GOOD), "--tolerance", "x").returncode == 2
    assert run_script(SKILL, CHECK, "--help").returncode == 0
