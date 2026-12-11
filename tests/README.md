# End-to-End & Integration Test Guide

For complete verification results, see [Automated Testing & Verification Report](../docs/TEST_REPORT.md) and [Load Testing & Performance Report](../load-testing/PERFORMANCE_REPORT.md).

## Running Tests by Component

### 1. Python Transaction Engine (`backend/transaction-engine`)

```bash
# Unit, schema, constraint, and FastAPI endpoint tests (no live Postgres needed)
cd backend/transaction-engine
pytest -m "not postgres" -v

# Full suite including live PostgreSQL concurrency & idempotency tests
# WARNING: Point POSTGRES_TEST_URL at a dedicated disposable test database only!
POSTGRES_TEST_URL="postgresql+psycopg://pos_user:password@localhost:5432/retail_pos_test" pytest -v
```

### 2. Node.js Express API Gateway (`backend/api-gateway`)

```bash
cd backend/api-gateway
npm run typecheck
npm run lint
npm run format:check
npm test
```

### 3. React Operations Dashboard (`frontend`)

```bash
cd frontend
npm run typecheck
npm run build
```

### 4. End-to-End Load & Contention Suite (`load-testing`)

See [load-testing/README.md](../load-testing/README.md) for commands covering Scenarios A–F (`run_scenarios.py`), Locust (`locustfile.py`), and post-load PostgreSQL integrity auditing (`integrity.py`).
