import os

# Set before the app is imported: tests use SQLite in memory and a fixed secret.
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-secret-at-least-32-bytes-long!!"
os.environ["CATALOG_URL"] = "http://catalog:8002"

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import catalog  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

# What the fake catalog serves: restaurant 1 has items 10 (available) and 11 (not).
MENUS = {
    1: [
        {"id": 10, "name": "Margherita", "price_centimes": 450, "available": True},
        {"id": 11, "name": "Calzone", "price_centimes": 900, "available": False},
        {"id": 12, "name": "Tiramisu", "price_centimes": 375, "available": True},
    ],
}


@pytest.fixture()
def catalog_calls():
    """Every request the order service sends to the catalog, answered by a fake catalog."""
    recorded: list[httpx.Request] = []

    def fake_catalog(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        restaurant_id = int(request.url.path.split("/")[2])
        if restaurant_id not in MENUS:
            error = {"code": "RESTAURANT_NOT_FOUND", "message": "Unknown restaurant."}
            return httpx.Response(404, json={"error": error})
        return httpx.Response(200, json=MENUS[restaurant_id])

    catalog.transport = httpx.MockTransport(fake_catalog)
    yield recorded
    catalog.transport = None


@pytest.fixture()
def client(catalog_calls):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def catalog_down(exc: Exception | None = None, status: int | None = None):
    """Makes the fake catalog fail with an exception or an error status."""

    def handler(request: httpx.Request) -> httpx.Response:
        if exc is not None:
            raise exc
        return httpx.Response(status or 500)

    catalog.transport = httpx.MockTransport(handler)
