"""Client for the catalog service. Prices always come from here, never from the client.

The catalog is called directly at CATALOG_URL, never through the gateway, and
its database is never read.
"""

import os

import httpx
from pydantic import BaseModel

from app.errors import ApiError

TIMEOUT_SECONDS = 5

# Tests swap in an httpx.MockTransport.
transport: httpx.BaseTransport | None = None


class MenuItem(BaseModel):
    id: int
    name: str
    price_centimes: int
    available: bool


def catalog_url() -> str:
    return os.environ.get("CATALOG_URL", "http://catalog:8002").rstrip("/")


def fetch_menu(restaurant_id: int) -> dict[int, MenuItem]:
    """Returns the restaurant's menu by item id.

    Raises 404 RESTAURANT_NOT_FOUND when the catalog does not know the restaurant,
    and 503 CATALOG_UNAVAILABLE when it is down, slow or answers with an error.
    """
    url = f"{catalog_url()}/restaurants/{restaurant_id}/menu"
    try:
        with httpx.Client(transport=transport, timeout=TIMEOUT_SECONDS) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        raise ApiError(503, "CATALOG_UNAVAILABLE", "The catalog service is not answering.") from exc

    if response.status_code == 404:
        raise ApiError(404, "RESTAURANT_NOT_FOUND", f"Restaurant {restaurant_id} does not exist.")
    if response.status_code != 200:
        raise ApiError(503, "CATALOG_UNAVAILABLE", "The catalog service returned an error.")

    try:
        items = [MenuItem.model_validate(item) for item in response.json()]
    except ValueError as exc:
        raise ApiError(503, "CATALOG_UNAVAILABLE", "The catalog returned an invalid menu.") from exc
    return {item.id: item for item in items}
