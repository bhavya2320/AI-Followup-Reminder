"""Lead validation boundary."""

from typing import Any

from pydantic import ValidationError

from .models import LeadRecord


def validate_lead(value: Any) -> LeadRecord:
    """Validate and normalize an untrusted lead mapping."""
    if not isinstance(value, dict):
        raise ValueError("lead must be a JSON object")
    return LeadRecord.model_validate(value)


def safe_validation_codes(error: ValidationError | ValueError) -> list[str]:
    """Return field/error codes without copying personal input into logs."""
    if isinstance(error, ValidationError):
        return sorted({str(item.get("type", "validation_error")) for item in error.errors()})
    return ["invalid_lead"]