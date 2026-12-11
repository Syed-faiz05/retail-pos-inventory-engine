from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager, joinedload, selectinload

from app.models.inventory import Inventory
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.pos_terminal import PosTerminal


class OrderRepository:
    """Data-access layer for Orders, OrderItems, and deterministic Inventory locking."""

    def get_by_id(self, session: Session, order_id: UUID) -> Order | None:
        stmt = (
            select(Order)
            .options(
                joinedload(Order.terminal),
                selectinload(Order.items).joinedload(OrderItem.product),
            )
            .where(Order.id == order_id)
        )
        return session.execute(stmt).scalar_one_or_none()

    def list_paginated(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        terminal_id: UUID | None = None,
        terminal_code: str | None = None,
        status: str | None = None,
    ) -> tuple[list[Order], int]:
        filters = []
        needs_terminal_join = terminal_code is not None
        if terminal_id is not None:
            filters.append(Order.terminal_id == terminal_id)
        if terminal_code is not None:
            filters.append(PosTerminal.terminal_code == terminal_code)
        if status is not None:
            filters.append(Order.status == status)

        count_stmt = select(func.count(Order.id))
        if needs_terminal_join:
            count_stmt = count_stmt.join(Order.terminal)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(session.execute(count_stmt).scalar_one())

        items_stmt = (
            select(Order)
            .options(
                joinedload(Order.terminal),
                selectinload(Order.items).joinedload(OrderItem.product),
            )
        )
        if needs_terminal_join:
            items_stmt = items_stmt.join(Order.terminal)
        if filters:
            items_stmt = items_stmt.where(*filters)

        items_stmt = (
            items_stmt.order_by(Order.created_at.desc(), Order.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(session.execute(items_stmt).scalars().all())
        return items, total

    def lock_inventories_ordered(
        self,
        session: Session,
        product_ids: list[UUID],
    ) -> list[Inventory]:
        """Lock inventory rows in deterministic product_id order to prevent deadlocks."""
        ordered_ids = sorted(product_ids, key=lambda pid: str(pid))
        stmt = (
            select(Inventory)
            .join(Inventory.product)
            .options(contains_eager(Inventory.product))
            .where(Inventory.product_id.in_(ordered_ids))
            .order_by(Inventory.product_id.asc())
            .with_for_update(of=Inventory)
        )
        return list(session.execute(stmt).scalars().all())
