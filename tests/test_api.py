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