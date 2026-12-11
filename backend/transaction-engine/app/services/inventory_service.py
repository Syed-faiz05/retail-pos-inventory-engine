from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    DomainValidationError,
    InsufficientStockError,
    NotFoundError,
)
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.repositories.inventory_repository import InventoryRepository
from app.schemas.common import PaginationMeta
from app.schemas.inventory import (
    InventoryAdjustmentRequest,
    InventoryAdjustmentResponse,
    InventoryListResponse,
    InventoryMovementListResponse,
    InventoryMovementResponse,
    InventoryResponse,
)


def _to_inventory_response(inventory: Inventory) -> InventoryResponse:
    return InventoryResponse(
        id=inventory.id,
        product_id=inventory.product_id,
        sku=inventory.product.sku,
        product_name=inventory.product.name,
        stock_quantity=inventory.stock_quantity,
        version=inventory.version,
        updated_at=inventory.updated_at,
    )


class InventoryService:
    """Business logic for inventory queries and atomic stock adjustments."""

    def __init__(self, repository: InventoryRepository | None = None) -> None:
        self._repo = repository or InventoryRepository()

    def list_inventory(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        search: str | None = None,
    ) -> InventoryListResponse:
        items, total = self._repo.list_paginated(
            session, limit=limit, offset=offset, search=search
        )
        return InventoryListResponse(
            items=[_to_inventory_response(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        )

    def get_inventory(self, session: Session, product_id: UUID) -> InventoryResponse:
        inventory = self._repo.get_by_product_id(session, product_id, for_update=False)
        if inventory is None:
            raise NotFoundError(
                "Inventory record not found for product.",
                details={"product_id": str(product_id)},
            )
        return _to_inventory_response(inventory)

    def list_movements(
        self,
        session: Session,
        product_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> InventoryMovementListResponse:
        inventory = self._repo.get_by_product_id(session, product_id, for_update=False)
        if inventory is None:
            raise NotFoundError(
                "Product inventory not found.",
                details={"product_id": str(product_id)},
            )

        items, total = self._repo.list_movements_by_product_id(
            session,
            product_id,
            limit=limit,
            offset=offset,
        )
        return InventoryMovementListResponse(
            product_id=product_id,
            items=[InventoryMovementResponse.model_validate(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        )

    def adjust_inventory(
        self,
        session: Session,
        payload: InventoryAdjustmentRequest,
    ) -> InventoryAdjustmentResponse:
        try:
            resolved_terminal_id = self._resolve_terminal_id(session, payload)

            # Acquire row lock (FOR UPDATE on PostgreSQL) inside this transaction.
            inventory = self._repo.get_by_product_id(
                session,
                payload.product_id,
                for_update=True,
            )
            if inventory is None:
                raise NotFoundError(
                    "Inventory record not found for product.",
                    details={"product_id": str(payload.product_id)},
                )

            if inventory.stock_quantity + payload.delta_quantity < 0:
                raise InsufficientStockError(
                    "Adjustment would result in negative stock.",
                    details={
                        "product_id": str(payload.product_id),
                        "current_stock": inventory.stock_quantity,
                        "requested_delta": payload.delta_quantity,
                    },
                )

            updated = self._repo.apply_atomic_stock_delta(
                session,
                inventory_id=inventory.id,
                delta_quantity=payload.delta_quantity,
            )
            if updated is None:
                raise InsufficientStockError(
                    "Adjustment would result in negative stock.",
                    details={"product_id": str(payload.product_id)},
                )

            new_balance, new_version, updated_at = updated
            movement_type = payload.movement_type or (
                "RESTOCK" if payload.delta_quantity > 0 else "ADJUSTMENT"
            )

            movement = InventoryMovement(
                product_id=inventory.product_id,
                terminal_id=resolved_terminal_id,
                movement_type=movement_type,
                delta_quantity=payload.delta_quantity,
                balance_after=new_balance,
                reason=payload.reason,
            )
            session.add(movement)
            session.flush()
            session.commit()
            session.refresh(inventory)
            session.refresh(movement)

            inventory_response = _to_inventory_response(inventory)
            movement_response = InventoryMovementResponse.model_validate(movement)
            return InventoryAdjustmentResponse(
                inventory=inventory_response,
                movement=movement_response,
            )
        except IntegrityError as exc:
            session.rollback()
            raise InsufficientStockError(
                "Inventory constraint prevented adjustment.",
                details={"product_id": str(payload.product_id)},
            ) from exc
        except Exception:
            session.rollback()
            raise

    def _resolve_terminal_id(
        self,
        session: Session,
        payload: InventoryAdjustmentRequest,
    ) -> UUID | None:
        if payload.terminal_id is not None:
            terminal = self._repo.get_terminal_by_id(session, payload.terminal_id)
            if terminal is None:
                raise NotFoundError(
                    "POS terminal not found.",
                    details={"terminal_id": str(payload.terminal_id)},
                )
            if not terminal.is_active:
                raise DomainValidationError(
                    "POS terminal is inactive.",
                    details={"terminal_id": str(payload.terminal_id)},
                )
            return terminal.id

        if payload.terminal_code is not None:
            terminal = self._repo.get_terminal_by_code(session, payload.terminal_code)
            if terminal is None:
                raise NotFoundError(
                    "POS terminal not found.",
                    details={"terminal_code": payload.terminal_code},
                )
            if not terminal.is_active:
                raise DomainValidationError(
                    "POS terminal is inactive.",
                    details={"terminal_code": payload.terminal_code},
                )
            return terminal.id

        return None
