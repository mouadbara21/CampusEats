"""HTTP routes for the catalog service.

Every route lives under /restaurants so the gateway can forward
/api/restaurants/... here. Browsing is public: the gateway lets every
GET /api/restaurants/... through without a token.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import MenuItem, Restaurant

router = APIRouter(prefix="/restaurants", tags=["restaurants"])

# Ids are Postgres INTEGER columns; a bigger id would crash the query instead of a 422.
MAX_ID = 2**31 - 1


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class MenuItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price_centimes: int
    available: bool


@router.get(
    "",
    response_model=list[RestaurantOut],
    summary="List restaurants",
    description="Returns every restaurant on campus, ordered by id, or [] when there are none.",
)
def list_restaurants(db: Session = Depends(get_db)) -> list[Restaurant]:
    return list(db.scalars(select(Restaurant).order_by(Restaurant.id)))


@router.get(
    "/{restaurant_id}/menu",
    response_model=list[MenuItemOut],
    summary="Restaurant menu",
    description=(
        "Returns the menu items of a restaurant, with price_centimes as an integer. "
        "Unavailable items are included with available=false. "
        "Returns 404 RESTAURANT_NOT_FOUND for an unknown restaurant."
    ),
)
def get_menu(
    restaurant_id: Annotated[int, Path(ge=1, le=MAX_ID)], db: Session = Depends(get_db)
) -> list[MenuItem]:
    if db.get(Restaurant, restaurant_id) is None:
        raise ApiError(404, "RESTAURANT_NOT_FOUND", f"Restaurant {restaurant_id} does not exist.")
    query = select(MenuItem).where(MenuItem.restaurant_id == restaurant_id).order_by(MenuItem.id)
    return list(db.scalars(query))
