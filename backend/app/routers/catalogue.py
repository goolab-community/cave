import hashlib

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import exists, func, select, update
from sqlalchemy.orm import Session, undefer

from ..categories import CategoryTree, check_placement, check_removal
from ..db import get_db
from ..images import fetch_remote_image, image_body, sniff_image_type
from ..models import (
    Alias,
    Category,
    Item,
    ItemImage,
    MarketplaceLink,
    Specification,
    StockEntry,
    StockUnit,
    utcnow,
)
from ..schemas import (
    CategoryIn,
    CategoryOut,
    CategoryUpdate,
    CategoryUsage,
    ItemCreateIn,
    ItemDetail,
    ItemIn,
    ItemOut,
    ItemPage,
    RemoteImageIn,
    StockUnitIn,
    StockUnitOut,
)
from ..services import (
    conflict,
    entry_out,
    entry_query,
    invalid,
    item_out,
    item_query,
    item_totals,
    not_found,
    place_item,
)

router = APIRouter()


# Categories


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    """Every Category in tree order: each parent before its children, siblings by name."""
    return CategoryTree.load(db).ordered()


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryIn, db: Session = Depends(get_db)):
    check_placement(CategoryTree.load(db), name=payload.name, parent_id=payload.parent_id)
    category = Category(name=payload.name, parent_id=payload.parent_id)
    db.add(category)
    db.commit()
    return category


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, payload: CategoryUpdate, db: Session = Depends(get_db)):
    """Rename a Category, move it under another parent, or both."""
    category = _load_category(db, category_id)
    name = payload.name if payload.name is not None else category.name
    moving = "parent_id" in payload.model_fields_set
    parent_id = payload.parent_id if moving else category.parent_id
    check_placement(CategoryTree.load(db), name=name, parent_id=parent_id, category=category)
    category.name = name
    category.parent_id = parent_id
    db.commit()
    db.refresh(category)
    return category


CATEGORY_USAGE_EXAMPLES = 5


