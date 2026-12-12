"""Privacy-conscious execution log writer."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .storage import DataStoreError, JsonFileStore


class ExecutionLogger:
    def __init__(self, path: Path) -> None:
        self.store = JsonFileStore(path, [])

    def record(
        self,
        *,
        event_id: str,
        action: str,
        result: str,
        attempt: int = 1,
        detail: str | None = None,
    ) -> None:
        entries = self.store.read()
        if not isinstance(entries, list):
            raise DataStoreError("Execution log must be a JSON array")
        entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_id": event_id,
            "action": action,
            "result": result,
            "attempt": attempt,
        }
        if detail is not None:
            entry["detail"] = detail
        entries.append(entry)
        self.store.write(entries)