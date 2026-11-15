"""Offline stand-ins for every external service, used for local runs and tests.

- ``MockOpenAiStructuredClient`` replaces the OpenAI API. The real OpenAI reviewer, interviewer, card
  generator, and job identifier still build their prompts and validate the JSON they get back; only the
  network call is replaced, with answers produced by the rule-based engines.
- ``MockJobDescriptionFetcher`` replaces downloading a job page. It builds a realistic posting from the URL.
- Google sign-in, Firestore, and Cloud Storage already have in-memory/development versions
  (``IdentityVerifier`` development mode and the ``InMemory*`` repositories).
"""

from __future__ import annotations

import re
import time
from typing import cast
from urllib.parse import urlsplit

from advisory.ai import DeterministicAiReviewer, DeterministicCvReviewer
from advisory.ingestion import JobDescriptionError, JobPage
from advisory.interview import DeterministicCvInterviewer, InterviewAnswer
from advisory.job_preview import HeuristicJobIdentifier
from advisory.practice import DeterministicCardGenerator, Difficulty

MOCK_MODEL_PREFIX = "mock:"


def _tag(documents: str, name: str) -> str:
    match = re.search(rf"<{name}>\n?(.*?)\n?</{name}>", documents, re.DOTALL)
    return match.group(1) if match else ""


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class MockOpenAiStructuredClient:
    """Drop-in replacement for ``OpenAiStructuredClient.complete`` that never touches the network."""

    def __init__(self, model: str, *, latency_seconds: float = 0.0) -> None:
        self.model = f"{MOCK_MODEL_PREFIX}{model}"
        self.latency_seconds = latency_seconds
        self.calls: list[str] = []

    def complete(
        self,
        *,
        instructions: str,
        documents: str,
        schema_name: str,
        schema: dict[str, object],
        max_output_tokens: int | None = None,
    ) -> tuple[str, int, int]:
        del schema, max_output_tokens
        self.calls.append(schema_name)
        if self.latency_seconds:
            time.sleep(self.latency_seconds)
        content = self._answer(schema_name, instructions, documents)
        return content, _estimate_tokens(instructions + documents), _estimate_tokens(content)

    def _answer(self, schema_name: str, instructions: str, documents: str) -> str:
        cv, job = _tag(documents, "cv"), _tag(documents, "job_description")
        if schema_name == "evidence_review":
            advisor_ids = re.findall(r"^- ([a-z_]+): ", instructions, re.MULTILINE)
            review, _, _ = DeterministicAiReviewer().review(cv, job, advisor_ids or None)
            return review.model_dump_json()
        if schema_name == "cv_review":
            return DeterministicCvReviewer().review(cv)[0].model_dump_json()
        if schema_name == "cv_interview_questions":
            return DeterministicCvInterviewer().questions(cv, job)[0].model_dump_json()
        if schema_name == "cv_draft":
            pairs = re.findall(r"<question>(.*?)</question>\s*<answer>(.*?)</answer>", documents, re.DOTALL)
            answers = [InterviewAnswer(question=question, answer=answer) for question, answer in pairs]
            return DeterministicCvInterviewer().draft(cv, job, answers)[0].model_dump_json()
        if schema_name == "practice_cards":
            difficulty = int(re.search(r"difficulty (\d) of 3", instructions).group(1))  # type: ignore[union-attr]
            count = int(re.search(r"Write (\d+) new cards", instructions).group(1))  # type: ignore[union-attr]
            avoid_block = instructions.split("existing questions:", 1)[-1].split(
                "\nWrite in the language", 1
            )[0]
            avoid = [
                line[2:]
                for line in avoid_block.splitlines()
                if line.startswith("- ") and line != "- (none yet)"
            ]
            deck, _, _ = DeterministicCardGenerator().generate(
                cv, job, cast(Difficulty, difficulty), count, avoid
            )
            return deck.model_dump_json()
        if schema_name == "job_identity":
            return HeuristicJobIdentifier().identify(job)[0].model_dump_json()
        raise ValueError(f"The OpenAI mock has no answer for schema {schema_name!r}")


