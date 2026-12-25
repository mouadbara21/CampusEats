"""Demo data for local Docker runs. Only used when SEED_DATA=true."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MenuItem, Restaurant

# Two restaurants with three menu items each; one item of each is unavailable.
DEMO_RESTAURANTS = {
    "Campus Pizza": [
        ("Margherita", 650, True),
        ("Quattro formaggi", 850, True),
        ("Calzone", 900, False),
    ],
    "Green Bowl": [
        ("Falafel bowl", 750, True),
        ("Lentil soup", 450, True),
        ("Halloumi wrap", 690, False),
    ],
}


def seed_enabled(value: str | None) -> bool:
    return (value or "").strip().lower() == "true"


def seed_demo_data(db: Session) -> None:
    """Adds the demo restaurants once, if the catalog is empty."""
    if db.scalar(select(Restaurant.id).limit(1)) is not None:
        return
    for name, items in DEMO_RESTAURANTS.items():
        restaurant = Restaurant(name=name)
        restaurant.menu_items = [
            MenuItem(name=item, price_centimes=price, available=available)
            for item, price, available in items
        ]
        db.add(restaurant)
    db.commit()
