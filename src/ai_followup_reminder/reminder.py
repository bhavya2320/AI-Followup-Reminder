"""Personalized, local-only reminder draft generation."""

from datetime import datetime, timezone
from hashlib import sha256

from .models import LeadRecord, ReminderDraft


def make_draft(lead: LeadRecord, event_id: str) -> ReminderDraft:
    draft_id = "draft_" + sha256(event_id.encode("utf-8")).hexdigest()[:20]
    message = (
        f"Hi {lead.name}, this is a reminder that your follow-up is due "
        f"({lead.follow_up_date.isoformat()}). Please contact us when convenient."
    )
    return ReminderDraft(
        draft_id=draft_id,
        event_id=event_id,
        customer_id=lead.customer_id,
        name=lead.name,
        follow_up_date=lead.follow_up_date,
        message=message,
        created_at=datetime.now(timezone.utc),
    )