"""Structured operational telemetry helper with PII/payload isolation."""

from __future__ import annotations

import json
import logging
from typing import Any


def _sanitize_field_value(key: str, value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float):
        return value
    text = str(value)
    if key in {"submitted_barcode", "barcode"} and (
        len(text) > 64 or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text)
    ):
        return "<redacted_invalid_barcode>"
    if len(text) > 256:
        return f"{text[:253]}..."
    return text


def emit_operational_event(
    target_logger: logging.Logger,
    *,
    event: str,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    """Emit a single sanitized compact JSON telemetry record via stdlib logging."""
    payload: dict[str, Any] = {"event": event}
    for key in sorted(fields):
        payload[key] = _sanitize_field_value(key, fields[key])
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    target_logger.log(level, serialized, extra={"operational_event": payload})
