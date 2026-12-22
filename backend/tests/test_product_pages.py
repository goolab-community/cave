"""Marketplace product page parsers, and the API that reads a page for the New Item form.

Fixtures in `fixtures/product_pages/` are real pages trimmed to what the parsers
read; see the README there. Tests never touch the network.
"""

import urllib.error
from email.message import Message
from pathlib import Path

import pytest

from backend.app import parsers
from backend.app.parsers import (
    Attribute,
    PageFetchError,
    ParseError,
    Site,
    UnsupportedSite,
    lcsc,
    read_product_page,
    site_for_url,
)
from backend.app.parsers.base import clean_attributes, clean_text, web_url

FIXTURES = Path(__file__).parent / "fixtures" / "product_pages"
LCSC_CODES = ("C25804", "C14663", "C2040", "C6186", "C46398")


def page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def lcsc_page(code: str):
    return lcsc.parse(page(f"lcsc_{code}.html"), f"https://www.lcsc.com/product-detail/{code}.html")


def test_lcsc_resistor_page_gives_a_clean_specification_table():
    product = lcsc_page("C25804")
    assert product.site == "LCSC"
    assert product.url == "https://www.lcsc.com/product-detail/C25804.html"
    assert product.supplier_part_number == "C25804"
    assert product.manufacturer == "UNI-ROYAL"
    assert product.manufacturer_part_number == "0603WAF1002T5E"
    assert product.title == "RES 10kΩ ±1% 100mW 0603"
    assert product.description == "10kΩ ±1% 100mW 0603 Thick Film Resistor"
    assert product.category_path == ["Passives", "Resistors", "Chip Resistor - Surface Mount"]
    assert product.unit == "Piece"
    assert product.datasheet_url.startswith("https://datasheet.lcsc.com/datasheet/pdf/")
    assert product.image_url.startswith("https://assets.lcsc.com/images/")
    assert product.attributes == [
        Attribute("Package", "0603"),
        Attribute("Power(Watts)", "100mW"),
        Attribute("Resistance", "10kΩ"),
        Attribute("Voltage Rating", "75V"),
        Attribute("Type", "Thick Film Resistor"),
        Attribute("Temperature Coefficient", "±100ppm/℃"),
        Attribute("Tolerance", "±1%"),
        Attribute("Operating Temperature", "-55℃~+155℃"),
    ]


@pytest.mark.parametrize("code", LCSC_CODES)
def test_every_lcsc_fixture_parses(code):
    product = lcsc_page(code)
    assert product.supplier_part_number == code
    assert product.manufacturer and product.manufacturer_part_number and product.title
    assert product.datasheet_url and product.image_url
    assert len(product.category_path) == 3
    assert product.attributes[0].name == "Package"
    names = [a.name.casefold() for a in product.attributes]
    assert len(names) == len(set(names))
    assert all(a.value and a.value != "-" for a in product.attributes)


def test_lcsc_drops_placeholder_values_and_falls_back_for_descriptions():
    connector = lcsc_page("C46398")
    rows = {a.name: a.value for a in connector.attributes}
    assert "Operating Temperature" not in rows  # LCSC shows "-" for it
    assert rows["Package"] == "Through Hole,Right Angle"
    assert rows["Connector Type"] == "Mini-B"

    microcontroller = lcsc_page("C2040")  # no productDescEn: falls back to productIntroEn
    assert microcontroller.description == (
        "ARM Cortex-M0+ 32 Bit 133MHz LQFN-56(7x7) Microcontrollers"
    )
    assert microcontroller.title == "A microcontroller"
    assert {"CPU Core": "ARM Cortex-M0+"}.items() <= {
        a.name: a.value for a in microcontroller.attributes
    }.items()


def test_lcsc_rejects_pages_without_a_product():
    url = "https://www.lcsc.com/product-detail/C1.html"
    for html in (
        "<html><body>Search results</body></html>",
        '<script id="__NEXT_DATA__">{not json</script>',
        '<script id="__NEXT_DATA__">{"props": {"pageProps": {"webData": null}}}</script>',
        '<script id="__NEXT_DATA__">{"props": {"pageProps": {"webData": {"productCode": ""}}}}'
        "</script>",
    ):
        with pytest.raises(ParseError):
            lcsc.parse(html, url)


def test_cleaning_helpers():
    assert clean_text("  10 kΩ \n ±1% ") == "10 kΩ ±1%"
    assert [clean_text(v) for v in (None, "", " - ", "N/A", "--", {"a": 1}, True)] == [None] * 7
    assert clean_text(5) == "5"
    assert web_url("//datasheet.example/a.pdf") == "https://datasheet.example/a.pdf"
    assert web_url("HTTPS://x.example/a") == "HTTPS://x.example/a"
    for bad in ("javascript:alert(1)", "/relative/path", "https://", "ftp://x.example/a", None):
        assert web_url(bad) is None
    assert clean_attributes(
        [("Resistance", "10k"), ("resistance", "1k"), ("", "x"), ("Power", "-"), ("Tol", " 1% ")]
    ) == [Attribute("Resistance", "10k"), Attribute("Tol", "1%")]


