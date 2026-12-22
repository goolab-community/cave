from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ShortName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
OptionalText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]

MAX_MARKETPLACE_LINKS = 3
MAX_INITIAL_PLACEMENTS = 20


def _require_http_url(value: str) -> str:
    # Links are rendered as href; only web URLs are accepted (no javascript: etc.).
    scheme, sep, rest = value.partition("://")
    if not sep or scheme.lower() not in ("http", "https") or not rest or " " in value:
        raise ValueError("Link must be a web address starting with http:// or https://")
    return value


WebUrl = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2048),
    AfterValidator(_require_http_url),
]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Catalogue


class CategoryIn(Schema):
    name: Name
    parent_id: int | None = None


class CategoryUpdate(Schema):
    """Rename and/or move a Category; a `parent_id` of null moves it to the top level."""

    name: Name | None = None
    parent_id: int | None = None


class CategoryOut(Schema):
    id: int
    name: str
    parent_id: int | None
    path: list[str]


class CategoryItem(Schema):
    id: int
    name: str
    archived: bool


class CategoryUsage(Schema):
    """How many Items use a Category, with the first few by name as examples."""

    total: int
    items: list[CategoryItem]
    # Direct subcategories; removing the Category moves them up one level.
    subcategories: list[CategoryOut]


class StockUnitIn(Schema):
    code: ShortName
    name: Name
    continuous: bool = False


class StockUnitOut(Schema):
    id: int
    code: str
    name: str
    continuous: bool


class SpecificationIn(Schema):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    value: Name


class SpecificationOut(Schema):
    name: str
    value: str


class MarketplaceLinkIn(Schema):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    url: WebUrl


class MarketplaceLinkOut(Schema):
    name: str
    url: str


class ItemIn(Schema):
    name: Name
    manufacturer_part_number: OptionalText | None = None
    description: Description | None = None
    datasheet_url: WebUrl | None = None
    marketplace_links: list[MarketplaceLinkIn] = Field(
        default_factory=list, max_length=MAX_MARKETPLACE_LINKS
    )
    category_id: int | None = None
    stock_unit_id: int
    aliases: list[Name] = Field(default_factory=list)
    specifications: list[SpecificationIn] = Field(default_factory=list)


class PlacementIn(Schema):
    """One Box (optionally a Compartment) to place a new Item in, with its quantity."""

    box_id: int
    compartment_id: int | None = None
    quantity: Decimal = Decimal(0)


class ItemCreateIn(ItemIn):
    """A new Item, optionally placed in one or more Boxes in the same request."""

    placements: list[PlacementIn] = Field(default_factory=list, max_length=MAX_INITIAL_PLACEMENTS)


class RemoteImageIn(Schema):
    """Web address of a picture dragged in from another site."""

    url: WebUrl


class ItemOut(Schema):
    id: int
    name: str
    manufacturer_part_number: str | None
    description: str | None
    datasheet_url: str | None
    marketplace_links: list[MarketplaceLinkOut]
    category: CategoryOut | None
    stock_unit: StockUnitOut
    archived: bool
    aliases: list[str]
    specifications: list[SpecificationOut]
    # Versioned URL of the Item's picture, or null when it has none.
    image_url: str | None
    total_quantity: Decimal
    placement_count: int


class ItemPage(Schema):
    items: list[ItemOut]
    total: int
    limit: int
    offset: int


# Locations


class RoomIn(Schema):
    name: Name


class RoomOut(Schema):
    id: int
    name: str


class RackIn(Schema):
    room_id: int
    name: ShortName


class RackUpdate(Schema):
    name: ShortName


class RackOut(Schema):
    id: int
    room_id: int
    name: str


class ShelfIn(Schema):
    rack_id: int
    name: ShortName


class ShelfUpdate(Schema):
    name: ShortName


class ShelfOut(Schema):
    id: int
    rack_id: int
    name: str


class CompartmentIn(Schema):
    name: ShortName


class CompartmentOut(Schema):
    id: int
    name: str


