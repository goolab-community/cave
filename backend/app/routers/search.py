from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Item, StockEntry
from ..schemas import SearchResult
from ..search import build_document, matches, parse_query
from ..services import entry_out, entry_query, item_out, item_query, item_totals

router = APIRouter()


@router.get("/search", response_model=list[SearchResult])
def search(
    q: str = Query("", max_length=200),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Active Items matching every query term, each with all of its placements.

    Results with available stock come first. Each Stock Entry is returned as its
    own location, including zero-quantity placements.
    """
    query = parse_query(q)
    if query.empty:
        return []

    items = db.scalars(
        item_query().where(Item.archived.is_(False)).order_by(func.lower(Item.name), Item.id)
    ).all()
    matched = [
        item
        for item in items
        if matches(
            query,
            build_document(
                name=item.name,
                aliases=(a.name for a in item.aliases),
                category_path=item.category.path if item.category else (),
                manufacturer_part_number=item.manufacturer_part_number,
                specifications=((s.name, s.value) for s in item.specifications),
            ),
        )
    ]
    ids = [item.id for item in matched]
    totals = item_totals(db, ids)
    entries: dict[int, list] = {item_id: [] for item_id in ids}
    if ids:
        for entry in db.scalars(
            entry_query()
            .where(StockEntry.item_id.in_(ids))
            .order_by(StockEntry.quantity.desc(), StockEntry.id)
        ):
            entries[entry.item_id].append(entry_out(entry))

    results = [
        SearchResult(
            item=item_out(item, totals.get(item.id)),
            available=any(e.quantity > 0 for e in entries[item.id]),
            locations=entries[item.id],
        )
        for item in matched
    ]
    results.sort(key=lambda r: not r.available)
    return results[:limit]
