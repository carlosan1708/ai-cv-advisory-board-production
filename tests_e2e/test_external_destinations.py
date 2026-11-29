"""Read-only navigation scenarios for independently hosted products."""
import os

import pytest
from playwright.sync_api import Page, expect


@pytest.mark.parametrize("prefix", ["DEMO_SHOP", "PORTAFOLIO_CARLOSAN1708"])
def test_external_primary_navigation(page: Page, prefix: str) -> None:
    url = os.getenv(f"{prefix}_E2E_URL")
    if not url:
        pytest.skip(f"Set {prefix}_E2E_URL to the intended test destination")
    link = os.environ[f"{prefix}_E2E_LINK"]
    heading = os.environ[f"{prefix}_E2E_HEADING"]
    page.goto(url)
    page.get_by_role("link", name=link, exact=True).click()
    expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
