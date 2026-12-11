from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.mixins import utc_now
from app.models.pos_terminal import PosTerminal
from app.models.product import Product


class InventoryRepository:
    """Data-access layer for Inventory, PosTerminal lookup, and InventoryMovement ledger."""

    def list_paginated(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        search: str | None = None,
    ) -> tuple[list[Inventory], int]:
        filters = []
        if search:
            term = f"%{search.strip()}%"
            filters.append(or_(Product.sku.ilike(term), Product.name.ilike(term)))

        count_stmt = select(func.count(Inventory.id)).join(Inventory.product)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(session.execute(count_stmt).scalar_one())

        stmt = (
            select(Inventory)
            .join(Inventory.product)
            .options(joinedload(Inventory.product))
            .where(*filters)
            .order_by(Product.sku.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(session.execute(stmt).scalars().all())
        return items, total

    def get_by_product_id(
        self,
        session: Session,
        product_id: UUID,
        *,
        for_update: bool = False,
    ) -> Inventory | None:
        stmt = (
            select(Inventory)
            .options(joinedload(Inventory.product))
            .where(Inventory.product_id == product_id)
        )
        if for_update:
            # Lock only the inventory row so PostgreSQL allows the joined product load
            # without raising NotSupportedError on the nullable side of an outer join.
            stmt = stmt.with_for_update(of=Inventory)
        return session.execute(stmt).scalar_one_or_none()

    def apply_atomic_stock_delta(
        self,
        session: Session,
        *,
        inventory_id: UUID,
        delta_quantity: int,
    ) -> tuple[int, int, datetime] | None:
        """Atomically update stock_quantity only if resulting balance stays non-negative."""
        stmt = (
            update(Inventory)
            .where(
                Inventory.id == inventory_id,
                Inventory.stock_quantity + delta_quantity >= 0,
            )
            .values(
                stock_quantity=Inventory.stock_quantity + delta_quantity,
                version=Inventory.version + 1,
                updated_at=utc_now(),
            )
            .returning(Inventory.stock_quantity, Inventory.version, Inventory.updated_at)
        )
        row = session.execute(stmt).one_or_none()
        if row is None:
            return None
        return int(row[0]), int(row[1]), row[2]

    def list_movements_by_product_id(
        self,
        session: Session,
        product_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[InventoryMovement], int]:
        total = int(
            session.execute(
                select(func.count(InventoryMovement.id)).where(
                    InventoryMovement.product_id == product_id
                )
            ).scalar_one()
        )
        stmt = (
            select(InventoryMovement)
            .where(InventoryMovement.product_id == product_id)
            .order_by(InventoryMovement.created_at.desc(), InventoryMovement.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(session.execute(stmt).scalars().all())
        return items, total

    def get_terminal_by_id(self, session: Session, terminal_id: UUID) -> PosTerminal | None:
        stmt = select(PosTerminal).where(PosTerminal.id == terminal_id)
        return session.execute(stmt).scalar_one_or_none()

    def get_terminal_by_code(
        self, session: Session, terminal_code: str
    ) -> PosTerminal | None:
        stmt = select(PosTerminal).where(PosTerminal.terminal_code == terminal_code)
        return session.execute(stmt).scalar_one_or_none()
