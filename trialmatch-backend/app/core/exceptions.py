from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for all typed application errors.

    Handlers in main.py convert these to RFC 7807 problem+json responses.
    """

    status_code: int = 500
    error_type: str = "internal_error"

    def __init__(self, detail: str, **extras: Any) -> None:
        self.detail = detail
        self.extras = extras
        super().__init__(detail)


class NotFoundError(AppError):
    status_code = 404
    error_type = "not_found"


class ValidationError(AppError):
    status_code = 422
    error_type = "validation_error"


class ConflictError(AppError):
    status_code = 409
    error_type = "conflict"


class ForbiddenError(AppError):
    status_code = 403
    error_type = "forbidden"


class UnauthorizedError(AppError):
    status_code = 401
    error_type = "unauthorized"


class AuditChainError(AppError):
    """Raised when the audit hash chain fails integrity verification."""

    status_code = 500
    error_type = "audit_chain_error"


class NLPParseError(AppError):
    """Raised when Claude returns output that fails schema validation."""

    status_code = 422
    error_type = "nlp_parse_error"


class OntologyError(AppError):
    """Raised when a clinical code cannot be verified against an ontology."""

    status_code = 422
    error_type = "ontology_error"
