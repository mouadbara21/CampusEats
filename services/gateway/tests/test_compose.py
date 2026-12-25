"""Services that trust X-User-Id must only be reachable through the gateway (CE-7)."""

import re
from pathlib import Path

COMPOSE = Path(__file__).resolve().parents[3] / "docker-compose.yml"


def service_block(name: str) -> str:
    """The lines of one service in docker-compose.yml, up to the next service."""
    text = COMPOSE.read_text()
    match = re.search(rf"^  {re.escape(name)}:\n(.*?)(?=^  \S|^\S|\Z)", text, re.M | re.S)
    assert match, f"service {name} not found in docker-compose.yml"
    return match.group(1)


def test_gateway_is_published_on_the_host():
    assert '"8000:8000"' in service_block("gateway")


def test_catalog_and_order_are_not_published_on_the_host():
    for name in ("catalog", "order"):
        assert "ports:" not in service_block(name), name
