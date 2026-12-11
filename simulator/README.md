# 5-Terminal POS Simulator

The 5-terminal concurrent POS checkout simulator (`POS-001` through `POS-005`) and 500+ transaction load-testing suite live in [`../load-testing/`](../load-testing/README.md):

- **Scenario Runner (`load-testing/run_scenarios.py`):** Runs Scenarios A–F (50-tx baseline, 500-tx sustained load, 100-request concurrency burst, idempotency replay checks, limited-stock contention checks, and gateway `503`/`504` fault probes) strictly through the Node.js API Gateway.
- **Locust Swarm (`load-testing/locustfile.py`):** Simulates concurrent POS terminals issuing `POST /api/v1/orders` checkouts alongside `GET /api/v1/inventory` and `GET /api/v1/products` reads.
- **Integrity Auditor (`load-testing/integrity.py`):** Verifies zero negative stock, zero duplicate orders, zero stuck `IN_PROGRESS` idempotency keys, and 100% ledger reconciliation in PostgreSQL after each run.

See [Load Testing & Performance Report](../load-testing/PERFORMANCE_REPORT.md) for verified benchmark results.
