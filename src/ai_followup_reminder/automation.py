"""Orchestrates validation, decisions, draft persistence, and audit logging."""

import json
import os
import sysconfig
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import RLock
from typing import Any, Callable

from pydantic import ValidationError

from .decision import skip_reason
from .logger import ExecutionLogger
from .models import DraftStatus, LeadRecord, ReminderDraft
from .reminder import make_draft
from .storage import DataStoreError, JsonFileStore, MockDataConnector
from .validator import safe_validation_codes, validate_lead


class TransientOperationError(RuntimeError):
    """An injectable transient error used to exercise bounded retries."""


class DraftDecisionConflict(RuntimeError):
    """Raised when an already decided draft receives the opposite decision."""


FailureInjector = Callable[[int, LeadRecord, str], None]


def resolve_runtime_paths(
    module_file: Path,
    data_dir_override: str | None = None,
    output_dir_override: str | None = None,
    *,
    data_prefix: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve mock and output paths for source and installed-package layouts."""
    source_root = Path(module_file).resolve().parents[2]
    install_prefix = data_prefix or Path(sysconfig.get_path("data"))
    installed_root = install_prefix / "share" / "ai-followup-reminder"
    application_root = (
        source_root
        if (source_root / "data" / "mock_leads.json").is_file()
        else installed_root
    )

    data_dir = _resolve_directory(data_dir_override, application_root / "data", application_root)
    output_dir = _resolve_directory(output_dir_override, application_root / "output", application_root)
    mock_data_file = data_dir / "mock_leads.json"
    if not mock_data_file.is_file():
        raise FileNotFoundError(f"Mock lead JSON data file not found: {mock_data_file}")
    return mock_data_file, output_dir


def _resolve_directory(value: str | None, default: Path, application_root: Path) -> Path:
    if value is None:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else application_root / path


class AutomationService:
    def __init__(
        self,
        *,
        data_file: Path,
        drafts_file: Path,
        logs_file: Path,
        ledger_file: Path,
        today_provider: Callable[[], date] = date.today,
        max_attempts: int = 3,
        failure_injector: FailureInjector | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        self.connector = MockDataConnector(data_file)
        self.drafts = JsonFileStore(drafts_file, [])
        self.ledger = JsonFileStore(ledger_file, {})
        self.logger = ExecutionLogger(logs_file)
        self.today_provider = today_provider
        self.max_attempts = max_attempts
        self.failure_injector = failure_injector
        self._lock = RLock()

    def process_event(self, payload: Any) -> dict[str, Any]:
        with self._lock:
            event_id = self._event_id(payload)
            if event_id is None:
                self.logger.record(
                    event_id="unknown",
                    action="validate_event",
                    result="rejected",
                    detail="missing_or_invalid_event_id",
                )
                return {"event_id": None, "outcome": "rejected", "detail": "invalid_event_id"}

            try:
                ledger = self._read_ledger()
            except DataStoreError:
                try:
                    self.logger.record(
                        event_id=event_id,
                        action="process_event",
                        result="failed",
                        detail="event_ledger_unavailable",
                    )
                except DataStoreError:
                    pass
                return {
                    "event_id": event_id,
                    "outcome": "failed",
                    "detail": "event_ledger_unavailable",
                }
            if event_id in ledger:
                self.logger.record(
                    event_id=event_id,
                    action="process_event",
                    result="duplicate",
                    detail="already_recorded",
                )
                return {"event_id": event_id, "outcome": "duplicate"}

            if not isinstance(payload, dict):
                return self._finish(event_id, "rejected", "event_must_be_object")
            if "leads" in payload:
                if "lead" in payload or "customer_id" in payload:
                    return self._finish(event_id, "rejected", "ambiguous_lead_payload")
                return self._process_batch(event_id, payload["leads"])

            try:
                lead_value = payload.get("lead")
                if lead_value is None and isinstance(payload.get("customer_id"), str):
                    lead_value = self.connector.find_by_customer_id(payload["customer_id"])
                    if lead_value is None:
                        return self._finish(event_id, "rejected", "customer_not_found")
                lead = validate_lead(lead_value)
            except (ValidationError, ValueError) as error:
                codes = safe_validation_codes(error)
                return self._finish(event_id, "rejected", ",".join(codes))
            except DataStoreError:
                return self._finish(event_id, "failed", "mock_data_unavailable")

            reason = skip_reason(lead, self.today_provider())
            if reason is not None:
                return self._finish(event_id, "skipped", reason)

            draft = make_draft(lead, event_id)
            try:
                attempts = self._save_draft_with_retries(draft, lead)
                self.logger.record(
                    event_id=event_id,
                    action="generate_draft",
                    result="success",
                    attempt=attempts,
                )
                self._write_ledger(event_id, {"outcome": "processed", "draft_id": draft.draft_id})
                return {
                    "event_id": event_id,
                    "outcome": "processed",
                    "draft_id": draft.draft_id,
                    "attempts": attempts,
                }
            except TransientOperationError:
                self.logger.record(
                    event_id=event_id,
                    action="generate_draft",
                    result="failed",
                    attempt=self.max_attempts,
                    detail="retry_limit_reached",
                )
                self._write_ledger(event_id, {"outcome": "failed"})
                return {"event_id": event_id, "outcome": "failed", "attempts": self.max_attempts}
            except DataStoreError:
                self.logger.record(
                    event_id=event_id,
                    action="generate_draft",
                    result="failed",
                    detail="draft_storage_error",
                )
                self._write_ledger(event_id, {"outcome": "failed"})
                return {"event_id": event_id, "outcome": "failed", "attempts": 1}

    def process_all_mock_leads(self) -> list[dict[str, Any]]:
        """Manually process all mock records with stable, privacy-safe event IDs."""
        try:
            records = self.connector.load_all()
        except DataStoreError:
            self.logger.record(
                event_id="manual-trigger",
                action="load_mock_data",
                result="failed",
                detail="mock_data_unavailable",
            )
            return [{"event_id": "manual-trigger", "outcome": "failed"}]

        results = []
        for record in records:
            canonical_record = json.dumps(record, sort_keys=True, separators=(",", ":"))
            fingerprint = sha256(canonical_record.encode("utf-8")).hexdigest()[:20]
            results.append(self.process_event({"event_id": f"manual-{fingerprint}", "lead": record}))
        return results

    def get_drafts(self) -> list[dict[str, Any]]:
        drafts = self.drafts.read()
        if not isinstance(drafts, list):
            raise DataStoreError("Reminder drafts must be a JSON array")
        return drafts

    def approve_draft(self, draft_id: str) -> dict[str, Any] | None:
        return self._decide_draft(draft_id, DraftStatus.APPROVED)

    def reject_draft(self, draft_id: str) -> dict[str, Any] | None:
        return self._decide_draft(draft_id, DraftStatus.REJECTED)

    def _decide_draft(self, draft_id: str, decision: DraftStatus) -> dict[str, Any] | None:
        with self._lock:
            draft_values = self.get_drafts()
            for index, value in enumerate(draft_values):
                if value.get("draft_id") != draft_id:
                    continue
                draft = ReminderDraft.model_validate(value)
                if draft.status is decision:
                    return draft.model_dump(mode="json")
                if draft.status is not DraftStatus.PENDING_APPROVAL:
                    raise DraftDecisionConflict("Draft already has the opposite decision")

                decided_at = datetime.now(timezone.utc)
                draft.status = decision
                if decision is DraftStatus.APPROVED:
                    draft.approved_at = decided_at
                else:
                    draft.rejected_at = decided_at
                draft.sent = False
                draft_values[index] = draft.model_dump(mode="json")
                self.drafts.write(draft_values)
                action = "approve_draft" if decision is DraftStatus.APPROVED else "reject_draft"
                self.logger.record(
                    event_id=draft.event_id,
                    action=action,
                    result=decision.value,
                    detail="not_sent",
                )
                return draft.model_dump(mode="json")
            return None

    def _process_batch(self, event_id: str, leads: Any) -> dict[str, Any]:
        if not isinstance(leads, list):
            return self._finish(event_id, "rejected", "leads_must_be_array")
        if not leads:
            return self._finish(event_id, "rejected", "empty_leads")

        results = []
        for lead in leads:
            canonical_lead = json.dumps(lead, sort_keys=True, separators=(",", ":"), default=str)
            child_digest = sha256(f"{event_id}:{canonical_lead}".encode("utf-8")).hexdigest()[:24]
            results.append(
                self.process_event({"event_id": f"batch-{child_digest}", "lead": lead})
            )

        self.logger.record(
            event_id=event_id,
            action="process_batch",
            result="completed",
            detail=f"lead_count={len(results)}",
        )
        self._write_ledger(event_id, {"outcome": "batch_processed", "lead_count": len(results)})
        return {"event_id": event_id, "outcome": "batch_processed", "results": results}

    def record_malformed_request(self) -> None:
        self.logger.record(
            event_id="unknown",
            action="parse_webhook",
            result="rejected",
            detail="malformed_json",
        )

    def _save_draft_with_retries(self, draft: ReminderDraft, lead: LeadRecord) -> int:
        values = self.get_drafts()
        for attempt in range(1, self.max_attempts + 1):
            try:
                if self.failure_injector is not None:
                    self.failure_injector(attempt, lead, draft.event_id)
                existing_index = next(
                    (i for i, value in enumerate(values) if value.get("draft_id") == draft.draft_id),
                    None,
                )
                draft_value = draft.model_dump(mode="json")
                if existing_index is None:
                    values.append(draft_value)
                else:
                    values[existing_index] = draft_value
                self.drafts.write(values)
                return attempt
            except TransientOperationError:
                if attempt == self.max_attempts:
                    raise
        raise TransientOperationError("Retry limit reached")

    def _finish(self, event_id: str, outcome: str, detail: str) -> dict[str, Any]:
        action = "validate_lead" if outcome == "rejected" else "decide_follow_up"
        self.logger.record(event_id=event_id, action=action, result=outcome, detail=detail)
        self._write_ledger(event_id, {"outcome": outcome, "detail": detail})
        return {"event_id": event_id, "outcome": outcome, "detail": detail}

    def _read_ledger(self) -> dict[str, Any]:
        ledger = self.ledger.read()
        if not isinstance(ledger, dict):
            raise DataStoreError("Event ledger must be a JSON object")
        return ledger

    def _write_ledger(self, event_id: str, value: dict[str, Any]) -> None:
        ledger = self._read_ledger()
        ledger[event_id] = value
        self.ledger.write(ledger)

    @staticmethod
    def _event_id(payload: Any) -> str | None:
        if not isinstance(payload, dict):
            return None
        value = payload.get("event_id")
        if not isinstance(value, str):
            return None
        value = value.strip()
        return value if 1 <= len(value) <= 128 else None


def default_service() -> AutomationService:
    data_file, output_dir = resolve_runtime_paths(
        Path(__file__),
        os.environ.get("FOLLOWUP_DATA_DIR"),
        os.environ.get("FOLLOWUP_OUTPUT_DIR"),
    )
    return AutomationService(
        data_file=data_file,
        drafts_file=output_dir / "reminder_drafts.json",
        logs_file=output_dir / "execution_logs.json",
        ledger_file=output_dir / "event_ledger.json",
    )