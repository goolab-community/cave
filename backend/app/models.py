from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, Quantity

MAX_CATEGORY_DEPTH = 3


def utcnow() -> datetime:
    return datetime.now(UTC)


class Category(Base):
    """A node in the Category tree, at most `MAX_CATEGORY_DEPTH` levels deep.

    Names are unique among siblings and along each branch; the API enforces
    both, case-insensitively.
    """

    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)

    parent: Mapped["Category | None"] = relationship(remote_side=[id])

    @property
    def path(self) -> list[str]:
        """Names from the top-level Category down to this one."""
        names = []
        node: Category | None = self
        while node is not None:
            names.append(node.name)
            node = node.parent
        return names[::-1]


class StockUnit(Base):
    """Unit an Item is counted in. Count units accept whole numbers only."""

    __tablename__ = "stock_units"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    continuous: Mapped[bool] = mapped_column(Boolean, default=False)


class Item(Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    manufacturer_part_number: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    datasheet_url: Mapped[str | None] = mapped_column(String(2048))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    stock_unit_id: Mapped[int] = mapped_column(ForeignKey("stock_units.id"))
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    category: Mapped[Category | None] = relationship()
    stock_unit: Mapped[StockUnit] = relationship()
    aliases: Mapped[list["Alias"]] = relationship(cascade="all, delete-orphan", order_by="Alias.id")
    specifications: Mapped[list["Specification"]] = relationship(
        cascade="all, delete-orphan", order_by="Specification.id"
    )
    marketplace_links: Mapped[list["MarketplaceLink"]] = relationship(
        cascade="all, delete-orphan", order_by="MarketplaceLink.id"
    )
    image: Mapped["ItemImage | None"] = relationship(cascade="all, delete-orphan")
    stock_entries: Mapped[list["StockEntry"]] = relationship(
        back_populates="item", order_by="StockEntry.id"
    )


class ItemImage(Base):
    """The one small picture of an Item, kept in the database so backups include it.

    The browser shrinks photos before upload. ``data`` is deferred so loading
    Items never reads the image bytes; ``sha256`` versions the image URL.
    """

    __tablename__ = "item_images"
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(40))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    sha256: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MarketplaceLink(Base):
    """A named shop page where an Item can be bought. Up to three per Item."""

    __tablename__ = "marketplace_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(2048))


class Alias(Base):
    __tablename__ = "aliases"
    __table_args__ = (UniqueConstraint("item_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))


class Specification(Base):
    __tablename__ = "specifications"
    __table_args__ = (UniqueConstraint("item_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    value: Mapped[str] = mapped_column(String(200))


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    racks: Mapped[list["Rack"]] = relationship(back_populates="room", order_by="Rack.name")


class Rack(Base):
    __tablename__ = "racks"
    __table_args__ = (UniqueConstraint("room_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    room: Mapped[Room] = relationship(back_populates="racks")
    shelves: Mapped[list["Shelf"]] = relationship(back_populates="rack", order_by="Shelf.name")


class Shelf(Base):
    __tablename__ = "shelves"
    __table_args__ = (UniqueConstraint("rack_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    rack_id: Mapped[int] = mapped_column(ForeignKey("racks.id"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    rack: Mapped[Rack] = relationship(back_populates="shelves")
    boxes: Mapped[list["Box"]] = relationship(back_populates="shelf", order_by="Box.code")


class Box(Base):
    """Physical container. ``code`` is the permanent Box ID and never changes.

    A Box is never deleted, because its ID is printed on a label and must not be
    reused. Removing it sets ``removed_at``: it leaves the active hierarchy but
    keeps its ID, Stock Entries, and adjustment history, and can be restored.
    """

    __tablename__ = "boxes"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    description: Mapped[str] = mapped_column(String(200), default="")
    shelf_id: Mapped[int] = mapped_column(ForeignKey("shelves.id"), index=True)
    mixed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    shelf: Mapped[Shelf] = relationship(back_populates="boxes")
    compartments: Mapped[list["Compartment"]] = relationship(
        back_populates="box", order_by="Compartment.name"
    )
    stock_entries: Mapped[list["StockEntry"]] = relationship(
        back_populates="box", order_by="StockEntry.id"
    )


class Compartment(Base):
    __tablename__ = "compartments"
    __table_args__ = (UniqueConstraint("box_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    box_id: Mapped[int] = mapped_column(ForeignKey("boxes.id"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    box: Mapped[Box] = relationship(back_populates="compartments")


class StockEntry(Base):
    """Quantity of one Item in one Box, optionally in one Compartment."""

    __tablename__ = "stock_entries"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_stock_entries_quantity_non_negative"),
        Index(
            "uq_stock_entries_item_box_loose",
            "item_id",
            "box_id",
            unique=True,
            sqlite_where=text("compartment_id IS NULL"),
            postgresql_where=text("compartment_id IS NULL"),
        ),
        Index(
            "uq_stock_entries_item_compartment",
            "item_id",
            "compartment_id",
            unique=True,
            sqlite_where=text("compartment_id IS NOT NULL"),
            postgresql_where=text("compartment_id IS NOT NULL"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    box_id: Mapped[int] = mapped_column(ForeignKey("boxes.id"), index=True)
    compartment_id: Mapped[int | None] = mapped_column(ForeignKey("compartments.id"))
    quantity: Mapped[Decimal] = mapped_column(Quantity, default=Decimal(0))

    item: Mapped[Item] = relationship(back_populates="stock_entries")
    box: Mapped[Box] = relationship(back_populates="stock_entries")
    compartment: Mapped[Compartment | None] = relationship()


class StockAdjustment(Base):
    __tablename__ = "stock_adjustments"
    id: Mapped[int] = mapped_column(primary_key=True)
    stock_entry_id: Mapped[int] = mapped_column(ForeignKey("stock_entries.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Quantity)
    resulting_quantity: Mapped[Decimal] = mapped_column(Quantity)
    note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AiRequest(Base):
    """One call to the AI model, kept to enforce the daily limit and monthly budget.

    Cost is in micro-dollars (millionths of a US dollar), computed from the
    token counts the API reported and the model's price.
    """

    __tablename__ = "ai_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    purpose: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80))
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    cost_microdollars: Mapped[int]
