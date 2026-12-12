"""FastAPI application factory and local trigger/webhook endpoints."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from .automation import AutomationService, DraftDecisionConflict, default_service
from .storage import DataStoreError


def create_app(service: AutomationService | None = None) -> FastAPI:
    automation = service or default_service()
    app = FastAPI(
        title="AI Follow-up Reminder System",
        version="1.0.0",
        description="Local reminder draft automation. No external messages are sent.",
    )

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