# Hosts that list jobs for many companies: the company is the first path segment instead.
_JOB_BOARDS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workable.com",
    "myworkdayjobs.com",
    "smartrecruiters.com",
)
_GENERIC_LABELS = {"www", "jobs", "careers", "career", "boards", "apply", "job-boards", "hire"}
# First match wins, so the more specific ML group comes before the data group.
_SKILLS = [
    (
        ("ml", "ai", "machine", "learning", "llm", "scientist"),
        ["Python", "PyTorch", "LLMs", "RAG", "MLOps", "Kubernetes"],
    ),
    (("data", "analytics", "analyst"), ["Python", "SQL", "Spark", "Airflow", "dbt", "data modeling"]),
    (("frontend", "front-end", "react", "web"), ["TypeScript", "React", "accessibility", "CSS", "testing"]),
    (
        ("platform", "devops", "sre", "infrastructure", "cloud"),
        ["Kubernetes", "Terraform", "Google Cloud", "observability", "CI/CD"],
    ),
]
_DEFAULT_SKILLS = ["Python", "REST APIs", "SQL", "Docker", "CI/CD", "code review"]


def _title(words: str) -> str:
    small = {"and", "of", "for", "the", "in", "at"}
    out = []
    for index, word in enumerate(words.split()):
        upper = word.upper()
        if upper in {"AI", "ML", "LLM", "SRE", "QA", "UX", "UI", "II", "III"}:
            out.append(upper)
        elif index and word in small:
            out.append(word)
        else:
            out.append(word.capitalize())
    return " ".join(out)


class MockJobDescriptionFetcher:
    """Builds a believable job posting from the URL instead of downloading it.

    Use a host containing ``blocked`` (for example ``https://blocked.example/jobs/x``) to try the
    "site could not be read" path.
    """

    def fetch(self, raw_url: str, **_: object) -> str:
        return self.fetch_page(raw_url).text

    def fetch_page(self, raw_url: str, **_: object) -> JobPage:
        parts = urlsplit(raw_url.strip())
        if parts.scheme != "https" or not parts.hostname:
            raise JobDescriptionError("Use a complete HTTPS job URL.")
        host = parts.hostname.casefold()
        if "blocked" in host:
            raise JobDescriptionError("This job site blocked automated reading (mock).")
        segments = [segment for segment in parts.path.split("/") if segment]
        if host.endswith(_JOB_BOARDS) and segments:
            company = _title(segments[0].replace("-", " "))
        else:
            labels = [label for label in host.split(".") if label not in _GENERIC_LABELS]
            company = _title((labels[0] if labels else host).replace("-", " "))
        slug = next(
            (segment for segment in reversed(segments) if re.search(r"[a-z]{3}", segment, re.IGNORECASE)),
            "",
        )
        words = re.sub(r"[-_+]+", " ", re.sub(r"\.\w+$", "", slug))
        words = " ".join(word for word in words.split() if not re.fullmatch(r"\d+|[0-9a-f]{6,}", word))
        role = (
            _title(words)
            if words and words.casefold() not in {"jobs", "careers", "job"}
            else "Software Engineer"
        )
        lowered = role.casefold().split()
        skills = next(
            (items for keys, items in _SKILLS if any(key in lowered for key in keys)), _DEFAULT_SKILLS
        )
        text = (
            f"{role}\n{company}\n\n"
            f"About {company}\n{company} builds products used by teams around the world.\n\n"
            "What you will do\n"
            f"- Own {role.casefold()} work from design to production.\n"
            "- Work with product and engineering partners to ship measurable improvements.\n"
            "- Mentor teammates and improve how the team works.\n\n"
            "What you bring\n"
            + "".join(f"- Hands-on experience with {skill}.\n" for skill in skills)
            + "- Clear written and spoken communication.\n"
            "- 4+ years of relevant professional experience.\n\n"
            "(Mock posting generated locally from the link — no network request was made.)"
        )
        return JobPage(text=text, role=role, company=company)
