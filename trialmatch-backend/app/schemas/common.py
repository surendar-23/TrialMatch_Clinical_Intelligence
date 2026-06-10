"""Shared schema components: pagination, error, health."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated list response."""

    items: list[T] = Field(description="Page of results")
    total: int = Field(description="Total number of matching records")
    page: int = Field(ge=1, description="Current 1-based page number")
    page_size: int = Field(ge=1, description="Number of items per page")
    pages: int = Field(description="Total number of pages")


class ErrorResponse(BaseModel):
    """RFC 7807 Problem Details response body."""

    type: str = Field(
        default="about:blank",
        description="URI reference that identifies the problem type",
    )
    title: str = Field(description="Short, human-readable summary of the problem type")
    status: int = Field(description="HTTP status code")
    detail: str | None = Field(
        default=None,
        description="Human-readable explanation specific to this occurrence",
    )
    instance: str | None = Field(
        default=None,
        description="URI reference that identifies the specific occurrence of the problem",
    )


class HealthResponse(BaseModel):
    """Application health-check response."""

    status: str = Field(description="Overall health status: ok or degraded")
    version: str | None = Field(
        default=None, description="Application version string"
    )
    db: str | None = Field(
        default=None, description="Database connectivity status: ok or error"
    )
