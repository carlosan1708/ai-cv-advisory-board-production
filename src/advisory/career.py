from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any, Literal
from urllib.parse import urlparse
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from advisory.practice import MAX_CARDS, PracticeCard


class ApplicationStatus(StrEnum):
    INTERESTED = "interested"
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    CLOSED = "closed"


class ApplicationCreate(BaseModel):
    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=160)
    status: ApplicationStatus = ApplicationStatus.INTERESTED
    job_url: str = Field(default="", max_length=2_000)
    location: str = Field(default="", max_length=160)
    source: str = Field(default="", max_length=120)
    applied_date: date | None = None
    next_action: str = Field(default="", max_length=500)
    next_action_due: date | None = None
    cv_version_id: str | None = Field(default=None, max_length=64)
    notes: str = Field(default="", max_length=10_000)

    @field_validator("company", "role")
    @classmethod
    def required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be blank")
        return cleaned

    @field_validator("job_url")
    @classmethod
    def public_https_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        parsed = urlparse(cleaned)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("must be a complete HTTPS URL")
        return cleaned

    @field_validator("location", "source", "next_action", "notes")
    @classmethod
    def clean_optional_text(cls, value: str) -> str:
        return value.strip()


AnswerSource = Literal["application_form", "recruiter", "interview", "cv_interview", "other"]
MAX_ANSWER_NOTES = 100


class AnswerNoteInput(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    answer: str = Field(default="", max_length=5_000)
    source: AnswerSource = "application_form"

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be blank")
        return cleaned

    @field_validator("answer")
    @classmethod
    def strip_answer(cls, value: str) -> str:
        return value.strip()


class AnswerNote(AnswerNoteInput):
    """An answer the candidate gave for this application (form, recruiter, interview)."""

    id: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def new(cls, payload: AnswerNoteInput) -> AnswerNote:
        now = datetime.now(UTC)
        return cls(id=uuid4().hex, created_at=now, updated_at=now, **payload.model_dump())


class SavedBoardReview(BaseModel):
    """The latest guided board review for an application, kept so it can be reopened."""

    created_at: datetime
    model: str = Field(default="", max_length=80)
    degraded: bool = False
    notice: str = Field(default="", max_length=400)
    cv_version_id: str = Field(max_length=64)
    advisor_ids: list[str] = Field(default_factory=list, max_length=3)
    review: dict[str, Any]
    assessment: dict[str, Any]


class ApplicationUpdate(BaseModel):
    company: str | None = Field(default=None, min_length=1, max_length=120)
    role: str | None = Field(default=None, min_length=1, max_length=160)
    status: ApplicationStatus | None = None
    job_url: str | None = Field(default=None, max_length=2_000)
    location: str | None = Field(default=None, max_length=160)
    source: str | None = Field(default=None, max_length=120)
    applied_date: date | None = None
    next_action: str | None = Field(default=None, max_length=500)
    next_action_due: date | None = None
    cv_version_id: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=10_000)
    fit_score: int | None = Field(default=None, ge=0, le=100)
    ai_summary: str | None = Field(default=None, max_length=700)
    answer_notes: list[AnswerNote] | None = Field(default=None, max_length=MAX_ANSWER_NOTES)
    practice_cards: list[PracticeCard] | None = Field(default=None, max_length=MAX_CARDS)
    job_description: str | None = Field(default=None, max_length=30_000)
    job_description_filename: str | None = Field(default=None, max_length=200)
    board_review: SavedBoardReview | None = None

    @field_validator("company", "role")
    @classmethod
    def non_blank_if_present(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be blank")
        return cleaned

    @field_validator("job_url")
    @classmethod
    def valid_url_if_present(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return value.strip() if value else value
        parsed = urlparse(value.strip())
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("must be a complete HTTPS URL")
        return value.strip()


class Application(ApplicationCreate):
    id: str
    owner_id: str
    fit_score: int | None = Field(default=None, ge=0, le=100)
    ai_summary: str = ""
    job_description: str = Field(default="", max_length=30_000)
    job_description_filename: str = Field(default="", max_length=200)
    board_review: SavedBoardReview | None = None
    answer_notes: list[AnswerNote] = Field(default_factory=list, max_length=MAX_ANSWER_NOTES)
    practice_cards: list[PracticeCard] = Field(default_factory=list, max_length=MAX_CARDS)
    archive_id: str | None = None
    created_at: datetime
    updated_at: datetime

    @property
    def has_board_review(self) -> bool:
        return self.board_review is not None

    @property
    def answer_count(self) -> int:
        return len(self.answer_notes)

    @property
    def practice_count(self) -> int:
        return len(self.practice_cards)

    @classmethod
    def new(cls, owner_id: str, payload: ApplicationCreate) -> Application:
        now = datetime.now(UTC)
        return cls(
            id=uuid4().hex,
            owner_id=owner_id,
            created_at=now,
            updated_at=now,
            **payload.model_dump(),
        )


class ApplicationCard(BaseModel):
    id: str
    role: str
    company: str
    status: ApplicationStatus
    updated_at: datetime
    next_action: str
    next_action_due: date | None
    cv_version_id: str | None
    job_url: str
    job_description_filename: str
    fit_score: int | None
    has_board_review: bool
    answer_count: int
    practice_count: int

    @classmethod
    def from_application(cls, item: Application) -> ApplicationCard:
        return cls.model_validate(item, from_attributes=True)


class ApplicationPage(BaseModel):
    items: list[ApplicationCard]
    next_cursor: str | None

    @classmethod
    def build(
        cls, items: list[Application], limit: int, owner: str, status: ApplicationStatus | None
    ) -> ApplicationPage:
        cards = [ApplicationCard.from_application(item) for item in items[:limit]]
        cursor = None
        if len(items) > limit:
            last = cards[-1]
            key = [cursor_scope(owner, status), last.model_dump(mode="json")["updated_at"], last.id]
            cursor = base64.urlsafe_b64encode(json.dumps(key).encode()).decode()
        return cls(items=cards, next_cursor=cursor)


def cursor_scope(owner: str, status: ApplicationStatus | None) -> str:
    return hashlib.sha256(json.dumps([owner, status]).encode()).hexdigest()


class InvalidPageCursor(ValueError):
    pass


def page_boundary(cursor: str | None, owner: str, status: ApplicationStatus | None) -> tuple[str, str] | None:
    if cursor is None:
        return None
    try:
        scope, timestamp, item_id = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
        if scope != cursor_scope(owner, status) or not isinstance(item_id, str) or not item_id:
            raise ValueError
        if datetime.fromisoformat(timestamp).tzinfo is None:
            raise ValueError
    except (ValueError, TypeError, OverflowError) as exc:
        raise InvalidPageCursor("Invalid application page cursor") from exc
    return timestamp, item_id


class CvVersion(BaseModel):
    id: str
    owner_id: str
    label: str
    filename: str
    content_type: str
    byte_count: int
    sha256: str
    extracted_text: str
    parent_version_id: str | None = None
    archive_id: str | None = None
    created_at: datetime


class WorkspaceArchive(BaseModel):
    id: str
    owner_id: str
    label: str = Field(min_length=1, max_length=120)
    application_count: int = Field(ge=0)
    cv_version_count: int = Field(ge=0)
    created_at: datetime


class WorkspaceArchiveDetail(BaseModel):
    archive: WorkspaceArchive
    applications: list[Application]
    cv_versions: list[CvVersion]
