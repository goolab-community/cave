from fastapi import APIRouter, Depends, Response
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import Box, Compartment, Rack, Room, Shelf, StockEntry, utcnow
from ..schemas import (
    BoxDetail,
    BoxIn,
    BoxOut,
    BoxUpdate,
    CompartmentIn,
    CompartmentOut,
    RackIn,
    RackOut,
    RackUpdate,
    RoomIn,
    RoomOut,
    RoomTree,
    ShelfIn,
    ShelfOut,
    ShelfUpdate,
)
from ..services import (
    conflict,
    entry_out,
    entry_query,
    invalid,
    load_box,
    location_path,
    next_box_code,
    normalize_box_code,
    not_found,
    require_active_box,
)

router = APIRouter()


def _commit_unique(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise conflict(detail) from error


# Rooms, Racks, Shelves


@router.get("/rooms", response_model=list[RoomOut])
def list_rooms(db: Session = Depends(get_db)):
    return db.scalars(select(Room).order_by(Room.name)).all()


@router.get("/locations", response_model=list[RoomTree])
def location_tree(db: Session = Depends(get_db)):
    """The full Room → Rack → Shelf → Box hierarchy, for pickers and administration."""
    rooms = db.scalars(
        select(Room)
        .order_by(Room.name)
        .options(
            selectinload(Room.racks)
            .selectinload(Rack.shelves)
            .selectinload(Shelf.boxes)
            .selectinload(Box.compartments)
        )
    ).all()
    return [
        RoomTree(
            id=room.id,
            name=room.name,
            racks=[
                {
                    "id": rack.id,
                    "room_id": rack.room_id,
                    "name": rack.name,
                    "shelves": [
                        {
                            "id": shelf.id,
                            "rack_id": shelf.rack_id,
                            "name": shelf.name,
                            "boxes": [
                                _box_out(box) for box in shelf.boxes if box.removed_at is None
                            ],
                        }
                        for shelf in rack.shelves
                    ],
                }
                for rack in room.racks
            ],
        )
        for room in rooms
    ]


@router.post("/rooms", response_model=RoomOut, status_code=201)
def create_room(payload: RoomIn, db: Session = Depends(get_db)):
    room = Room(name=payload.name)
    db.add(room)
    _commit_unique(db, "Room already exists")
    return room


@router.patch("/rooms/{room_id}", response_model=RoomOut)
def update_room(room_id: int, payload: RoomIn, db: Session = Depends(get_db)):
    room = db.get(Room, room_id)
    if not room:
        raise not_found("Room")
    room.name = payload.name
    _commit_unique(db, "Room already exists")
    return room


@router.post("/racks", response_model=RackOut, status_code=201)
def create_rack(payload: RackIn, db: Session = Depends(get_db)):
    if not db.get(Room, payload.room_id):
        raise invalid("Room does not exist")
    rack = Rack(room_id=payload.room_id, name=payload.name)
    db.add(rack)
    _commit_unique(db, "Rack already exists in this Room")
    return rack


@router.patch("/racks/{rack_id}", response_model=RackOut)
def update_rack(rack_id: int, payload: RackUpdate, db: Session = Depends(get_db)):
    rack = db.get(Rack, rack_id)
    if not rack:
        raise not_found("Rack")
    rack.name = payload.name
    _commit_unique(db, "Rack already exists in this Room")
    return rack


@router.post("/shelves", response_model=ShelfOut, status_code=201)
def create_shelf(payload: ShelfIn, db: Session = Depends(get_db)):
    if not db.get(Rack, payload.rack_id):
        raise invalid("Rack does not exist")
    shelf = Shelf(rack_id=payload.rack_id, name=payload.name)
    db.add(shelf)
    _commit_unique(db, "Shelf already exists on this Rack")
    return shelf


@router.patch("/shelves/{shelf_id}", response_model=ShelfOut)
def update_shelf(shelf_id: int, payload: ShelfUpdate, db: Session = Depends(get_db)):
    shelf = db.get(Shelf, shelf_id)
    if not shelf:
        raise not_found("Shelf")
    shelf.name = payload.name
    _commit_unique(db, "Shelf already exists on this Rack")
    return shelf


# Boxes


def _box_out(box: Box) -> BoxOut:
    return BoxOut(
        id=box.id,
        code=box.code,
        description=box.description,
        mixed=box.mixed,
        removed_at=box.removed_at,
        location=location_path(box),
        compartments=[CompartmentOut.model_validate(c) for c in box.compartments],
    )


@router.post("/boxes", response_model=BoxOut, status_code=201)
def create_box(payload: BoxIn, db: Session = Depends(get_db)):
    if not db.get(Shelf, payload.shelf_id):
        raise invalid("Shelf does not exist")
    if payload.code:
        code = normalize_box_code(payload.code)
        if db.scalar(select(Box.id).where(func.upper(Box.code) == code)):
            raise conflict(f"Box ID {code} is already in use")
    else:
        code = next_box_code(db)
    box = Box(
        code=code,
        description=payload.description,
        shelf_id=payload.shelf_id,
        mixed=payload.mixed,
    )
    db.add(box)
    _commit_unique(db, f"Box ID {code} is already in use")
    return _box_out(load_box(db, code))


@router.get("/boxes/next-code")
def preview_next_box_code(db: Session = Depends(get_db)):
    return {"code": next_box_code(db)}


@router.get("/boxes/{code}", response_model=BoxDetail)
def get_box(code: str, db: Session = Depends(get_db)):
    box = load_box(db, code)
    contents = db.scalars(
        entry_query(include_removed_boxes=True)
        .where(StockEntry.box_id == box.id)
        .order_by(StockEntry.id)
    ).all()
    return BoxDetail(**_box_out(box).model_dump(), contents=[entry_out(e) for e in contents])


@router.patch("/boxes/{code}", response_model=BoxOut)
def update_box(code: str, payload: BoxUpdate, db: Session = Depends(get_db)):
    box = load_box(db, code)
    require_active_box(box)
    if payload.shelf_id is not None:
        if not db.get(Shelf, payload.shelf_id):
            raise invalid("Shelf does not exist")
        box.shelf_id = payload.shelf_id
    if payload.description is not None:
        box.description = payload.description
    if payload.mixed is not None:
        box.mixed = payload.mixed
    db.commit()
    db.expire(box)
    return _box_out(load_box(db, box.code))


@router.post("/boxes/{code}/compartments", response_model=CompartmentOut, status_code=201)
def create_compartment(code: str, payload: CompartmentIn, db: Session = Depends(get_db)):
    box = load_box(db, code)
    require_active_box(box)
    compartment = Compartment(box_id=box.id, name=payload.name.upper())
    db.add(compartment)
    _commit_unique(db, "Compartment already exists in this Box")
    return compartment


def _load_compartment(db: Session, code: str, compartment_id: int) -> Compartment:
    box = load_box(db, code)
    require_active_box(box)
    compartment = db.get(Compartment, compartment_id)
    if not compartment or compartment.box_id != box.id:
        raise not_found("Compartment")
    return compartment


@router.patch("/boxes/{code}/compartments/{compartment_id}", response_model=CompartmentOut)
def rename_compartment(
    code: str, compartment_id: int, payload: CompartmentIn, db: Session = Depends(get_db)
):
    """Rename a Compartment; its Stock Entries follow because they reference it by id."""
    compartment = _load_compartment(db, code, compartment_id)
    compartment.name = payload.name.upper()
    _commit_unique(db, "Compartment already exists in this Box")
    return compartment


@router.delete("/boxes/{code}/compartments/{compartment_id}", status_code=204)
def delete_compartment(code: str, compartment_id: int, db: Session = Depends(get_db)):
    """Delete a Compartment that has never held stock.

    A Stock Entry keeps its adjustment history, so a Compartment that has one,
    even with zero quantity, cannot be removed.
    """
    compartment = _load_compartment(db, code, compartment_id)
    if db.scalar(select(exists().where(StockEntry.compartment_id == compartment.id))):
        raise conflict(f"Compartment {compartment.name} has Stock Entries; it cannot be removed")
    db.delete(compartment)
    db.commit()
    return Response(status_code=204)


@router.post("/boxes/{code}/remove", response_model=BoxOut)
def remove_box(code: str, db: Session = Depends(get_db)):
    """Retire an empty Box. Its ID stays reserved and its history is kept."""
    box = load_box(db, code)
    require_active_box(box)
    if db.scalar(select(exists().where(StockEntry.box_id == box.id, StockEntry.quantity > 0))):
        raise conflict(f"Box {box.code} still holds stock; use or move it first")
    box.removed_at = utcnow()
    db.commit()
    db.expire(box)
    return _box_out(load_box(db, box.code))


@router.post("/boxes/{code}/restore", response_model=BoxOut)
def restore_box(code: str, db: Session = Depends(get_db)):
    box = load_box(db, code)
    box.removed_at = None
    db.commit()
    db.expire(box)
    return _box_out(load_box(db, box.code))
