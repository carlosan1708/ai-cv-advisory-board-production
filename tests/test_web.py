import pytest
from fastapi.testclient import TestClient

from advisory import web
from advisory.access import InMemoryAccessControl
from advisory.ai_audit import AiAuditEvent, InMemoryAiAuditRepository
from advisory.ingestion import JobDescriptionError
from advisory.web import app

client = TestClient(app)


def test_health() -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/api/health").json() == {"status": "ok"}


def test_home_explains_product_and_board() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Choose what you need today" in response.text
    assert "Free AI review" in response.text
    assert "Private workspace" in response.text
    assert "Choose your own 1–3 specialist advisory panel" in response.text
    assert "Shared $5 monthly AI pool" in response.text
    assert "Each approved member has a $10 monthly AI allowance" not in response.text
    assert 'href="/static/app.css?v=13"' in response.text


def test_tracker_page_has_board_funnel_and_fast_add() -> None:
    response = client.get("/tracker")
    assert response.status_code == 200
    assert "Application funnel" in response.text
    assert "data-board" in response.text
    assert "data-application-dialog" in response.text
    assert "data-cv-dialog" in response.text
    assert "Archive &amp; start fresh" in response.text
    assert "Past workspaces" in response.text
    assert "$10 per user" in response.text
    assert client.get("/dashboard").status_code == 200


def test_cv_library_page_is_a_first_class_workspace() -> None:
    response = client.get("/cvs")
    assert response.status_code == 200
    assert "Your CV library" in response.text
    assert "Review CV" in response.text
    assert "Edit as new version" in response.text


def test_tracker_api_creates_moves_and_isolates_application() -> None:
    web.career_repository.clear()
    created = client.post(
        "/api/applications",
        headers={"x-advisory-user": "alice"},
        json={"company": "Acme", "role": "AI Engineer", "status": "interested"},
    )
    assert created.status_code == 201
    application_id = created.json()["id"]
    moved = client.patch(
        f"/api/applications/{application_id}",
        headers={"x-advisory-user": "alice"},
        json={"status": "applied"},
    )
    assert moved.json()["status"] == "applied"
    assert len(client.get("/api/applications", headers={"x-advisory-user": "alice"}).json()) == 1
    assert client.get("/api/applications", headers={"x-advisory-user": "bob"}).json() == []
    denied = client.patch(
        f"/api/applications/{application_id}",
        headers={"x-advisory-user": "bob"},
        json={"status": "offer"},
    )
    assert denied.status_code == 404


def test_cv_version_upload_listing_download_and_attachment() -> None:
    web.career_repository.clear()
    headers = {"x-advisory-user": "alice"}
    uploaded = client.post(
        "/api/cv-versions",
        headers=headers,
        data={"label": "AI platform CV"},
        files={"cv_file": ("resume.txt", b"EXPERIENCE\nBuilt Python systems", "text/plain")},
    )
    assert uploaded.status_code == 201
    version = uploaded.json()
    assert "extracted_text" not in version
    assert client.get("/api/cv-versions", headers=headers).json()[0]["label"] == "AI platform CV"
    downloaded = client.get(f"/api/cv-versions/{version['id']}/download", headers=headers)
    assert downloaded.content.startswith(b"EXPERIENCE")
    assert (
        client.get(
            f"/api/cv-versions/{version['id']}/download", headers={"x-advisory-user": "bob"}
        ).status_code
        == 404
    )
    application = client.post(
        "/api/applications",
        headers=headers,
        json={"company": "Acme", "role": "Engineer", "cv_version_id": version["id"]},
    )
    assert application.status_code == 201
    assert application.json()["cv_version_id"] == version["id"]


