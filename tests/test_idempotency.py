import json


def test_repeated_event_does_not_create_another_draft(service, due_lead, tmp_path):
    payload = {"event_id": "evt-repeat", "lead": due_lead}

    first = service.process_event(payload)
    second = service.process_event(payload)

    assert first["outcome"] == "processed"
    assert second["outcome"] == "duplicate"
    assert len(service.get_drafts()) == 1
    ledger = json.loads((tmp_path / "event_ledger.json").read_text(encoding="utf-8"))
    assert ledger["evt-repeat"]["draft_id"] == first["draft_id"]


def test_manual_trigger_ids_survive_record_reordering(service, due_lead):
    other_lead = {**due_lead, "customer_id": "TEST-200", "name": "Jordan Lee"}
    service.connector.store.write([due_lead, other_lead])
    first_run = service.process_all_mock_leads()
    service.connector.store.write([other_lead, due_lead])

    second_run = service.process_all_mock_leads()

    assert [item["outcome"] for item in first_run] == ["processed", "processed"]
    assert [item["outcome"] for item in second_run] == ["duplicate", "duplicate"]
    assert len(service.get_drafts()) == 2


def test_multiple_leads_in_one_event_are_processed_independently(service, due_lead):
    completed = {**due_lead, "customer_id": "TEST-300", "status": "completed"}
    invalid = {**due_lead, "customer_id": "TEST-400", "follow_up_date": "bad-date"}

    result = service.process_event(
        {"event_id": "evt-batch", "leads": [due_lead, completed, invalid]}
    )

    assert result["outcome"] == "batch_processed"
    assert [item["outcome"] for item in result["results"]] == [
        "processed",
        "skipped",
        "rejected",
    ]
    assert len(service.get_drafts()) == 1


def test_batch_event_is_idempotent(service, due_lead):
    payload = {"event_id": "evt-batch-repeat", "leads": [due_lead]}

    first = service.process_event(payload)
    second = service.process_event(payload)

    assert first["outcome"] == "batch_processed"
    assert second["outcome"] == "duplicate"
    assert len(service.get_drafts()) == 1


def test_transient_failures_are_bounded_and_logged(service, due_lead, tmp_path):
    attempts = []

    def always_fail(attempt, lead, event_id):
        attempts.append(attempt)
        from ai_followup_reminder.automation import TransientOperationError

        raise TransientOperationError("simulated transient failure")

    service.failure_injector = always_fail
    result = service.process_event({"event_id": "evt-failure", "lead": due_lead})
    logs = json.loads((tmp_path / "execution_logs.json").read_text(encoding="utf-8"))

    assert result["outcome"] == "failed"
    assert result["attempts"] == 3
    assert attempts == [1, 2, 3]
    assert any(item["event_id"] == "evt-failure" and item["result"] == "failed" for item in logs)
    assert service.get_drafts() == []


def test_transient_failures_recover_before_retry_limit(service, due_lead):
    attempts = []

    def fail_twice(attempt, lead, event_id):
        from ai_followup_reminder.automation import TransientOperationError

        attempts.append(attempt)
        if attempt < 3:
            raise TransientOperationError("temporary failure")

    service.failure_injector = fail_twice
    result = service.process_event({"event_id": "evt-recovered", "lead": due_lead})

    assert result["outcome"] == "processed"
    assert result["attempts"] == 3
    assert attempts == [1, 2, 3]
    assert len(service.get_drafts()) == 1