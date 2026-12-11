# Retail POS & Inventory Synchronization Engine

Production-style retail transaction processing and inventory synchronization system featuring a **Node.js Express TypeScript API Gateway**, a **Python FastAPI + SQLAlchemy 2.x Transaction Engine**, **PostgreSQL 16** with row-level locking and idempotency guarantees, a **React + Tailwind + Recharts Operations Dashboard**, and a **Locust / 5-Terminal Load Testing Suite**.

---

## System Architecture

```mermaid
flowchart LR
    POS["5 Simulated POS Terminals<br/>(POS-001 .. POS-005)"] -->|HTTPS / JSON + Idempotency-Key| GW["Node.js + Express + TS<br/>API Gateway (:3000)"]
    UI["React + Vite + Tailwind<br/>Manager Dashboard"] -->|HTTPS / CORS + Correlation-ID| GW
    GW -->|Internal HTTP + X-Internal-Token| ENG["Python + FastAPI + SQLAlchemy 2.x<br/>Transaction Engine (:8000)"]
    ENG -->|ACID Transactions + FOR UPDATE| DB[("PostgreSQL 16<br/>Single Source of Truth")]
```

### Architectural Boundaries
- **Node.js API Gateway (`backend/api-gateway`)**: Public entrypoint handling schema validation, rate limiting, security headers, CORS, correlation IDs, latency timing, and upstream timeout/unavailable translation (`504`/`503`). Holds **zero database credentials**.
- **Python Transaction Engine (`backend/transaction-engine`)**: Sole owner of business rules, server-authoritative `Decimal` pricing, deterministic row-level locking, PostgreSQL idempotency, and audit ledger persistence.
- **PostgreSQL 16 (`database/`)**: Single source of truth enforcing `CHECK (stock_quantity >= 0)`, unique `(terminal_id, idempotency_key)` constraints, and `ON DELETE RESTRICT` financial integrity.

---

## Database Entity-Relationship Diagram

```mermaid
erDiagram
    pos_terminals ||--o{ orders : processes
    pos_terminals ||--o{ idempotency_keys : scopes
    pos_terminals ||--o{ inventory_movements : initiates
    products ||--|| inventory : tracks
    products ||--o{ order_items : sold_in
    products ||--o{ inventory_movements : audits
    orders ||--|{ order_items : contains
    orders ||--o{ inventory_movements : records

    products {
        uuid id PK
        varchar sku UK
        varchar name
        numeric unit_price
        boolean is_active
    }
    inventory {
        uuid id PK
        uuid product_id UK,FK
        integer stock_quantity "CHECK >= 0"
        integer version "CHECK >= 1"
    }
    pos_terminals {
        uuid id PK
        varchar terminal_code UK
        varchar name
        boolean is_active
    }
    orders {
        uuid id PK
        uuid terminal_id FK
        varchar idempotency_key
        varchar status
        numeric total_amount
    }
    order_items {
        uuid id PK
        uuid order_id FK
        uuid product_id FK
        integer quantity "CHECK > 0"
        numeric unit_price
        numeric line_total
    }
    idempotency_keys {
        uuid id PK
        uuid terminal_id FK
        varchar idempotency_key
        char request_hash
        varchar status
        jsonb response_body
    }
    inventory_movements {
        uuid id PK
        uuid product_id FK
        uuid order_id FK
        uuid terminal_id FK
        varchar movement_type
        integer delta_quantity
        integer balance_after "CHECK >= 0"
        varchar reason
    }
```

---

## Atomic Checkout & Idempotency Flow

```mermaid
sequenceDiagram
    participant T as POS Terminal
    participant GW as Express API Gateway
    participant PY as FastAPI Engine
    participant PG as PostgreSQL 16

    T->>GW: POST /api/v1/orders (Idempotency-Key)
    GW->>PY: Forward JSON + X-Correlation-ID + X-Internal-Token
    PY->>PG: BEGIN TRANSACTION
    PY->>PG: INSERT idempotency_keys ... ON CONFLICT DO NOTHING
    alt Duplicate Key (COMPLETED & Same Hash)
        PY-->>GW: 201 Original Receipt (X-Idempotent-Replay: true)
    else Duplicate Key (Different Payload)
        PY-->>GW: 409 IDEMPOTENCY_CONFLICT
    else New Key Claimed
        PY->>PG: SELECT ... FROM inventory WHERE product_id IN (...) ORDER BY product_id FOR UPDATE OF inventory
        alt Insufficient Stock
            PY->>PG: ROLLBACK (removes uncommitted IN_PROGRESS key)
            PY-->>GW: 409 INSUFFICIENT_STOCK
        else Stock Available
            PY->>PG: Atomic UPDATE inventory + INSERT order, order_items, SALE movements + mark idempotency COMPLETED
            PY->>PG: COMMIT
            PY-->>GW: 201 Created + Receipt
        end
    end
    GW-->>T: Response + X-Response-Time-Ms
```

