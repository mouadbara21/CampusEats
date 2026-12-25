from datetime import UTC, datetime, timedelta

import pytest

from app.db import SessionLocal
from app.models import Order, OrderItem

ALICE = {"X-User-Id": "42"}
BOB = {"X-User-Id": "43"}


@pytest.fixture()
def orders(client):
    """Order 7 (older) and 9 (newer) belong to user 42; order 8 belongs to user 43."""
    now = datetime.now(UTC)
    with SessionLocal() as db:
        db.add_all(
            [
                Order(
                    id=7,
                    user_id=42,
                    restaurant_id=1,
                    status="PENDING",
                    total_centimes=900,
                    created_at=now - timedelta(hours=2),
                    items=[OrderItem(menu_item_id=10, quantity=2, unit_price_centimes=450)],
                ),
                Order(
                    id=8,
                    user_id=43,
                    restaurant_id=1,
                    status="PENDING",
                    total_centimes=450,
                    created_at=now - timedelta(hours=1),
                    items=[OrderItem(menu_item_id=10, quantity=1, unit_price_centimes=450)],
                ),
                Order(
                    id=9,
                    user_id=42,
                    restaurant_id=1,
                    status="READY",
                    total_centimes=375,
                    created_at=now,
                    items=[OrderItem(menu_item_id=12, quantity=1, unit_price_centimes=375)],
                ),
            ]
        )
        db.commit()


def test_my_orders_lists_only_my_orders_newest_first(client, orders):
    response = client.get("/orders", headers=ALICE)
    assert response.status_code == 200
    body = response.json()
    assert [o["id"] for o in body] == [9, 7]
    assert set(body[0]) == {"id", "restaurant_id", "status", "total_centimes", "created_at"}
    assert body[0]["status"] == "READY"
    assert body[1]["total_centimes"] == 900


def test_each_user_sees_only_their_own_orders(client, orders):
    assert [o["id"] for o in client.get("/orders", headers=ALICE).json()] == [9, 7]
    assert [o["id"] for o in client.get("/orders", headers=BOB).json()] == [8]


def test_no_orders_is_an_empty_list(client):
    response = client.get("/orders", headers=ALICE)
    assert response.status_code == 200
    assert response.json() == []


def test_get_my_order_with_items(client, orders):
    response = client.get("/orders/7", headers=ALICE)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 7
    assert body["user_id"] == 42
    assert body["items"] == [{"menu_item_id": 10, "quantity": 2, "unit_price_centimes": 450}]


def test_someone_elses_order_is_404(client, orders):
    response = client.get("/orders/8", headers=ALICE)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_unknown_order_is_404(client):
    response = client.get("/orders/999", headers=ALICE)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_history_needs_the_user_id(client):
    response = client.get("/orders")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_created_order_shows_in_history(client):
    order = {"restaurant_id": 1, "items": [{"menu_item_id": 10, "quantity": 1}]}
    created = client.post("/orders", json=order, headers=ALICE).json()
    history = client.get("/orders", headers=ALICE).json()
    assert [o["id"] for o in history] == [created["id"]]
    assert client.get(f"/orders/{created['id']}", headers=BOB).status_code == 404


def test_history_dates_are_utc_iso_8601(client, orders):
    for order in client.get("/orders", headers=ALICE).json():
        assert datetime.fromisoformat(order["created_at"]).utcoffset() == timedelta(0)


def test_huge_order_id_returns_422_not_a_crash(client):
    # CE-10: 2**63 does not fit in a database integer and used to answer 500.
    response = client.get(f"/orders/{2**63}", headers={"X-User-Id": "42"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
