"""Public API error schemas isolated from internal exception details."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    """Structured error body returned across public API error responses."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1, max_length=64)
    message: str = Field(..., min_length=1)
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    """Top-level JSON error envelope for public API error responses."""

    model_config = ConfigDict(extra="forbid")

    error: ErrorDetail