class BoxIn(Schema):
    code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=16)] | None = None
    description: OptionalText = ""
    shelf_id: int
    mixed: bool = False


class BoxUpdate(Schema):
    """Box ID is permanent and therefore not updatable."""

    description: OptionalText | None = None
    shelf_id: int | None = None
    mixed: bool | None = None


class LocationPath(Schema):
    room: RoomOut
    rack: RackOut
    shelf: ShelfOut


class BoxOut(Schema):
    id: int
    code: str
    description: str
    mixed: bool
    removed_at: datetime | None
    location: LocationPath
    compartments: list[CompartmentOut]


class BoxSummary(Schema):
    id: int
    code: str
    description: str
    mixed: bool
    removed_at: datetime | None
    location: LocationPath


class ShelfTree(ShelfOut):
    boxes: list[BoxOut]


class RackTree(RackOut):
    shelves: list[ShelfTree]


class RoomTree(RoomOut):
    racks: list[RackTree]


# Stock


class StockEntryIn(Schema):
    item_id: int
    box_id: int
    compartment_id: int | None = None
    quantity: Decimal = Decimal(0)
    note: OptionalText = ""


class AdjustmentIn(Schema):
    amount: Decimal
    note: OptionalText = ""


class AdjustmentOut(Schema):
    id: int
    amount: Decimal
    resulting_quantity: Decimal
    note: str
    created_at: datetime


class ItemBrief(Schema):
    id: int
    name: str
    manufacturer_part_number: str | None
    archived: bool
    stock_unit: StockUnitOut
    specifications: list[SpecificationOut]
    image_url: str | None


class StockEntryOut(Schema):
    id: int
    item: ItemBrief
    box: BoxSummary
    compartment: CompartmentOut | None
    quantity: Decimal


class BoxDetail(BoxOut):
    contents: list[StockEntryOut]


class ItemDetail(ItemOut):
    placements: list[StockEntryOut]


# Search


class SearchResult(Schema):
    item: ItemOut
    available: bool
    locations: list[StockEntryOut]


# Marketplace product pages

# A saved product page; LCSC's full pages are about 0.5 MB.
MAX_PRODUCT_PAGE_CHARS = 5 * 1024 * 1024


class ProductPageIn(Schema):
    """A marketplace product page: its address, and its HTML if the site blocks downloads."""

    url: WebUrl
    html: str | None = Field(None, min_length=1, max_length=MAX_PRODUCT_PAGE_CHARS)


class ProductAttributeOut(Schema):
    name: str
    value: str


class ParsedProductOut(Schema):
    """A product page in the site's own terms, not yet matched to Item fields."""

    site: str
    url: str
    supplier_part_number: str | None
    manufacturer: str | None
    manufacturer_part_number: str | None
    title: str | None
    description: str | None
    category_path: list[str]
    unit: str | None
    datasheet_url: str | None
    image_url: str | None
    attributes: list[ProductAttributeOut]


class ProductSiteOut(Schema):
    name: str
    hosts: list[str]
    # False: the site blocks automated downloads, so its page must be uploaded as HTML.
    fetchable: bool


class ItemDraftOut(Schema):
    """A New Item form filled in from a product page; nothing is saved yet."""

    name: str
    manufacturer_part_number: str | None
    description: str | None
    category_id: int | None
    stock_unit_id: int | None
    aliases: list[str]
    specifications: list[SpecificationIn]
    datasheet_url: str | None
    marketplace_links: list[MarketplaceLinkOut]
    image_url: str | None


class AiUsageOut(Schema):
    """AI matching limits and use so far (days and months in UTC)."""

    configured: bool
    model: str
    today_requests: int
    daily_limit: int
    month_cost: Decimal  # US dollars
    monthly_budget: Decimal


class AiResultOut(Schema):
    used: bool
    # Why AI was not used; shown next to the filled form.
    message: str | None
    warnings: list[str]


class ProductDraftOut(Schema):
    product: ParsedProductOut
    draft: ItemDraftOut
    ai: AiResultOut
    usage: AiUsageOut
