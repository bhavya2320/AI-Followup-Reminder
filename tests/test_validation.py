import json


def test_invalid_record_is_rejected_without_leaking_input(service):
    result = service.process_event(
        {
            "event_id": "evt-invalid",
            "lead": {
                "customer_id": "SECRET-CUSTOMER",
                "name": "Sensitive Name",
                "follow_up_date": "not-a-date",
                "status": "pending",
            },
        }
    )

    assert result["outcome"] == "rejected"
    logs = json.loads(service.logger.store.path.read_text(encoding="utf-8"))
    assert "SECRET-CUSTOMER" not in json.dumps(logs)
    assert "Sensitive Name" not in json.dumps(logs)


def test_missing_fields_and_malformed_event_are_rejected(service):
    missing = service.process_event({"event_id": "evt-missing", "lead": {"name": "Only Name"}})
    malformed = service.process_event(["not", "an", "object"])

    assert missing["outcome"] == "rejected"
    assert malformed["outcome"] == "rejected"


def test_missing_customer_id_and_empty_input_are_rejected(service, due_lead):
    missing_id = {key: value for key, value in due_lead.items() if key != "customer_id"}

    result = service.process_event({"event_id": "evt-no-customer", "lead": missing_id})
    empty = service.process_event({})
    empty_batch = service.process_event({"event_id": "evt-empty-batch", "leads": []})

    assert result["outcome"] == "rejected"
    assert empty["outcome"] == "rejected"
    assert empty_batch["outcome"] == "rejected"
    assert service.get_drafts() == []


def test_corrupt_event_ledger_fails_closed_then_recovers(service, due_lead):
    service.ledger.path.write_text("{malformed", encoding="utf-8")

    failed = service.process_event({"event_id": "evt-ledger-recovery", "lead": due_lead})

    assert failed["outcome"] == "failed"
    assert failed["detail"] == "event_ledger_unavailable"
    assert service.get_drafts() == []

    service.ledger.path.write_text("{}", encoding="utf-8")
    recovered = service.process_event({"event_id": "evt-ledger-recovery", "lead": due_lead})
    assert recovered["outcome"] == "processed"