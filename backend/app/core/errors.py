"""Domain exceptions mapped to HTTP responses in :mod:`app.main`."""

from __future__ import annotations


class QEError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, **details: object) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class ValidationFailure(QEError):
    status_code = 422
    code = "validation_failed"


class NumericalError(QEError):
    """A numerical computation produced a result outside tolerance (e.g. negative eigenvalues)."""

    status_code = 422
    code = "numerical_error"


class ResourceLimitExceeded(QEError):
    status_code = 413
    code = "resource_limit_exceeded"


class NotFound(QEError):
    status_code = 404
    code = "not_found"


class Unsupported(QEError):
    status_code = 422
    code = "unsupported"


class Cancelled(QEError):
    status_code = 409
    code = "cancelled"
