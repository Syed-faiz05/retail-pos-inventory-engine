"""Safe synthetic demonstration dataset seeder for Retail POS & Inventory Engine.

Seeds:
  - 5 POS terminals (POS-001 .. POS-005)
  - 24 synthetic retail products (DEMO-001 .. DEMO-024) covering In stock, Low stock, and Out of stock
  - Sample completed orders and inventory movements across all 5 terminals

Safety:
  - Idempotent by default (skips existing DEMO-* records without overwriting non-demo data).
  - Supports `--reset-demo-only` which removes ONLY records with the `DEMO-` prefix,
    leaving any non-demo or production records untouched.
"""

from __future__ import annotations

import argparse
from decimal import Decimal
import sys
from pathlib import Path
from uuid import uuid4

import httpx

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend" / "transaction-engine"))

from sqlalchemy import create_engine, delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.models import (  # noqa: E402
    IdempotencyKey,
    Inventory,
    InventoryMovement,
    Order,
    OrderItem,
    Product,
)

DEMO_TERMINALS = [
    ("POS-001", "Front Entrance Register 1"),
    ("POS-002", "Front Entrance Register 2"),
    ("POS-003", "Express Checkout Lane 3"),
    ("POS-004", "Express Checkout Lane 4"),
    ("POS-005", "Customer Service Desk 5"),
]

# (sku, name, unit_price, initial_stock) -> spans In Stock (>10), Low Stock (1..10), Out of Stock (0)
DEMO_PRODUCTS = [
    ("DEMO-001", "Organic Whole Milk 1L", "3.49", 120),
    ("DEMO-002", "Artisan Sourdough Bread", "4.95", 65),
    ("DEMO-003", "Free-Range Eggs 12pk", "5.25", 80),
    ("DEMO-004", "Arabica Ground Coffee 250g", "11.99", 45),
    ("DEMO-005", "Cold Pressed Olive Oil 500ml", "14.50", 30),
    ("DEMO-006", "Greek Yogurt Plain 500g", "4.20", 55),
    ("DEMO-007", "Sparkling Mineral Water 6pk", "6.49", 95),
    ("DEMO-008", "Sea Salt Dark Chocolate 100g", "3.99", 72),
    ("DEMO-009", "Aged Cheddar Block 250g", "6.75", 40),
    ("DEMO-010", "Fresh Hass Avocados 4pk", "5.99", 36),
    ("DEMO-011", "Basmati Rice 2kg", "7.49", 60),
    ("DEMO-012", "Rolled Oats 1kg", "4.10", 85),
    ("DEMO-013", "Raw Wildflower Honey 350g", "9.80", 28),
    ("DEMO-014", "Roasted Almonds 200g", "6.25", 50),
    ("DEMO-015", "Matcha Green Tea Tin", "15.99", 18),
    ("DEMO-016", "Tomato Basil Pasta Sauce", "4.60", 64),
    ("DEMO-017", "Bronze-Die Spaghetti 500g", "2.89", 110),
    ("DEMO-018", "Truffle Potato Chips 150g", "4.49", 9),    # Low stock
    ("DEMO-019", "Cold Brew Espresso Can", "3.75", 6),       # Low stock
    ("DEMO-020", "Smoked Salmon 200g", "12.99", 4),          # Low stock
    ("DEMO-021", "Gluten-Free Bagels 4pk", "5.79", 8),       # Low stock
    ("DEMO-022", "Pistachio Gelato Pint", "6.99", 3),        # Low stock
    ("DEMO-023", "Seasonal Mango Kombucha", "3.95", 0),      # Out of stock
    ("DEMO-024", "Limited Reserve Matcha Cookie", "4.50", 0),# Out of stock
]


def reset_demo_data() -> None:
    """Safely removes ONLY records prefixed with DEMO- without affecting other data."""
    db_url = get_settings().get_normalized_database_url()
    if not db_url:
        raise RuntimeError("DATABASE_URL must be configured to reset demo data.")

    engine = create_engine(db_url, future=True)
    try:
        with Session(engine) as session:
            demo_products = (
                session.execute(select(Product.id).where(Product.sku.like("DEMO-%")))
                .scalars()
                .all()
            )
            demo_orders = (
                session.execute(
                    select(Order.id).where(Order.idempotency_key.like("DEMO-ORD-%"))
                )
                .scalars()
                .all()
            )

            if demo_orders:
                session.execute(
                    delete(InventoryMovement).where(InventoryMovement.order_id.in_(demo_orders))
                )
                session.execute(delete(OrderItem).where(OrderItem.order_id.in_(demo_orders)))
                session.execute(delete(Order).where(Order.id.in_(demo_orders)))

            session.execute(
                delete(IdempotencyKey).where(IdempotencyKey.idempotency_key.like("DEMO-%"))
            )

            if demo_products:
                session.execute(
                    delete(InventoryMovement).where(InventoryMovement.product_id.in_(demo_products))
                )
                session.execute(delete(OrderItem).where(OrderItem.product_id.in_(demo_products)))
                session.execute(delete(Inventory).where(Inventory.product_id.in_(demo_products)))
                session.execute(delete(Product).where(Product.id.in_(demo_products)))

            session.commit()
            print(
                f"Removed demo-only data: {len(demo_products)} products, {len(demo_orders)} orders."
            )
    finally:
        engine.dispose()


