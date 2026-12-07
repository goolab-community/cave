from decimal import Decimal

import pytest

from backend.app.search import (
    EngineeringValue,
    build_document,
    matches,
    normalize_package,
    parse_query,
)


def doc(name="", aliases=(), category=(), mpn=None, specs=()):
    return build_document(
        name=name,
        aliases=aliases,
        category_path=category,
        manufacturer_part_number=mpn,
        specifications=specs,
    )


RESISTOR_0805 = doc(
    name="10 kΩ resistor 0805",
    category=["Passives", "Resistors"],
    mpn="RC0805FR-0710KL",
    specs=[("Value", "10 kΩ"), ("Tolerance", "1%"), ("Package", "0805")],
)
RESISTOR_0603 = doc(
    name="10 kΩ resistor 0603",
    category=["Passives", "Resistors"],
    mpn="RC0603FR-0710KL",
    specs=[("Value", "10 kΩ"), ("Tolerance", "1%"), ("Package", "0603")],
)


@pytest.mark.parametrize(
    "text", ["10k", "10K", "10 k", "10kΩ", "10 kΩ", "10 kΩ", "10 kOhm", "10kohms", "10000 Ω"]
)
def test_engineering_value_spellings_are_equivalent(text):
    assert parse_query(text).values[0].magnitude == Decimal(10000)


def test_value_units_are_canonical():
    assert parse_query("10 kOhm").values == [EngineeringValue(Decimal("1E+4"), "ohm")]
    assert parse_query("100nF").values == [EngineeringValue(Decimal("1E-7"), "F")]
    assert parse_query("2.2 µF").values == [EngineeringValue(Decimal("2.2E-6"), "F")]


def test_rkm_notation():
    assert parse_query("4k7").values[0].magnitude == Decimal(4700)
    assert parse_query("4R7").values == [EngineeringValue(Decimal("4.7"), "ohm")]


def test_prefix_case_distinguishes_milli_and_mega():
    assert parse_query("1m").values[0].magnitude == Decimal("0.001")
    assert parse_query("1M").values[0].magnitude == Decimal(1000000)


def test_bare_numbers_are_not_values():
    parsed = parse_query("22 AWG")
    assert parsed.values == []
    assert parsed.words == ["22", "awg"]


@pytest.mark.parametrize(
    "token,package", [("0805", "0805"), ("sot-23", "SOT23"), ("SOIC8", "SOIC8")]
)
def test_packages_are_recognized(token, package):
    assert normalize_package(token) == package
    assert parse_query(token).packages == [package]


def test_package_excludes_other_variants():
    query = parse_query("10k 0805")
    assert matches(query, RESISTOR_0805)
    assert not matches(query, RESISTOR_0603)


def test_value_does_not_match_by_substring():
    query = parse_query("10k")
    assert not matches(query, doc(name="110 kΩ resistor"))
    assert not matches(query, doc(name="100 kΩ resistor"))
    assert not matches(query, doc(name="10 Ω resistor"))


def test_unitless_query_value_matches_any_unit_but_explicit_unit_must_agree():
    capacitor = doc(name="Capacitor", specs=[("Capacitance", "10 kF")])
    assert matches(parse_query("10k"), capacitor)
    assert not matches(parse_query("10kΩ"), capacitor)


def test_text_matches_word_prefixes_case_insensitively():
    assert matches(parse_query("RESIST"), RESISTOR_0805)
    assert matches(parse_query("resistors 1%"), RESISTOR_0805)
    assert not matches(parse_query("capacitor"), RESISTOR_0805)


def test_text_matches_every_level_of_the_category_path():
    assert matches(parse_query("passives"), RESISTOR_0805)
    assert matches(parse_query("passive resistors 0805"), RESISTOR_0805)
    assert not matches(parse_query("passives 0603"), RESISTOR_0805)
    assert not matches(parse_query("semiconductors"), RESISTOR_0805)


def test_manufacturer_part_number_matches_whole_or_fragment():
    assert matches(parse_query("RC0805FR-0710KL"), RESISTOR_0805)
    assert matches(parse_query("rc0805fr"), RESISTOR_0805)
    assert matches(parse_query("0710KL"), RESISTOR_0805)


def test_alias_matches_and_supplies_package_when_no_specification():
    item = doc(name="Pull-up resistor", aliases=["10k 0805"])
    assert matches(parse_query("10k 0805"), item)
    assert not matches(parse_query("10k 0603"), item)


def test_empty_query():
    assert parse_query("   ").empty
