from collections import Counter
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from playwright.sync_api import Page, expect

from tests_e2e.test_app import BASE_URL, _api_application, _api_cv


@pytest.mark.parametrize(
    "path,selector", [("review", "guided-application"), ("practice", "practice-application")]
)
def test_missing_bookmark_keeps_active_choices(page: Page, path: str, selector: str) -> None:
    active = _api_application(page, "Northstar", f"Available {uuid4().hex[:6]}")
    missing = uuid4().hex
    page.goto(f"{BASE_URL}/{path}?application={missing}&from=board")
    expect(page.locator("[data-loading-workspace]")).to_be_hidden()
    expect(page.get_by_text("The bookmarked application is no longer available.")).to_be_visible()
    assert page.url == f"{BASE_URL}/{path}?from=board"
    picker = page.get_by_test_id(selector)
    expect(picker).to_be_visible()
    picker.select_option(active["id"])
    expect(picker).to_have_value(active["id"])
    if path == "practice":
        expect(page.get_by_text("No cards yet.")).to_be_visible()
    else:
        expect(page.locator("[data-source-hint]")).to_contain_text("no posting yet")


def test_bookmark_lookup_can_retry_a_temporary_error(page: Page) -> None:
    role = _api_application(page, "Northstar", "Older role")
    page.route(
        "**/api/applications/page", lambda route: route.fulfill(json={"items": [], "next_cursor": None})
    )
    page.route(
        f"**/api/applications/{role['id']}",
        lambda route: route.fulfill(status=503, json={"detail": "Temporary failure"}),
        times=1,
    )
    url = f"{BASE_URL}/practice?application={role['id']}"
    page.goto(url)
    feedback = page.locator("[data-loading-workspace]")
    expect(feedback).to_contain_text("Temporary failure")
    expect(page.locator("[data-bookmark-notice]")).to_be_hidden()
    assert page.url == url
    feedback.get_by_role("button", name="Retry").press("Enter")
    expect(page.get_by_test_id("practice-application")).to_have_value(role["id"])
    expect(feedback).to_be_hidden()


def test_late_cv_save_preserves_new_editor(page: Page) -> None:
    suffix = uuid4().hex[:6]
    first = _api_cv(page, f"First {suffix}")
    second = _api_cv(page, f"Second {suffix}")
    page.goto(f"{BASE_URL}/cvs")
    cards = page.locator(".cv-card")
    cards.filter(has_text=first["label"]).get_by_role("button", name="Edit as new version").click()
    editor = page.get_by_role("dialog", name="Edit CV text")
    label = f"Saved first {suffix}"
    editor.get_by_label("New version label").fill(label)
    path = f"**/api/cv-versions/{first['id']}/revisions"
    held = []
    page.route(path, lambda route: held.append(route))
    with page.expect_request(path):
        editor.get_by_role("button", name="Save new version").click()
    editor.press("Escape")
    cards.filter(has_text=second["label"]).get_by_role("button", name="Edit as new version").click()
    editor.get_by_label("CV content").fill("Unsaved work in the second editor")
    held[0].fallback()
    expect(cards.filter(has_text=label)).to_have_count(1)
    expect(editor).to_be_visible()
    expect(editor.get_by_label("CV content")).to_have_value("Unsaved work in the second editor")
    expect(editor.get_by_role("button", name="Save new version")).to_be_enabled()


@pytest.mark.parametrize("overlap", [False, True])
def test_moves_read_only_affected_stages(page: Page, overlap: bool) -> None:
    roles = {}
    for stage in ("interested", "interviewing", "closed"):
        for _ in range(2):
            role = f"{stage}-{uuid4().hex[:6]}"
            page.request.post(
                f"{BASE_URL}/api/applications", data={"company": "X", "role": role, "status": stage}
            )
            roles[stage] = role
    page.goto(f"{BASE_URL}/dashboard")
    for role in roles.values():
        expect(page.get_by_role("link", name=role, exact=True)).to_be_visible()
    page.wait_for_function("!document.querySelector('.column-cards[aria-busy=true]')")
    reads = []
    page.on("request", lambda req: reads.append(urlsplit(req.url)) if req.method == "GET" else None)
    totals = "**/api/applications/totals"
    held = []
    page.expose_function("totalsHeld", lambda: bool(held))
    page.route(totals, lambda route: held.append(route), times=1)
    with page.expect_request(totals):
        page.get_by_label(f"Move {roles['interested']} at X").select_option("applied")
    if overlap:
        with page.expect_response(lambda response: response.request.method == "PATCH"):
            page.get_by_label(f"Move {roles['interviewing']} at X").select_option("offer")
    page.wait_for_function("() => window.totalsHeld()")
    held[0].fallback()
    affected = {"interested", "applied"}
    expect(
        page.locator('[data-status="applied"]').get_by_text(roles["interested"], exact=True)
    ).to_be_visible()
    expect(
        page.locator('[data-status="interested"]').get_by_text(roles["interested"], exact=True)
    ).to_have_count(0)
    if overlap:
        affected.update({"interviewing", "offer"})
        expect(
            page.locator('[data-status="offer"]').get_by_text(roles["interviewing"], exact=True)
        ).to_be_visible()
        expect(
            page.locator('[data-status="interviewing"]').get_by_text(roles["interviewing"], exact=True)
        ).to_have_count(0)
    page.wait_for_function("!document.querySelector('.column-cards[aria-busy=true]')")
    assert {url.path for url in reads} == {"/api/applications/totals", "/api/applications/page"}
    pages = Counter(parse_qs(url.query)["status"][0] for url in reads if url.path.endswith("/page"))
    assert set(pages) == affected
    if not overlap:
        assert sum(pages.values()) == 2
