"""Marketplace product page parsers: one module per website.

`read_product_page` finds the parser for a product URL, downloads the page when
the site allows it (or uses HTML the user supplied), and returns the page as a
clean `ParsedProduct`. Pages are downloaded only from the sites listed in
`SITES`, and redirects may not leave that site.
"""

import urllib.error
import urllib.parse
import urllib.request

from . import lcsc
from .base import Attribute, ParsedProduct, ParseError, Site

__all__ = [
    "SITES",
    "Attribute",
    "PageFetchError",
    "ParseError",
    "ParsedProduct",
    "Site",
    "UnsupportedSite",
    "read_product_page",
    "site_for_url",
]

SITES: tuple[Site, ...] = (lcsc.SITE,)

MAX_PAGE_BYTES = 5 * 1024 * 1024
PAGE_TIMEOUT_SECONDS = 15
PAGE_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) CaveInventory/1"


class UnsupportedSite(ValueError):
    """No parser handles this URL's website."""


class PageFetchError(Exception):
    """The site's page could not be downloaded."""


def site_for_url(url: str) -> Site:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsupportedSite("Product links must be web addresses")
    for site in SITES:
        if site.handles(parts.hostname):
            return site
    names = ", ".join(site.name for site in SITES)
    raise UnsupportedSite(f"Cave cannot read pages from {parts.hostname} yet (supported: {names})")


class _SameSiteRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, site: Site):
        self.site = site

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urllib.parse.urlsplit(newurl)
        if parts.scheme not in ("http", "https") or not self.site.handles(parts.hostname or ""):
            raise PageFetchError(f"{self.site.name} redirected to another website")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_page(request: urllib.request.Request, site: Site):
    opener = urllib.request.build_opener(_SameSiteRedirects(site))
    return opener.open(request, timeout=PAGE_TIMEOUT_SECONDS)


def fetch_page(url: str, site: Site) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": PAGE_USER_AGENT,
            "Accept": "text/html",
            "Accept-Language": "en-US,en;q=0.8",
        },
    )
    try:
        with open_page(request, site) as response:
            if response.headers.get_content_type() != "text/html":
                raise PageFetchError(f"{site.name} did not return a web page")
            data = response.read(MAX_PAGE_BYTES + 1)
            charset = response.headers.get_content_charset() or "utf-8"
    except PageFetchError:
        raise
    except urllib.error.HTTPError as error:
        raise PageFetchError(f"{site.name} refused the download (HTTP {error.code})") from error
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        reason = getattr(error, "reason", None) or error
        raise PageFetchError(f"Could not download the {site.name} page: {reason}") from error
    if len(data) > MAX_PAGE_BYTES:
        raise PageFetchError(f"The {site.name} page is larger than {MAX_PAGE_BYTES // 2**20} MB")
    return data.decode(charset, errors="replace")


def read_product_page(url: str, html: str | None = None) -> ParsedProduct:
    """Parse a product page, downloading it unless its HTML is given.

    Raises UnsupportedSite, PageFetchError, or ParseError.
    """
    site = site_for_url(url)
    if html is None:
        if not site.fetchable:
            raise PageFetchError(
                f"{site.name} blocks automatic downloads: save the product page "
                "from your browser and upload it instead"
            )
        html = fetch_page(url, site)
    return site.parse(html, url)
