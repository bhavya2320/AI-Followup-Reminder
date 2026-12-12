# Implementation Notes

## Architecture

The project separates HTTP routing, orchestration, domain decisions, validation, JSON persistence, and audit logging:

- `main.py` exposes the ASGI application. `src/ai_followup_reminder/api.py` defines the dashboard, dashboard data, health, manual trigger, webhook, draft listing, approval, and rejection routes.
- `src/ai_followup_reminder/static/` contains the dependency-free HTML, CSS, and JavaScript dashboard. It reads `/dashboard-data` and calls the existing trigger and draft decision endpoints.
- `automation.py` coordinates event validation, mock lookup, single and batch processing, due-date decisions, retry handling, idempotency, and audit events.
- `models.py`, `validator.py`, `decision.py`, and `reminder.py` contain the domain models and behavior-focused functions.
- `storage.py` reads mock JSON records and writes JSON atomically. `logger.py` records execution events without customer names, IDs, or message bodies.
- `data/` contains synthetic sample leads. `output/` contains sample drafts, execution logs, and the idempotency ledger.

## Event Workflow

1. A manual trigger loads all mock leads. A webhook accepts one lead, a batch `leads` array, or a customer ID that is resolved through the mock connector.
2. The event ID is checked in the persistent ledger. Repeated events return `duplicate` rather than creating duplicate drafts.
3. Pydantic validates required fields, parses ISO dates, trims strings, and normalizes supported status values. Rejected input is logged using validation codes rather than personal input.
4. Only pending records whose follow-up date is today or earlier are eligible. Completed and future-dated records are skipped.
5. Eligible leads produce personalized drafts with `pending_approval` status and `sent: false`. Simulated transient failures are retried up to the configured maximum.
6. A human may approve or reject a draft. The decision and timestamp are persisted; the application performs no external delivery action.

## Reliability and Limitations

JSON updates use a temporary file followed by atomic replacement. A process-local re-entrant lock serializes operations within one application process. A corrupt or unavailable event ledger fails closed and the webhook returns HTTP 503; after the ledger is repaired, the event can be retried. This JSON design does not provide multi-process locking or transactions across files. The local API has no authentication and is intended for assessment use, not exposure to an untrusted network. No email, SMS, WhatsApp, or other delivery integration exists.

The sample data contains two overdue pending leads, one completed lead, and one future-dated pending lead. Runtime eligibility uses the system date; tests inject a fixed date.

## Test Evidence

Run `python -m pytest` from the repository root. The final recorded run in this workspace used Python 3.14.3 and pytest 9.2.0: **25 passed in 0.66s**. Coverage includes due, future, completed, invalid, malformed and empty inputs; batch events; transient retry recovery and exhaustion; repeated events; approval and rejection; output JSON; log privacy; and dashboard data/page delivery.

The editable install succeeded with `python -m pip install -e .`. Live checks returned HTTP 200 for `/`, `/dashboard-data`, `/health`, `/docs`, `/trigger`, `/webhook`, `/drafts`, approval, and rejection. Browser checks verified 390px mobile and 1425px desktop viewports without horizontal overflow, live summary values, trigger behavior, and approval/rejection actions returning `sent: false`. A built wheel includes the three static assets. Outputs for live API checks were redirected to a temporary directory.

## GitHub Preparation

The workspace is on `main` tracking `origin/main`. The dashboard implementation and docs are new working-tree changes; review them, run tests, commit, and push before treating this dashboard revision as submitted. `.gitignore` excludes the virtual environment, local VS Code settings, caches, and editable-build metadata.

## PowerPoint Outline

1. **Objective:** convert due customer follow-ups into safe, reviewable reminder drafts.
2. **Architecture:** FastAPI triggers, Pydantic validation, service orchestration, JSON connector and outputs.
3. **Workflow:** event intake, idempotency, normalization, eligibility, draft generation, human decision.
4. **Implementation:** modules, atomic JSON writes, bounded retries, and privacy-conscious logs.
5. **Safety:** pending approval, approved/rejected states, and no external messaging integration.
6. **Testing:** 25 passing tests, fixed-date injection, isolated temporary files, retry simulation, responsive dashboard verification.
7. **Results:** show the actual test summary and live API checks.
8. **Demo:** capture `/docs`, a batch webhook response, pending/approved/rejected drafts with `sent: false`, and the test summary. Use only synthetic data.

This outline is preparation material; a `.pptx` presentation file has not been created.