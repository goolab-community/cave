"""What every marketplace parser returns, and helpers they share.

A parser turns one product page from one website into a `ParsedProduct`: the
page's own field names and values, cleaned up but not yet matched to Cave's
Item fields. Matching them to an Item is a separate step.
"""

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

# Values sites show for "not specified"; they say nothing about the part.
PLACEHOLDER_VALUES = frozenset({"", "-", "--", "—", "n/a", "na", "none", "null", "unknown"})


class ParseError(ValueError):
    """The page is not a product page this parser understands."""


@dataclass
class Attribute:
    """One row of the product's specification table, as the site names it."""

    name: str
    value: str


@dataclass
class ParsedProduct:
    """A product page reduced to its useful facts, in the site's own terms."""

    site: str  # display name, e.g. "LCSC"; also the Marketplace Link name
    url: str  # canonical product page, usable as a Marketplace Link
    supplier_part_number: str | None = None  # the site's own catalogue number, e.g. "C25804"
    manufacturer: str | None = None
    manufacturer_part_number: str | None = None
    title: str | None = None  # the site's short product name
    description: str | None = None
    category_path: list[str] = field(default_factory=list)  # the site's categories, top first
    unit: str | None = None  # how the site counts the part, e.g. "Piece"
    datasheet_url: str | None = None
    image_url: str | None = None
    attributes: list[Attribute] = field(default_factory=list)


@dataclass(frozen=True)
class Site:
    """A website Cave can read product pages from."""

    name: str
    hosts: tuple[str, ...]  # registrable domains; subdomains match too
    # False when the site blocks automated downloads: its pages must be supplied as HTML.
    fetchable: bool
    parse: Callable[[str, str], ParsedProduct]  # (html, url) -> ParsedProduct

    def handles(self, host: str) -> bool:
        host = host.lower().rstrip(".")
        return any(host == h or host.endswith("." + h) for h in self.hosts)


def clean_text(value: object) -> str | None:
    """Collapse whitespace; None for empty values and "not specified" placeholders."""
    if value is None or isinstance(value, (dict, list, bool)):
        return None
    text = " ".join(str(value).split())
    return None if text.lower() in PLACEHOLDER_VALUES else text


def web_url(value: object) -> str | None:
    """An absolute http(s) URL, or None. Protocol-relative links become https."""
    text = clean_text(value)
    if not text or " " in text:
        return None
    if text.startswith("//"):
        text = "https:" + text
    scheme, sep, rest = text.partition("://")
    if not sep or scheme.lower() not in ("http", "https") or not rest:
        return None
    return text


def clean_attributes(pairs: Iterable[tuple[object, object]]) -> list[Attribute]:
    """Drop rows without a name or value, and repeated names (the first one wins)."""
    seen: set[str] = set()
    rows: list[Attribute] = []
    for raw_name, raw_value in pairs:
        name, value = clean_text(raw_name), clean_text(raw_value)
        if not name or not value or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        rows.append(Attribute(name, value))
    return rows


_NEXT_DATA = re.compile(
    r"<script[^>]*\bid=[\"']__NEXT_DATA__[\"'][^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE
)


def next_data(html: str) -> dict:
    """The JSON a Next.js site embeds in its pages, or {} if there is none."""
    match = _NEXT_DATA.search(html)
    if not match:
        return {}
    try:
        data = json.loads(match.group(1))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
