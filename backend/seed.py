"""Development seed data for the Milestone 1 acceptance test.

Run after migrations (``make migrate``). Seeds once: does nothing if any Room exists.
"""

from decimal import Decimal

from sqlalchemy import select

from backend.app.db import SessionLocal
from backend.app.models import (
    Alias,
    Box,
    Category,
    Compartment,
    Item,
    Rack,
    Room,
    Shelf,
    Specification,
    StockAdjustment,
    StockEntry,
    StockUnit,
)


def place(db, item: Item, box: Box, quantity: str, compartment: Compartment | None = None):
    entry = StockEntry(item=item, box=box, compartment=compartment, quantity=Decimal(quantity))
    db.add(entry)
    db.flush()
    db.add(
        StockAdjustment(
            stock_entry_id=entry.id,
            amount=entry.quantity,
            resulting_quantity=entry.quantity,
            note="Seed stock",
        )
    )


def resistor(name: str, package: str, mpn: str, category: Category, unit: StockUnit) -> Item:
    return Item(
        name=name,
        manufacturer_part_number=mpn,
        category=category,
        stock_unit=unit,
        archived=False,
        specifications=[
            Specification(name="Value", value="10 kΩ"),
            Specification(name="Tolerance", value="1%"),
            Specification(name="Package", value=package),
            Specification(name="Power", value="0.125 W" if package == "0805" else "0.1 W"),
        ],
    )


def seed() -> None:
    with SessionLocal() as db:
        if db.scalar(select(Room.id).limit(1)):
            print("Seed skipped: the database already has locations.")
            return

        pieces = StockUnit(code="pcs", name="Pieces", continuous=False)
        metres = StockUnit(code="m", name="Metres", continuous=True)
        passives = Category(name="Passives")
        resistors = Category(name="Resistors", parent=passives)
        tools = Category(name="Tools")
        wire = Category(name="Wire")

        room = Room(name="Main lab")
        rack = Rack(room=room, name="R1")
        shelf = Shelf(rack=rack, name="S1")
        smd = Box(code="B001", description="SMD resistors", shelf=shelf, mixed=True)
        reserve = Box(code="B002", description="0805 resistor reserve", shelf=shelf)
        bench = Box(code="B003", description="Bench tools and wire", shelf=shelf, mixed=True)
        c1 = Compartment(box=smd, name="C1")
        c4 = Compartment(box=smd, name="C4")
        db.add_all([pieces, metres, resistors, tools, wire, room, smd, reserve, bench, c1, c4])

        r0805 = resistor("10 kΩ resistor 0805", "0805", "RC0805FR-0710KL", resistors, pieces)
        r0603 = resistor("10 kΩ resistor 0603", "0603", "RC0603FR-0710KL", resistors, pieces)
        r0805.aliases = [Alias(name="10k 0805")]
        r0603.aliases = [Alias(name="10k 0603")]
        multimeter = Item(
            name="Digital multimeter",
            category=tools,
            stock_unit=pieces,
            archived=False,
            aliases=[Alias(name="DMM"), Alias(name="meter")],
        )
        hookup = Item(
            name="Hookup wire, 22 AWG, red",
            category=wire,
            stock_unit=metres,
            archived=False,
            specifications=[
                Specification(name="Gauge", value="22 AWG"),
                Specification(name="Colour", value="Red"),
            ],
        )
        db.add_all([r0805, r0603, multimeter, hookup])
        db.flush()

        place(db, r0805, smd, "84", c4)
        place(db, r0805, reserve, "500")
        place(db, r0603, smd, "120", c1)
        place(db, multimeter, bench, "1")
        place(db, hookup, bench, "12.5")
        db.commit()
        print("Development seed complete.")


if __name__ == "__main__":
    seed()
