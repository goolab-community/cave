"""Reading marketplace product pages, and filling the New Item form from them."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import matching
from ..db import get_db
from ..parsers import SITES, PageFetchError, ParseError, UnsupportedSite, read_product_page
from ..schemas import (
    AiUsageOut,
    ParsedProductOut,
    ProductDraftOut,
    ProductPageIn,
    ProductSiteOut,
)

router = APIRouter()


def _read(payload: ProductPageIn):
    try:
        return read_product_page(payload.url, payload.html)
    except (UnsupportedSite, ParseError) as error:
        raise HTTPException(422, str(error)) from error
    except PageFetchError as error:
        raise HTTPException(502, str(error)) from error


@router.get("/product-pages/sites", response_model=list[ProductSiteOut])
def list_sites():
    """The marketplaces Cave has a parser for."""
    return [ProductSiteOut(name=s.name, hosts=list(s.hosts), fetchable=s.fetchable) for s in SITES]


@router.post("/product-pages/parse", response_model=ParsedProductOut)
def parse_product_page(payload: ProductPageIn):
    """Read a product page from a supported marketplace and return its facts.

    The API downloads the page from `url` unless `html` is given; sites that block
    downloads need the saved page as `html`. Nothing is stored.
    """
    return _read(payload)


@router.post("/product-pages/draft", response_model=ProductDraftOut)
def draft_from_product_page(payload: ProductPageIn, db: Session = Depends(get_db)):
    """Read a product page and fill a New Item draft from it, matched by AI when available.

    No Item is created: the form shows the draft for review. Each AI call counts
    toward the daily limit and monthly budget (`GET /ai/usage`); when AI is off or
    a limit is reached, the draft uses the page's own field names.
    """
    product = _read(payload)
    result = matching.draft_item(db, product)
    return ProductDraftOut(
        product=result.product,
        draft=asdict(result.draft),
        ai={"used": result.ai_used, "message": result.ai_message, "warnings": result.warnings},
        usage=asdict(matching.usage(db)),
    )


@router.get("/ai/usage", response_model=AiUsageOut)
def ai_usage(db: Session = Depends(get_db)):
    """AI matching limits and how much of them is used (days and months in UTC)."""
    return asdict(matching.usage(db))
