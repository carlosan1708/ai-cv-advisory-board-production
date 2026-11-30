import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from playwright.sync_api import ConsoleMessage, Page, Request, expect

BASE_URL = os.getenv("E2E_BASE_URL", "http://127.0.0.1:8000")
CV_TEXT = "EXPERIENCE\nBuilt Python services\nSKILLS\nPython\nEDUCATION\nComputer Science"


def upload_text_cv(page: Page, tmp_path: Path, filename: str = "carlos-resume.txt") -> Path:
    cv_path = tmp_path / filename
    cv_path.write_text(CV_TEXT, encoding="utf-8")
    page.get_by_test_id("cv-file-input").set_input_files(str(cv_path))
    return cv_path


def open_job_step(page: Page, tmp_path: Path) -> None:
    upload_text_cv(page, tmp_path)
    page.get_by_role("button", name="Continue to job").click()


def select_balanced_board(page: Page) -> None:
    page.get_by_role("button", name="Balanced", exact=True).click()
    expect(page.locator("[data-advisor-count]")).to_have_text("3")


def test_home_presents_free_and_private_modes(page: Page) -> None:
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(BASE_URL)
    expect(page.get_by_role("heading", name="Choose what you need today.")).to_be_visible()
    expect(page.get_by_role("heading", name="Check one CV against one job.")).to_be_visible()
    expect(page.get_by_role("heading", name="Run your full application pipeline.")).to_be_visible()
    expect(page.get_by_text("Choose your own 1–3 specialist advisory panel", exact=True)).to_be_visible()
    expect(page.get_by_text("Shared $5 monthly AI pool", exact=False)).to_be_visible()
    allowance_copy = page.get_by_text("Each approved member has a $10 monthly AI allowance", exact=False)
    expect(allowance_copy).to_have_count(0)
    assert page.locator('link[rel="stylesheet"]').get_attribute("href") == "/static/app.css?v=13"
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(244, 243, 239)"
    page.get_by_test_id("member-mode-button").click()
    expect(page).to_have_url(f"{BASE_URL}/dashboard")
    expect(page.get_by_role("heading", name="Your search, at a glance.")).to_be_visible()


