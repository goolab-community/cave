"""Item image rules: accepted formats and size, and fetching dragged-in pictures.

The browser shrinks a photo before upload, so the API only checks that the bytes
are a small WebP, JPEG, or PNG image; it does not decode or resize them.
"""

import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException, Request

MAX_IMAGE_BYTES = 256 * 1024
# An image fetched from a web address is the original, before the browser shrinks it.
MAX_REMOTE_IMAGE_BYTES = 15 * 1024 * 1024
REMOTE_TIMEOUT_SECONDS = 10
# A browser-like User-Agent: some sites refuse urllib's default one.
REMOTE_USER_AGENT = "Mozilla/5.0 (compatible; CaveInventory/1)"


def sniff_image_type(data: bytes) -> str | None:
    """The image media type from the file signature, or None if not accepted."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def image_body(request: Request) -> bytes:
    """Read the raw request body, rejecting it as soon as it exceeds the limit."""
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(413, f"Image must be at most {MAX_IMAGE_BYTES // 1024} KB")
    return bytes(data)


def image_url(item_id: int, sha256: str) -> str:
    """Versioned URL: it changes whenever the image does, so browsers may cache it forever."""
    return f"/api/v1/items/{item_id}/image?v={sha256[:16]}"


class _WebOnlyRedirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to other web addresses (never file:, ftp:, …)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme not in ("http", "https"):
            raise HTTPException(422, "The picture link redirects to a non-web address")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_WebOnlyRedirects)


def open_url(request: urllib.request.Request):
    return _opener.open(request, timeout=REMOTE_TIMEOUT_SECONDS)


def fetch_remote_image(url: str) -> tuple[bytes, str]:
    """Download an image the user dragged in from another site, for the browser to shrink.

    Browsers cannot read most other sites' images (CORS), so the API fetches them.
    `url` must already be an http(s) address. Returns the bytes and media type.
    """
    request = urllib.request.Request(
        url, headers={"User-Agent": REMOTE_USER_AGENT, "Accept": "image/*"}
    )
    try:
        with open_url(request) as response:
            content_type = response.headers.get_content_type()
            # SVG can carry scripts and cannot be shrunk to a bitmap reliably.
            if not content_type.startswith("image/") or content_type == "image/svg+xml":
                raise HTTPException(415, "The link does not point to a picture")
            data = response.read(MAX_REMOTE_IMAGE_BYTES + 1)
    except HTTPException:
        raise
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        reason = getattr(error, "reason", None) or error
        raise HTTPException(502, f"Could not download the picture: {reason}") from error
    if len(data) > MAX_REMOTE_IMAGE_BYTES:
        limit = MAX_REMOTE_IMAGE_BYTES // (1024 * 1024)
        raise HTTPException(413, f"The picture is larger than {limit} MB")
    return data, content_type
