"""SQLAlchemy ORM models package.

All model modules placed under ``app.models`` are exported here and automatically
discovered by ``database/migrations/env.py`` before Alembic reads ``Base.metadata``.
"""

from app.models.idempotency_key import IdempotencyKey
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.pos_terminal import PosTerminal
from app.models.product import Product

__all__ = [
    "IdempotencyKey",
    "Inventory",
    "InventoryMovement",
    "Order",
    "OrderItem",
    "PosTerminal",
    "Product",
]