def test_admin_control_center_shows_usage_and_privacy_boundary(page: Page) -> None:
    page.goto(f"{BASE_URL}/admin")
    expect(page.get_by_role("heading", name="Know what the app is doing.")).to_be_visible()
    expect(page.get_by_text("Project AI spend", exact=True)).to_be_visible()
    expect(page.get_by_text("Free review pool", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Recent AI reviews")).to_be_visible()
    expect(page.get_by_text("CV text, job text, and generated prose are not stored.")).to_be_visible()
    expect(page.get_by_role("heading", name="Access control")).to_be_visible()


def test_admin_control_center_has_no_mobile_overflow(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{BASE_URL}/admin")
    expect(page.get_by_role("heading", name="Know what the app is doing.")).to_be_visible()
    dimensions = page.evaluate(
        "() => ({ viewport: document.documentElement.clientWidth, "
        "content: document.documentElement.scrollWidth })"
    )
    assert dimensions["content"] <= dimensions["viewport"]
    expect(page.get_by_text("Project AI spend", exact=True)).to_be_visible()


def test_cv_library_reviews_and_saves_a_new_version(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/cvs")
    label = f"Standalone CV {uuid4().hex[:6]}"
    page.get_by_role("button", name="Upload a CV", exact=True).first.click()
    upload_dialog = page.locator("[data-upload-dialog]")
    upload_dialog.get_by_label("Version label").fill(label)
    cv_path = tmp_path / "standalone-cv.txt"
    cv_path.write_text(f"{CV_TEXT}\nDelivered systems for 50 teams", encoding="utf-8")
    upload_dialog.get_by_label("CV file").set_input_files(str(cv_path))
    page.get_by_role("button", name="Add to library").click()
    card = page.locator(".cv-card").filter(has_text=label)
    expect(card).to_be_visible()
    card.get_by_role("button", name="Review CV").click()
    expect(page.locator("[data-review-result]")).to_be_visible()
    expect(page.locator("[data-review-score]")).not_to_have_text("0")
    page.locator("[data-review-dialog]").get_by_role("button", name="Close").last.click()
    card.get_by_role("button", name="Edit as new version").click()
    page.locator("[data-edit-dialog]").get_by_label("New version label").fill(f"{label} revised")
    page.locator("[data-edit-dialog]").get_by_label("CV content").fill(
        f"{CV_TEXT}\nDelivered reliable systems for 100 teams"
    )
    page.get_by_role("button", name="Save new version").click()
    expect(page.get_by_role("heading", name=f"{label} revised")).to_be_visible()
    page.goto(f"{BASE_URL}/dashboard")
    expect(page.get_by_role("link", name="Check a CV on its own")).to_have_attribute("href", "/cvs")
    expect(page.locator("[data-expert-dialog]")).to_have_count(0)


def test_tracker_add_move_filter_and_funnel_update(page: Page) -> None:
    page.goto(f"{BASE_URL}/tracker")
    role = f"Staff AI Engineer {uuid4().hex[:6]}"
    applied_before = int(page.locator('[data-count="applied"]').text_content())
    interviewing_before = int(page.locator('[data-count="interviewing"]').text_content())
    page.get_by_role("button", name="Add application", exact=True).first.click()
    page.get_by_label("Company").fill("Acme")
    page.get_by_label("Role").fill(role)
    page.get_by_label("Status").select_option("applied")
    page.get_by_role("button", name="Add application", exact=True).last.click()
    expect(page.get_by_role("heading", name=role)).to_be_visible()
    expect(page.locator('[data-count="applied"]')).to_have_text(str(applied_before + 1))
    page.get_by_label(f"Move {role} at Acme", exact=True).select_option("interviewing")
    expect(page.locator('[data-count="applied"]')).to_have_text(str(applied_before))
    expect(page.locator('[data-count="interviewing"]')).to_have_text(str(interviewing_before + 1))
    page.locator('[data-filter="interviewing"]').click()
    expect(page.get_by_role("heading", name=role)).to_be_visible()


def test_tracker_uploads_and_attaches_exact_cv_version(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/cvs")
    version_label = f"AI platform · {uuid4().hex[:6]}"
    page.get_by_role("button", name="Upload a CV", exact=True).first.click()
    upload_dialog = page.locator("[data-upload-dialog]")
    upload_dialog.get_by_label("Version label").fill(version_label)
    cv_path = tmp_path / "platform-cv.txt"
    cv_path.write_text(CV_TEXT, encoding="utf-8")
    upload_dialog.get_by_label("CV file").set_input_files(str(cv_path))
    page.get_by_role("button", name="Add to library").click()
    expect(page.get_by_role("heading", name=version_label)).to_be_visible()
    page.goto(f"{BASE_URL}/tracker")
    page.get_by_role("button", name="Add application", exact=True).first.click()
    page.get_by_label("Company").fill("Northstar")
    page.get_by_label("Role").fill(f"ML Platform Lead {uuid4().hex[:6]}")
    page.locator("[data-application-dialog]").get_by_label("CV version").select_option(label=version_label)
    page.get_by_role("button", name="Add application", exact=True).last.click()
    expect(page.get_by_text(f"CV · {version_label}")).to_be_visible()


def test_tracker_uploads_a_new_cv_while_adding_an_application(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/dashboard")
    company = f"Brightline {uuid4().hex[:6]}"
    page.get_by_role("button", name="Add application", exact=True).first.click()
    dialog = page.locator("[data-application-dialog]")
    dialog.get_by_label("Company").fill(company)
    dialog.get_by_label("Role").fill("Applied AI Engineer")
    cv_path = tmp_path / "brightline-cv.txt"
    cv_path.write_text(CV_TEXT, encoding="utf-8")
    dialog.get_by_test_id("application-cv-file-input").set_input_files(str(cv_path))
    expect(dialog.get_by_label("CV version")).to_be_disabled()
    dialog.get_by_role("button", name="Add application", exact=True).click()
    expect(dialog).to_be_hidden()
    card = page.locator(".kanban-card, article").filter(has_text=company).first
    expect(card.get_by_text(re.compile(rf"^CV · {re.escape(company)} CV · "))).to_be_visible()
    page.goto(f"{BASE_URL}/cvs")
    expect(page.get_by_role("heading", name=re.compile(rf"^{re.escape(company)} CV · "))).to_be_visible()


def test_tracker_new_cv_upload_failure_keeps_the_form(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/dashboard")
    company = f"Faultline {uuid4().hex[:6]}"
    page.get_by_role("button", name="Add application", exact=True).first.click()
    dialog = page.locator("[data-application-dialog]")
    dialog.get_by_label("Company").fill(company)
    dialog.get_by_label("Role").fill("Data Engineer")
    bad_file = tmp_path / "broken.pdf"
    bad_file.write_bytes(b"not really a pdf")
    dialog.get_by_test_id("application-cv-file-input").set_input_files(str(bad_file))
    dialog.get_by_role("button", name="Add application", exact=True).click()
    expect(dialog.locator("[data-application-error]")).not_to_be_empty()
    expect(dialog).to_be_visible()
    expect(dialog.get_by_label("Company")).to_have_value(company)
    page.reload()
    expect(page.get_by_text(company)).to_have_count(0)


def test_workspace_can_be_archived_started_fresh_and_viewed(page: Page) -> None:
    page.goto(f"{BASE_URL}/dashboard")
    role = f"Archive test {uuid4().hex[:6]}"
    archive_label = f"Search history {uuid4().hex[:6]}"
    page.get_by_role("button", name="Add application", exact=True).first.click()
    page.get_by_label("Company").fill("Archive Co")
    page.get_by_label("Role").fill(role)
    page.get_by_role("button", name="Add application", exact=True).last.click()
    expect(page.get_by_role("heading", name=role)).to_be_visible()

    page.get_by_role("button", name="Archive & start fresh").click()
    archive_dialog = page.locator("[data-archive-dialog]")
    expect(archive_dialog.locator("[data-archive-summary]")).to_contain_text("applications and")
    archive_dialog.get_by_label("Archive name").fill(archive_label)
    archive_dialog.get_by_label("I understand my active dashboard and CV library will become empty.").check()
    archive_dialog.get_by_role("button", name="Archive and start fresh").click()

    history_dialog = page.locator("[data-history-dialog]")
    expect(history_dialog).to_be_visible()
    history_row = history_dialog.locator("article").filter(has_text=archive_label)
    expect(history_row).to_contain_text("applications")
    history_row.get_by_role("button", name="View").click()
    expect(history_dialog.get_by_text("Read-only archive")).to_be_visible()
    expect(history_dialog.get_by_text(role, exact=True)).to_be_visible()
    expect(history_dialog.get_by_text("Archive Co", exact=True)).to_be_visible()
    history_dialog.get_by_role("button", name="Close").last.click()
    expect(history_dialog).to_be_hidden()
    expect(page.get_by_role("heading", name=role)).to_be_hidden()
    expect(page.get_by_text("Your pipeline starts with one role.")).to_be_visible()


def test_cv_upload_is_primary_and_text_is_a_collapsed_fallback(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    expect(page.get_by_test_id("cv-upload-zone")).to_be_visible()
    expect(page.get_by_test_id("cv-input")).not_to_be_visible()
    cv_path = upload_text_cv(page, tmp_path)
    expect(page.get_by_text(cv_path.name, exact=True)).to_be_visible()
    expect(page.locator("[data-file-size]")).to_contain_text("B")
    expect(page.get_by_test_id("cv-upload-zone")).not_to_be_visible()


def test_guided_review_does_not_advance_without_cv(page: Page) -> None:
    page.goto(f"{BASE_URL}/workspace")
    page.get_by_role("button", name="Continue to job").click()
    expect(page.get_by_role("heading", name="Upload the CV you want reviewed.")).to_be_visible()
    expect(page.get_by_role("heading", name="Add the job you are considering.")).not_to_be_visible()
    expect(page.locator("[data-upload-error]")).to_contain_text("Upload a PDF or TXT CV")
    expect(page.get_by_test_id("cv-file-input")).to_be_focused()


def test_invalid_cv_file_has_inline_recovery(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    bad_file = tmp_path / "resume.docx"
    bad_file.write_text("not a supported CV", encoding="utf-8")
    page.get_by_test_id("cv-file-input").set_input_files(str(bad_file))
    expect(page.locator("[data-upload-error]")).to_have_text("Choose a PDF or TXT CV.")
    expect(page.get_by_test_id("cv-upload-zone")).to_be_visible()


def test_job_url_is_primary_and_manual_description_is_fallback(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    open_job_step(page, tmp_path)
    expect(page.get_by_test_id("job-url-input")).to_be_visible()
    expect(page.get_by_test_id("job-input")).not_to_be_visible()
    expect(page.get_by_label("Public job link", exact=True)).to_be_visible()
    page.get_by_text("Paste the job description instead", exact=False).click()
    expect(page.get_by_test_id("job-input")).to_be_visible()


def test_job_step_validates_missing_and_non_https_links(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    open_job_step(page, tmp_path)
    page.get_by_role("button", name="Choose your board").click()
    expect(page.locator("[data-source-error]")).to_contain_text("Add a public job link")
    page.get_by_test_id("job-url-input").fill("http://jobs.example/role")
    page.get_by_role("button", name="Choose your board").click()
    expect(page.locator("[data-source-error]")).to_contain_text("complete HTTPS job link")


def test_back_navigation_preserves_selected_cv(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    cv_path = upload_text_cv(page, tmp_path)
    page.get_by_role("button", name="Continue to job").click()
    page.get_by_role("button", name="Back to CV").click()
    expect(page.get_by_text(cv_path.name, exact=True)).to_be_visible()
    selected_name = page.get_by_test_id("cv-file-input").evaluate("input => input.files[0].name")
    assert selected_name == cv_path.name


def test_uploaded_cv_and_manual_job_complete_review(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    open_job_step(page, tmp_path)
    page.get_by_text("Paste the job description instead", exact=False).click()
    job_text = "Python Kubernetes Terraform platform leadership"
    page.get_by_test_id("job-input").fill(job_text)
    expect(page.locator('[data-char-count="job-text"]')).to_have_text(str(len(job_text)))
    page.get_by_role("button", name="Choose your board").click()
    expect(page.get_by_role("heading", name="Assemble your advisory board.")).to_be_visible()
    expect(page.locator("[data-advisor-count]")).to_have_text("3")
    expect(page.get_by_role("button", name="Balanced", exact=True)).to_have_attribute("aria-pressed", "true")
    page.get_by_test_id("analyze-button").click()
    expect(page.get_by_test_id("results")).to_be_visible()
    expect(page.get_by_test_id("evidence-gaps")).to_contain_text("kubernetes")
    expect(page.get_by_test_id("json-result")).to_contain_text('"schema_version": "1.0"')


def test_evidence_ledger_ignores_job_page_boilerplate(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    open_job_step(page, tmp_path)
    page.get_by_text("Paste the job description instead", exact=False).click()
    page.get_by_test_id("job-input").fill(
        "Not What Who Forward Deployed Customer Data Services Build Business Code Learn "
        "Python AWS Kubernetes Terraform technical leadership"
    )
    page.get_by_role("button", name="Choose your board").click()
    page.get_by_test_id("analyze-button").click()
    ledger = page.locator(".evidence-ledger")
    expect(ledger.get_by_role("heading", name="Priority requirement evidence")).to_be_visible()
    expect(ledger.get_by_role("heading", name="python", exact=True)).to_be_visible()
    expect(ledger.get_by_role("heading", name="Not", exact=True)).to_have_count(0)
    expect(ledger.get_by_role("heading", name="What", exact=True)).to_have_count(0)


def test_board_selection_is_interactive_bounded_and_has_visible_progress(page: Page, tmp_path: Path) -> None:
    page.goto(f"{BASE_URL}/workspace")
    open_job_step(page, tmp_path)
    page.get_by_text("Paste the job description instead", exact=False).click()
    page.get_by_test_id("job-input").fill("Python platform leadership")
    page.get_by_role("button", name="Choose your board").click()
    options = page.locator("[data-advisor-option]")
    cards = page.locator(".advisor-option")
    expect(options).to_have_count(6)
    expect(page.locator("[data-advisor-count]")).to_have_text("3")
    expect(page.get_by_role("button", name="Balanced", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(options.nth(4)).to_be_disabled()
    page.get_by_role("button", name="Clear", exact=True).click()
    expect(page.locator("[data-advisor-count]")).to_have_text("0")
    expect(options.nth(4)).to_be_enabled()
    page.get_by_test_id("analyze-button").click()
    expect(page.locator("[data-advisor-error]")).to_contain_text("Choose at least one advisor")
    expect(page.locator("[data-analysis-overlay]")).to_be_hidden()
    cards.nth(0).click()
    expect(page.locator("[data-advisor-count]")).to_have_text("1")
    cards.nth(3).click()
    expect(page.locator("[data-advisor-count]")).to_have_text("2")
    cards.nth(4).click()
    expect(page.locator("[data-advisor-count]")).to_have_text("3")
    expect(options.nth(5)).to_be_disabled()
    expect(page.locator("[data-advisor-summary] span")).to_have_count(3)
    expect(page.locator("[data-advisor-guidance]")).to_contain_text("Panel full")
    page.get_by_role("button", name="Clear", exact=True).click()
    expect(page.locator("[data-advisor-count]")).to_have_text("0")
    expect(options.nth(5)).to_be_enabled()
    page.get_by_role("button", name="Builder", exact=True).click()
    expect(options.nth(2)).to_be_checked()
    expect(options.nth(4)).to_be_checked()
    expect(options.nth(5)).to_be_checked()
    page.locator("[data-testid='guided-form']").evaluate(
        "form => form.addEventListener('submit', event => event.preventDefault(), {once: true})"
    )
    page.get_by_test_id("analyze-button").click()
    expect(page.locator("[data-analysis-overlay]")).to_be_visible()
    expect(page.get_by_text("Board in session")).to_be_visible()
    expect(page.locator("[data-analysis-advisors] span")).to_have_count(3)


def test_pasted_cv_fallback_still_completes_review(page: Page) -> None:
    page.goto(f"{BASE_URL}/workspace")
    page.get_by_text("Paste CV text instead", exact=False).click()
    page.get_by_test_id("cv-input").fill(CV_TEXT)
    expect(page.locator('[data-char-count="cv-text"]')).to_have_text(str(len(CV_TEXT)))
    page.get_by_role("button", name="Continue to job").click()
    page.get_by_text("Paste the job description instead", exact=False).click()
    page.get_by_test_id("job-input").fill("Python backend systems")
    page.get_by_role("button", name="Choose your board").click()
    select_balanced_board(page)
    page.get_by_test_id("analyze-button").click()
    expect(page.get_by_test_id("results")).to_be_visible()


def test_synthetic_demo_renders_and_downloads_valid_json(page: Page) -> None:
    page.goto(f"{BASE_URL}/workspace")
    page.get_by_test_id("workspace-demo-button").click()
    expect(page.get_by_test_id("results")).to_be_visible()
    expect(page.get_by_test_id("score")).not_to_have_text("0")
    expect(page.get_by_test_id("score-disclaimer")).to_contain_text("commercial ATS")
    breakdown_heading = "How the rule-based evidence score is calculated"
    expect(page.get_by_role("heading", name=breakdown_heading)).to_be_visible()
    expect(page.get_by_role("heading", name="Your panel, one decision")).to_be_visible()
    expect(page.get_by_text("Board confidence", exact=True)).to_have_count(0)
    expect(page.get_by_test_id("score")).to_have_count(1)
    expect(page.locator(".advisor-verdict")).to_have_count(3)
    expect(page.get_by_role("heading", name="Safe, high-impact edits")).to_be_visible()
    expect(page.get_by_role("heading", name="Questions to prepare")).to_be_visible()
    page.get_by_text("Structured assessment").click()
    with page.expect_download() as download_info:
        page.get_by_test_id("download-json-button").click()
    download = download_info.value
    assert download.suggested_filename == "assessment.json"
    payload = json.loads(download.path().read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.0"
    assert 0 <= payload["score"] <= 100


def test_mobile_pages_have_no_horizontal_overflow(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(BASE_URL)
    overflow = "document.documentElement.scrollWidth > document.documentElement.clientWidth"
    assert page.evaluate(overflow) is False
    page.goto(f"{BASE_URL}/workspace")
    assert page.evaluate(overflow) is False
    page.get_by_text("Paste CV text instead", exact=False).click()
    page.get_by_test_id("cv-input").fill(CV_TEXT)
    page.get_by_role("button", name="Continue to job").click()
    page.get_by_text("Paste the job description instead", exact=False).click()
    page.get_by_test_id("job-input").fill("Python services")
    page.get_by_role("button", name="Choose your board").click()
    expect(page.get_by_role("heading", name="Build the panel you want")).to_be_visible()
    assert page.evaluate(overflow) is False
    page.get_by_test_id("workspace-demo-button").click()
    expect(page.get_by_test_id("results")).to_be_visible()
    assert page.evaluate(overflow) is False
    page.goto(f"{BASE_URL}/tracker")
    assert page.evaluate(overflow) is False


def test_primary_flows_have_clean_browser_console(page: Page, tmp_path: Path) -> None:
    messages: list[str] = []

    def collect_console_message(message: ConsoleMessage) -> None:
        if message.type in {"error", "warning"}:
            messages.append(f"{message.type}: {message.text}")

    page.on("console", collect_console_message)
    page.goto(BASE_URL)
    page.get_by_test_id("free-mode-button").click()
    upload_text_cv(page, tmp_path)
    page.get_by_role("button", name="Continue to job").click()
    page.get_by_text("Paste the job description instead", exact=False).click()
    page.get_by_test_id("job-input").fill("Python services")
    page.get_by_role("button", name="Choose your board").click()
    select_balanced_board(page)
    page.get_by_test_id("analyze-button").click()
    expect(page.get_by_test_id("results")).to_be_visible()
    assert messages == []


def test_practice_cards_flip_rate_and_level_up_controls(page: Page) -> None:
    company = f"Pied Piper {uuid4().hex[:6]}"
    cv = page.request.post(
        f"{BASE_URL}/api/cv-versions",
        multipart={
            "label": "Practice CV",
            "cv_file": {
                "name": "cv.txt",
                "mimeType": "text/plain",
                "buffer": b"EXPERIENCE\n- Built compression services in Python.\nSKILLS\nPython",
            },
        },
    ).json()
    application = page.request.post(
        f"{BASE_URL}/api/applications",
        data={"company": company, "role": "Backend Engineer", "cv_version_id": cv["id"]},
    ).json()
    page.goto(f"{BASE_URL}/practice?application={application['id']}")
    expect(page.get_by_text("No cards yet.")).to_be_visible()
    expect(page.get_by_test_id("generate-level")).to_have_value("1")
    page.get_by_test_id("generate-cards").click()
    expect(page.locator("[data-practice-notice]")).to_contain_text("Added")
    first_question = page.get_by_test_id("card-question").inner_text()
    page.keyboard.press("Space")
    expect(page.locator("[data-card-points] li").first).to_be_visible()
    page.get_by_test_id("rate-good").click()
    expect(page.get_by_test_id("card-question")).not_to_have_text(first_question)
    expect(page.locator("[data-deck-summary]")).to_contain_text("due now")
    page.get_by_test_id("generate-level").select_option("3")
    page.get_by_test_id("generate-cards").click()
    page.get_by_role("button", name="Level 3", exact=True).click()
    expect(page.locator("[data-card-level]")).to_have_text("Level 3 · Tough")


def _api_cv(
    page: Page,
    label: str,
    text: bytes = b"EXPERIENCE\n- Built Python services on Google Cloud.\nSKILLS\nPython",
) -> dict:
    return page.request.post(
        f"{BASE_URL}/api/cv-versions",
        multipart={"label": label, "cv_file": {"name": "cv.txt", "mimeType": "text/plain", "buffer": text}},
    ).json()


def _api_application(page: Page, company: str, role: str, cv_id: str = "", job: bytes = b"") -> dict:
    application = page.request.post(
        f"{BASE_URL}/api/applications",
        data={"company": company, "role": role, **({"cv_version_id": cv_id} if cv_id else {})},
    ).json()
    if job:
        application = page.request.post(
            f"{BASE_URL}/api/applications/{application['id']}/job-description",
            multipart={"job_file": {"name": "JD.txt", "mimeType": "text/plain", "buffer": job}},
        ).json()
    return application


def test_guided_review_new_posting_lands_on_the_application_report(page: Page) -> None:
    suffix = uuid4().hex[:6]
    page.goto(f"{BASE_URL}/review")
    expect(page.locator("[data-loading-workspace]")).to_be_hidden()
    expect(page.get_by_role("heading", name="Which job is this for?")).to_be_visible()
    expect(page.get_by_test_id("job-mode-new")).to_be_checked()
    expect(page.get_by_test_id("guided-application")).to_be_hidden()
    page.get_by_role("tab", name="Paste text").click()
    page.locator("[data-job-text]").fill("Platform Engineer: Python, Kubernetes, Terraform.")
    page.locator("[data-new-company]").fill(f"Globex {suffix}")
    page.locator("[data-new-role]").fill("Platform Engineer")
    page.get_by_role("button", name="Continue to CV").click()
    expect(page.get_by_role("heading", name="Which CV are you sending?")).to_be_visible()
    page.locator("[data-cv-upload-panel]").evaluate("panel => { panel.open = true; }")
    page.locator("[data-cv-label]").fill(f"Guided CV {suffix}")
    page.get_by_test_id("guided-cv-file").set_input_files(
        files=[
            {
                "name": "guided.txt",
                "mimeType": "text/plain",
                "buffer": b"EXPERIENCE\n- Built Python services on Google Cloud.\nSKILLS\nPython",
            }
        ]
    )
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_role("heading", name="Ready for the board.")).to_be_visible()
    expect(page.get_by_test_id("run-job")).to_have_text(f"Platform Engineer at Globex {suffix}")
    expect(page.get_by_test_id("run-cv")).to_have_text(f"Guided CV {suffix}")
    board = "Technical Recruiter · Hiring Manager · Technical Reviewer"
    expect(page.locator("[data-run-board]")).to_have_text(board)
    page.get_by_test_id("guided-run-review").click()

    expect(page).to_have_url(re.compile(r"/applications/[0-9a-f]+\?tab=report$"))
    expect(page.get_by_test_id("app-role")).to_have_text("Platform Engineer")
    expect(page.locator(".advisor-verdict")).to_have_count(3)
    expect(page.get_by_test_id("next-action")).to_have_text("Improve CV")

    page.get_by_test_id("next-action").click()
    expect(page).to_have_url(re.compile(r"\?tab=improve$"))
    page.get_by_test_id("start-interview").click()
    page.locator('[data-answer-index="0"]').fill("Ran 8 services on GKE.")
    page.get_by_test_id("write-draft").click()
    expect(page.get_by_test_id("draft-text")).to_have_value(re.compile("Ran 8 services on GKE."))
    page.get_by_test_id("save-draft").click()
    expect(page.get_by_text("Saved to your CV library.")).to_be_visible()
    expect(page.locator("[data-app-facts]")).to_contain_text(f"Guided CV {suffix} · Globex {suffix}")
    expect(page.get_by_role("tab", name="Answers · 1")).to_be_visible()

    page.goto(f"{BASE_URL}/dashboard")
    card = page.locator(".application-card", has_text=f"Globex {suffix}")
    expect(card.locator(".card-fit")).to_contain_text("Fit")
    expect(card.get_by_test_id("card-next")).to_have_text("Improve CV")
    card.get_by_role("link", name="Platform Engineer", exact=True).click()
    expect(page.get_by_test_id("app-role")).to_have_text("Platform Engineer")


def test_guided_review_reads_company_and_role_from_an_uploaded_posting(page: Page) -> None:
    company = f"Hooli {uuid4().hex[:6]}"
    _api_cv(page, f"Hooli CV {company}")
    page.goto(f"{BASE_URL}/review")
    expect(page.locator("[data-loading-workspace]")).to_be_hidden()
    page.get_by_role("tab", name="PDF or TXT").click()
    posting = f"Senior Data Engineer at {company}\nRequirements: Python, Spark, Airflow.".encode()
    page.get_by_test_id("guided-job-file").set_input_files(
        files=[{"name": "posting.txt", "mimeType": "text/plain", "buffer": posting}]
    )
    expect(page.locator("[data-preview-status]")).to_contain_text("Posting read")
    expect(page.locator("[data-new-role]")).to_have_value("Senior Data Engineer")
    expect(page.locator("[data-new-company]")).to_have_value(company)
    page.get_by_role("button", name="Continue to CV").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_test_id("run-job")).to_have_text(f"Senior Data Engineer at {company}")
    page.get_by_test_id("guided-run-review").click()
    expect(page.get_by_test_id("app-role")).to_have_text("Senior Data Engineer")
    expect(page.locator("[data-app-company]")).to_have_text(company)


def test_guided_review_with_an_existing_application_and_a_posting_file(page: Page) -> None:
    company = f"Thaloz {uuid4().hex[:6]}"
    cv = _api_cv(page, f"Existing-app CV {company}")
    _api_cv(page, f"Newer CV {company}")
    application = _api_application(page, company, "LLM Data Scientist", cv["id"])
    page.goto(f"{BASE_URL}/review")
    expect(page.locator("[data-loading-workspace]")).to_be_hidden()
    page.get_by_text("An application I'm tracking").click()
    expect(page.locator("[data-new-fields]")).to_be_hidden()
    page.get_by_test_id("guided-application").select_option(application["id"])
    page.get_by_role("tab", name="PDF or TXT").click()
    page.get_by_test_id("guided-job-file").set_input_files(
        files=[{"name": "JD.txt", "mimeType": "text/plain", "buffer": b"LLM Data Scientist\nPython, LLMs"}]
    )
    page.get_by_role("button", name="Continue to CV").click()
    # The application's own CV is preselected, not the newest one in the library.
    expect(page.locator(".choice-card.selected")).to_contain_text(f"Existing-app CV {company}")
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_test_id("run-job")).to_have_text(f"LLM Data Scientist at {company}")
    page.get_by_test_id("guided-run-review").click()
    expect(page).to_have_url(re.compile(f"/applications/{application['id']}"))
    expect(page.locator(".advisor-verdict")).to_have_count(3)
    expect(page.locator("[data-app-facts]")).to_contain_text("JD.txt")


def test_review_from_an_application_skips_known_steps(page: Page) -> None:
    company = f"Initrode {uuid4().hex[:6]}"
    cv = _api_cv(page, f"Ready CV {company}")
    application = _api_application(
        page, company, "Data Engineer", cv["id"], b"Data Engineer\nPython, SQL, Airflow"
    )
    page.goto(f"{BASE_URL}/applications/{application['id']}")
    expect(page.get_by_test_id("next-action")).to_have_text("Get board review")
    expect(page.locator("[data-report-empty]")).to_be_visible()
    page.get_by_test_id("next-action").click()
    expect(page.get_by_role("heading", name="Ready for the board.")).to_be_visible()
    expect(page.locator('[data-step-indicator="1"]')).to_have_class(re.compile("complete"))
    expect(page.get_by_test_id("run-job")).to_have_text(f"Data Engineer at {company}")
    expect(page.locator("[data-run-job-source]")).to_have_text("Saved file · JD.txt")
    expect(page.get_by_test_id("run-cv")).to_have_text(f"Ready CV {company}")
    page.get_by_test_id("guided-run-review").click()
    expect(page.locator(".advisor-verdict")).to_have_count(3)

    missing = _api_application(page, company, "No Posting Yet", cv["id"])
    page.goto(f"{BASE_URL}/review?application={missing['id']}")
    expect(page.get_by_role("heading", name="Which job is this for?")).to_be_visible()
    expect(page.get_by_test_id("job-mode-existing")).to_be_checked()
    expect(page.locator("[data-source-hint]")).to_contain_text("no posting yet")


def test_application_page_answers_details_and_removal(page: Page) -> None:
    company = f"Initech {uuid4().hex[:6]}"
    application = _api_application(page, company, "Data Engineer")
    page.goto(f"{BASE_URL}/dashboard")
    card = page.locator(".application-card", has_text=company)
    expect(card.get_by_test_id("card-next")).to_have_text("Get board review")
    card.locator(".company-name").click()
    expect(page).to_have_url(re.compile(f"/applications/{application['id']}"))

    page.get_by_role("tab", name="Answers").click()
    expect(page.get_by_text("No answers saved yet.")).to_be_visible()
    page.locator("[data-answer-source]").select_option("recruiter")
    page.get_by_test_id("answer-question").fill("Why are you leaving your current job?")
    page.get_by_test_id("answer-text").fill("Looking for larger-scale data platforms.")
    page.get_by_test_id("answer-save").click()
    expect(page.locator(".answer-item")).to_have_count(1)
    expect(page.locator(".answer-source")).to_have_text("Recruiter call")
    page.get_by_test_id("answer-question").fill("Notice period?")
    page.get_by_test_id("answer-text").fill("One month.")
    page.get_by_test_id("answer-question").press("Enter")
    expect(page.locator(".answer-item")).to_have_count(2)
    page.locator("[data-answers-search]").fill("notice")
    expect(page.locator(".answer-item")).to_have_count(1)
    page.locator(".answer-item").get_by_role("button", name="Edit").click()
    page.get_by_test_id("answer-text").fill("Two weeks.")
    page.get_by_test_id("answer-save").click()
    expect(page.get_by_text("Two weeks.")).to_be_visible()
    expect(page.get_by_role("tab", name="Answers · 2")).to_be_visible()

    page.get_by_role("tab", name="Details").click()
    page.locator("[data-details-form] input[name=next_action]").fill("Email the recruiter")
    page.get_by_test_id("details-save").click()
    expect(page.locator("[data-details-ok]")).to_have_text("Saved.")
    expect(page.locator("[data-app-facts]")).to_contain_text("Email the recruiter")
    page.get_by_test_id("app-status").select_option("interviewing")
    expect(page.get_by_test_id("next-action")).to_have_text("Get board review")
    page.reload()
    expect(page.get_by_test_id("app-status")).to_have_value("interviewing")

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("tab", name="Details").click()
    page.get_by_role("button", name="Remove application").click()
    expect(page).to_have_url(f"{BASE_URL}/dashboard")
    expect(page.locator(".application-card", has_text=company)).to_have_count(0)


def test_application_page_practice_tab_uses_the_shared_deck(page: Page) -> None:
    company = f"Pied Piper {uuid4().hex[:6]}"
    cv = _api_cv(page, f"Deck CV {company}")
    application = _api_application(page, company, "Backend Engineer", cv["id"])
    page.goto(f"{BASE_URL}/applications/{application['id']}?tab=practice")
    expect(page.get_by_text("No cards yet.")).to_be_visible()
    page.get_by_test_id("generate-cards").click()
    # Cards are added whether the AI or the rule-based fallback writes them.
    expect(page.get_by_test_id("card-question")).to_be_visible()
    expect(page.get_by_role("tab", name=re.compile(r"Practice · \d+"))).to_be_visible()


def test_stage_paging_retries_restores_context_and_keeps_global_counts(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    company = f"Paging {uuid4().hex[:6]}"
    roles = {
        "closed": [f"{company} Closed {n}" for n in range(23)],
        "offer": [f"{company} Offer {n}" for n in range(13)],
    }
    for status, names in roles.items():
        for role in reversed(names):
            result = page.request.post(
                f"{BASE_URL}/api/applications", data={"company": company, "role": role, "status": status}
            )
            assert result.ok

    reads = []

    def record_page_read(request: Request) -> None:
        url = urlsplit(request.url)
        if url.path == "/api/applications/page":
            reads.append(parse_qs(url.query))

    page.on("request", record_page_read)

    def closed_page(url: str, *, has_cursor: bool) -> bool:
        parsed = urlsplit(url)
        params = parse_qs(parsed.query)
        return (
            parsed.path == "/api/applications/page"
            and params.get("status") == ["closed"]
            and ("cursor" in params) == has_cursor
        )

    # Hold the first stage response so the loading and empty states can be distinguished.
    held = []
    page.route(lambda url: closed_page(url, has_cursor=False), lambda route: held.append(route), times=1)
    page.goto(f"{BASE_URL}/dashboard")
    stage = page.locator('section[data-status="closed"]')
    offer = page.locator('section[data-status="offer"]')
    closed_heading = stage.get_by_role("heading", name="Closed", exact=True)
    closed_cards = stage.locator(".application-card .card-open")
    offer_cards = offer.locator(".application-card .card-open")
    stage_picker = page.locator("[data-mobile-filter]")
    expect(stage.locator(".stage-message")).to_have_text("Loading applications…")
    expect(stage.locator(".column-cards")).to_have_attribute("aria-busy", "true")
    expect(page.locator("[data-empty]")).to_be_hidden()
    expect(offer_cards).to_have_text(roles["offer"][:10])
    stage_picker.select_option("closed")
    held[0].fallback()

    page.get_by_role("button", name="Dismiss guide").click()
    expect(page.locator("[data-guide] summary")).to_be_focused()
    expect(closed_cards).to_have_count(10)
    expect(closed_cards).to_have_text(roles["closed"][:10])
    expect(stage.get_by_role("button", name="Previous")).to_be_disabled()
    first_page_reads = len(reads)

    stage_picker.select_option("offer")
    offer.get_by_role("button", name="Next").press("Enter")
    expect(offer.locator("[data-page-number]")).to_have_text("Page 2")
    expect(offer_cards).to_have_text(roles["offer"][10:])
    expect(offer.get_by_role("button", name="Next")).to_be_disabled()
    expect(stage.locator("[data-page-number]")).to_have_text("Page 1")
    expect(closed_cards).to_have_text(roles["closed"][:10])

    stage_picker.select_option("closed")
    page.route(
        lambda url: closed_page(url, has_cursor=True),
        lambda route: route.fulfill(status=503, json={"detail": "Temporary failure"}),
        times=1,
    )
    stage.get_by_role("button", name="Next").press("Enter")
    retry = stage.get_by_role("button", name="Retry")
    expect(stage.locator(".stage-message")).to_contain_text("Temporary failure")
    expect(retry).to_be_focused()
    expect(offer_cards).to_have_text(roles["offer"][10:])
    retry.press("Enter")
    expect(stage.locator("[data-page-number]")).to_have_text("Page 2")
    expect(closed_cards).to_have_text(roles["closed"][10:20])
    expect(closed_heading).to_be_focused()
    assert [params["status"] for params in reads[first_page_reads:]] == [["offer"], ["closed"], ["closed"]]
    assert reads[-2] == reads[-1]
    second_page_cursor = reads[-1]["cursor"]

    detail_role = roles["closed"][10]
    stage.get_by_role("link", name=detail_role, exact=True).click()
    expect(page.get_by_test_id("app-role")).to_have_text(detail_role)
    page.get_by_role("link", name="All applications").click()
    expect(stage_picker).to_have_value("closed")
    expect(stage.locator("[data-page-number]")).to_have_text("Page 2")
    expect(closed_cards).to_have_text(roles["closed"][10:20])
    expect(offer.locator("[data-page-number]")).to_have_text("Page 2")
    expect(offer_cards).to_have_text(roles["offer"][10:])
    page.wait_for_function("!document.querySelector('.column-cards[aria-busy=true]')")
    reads_after_return = len(reads)

    stage.get_by_role("button", name="Next").press("Enter")
    expect(stage.locator("[data-page-number]")).to_have_text("Page 3")
    expect(closed_cards).to_have_text(roles["closed"][20:])
    expect(stage.get_by_role("button", name="Next")).to_be_disabled()
    stage.get_by_role("button", name="Previous").press("Enter")
    expect(stage.locator("[data-page-number]")).to_have_text("Page 2")
    expect(closed_cards).to_have_text(roles["closed"][10:20])
    stage.get_by_role("button", name="Previous").press("Enter")
    expect(stage.locator("[data-page-number]")).to_have_text("Page 1")
    expect(closed_cards).to_have_text(roles["closed"][:10])
    expect(closed_heading).to_be_focused()
    stage_picker.select_option("all")
    expect(offer.locator("[data-page-number]")).to_have_text("Page 2")
    expect(offer_cards).to_have_text(roles["offer"][10:])
    previous_reads = reads[reads_after_return:]
    assert [params["status"] for params in previous_reads] == [["closed"]] * 3
    assert previous_reads[1]["cursor"] == second_page_cursor
    assert "cursor" not in previous_reads[2]
    assert all(params["limit"] == ["10"] for params in reads)

    for status, names in roles.items():
        expect(page.locator(f'[data-count="{status}"]')).to_have_text(str(len(names)))
        expect(page.locator(f'[data-status="{status}"] [data-stage-total]')).to_have_text(str(len(names)))
    total = sum(int(value) for value in page.locator("[data-count]").all_text_contents())
    page.get_by_role("button", name="Archive & start fresh").click()
    expect(page.locator("[data-archive-summary]")).to_contain_text(f"{total} applications and")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Archive & start fresh")).to_be_focused()
    expect(page.locator("[data-dismiss-guide]")).to_be_hidden()
    page.locator("[data-guide] summary").press("Enter")
    expect(page.locator("[data-dismiss-guide]")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_pickers_include_older_bookmarks_and_load_more(page: Page) -> None:
    company = f"Older {uuid4().hex[:6]}"
    old = _api_application(page, company, "Archived systems engineer")
    for n in range(20):
        _api_application(page, company, f"Recent {n}")
    for path, selector in [("practice", "practice-application"), ("review", "guided-application")]:
        page.goto(f"{BASE_URL}/{path}?application={old['id']}")
        expect(page.get_by_test_id(selector)).to_have_value(old["id"])
        page.get_by_role("button", name="Load more applications").click()
        expect(page.locator("[data-picker-status]")).to_contain_text("more applications loaded")
        expect(page.get_by_test_id(selector).locator(f'option[value="{old["id"]}"]')).to_have_count(1)


def test_member_navigation_and_retry_from_cv_library_on_mobile(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.route("**/api/session", lambda route: route.fulfill(json={"role": "user", "access": "approved"}))
    page.route("**/api/cv-versions", lambda route: route.fulfill(status=503, json={"detail": "Try again"}),
               times=1)
    page.goto(f"{BASE_URL}/cvs")
    nav = page.get_by_role("navigation", name="Workspace navigation")
    expect(nav.get_by_role("link", name="CV Library")).to_have_attribute("aria-current", "page")
    expect(nav.get_by_role("link", name="Access")).to_have_count(0)
    expect(page.locator("[data-cv-empty]")).to_be_hidden()
    page.get_by_role("button", name="Retry").press("Enter")
    expect(page.locator("[data-loading-workspace]")).to_be_hidden()
    nav.get_by_role("link", name="History").press("Enter")
    expect(page.get_by_role("dialog", name="Past workspaces")).to_be_visible()
    page.keyboard.press("Escape")
    nav.get_by_role("link", name="Practice").press("Enter")
    expect(page.locator("[data-loading-workspace]")).to_be_hidden()
    expect(nav.get_by_role("link", name="Practice")).to_have_attribute("aria-current", "page")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
