from decimal import Decimal
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import CreatedAtMixin

if TYPE_CHECKING:
    from app.models.inventory_movement import InventoryMovement
    from app.models.order_item import OrderItem
    from app.models.pos_terminal import PosTerminal


class Order(CreatedAtMixin, Base):
    """Atomic checkout transaction header."""

    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint(
            "terminal_id",
            "idempotency_key",
            name="uq_orders_terminal_idempotency_key",
        ),
        CheckConstraint(
            "status IN ('COMPLETED', 'CANCELLED')",
            name="valid_order_status",
        ),
        CheckConstraint("total_amount >= 0", name="total_amount_non_negative"),
        Index("ix_orders_created_at", "created_at"),
        Index("ix_orders_terminal_id_created_at", "terminal_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    terminal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pos_terminals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="COMPLETED",
        server_default=text("'COMPLETED'"),
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    terminal: Mapped["PosTerminal"] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
    )
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(
        back_populates="order"
    )
