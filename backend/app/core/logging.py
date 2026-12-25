from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_SECRET_KEYS = {
    "password",
    "password_hash",
    "secret",
    "secret_key",
    "api_key",
    "access_token",
    "refresh_token",
    "authorization",
    "cookie",
    "client_secret",
    "s3_secret_access_key",
    "encryption_key",
    "token",
}

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_SK_RE = re.compile(r"\b(sk|gsk|or|ghp|AIza)[-_A-Za-z0-9]{16,}\b")


def redact_value(value: Any) -> Any:
    """Recursively redact sensitive keys and token patterns before logging."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            if str(k).lower() in _SECRET_KEYS:
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = redact_value(v)
        return sanitized
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        text = _BEARER_RE.sub(r"\1[REDACTED]", value)
        text = _SK_RE.sub("[REDACTED_TOKEN]", text)
        return text
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_value(record.getMessage()),
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = record.request_id
        if hasattr(record, "extra_data"):
            payload["data"] = redact_value(record.extra_data)
        if record.exc_info:
            payload["exception"] = redact_value(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    root.setLevel(level)