def _load_category(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if not category:
        raise not_found("Category")
    return category


@router.get("/categories/{category_id}/usage", response_model=CategoryUsage)
def category_usage(category_id: int, db: Session = Depends(get_db)):
    """Items using a Category directly, archived ones included, and its subcategories.

    Used for the removal warning.
    """
    _load_category(db, category_id)
    in_category = Item.category_id == category_id
    total = db.scalar(select(func.count(Item.id)).where(in_category))
    examples = db.scalars(
        select(Item)
        .where(in_category)
        .order_by(Item.archived, func.lower(Item.name), Item.id)
        .limit(CATEGORY_USAGE_EXAMPLES)
    ).all()
    subcategories = CategoryTree.load(db).children.get(category_id, [])
    return CategoryUsage(
        total=total,
        items=examples,
        subcategories=[CategoryOut.model_validate(c) for c in subcategories],
    )


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a Category; Items that used it become Uncategorised, not deleted.

    Its subcategories move up one level, keeping their own Items.
    """
    category = _load_category(db, category_id)
    check_removal(CategoryTree.load(db), category)
    db.execute(update(Item).where(Item.category_id == category_id).values(category_id=None))
    db.execute(
        update(Category)
        .where(Category.parent_id == category_id)
        .values(parent_id=category.parent_id)
    )
    db.delete(category)
    db.commit()
    return Response(status_code=204)


# Stock units


@router.get("/stock-units", response_model=list[StockUnitOut])
def list_stock_units(db: Session = Depends(get_db)):
    return db.scalars(select(StockUnit).order_by(StockUnit.name)).all()


@router.post("/stock-units", response_model=StockUnitOut, status_code=201)
def create_stock_unit(payload: StockUnitIn, db: Session = Depends(get_db)):
    code = payload.code.lower()
    if db.scalar(select(StockUnit.id).where(StockUnit.code == code)):
        raise conflict("Stock unit already exists")
    unit = StockUnit(code=code, name=payload.name, continuous=payload.continuous)
    db.add(unit)
    db.commit()
    return unit


# Items


def _apply_item(db: Session, item: Item, payload: ItemIn) -> None:
    if payload.category_id is not None and not db.get(Category, payload.category_id):
        raise invalid("Category does not exist")
    if not db.get(StockUnit, payload.stock_unit_id):
        raise invalid("Stock unit does not exist")
    if item.id is not None and payload.stock_unit_id != item.stock_unit_id:
        has_stock = db.scalar(select(exists().where(StockEntry.item_id == item.id)))
        if has_stock:
            raise conflict("Stock unit cannot change once the Item has Stock Entries")

    aliases = list(dict.fromkeys(payload.aliases))
    spec_names = [s.name.lower() for s in payload.specifications]
    if len(spec_names) != len(set(spec_names)):
        raise invalid("Specification names must be unique")

    item.name = payload.name
    item.manufacturer_part_number = payload.manufacturer_part_number or None
    item.description = payload.description or None
    item.datasheet_url = payload.datasheet_url or None
    item.category_id = payload.category_id
    item.stock_unit_id = payload.stock_unit_id
    # Replace aliases and specifications; flush deletions first so the unique
    # constraints do not see old and new rows together.
    item.aliases.clear()
    item.specifications.clear()
    item.marketplace_links.clear()
    db.flush()
    item.aliases.extend(Alias(name=a) for a in aliases)
    item.specifications.extend(
        Specification(name=s.name, value=s.value) for s in payload.specifications
    )
    item.marketplace_links.extend(
        MarketplaceLink(name=link.name, url=link.url) for link in payload.marketplace_links
    )


def _item_out(db: Session, item: Item) -> ItemOut:
    return item_out(item, item_totals(db, [item.id]).get(item.id))


def _load_item(db: Session, item_id: int) -> Item:
    item = db.scalar(item_query().where(Item.id == item_id))
    if not item:
        raise not_found("Item")
    return item


@router.get("/items", response_model=ItemPage)
def list_items(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    category_id: int | None = None,
    include_archived: bool = False,
    db: Session = Depends(get_db),
):
    filters = []
    if not include_archived:
        filters.append(Item.archived.is_(False))
    if category_id is not None:
        # A Category's Items include those in its subcategories.
        tree = CategoryTree.load(db)
        ids = [c.id for c in tree.subtree(category_id)] if category_id in tree.by_id else []
        filters.append(Item.category_id.in_(ids))
    total = db.scalar(select(func.count(Item.id)).where(*filters))
    items = db.scalars(
        item_query()
        .where(*filters)
        .order_by(func.lower(Item.name), Item.id)
        .limit(limit)
        .offset(offset)
    ).all()
    totals = item_totals(db, (i.id for i in items))
    return ItemPage(
        items=[item_out(i, totals.get(i.id)) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/items", response_model=ItemOut, status_code=201)
def create_item(payload: ItemCreateIn, db: Session = Depends(get_db)):
    """Create an Item, and place it in any number of Boxes in the same transaction."""
    locations = [(p.box_id, p.compartment_id) for p in payload.placements]
    if len(locations) != len(set(locations)):
        raise invalid("Each Box or Compartment can be listed only once")
    item = Item(archived=False)
    db.add(item)
    _apply_item(db, item, payload)
    db.flush()
    for placement in payload.placements:
        place_item(db, item, placement.box_id, placement.compartment_id, placement.quantity)
    db.commit()
    return _item_out(db, _load_item(db, item.id))


@router.get("/items/{item_id}", response_model=ItemDetail)
def get_item(item_id: int, db: Session = Depends(get_db)):
    item = _load_item(db, item_id)
    entries = db.scalars(
        entry_query().where(StockEntry.item_id == item_id).order_by(StockEntry.id)
    ).all()
    return ItemDetail(
        **_item_out(db, item).model_dump(), placements=[entry_out(e) for e in entries]
    )


@router.put("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: int, payload: ItemIn, db: Session = Depends(get_db)):
    item = _load_item(db, item_id)
    _apply_item(db, item, payload)
    db.commit()
    db.expire(item)  # reload the category relationship changed via category_id
    return _item_out(db, _load_item(db, item_id))


@router.post("/items/{item_id}/archive", response_model=ItemOut)
def archive_item(item_id: int, db: Session = Depends(get_db)):
    item = _load_item(db, item_id)
    item.archived = True
    db.commit()
    return _item_out(db, item)


@router.post("/items/{item_id}/restore", response_model=ItemOut)
def restore_item(item_id: int, db: Session = Depends(get_db)):
    item = _load_item(db, item_id)
    item.archived = False
    db.commit()
    return _item_out(db, item)


@router.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    """Delete an Item that never had stock; otherwise it must be archived."""
    item = _load_item(db, item_id)
    if db.scalar(select(exists().where(StockEntry.item_id == item_id))):
        raise conflict("Item has stock history; archive it instead")
    db.delete(item)
    db.commit()
    return Response(status_code=204)


# Item image


@router.put("/items/{item_id}/image", response_model=ItemOut)
def put_item_image(item_id: int, data: bytes = Depends(image_body), db: Session = Depends(get_db)):
    """Set or replace the Item's picture from the raw request body (WebP, JPEG, or PNG)."""
    item = _load_item(db, item_id)
    content_type = sniff_image_type(data)
    if content_type is None:
        raise HTTPException(415, "Image must be a WebP, JPEG, or PNG file")
    digest = hashlib.sha256(data).hexdigest()
    if item.image is None:
        item.image = ItemImage(content_type=content_type, data=data, sha256=digest)
    else:
        item.image.content_type = content_type
        item.image.data = data
        item.image.sha256 = digest
        item.image.updated_at = utcnow()
    db.commit()
    return _item_out(db, _load_item(db, item_id))


@router.get("/items/{item_id}/image")
def get_item_image(
    item_id: int,
    v: str | None = None,
    if_none_match: str | None = Header(None),
    db: Session = Depends(get_db),
):
    """The Item's picture; requested at its current `image_url`, it is cached for good."""
    image = db.scalar(
        select(ItemImage).where(ItemImage.item_id == item_id).options(undefer(ItemImage.data))
    )
    if image is None:
        raise not_found("Item image")
    etag = f'"{image.sha256}"'
    current = bool(v) and image.sha256.startswith(v)
    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=31536000, immutable" if current else "no-cache",
    }
    if if_none_match == etag:
        return Response(status_code=304, headers=headers)
    return Response(image.data, media_type=image.content_type, headers=headers)


@router.delete("/items/{item_id}/image", response_model=ItemOut)
def delete_item_image(item_id: int, db: Session = Depends(get_db)):
    """Remove the Item's picture, if it has one."""
    item = _load_item(db, item_id)
    item.image = None
    db.commit()
    return _item_out(db, _load_item(db, item_id))


@router.post("/images/fetch")
def fetch_image(payload: RemoteImageIn):
    """Download a picture from a web address and return it unchanged.

    For an image dragged in from another site: the browser cannot read it there,
    so it fetches it through here, shrinks it, and uploads it as the Item's picture.
    """
    data, content_type = fetch_remote_image(payload.url)
    return Response(
        data,
        media_type=content_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
    )
