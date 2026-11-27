import csv
import json

import pytest

from conftest import fixture, load_script, run_script

SKILL = "bd-phone-and-address"
PHONE = "bd_phone.py"
DISTRICT = "bd_district.py"
phone = load_script(SKILL, PHONE)
district = load_script(SKILL, DISTRICT)
ORDERS = fixture("bd-address", "orders.csv")
UPAZILAS = fixture("bd-address", "upazilas-sample.csv")


@pytest.mark.parametrize(
    "raw,e164,operator",
    [
        ("01712345678", "+8801712345678", "Grameenphone"),
        ("01312345678", "+8801312345678", "Grameenphone"),
        ("+8801912345678", "+8801912345678", "Banglalink"),
        ("+88 01412-345678", "+8801412345678", "Banglalink"),
        ("8801812345678", "+8801812345678", "Robi"),
        ("0088 01612 345 678", "+8801612345678", "Robi (Airtel brand)"),
        ("01512.345.678", "+8801512345678", "Teletalk"),
        ("০১৭১২৩৪৫৬৭৮", "+8801712345678", "Grameenphone"),
        ("1712345678", "+8801712345678", "Grameenphone"),
        ("+880 01712345678", "+8801712345678", "Grameenphone"),
        ("(017) 1234-5678", "+8801712345678", "Grameenphone"),
    ],
)
def test_valid_numbers(raw, e164, operator):
    r = phone.normalize(raw)
    assert r["valid"], r
    assert (r["e164"], r["national"], r["operator"]) == (e164, e164[3:], operator)


@pytest.mark.parametrize(
    "raw,reason",
    [
        ("", "empty"),
        ("0171234567", "wrong length"),
        ("017123456789", "wrong length"),
        ("01112345678", "not an assigned"),
        ("01012345678", "not an assigned"),
        ("01212345678", "not an assigned"),
        ("+919812345678", "not a Bangladesh"),
        ("02-9876543", "landline"),
        ("017-ABC-45678", "other than digits"),
    ],
)
def test_invalid_numbers(raw, reason):
    r = phone.normalize(raw)
    assert not r["valid"] and reason in r["reason"], r


def test_phone_csv(tmp_path):
    out = tmp_path / "clean.csv"
    results, dupes = phone.run_csv(str(ORDERS), "phone", str(out))
    assert [r["valid"] for r in results] == [True, True, True, False, True, False]
    assert dupes == 1 and results[4]["duplicate_of_line"] == 2
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[2]["phone_e164"] == "+8801812345678" and rows[3]["phone_error"]


def test_phone_cli(tmp_path):
    r = run_script(SKILL, PHONE, "01712345678", "+8801912345678")
    assert r.returncode == 0 and "2/2 valid" in r.stdout
    r = run_script(SKILL, PHONE, "--csv", str(ORDERS), "--json")
    data = json.loads(r.stdout)
    assert r.returncode == 1 and data["invalid"] == 2 and data["duplicates"] == 1
    assert run_script(SKILL, PHONE, "--csv", str(ORDERS), "--column", "mobile").returncode == 2
    assert run_script(SKILL, PHONE).returncode == 2
    assert run_script(SKILL, PHONE, "--help").returncode == 0


def test_district_table_complete():
    assert len(district.DISTRICTS) == 64
    assert len({d[0] for d in district.DISTRICTS}) == 64
    assert {d[2] for d in district.DISTRICTS} == set(district.DIVISIONS)


@pytest.mark.parametrize(
    "raw,canonical",
    [
        ("Chittagong", "Chattogram"),
        ("ctg", "Chattogram"),
        ("Comilla", "Cumilla"),
        ("Jessore", "Jashore"),
        ("Bogra", "Bogura"),
        ("Barisal", "Barishal"),
        ("coxs bazar", "Cox's Bazar"),
        ("COX'S BAZAR", "Cox's Bazar"),
        ("Dhaka District", "Dhaka"),
        ("ঢাকা জেলা", "Dhaka"),
        ("যশোর", "Jashore"),
        ("Chapai Nawabganj", "Chapainawabganj"),
        ("Netrakona", "Netrokona"),
        ("নারায়ণগঞ্জ", "Narayanganj"),
    ],
)
def test_district_aliases(raw, canonical):
    assert district.match_district(raw)["match"] == canonical


def test_decomposed_bangla_matches():
    decomposed = "পটুয়াখালী"  # য + nukta
    assert district.match_district(decomposed)["match"] == "Patuakhali"


def test_district_suggestions():
    r = district.match_district("Comila")
    assert r["match"] is None and r["suggestions"] == ["Cumilla"]
    assert district.match_district("Gotham")["suggestions"] == []
    assert district.match_district("  ")["reason"] == "empty"


def test_upazila_matching():
    table = district.load_upazilas(str(UPAZILAS))
    assert district.match_upazila(table, "Dhaka", "Savar Upazila")["match"] == "Savar"
    assert district.match_upazila(table, "ঢাকা", "কেরানীগঞ্জ")["match"] == "Keraniganj"
    assert district.match_upazila(table, "Gazipur", "Sripur")["match"] == "Sreepur"
    r = district.match_upazila(table, "Gazipur", "Savar")
    assert r["match"] is None
    assert district.match_upazila(table, "Gotham", "x")["reason"].startswith("unknown district")
    assert district.match_upazila(table, "Dhaka", "Dhamray")["suggestions"] == ["Dhamrai"]


def test_bad_upazila_file(tmp_path):
    bad = tmp_path / "u.csv"
    bad.write_text("district,upazila\nGotham,Downtown\n")
    with pytest.raises(ValueError):
        district.load_upazilas(str(bad))
    bad.write_text("zila,name\nDhaka,Savar\n")
    with pytest.raises(ValueError):
        district.load_upazilas(str(bad))


def test_district_cli(tmp_path):
    r = run_script(SKILL, DISTRICT, "Chittagong", "যশোর")
    assert r.returncode == 0 and "Chattogram" in r.stdout and "2/2 matched" in r.stdout
    out = tmp_path / "o.csv"
    r = run_script(SKILL, DISTRICT, "--csv", str(ORDERS), "--out", str(out), "--json")
    data = json.loads(r.stdout)
    assert r.returncode == 1 and data["unmatched"] == 2
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[1]["district_canonical"] == "Dhaka" and rows[2]["district_bn"] == "বগুড়া"
    r = run_script(
        SKILL, DISTRICT, "--upazila-file", str(UPAZILAS), "--district", "Dhaka", "--upazila", "Shavar", "--json"
    )
    assert r.returncode == 0 and json.loads(r.stdout)["results"][0]["match"] == "Savar"
    r = run_script(SKILL, DISTRICT, "--list", "--json")
    assert len(json.loads(r.stdout)) == 64
    assert "Sylhet" in run_script(SKILL, DISTRICT, "--list").stdout
    assert "did you mean: Cumilla" in run_script(SKILL, DISTRICT, "Comila").stdout


def test_district_cli_errors():
    assert run_script(SKILL, DISTRICT).returncode == 2
    assert run_script(SKILL, DISTRICT, "--upazila", "Savar").returncode == 2
    assert run_script(SKILL, DISTRICT, "--csv", "missing.csv").returncode == 2
    assert run_script(SKILL, DISTRICT, "--csv", str(ORDERS), "--column", "zila").returncode == 2
    assert run_script(SKILL, DISTRICT, "--help").returncode == 0