---

## Verified Performance Summary

Measured end-to-end (`Client → Node.js API Gateway → Python FastAPI → PostgreSQL 16`) on Ubuntu 22.04 WSL2 (12 CPUs, 7.7 GB RAM):

- **Baseline (1 Uvicorn worker) → Optimized (4 workers + batched writes + index):**
  - Scenario A (50 tx, c=5): `20.84 → 23.78 RPS` (**+14.1%**), avg `221.47 → 196.79 ms` (**-11.1%**), p95 `342.81 → 301.76 ms`.
  - Scenario B (500 tx, c=15): `0` system failures, Gateway internal `gw_avg` improved `37.6 → 29.8 ms` (**-20.7%**).
  - Scenario C (100 simultaneous burst): `14.33 → 15.42 RPS` (**+7.6%**), p95 `6196.43 → 5713.36 ms`, `0` failures.
  - Scenario D (50 duplicate requests): strictly `10` persisted orders (`40` replays), `0` double deductions.
  - Scenario E (50 concurrent contention requests on stock=25, qty=2): strictly `12` orders (`24` sold, final stock = `1`), `38` expected `409` rejections, `0` overselling.
  - **Locust 5-Terminal Run (`1,510` requests / `1,229` checkouts, 15 users):** `0` failures (`0.00%`), median `130 ms`, p95 `340 ms`, steady-state `45.9 req/s`.
  - **Global Post-Load PostgreSQL Audit:** `3,315` persisted orders, `0` negative stock, `0` duplicates, `0` stuck `IN_PROGRESS` keys, `100%` ledger reconciliation.

See [load-testing/PERFORMANCE_REPORT.md](load-testing/PERFORMANCE_REPORT.md) and charts under [load-testing/results/charts/](load-testing/results/charts/throughput_comparison.png).

---

## Dashboard Screenshots

Live React + TypeScript Operations Console connected to the Express Gateway -> FastAPI Engine -> PostgreSQL 16 stack:

### Operations Overview (`/`)
![Operations Overview](docs/screenshots/overview.png)

### POS Terminal Monitoring (`/terminals`)
![POS Terminal Monitoring](docs/screenshots/terminals.png)

### Inventory & Catalog Management (`/inventory`)
![Inventory & Catalog Management](docs/screenshots/inventory.png)

### Order Management (`/orders`)
![Order Management](docs/screenshots/orders.png)

### Retail & Synchronization Analytics (`/analytics`)
![Retail & Synchronization Analytics](docs/screenshots/analytics.png)

---

## Local Quick Start (Docker Compose + Dashboard)

```bash
# 1. Configure local environment
cp .env.example .env   # Fill in strong local PostgreSQL credentials

# 2. Start PostgreSQL, Python Transaction Engine, and Node.js API Gateway
docker compose up --build -d --wait

# 3. Apply Alembic migrations
(cd backend/transaction-engine && ../../.venv/bin/alembic upgrade head)

# 4. (Optional) Seed synthetic demo data (5 terminals, 24 products, 10 sample orders)
./.venv/bin/python database/seeds/demo_seed.py --gateway-url http://127.0.0.1:3000

# 5. Start React Dashboard
cd frontend && npm install && npm run dev
```

## Documentation & Reports

- [Architecture & API Documentation](docs/README.md)
- [Automated Testing & Verification Report](docs/TEST_REPORT.md)
- [Test Suite Guide](tests/README.md)
- [Load Testing & Performance Report](load-testing/PERFORMANCE_REPORT.md)
- [Cloud Deployment Plan & Backup Guide](docs/DEPLOYMENT.md)
- [Security & Production Readiness Review](docs/SECURITY_REVIEW.md)
- [Portfolio Demo Script & Seed Guide](docs/PORTFOLIO_DEMO.md)
