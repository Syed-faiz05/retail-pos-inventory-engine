from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import DuplicateResourceError, NotFoundError
from app.models.inventory import Inventory
from app.models.product import Product
from app.repositories.product_repository import ProductRepository
from app.schemas.common import PaginationMeta
from app.schemas.product import (
    ProductCreate,
    ProductListResponse,
    ProductResponse,
    ProductUpdate,
)


def _to_product_response(product: Product) -> ProductResponse:
    stock_quantity = product.inventory.stock_quantity if product.inventory is not None else 0
    return ProductResponse(
        id=product.id,
        sku=product.sku,
        name=product.name,
        unit_price=product.unit_price,
        is_active=product.is_active,
        stock_quantity=stock_quantity,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


class ProductService:
    """Business logic for catalog product creation, retrieval, and updates."""

    def __init__(self, repository: ProductRepository | None = None) -> None:
        self._repo = repository or ProductRepository()

    def create_product(self, session: Session, payload: ProductCreate) -> ProductResponse:
        existing = self._repo.get_by_sku(session, payload.sku)
        if existing is not None:
            raise DuplicateResourceError(
                f"Product with SKU '{payload.sku}' already exists.",
                details={"sku": payload.sku},
            )

        product = Product(
            sku=payload.sku,
            name=payload.name,
            unit_price=payload.unit_price,
            is_active=payload.is_active,
        )
        # Products always initialize at 0 stock; stock changes require an audited inventory adjustment.
        product.inventory = Inventory(stock_quantity=0)

        try:
            session.add(product)
            session.commit()
            session.refresh(product)
            session.refresh(product.inventory)
        except IntegrityError as exc:
            session.rollback()
            raise DuplicateResourceError(
                f"Product with SKU '{payload.sku}' already exists.",
                details={"sku": payload.sku},
            ) from exc
        except Exception:
            session.rollback()
            raise

        return _to_product_response(product)

    def get_product(self, session: Session, product_id: UUID) -> ProductResponse:
        product = self._repo.get_by_id(session, product_id)
        if product is None:
            raise NotFoundError(
                "Product not found.",
                details={"product_id": str(product_id)},
            )
        return _to_product_response(product)

    def list_products(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        is_active: bool | None = None,
        search: str | None = None,
    ) -> ProductListResponse:
        items, total = self._repo.list_paginated(
            session,
            limit=limit,
            offset=offset,
            is_active=is_active,
            search=search,
        )
        return ProductListResponse(
            items=[_to_product_response(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        )

    def update_product(
        self,
        session: Session,
        product_id: UUID,
        payload: ProductUpdate,
    ) -> ProductResponse:
        product = self._repo.get_by_id(session, product_id)
        if product is None:
            raise NotFoundError(
                "Product not found.",
                details={"product_id": str(product_id)},
            )

        if payload.name is not None:
            product.name = payload.name
        if payload.unit_price is not None:
            product.unit_price = payload.unit_price
        if payload.is_active is not None:
            product.is_active = payload.is_active

        try:
            session.commit()
            session.refresh(product)
            if product.inventory is not None:
                session.refresh(product.inventory)
        except Exception:
            session.rollback()
            raise

        return _to_product_response(product)
