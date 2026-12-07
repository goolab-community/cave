"""Variant-aware catalogue search.

A query is split into three kinds of terms:

* engineering values (``10k``, ``10 kΩ``, ``10 kOhm``, ``4k7``, ``100nF``), compared
  by magnitude and, when the query names one, by unit;
* package tokens (``0805``, ``SOT-23``), compared exactly against an Item's package,
  so ``10k 0805`` excludes 0603 variants;
* free text, matched case-insensitively as a word prefix against name, aliases,
  every level of the category path, specifications, and manufacturer part number.

Every term must match for an Item to be returned.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

_PREFIX_EXPONENTS = {
    "p": -12,
    "n": -9,
    "u": -6,
    "μ": -6,
    "m": -3,
    "k": 3,
    "K": 3,
    "M": 6,
    "meg": 6,
    "Meg": 6,
    "MEG": 6,
    "G": 9,
}

_UNITS = {
    "ω": "ohm",
    "ohm": "ohm",
    "ohms": "ohm",
    "r": "ohm",
    "f": "F",
    "h": "H",
    "v": "V",
    "a": "A",
    "w": "W",
    "hz": "Hz",
}

# Prefixes are case-sensitive (m is milli, M is mega); units are not.
_VALUE_RE = re.compile(
    r"""
    (?<![\w.])
    (?P<number>\d+(?:[.,]\d+)?)
    \s?
    (?P<prefix>meg|Meg|MEG|[pnuμmkKMG])?
    (?P<unit>[oO][hH][mM][sS]?|Ω|[hH][zZ]|[fFhHvVaAwWrR])?
    (?!\w)
    """,
    re.VERBOSE,
)

# RKM notation used on schematics and reels: 4k7, 4R7, 1M5, 2n2.
_RKM_RE = re.compile(r"(?<![\w.])(?P<whole>\d+)(?P<mark>[RrkKMGpnuμm])(?P<frac>\d{1,3})(?!\w)")

_CHIP_PACKAGES = {
    "01005",
    "0201",
    "0402",
    "0603",
    "0805",
    "1008",
    "1206",
    "1210",
    "1806",
    "1812",
    "2010",
    "2512",
}
_PACKAGE_FAMILY_RE = re.compile(
    r"^(?:(?:SOT|SOD|SOIC|SOP|SSOP|TSSOP|MSOP|QFN|DFN|QFP|LQFP|TQFP|BGA|DIP|PDIP|TO|DO)"
    r"\d+[A-Z0-9]*|SMA|SMB|SMC|DPAK|D2PAK)$"
)
_PACKAGE_SPEC_NAMES = {"package", "case", "footprint"}

_WORD_RE = re.compile(r"[\w%+.\-/]+")


@dataclass(frozen=True)
class EngineeringValue:
    magnitude: Decimal
    unit: str | None

    def matches(self, other: "EngineeringValue") -> bool:
        if self.magnitude != other.magnitude:
            return False
        return self.unit is None or other.unit is None or self.unit == other.unit


@dataclass
class ParsedQuery:
    values: list[EngineeringValue] = field(default_factory=list)
    packages: list[str] = field(default_factory=list)
    words: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.values or self.packages or self.words)


@dataclass
class SearchDocument:
    """Search-relevant text of one Item."""

    values: set[EngineeringValue]
    packages: set[str]
    words: list[str]
    compact_part_number: str


def _clean(text: str) -> str:
    # NFKC folds the Ohm sign and micro sign into Greek omega and mu.
    return unicodedata.normalize("NFKC", text)


def _to_value(number: str, prefix: str | None, unit: str | None) -> EngineeringValue:
    magnitude = Decimal(number.replace(",", "."))
    if prefix:
        magnitude = magnitude.scaleb(_PREFIX_EXPONENTS[prefix])
    canonical_unit = _UNITS[unit.lower()] if unit else None
    return EngineeringValue(magnitude.normalize(), canonical_unit)


def _extract_values(text: str) -> tuple[list[EngineeringValue], str]:
    """Return engineering values in ``text`` and the text with them removed.

    Bare numbers such as ``0805`` or ``22`` are left in place: without a prefix or
    unit they are package codes, counts, or gauges rather than values.
    """
    values: list[EngineeringValue] = []

    def rkm(match: re.Match) -> str:
        mark = match["mark"]
        number = f"{match['whole']}.{match['frac']}"
        if mark in "Rr":
            values.append(_to_value(number, None, "r"))
        else:
            values.append(_to_value(number, mark, None))
        return " "

    def value(match: re.Match) -> str:
        if not match["prefix"] and not match["unit"]:
            return match[0]
        try:
            values.append(_to_value(match["number"], match["prefix"], match["unit"]))
        except InvalidOperation:
            return match[0]
        return " "

    text = _RKM_RE.sub(rkm, text)
    text = _VALUE_RE.sub(value, text)
    return values, text


def normalize_package(token: str) -> str | None:
    candidate = re.sub(r"[\s\-_]", "", token).upper()
    if candidate in _CHIP_PACKAGES or _PACKAGE_FAMILY_RE.match(candidate):
        return candidate
    return None


def _words(text: str) -> list[str]:
    return [w.strip(".-/") for w in _WORD_RE.findall(text.lower()) if w.strip(".-/")]


def _compact(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", text.lower())


def parse_query(query: str) -> ParsedQuery:
    values, rest = _extract_values(_clean(query))
    parsed = ParsedQuery(values=values)
    for token in rest.split():
        package = normalize_package(token)
        if package:
            parsed.packages.append(package)
        else:
            parsed.words.extend(_words(token))
    return parsed


def build_document(
    *,
    name: str,
    aliases: Iterable[str],
    category_path: Iterable[str],
    manufacturer_part_number: str | None,
    specifications: Iterable[tuple[str, str]],
) -> SearchDocument:
    aliases = list(aliases)
    specifications = list(specifications)
    values: set[EngineeringValue] = set()
    packages: set[str] = set()
    words: list[str] = []

    for text in (name, *aliases, *(v for _, v in specifications)):
        found, _ = _extract_values(_clean(text))
        values.update(found)

    for spec_name, spec_value in specifications:
        if spec_name.strip().lower() in _PACKAGE_SPEC_NAMES:
            package = normalize_package(spec_value)
            packages.add(package or spec_value.strip().upper())
    if not packages:
        # Without a package specification, fall back to package-like words in the
        # name or aliases, e.g. an alias "10k 0805".
        for text in (name, *aliases):
            for token in _clean(text).split():
                package = normalize_package(token)
                if package:
                    packages.add(package)

    for text in (
        name,
        *aliases,
        *category_path,
        manufacturer_part_number or "",
        *(f"{n} {v}" for n, v in specifications),
    ):
        words.extend(_words(_clean(text)))

    return SearchDocument(
        values=values,
        packages=packages,
        words=words,
        compact_part_number=_compact(manufacturer_part_number or ""),
    )


def matches(query: ParsedQuery, document: SearchDocument) -> bool:
    for wanted in query.values:
        if not any(wanted.matches(v) for v in document.values):
            return False
    for package in query.packages:
        if package not in document.packages:
            return False
    for word in query.words:
        if any(w.startswith(word) for w in document.words):
            continue
        compact = _compact(word)
        if len(compact) >= 3 and compact in document.compact_part_number:
            continue
        return False
    return True
