from decimal import Decimal
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, CheckConstraint, Numeric, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.inventory import Inventory
    from app.models.inventory_movement import InventoryMovement
    from app.models.order_item import OrderItem


class Product(TimestampMixin, Base):
    """Retail catalog item with authoritative pricing."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    sku: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    inventory: Mapped["Inventory"] = relationship(
        back_populates="product",
        uselist=False,
    )
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="product")
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(
        back_populates="product"
    )
