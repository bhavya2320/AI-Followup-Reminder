"""Validated domain models shared by the API and automation service."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LeadStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"


class DraftStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"


class LeadRecord(BaseModel):
    """Normalized lead data accepted by the decision and reminder layers."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    customer_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=150)
    follow_up_date: date
    status: LeadStatus

    @field_validator("follow_up_date", mode="before")
    @classmethod
    def normalize_follow_up_date(cls, value: Any) -> date:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            candidate = value.strip()
            try:
                if "T" in candidate:
                    return datetime.fromisoformat(candidate.replace("Z", "+00:00")).date()
                return date.fromisoformat(candidate)
            except ValueError as error:
                raise ValueError("follow_up_date must be an ISO date or datetime") from error
        raise ValueError("follow_up_date must be a date or ISO date string")

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        normalized = value.strip().casefold()
        aliases = {"complete": "completed", "done": "completed", "open": "pending"}
        return aliases.get(normalized, normalized)


class ReminderDraft(BaseModel):
    """A reminder draft that is never delivered by this application."""

    model_config = ConfigDict(validate_assignment=True)

    draft_id: str
    event_id: str
    customer_id: str
    name: str
    follow_up_date: date
    message: str
    status: DraftStatus = DraftStatus.PENDING_APPROVAL
    sent: bool = False
    created_at: datetime
    approved_at: datetime | None = None
    rejected_at: datetime | None = None