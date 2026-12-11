# Portfolio Walkthrough & Live Demo Script

## Safe Demo Dataset (`database/seeds/demo_seed.py`)

Creates synthetic retail data strictly through the Node.js API Gateway:
- **5 POS Terminals:** `POS-001` through `POS-005`
- **24 Synthetic Products (`DEMO-001`..`DEMO-024`):** Spanning `In stock` (>10 units), `Low stock` (1–10 units), and `Out of stock` (0 units)
- **10 Sample Completed Orders:** Spread across all 5 terminals with immutable `SALE` and `INITIAL_SEED` records in `inventory_movements`

### Commands (Local or Deployed Gateway)

```bash
# Populate synthetic demo dataset (safe & idempotent; never overwrites non-demo data)
./.venv/bin/python database/seeds/demo_seed.py --gateway-url http://127.0.0.1:3000

# Safely reset ONLY DEMO-* records and re-seed fresh demo state
./.venv/bin/python database/seeds/demo_seed.py --reset-demo-only --gateway-url http://127.0.0.1:3000
```

---

## 3-Minute Recruiter / Interviewer Demo Script

1. **Architecture Walkthrough (30s):**
   - Show how POS clients only talk to Node.js Express (`:3000`), Node.js forwards to FastAPI (`:8000`) with `X-Correlation-ID` + `X-Internal-Token`, and only Python touches PostgreSQL 16 inside ACID transactions.
2. **Overview & Analytics (45s):**
   - Open `/` and `/analytics` on the React dashboard to show live sales KPIs, hourly sales trends, top-selling SKUs, and inventory distribution computed from PostgreSQL.
3. **Inventory Audit & Negative Stock Guard (45s):**
   - Open `/inventory`, inspect a product's immutable `inventory_movements` ledger, then attempt an adjustment exceeding available stock to demonstrate the live `409 INSUFFICIENT_STOCK` protection.
4. **Concurrency & Idempotency Proof (60s):**
   - Walk through [order_service.py](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/backend/transaction-engine/app/services/order_service.py) (`INSERT ... ON CONFLICT` idempotency + sorted `SELECT ... FOR UPDATE OF inventory` deadlock prevention) and the verified benchmark results in [load-testing/PERFORMANCE_REPORT.md](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/load-testing/PERFORMANCE_REPORT.md).

*(Note: Live browser screenshots should be captured directly from your browser once the dashboard is opened at `http://127.0.0.1:5173/` or your deployed Vercel URL.)*
