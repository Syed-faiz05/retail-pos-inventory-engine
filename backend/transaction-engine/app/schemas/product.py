from datetime import datetime
from decimal import Decimal
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import PaginationMeta

SKU_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Unique stock keeping unit code (letters, digits, '.', '_', '-')",
        examples=["MILK-1L"],
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=150,
        description="Product display name",
        examples=["Whole Milk 1L"],
    )
    unit_price: Decimal = Field(
        ...,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
        description="Authoritative non-negative unit price",
        examples=["3.50"],
    )
    is_active: bool = Field(default=True, description="Whether the product is active for sale")

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or not SKU_PATTERN.match(cleaned):
            raise ValueError(
                "SKU must be non-empty and contain only letters, digits, '.', '_', or '-'."
            )
        return cleaned

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Product name must not be blank.")
        return cleaned


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150)
    unit_price: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    is_active: bool | None = Field(default=None)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Product name must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_at_least_one_field(self) -> "ProductUpdate":
        if self.name is None and self.unit_price is None and self.is_active is None:
            raise ValueError("At least one field (name, unit_price, is_active) must be provided.")
        return self


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sku: str
    name: str
    unit_price: Decimal
    is_active: bool
    stock_quantity: int
    created_at: datetime
    updated_at: datetime


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    pagination: PaginationMeta
