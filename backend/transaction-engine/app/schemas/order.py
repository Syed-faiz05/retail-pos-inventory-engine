from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import PaginationMeta


class OrderItemCreate(BaseModel):
    # Ignore any client-supplied price/total fields; authoritative prices come from PostgreSQL.
    model_config = ConfigDict(extra="ignore")

    product_id: UUID = Field(..., description="Catalog product UUID")
    quantity: int = Field(..., gt=0, description="Positive quantity to purchase")


class OrderCreate(BaseModel):
    # Ignore client-supplied totals/statuses; authoritative totals and statuses are computed server-side.
    model_config = ConfigDict(extra="ignore")

    terminal_id: UUID | None = Field(
        default=None,
        description="POS terminal UUID (provide terminal_id or terminal_code)",
    )
    terminal_code: str | None = Field(
        default=None,
        min_length=1,
        max_length=32,
        description="POS terminal code such as POS-01 (provide terminal_id or terminal_code)",
    )
    idempotency_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        description="Optional idempotency key if not passed via Idempotency-Key header",
    )
    items: list[OrderItemCreate] = Field(
        ...,
        min_length=1,
        description="Non-empty list of distinct products and quantities to purchase",
    )

    @field_validator("terminal_code")
    @classmethod
    def validate_terminal_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("terminal_code must not be blank.")
        return cleaned

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("idempotency_key must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_terminal_and_unique_products(self) -> "OrderCreate":
        if self.terminal_id is not None and self.terminal_code is not None:
            raise ValueError("Provide either terminal_id or terminal_code, not both.")
        if self.terminal_id is None and self.terminal_code is None:
            raise ValueError("Either terminal_id or terminal_code is required.")

        seen_products: set[UUID] = set()
        for item in self.items:
            if item.product_id in seen_products:
                raise ValueError(
                    f"Duplicate product_id '{item.product_id}' in order items is not allowed."
                )
            seen_products.add(item.product_id)

        return self


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    sku: str
    product_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    terminal_id: UUID
    terminal_code: str
    idempotency_key: str
    status: str
    subtotal_amount: Decimal
    total_amount: Decimal
    items: list[OrderItemResponse]
    created_at: datetime


class OrderListResponse(BaseModel):
    items: list[OrderResponse]
    pagination: PaginationMeta
