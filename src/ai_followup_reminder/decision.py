"""Pure follow-up eligibility decision logic."""

from datetime import date

from .models import LeadRecord, LeadStatus


def skip_reason(lead: LeadRecord, today: date) -> str | None:
    """Return why a lead is ineligible, or None when it is due for follow-up."""
    if lead.status is not LeadStatus.PENDING:
        return "completed"
    if lead.follow_up_date > today:
        return "future_dated"
    return None