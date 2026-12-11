# Load Testing & Performance Engineering (`load-testing/`)

End-to-end load testing suite targeting the **Node.js Express API Gateway** (`http://127.0.0.1:3000`), exercising the complete path:

```text
POS Simulator / Locust ─▶ Node.js API Gateway (:3000) ─▶ Python FastAPI (:8000) ─▶ PostgreSQL 16
```

## Files

- `locustfile.py` — Locust user load profile modeling 5 POS terminals (`POS-001`..`POS-005`).
- `run_scenarios.py` — Automated runner for Scenarios A–F with PostgreSQL integrity verification, CSV/JSON export, and percentile latency metrics.
- `integrity.py` — PostgreSQL audit checks (no negative stock, no duplicate orders, order total verification, movement ledger reconciliation).
- `generate_charts.py` — Generates latency distribution and throughput charts from measured JSON results.
- `results/` — Saved baseline & post-optimization CSV, JSON, and PNG benchmark outputs.

## Commands (Ubuntu WSL2)

```bash
# Run all 6 scenarios (baseline)
./.venv/bin/python load-testing/run_scenarios.py --label baseline

# Run all 6 scenarios (post-optimization)
./.venv/bin/python load-testing/run_scenarios.py --label optimized

# Generate comparison charts
./.venv/bin/python load-testing/generate_charts.py

# Run Locust headless against the Node.js API Gateway (500+ requests)
./.venv/bin/locust -f load-testing/locustfile.py --host http://127.0.0.1:3000 --headless -u 15 -r 5 -t 30s --csv load-testing/results/locust_run
```
