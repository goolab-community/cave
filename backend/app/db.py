import os
from collections.abc import Iterator
from decimal import Decimal

from sqlalchemy import BigInteger, Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/cave.db")

QUANTITY_DECIMAL_PLACES = 6
_QUANTITY_SCALE = Decimal(10) ** QUANTITY_DECIMAL_PLACES


class Quantity(TypeDecorator):
    """Exact decimal quantity stored as an integer count of micro-units.

    SQLite has no exact decimal type, so storing integers keeps sums and the
    atomic conditional update used for stock adjustments exact.
    """

    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return int(Decimal(value) * _QUANTITY_SCALE)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return canonical_decimal(Decimal(value) / _QUANTITY_SCALE)


def canonical_decimal(value: Decimal) -> Decimal:
    """Drop trailing zeros without switching to exponent notation."""
    if value == value.to_integral_value():
        return value.quantize(Decimal(1))
    return value.normalize()


class Base(DeclarativeBase):
    pass


def configure_sqlite(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def make_engine(url: str = DATABASE_URL, **kwargs) -> Engine:
    if url.startswith("sqlite:///"):
        directory = os.path.dirname(url.removeprefix("sqlite:///"))
        if directory:
            os.makedirs(directory, exist_ok=True)
    if url.startswith("sqlite"):
        kwargs.setdefault("connect_args", {"check_same_thread": False})
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        configure_sqlite(engine)
    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
