"""HTTP routes for the order service.

Every route lives under /orders so the gateway can forward /api/orders/...
here. The gateway requires a token for these routes and sets X-User-Id;
this service trusts that header and never decodes JWTs.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import catalog
from app.db import get_db
from app.errors import ApiError
from app.models import Order, OrderItem

router = APIRouter(prefix="/orders", tags=["orders"])


def as_utc(value: datetime) -> datetime:
    """SQLite drops the time zone; every stored time is UTC, so say so in the response."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# Serialized in ISO 8601 with the UTC offset, e.g. 2026-12-25T11:00:00Z.
UtcDatetime = Annotated[datetime, AfterValidator(as_utc)]

# Order quantities are integers from 1 to 20 (CLAUDE.md); anything else is a 422.
Quantity = Annotated[int, Field(ge=1, le=20, strict=True)]

MAX_ORDER_LINES = 50

# Ids are Postgres INTEGER columns; a bigger id would crash the query instead of a 404/422.
MAX_ID = 2**31 - 1
Id = Annotated[int, Field(strict=True, ge=1, le=MAX_ID)]


class OrderItemIn(BaseModel):
    # No price field: prices come from the catalog. Any extra field is a 422.
    model_config = ConfigDict(extra="forbid")

    menu_item_id: Id
    quantity: Quantity


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restaurant_id: Id
    # One line per menu item, so 50 lines is more than any campus menu needs.
    items: list[OrderItemIn] = Field(min_length=1, max_length=MAX_ORDER_LINES)

    @model_validator(mode="after")
    def one_line_per_menu_item(self) -> "OrderIn":
        # Otherwise repeating an item on several lines would get past the 1 to 20 limit.
        ids = [item.menu_item_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("each menu_item_id may appear only once; set its quantity instead")
        return self


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    menu_item_id: int
    quantity: int
    unit_price_centimes: int


class OrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    status: str
    total_centimes: int
    created_at: UtcDatetime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    restaurant_id: int
    status: str
    items: list[OrderItemOut]
    total_centimes: int
    created_at: UtcDatetime


def current_user_id(x_user_id: int | None = Header(default=None)) -> int:
    """The caller, as set by the gateway from the token."""
    if x_user_id is None:
        raise ApiError(401, "UNAUTHORIZED", "Missing X-User-Id header.")
    return x_user_id


@router.post(
    "",
    status_code=201,
    response_model=OrderOut,
    summary="Create an order",
    description=(
        "Creates a PENDING order for the caller from one restaurant. Unit prices come from "
        "the catalog service, never from the request; a price field in the body is a 422 "
        "VALIDATION_ERROR, as are an empty items list and a quantity outside 1 to 20. "
        "Returns 404 RESTAURANT_NOT_FOUND, 422 MENU_ITEM_NOT_FOUND, 422 MENU_ITEM_UNAVAILABLE, "
        "or 503 CATALOG_UNAVAILABLE when the catalog cannot be reached."
    ),
)
def create_order(
    body: OrderIn,
    user_id: int = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> Order:
    menu = catalog.fetch_menu(body.restaurant_id)

    lines: list[OrderItem] = []
    for item in body.items:
        menu_item = menu.get(item.menu_item_id)
        if menu_item is None:
            raise ApiError(
                422,
                "MENU_ITEM_NOT_FOUND",
                f"Item {item.menu_item_id} is not on restaurant {body.restaurant_id}'s menu.",
            )
        if not menu_item.available:
            raise ApiError(
                422, "MENU_ITEM_UNAVAILABLE", f"Item {item.menu_item_id} is not available."
            )
        lines.append(
            OrderItem(
                menu_item_id=item.menu_item_id,
                quantity=item.quantity,
                unit_price_centimes=menu_item.price_centimes,
            )
        )

    order = Order(
        user_id=user_id,
        restaurant_id=body.restaurant_id,
        status="PENDING",
        total_centimes=sum(line.unit_price_centimes * line.quantity for line in lines),
        items=lines,
    )
    db.add(order)
    db.commit()
    return order


@router.get(
    "",
    response_model=list[OrderSummaryOut],
    summary="My orders",
    description=(
        "Returns the caller's own orders, newest first, with their status and total in "
        "centimes. Returns [] when the caller has no orders. Other users' orders never appear."
    ),
)
def list_my_orders(
    user_id: int = Depends(current_user_id), db: Session = Depends(get_db)
) -> list[Order]:
    query = (
        select(Order)
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    return list(db.scalars(query))


@router.get(
    "/{order_id}",
    response_model=OrderOut,
    summary="One of my orders",
    description=(
        "Returns one of the caller's orders with its items. Returns 404 ORDER_NOT_FOUND for "
        "an unknown order and for another user's order, so it never reveals that it exists."
    ),
)
def get_my_order(
    order_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    user_id: int = Depends(current_user_id),
    db: Session = Depends(get_db),
) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user_id:
        raise ApiError(404, "ORDER_NOT_FOUND", f"Order {order_id} not found.")
    return order
