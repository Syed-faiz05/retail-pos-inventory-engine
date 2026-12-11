from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    DomainValidationError,
    IdempotencyConflictError,
    InsufficientStockError,
    NotFoundError,
)
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.mixins import utc_now
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.pos_terminal import PosTerminal
from app.repositories.idempotency_repository import IdempotencyRepository
from app.repositories.inventory_repository import InventoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.terminal_repository import TerminalRepository
from app.schemas.common import PaginationMeta
from app.schemas.order import (
    OrderCreate,
    OrderItemCreate,
    OrderItemResponse,
    OrderListResponse,
    OrderResponse,
)

CENTS_QUANTIZER = Decimal("0.01")


def _compute_request_hash(terminal_id: UUID, items: list[OrderItemCreate]) -> str:
    canonical_items = sorted(
        ((str(item.product_id), item.quantity) for item in items),
        key=lambda entry: entry[0],
    )
    canonical_payload = {
        "terminal_id": str(terminal_id),
        "items": [{"product_id": pid, "quantity": qty} for pid, qty in canonical_items],
    }
    encoded = json.dumps(canonical_payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _to_order_response(order: Order) -> OrderResponse:
    item_responses = [
        OrderItemResponse(
            id=item.id,
            product_id=item.product_id,
            sku=item.product.sku,
            product_name=item.product.name,
            quantity=item.quantity,
            unit_price=item.unit_price,
            line_total=item.line_total,
        )
        for item in sorted(order.items, key=lambda entry: str(entry.product_id))
    ]
    return OrderResponse(
        id=order.id,
        terminal_id=order.terminal_id,
        terminal_code=order.terminal.terminal_code,
        idempotency_key=order.idempotency_key,
        status=order.status,
        subtotal_amount=order.total_amount,
        total_amount=order.total_amount,
        items=item_responses,
        created_at=order.created_at,
    )


class OrderService:
    """Atomic checkout engine with deterministic locking and PostgreSQL idempotency."""

    def __init__(
        self,
        *,
        order_repo: OrderRepository | None = None,
        terminal_repo: TerminalRepository | None = None,
        product_repo: ProductRepository | None = None,
        inventory_repo: InventoryRepository | None = None,
        idempotency_repo: IdempotencyRepository | None = None,
    ) -> None:
        self._order_repo = order_repo or OrderRepository()
        self._terminal_repo = terminal_repo or TerminalRepository()
        self._product_repo = product_repo or ProductRepository()
        self._inventory_repo = inventory_repo or InventoryRepository()
        self._idempotency_repo = idempotency_repo or IdempotencyRepository()

    def create_order(
        self,
        session: Session,
        payload: OrderCreate,
        *,
        header_idempotency_key: str | None = None,
    ) -> tuple[OrderResponse, bool]:
        idempotency_key = self._resolve_idempotency_key(payload, header_idempotency_key)
        terminal = self._resolve_active_terminal(session, payload)
        request_hash = _compute_request_hash(terminal.id, payload.items)

        try:
            claimed_idem, existing_idem = self._idempotency_repo.claim_or_fetch_existing(
                session,
                terminal_id=terminal.id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
            )

            if claimed_idem is None:
                if existing_idem is None:
                    raise IdempotencyConflictError(
                        "Failed to acquire or resolve idempotency record.",
                        details={"idempotency_key": idempotency_key},
                    )
                if existing_idem.request_hash != request_hash:
                    session.rollback()
                    raise IdempotencyConflictError(
                        "Idempotency key already used with a different request payload.",
                        details={"idempotency_key": idempotency_key},
                    )
                if (
                    existing_idem.status == "COMPLETED"
                    and existing_idem.response_body is not None
                ):
                    session.rollback()
                    return OrderResponse.model_validate(existing_idem.response_body), True

                session.rollback()
                raise IdempotencyConflictError(
                    "Request with this idempotency key cannot be replayed.",
                    details={
                        "idempotency_key": idempotency_key,
                        "status": existing_idem.status,
                    },
                )

            ordered_items = sorted(payload.items, key=lambda item: str(item.product_id))
            ordered_product_ids = [item.product_id for item in ordered_items]
            locked_inventories = self._order_repo.lock_inventories_ordered(
                session, ordered_product_ids
            )
            inv_by_product_id: dict[UUID, Inventory] = {
                inv.product_id: inv for inv in locked_inventories
            }

            if len(inv_by_product_id) != len(ordered_product_ids):
                missing_ids = [
                    pid for pid in ordered_product_ids if pid not in inv_by_product_id
                ]
                first_missing = missing_ids[0]
                product_exists = self._product_repo.get_by_id(session, first_missing)
                if product_exists is None:
                    raise NotFoundError(
                        "Product not found.",
                        details={"product_id": str(first_missing)},
                    )
                raise NotFoundError(
                    "Inventory record not found for product.",
                    details={"product_id": str(first_missing)},
                )

            # Validate active product status and sufficient stock across the entire cart first.
            computed_lines: list[tuple[OrderItemCreate, Inventory, Decimal, Decimal]] = []
            subtotal_amount = Decimal("0.00")

            for item in ordered_items:
                inventory = inv_by_product_id[item.product_id]
                product = inventory.product
                if not product.is_active:
                    raise DomainValidationError(
                        f"Product '{product.sku}' is inactive and cannot be sold.",
                        details={"product_id": str(product.id), "sku": product.sku},
                    )
                if inventory.stock_quantity < item.quantity:
                    raise InsufficientStockError(
                        f"Insufficient stock for product '{product.sku}'.",
                        details={
                            "product_id": str(product.id),
                            "sku": product.sku,
                            "available_stock": inventory.stock_quantity,
                            "requested_quantity": item.quantity,
                        },
                    )

                unit_price = product.unit_price.quantize(
                    CENTS_QUANTIZER, rounding=ROUND_HALF_UP
                )
                line_total = (unit_price * Decimal(item.quantity)).quantize(
                    CENTS_QUANTIZER, rounding=ROUND_HALF_UP
                )
                subtotal_amount = (subtotal_amount + line_total).quantize(
                    CENTS_QUANTIZER, rounding=ROUND_HALF_UP
                )
                computed_lines.append((item, inventory, unit_price, line_total))

            total_amount = subtotal_amount
            order_id = uuid4()
            order_created_at = utc_now()
            order = Order(
                id=order_id,
                terminal_id=terminal.id,
                idempotency_key=idempotency_key,
                status="COMPLETED",
                total_amount=total_amount,
                created_at=order_created_at,
            )
            session.add(order)

            pending_rows: list[object] = []
            response_items: list[OrderItemResponse] = []
            for item, inventory, unit_price, line_total in computed_lines:
                updated = self._inventory_repo.apply_atomic_stock_delta(
                    session,
                    inventory_id=inventory.id,
                    delta_quantity=-item.quantity,
                )
                if updated is None:
                    raise InsufficientStockError(
                        f"Insufficient stock for product '{inventory.product.sku}'.",
                        details={"product_id": str(inventory.product_id)},
                    )
                new_balance, _new_version, _updated_at = updated

                order_item_id = uuid4()
                order_item = OrderItem(
                    id=order_item_id,
                    order_id=order_id,
                    product_id=item.product_id,
                    quantity=item.quantity,
                    unit_price=unit_price,
                    line_total=line_total,
                )
                movement = InventoryMovement(
                    id=uuid4(),
                    product_id=item.product_id,
                    order_id=order_id,
                    terminal_id=terminal.id,
                    movement_type="SALE",
                    delta_quantity=-item.quantity,
                    balance_after=new_balance,
                    reason=f"Order {order_id} checkout",
                    created_at=order_created_at,
                )
                pending_rows.append(order_item)
                pending_rows.append(movement)

                response_items.append(
                    OrderItemResponse(
                        id=order_item_id,
                        product_id=order_item.product_id,
                        sku=inventory.product.sku,
                        product_name=inventory.product.name,
                        quantity=order_item.quantity,
                        unit_price=order_item.unit_price,
                        line_total=order_item.line_total,
                    )
                )

            session.add_all(pending_rows)

            order_response = OrderResponse(
                id=order_id,
                terminal_id=terminal.id,
                terminal_code=terminal.terminal_code,
                idempotency_key=order.idempotency_key,
                status=order.status,
                subtotal_amount=subtotal_amount,
                total_amount=total_amount,
                items=response_items,
                created_at=order_created_at,
            )

            claimed_idem.status = "COMPLETED"
            claimed_idem.response_status_code = 201
            claimed_idem.response_body = order_response.model_dump(mode="json")

            session.commit()
            return order_response, False
        except IntegrityError as exc:
            session.rollback()
            raise IdempotencyConflictError(
                "Order transaction conflicted with an existing unique record.",
                details={"idempotency_key": idempotency_key},
            ) from exc
        except Exception:
            session.rollback()
            raise

    def get_order(self, session: Session, order_id: UUID) -> OrderResponse:
        order = self._order_repo.get_by_id(session, order_id)
        if order is None:
            raise NotFoundError(
                "Order not found.",
                details={"order_id": str(order_id)},
            )
        return _to_order_response(order)

    def list_orders(
        self,
        session: Session,
        *,
        limit: int,
        offset: int,
        terminal_id: UUID | None = None,
        terminal_code: str | None = None,
        status: str | None = None,
    ) -> OrderListResponse:
        items, total = self._order_repo.list_paginated(
            session,
            limit=limit,
            offset=offset,
            terminal_id=terminal_id,
            terminal_code=terminal_code,
            status=status,
        )
        return OrderListResponse(
            items=[_to_order_response(order) for order in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        )

    def _resolve_idempotency_key(
        self,
        payload: OrderCreate,
        header_idempotency_key: str | None,
    ) -> str:
        header_clean = (
            header_idempotency_key.strip()
            if header_idempotency_key is not None and header_idempotency_key.strip()
            else None
        )
        body_clean = payload.idempotency_key

        if header_clean is None and body_clean is None:
            raise DomainValidationError(
                "Idempotency-Key header or idempotency_key field is required."
            )
        if header_clean is not None and body_clean is not None and header_clean != body_clean:
            raise DomainValidationError(
                "Idempotency-Key header does not match body idempotency_key."
            )
        resolved = header_clean or body_clean
        assert resolved is not None
        if len(resolved) > 128:
            raise DomainValidationError(
                "Idempotency-Key must not exceed 128 characters."
            )
        return resolved

    def _resolve_active_terminal(
        self,
        session: Session,
        payload: OrderCreate,
    ) -> PosTerminal:
        if payload.terminal_id is not None:
            terminal = self._terminal_repo.get_by_id(session, payload.terminal_id)
            if terminal is None:
                raise NotFoundError(
                    "POS terminal not found.",
                    details={"terminal_id": str(payload.terminal_id)},
                )
        else:
            assert payload.terminal_code is not None
            terminal = self._terminal_repo.get_by_code(session, payload.terminal_code)
            if terminal is None:
                raise NotFoundError(
                    "POS terminal not found.",
                    details={"terminal_code": payload.terminal_code},
                )

        if not terminal.is_active:
            raise DomainValidationError(
                f"POS terminal '{terminal.terminal_code}' is inactive.",
                details={
                    "terminal_id": str(terminal.id),
                    "terminal_code": terminal.terminal_code,
                },
            )
        return terminal
