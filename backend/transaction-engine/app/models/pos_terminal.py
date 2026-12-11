from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import CreatedAtMixin

if TYPE_CHECKING:
    from app.models.idempotency_key import IdempotencyKey
    from app.models.inventory_movement import InventoryMovement
    from app.models.order import Order


class PosTerminal(CreatedAtMixin, Base):
    """Registered POS checkout terminal (e.g., POS-01 through POS-05)."""

    __tablename__ = "pos_terminals"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    terminal_code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    orders: Mapped[list["Order"]] = relationship(back_populates="terminal")
    idempotency_keys: Mapped[list["IdempotencyKey"]] = relationship(
        back_populates="terminal"
    )
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(
        back_populates="terminal"
    )