def seed_via_gateway(gateway_url: str) -> None:
    """Seeds synthetic demo terminals, products, stock, and sample orders via Node.js Gateway."""
    with httpx.Client(base_url=gateway_url.rstrip("/"), timeout=15.0, trust_env=False) as client:
        # 1. Ensure 5 terminals exist
        term_res = client.get("/api/v1/terminals?limit=100")
        term_res.raise_for_status()
        existing_terminals = {t["terminal_code"] for t in term_res.json()["items"]}

        for code, name in DEMO_TERMINALS:
            if code not in existing_terminals:
                res = client.post("/api/v1/terminals", json={"terminal_code": code, "name": name})
                if res.status_code not in (201, 409):
                    res.raise_for_status()

        # 2. Ensure 24 DEMO-* products exist with target opening stock
        prod_res = client.get("/api/v1/products?limit=100&search=DEMO-")
        prod_res.raise_for_status()
        existing_products = {p["sku"]: p for p in prod_res.json()["items"]}
        sku_to_id: dict[str, str] = {}

        for sku, name, unit_price, opening_stock in DEMO_PRODUCTS:
            if sku in existing_products:
                sku_to_id[sku] = existing_products[sku]["id"]
                continue

            created = client.post(
                "/api/v1/products",
                json={"sku": sku, "name": name, "unit_price": unit_price},
            )
            created.raise_for_status()
            pid = created.json()["id"]
            sku_to_id[sku] = pid

            if opening_stock > 0:
                adj = client.post(
                    "/api/v1/inventory/adjustments",
                    json={
                        "product_id": pid,
                        "delta_quantity": opening_stock,
                        "reason": "Demo catalog initial stock",
                        "movement_type": "INITIAL_SEED",
                    },
                )
                adj.raise_for_status()

        # 3. Create 10 idempotent sample orders across POS-001 .. POS-005
        sample_baskets = [
            ("POS-001", "DEMO-ORD-001", [("DEMO-001", 2), ("DEMO-002", 1)]),
            ("POS-002", "DEMO-ORD-002", [("DEMO-003", 1), ("DEMO-004", 1), ("DEMO-008", 2)]),
            ("POS-003", "DEMO-ORD-003", [("DEMO-005", 1), ("DEMO-017", 3)]),
            ("POS-004", "DEMO-ORD-004", [("DEMO-006", 2), ("DEMO-007", 1)]),
            ("POS-005", "DEMO-ORD-005", [("DEMO-009", 1), ("DEMO-010", 1), ("DEMO-013", 1)]),
            ("POS-001", "DEMO-ORD-006", [("DEMO-011", 1), ("DEMO-012", 2)]),
            ("POS-002", "DEMO-ORD-007", [("DEMO-014", 2), ("DEMO-015", 1)]),
            ("POS-003", "DEMO-ORD-008", [("DEMO-016", 2), ("DEMO-017", 2)]),
            ("POS-004", "DEMO-ORD-009", [("DEMO-001", 1), ("DEMO-018", 1)]),
            ("POS-005", "DEMO-ORD-010", [("DEMO-004", 1), ("DEMO-019", 1)]),
        ]

        created_orders = 0
        for terminal_code, idem_key, lines in sample_baskets:
            order_res = client.post(
                "/api/v1/orders",
                headers={"Idempotency-Key": idem_key},
                json={
                    "terminal_code": terminal_code,
                    "items": [
                        {"product_id": sku_to_id[sku], "quantity": qty} for sku, qty in lines
                    ],
                },
            )
            if order_res.status_code == 201 and order_res.headers.get("x-idempotent-replay") != "true":
                created_orders += 1

        print(
            f"Demo seed complete via {gateway_url}: "
            f"{len(DEMO_TERMINALS)} terminals, {len(DEMO_PRODUCTS)} demo products, "
            f"{created_orders} new sample orders created."
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Manage safe synthetic demo data.")
    parser.add_argument(
        "--gateway-url",
        default="http://127.0.0.1:3000",
        help="Public Node.js API Gateway URL",
    )
    parser.add_argument(
        "--reset-demo-only",
        action="store_true",
        help="Remove ONLY DEMO-* synthetic records before seeding (never drops production data)",
    )
    parser.add_argument(
        "--skip-seed",
        action="store_true",
        help="Only reset DEMO-* records without re-seeding",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.reset_demo_only:
        reset_demo_data()
    if not args.skip_seed:
        seed_via_gateway(args.gateway_url)
