"""HTTP routes for the order service.

Every route lives under /orders so the gateway can forward /api/orders/...
here. The gateway requires a token for these routes and sets X-User-Id.
Raise app.errors.ApiError for errors, and give every route a summary and a
description.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/orders", tags=["orders"])
