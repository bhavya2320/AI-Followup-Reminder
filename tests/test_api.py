import asyncio

import httpx

from ai_followup_reminder.api import create_app


def request(app, method, path, **kwargs):
    async def send_request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send_request())


def test_webhook_and_approval_endpoints(service, due_lead):
    app = create_app(service)

    response = request(app, "POST", "/webhook", json={"event_id": "evt-api", "lead": due_lead})
    assert response.status_code == 200
    draft_id = response.json()["draft_id"]

    approval = request(app, "POST", f"/drafts/{draft_id}/approve")
    assert approval.status_code == 200
    assert approval.json()["draft"]["status"] == "approved"
    assert approval.json()["sent"] is False


def test_manual_trigger_reads_mock_connector(service, due_lead, tmp_path):
    service.connector.store.write([due_lead])

    response = request(create_app(service), "POST", "/trigger")

    assert response.status_code == 200
    assert response.json()["results"][0]["outcome"] == "processed"


def test_malformed_webhook_is_rejected_and_logged(service):
    response = request(
        create_app(service),
        "POST",
        "/webhook",
        content="{broken json",
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["outcome"] == "rejected"


def test_draft_rejection_endpoint_and_draft_listing(service, due_lead):
    result = service.process_event({"event_id": "evt-api-reject", "lead": due_lead})
    app = create_app(service)

    listed = request(app, "GET", "/drafts")
    rejected = request(app, "POST", f"/drafts/{result['draft_id']}/reject")

    assert listed.status_code == 200
    assert rejected.status_code == 200
    assert rejected.json()["draft"]["status"] == "rejected"
    assert rejected.json()["sent"] is False


def test_corrupt_ledger_returns_service_unavailable(service, due_lead):
    service.ledger.path.write_text("{malformed", encoding="utf-8")

    response = request(
        create_app(service),
        "POST",
        "/webhook",
        json={"event_id": "evt-ledger-api", "lead": due_lead},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "event_ledger_unavailable"


def test_dashboard_route_serves_page_and_static_assets(service):
    app = create_app(service)

    page = request(app, "GET", "/")
    stylesheet = request(app, "GET", "/static/dashboard.css")
    script = request(app, "GET", "/static/dashboard.js")

    assert page.status_code == 200
    assert "Follow-up overview" in page.text
    assert stylesheet.status_code == 200
    assert "@media" in stylesheet.text
    assert script.status_code == 200
    assert "dashboard-data" in script.text


def test_dashboard_data_uses_live_connector_and_output_counts(service, due_lead):
    records = [
        due_lead,
        {**due_lead, "customer_id": "TEST-FUTURE", "follow_up_date": "2099-01-01"},
        {**due_lead, "customer_id": "TEST-DONE", "status": "completed"},
        {**due_lead, "customer_id": "TEST-INVALID", "follow_up_date": "bad-date"},
    ]
    service.connector.store.write(records)
    service.process_event({"event_id": "evt-dashboard", "lead": due_lead})
    service.logger.record(
        event_id="evt-dashboard-retry",
        action="generate_draft",
        result="failed",
        attempt=3,
        detail="retry_limit_reached",
    )

    response = request(create_app(service), "GET", "/dashboard-data")
    body = response.json()

    assert response.status_code == 200
    assert body["summary"] == {
        "total_leads": 4,
        "due_followups": 1,
        "pending_approvals": 1,
        "generated_drafts": 1,
    }
    assert body["due_reminders"][0]["customer_id"] == "TEST-100"
    assert body["validation_errors"][0]["customer_id"] == "TEST-INVALID"
    assert body["retry_events"][0]["event_id"] == "evt-dashboard-retry"
    assert body["last_activity"] is not None
    assert body["delivery_enabled"] is False