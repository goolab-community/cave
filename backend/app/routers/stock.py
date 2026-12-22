from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Item, StockAdjustment, StockEntry
from ..schemas import AdjustmentIn, AdjustmentOut, StockEntryIn, StockEntryOut
from ..services import (
    adjust_stock,
    entry_out,
    entry_query,
    invalid,
    not_found,
    place_item,
    require_active_box,
)

router = APIRouter()


def _load_entry(db: Session, entry_id: int) -> StockEntry:
    # A placement in a removed Box stays readable; changes are checked separately.
    entry = db.scalar(entry_query(include_removed_boxes=True).where(StockEntry.id == entry_id))
    if not entry:
        raise not_found("Stock entry")
    return entry


@router.post("/stock-entries", response_model=StockEntryOut, status_code=201)
def create_stock_entry(payload: StockEntryIn, db: Session = Depends(get_db)):
    """Place an Item in a Box (optionally a Compartment) with an initial quantity."""
    item = db.get(Item, payload.item_id)
    if not item:
        raise invalid("Item does not exist")
    entry = place_item(
        db, item, payload.box_id, payload.compartment_id, payload.quantity, payload.note
    )
    db.commit()
    return entry_out(_load_entry(db, entry.id))


@router.get("/stock-entries/{entry_id}", response_model=StockEntryOut)
def get_stock_entry(entry_id: int, db: Session = Depends(get_db)):
    return entry_out(_load_entry(db, entry_id))


@router.post("/stock-entries/{entry_id}/adjustments", response_model=StockEntryOut)
def create_adjustment(entry_id: int, payload: AdjustmentIn, db: Session = Depends(get_db)):
    """Receive (positive amount) or use (negative amount) stock in one placement."""
    entry = _load_entry(db, entry_id)
    require_active_box(entry.box)
    adjust_stock(db, entry, payload.amount, payload.note)
    return entry_out(_load_entry(db, entry_id))


@router.get("/stock-entries/{entry_id}/adjustments", response_model=list[AdjustmentOut])
def list_adjustments(entry_id: int, db: Session = Depends(get_db)):
    _load_entry(db, entry_id)
    return db.scalars(
        select(StockAdjustment)
        .where(StockAdjustment.stock_entry_id == entry_id)
        .order_by(StockAdjustment.created_at.desc(), StockAdjustment.id.desc())
    ).all()
