from uuid import uuid4

import pytest
from playwright.sync_api import Page, expect

from tests_e2e.test_app import BASE_URL, _api_application, _api_cv


@pytest.mark.parametrize("width", [390, 1380])
def test_create_application_with_enter(page: Page, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 844})
    page.goto(f"{BASE_URL}/dashboard")
    opener = page.get_by_role("button", name="Add application", exact=True).first
    opener.press("Enter")
    form = page.get_by_role("dialog", name="Add an application")
    expect(form.get_by_label("Company")).to_be_focused()
    form.get_by_label("Company").fill("Northstar")
    role = f"Keyboard engineer {uuid4().hex[:6]}"
    field = form.get_by_label("Role", exact=True)
    field.fill(role)
    field.press("Enter")
    expect(form).to_be_hidden()
    expect(page.get_by_role("link", name=role, exact=True)).to_be_visible()
    if width == 390:
        expect(page.locator(".pipeline-summary")).to_be_hidden()
        picker = page.get_by_label("Filter by stage")
        picker.select_option("interested")
        count = page.locator('[data-status="interested"] [data-stage-total]').inner_text()
        expect(picker.locator("option:checked")).to_have_text(f"Interested ({count})")
        expect(page.locator('[data-status="applied"]')).to_be_hidden()


def test_arrow_selection_retains_cv_focus(page: Page) -> None:
    suffix = uuid4().hex[:6]
    _api_cv(page, f"Engineering {suffix}")
    _api_cv(page, f"Research {suffix}")
    role = _api_application(page, "Northstar", "Engineer", job=b"Engineer\nPython and SQL")
    page.goto(f"{BASE_URL}/review?application={role['id']}")
    radios = page.get_by_role("radiogroup", name="Saved CV versions").get_by_role("radio")
    radios.first.press("ArrowDown")
    expect(radios.nth(1)).to_be_checked()
    expect(radios.nth(1)).to_be_focused()
