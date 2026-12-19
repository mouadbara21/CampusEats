"""HTTP routes for the catalog service.

Every route lives under /restaurants so the gateway can forward
/api/restaurants/... here. Raise app.errors.ApiError for errors, and give
every route a summary and a description.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/restaurants", tags=["restaurants"])
