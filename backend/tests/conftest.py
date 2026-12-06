import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app import models  # noqa: F401
from backend.app.db import Base, get_db, make_engine
from backend.app.main import app


@pytest.fixture
def session_factory(tmp_path):
    # A file database (not :memory:) so concurrent connections behave like production.
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def client(session_factory):
    def override_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


class Lab:
    """Builds catalogue and location records through the public API."""

    def __init__(self, client: TestClient):
        self.client = client

    def post(self, path: str, payload: dict, status: int = 201) -> dict:
        response = self.client.post(f"/api/v1{path}", json=payload)
        assert response.status_code == status, response.text
        return response.json()

    def unit(self, code="pcs", name="Pieces", continuous=False):
        return self.post("/stock-units", {"code": code, "name": name, "continuous": continuous})

    def shelf(self, room="Main lab", rack="R1", shelf="S1"):
        room_ = self.post("/rooms", {"name": room})
        rack_ = self.post("/racks", {"room_id": room_["id"], "name": rack})
        return self.post("/shelves", {"rack_id": rack_["id"], "name": shelf})

    def box(self, shelf_id: int, **extra):
        return self.post("/boxes", {"shelf_id": shelf_id, **extra})

    def item(self, name: str, unit_id: int, status: int = 201, **extra):
        return self.post("/items", {"name": name, "stock_unit_id": unit_id, **extra}, status)

    def place(self, item_id: int, box_id: int, quantity, **extra):
        return self.post(
            "/stock-entries",
            {"item_id": item_id, "box_id": box_id, "quantity": str(quantity), **extra},
        )

    def adjust(self, entry_id: int, amount, status: int = 200):
        return self.post(
            f"/stock-entries/{entry_id}/adjustments", {"amount": str(amount)}, status=status
        )

    def search(self, q: str) -> list[dict]:
        response = self.client.get("/api/v1/search", params={"q": q})
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def lab(client):
    return Lab(client)