def test_site_lookup_matches_the_domain_and_its_subdomains_only():
    for url in (
        "https://www.lcsc.com/product-detail/C25804.html",
        "https://lcsc.com/x",
        "http://m.LCSC.com/x",
    ):
        assert site_for_url(url) is lcsc.SITE
    for url in (
        "https://notlcsc.com/x",
        "https://lcsc.com.evil.example/x",
        "https://shop.example/lcsc.com",
        "file:///etc/passwd",
        "lcsc.com/x",
    ):
        with pytest.raises(UnsupportedSite):
            site_for_url(url)


class FakePage:
    def __init__(self, body: bytes, content_type: str = "text/html; charset=utf-8"):
        self.body = body
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def read(self, limit: int) -> bytes:
        return self.body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_read_product_page_downloads_supported_sites(monkeypatch):
    requested = []

    def open_page(request, site):
        requested.append((request, site))
        return FakePage(page("lcsc_C14663.html").encode())

    monkeypatch.setattr(parsers, "open_page", open_page)
    product = read_product_page("https://www.lcsc.com/product-detail/C14663.html")
    assert product.manufacturer_part_number == "CC0603KRX7R9BB104"
    request, site = requested[0]
    assert request.full_url == "https://www.lcsc.com/product-detail/C14663.html"
    assert site is lcsc.SITE
    assert "Mozilla" in request.get_header("User-agent")


def test_read_product_page_reports_download_failures(monkeypatch):
    url = "https://www.lcsc.com/product-detail/C1.html"

    def serve(response):
        def open_page(request, site):
            if isinstance(response, Exception):
                raise response
            return response

        monkeypatch.setattr(parsers, "open_page", open_page)

    blocked = urllib.error.HTTPError(url, 403, "Forbidden", Message(), None)
    cases = (
        (blocked, "HTTP 403"),
        (urllib.error.URLError("timed out"), "timed out"),
        (FakePage(b"%PDF", "application/pdf"), "did not return a web page"),
        (FakePage(bytes(parsers.MAX_PAGE_BYTES + 1)), "larger than"),
    )
    for response, message in cases:
        serve(response)
        with pytest.raises(PageFetchError, match=message):
            read_product_page(url)


def test_redirects_may_not_leave_the_site():
    handler = parsers._SameSiteRedirects(lcsc.SITE)
    with pytest.raises(PageFetchError, match="another website"):
        handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example/")
    with pytest.raises(PageFetchError):
        handler.redirect_request(None, None, 302, "Found", {}, "file:///etc/passwd")


def test_sites_that_block_downloads_need_the_saved_page(monkeypatch):
    def parse(html, url):
        return parsers.ParsedProduct(site="Blocked", url=url, title=html)

    blocked = Site(name="Blocked", hosts=("blocked.example",), fetchable=False, parse=parse)
    monkeypatch.setattr(parsers, "SITES", (*parsers.SITES, blocked))
    monkeypatch.setattr(parsers, "open_page", pytest.fail)
    url = "https://www.blocked.example/p/1"
    with pytest.raises(PageFetchError, match="save the product page"):
        read_product_page(url)
    assert read_product_page(url, "<html>saved</html>").title == "<html>saved</html>"


def test_api_parses_a_supplied_page_and_stores_nothing(client, monkeypatch):
    monkeypatch.setattr(parsers, "open_page", pytest.fail)
    response = client.post(
        "/api/v1/product-pages/parse",
        json={
            "url": "https://www.lcsc.com/product-detail/C6186.html",
            "html": page("lcsc_C6186.html"),
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["site"] == "LCSC"
    assert body["manufacturer_part_number"] == "AMS1117-3.3"
    assert body["category_path"][-1] == "Voltage Regulators - Linear, Low Drop Out (LDO) Regulators"
    assert {"name": "Output Voltage", "value": "3.3V"} in body["attributes"]
    assert client.get("/api/v1/items").json()["total"] == 0


def test_api_reports_unsupported_sites_bad_pages_and_download_failures(client, monkeypatch):
    def parse(payload):
        return client.post("/api/v1/product-pages/parse", json=payload)

    assert parse({"url": "https://shop.example/p/1"}).status_code == 422
    assert parse({"url": "javascript:alert(1)"}).status_code == 422
    assert parse({"url": "https://www.lcsc.com/x", "html": ""}).status_code == 422
    not_product = parse({"url": "https://www.lcsc.com/x", "html": "<html></html>"})
    assert not_product.status_code == 422
    assert "not an LCSC product page" in not_product.json()["detail"]

    def refuse(request, site):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", Message(), None)

    monkeypatch.setattr(parsers, "open_page", refuse)
    refused = parse({"url": "https://www.lcsc.com/product-detail/C1.html"})
    assert refused.status_code == 502
    assert "HTTP 403" in refused.json()["detail"]


def test_api_lists_supported_sites(client):
    sites = client.get("/api/v1/product-pages/sites").json()
    assert {"name": "LCSC", "hosts": ["lcsc.com"], "fetchable": True} in sites
