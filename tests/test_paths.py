import json
from pathlib import Path

import pytest

from ai_followup_reminder.automation import default_service, resolve_runtime_paths


def test_default_service_loads_mock_data_outside_current_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FOLLOWUP_DATA_DIR", raising=False)
    monkeypatch.delenv("FOLLOWUP_OUTPUT_DIR", raising=False)

    service = default_service()
    records = service.connector.load_all()

    expected_file = Path(__file__).resolve().parents[1] / "data" / "mock_leads.json"
    assert service.connector.store.path == expected_file
    assert len(records) == 4
    assert records[0]["customer_id"] == "CUST-1001"


def test_installed_package_uses_bundled_mock_file_outside_current_directory(tmp_path, monkeypatch):
    install_prefix = tmp_path / "venv"
    fake_module = install_prefix / "Lib" / "site-packages" / "ai_followup_reminder" / "automation.py"
    mock_file = (
        install_prefix
        / "share"
        / "ai-followup-reminder"
        / "data"
        / "mock_leads.json"
    )
    mock_file.parent.mkdir(parents=True)
    mock_file.write_text(
        json.dumps([{"customer_id": "PACKAGED-1", "name": "Packaged Lead"}]),
        encoding="utf-8",
    )
    unrelated_directory = tmp_path / "unrelated-working-directory"
    unrelated_directory.mkdir()
    monkeypatch.chdir(unrelated_directory)

    resolved_file, resolved_output = resolve_runtime_paths(
        fake_module,
        data_prefix=install_prefix,
    )

    assert resolved_file == mock_file
    assert json.loads(resolved_file.read_text(encoding="utf-8"))[0]["customer_id"] == "PACKAGED-1"
    assert resolved_output == install_prefix / "share" / "ai-followup-reminder" / "output"


def test_missing_mock_file_fails_instead_of_initializing_empty_data(tmp_path):
    fake_module = tmp_path / "venv" / "Lib" / "site-packages" / "ai_followup_reminder" / "automation.py"

    with pytest.raises(FileNotFoundError, match="Mock lead JSON data file not found"):
        resolve_runtime_paths(fake_module, data_prefix=tmp_path / "venv")