from datetime import UTC, datetime, timedelta

import httpx
import pytest
from conftest import catalog_down

from app.db import SessionLocal
from app.models import Order

ALICE = {"X-User-Id": "42"}
ORDER = {"restaurant_id": 1, "items": [{"menu_item_id": 10, "quantity": 2}]}


def post_order(client, body=ORDER, headers=ALICE):
    return client.post("/orders", json=body, headers=headers)


def assert_error(response, status: int, code: str):
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def order_count() -> int:
    with SessionLocal() as db:
        return db.query(Order).count()


def test_create_order_uses_catalog_prices(client, catalog_calls):
    response = post_order(client)
    assert response.status_code == 201
    body = response.json()
    assert body["user_id"] == 42
    assert body["restaurant_id"] == 1
    assert body["status"] == "PENDING"
    assert body["items"] == [{"menu_item_id": 10, "quantity": 2, "unit_price_centimes": 450}]
    assert body["total_centimes"] == 900
    assert isinstance(body["id"], int)
    assert str(catalog_calls[0].url) == "http://catalog:8002/restaurants/1/menu"


def test_total_is_the_integer_sum_of_every_line(client):
    body = {
        "restaurant_id": 1,
        "items": [{"menu_item_id": 10, "quantity": 3}, {"menu_item_id": 12, "quantity": 2}],
    }
    total = post_order(client, body).json()["total_centimes"]
    assert total == 450 * 3 + 375 * 2
    assert type(total) is int


def test_order_is_saved(client):
    order_id = post_order(client).json()["id"]
    with SessionLocal() as db:
        order = db.get(Order, order_id)
        assert order.user_id == 42
        assert [i.unit_price_centimes for i in order.items] == [450]


def test_price_from_the_client_is_rejected(client):
    body = {"restaurant_id": 1, "items": [{"menu_item_id": 10, "quantity": 2, "price_centimes": 1}]}
    assert_error(post_order(client, body), 422, "VALIDATION_ERROR")
    assert order_count() == 0


def test_unknown_menu_item_is_422(client):
    body = {"restaurant_id": 1, "items": [{"menu_item_id": 99, "quantity": 1}]}
    assert_error(post_order(client, body), 422, "MENU_ITEM_NOT_FOUND")


def test_unavailable_menu_item_is_422(client):
    body = {"restaurant_id": 1, "items": [{"menu_item_id": 11, "quantity": 1}]}
    assert_error(post_order(client, body), 422, "MENU_ITEM_UNAVAILABLE")
    assert order_count() == 0


def test_empty_order_is_422(client, catalog_calls):
    assert_error(post_order(client, {"restaurant_id": 1, "items": []}), 422, "VALIDATION_ERROR")
    assert catalog_calls == []


@pytest.mark.parametrize("quantity", [0, 21, -1, 1.5, "2"])
def test_quantity_outside_1_to_20_is_422(client, quantity):
    body = {"restaurant_id": 1, "items": [{"menu_item_id": 10, "quantity": quantity}]}
    assert_error(post_order(client, body), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("quantity", [1, 20])
def test_quantity_limits_are_accepted(client, quantity):
    body = {"restaurant_id": 1, "items": [{"menu_item_id": 10, "quantity": quantity}]}
    assert post_order(client, body).status_code == 201


def test_unknown_restaurant_is_404(client):
    body = {"restaurant_id": 999, "items": [{"menu_item_id": 10, "quantity": 1}]}
    assert_error(post_order(client, body), 404, "RESTAURANT_NOT_FOUND")


def test_missing_user_id_is_401(client):
    assert_error(post_order(client, headers={}), 401, "UNAUTHORIZED")


@pytest.mark.parametrize(
    "failure",
    [
        {"exc": httpx.ConnectError("down")},
        {"exc": httpx.ReadTimeout("slow")},
        {"status": 500},
        {"status": 502},
    ],
)
def test_catalog_down_is_503_and_saves_nothing(client, failure):
    catalog_down(**failure)
    assert_error(post_order(client), 503, "CATALOG_UNAVAILABLE")
    assert order_count() == 0


def test_created_at_is_stored_and_returned_in_utc_iso_8601(client):
    before = datetime.now(UTC)
    created_at = post_order(client).json()["created_at"]
    parsed = datetime.fromisoformat(created_at)
    assert parsed.utcoffset() == timedelta(0)
    assert before - timedelta(seconds=5) <= parsed <= datetime.now(UTC) + timedelta(seconds=5)


def test_same_item_on_several_lines_returns_422(client):
    # CE-8: 3 lines of 20 would be 60 of the same item, past the 1 to 20 limit.
    lines = [{"menu_item_id": 10, "quantity": 20}] * 3
    response = post_order(client, {"restaurant_id": 1, "items": lines})
    assert_error(response, 422, "VALIDATION_ERROR")
    assert order_count() == 0


def test_different_items_on_several_lines_are_accepted(client):
    lines = [{"menu_item_id": 10, "quantity": 20}, {"menu_item_id": 12, "quantity": 1}]
    response = post_order(client, {"restaurant_id": 1, "items": lines})
    assert response.status_code == 201
    assert response.json()["total_centimes"] == 20 * 450 + 375


def test_more_than_50_lines_returns_422(client):
    # CE-9: thousands of lines in one request would slow the service down.
    lines = [{"menu_item_id": 1000 + n, "quantity": 1} for n in range(51)]
    response = post_order(client, {"restaurant_id": 1, "items": lines})
    assert_error(response, 422, "VALIDATION_ERROR")
    assert order_count() == 0


def test_huge_or_negative_ids_in_the_body_return_422(client):
    # CE-10: ids must fit in a database integer and be positive.
    for body in (
        {"restaurant_id": 2**63, "items": [{"menu_item_id": 10, "quantity": 1}]},
        {"restaurant_id": 1, "items": [{"menu_item_id": -1, "quantity": 1}]},
    ):
        assert_error(post_order(client, body), 422, "VALIDATION_ERROR")
