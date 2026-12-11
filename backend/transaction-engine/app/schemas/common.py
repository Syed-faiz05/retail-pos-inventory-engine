from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str = Field(..., description="Machine-readable error identifier")
    message: str = Field(..., description="Human-readable error description")
    details: Any | None = Field(default=None, description="Optional structured context")


class ErrorEnvelope(BaseModel):
    error: ErrorDetail


class PaginationMeta(BaseModel):
    total: int = Field(..., ge=0, description="Total matching records")
    limit: int = Field(..., ge=1, description="Maximum items returned per page")
    offset: int = Field(..., ge=0, description="Number of items skipped")
