import pytest
from fastapi.testclient import TestClient

from advisory import web
from advisory.ai import OpenAiCvReviewer, OpenAiReviewer
from advisory.ingestion import JobDescriptionError
from advisory.interview import InterviewAnswer, OpenAiCvInterviewer
from advisory.job_preview import OpenAiJobIdentifier
from advisory.mocks import MockJobDescriptionFetcher, MockOpenAiStructuredClient
from advisory.practice import OpenAiCardGenerator
from advisory.settings import Settings

CV = (
    "Alex Morgan\nEXPERIENCE\nSenior Engineer 2020-Present\n"
    "- Built Python APIs on Google Cloud serving 2M requests per day.\n"
    "- Led a team of 4 engineers.\nSKILLS\nPython, SQL, Docker\nEDUCATION\nBSc Computer Science"
)
JOB = "Senior Data Engineer at Acme\nRequirements: Python, SQL, Spark, Airflow, leadership."
client = TestClient(web.app)


def test_mock_openai_client_answers_every_real_prompt_without_network() -> None:
    mock = MockOpenAiStructuredClient("gpt-6.1-terra")
    assert mock.model == "mock:gpt-6.1-terra"

    review, input_tokens, output_tokens = OpenAiReviewer(mock).review(CV, JOB, ["recruiter", "technical"])  # type: ignore[arg-type]
    assert [item.advisor_id for item in review.advisor_findings] == ["recruiter", "technical"]
    assert 0 <= review.fit_score <= 100
    assert input_tokens > 0 and output_tokens > 0

    cv_review, _, _ = OpenAiCvReviewer(mock).review(CV)  # type: ignore[arg-type]
    assert cv_review.summary

    interviewer = OpenAiCvInterviewer(mock)  # type: ignore[arg-type]
    questions, _, _ = interviewer.questions(CV, JOB)
    assert questions.questions
    answer = InterviewAnswer(question=questions.questions[0].question, answer="Ran Spark jobs on 3 TB daily.")
    draft, _, _ = interviewer.draft(CV, JOB, [answer])
    assert "Ran Spark jobs on 3 TB daily." in draft.cv_text

    generator = OpenAiCardGenerator(mock)  # type: ignore[arg-type]
    deck, _, _ = generator.generate(CV, JOB, 1, 3, [])
    assert 1 <= len(deck.cards) <= 3
    again, _, _ = generator.generate(CV, JOB, 1, 3, [deck.cards[0].question])
    assert deck.cards[0].question not in [card.question for card in again.cards]

    identity, _, _ = OpenAiJobIdentifier(mock).identify(JOB)  # type: ignore[arg-type]
    assert (identity.role, identity.company) == ("Senior Data Engineer", "Acme")

    assert mock.calls == [
        "evidence_review",
        "cv_review",
        "cv_interview_questions",
        "cv_draft",
        "practice_cards",
        "practice_cards",
        "job_identity",
    ]
    with pytest.raises(ValueError, match="no answer"):
        mock.complete(instructions="", documents="", schema_name="unknown", schema={})


def test_mock_job_fetcher_builds_a_posting_from_the_link() -> None:
    fetcher = MockJobDescriptionFetcher()
    page = fetcher.fetch_page("https://boards.greenhouse.io/fabrikam/jobs/senior-data-scientist-4815")
    assert (page.role, page.company) == ("Senior Data Scientist", "Fabrikam")
    assert "PyTorch" in page.text and "Mock posting" in page.text
    company_site = fetcher.fetch_page("https://careers.contoso.example/jobs/ml-platform-engineer")
    assert (company_site.role, company_site.company) == ("ML Platform Engineer", "Contoso")
    assert fetcher.fetch("https://acme.example/careers").startswith("Software Engineer\nAcme")
    with pytest.raises(JobDescriptionError, match="blocked"):
        fetcher.fetch_page("https://blocked.example/jobs/anything")
    with pytest.raises(JobDescriptionError, match="HTTPS"):
        fetcher.fetch_page("http://acme.example/jobs/engineer")


def test_settings_pick_mocks_locally_and_refuse_them_in_production() -> None:
    local = Settings()
    assert (local.ai_provider, local.job_fetcher, local.test_account_email) == (
        "mock",
        "mock",
        "example@test.com",
    )
    assert Settings(ai_provider="rules").ai_provider == "rules"
    production = {"environment": "production", "auth_mode": "google", "openai_api_key": "sk-test"}
    real = Settings(**production)
    assert (real.ai_provider, real.job_fetcher) == ("openai", "live")
    for override in ({"ai_provider": "mock"}, {"job_fetcher": "mock"}, {"seed_demo_data": True}):
        with pytest.raises(ValueError, match="Production must use"):
            Settings(**production, **override)


def test_seeded_test_account_has_a_cv_and_applications_once() -> None:
    owner = "seed-check"
    web.seed_demo_workspace(owner)
    web.seed_demo_workspace(owner)
    versions = web.career_repository.list_cv_versions(owner)
    applications = web.career_repository.list_applications(owner)
    assert len(versions) == 1
    assert sorted(item.company for item in applications) == ["Contoso", "Fabrikam", "Northwind AI"]
    assert all(item.cv_version_id == versions[0].id for item in applications)


def test_board_review_runs_offline_through_the_openai_mock_and_a_mocked_job_link() -> None:
    headers = {"x-advisory-user": "mock-review"}
    version = client.post(
        "/api/cv-versions",
        headers=headers,
        data={"label": "Mock CV"},
        files={"cv_file": ("cv.txt", CV.encode(), "text/plain")},
    ).json()
    application = client.post(
        "/api/applications",
        headers=headers,
        json={
            "company": "Fabrikam",
            "role": "Data Scientist",
            "cv_version_id": version["id"],
            "job_url": "https://boards.greenhouse.io/fabrikam/jobs/data-scientist",
        },
    ).json()
    result = client.post(
        f"/api/applications/{application['id']}/board-review",
        headers=headers,
        data={"advisor_ids": "recruiter"},
    )
    assert result.status_code == 200
    report = result.json()["board_review"]
    assert report["model"] == "mock:gpt-6.1-terra"
    assert report["degraded"] is False
    preview = client.post(
        "/api/job-preview", headers=headers, data={"job_url": "https://acme.example/jobs/qa-engineer"}
    )
    assert preview.json()["role"] == "QA Engineer"
