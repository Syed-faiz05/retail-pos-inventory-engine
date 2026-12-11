from dataclasses import dataclass
from decimal import Decimal
import os
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.models import (
    IdempotencyKey,
    Inventory,
    InventoryMovement,
    Order,
    OrderItem,
    PosTerminal,
    Product,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)


@dataclass
class IntegrityReport:
    passed: bool
    negative_inventory_count: int
    duplicate_order_keys_count: int
    stuck_in_progress_keys_count: int
    mismatched_order_totals_count: int
    movement_reconciliation_errors: list[str]
    order_vs_stock_errors: list[str]
    details: dict[str, int]


def verify_scenario_integrity(
    *,
    product_ids: list[UUID],
    initial_stock_by_product: dict[UUID, int],
    terminal_ids: list[UUID],
    run_key_prefix: str,
    expected_successful_orders: int | None = None,
) -> IntegrityReport:
    """Audit PostgreSQL state after a load-test scenario."""
    db_url = os.environ["DATABASE_URL"]
    engine = create_engine(db_url, future=True)

    try:
        with Session(engine) as session:
            # 1. Zero negative inventory anywhere in DB
            neg_count = int(
                session.execute(
                    select(func.count(Inventory.id)).where(Inventory.stock_quantity < 0)
                ).scalar_one()
            )

            # 2. Zero duplicate orders for (terminal_id, idempotency_key)
            dup_orders = session.execute(
                select(Order.terminal_id, Order.idempotency_key, func.count(Order.id))
                .where(Order.idempotency_key.like(f"{run_key_prefix}%"))
                .group_by(Order.terminal_id, Order.idempotency_key)
                .having(func.count(Order.id) > 1)
            ).all()

            # 3. Zero stuck IN_PROGRESS idempotency rows for this run
            stuck_idem = int(
                session.execute(
                    select(func.count(IdempotencyKey.id)).where(
                        IdempotencyKey.idempotency_key.like(f"{run_key_prefix}%"),
                        IdempotencyKey.status == "IN_PROGRESS",
                    )
                ).scalar_one()
            )

            # 4. Order totals match SUM(order_items.line_total)
            run_orders = (
                session.execute(
                    select(Order).where(Order.idempotency_key.like(f"{run_key_prefix}%"))
                )
                .scalars()
                .all()
            )
            mismatched_totals = 0
            for order in run_orders:
                items_sum = session.execute(
                    select(func.coalesce(func.sum(OrderItem.line_total), 0)).where(
                        OrderItem.order_id == order.id
                    )
                ).scalar_one()
                if Decimal(str(items_sum)).quantize(Decimal("0.01")) != order.total_amount:
                    mismatched_totals += 1

            # 5 & 6. Movement ledger reconciliation & sold quantity vs stock check
            movement_errors: list[str] = []
            order_vs_stock_errors: list[str] = []

            run_order_ids = [o.id for o in run_orders]
            for pid in product_ids:
                inv = session.execute(
                    select(Inventory).where(Inventory.product_id == pid)
                ).scalar_one()

                # Full ledger check: sum of all movements equals current stock
                total_ledger_delta = int(
                    session.execute(
                        select(func.coalesce(func.sum(InventoryMovement.delta_quantity), 0)).where(
                            InventoryMovement.product_id == pid
                        )
                    ).scalar_one()
                )
                if total_ledger_delta != inv.stock_quantity:
                    movement_errors.append(
                        f"product={pid}: ledger_sum={total_ledger_delta} != stock={inv.stock_quantity}"
                    )

                # Run-scoped deduction check: initial_stock - sold_in_run == current_stock
                sold_in_run = 0
                if run_order_ids:
                    sold_in_run = int(
                        session.execute(
                            select(func.coalesce(func.sum(OrderItem.quantity), 0)).where(
                                OrderItem.order_id.in_(run_order_ids),
                                OrderItem.product_id == pid,
                            )
                        ).scalar_one()
                    )
                expected_stock = initial_stock_by_product[pid] - sold_in_run
                if expected_stock != inv.stock_quantity:
                    order_vs_stock_errors.append(
                        f"product={pid}: expected={expected_stock} (initial {initial_stock_by_product[pid]} - sold {sold_in_run}) != actual={inv.stock_quantity}"
                    )

            if expected_successful_orders is not None and len(run_orders) != expected_successful_orders:
                order_vs_stock_errors.append(
                    f"expected_orders={expected_successful_orders} != persisted_orders={len(run_orders)}"
                )

            passed = (
                neg_count == 0
                and len(dup_orders) == 0
                and stuck_idem == 0
                and mismatched_totals == 0
                and len(movement_errors) == 0
                and len(order_vs_stock_errors) == 0
            )

            return IntegrityReport(
                passed=passed,
                negative_inventory_count=neg_count,
                duplicate_order_keys_count=len(dup_orders),
                stuck_in_progress_keys_count=stuck_idem,
                mismatched_order_totals_count=mismatched_totals,
                movement_reconciliation_errors=movement_errors,
                order_vs_stock_errors=order_vs_stock_errors,
                details={
                    "persisted_orders_in_run": len(run_orders),
                    "checked_products": len(product_ids),
                    "checked_terminals": len(terminal_ids),
                },
            )
    finally:
        engine.dispose()
