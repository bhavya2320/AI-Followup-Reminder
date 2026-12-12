"""FastAPI application factory and local trigger/webhook endpoints."""

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from .automation import AutomationService, DraftDecisionConflict, default_service
from .decision import skip_reason
from .storage import DataStoreError
from .validator import safe_validation_codes, validate_lead

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(service: AutomationService | None = None) -> FastAPI:
    automation = service or default_service()
    app = FastAPI(
        title="AI Follow-up Reminder System",
        version="1.0.0",
        description="Local reminder draft automation. No external messages are sent.",
    )
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/dashboard-data")
    def dashboard_data() -> dict[str, Any]:
        try:
            records = automation.connector.load_all()
            drafts = automation.get_drafts()
            logs = automation.logger.store.read()
            if not isinstance(logs, list) or not all(isinstance(item, dict) for item in logs):
                raise DataStoreError("Execution log must be a JSON array of objects")
        except DataStoreError as error:
            raise HTTPException(status_code=500, detail="Dashboard data is unavailable") from error

        today = automation.today_provider()
        leads = []
        for record in records:
            try:
                lead = validate_lead(record)
            except (ValidationError, ValueError) as error:
                leads.append(
                    {
                        "customer_id": str(record.get("customer_id", "")),
                        "name": str(record.get("name", "")),
                        "follow_up_date": str(record.get("follow_up_date", "")),
                        "status": str(record.get("status", "Unknown")),
                        "state": "invalid",
                        "is_due": False,
                        "validation_errors": safe_validation_codes(error),
                    }
                )
                continue

            reason = skip_reason(lead, today)
            state = "due" if reason is None else reason
            leads.append(
                {
                    "customer_id": lead.customer_id,
                    "name": lead.name,
                    "follow_up_date": lead.follow_up_date.isoformat(),
                    "status": lead.status.value,
                    "state": state,
                    "is_due": reason is None,
                    "validation_errors": [],
                }
            )

        validation_errors = [lead for lead in leads if lead["validation_errors"]]
        retries = []
        for entry in logs:
            try:
                attempt = int(entry.get("attempt", 1))
            except (TypeError, ValueError):
                attempt = 1
            if attempt > 1 or (entry.get("action") == "generate_draft" and entry.get("result") == "failed"):
                retries.append(entry)

        return {
            "generated_at": today.isoformat(),
            "automation_status": "operational",
            "delivery_enabled": False,
            "summary": {
                "total_leads": len(leads),
                "due_followups": sum(lead["is_due"] for lead in leads),
                "pending_approvals": sum(
                    draft.get("status") == "pending_approval" for draft in drafts
                ),
                "generated_drafts": len(drafts),
            },
            "leads": leads,
            "due_reminders": [lead for lead in leads if lead["is_due"]],
            "drafts": drafts,
            "logs": logs,
            "validation_errors": validation_errors,
            "retry_events": retries,
            "last_activity": logs[-1].get("timestamp") if logs else None,
        }

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "delivery": "disabled"}

    @app.post("/trigger")
    def manual_trigger() -> dict[str, Any]:
        return {"results": automation.process_all_mock_leads()}

    @app.post("/webhook")
    async def webhook(request: Request) -> JSONResponse:
        try:
            payload = await request.json()
        except (ValueError, UnicodeDecodeError):
            automation.record_malformed_request()
            return JSONResponse(status_code=400, content={"outcome": "rejected", "detail": "malformed_json"})
        result = automation.process_event(payload)
        status_code = 503 if result.get("detail") == "event_ledger_unavailable" else 200
        return JSONResponse(status_code=status_code, content=result)

    @app.get("/drafts")
    def list_drafts() -> list[dict[str, Any]]:
        try:
            return automation.get_drafts()
        except DataStoreError as error:
            raise HTTPException(status_code=500, detail="Draft storage is unavailable") from error

    @app.post("/drafts/{draft_id}/approve")
    def approve_draft(draft_id: str) -> dict[str, Any]:
        try:
            draft = automation.approve_draft(draft_id)
        except DataStoreError as error:
            raise HTTPException(status_code=500, detail="Draft storage is unavailable") from error
        except DraftDecisionConflict as error:
            raise HTTPException(status_code=409, detail="Draft already has a rejection decision") from error
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        return {"draft": draft, "sent": False}

    @app.post("/drafts/{draft_id}/reject")
    def reject_draft(draft_id: str) -> dict[str, Any]:
        try:
            draft = automation.reject_draft(draft_id)
        except DataStoreError as error:
            raise HTTPException(status_code=500, detail="Draft storage is unavailable") from error
        except DraftDecisionConflict as error:
            raise HTTPException(status_code=409, detail="Draft already has an approval decision") from error
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        return {"draft": draft, "sent": False}

    return app