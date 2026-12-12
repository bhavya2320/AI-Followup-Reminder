"""Small atomic JSON storage helpers for this single-instance demo."""

import json
import os
import tempfile
from pathlib import Path
from threading import RLock
from typing import Any


class DataStoreError(RuntimeError):
    """Raised when a JSON data file cannot be read or safely updated."""


class JsonFileStore:
    def __init__(self, path: Path, default: Any) -> None:
        self.path = Path(path)
        self.default = default
        self._lock = RLock()

    def read(self) -> Any:
        with self._lock:
            if not self.path.exists():
                self.write(self.default)
            try:
                with self.path.open("r", encoding="utf-8") as file:
                    return json.load(file)
            except (OSError, json.JSONDecodeError) as error:
                raise DataStoreError(f"Could not read JSON store: {self.path.name}") from error

    def write(self, value: Any) -> None:
        with self._lock:
            temporary_path: Path | None = None
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=self.path.parent,
                    suffix=".tmp",
                    delete=False,
                ) as file:
                    temporary_path = Path(file.name)
                    json.dump(value, file, indent=2, ensure_ascii=False)
                    file.write("\n")
                os.replace(temporary_path, self.path)
            except (OSError, TypeError, ValueError) as error:
                raise DataStoreError(f"Could not write JSON store: {self.path.name}") from error
            finally:
                if temporary_path is not None and temporary_path.exists():
                    temporary_path.unlink(missing_ok=True)


class MockDataConnector:
    """Reads sample customer records without modifying the source file."""

    def __init__(self, path: Path) -> None:
        self.store = JsonFileStore(path, [])

    def load_all(self) -> list[dict[str, Any]]:
        records = self.store.read()
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise DataStoreError("Mock leads must be a JSON array of objects")
        return records

    def find_by_customer_id(self, customer_id: str) -> dict[str, Any] | None:
        return next(
            (record for record in self.load_all() if record.get("customer_id") == customer_id),
            None,
        )