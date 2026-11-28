import json

import pytest

from conftest import fixture, load_script, run_script

SKILL = "sms-gateways"
SCRIPT = "sms_segments.py"
mod = load_script(SKILL, SCRIPT)


def test_charset_sizes():
    assert len(mod.GSM7_BASIC) == 127  # 128 positions minus ESC
    assert len(mod.GSM7_EXT) == 10


@pytest.mark.parametrize(
    "text,encoding,parts",
    [
        ("", "GSM-7", 0),
        ("a" * 160, "GSM-7", 1),
        ("a" * 161, "GSM-7", 2),
        ("a" * 306, "GSM-7", 2),
        ("a" * 307, "GSM-7", 3),
        ("ক" * 70, "UCS-2", 1),
        ("ক" * 71, "UCS-2", 2),
        ("ক" * 134, "UCS-2", 2),
        ("ক" * 135, "UCS-2", 3),
        ("a" * 159 + "€", "GSM-7", 2),  # euro costs 2 septets -> 161
        ("a" * 158 + "€", "GSM-7", 1),
    ],
)
def test_boundaries(text, encoding, parts):
    r = mod.analyse(text)
    assert (r["encoding"], r["parts"]) == (encoding, parts)


def test_escape_never_split():
    text = "a" * 152 + "{" + "b" * 10
    parts = mod.split_parts(text, "GSM-7")
    assert parts[0] == "a" * 152 and parts[1].startswith("{")


def test_surrogate_pair_never_split():
    text = "ক" * 66 + "\U0001f600" + "খ" * 5
    r = mod.analyse(text)
    assert r["units"] == 73 and r["parts"] == 2
    parts = mod.split_parts(text, "UCS-2")
    assert parts[0] == "ক" * 66 and parts[1].startswith("\U0001f600")


def test_one_bangla_letter_switches_encoding():
    r = mod.analyse("Your code is 482913 ধন্যবাদ")
    assert r["encoding"] == "UCS-2" and r["bengali_code_points"] == 7


def test_fixture_messages():
    en = mod.analyse(fixture("sms", "otp-en.txt").read_text().rstrip("\n"))
    assert en["encoding"] == "GSM-7" and en["parts"] == 1
    bn = mod.analyse(fixture("sms", "otp-bn.txt").read_text().rstrip("\n"))
    assert bn["encoding"] == "UCS-2" and bn["parts"] == 2 and bn["per_part_limit"] == 67


def test_smart_quote_suggestions():
    r = mod.analyse(fixture("sms", "smart-quotes.txt").read_text().rstrip("\n"))
    assert r["encoding"] == "UCS-2"
    assert {s["replace_with"] for s in r["suggestions"]} == {"-", "'"}
    alt = r["gsm7_alternative"]
    assert mod.is_gsm7(alt["text"]) and alt["parts"] == 1


def test_remaining():
    assert mod.analyse("hello")["remaining_in_last_part"] == 155
    assert mod.analyse("a" * 200)["remaining_in_last_part"] == 153 - 47


def test_cli():
    r = run_script(SKILL, SCRIPT, "Your OTP is 482913")
    assert r.returncode == 0 and r.stdout.startswith("GSM-7: 18 chars")
    r = run_script(SKILL, SCRIPT, "--file", str(fixture("sms", "otp-bn.txt")), "--max-parts", "1", "--json")
    data = json.loads(r.stdout)
    assert r.returncode == 1 and data["over_limit"] and data["parts"] == 2
    r = run_script(SKILL, SCRIPT, "-", "--split", stdin="আপনার কোড ১২৩৪\n")
    assert r.returncode == 0 and "UCS-2: 14 chars" in r.stdout and "--- part 1 ---" in r.stdout
    r = run_script(SKILL, SCRIPT, "--file", str(fixture("sms", "smart-quotes.txt")))
    assert "With replacements: GSM-7" in r.stdout
    r = run_script(SKILL, SCRIPT, "-", "--keep-newline", "--json", stdin="hi\n")
    assert json.loads(r.stdout)["characters"] == 3


def test_cli_errors():
    assert run_script(SKILL, SCRIPT).returncode == 2
    assert run_script(SKILL, SCRIPT, "--file", "missing.txt").returncode == 2
    assert run_script(SKILL, SCRIPT, "--help").returncode == 0


def test_fill_template_worst_case():
    text, missing = mod.fill_template("Hi {name}, order {{ order }} {city}", {"name": (5, "gsm"), "order": (3, "bn")})
    assert text == "Hi XXXXX, order অঅঅ {city}"
    assert missing == ["city"]
    assert mod.parse_var("name=12") == ("name", 12, "gsm")
    assert mod.parse_var("name=12:bn") == ("name", 12, "bn")
    for bad in ("name", "name=abc", "=3", "name=3:xx"):
        with pytest.raises(ValueError):
            mod.parse_var(bad)


def test_bangla_variable_flips_english_template_to_ucs2():
    r = run_script(SKILL, SCRIPT, "Dear {name}, your order is on the way.", "--var", "name=20:bn", "--json")
    data = json.loads(r.stdout)
    assert r.returncode == 0
    assert data["encoding"] == "UCS-2" and data["characters"] == 52 and data["parts"] == 1
    assert data["variables"] == {"name": {"length": 20, "filler": "bn"}}
    r = run_script(SKILL, SCRIPT, "Dear {name}, your order is on the way.", "--var", "name=20", "--json")
    assert json.loads(r.stdout)["encoding"] == "GSM-7"


def test_cost_and_unfilled_placeholders():
    r = run_script(
        SKILL, SCRIPT, "OTP {code} for {brand}", "--var", "code=6", "--recipients", "1000", "--price-per-part", "0.35"
    )
    assert r.returncode == 0
    assert "Cost: 1000 parts x 0.35 = 350.00" in r.stdout
    assert "counted as written (add --var NAME=LEN): brand" in r.stdout
    r = run_script(SKILL, SCRIPT, "x" * 161, "--recipients", "10", "--price-per-part", "0.25", "--json")
    assert json.loads(r.stdout)["cost"] == {
        "recipients": 10,
        "price_per_part": 0.25,
        "total_parts": 20,
        "total_cost": 5.0,
    }


def test_template_option_errors():
    assert run_script(SKILL, SCRIPT, "hi", "--var", "bad").returncode == 2
    assert run_script(SKILL, SCRIPT, "hi", "--recipients", "10").returncode == 2
    assert run_script(SKILL, SCRIPT, "hi", "--recipients", "-1", "--price-per-part", "1").returncode == 2
