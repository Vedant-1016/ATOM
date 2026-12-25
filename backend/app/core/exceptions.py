from __future__ import annotations

from typing import Any


class AtomError(Exception):
    """Base domain exception mapped to structured HTTP error envelopes."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "atom_error",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class NotFoundError(AtomError):
    def __init__(self, message: str = "Resource not found", details: dict[str, Any] | None = None):
        super().__init__(message, code="not_found", status_code=404, details=details)


class ConflictError(AtomError):
    def __init__(self, message: str = "Resource conflict", details: dict[str, Any] | None = None):
        super().__init__(message, code="conflict", status_code=409, details=details)


class UnauthorizedError(AtomError):
    def __init__(self, message: str = "Authentication required"):
        super().__init__(message, code="unauthorized", status_code=401)


class ForbiddenError(AtomError):
    def __init__(self, message: str = "Action forbidden", details: dict[str, Any] | None = None):
        super().__init__(message, code="forbidden", status_code=403, details=details)


class ValidationError(AtomError):
    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, code="validation_error", status_code=422, details=details)


class StorageError(AtomError):
    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, code="storage_error", status_code=500, details=details)
