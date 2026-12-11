from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.inventory import Inventory
from app.models.product import Product


class ProductRepository:
    """Data-access layer for Product records."""

    def get_by_id(self, session: Session, product_id: UUID) -> Product | None:
        stmt = (
            select(Product)
            .options(joinedload(Product.inventory))
            .where(Product.id == product_id)
        )
        return session.execute(stmt).scalar_one_or_none()

    def get_by_sku(self, session: Session, sku: str) -> Product | None:
        stmt = select(Product).where(Product.sku == sku)
        return session.execute(stmt).scalar_one_or_none()

    def list_paginated(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        is_active: bool | None = None,
        search: str | None = None,
    ) -> tuple[list[Product], int]:
        filters = []
        if is_active is not None:
            filters.append(Product.is_active == is_active)
        if search:
            term = f"%{search.strip()}%"
            filters.append(or_(Product.sku.ilike(term), Product.name.ilike(term)))

        count_stmt = select(func.count(Product.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(session.execute(count_stmt).scalar_one())

        items_stmt = (
            select(Product)
            .options(joinedload(Product.inventory))
            .where(*filters)
            .order_by(Product.created_at.desc(), Product.id.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(session.execute(items_stmt).scalars().all())
        return items, total
