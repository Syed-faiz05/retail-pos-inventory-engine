# Cloud Deployment Plan & Database Operations

## 1. Hosting Evaluation & Cost Comparison

| Component | Recommended Free (\$0/mo) | Recommended Always-On (\$5/mo) | Alternative Evaluated | Key Trade-Offs |
|---|---|---|---|---|
| **React Dashboard** | **Vercel Hobby (\$0)** | **Vercel Hobby (\$0)** | Cloudflare Pages (\$0) | Automatic HTTPS, global CDN, zero cold starts, SPA routing via `frontend/vercel.json`. |
| **PostgreSQL 16** | **Neon Free (\$0)** | **Neon Free (\$0)** | Render Postgres (\$0 for 30d, then \$7/mo), Supabase (\$0) | Neon Free includes 0.5 GB persistent storage, TLS (`sslmode=require`), pooled connections, and instant branch snapshots with no 30-day expiration. |
| **Python Transaction Engine** | **Render Free Web Service (\$0)** | **Railway Hobby (\$5/mo pool)** | Fly.io (usage-based) | Render Free supports Dockerfiles + `preDeployCommand` (`alembic upgrade head`), but sleeps after 15 min idle (~30–50s cold start) and exposes a public URL (mitigated by `INTERNAL_API_TOKEN`). Railway Hobby runs continuously with zero cold start and private `.railway.internal` networking. |
| **Node.js API Gateway** | **Render Free Web Service (\$0)** | **Railway Hobby (shared \$5/mo pool)** | Fly.io | Same sleep/always-on trade-off as above. Both terminate HTTPS at the platform edge. |

**Estimated Monthly Cost:**
- **Zero-Cost Portfolio Option:** **\$0/month** (`Vercel Free` + `Neon Free` + `Render Free` Docker services).
- **Zero-Cold-Start Option:** **\$5/month** (`Vercel Free` + `Neon Free` + `Railway Hobby`).

---

## 2. Step-by-Step Deployment Sequence (Deploy One Service at a Time)

> **Rule:** Never push `.env` files, never run destructive DB resets, and verify each layer before deploying the next.

### Step 1: Provision PostgreSQL (Neon)
1. Create a Neon project (PostgreSQL 16) and database `retail_pos`.
2. Copy the **direct** connection string (for Alembic migrations) and **pooled** connection string (for runtime), both with `?sslmode=require`.
3. Verify connectivity from a temporary local shell (do not commit credentials) and run initial migrations **once**:
   ```bash
   DATABASE_URL="<DIRECT_NEON_URL>" alembic upgrade head
   ```

### Step 2: Deploy Python Transaction Engine (Render / Railway)
1. Deploy using [render.yaml](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/render.yaml) (`retail-pos-transaction-engine`, Docker context `.`, Dockerfile `backend/transaction-engine/Dockerfile`).
2. Configure secret env vars (`APP_ENV=production`, `DATABASE_URL`, `INTERNAL_API_TOKEN`, `WEB_CONCURRENCY=2`, `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`).
3. Verify `GET https://<engine-host>/health` returns `200 OK` and `GET https://<engine-host>/api/v1/products` *without* `X-Internal-Token` returns `403 FORBIDDEN`.

### Step 3: Deploy Node.js Express API Gateway (Render / Railway)
1. Deploy `retail-pos-api-gateway` (`backend/api-gateway/Dockerfile`).
2. Configure env vars:
   - `NODE_ENV=production`
   - `TRANSACTION_ENGINE_URL=https://<engine-host>` (or private internal URL on Railway)
   - `ENGINE_INTERNAL_TOKEN=<same token as INTERNAL_API_TOKEN>`
   - `CORS_ORIGIN=https://<your-vercel-domain>.vercel.app`
   - `ENGINE_REQUEST_TIMEOUT_MS=10000`
3. Verify `GET https://<gateway-host>/health/dependencies` returns `200 OK` (`transactionEngine.status: "ok"`).

### Step 4: Deploy React Dashboard (Vercel)
1. Connect `frontend/` root directory on Vercel (Framework Preset: Vite).
2. Set build-time env var `VITE_API_GATEWAY_URL=https://<gateway-host>`.
3. [frontend/vercel.json](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/frontend/vercel.json) handles SPA route rewrites so browser refreshes on `/inventory`, `/orders`, `/terminals`, and `/analytics` work cleanly.

### Step 5: Seed Synthetic Demo Data (Optional)
Run [database/seeds/demo_seed.py](file:///c:/Users/syedf/OneDrive/Desktop/Devoloper/Retail%20POS/retail-pos-inventory-engine/database/seeds/demo_seed.py) against the Gateway URL:
```bash
./.venv/bin/python database/seeds/demo_seed.py --gateway-url https://<gateway-host>
```

---

## 3. PostgreSQL Backup & Restore Procedure

### Manual Logical Backup (`pg_dump`)
```bash
pg_dump "$DATABASE_URL" --format=custom --no-owner --no-privileges -f retail_pos_backup_$(date +%Y%m%d).dump
```

### Point-in-Time / Branch Restore (Neon)
- Use Neon Console **Branches** to create an instant copy-on-write snapshot before running migrations or schema updates.

### Manual Restore (`pg_restore` into a clean target DB)
```bash
pg_restore --dbname="$TARGET_DATABASE_URL" --no-owner --no-privileges --clean --if-exists retail_pos_backup_YYYYMMDD.dump
```
