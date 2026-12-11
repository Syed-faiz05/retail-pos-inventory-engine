from datetime import datetime
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import PaginationMeta

TERMINAL_CODE_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class TerminalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    terminal_code: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="Unique POS terminal identifier (e.g., POS-01)",
        examples=["POS-01"],
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Human-readable register name",
        examples=["Front Register 1"],
    )
    is_active: bool = Field(default=True, description="Whether this terminal can process orders")

    @field_validator("terminal_code")
    @classmethod
    def validate_terminal_code(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or not TERMINAL_CODE_PATTERN.match(cleaned):
            raise ValueError(
                "terminal_code must be non-empty and contain only letters, digits, '.', '_', or '-'."
            )
        return cleaned

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Terminal name must not be blank.")
        return cleaned


class TerminalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    terminal_code: str
    name: str
    is_active: bool
    created_at: datetime


class TerminalListResponse(BaseModel):
    items: list[TerminalResponse]
    pagination: PaginationMeta
