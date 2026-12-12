# AI Follow-up Reminder System

A local Python automation demo for identifying due follow-ups, validating lead data, generating personalized reminder drafts, and recording execution history. Drafts require human approval. This project has no email, SMS, WhatsApp, or other delivery integration, and approval never sends a message.

## Requirements

- Windows 11, macOS, or Linux
- Python 3.11 or newer
- Git (optional, for version control)

The application uses FastAPI, Pydantic, Uvicorn, and pytest. All customer data and outputs are local JSON files; there are no paid APIs or external AI services.

## Install on Windows

Open PowerShell in the repository folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

Python 3.11+ is supported. Replace `3.12` above with another installed supported version. In VS Code, select `.venv` using **Python: Select Interpreter**.

## Run

Start the local API:

```powershell
python -m uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/` for the responsive operations dashboard or `http://127.0.0.1:8000/docs` for the interactive API. The dashboard reads live data from `GET /dashboard-data`; `POST /trigger` manually loads and evaluates all records in `data/mock_leads.json`. `POST /webhook` accepts an incoming event such as:

```json
{
  "event_id": "assessment-event-001",
  "lead": {
    "customer_id": "CUST-2001",
    "name": "Avery Johnson",
    "follow_up_date": "2026-12-10",
    "status": "Pending"
  }
}
```

Alternatively, send `{"event_id":"assessment-event-002","customer_id":"CUST-1001"}` to resolve a record from the mock data connector. For a batch, provide a `leads` array instead of `lead`; each record is validated and decided independently, while the parent event ID is idempotent. `GET /drafts` lists drafts. `POST /drafts/{draft_id}/approve` changes a draft to `approved`, and `POST /drafts/{draft_id}/reject` changes it to `rejected`; both decisions leave `sent` as `false`. Opposite decisions conflict with an existing final decision. `GET /health` reports application status.

The dashboard displays live lead totals, due follow-ups, approvals, generated drafts, lead status, event logs, validation errors, and retries. Use **Trigger automation** to run the existing manual trigger. Pending drafts can be approved or rejected from the interface; those actions only update local state and never send a message. The dashboard and API are intended for local assessment use and do not include authentication.

For a terminal-only manual run:

```powershell
python -m ai_followup_reminder.trigger
```

## Outputs and configuration

- `output/reminder_drafts.json`: generated drafts and approval state
- `output/execution_logs.json`: timestamped actions, event IDs, outcomes, and non-sensitive details
- `output/event_ledger.json`: event IDs recorded for idempotent processing

The output files are initialized as valid empty JSON. A manual trigger or webhook call populates them. Set `FOLLOWUP_DATA_DIR` and `FOLLOWUP_OUTPUT_DIR` to use alternate directories. Writes use temporary files and atomic replacement. The in-process lock protects concurrent requests in one application process; this lightweight JSON design is intended for a local single-instance assessment, not multi-worker production deployment.

The canonical mock data stays in `data/mock_leads.json` and is bundled into wheels at `share/ai-followup-reminder/data/mock_leads.json`. Runtime paths resolve from the source tree or the installed data prefix, never from the process working directory. Relative `FOLLOWUP_DATA_DIR` and `FOLLOWUP_OUTPUT_DIR` overrides are anchored to the resolved application root. Startup fails clearly if the mock file is missing instead of silently creating an empty lead list.

## Tests

```powershell
python -m pytest
```

The tests use temporary JSON files and an injectable date, so they do not depend on the machine date or alter the checked-in sample outputs.

## Assessment checklist

- Manual trigger and local webhook: `/trigger` and `/webhook`
- Batch webhook events: send a `leads` array for per-lead validation and decisions
- Input validation and normalization: Pydantic lead model and validator module
- Eligibility: pending leads due today or earlier only
- Draft-only behavior and human approval/rejection: `/drafts` and decision endpoints; no delivery code exists
- Retries and failures: configurable bounded retry count with an injectable transient-failure hook
- Idempotency: persistent event ledger and stable manual event identifiers
- Privacy-conscious logs: no customer name, customer ID, or message body is logged
- Dates: current date comes from the system clock and is injectable in tests