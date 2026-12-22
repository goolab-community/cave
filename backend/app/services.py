import re
from collections.abc import Iterable
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select, type_coerce, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .db import QUANTITY_DECIMAL_PLACES, Quantity, canonical_decimal
from .images import image_url
from .models import (
    Box,
    Category,
    Compartment,
    Item,
    Rack,
    Shelf,
    StockAdjustment,
    StockEntry,
    StockUnit,
)
from .schemas import (
    BoxSummary,
    CategoryOut,
    CompartmentOut,
    ItemBrief,
    ItemOut,
    LocationPath,
    MarketplaceLinkOut,
    RackOut,
    RoomOut,
    ShelfOut,
    SpecificationOut,
    StockEntryOut,
    StockUnitOut,
)

MAX_QUANTITY = Decimal("1e12")
BOX_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,15}$")


def not_found(what: str) -> HTTPException:
    return HTTPException(404, f"{what} not found")


def conflict(detail: str) -> HTTPException:
    return HTTPException(409, detail)


def invalid(detail: str) -> HTTPException:
    return HTTPException(422, detail)


# Quantities


def validate_quantity(value: Decimal, unit: StockUnit, *, signed: bool = False) -> Decimal:
    if not value.is_finite():
        raise invalid("Quantity must be a finite number")
    if not signed and value < 0:
        raise invalid("Quantity cannot be negative")
    if abs(value) >= MAX_QUANTITY:
        raise invalid("Quantity is too large")
    if not unit.continuous and value != value.to_integral_value():
        raise invalid(f"{unit.name} are counted in whole numbers")
    if -canonical_decimal(value).as_tuple().exponent > QUANTITY_DECIMAL_PLACES:
        raise invalid(f"Quantity allows at most {QUANTITY_DECIMAL_PLACES} decimal places")
    return canonical_decimal(value)


def adjust_stock(db: Session, entry: StockEntry, amount: Decimal, note: str) -> StockAdjustment:
    """Apply a signed adjustment atomically and record it.

    The conditional UPDATE checks and changes the quantity in one statement, so
    concurrent withdrawals cannot take a Stock Entry below zero.
    """
    amount = validate_quantity(amount, entry.item.stock_unit, signed=True)
    if amount == 0:
        raise invalid("Adjustment amount cannot be zero")
    resulting = db.scalar(
        update(StockEntry)
        .where(StockEntry.id == entry.id, StockEntry.quantity + amount >= 0)
        .values(quantity=StockEntry.quantity + amount)
        .returning(StockEntry.quantity)
        .execution_options(synchronize_session=False)
    )
    if resulting is None:
        db.rollback()
        raise conflict("Insufficient stock for this withdrawal")
    adjustment = StockAdjustment(
        stock_entry_id=entry.id, amount=amount, resulting_quantity=resulting, note=note
    )
    db.add(adjustment)
    db.commit()
    db.refresh(entry)
    return adjustment


def place_item(
    db: Session,
    item: Item,
    box_id: int,
    compartment_id: int | None,
    quantity: Decimal,
    note: str = "",
) -> StockEntry:
    """Create a Stock Entry and record any initial quantity, without committing."""
    if item.archived:
        raise conflict("Archived Items cannot receive new placements")
    box = db.get(Box, box_id)
    if not box:
        raise invalid("Box does not exist")
    require_active_box(box)
    compartment = get_compartment(db, box, compartment_id)
    quantity = validate_quantity(quantity, db.get(StockUnit, item.stock_unit_id))

    entry = StockEntry(
        item_id=item.id,
        box_id=box.id,
        compartment_id=compartment.id if compartment else None,
        quantity=quantity,
    )
    db.add(entry)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise conflict("This Item already has a placement at that location") from error
    if quantity:
        db.add(
            StockAdjustment(
                stock_entry_id=entry.id,
                amount=quantity,
                resulting_quantity=quantity,
                note=note or "Initial stock",
            )
        )
    return entry


def item_totals(db: Session, item_ids: Iterable[int]) -> dict[int, tuple[Decimal, int]]:
    ids = list(item_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(
            StockEntry.item_id,
            type_coerce(func.sum(StockEntry.quantity), Quantity),
            func.count(StockEntry.id),
        )
        .where(StockEntry.item_id.in_(ids))
        .group_by(StockEntry.item_id)
    )
    return {item_id: (total, count) for item_id, total, count in rows}


# Box IDs


