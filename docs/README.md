# Architecture & API Documentation

## 1. System Architecture

The **Retail POS & Inventory Synchronization Engine** separates public edge concerns, transactional business logic, and ACID relational storage across three runtime tiers:

```text
POS Terminals (POS-001 .. POS-005) / React Operations Dashboard
        |
        |  HTTP/JSON + Idempotency-Key + X-Correlation-ID
        v
Node.js Express API Gateway (:3000)
        |
        |  Internal HTTP + X-Internal-Token + X-Correlation-ID
        v
Python FastAPI Transaction Engine (:8000)
        |
        |  ACID SQLAlchemy 2.x Transactions + Row Locks (FOR UPDATE)
        v
PostgreSQL 16 / Neon Postgres (Single Source of Truth)
```

### Service Boundaries

1. **Node.js Express API Gateway (`backend/api-gateway`)**
   - Public API surface (`3000` by default).
   - Enforces security headers, CORS restrictions, JSON body size limits (`256kb`), Zod request validation, correlation IDs (`X-Correlation-ID`), request duration headers (`X-Response-Time-Ms`), and rate limiting in non-test environments.
   - Translates upstream unavailability / timeout conditions into controlled HTTP `503` / `504` JSON responses without leaking internal stack traces.
   - Holds **zero database credentials** and performs **zero direct inventory or order mutations**.

2. **Python FastAPI Transaction Engine (`backend/transaction-engine`)**
   - Sole service permitted to read and mutate PostgreSQL domain tables.
   - Verifies `X-Internal-Token` on all non-health routes when `INTERNAL_API_TOKEN` is configured, and hides interactive OpenAPI/Swagger routes when `APP_ENV=production`.
   - Enforces server-authoritative `Decimal` pricing, deterministic row-level inventory locking, PostgreSQL-backed idempotency, and immutable inventory audit logging (`inventory_movements`).

3. **PostgreSQL 16 / Neon Postgres (`database/`)**
   - Stores seven domain tables managed via Alembic revisions `0001_initial_schema` -> `0002_add_movement_reason` -> `0003_add_orders_created_at_index`.
   - Enforces data integrity at the database level via `CHECK` constraints (`stock_quantity >= 0`, `version >= 1`, `quantity > 0`, `unit_price >= 0`, `line_total >= 0`, `balance_after >= 0`, `delta_quantity != 0`), `UNIQUE` constraints (`uq_inventory_product_id`, `uq_orders_terminal_idempotency_key`, `uq_idempotency_keys_terminal_key`, `uq_order_items_order_product`), and `ON DELETE RESTRICT` foreign keys.

---

## 2. API Endpoint Reference

All public client traffic routes through the **Node.js Express API Gateway**:

### Health & Dependency Probes

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Gateway liveness status, uptime metadata, correlation & timing headers |
| `GET` | `/health/dependencies` | Verifies upstream Transaction Engine + PostgreSQL connectivity (`200` / `503`) |

*(Internal engine also exposes `GET /health` and `GET /health/db`.)*

### POS Terminals

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/terminals` | Paginated list of registered POS terminals (`POS-001`..`POS-005`) |
| `POST` | `/api/v1/terminals` | Register a new POS terminal (`terminal_code`, `name`) |

### Products

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/products` | Create product (`sku`, `name`, `unit_price`) and initialize `0`-stock inventory row |
| `GET` | `/api/v1/products` | Paginated product catalog supporting search and status filters |
| `GET` | `/api/v1/products/{productId}` | Retrieve single product details by UUID |
| `PATCH` | `/api/v1/products/{productId}` | Update mutable product fields (blocks direct stock balance edits) |

### Inventory & Audit Ledger

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/inventory` | Paginated current stock balances across products |
| `GET` | `/api/v1/inventory/{productId}` | Retrieve current stock and version for one product |
| `POST` | `/api/v1/inventory/adjustments` | Atomic stock addition/reduction requiring `reason`; writes immutable `inventory_movements` ledger row |
| `GET` | `/api/v1/inventory/{productId}/movements` | Paginated audit trail of inventory movements for a product |

### Orders & Idempotent Checkout

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/orders` | Atomic multi-item checkout requiring `Idempotency-Key` header and `terminal_code` |
| `GET` | `/api/v1/orders` | Paginated global order history (ordered chronologically using `ix_orders_created_at`) |
| `GET` | `/api/v1/orders/{orderId}` | Retrieve order receipt and line items by UUID |

---

## 3. Concurrency & Idempotency Guarantees

- **Idempotency (`idempotency_keys`):** Before deducting stock, checkout claims `(terminal_id, idempotency_key)` with `INSERT ... ON CONFLICT DO NOTHING`. Replaying the same key + payload returns the original `201` receipt (`X-Idempotent-Replay: true`); reusing the same key with a different payload returns `409 IDEMPOTENCY_CONFLICT`. Failed checkouts roll back cleanly so keys are never stuck `IN_PROGRESS`.
- **Deadlock Prevention:** Multi-item checkouts lock rows via `SELECT ... FROM inventory WHERE product_id IN (...) ORDER BY product_id FOR UPDATE OF inventory` in deterministic sorted UUID order.
- **Negative Stock Guard:** Both application lock checks and SQL `UPDATE ... WHERE stock_quantity + delta >= 0` + PostgreSQL `CHECK (stock_quantity >= 0)` prevent overselling under concurrent terminal requests.

---

## 4. Related Documentation

- [Automated Testing & Verification Report](TEST_REPORT.md)
- [Load Testing & Performance Report](../load-testing/PERFORMANCE_REPORT.md)
- [Cloud Deployment Plan & Backup Guide](DEPLOYMENT.md)
- [Security & Production Readiness Review](SECURITY_REVIEW.md)
- [Portfolio Demo Script & Seed Guide](PORTFOLIO_DEMO.md)
