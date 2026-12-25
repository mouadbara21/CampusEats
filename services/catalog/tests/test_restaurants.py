import pytest

from app.db import SessionLocal
from app.models import MenuItem, Restaurant
from app.seed import seed_demo_data, seed_enabled


@pytest.fixture()
def pizza(client):
    """Restaurant 1 with one available and one unavailable item."""
    with SessionLocal() as db:
        restaurant = Restaurant(id=1, name="Campus Pizza")
        restaurant.menu_items = [
            MenuItem(id=10, name="Margherita", price_centimes=450, available=True),
            MenuItem(id=11, name="Calzone", price_centimes=900, available=False),
        ]
        db.add(restaurant)
        db.commit()


def test_list_restaurants_is_empty_at_first(client):
    response = client.get("/restaurants")
    assert response.status_code == 200
    assert response.json() == []


def test_list_restaurants(client, pizza):
    response = client.get("/restaurants")
    assert response.status_code == 200
    assert response.json() == [{"id": 1, "name": "Campus Pizza"}]


def test_menu_lists_items_with_integer_prices(client, pizza):
    response = client.get("/restaurants/1/menu")
    assert response.status_code == 200
    first = response.json()[0]
    assert first == {"id": 10, "name": "Margherita", "price_centimes": 450, "available": True}
    assert type(first["price_centimes"]) is int


def test_menu_includes_unavailable_items(client, pizza):
    items = client.get("/restaurants/1/menu").json()
    assert {"id": 11, "name": "Calzone", "price_centimes": 900, "available": False} in items


def test_menu_of_unknown_restaurant_is_404(client):
    response = client.get("/restaurants/999/menu")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESTAURANT_NOT_FOUND"


def test_menu_for_restaurant_without_items_is_empty(client):
    with SessionLocal() as db:
        db.add(Restaurant(id=2, name="Green Bowl"))
        db.commit()
    response = client.get("/restaurants/2/menu")
    assert response.status_code == 200
    assert response.json() == []


def test_price_column_is_an_integer():
    assert MenuItem.__table__.c.price_centimes.type.python_type is int


def test_demo_seed_adds_two_restaurants_with_three_items_once(client):
    with SessionLocal() as db:
        seed_demo_data(db)
        seed_demo_data(db)
        restaurants = db.query(Restaurant).all()
        assert len(restaurants) == 2
        for restaurant in restaurants:
            assert len(restaurant.menu_items) == 3
            assert [i.available for i in restaurant.menu_items].count(False) == 1


def test_demo_seed_does_nothing_when_catalog_is_not_empty(client, pizza):
    with SessionLocal() as db:
        seed_demo_data(db)
        assert [r.name for r in db.query(Restaurant).all()] == ["Campus Pizza"]


def test_tests_do_not_seed(client):
    assert client.get("/restaurants").json() == []


@pytest.mark.parametrize(
    ("value", "enabled"),
    [("true", True), ("TRUE", True), ("false", False), ("1", False), (None, False)],
)
def test_seed_only_when_seed_data_is_true(value, enabled):
    assert seed_enabled(value) is enabled


def test_huge_restaurant_id_returns_422_not_a_crash(client):
    # CE-10: 2**63 does not fit in a database integer and used to answer 500.
    response = client.get(f"/restaurants/{2**63}/menu")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
