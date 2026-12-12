import json


def test_due_lead_generates_pending_approval_draft(service, due_lead):
    result = service.process_event({"event_id": "evt-normal", "lead": due_lead})

    assert result["outcome"] == "processed"
    drafts = service.get_drafts()
    assert len(drafts) == 1
    assert drafts[0]["status"] == "pending_approval"
    assert drafts[0]["sent"] is False
    assert "Taylor Morgan" in drafts[0]["message"]


def test_future_and_completed_leads_are_skipped(service, due_lead):
    future = {**due_lead, "follow_up_date": "2099-01-01"}
    completed = {**due_lead, "status": "COMPLETED"}

    assert service.process_event({"event_id": "evt-future", "lead": future})["detail"] == "future_dated"
    assert service.process_event({"event_id": "evt-completed", "lead": completed})["detail"] == "completed"
    assert service.get_drafts() == []


def test_lead_due_today_is_processed(service, due_lead):
    today_lead = {**due_lead, "follow_up_date": "2026-12-12"}

    result = service.process_event({"event_id": "evt-due-today", "lead": today_lead})

    assert result["outcome"] == "processed"


def test_output_json_files_record_draft_and_audit_event(service, due_lead, tmp_path):
    service.process_event({"event_id": "evt-output", "lead": due_lead})

    saved_drafts = json.loads((tmp_path / "reminder_drafts.json").read_text(encoding="utf-8"))
    logs = json.loads((tmp_path / "execution_logs.json").read_text(encoding="utf-8"))
    assert saved_drafts[0]["event_id"] == "evt-output"
    assert any(item["event_id"] == "evt-output" and item["result"] == "success" for item in logs)
    assert all("name" not in item and "customer_id" not in item for item in logs)


def test_approval_updates_state_without_sending(service, due_lead):
    result = service.process_event({"event_id": "evt-approve", "lead": due_lead})

    approved = service.approve_draft(result["draft_id"])

    assert approved["status"] == "approved"
    assert approved["approved_at"] is not None
    assert approved["sent"] is False


def test_approval_can_be_repeated_but_never_sends(service, due_lead):
    result = service.process_event({"event_id": "evt-approve-repeat", "lead": due_lead})

    first = service.approve_draft(result["draft_id"])
    second = service.approve_draft(result["draft_id"])

    assert first["status"] == second["status"] == "approved"
    assert first["sent"] is second["sent"] is False


def test_draft_can_be_rejected_without_sending(service, due_lead):
    result = service.process_event({"event_id": "evt-reject", "lead": due_lead})

    rejected = service.reject_draft(result["draft_id"])

    assert rejected["status"] == "rejected"
    assert rejected["rejected_at"] is not None
    assert rejected["sent"] is False


def test_human_decision_cannot_be_reversed(service, due_lead):
    from ai_followup_reminder.automation import DraftDecisionConflict
    import pytest

    result = service.process_event({"event_id": "evt-decision-conflict", "lead": due_lead})
    service.reject_draft(result["draft_id"])

    with pytest.raises(DraftDecisionConflict):
        service.approve_draft(result["draft_id"])