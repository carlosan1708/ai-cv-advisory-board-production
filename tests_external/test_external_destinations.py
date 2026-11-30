"""Read-only acceptance scenarios for the Shipyard sample and the portfolio."""

from urllib.parse import quote

import httpx
import pytest
from playwright.sync_api import Page, expect

from tests_external.config import required_settings


@pytest.fixture(scope="session")
def portfolio_settings() -> list[str]:
    return required_settings(
        "PORTAFOLIO_CARLOSAN1708_E2E_URL",
        "PORTAFOLIO_CARLOSAN1708_E2E_LINK",
        "PORTAFOLIO_CARLOSAN1708_E2E_HEADING",
    )


def test_demo_shop_catalog_and_product_detail() -> None:
    (url,) = required_settings("DEMO_SHOP_E2E_URL")
    with httpx.Client(base_url=url, timeout=10) as shop:
        first = shop.get("products", params={"page": 1, "pageSize": 1}).raise_for_status().json()
        second = shop.get("products", params={"page": 2, "pageSize": 1}).raise_for_status().json()
        assert first["page"] == 1 and second["page"] == 2
        assert first["total"] == second["total"] >= 2
        (first_product,) = first["items"]
        (selected,) = second["items"]
        assert selected["id"] != first_product["id"]
        detail = shop.get(f"products/{quote(selected['id'], safe='')}").raise_for_status().json()
        assert detail["id"] == selected["id"]
        assert detail["name"] == selected["name"]
        assert detail["priceCents"] == selected["priceCents"]


def test_portafolio_carlosan1708_primary_navigation(portfolio_settings: list[str], page: Page) -> None:
    url, link, heading = portfolio_settings
    page.goto(url)
    page.get_by_role("link", name=link, exact=True).click()
    target = page.get_by_role("heading", name=heading, exact=True)
    expect(target).to_be_visible()
    expect(target).to_be_in_viewport()
