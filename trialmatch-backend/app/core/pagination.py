from __future__ import annotations

from pydantic import BaseModel, Field


class PaginationParams(BaseModel):
    """Common query parameters for paginated list endpoints."""

    page: int = Field(default=1, ge=1, description="1-based page number")
    page_size: int = Field(default=20, ge=1, le=200, description="Items per page")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size
