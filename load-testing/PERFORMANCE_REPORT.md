# Performance Engineering & Load Testing Report

**System:** Retail POS & Inventory Synchronization Engine  
**Path Under Test:** `POS Simulator / Locust → Node.js API Gateway (:3000) → Python FastAPI Engine (:8000) → PostgreSQL 16`  
**Environment:** Ubuntu 22.04 WSL2 (`Linux 6.18.58.1-microsoft-standard-WSL2`), 12 logical CPUs, 7.7 GB RAM, Docker Compose (`postgres:16-alpine`, `python:3.13-slim`, `node:22-alpine`), PostgreSQL `max_connections=100`, `shared_buffers=128MB`.

---

## 1. Benchmark Conditions & Methodology

- All traffic passed strictly through the **Node.js Express API Gateway** (`http://127.0.0.1:3000`).
- Test datasets were isolated per scenario using unique run-tagged SKUs (`LT-<tag>-...`) and terminals `POS-001`..`POS-005` without deleting persistent project data.
- Expected business rejections (`HTTP 409 INSUFFICIENT_STOCK`, `HTTP 409 IDEMPOTENCY_CONFLICT`) and intentional failure-mode probes (`503`/`504` in Scenario F) are tracked separately from unexpected system failures.
- **Important scope note:** Processing 500 total transactions at concurrency 15 demonstrates sustained moderate-concurrency throughput; it does **not** claim 500 simultaneous concurrent users.

---

## 2. Baseline vs. Post-Optimization Results (`run_scenarios.py`)

### Optimizations Applied After Baseline Analysis
1. **Multi-worker Python Engine (`Dockerfile` & `database.py`):** Scaled `uvicorn` from 1 worker to `--workers 4`, tuning SQLAlchemy pool per worker to `pool_size=10, max_overflow=5` (`4 × 15 = 60 < 100 max_connections`).
2. **Batched Order Persistence (`app/services/order_service.py`):** Pre-assigned UUIDs/timestamps and replaced per-item `session.flush()` round-trips inside the checkout loop with a single batched `session.add_all(...)` + `session.commit()` while preserving `with_for_update(of=Inventory)` and atomic `UPDATE ... WHERE stock_quantity + delta >= 0`.
3. **Database Indexing (`0003_add_orders_created_at_index.py`):** Added `ix_orders_created_at` on `orders(created_at)` for global paginated order queries.
4. **Gateway Connection & Timeout Tuning (`server.ts`, `docker-compose.yml`):** Configured Node.js `keepAliveTimeout = 65_000ms` / `headersTimeout = 66_000ms` and raised default `ENGINE_REQUEST_TIMEOUT_MS` to `10000ms`.

### Scenario Comparison Table

| Scenario | Metric | Baseline | Optimized | Change / Notes |
|---|---|---:|---:|---|
| **A: Baseline** (50 tx, c=5) | Throughput / Avg / p95 / p99 | 20.84 RPS / 221.47 ms / 342.81 ms / 401.77 ms | **23.78 RPS / 196.79 ms / 301.76 ms / 373.54 ms** | **+14.1% RPS**, **-11.1% avg**, **-12.0% p95** |
| **B: Normal Load** (500 tx, c=15) | Throughput / Avg / p95 / p99 | 16.89 RPS / 848.63 ms / 1897.76 ms / 2439.67 ms | 15.35 RPS / 932.98 ms / 2197.44 ms / 3011.99 ms | Gateway internal `gw_avg` improved **37.6 ms → 29.8 ms (-20.7%)**; client-side `httpx.AsyncClient` + overlapping `FOR UPDATE` WAL commits bounded end-to-end RPS |
| **C: High Concurrency** (100 simultaneous) | Throughput / Avg / p95 / p99 | 14.33 RPS / 3544.19 ms / 6196.43 ms / 6391.06 ms | **15.42 RPS / 3445.82 ms / 5713.36 ms / 6119.11 ms** | **+7.6% RPS**, **-7.8% p95**, 0 failures |
| **D: Duplicate Idempotency** (50 req, 10 keys × 5) | Ok / Replays / Fail | 50 / 40 replays / 0 fail | 50 / 40 replays / 0 fail | Strictly 10 orders persisted; 0 duplicate deductions |
| **E: Inventory Contention** (50 req, qty=2, stock=25) | Ok / 409 Rejects / Fail | 12 / 38 / 0 fail | 12 / 38 / 0 fail | Strictly 24 sold, final stock = 1, 0 overselling |
| **F: Service Failure** (Engine stop + slow timeout) | Controlled Errors / Fail | 3× `503` + 3× `504` / 0 fail | 3× `503` + 3× `504` / 0 fail | Clean JSON error envelopes; zero stack traces |

### Locust 5-Terminal Load Run (`locustfile.py`, 15 users, 35s)
To isolate backend throughput from `httpx.AsyncClient` event-loop contention, Locust (`geventhttpclient`) simulated 15 concurrent POS terminal sessions across `POS-001`..`POS-005`:
- **Total Requests:** `1,510` (`1,229` `POST /api/v1/orders`, `276` `GET /api/v1/inventory`, `5` `GET /api/v1/products`)
- **System Failures:** `0` (`0.00%`)
- **`POST /api/v1/orders` Latency:** Median **`130 ms`**, p90 **`270 ms`**, p95 **`340 ms`**, Steady-State **`37.2 req/s`** (`45.9 req/s` aggregated across read/write mix).

---

## 3. Artifacts Generated

- Baseline CSV & JSON: [baseline/summary.csv](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/baseline/summary.csv), [baseline/results.json](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/baseline/results.json)
- Optimized CSV & JSON: [optimized/summary.csv](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/optimized/summary.csv), [optimized/results.json](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/optimized/results.json)
- Locust CSV Stats: [locust_stats.csv](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/locust_stats.csv)
- Charts: [throughput_comparison.png](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/charts/throughput_comparison.png), [latency_percentiles.png](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/charts/latency_percentiles.png), [latency_distribution.png](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/results/charts/latency_distribution.png)

---

## 4. Bottleneck Analysis & Recommended Future Improvements

1. **Row-Lock Serialization on Hot SKUs:** `SELECT ... FOR UPDATE OF inventory` intentionally serializes concurrent updates to the same SKU to guarantee zero negative stock. Adding more catalog SKUs or batching multi-item `UPDATE` statements (`UPDATE inventory ... FROM (VALUES ...)`) reduces lock hold duration further.
2. **PostgreSQL WAL `fsync` Latency on WSL2/Docker Bind Storage:** Each committed checkout waits on PostgreSQL durability flush inside Docker's virtual disk. Dedicated NVMe-backed PostgreSQL storage and increased `shared_buffers` (`512MB+` in production) would raise write ceiling significantly.
3. **Client-Side `httpx.AsyncClient` Overhead vs. `geventhttpclient`:** `run_scenarios.py` measured ~15–23 RPS due to `httpcore` asyncio pool scheduling on WSL2 even while Gateway internal processing dropped to `29.8 ms` and Locust sustained `45.9 req/s`.
4. **Single-Process Node.js Gateway:** Currently runs 1 Node container; clustering Node.js (`pm2` or horizontal replicas behind Nginx/HAProxy) removes single-thread event-loop saturation above ~300+ RPS.
