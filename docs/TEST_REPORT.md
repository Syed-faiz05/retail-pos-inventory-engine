# Automated Testing & Verification Report

This report documents the automated test suites, static checks, schema verification, and end-to-end load-test verification for the **Retail POS & Inventory Synchronization Engine**.

---

## 1. Executive Summary

| Component | Check / Command | Latest Verified Result | Coverage Focus |
|---|---|---|---|
| **Python Transaction Engine** | `pytest -m "not postgres" -q` | **24 passed**, 10 deselected (`postgres`-marked tests require `POSTGRES_TEST_URL`) | Domain models, CHECK/FK/UNIQUE constraints, FastAPI endpoints, rollback, security & config |
| **Python Transaction Engine (Full Inventory)** | `pytest --collect-only -q` | **34 total tests collected** across 7 test files | Includes 10 live PostgreSQL concurrency & idempotency integration tests (run in CI with Postgres 16) |
| **Node.js API Gateway** | `npm test` (`vitest run`) | **14 passed** (3/3 test files) | Route forwarding, Zod validation, HTTP 400/404/409/500 passthrough, 503/504 resilience, security headers, CORS, rate limiting |
| **Node.js API Gateway Static Checks** | `npm run lint` & `npm run typecheck` | **Passed** (`eslint .`, `tsc --noEmit`) | Strict TypeScript & ESLint rules |
| **React Operations Dashboard** | `npm run build` (`tsc -b && vite build`) | **Passed** (2,082 modules bundled) | Strict TypeScript compilation + Vite production bundle |
| **Neon PostgreSQL Live Schema** | `alembic -c alembic.ini upgrade head` + SQLAlchemy inspect + `/health/db` | **Passed** (`0003_add_orders_created_at_index (head)`, 7 domain tables + `alembic_version`, `200 OK`) | Live SSL pooled connection (`postgresql+psycopg`), CHECK/FK/UNIQUE constraints |
| **Load & Contention Suite (Docker / WSL2)** | `load-testing/run_scenarios.py` & `locustfile.py` | **0 system failures** across Scenarios A–F and 1,510 Locust requests | 500-tx sustained run, 100-concurrent burst, idempotency replay, stock contention, gateway fault handling ([details](../load-testing/PERFORMANCE_REPORT.md)) |

---

## 2. Python Transaction Engine Test Breakdown (`backend/transaction-engine/tests/`)

Collected `34` test functions across `7` test modules:

| Test File | Test Cases | Scope & Verified Behaviors |
|---|---:|---|
| `test_database_constraints.py` | 6 | ORM relationships, non-negative stock & price CHECKs, positive order quantity & non-zero movement CHECKs, unique constraints, `RESTRICT` / `CASCADE` FK behavior, atomic rollback |
| `test_health.py` | 2 | `/health` liveness payload & `/health/db` degraded reporting when DB is unconfigured |
| `test_products_and_inventory_api.py` | 9 | Product creation & 0-stock init, duplicate SKU rejection, pagination & filters, immutable field protection, stock additions/reductions, missing reason rejection, negative stock guard, rollback on mid-adjustment failure |
| `test_schema_metadata.py` | 5 | Registration of all 7 domain tables, PostgreSQL DDL types & CHECK constraints, `DATABASE_URL` secret masking, single linear Alembic head, `FOR UPDATE` SQL compilation on PostgreSQL |
| `test_security_and_config.py` | 2 | `postgres://` -> `postgresql+psycopg://` driver normalization preserving `SecretStr`, `X-Internal-Token` enforcement & production docs hiding |
| `test_postgres_concurrency.py` *(marker: `postgres`)* | 1 | Live PostgreSQL concurrent inventory adjustment safety with `SELECT ... FOR UPDATE OF inventory` |
| `test_orders_and_terminals_postgres.py` *(marker: `postgres`)* | 9 | Terminal registration & pagination, multi-product checkout totals & `SALE` movements, server-authoritative pricing, validation failures, idempotency replay vs `409` payload mismatch, clean rollback of `IN_PROGRESS` keys, concurrent duplicate safety, 5-terminal concurrent checkout without overselling or deadlocks, order pagination |

