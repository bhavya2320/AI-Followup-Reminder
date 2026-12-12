from datetime import date
from pathlib import Path

import pytest

from ai_followup_reminder.automation import AutomationService


@pytest.fixture
def service(tmp_path: Path) -> AutomationService:
    data_file = tmp_path / "mock_leads.json"
    data_file.write_text("[]", encoding="utf-8")
    return AutomationService(
        data_file=data_file,
        drafts_file=tmp_path / "reminder_drafts.json",
        logs_file=tmp_path / "execution_logs.json",
        ledger_file=tmp_path / "event_ledger.json",
        today_provider=lambda: date(2026, 12, 12),
    )


@pytest.fixture
def due_lead() -> dict[str, str]:
    return {
        "customer_id": "TEST-100",
        "name": "Taylor Morgan",
        "follow_up_date": "2026-12-01",
        "status": " Pending ",
    }