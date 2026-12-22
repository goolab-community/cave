"""LCSC (lcsc.com) product pages.

LCSC renders its pages with Next.js and embeds the product as JSON in the
`__NEXT_DATA__` script, under `props.pageProps.webData`, so no HTML scraping is
needed. Its parameter list has English names and values (`paramNameEn`,
`paramValueEn`).
"""

from .base import ParsedProduct, ParseError, Site, clean_attributes, clean_text, next_data, web_url


def parse(html: str, url: str) -> ParsedProduct:
    page_props = next_data(html).get("props", {}).get("pageProps", {})
    data = page_props.get("webData") if isinstance(page_props, dict) else None
    if not isinstance(data, dict) or not clean_text(data.get("productCode")):
        raise ParseError("This is not an LCSC product page")

    code = clean_text(data["productCode"])
    categories = [
        clean_text(parent.get("catalogNameEn"))
        for parent in data.get("parentCatalogList") or []
        if isinstance(parent, dict)
    ]
    categories.append(clean_text(data.get("catalogName")))
    category_path: list[str] = []
    for name in categories:
        if name and name not in category_path:
            category_path.append(name)

    params = [p for p in data.get("paramVOList") or [] if isinstance(p, dict)]
    rows = [("Package", data.get("encapStandard"))]
    rows += [(p.get("paramNameEn"), p.get("paramValueEn")) for p in params]

    images = [web_url(image) for image in data.get("productImages") or []]
    return ParsedProduct(
        site=SITE.name,
        url=f"https://www.lcsc.com/product-detail/{code}.html",
        supplier_part_number=code,
        manufacturer=clean_text(data.get("brandNameEn")),
        manufacturer_part_number=clean_text(data.get("productModel")),
        title=clean_text(data.get("productNameEn")),
        description=clean_text(data.get("productDescEn")) or clean_text(data.get("productIntroEn")),
        category_path=category_path,
        unit=clean_text(data.get("productUnit")),
        datasheet_url=web_url(data.get("pdfUrl")),
        image_url=next((image for image in images if image), None),
        attributes=clean_attributes(rows),
    )


SITE = Site(name="LCSC", hosts=("lcsc.com",), fetchable=True, parse=parse)