def next_box_code(db: Session) -> str:
    codes = db.scalars(select(Box.code).where(Box.code.like("B%")))
    numbers = [int(c[1:]) for c in codes if c[1:].isdigit()]
    return f"B{(max(numbers, default=0) + 1):03d}"


def normalize_box_code(code: str) -> str:
    code = code.strip().upper()
    if not BOX_CODE_RE.match(code):
        raise invalid("Box ID must be 1–16 letters, digits, or hyphens")
    return code


# Loading


def require_active_box(box: Box) -> None:
    """Reject changes to a removed Box; it must be restored first."""
    if box.removed_at is not None:
        raise conflict(f"Box {box.code} has been removed; restore it first")


def load_box(db: Session, code: str) -> Box:
    box = db.scalar(
        select(Box)
        .where(Box.code == code.strip().upper())
        .options(
            selectinload(Box.shelf).selectinload(Shelf.rack).selectinload(Rack.room),
            selectinload(Box.compartments),
        )
    )
    if not box:
        raise not_found("Box")
    return box


def entry_query(*, include_removed_boxes: bool = False):
    query = select(StockEntry)
    if not include_removed_boxes:
        query = query.join(Box, StockEntry.box_id == Box.id).where(Box.removed_at.is_(None))
    return query.options(
        selectinload(StockEntry.item).selectinload(Item.stock_unit),
        selectinload(StockEntry.item).selectinload(Item.specifications),
        selectinload(StockEntry.item).selectinload(Item.image),
        selectinload(StockEntry.box)
        .selectinload(Box.shelf)
        .selectinload(Shelf.rack)
        .selectinload(Rack.room),
        selectinload(StockEntry.compartment),
    )


def item_query():
    return select(Item).options(
        selectinload(Item.category).selectinload(Category.parent).selectinload(Category.parent),
        selectinload(Item.stock_unit),
        selectinload(Item.aliases),
        selectinload(Item.specifications),
        selectinload(Item.marketplace_links),
        selectinload(Item.image),
    )


# Serializers


def item_image_url(item: Item) -> str | None:
    return image_url(item.id, item.image.sha256) if item.image else None


def location_path(box: Box) -> LocationPath:
    shelf = box.shelf
    rack = shelf.rack
    return LocationPath(
        room=RoomOut.model_validate(rack.room),
        rack=RackOut.model_validate(rack),
        shelf=ShelfOut.model_validate(shelf),
    )


def box_summary(box: Box) -> BoxSummary:
    return BoxSummary(
        id=box.id,
        code=box.code,
        description=box.description,
        mixed=box.mixed,
        removed_at=box.removed_at,
        location=location_path(box),
    )


def entry_out(entry: StockEntry) -> StockEntryOut:
    item = entry.item
    return StockEntryOut(
        id=entry.id,
        item=ItemBrief(
            id=item.id,
            name=item.name,
            manufacturer_part_number=item.manufacturer_part_number,
            archived=item.archived,
            stock_unit=StockUnitOut.model_validate(item.stock_unit),
            specifications=[SpecificationOut.model_validate(s) for s in item.specifications],
            image_url=item_image_url(item),
        ),
        box=box_summary(entry.box),
        compartment=CompartmentOut.model_validate(entry.compartment) if entry.compartment else None,
        quantity=entry.quantity,
    )


def item_out(item: Item, totals: tuple[Decimal, int] | None) -> ItemOut:
    total, count = totals or (Decimal(0), 0)
    return ItemOut(
        id=item.id,
        name=item.name,
        manufacturer_part_number=item.manufacturer_part_number,
        description=item.description,
        datasheet_url=item.datasheet_url,
        marketplace_links=[MarketplaceLinkOut.model_validate(m) for m in item.marketplace_links],
        category=CategoryOut.model_validate(item.category) if item.category else None,
        stock_unit=StockUnitOut.model_validate(item.stock_unit),
        archived=item.archived,
        aliases=[a.name for a in item.aliases],
        specifications=[SpecificationOut.model_validate(s) for s in item.specifications],
        image_url=item_image_url(item),
        total_quantity=total,
        placement_count=count,
    )


def get_compartment(db: Session, box: Box, compartment_id: int | None) -> Compartment | None:
    if compartment_id is None:
        return None
    compartment = db.get(Compartment, compartment_id)
    if not compartment or compartment.box_id != box.id:
        raise invalid("Compartment does not belong to the selected Box")
    return compartment
