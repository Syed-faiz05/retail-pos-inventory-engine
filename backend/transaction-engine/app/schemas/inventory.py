from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import PaginationMeta

AdjustmentMovementType = Literal["RESTOCK", "ADJUSTMENT", "INITIAL_SEED"]


class InventoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    sku: str
    product_name: str
    stock_quantity: int
    version: int
    updated_at: datetime


class InventoryListResponse(BaseModel):
    items: list[InventoryResponse]
    pagination: PaginationMeta


class InventoryAdjustmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID = Field(..., description="Target product UUID")
    delta_quantity: int = Field(
        ...,
        description="Non-zero stock change (positive to add, negative to reduce)",
        examples=[25],
    )
    reason: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="Required audit reason for this stock adjustment",
        examples=["Morning supplier restock"],
    )
    movement_type: AdjustmentMovementType | None = Field(
        default=None,
        description="Optional ledger classification; defaults to RESTOCK (>0) or ADJUSTMENT (<0)",
    )
    terminal_id: UUID | None = Field(
        default=None,
        description="Optional POS terminal UUID initiating the adjustment",
    )
    terminal_code: str | None = Field(
        default=None,
        min_length=1,
        max_length=32,
        description="Optional POS terminal code (e.g., POS-01) if terminal_id is omitted",
    )

    @field_validator("delta_quantity")
    @classmethod
    def validate_non_zero_delta(cls, value: int) -> int:
        if value == 0:
            raise ValueError("delta_quantity must be non-zero.")
        return value

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("reason must contain at least 3 non-whitespace characters.")
        return cleaned

    @field_validator("terminal_code")
    @classmethod
    def validate_terminal_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("terminal_code must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_terminal_identifiers(self) -> "InventoryAdjustmentRequest":
        if self.terminal_id is not None and self.terminal_code is not None:
            raise ValueError("Provide either terminal_id or terminal_code, not both.")
        return self


class InventoryMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    order_id: UUID | None
    terminal_id: UUID | None
    movement_type: str
    delta_quantity: int
    balance_after: int
    reason: str | None
    created_at: datetime


class InventoryAdjustmentResponse(BaseModel):
    inventory: InventoryResponse
    movement: InventoryMovementResponse


class InventoryMovementListResponse(BaseModel):
    product_id: UUID
    items: list[InventoryMovementResponse]
    pagination: PaginationMeta