def test_cv_can_be_reviewed_and_revised_without_an_application() -> None:
    web.career_repository.clear()
    headers = {"x-advisory-user": "cv-owner"}
    original = client.post(
        "/api/cv-versions",
        headers=headers,
        data={"label": "General CV"},
        files={
            "cv_file": (
                "resume.txt",
                b"EXPERIENCE\nBuilt Python systems\nSKILLS\nPython",
                "text/plain",
            )
        },
    ).json()
    detail = client.get(f"/api/cv-versions/{original['id']}", headers=headers)
    assert "Built Python systems" in detail.json()["extracted_text"]
    review = client.post(f"/api/cv-versions/{original['id']}/ai-review", headers=headers)
    assert review.status_code == 200
    assert review.json()["review"]["quality_score"] > 0
    revised = client.post(
        f"/api/cv-versions/{original['id']}/revisions",
        headers=headers,
        data={
            "label": "General CV revised",
            "cv_text": "EXPERIENCE\nBuilt Python systems for 50 teams\nSKILLS\nPython",
        },
    )
    assert revised.status_code == 201
    assert revised.json()["parent_version_id"] == original["id"]
    assert len(client.get("/api/cv-versions", headers=headers).json()) == 2


def test_workspace_archive_api_is_read_only_owner_scoped_and_preserves_cv() -> None:
    web.career_repository.clear()
    headers = {"x-advisory-user": "archive-owner"}
    other_headers = {"x-advisory-user": "other-owner"}
    version = client.post(
        "/api/cv-versions",
        headers=headers,
        data={"label": "Platform CV"},
        files={"cv_file": ("resume.txt", b"EXPERIENCE\nBuilt systems", "text/plain")},
    ).json()
    application = client.post(
        "/api/applications",
        headers=headers,
        json={"company": "Acme", "role": "Staff Engineer", "cv_version_id": version["id"]},
    ).json()
    archived = client.post(
        "/api/workspace-archives", headers=headers, json={"label": "August search"}
    )
    assert archived.status_code == 201
    archive = archived.json()
    assert (archive["application_count"], archive["cv_version_count"]) == (1, 1)
    assert client.get("/api/applications", headers=headers).json() == []
    assert client.get("/api/cv-versions", headers=headers).json() == []
    assert client.patch(
        f"/api/applications/{application['id']}", headers=headers, json={"status": "offer"}
    ).status_code == 404
    assert client.get("/api/workspace-archives", headers=other_headers).json() == []
    assert client.get(
        f"/api/workspace-archives/{archive['id']}", headers=other_headers
    ).status_code == 404

    detail = client.get(f"/api/workspace-archives/{archive['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["applications"][0]["id"] == application["id"]
    assert detail.json()["applications"][0]["cv_version_id"] == version["id"]
    assert detail.json()["cv_versions"][0]["label"] == "Platform CV"
    assert "extracted_text" not in detail.json()["cv_versions"][0]
    download_url = (
        f"/api/workspace-archives/{archive['id']}/cv-versions/{version['id']}/download"
    )
    assert client.get(download_url, headers=headers).content.startswith(b"EXPERIENCE")
    assert client.get(download_url, headers=other_headers).status_code == 404

    current = client.post(
        "/api/applications", headers=headers, json={"company": "Current", "role": "New role"}
    ).json()
    client.get(f"/api/workspace-archives/{archive['id']}", headers=headers)
    assert client.get("/api/applications", headers=headers).json()[0]["id"] == current["id"]


def test_member_and_free_ai_pools_have_hard_limits() -> None:
    payload = client.get("/api/ai/budget", headers={"x-advisory-user": "alice"}).json()
    assert payload["limit_micro_usd"] == 10_000_000
    assert payload["remaining_micro_usd"] <= payload["limit_micro_usd"]
    free_payload = client.get("/api/free-ai/budget").json()
    assert free_payload["limit_micro_usd"] == 5_000_000
    assert free_payload["remaining_micro_usd"] <= free_payload["limit_micro_usd"]


def test_admin_page_and_development_session() -> None:
    page = client.get("/admin")
    assert page.status_code == 200
    assert "Know what the app is doing" in page.text
    assert "Recent AI reviews" in page.text
    session = client.get("/api/session").json()
    assert session == {"email": "example@test.com", "access": "approved", "role": "admin"}


def test_admin_usage_is_private_and_exposes_only_operational_review_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audits = InMemoryAiAuditRepository()
    audits.record(
        AiAuditEvent.new(
            owner_id="anonymous-free-tier",
            access_tier="anonymous",
            review_type="job_match",
            status="ai",
            model="gpt-6-luna",
            advisor_ids=["recruiter", "hiring_manager", "technical"],
            score=71,
            input_tokens=200,
            output_tokens=80,
            actual_micro_usd=260,
            duration_ms=420,
        )
    )
    monkeypatch.setattr(web, "ai_audit_repository", audits)

    response = client.get("/api/admin/usage")
    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["limit_micro_usd"] == 50_000_000
    assert payload["free"]["limit_micro_usd"] == 5_000_000
    assert payload["recent_reviews"][0]["owner_label"] == "Anonymous free review"
    assert payload["recent_reviews"][0]["score"] == 71
    assert "owner_id" not in payload["recent_reviews"][0]
    serialized = response.text.casefold()
    assert "cv_text" not in serialized
    assert "job_text" not in serialized
    assert "generated prose are not stored" in serialized


def test_non_admin_cannot_read_ai_usage() -> None:
    response = client.get(
        "/api/admin/usage",
        headers={"x-advisory-user": "alice", "x-advisory-email": "example+alice@test.com"},
    )
    assert response.status_code == 403


def test_login_creates_http_only_navigation_session_and_logout_clears_it() -> None:
    login = client.post("/api/session/login", json={"credential": "development-token"})
    assert login.status_code == 200
    assert "advisory_session=" in login.headers["set-cookie"]
    assert "HttpOnly" in login.headers["set-cookie"]
    logout = client.post("/api/session/logout")
    assert logout.status_code == 204
    assert "advisory_session=" in logout.headers["set-cookie"]


def test_security_headers_and_private_api_cache_policy() -> None:
    page = client.get("/")
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["x-frame-options"] == "DENY"
    assert "camera=()" in page.headers["permissions-policy"]
    session = client.get("/api/session")
    assert session.headers["cache-control"] == "no-store"


def test_cross_site_mutations_are_blocked() -> None:
    blocked = client.post(
        "/api/session/login",
        json={"credential": "development-token"},
        headers={"origin": "https://attacker.example", "sec-fetch-site": "cross-site"},
    )
    assert blocked.status_code == 403
    assert blocked.json() == {"detail": "Cross-site request blocked"}

    allowed = client.post(
        "/api/session/login",
        json={"credential": "development-token"},
        headers={"origin": "http://testserver", "sec-fetch-site": "same-origin"},
    )
    assert allowed.status_code == 200


def test_non_admin_cannot_list_access_records() -> None:
    response = client.get(
        "/api/admin/access",
        headers={"x-advisory-user": "alice", "x-advisory-email": "example+alice@test.com"},
    )
    assert response.status_code == 403


def test_application_ai_review_requires_cv_and_job_then_persists_summary() -> None:
    web.career_repository.clear()
    headers = {"x-advisory-user": "ai-user"}
    no_cv = client.post(
        "/api/applications",
        headers=headers,
        json={"company": "Acme", "role": "Engineer"},
    ).json()
    assert client.post(f"/api/applications/{no_cv['id']}/ai-review", headers=headers).status_code == 422
    version = client.post(
        "/api/cv-versions",
        headers=headers,
        data={"label": "AI CV"},
        files={"cv_file": ("resume.txt", b"EXPERIENCE\nBuilt Python services", "text/plain")},
    ).json()
    application = client.post(
        "/api/applications",
        headers=headers,
        json={"company": "Acme", "role": "Engineer", "cv_version_id": version["id"]},
    ).json()
    missing_job = client.post(f"/api/applications/{application['id']}/ai-review", headers=headers)
    assert missing_job.status_code == 422
    reviewed = client.post(
        f"/api/applications/{application['id']}/ai-review",
        headers=headers,
        data={"job_text": "Python platform services"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review"]["fit_score"] > 0
    stored = client.get("/api/applications", headers=headers).json()[0]
    assert stored["ai_summary"]


def test_workspace_starts_four_stage_advisory_board_review() -> None:
    response = client.get("/workspace")
    assert response.status_code == 200
    assert "Upload the CV you want reviewed" in response.text
    assert 'type="file"' in response.text
    assert "Public job link" in response.text
    assert "Paste CV text instead" in response.text
    assert "CV" in response.text
    assert "Job" in response.text
    assert "Board" in response.text
    assert "Report" in response.text
    assert "Assemble your advisory board" in response.text
    assert "Panel composition" in response.text
    assert "Technical Recruiter" in response.text
    assert "Hiring Manager" in response.text
    assert "Technical Reviewer" in response.text
    assert "Technical Recruiter" in response.text
    assert 'data-advisor-preset="recruiter,hiring_manager,technical"' in response.text
    assert response.text.count("data-advisor-option checked") == 3
    assert 'src="/static/app.js?v=11"' in response.text
    assert 'enctype="multipart/form-data"' in response.text


def test_stylesheet_is_served_as_css() -> None:
    response = client.get("/static/app.css")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")
    assert "--canvas: #f7f7f4" in response.text
    assert "--brand: #176b5b" in response.text
    assert "--plum" not in response.text


def test_workspace_script_includes_guidance_and_export() -> None:
    response = client.get("/static/app.js")
    assert response.status_code == 200
    assert "showStep" in response.text
    assert "maximumFileSize" in response.text
    assert "validateTarget" in response.text
    assert "renderAdvisorSelection" in response.text
    assert "showAnalysisProgress" in response.text
    assert "data-char-count" in response.text
    assert "data-download-json" in response.text


def test_demo_renders_complete_board_finding() -> None:
    response = client.post("/demo")
    assert response.status_code == 200
    assert 'data-testid="results"' in response.text
    assert "At a glance" in response.text
    assert "How the rule-based evidence score is calculated" in response.text
    assert "Your panel, one decision" in response.text
    assert "Board confidence" not in response.text
    assert response.text.count('data-testid="score"') == 1
    assert "Safe, high-impact edits" in response.text
    assert "Questions to prepare" in response.text
    assert "Priority requirement evidence" in response.text
    assert "commercial ATS" in response.text
    assert 'data-testid="download-json-button"' in response.text


def test_result_wording_changes_for_weak_match() -> None:
    response = client.post(
        "/analyze",
        data={
            "cv_text": "EXPERIENCE\nMaintained internal documentation",
            "job_text": "Kubernetes Terraform Python distributed systems leadership",
            "advisor_ids": "recruiter,hiring_manager,technical",
        },
    )
    assert response.status_code == 200
    assert "asks for evidence the CV does not yet show" in response.text


def test_uploaded_cv_and_job_url_complete_review(monkeypatch: pytest.MonkeyPatch) -> None:
    requested_urls: list[str] = []

    class FakeFetcher:
        def fetch(self, url: str) -> str:
            requested_urls.append(url)
            return "Python Kubernetes platform leadership"

    monkeypatch.setattr(web, "job_description_fetcher", lambda: FakeFetcher())
    response = client.post(
        "/analyze",
        data={
            "job_url": "https://jobs.example/platform-engineer",
            "advisor_ids": "recruiter,hiring_manager,technical",
        },
        files={
            "cv_file": (
                "Carlos-resume.txt",
                b"EXPERIENCE\nBuilt Python platforms\nSKILLS\nPython\nEDUCATION\nComputer Science",
                "text/plain",
            )
        },
    )
    assert response.status_code == 200
    assert 'data-testid="results"' in response.text
    assert requested_urls == ["https://jobs.example/platform-engineer"]


def test_selected_advisors_reach_one_bounded_board_call(monkeypatch: pytest.MonkeyPatch) -> None:
    selected: list[str] = []

    class FakeBoardService:
        def review(
            self, owner_id: str, cv_text: str, job_text: str, advisor_ids: list[str]
        ) -> web.EvidenceReview:
            assert owner_id == "anonymous-free-tier"
            assert cv_text.startswith("EXPERIENCE")
            assert job_text == "Python platform leadership"
            selected.extend(advisor_ids)
            return web.DeterministicAiReviewer().review(cv_text, job_text, advisor_ids)[0]

    monkeypatch.setattr(web, "free_ai_service", lambda: FakeBoardService())
    monkeypatch.setattr(web, "_enforce_ai_rate", lambda *_: None)
    response = client.post(
        "/analyze",
        data={
            "cv_text": "EXPERIENCE\nBuilt Python platforms",
            "job_text": "Python platform leadership",
            "advisor_ids": "executive,impact,unknown,executive",
        },
    )
    assert response.status_code == 200
    assert selected == ["executive", "impact"]
    assert "Executive Story Editor" in response.text
    assert "Impact &amp; ROI Reviewer" in response.text


def test_provider_failure_keeps_canonical_result_first(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenBoardService:
        def review(self, *_: object) -> web.EvidenceReview:
            raise RuntimeError("provider unavailable")

    monkeypatch.setattr(web, "free_ai_service", lambda: BrokenBoardService())
    monkeypatch.setattr(web, "_enforce_ai_rate", lambda *_: None)
    response = client.post(
        "/analyze",
        data={
            "cv_text": "EXPERIENCE\nBuilt Python platforms",
            "job_text": "Python Kubernetes platform leadership",
            "advisor_ids": "recruiter,hiring_manager,technical",
        },
    )
    assert response.status_code == 200
    assert "AI panel unavailable for this run" in response.text
    assert 'data-testid="ai-review-result"' not in response.text
    assert "Board confidence" not in response.text
    assert response.text.count('data-testid="score"') == 1
    assert response.text.index("At a glance") < response.text.index("AI panel unavailable for this run")


def test_board_composition_is_required_server_side(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    class UnexpectedBoardService:
        def review(self, *_: object) -> web.EvidenceReview:
            nonlocal called
            called = True
            raise AssertionError("AI must not run without a selected panel")

    monkeypatch.setattr(web, "free_ai_service", lambda: UnexpectedBoardService())
    response = client.post(
        "/analyze",
        data={
            "cv_text": "EXPERIENCE\nBuilt Python platforms",
            "job_text": "Python platform leadership",
            "advisor_ids": "",
        },
    )
    assert response.status_code == 422
    assert "Choose at least one specialist for your advisory board" in response.text
    assert "No specialists selected yet" in response.text
    assert called is False


def test_manual_job_description_takes_precedence_over_url(monkeypatch: pytest.MonkeyPatch) -> None:
    class UnexpectedFetcher:
        def fetch(self, _: str) -> str:
            raise AssertionError("URL must not be fetched when manual text is present")

    monkeypatch.setattr(web, "job_description_fetcher", lambda: UnexpectedFetcher())
    response = client.post(
        "/analyze",
        data={
            "cv_text": "EXPERIENCE\nBuilt Python services",
            "job_url": "https://jobs.example/role",
            "job_text": "Python backend engineering",
            "advisor_ids": "recruiter,hiring_manager,technical",
        },
    )
    assert response.status_code == 200
    assert 'data-testid="results"' in response.text


def test_bad_upload_returns_to_cv_stage() -> None:
    response = client.post(
        "/analyze",
        data={"job_url": "https://jobs.example/role"},
        files={"cv_file": ("resume.docx", b"not supported", "application/octet-stream")},
    )
    assert response.status_code == 422
    assert "That file type is not supported" in response.text
    assert 'class="review-panel visible" data-step-panel="1"' in response.text
    assert 'class="review-panel " data-step-panel="2"' in response.text
    assert "Upload the CV you want reviewed" in response.text


def test_job_url_error_preserves_cv_and_opens_manual_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    class BlockedFetcher:
        def fetch(self, _: str) -> str:
            raise JobDescriptionError("The job site blocked the request. Paste the description instead.")

    monkeypatch.setattr(web, "job_description_fetcher", lambda: BlockedFetcher())
    response = client.post(
        "/analyze",
        data={"job_url": "https://jobs.example/blocked"},
        files={
            "cv_file": (
                "resume.txt",
                b"EXPERIENCE\nBuilt <platform> systems",
                "text/plain",
            )
        },
    )
    assert response.status_code == 422
    assert "Paste the description instead" in response.text
    assert "CV ready" in response.text
    assert "resume.txt" in response.text
    assert "Built &lt;platform&gt; systems" in response.text
    assert "data-job-fallback open" in response.text


def test_user_evidence_is_html_escaped() -> None:
    response = client.post(
        "/analyze",
        data={
            "cv_text": "EXPERIENCE\nPython <script>alert(1)</script>",
            "job_text": "Python",
            "advisor_ids": "recruiter,hiring_manager,technical",
        },
    )
    assert response.status_code == 200
    assert "<script>alert(1)</script>" not in response.text
    assert "Python &lt;script&gt;alert(1)&lt;/script&gt;" in response.text


def test_api_contract() -> None:
    response = client.post("/api/assessments", data={"cv_text": "EXPERIENCE Python", "job_text": "Python"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["run_id"]) == 32
    assert body["assessment"]["schema_version"] == "1.0"


def test_api_rejects_blank_input() -> None:
    response = client.post("/api/assessments", data={"cv_text": " ", "job_text": "Python"})
    assert response.status_code == 422


def test_application_can_be_edited_and_deleted_by_owner_only() -> None:
    web.career_repository.clear()
    headers = {"x-advisory-user": "alice"}
    created = client.post(
        "/api/applications", headers=headers, json={"company": "Acme", "role": "AI Engineer"}
    )
    application_id = created.json()["id"]
    edited = client.patch(
        f"/api/applications/{application_id}",
        headers=headers,
        json={"notes": "Recruiter call booked", "next_action_due": "2026-11-20", "applied_date": None},
    )
    assert edited.status_code == 200
    assert edited.json()["next_action_due"] == "2026-11-20"
    other_user = {"x-advisory-user": "bob"}
    assert client.delete(f"/api/applications/{application_id}", headers=other_user).status_code == 404
    assert client.delete(f"/api/applications/{application_id}", headers=headers).status_code == 204
    assert client.get("/api/applications", headers=headers).json() == []


def test_production_refuses_development_identity() -> None:
    from pydantic import ValidationError

    from advisory.settings import Settings

    with pytest.raises(ValidationError):
        Settings(environment="production", auth_mode="development", openai_api_key="sk-test")
    with pytest.raises(ValidationError):
        Settings(environment="production", auth_mode="google", openai_api_key="")
    valid = Settings(environment="production", auth_mode="google", openai_api_key="sk-test")
    assert valid.auth_mode == "google"


def _text_pdf(lines: list[str]) -> bytes:
    """Build a tiny valid one-page PDF so upload tests exercise real PDF parsing."""
    stream = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({line}) Tj T*" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body = "%PDF-1.4\n"
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{obj}\nendobj\n"
    xref = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    body += "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    body += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return body.encode("latin-1")


def test_job_description_pdf_is_stored_and_used_for_review() -> None:
    web.career_repository.clear()
    headers = {"x-advisory-user": "jd-user"}
    version = client.post(
        "/api/cv-versions",
        headers=headers,
        data={"label": "CV"},
        files={"cv_file": ("resume.txt", b"EXPERIENCE\nBuilt Python services on Kubernetes", "text/plain")},
    ).json()
    application = client.post(
        "/api/applications",
        headers=headers,
        json={"company": "Acme", "role": "Engineer", "cv_version_id": version["id"]},
    ).json()
    pdf = _text_pdf(["Platform Engineer", "Requirements: Python and Kubernetes"])
    uploaded = client.post(
        f"/api/applications/{application['id']}/job-description",
        headers=headers,
        files={"job_file": ("posting.pdf", pdf, "application/pdf")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["job_description_filename"] == "posting.pdf"
    assert "job_description" not in uploaded.json()
    listed = client.get("/api/applications", headers=headers).json()[0]
    assert listed["job_description_filename"] == "posting.pdf"
    assert "job_description" not in listed
    stored = web.career_repository.get_application("jd-user", application["id"])
    assert "Kubernetes" in stored.job_description

    reviewed = client.post(f"/api/applications/{application['id']}/ai-review", headers=headers)
    assert reviewed.status_code == 200
    assert any("kubernetes" in item.lower() for item in reviewed.json()["review"]["supported_strengths"])

    removed = client.delete(f"/api/applications/{application['id']}/job-description", headers=headers)
    assert removed.json()["job_description_filename"] == ""
    assert client.post(f"/api/applications/{application['id']}/ai-review", headers=headers).status_code == 422


def test_job_description_upload_rejects_bad_files_and_other_owners() -> None:
    web.career_repository.clear()
    headers = {"x-advisory-user": "jd-owner"}
    application = client.post(
        "/api/applications", headers=headers, json={"company": "Acme", "role": "Engineer"}
    ).json()
    url = f"/api/applications/{application['id']}/job-description"
    wrong_type = client.post(url, headers=headers, files={"job_file": ("job.docx", b"PK", "application/zip")})
    assert wrong_type.status_code == 422
    assert "job description" in wrong_type.json()["detail"]
    other = client.post(
        url,
        headers={"x-advisory-user": "intruder"},
        files={"job_file": ("job.txt", b"Python role", "text/plain")},
    )
    assert other.status_code == 404
    assert client.delete(url, headers={"x-advisory-user": "intruder"}).status_code == 404


def test_free_review_uses_low_cost_model_and_members_use_stronger_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    free = web.free_ai_service()
    member = web.member_ai_service()
    # Locally the OpenAI mock runs, so the metered model is labelled as the mock of the real one.
    assert free.pricing.model == "mock:" + web.settings.free_openai_model == "mock:gpt-6-luna"
    assert member.pricing.model == "mock:" + web.settings.openai_model == "mock:gpt-6.1-terra"
    assert free.maximum_cost < member.maximum_cost

    created: list[str] = []

    def fake_client(model: str) -> str:
        created.append(model)
        return model

    monkeypatch.setattr(web.settings, "ai_provider", "openai")
    monkeypatch.setattr(web, "openai_client", fake_client)
    monkeypatch.setattr(web, "OpenAiReviewer", lambda client: client)
    assert web.ai_reviewer(free_tier=True) == "gpt-6-luna"
    assert web.ai_reviewer() == "gpt-6.1-terra"
    assert created == ["gpt-6-luna", "gpt-6.1-terra"]

def test_page_api_preserves_full_list_and_reports_unfiltered_totals() -> None:
    headers = {"x-advisory-user": "page-api"}
    web.career_repository.clear()
    for index in range(21):
        response = client.post(
            "/api/applications", headers=headers, json={"role": str(index), "company": "X"}
        )
        assert response.status_code == 201
    first = client.get("/api/applications/page", headers=headers).json()
    assert len(first["items"]) == 20
    assert "owner_id" not in first["items"][0]
    params = {"cursor": first["next_cursor"]}
    assert client.get("/api/applications/page", headers=headers, params=params).json()["next_cursor"] is None
    totals = client.get("/api/applications/totals", headers=headers).json()
    assert totals == {"interested": 21, "applied": 0, "interviewing": 0, "offer": 0, "closed": 0}
    assert len(client.get("/api/applications", headers=headers).json()) == 21
    assert client.get("/api/applications/page?status=offer", headers=headers).json()["items"] == []
    denied = client.get("/api/applications/page", headers={"x-advisory-user": "other"}, params=params)
    assert denied.status_code == 422


@pytest.mark.parametrize("query", ["limit=0", "limit=51", "limit=no", "status=unknown", "cursor=%25",
                                   "cursor=", "cursor=e30="])
def test_page_api_rejects_invalid_queries(query: str) -> None:
    assert client.get(f"/api/applications/page?{query}").status_code == 422


@pytest.mark.parametrize("path", ["/tracker", "/dashboard", "/applications/bookmark", "/review",
                                  "/practice", "/cvs", "/admin"])
def test_private_pages_share_accessible_navigation(path: str) -> None:
    html = client.get(path).text
    nav = html.split('aria-label="Workspace navigation">')[1].split("</nav>")[0]
    assert nav.count("aria-current=") == 1
    for destination in ["/dashboard", "/review", "/practice", "/cvs", "/dashboard#history", "/admin"]:
        assert f'href="{destination}"' in nav
    assert 'data-admin-link hidden' in nav
    assert 'href="#main-content"' in html


@pytest.mark.parametrize("endpoint", ["page", "totals"])
def test_application_paging_requires_workspace_approval(monkeypatch, endpoint: str) -> None:
    monkeypatch.setattr(web, "access_control", InMemoryAccessControl(set()))
    response = client.get(f"/api/applications/{endpoint}", headers={"x-advisory-user": "pending"})
    assert response.status_code == 403