> **Note on `postgres`-marked tests:** The 10 tests in `test_postgres_concurrency.py` and `test_orders_and_terminals_postgres.py` require `POSTGRES_TEST_URL` pointing to a dedicated test PostgreSQL database and are deselected by `-m "not postgres"` to protect production/Neon branches from test truncation. They execute automatically against a clean PostgreSQL 16 service container in [CI](../.github/workflows/ci.yml).

---

## 3. Node.js Express API Gateway Test Breakdown (`backend/api-gateway/tests/`)

All `14` Vitest + Supertest tests passed alongside `eslint .` and `tsc --noEmit`:

- **`health.test.ts` (5 tests):**
  - `GET /health` metadata + `X-Correlation-ID` + `X-Response-Time-Ms` headers
  - `GET /health/dependencies` `200` when Transaction Engine is healthy
  - `GET /health/dependencies` `503` when Transaction Engine is unreachable
  - Structured `404` JSON envelope for unknown routes
  - CORS header enforcement & `OPTIONS` preflight handling
- **`gateway.test.ts` (6 tests):**
  - Product CRUD + query parameter forwarding
  - Inventory listing, adjustments & movement history forwarding
  - Terminal registration, `POST /api/v1/orders` with `Idempotency-Key` forwarding, and order retrieval
  - Accurate passthrough of upstream HTTP `400`, `404`, `409`, and `500` responses
  - Upstream unreachable (`503`) and timeout (`504`) handling
  - Request validation rejecting invalid JSON bodies, missing `Idempotency-Key`, and invalid UUID path parameters with `400`
- **`security.test.ts` (3 tests):**
  - Hardened security response headers on every route
  - `X-Internal-Token` injection when `ENGINE_INTERNAL_TOKEN` is configured
  - Non-test rate limiting enforcement returning `429`

---

## 4. Load Testing & PostgreSQL Concurrency Verification

Full performance benchmark tables, methodology, before/after optimizations, and charts are recorded in [load-testing/PERFORMANCE_REPORT.md](../load-testing/PERFORMANCE_REPORT.md) (measured on Docker Compose + PostgreSQL 16 in WSL2):

- **Scenario A (Baseline, 50 tx @ c=5):** `20.84 -> 23.78 RPS` (**+14.1%**), average latency `221.47 -> 196.79 ms`, p95 `342.81 -> 301.76 ms`.
- **Scenario B (Normal Load, 500 tx @ c=15):** `0` system failures; Gateway internal latency `37.6 -> 29.8 ms` (**-20.7%**).
- **Scenario C (100 Simultaneous Burst):** `14.33 -> 15.42 RPS` (**+7.6%**), p95 `6196.43 -> 5713.36 ms`, `0` system failures.
- **Scenario D (Duplicate Idempotency, 10 keys × 5 retries):** `50` HTTP `201` responses (`40` replays), strictly `10` persisted orders, `0` duplicate stock deductions.
- **Scenario E (Stock Contention, 50 requests × qty 2 on stock=25):** `12` succeeded (`24` units sold), `38` expected `409 INSUFFICIENT_STOCK` rejections, final stock `1`, `0` overselling.
- **Scenario F (Gateway Resilience):** Clean `503` (engine unavailable) and `504` (request timeout) JSON error responses with zero leaked stack traces.
- **Locust 5-Terminal Mix (`1,510` requests, 15 users):** `0.00%` system failures, `POST /api/v1/orders` median `130 ms`, p95 `340 ms`, aggregated `45.9 req/s`.

---

## 5. Neon Live Database Verification

Verified against the linked Neon PostgreSQL project (`server_version: 18.7`):
- Alembic applied cleanly to `0003_add_orders_created_at_index (head)`.
- Confirmed all `7` domain tables (`products`, `inventory`, `pos_terminals`, `orders`, `order_items`, `idempotency_keys`, `inventory_movements`) plus `alembic_version` with all `CHECK`, `UNIQUE`, and `FOREIGN KEY` constraints intact.
- FastAPI `GET /health/db` returned `200 OK` (`database: "ok"`).
