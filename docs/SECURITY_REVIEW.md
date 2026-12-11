# Security & Production Readiness Review

## Implemented Controls

1. **Zero Database Credentials in Frontend or API Gateway:**
   - React (`frontend/`) communicates exclusively with the Node.js API Gateway over HTTPS.
   - Node.js API Gateway (`backend/api-gateway/`) has zero PostgreSQL drivers and zero `DATABASE_URL` / `POSTGRES_*` environment variables.
2. **Internal Service Token Protection (`INTERNAL_API_TOKEN`):**
   - When `INTERNAL_API_TOKEN` is set on the Python Transaction Engine, all routes except `/health` reject direct calls lacking a matching `X-Internal-Token` (`403 FORBIDDEN`, verified with constant-time `hmac.compare_digest`).
   - OpenAPI/Swagger endpoints (`/docs`, `/openapi.json`) are disabled automatically when `APP_ENV=production`.
3. **Strict Production CORS (`cors.ts`, `env.validator.ts`):**
   - In `NODE_ENV=production`, no `localhost` origins are allowed by default; `CORS_ORIGIN` must explicitly list the production frontend origin(s).
4. **Rate Limiting & Security Headers (`rateLimit.ts`, `securityHeaders.ts`):**
   - Gateway enforces configurable per-IP rate limiting (`429 RATE_LIMIT_EXCEEDED` with `Retry-After`) and `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security` behind TLS proxies (`trust proxy`).
5. **No `localhost` URLs in Frontend Production Builds:**
   - `frontend/src/api/client.ts` resolves `VITE_API_GATEWAY_URL` at build time and eliminates `127.0.0.1:3000` from production bundles via `import.meta.env.DEV` gating.
6. **Sanitized Errors & Logs:**
   - SQLAlchemy uses `SecretStr` + `hide_parameters=True`, and global exception handlers never leak SQL statements, DB credentials, or stack traces to clients.

## Remaining Limitations

- **No Manager Authentication / RBAC Yet:** The existing backend does not implement user accounts or JWT/session auth. Before exposing the dashboard publicly beyond a portfolio demo, add an auth layer (e.g., OAuth/JWT on the Gateway) or restrict access via Cloudflare Access / IP allowlists.
- **In-Memory Rate Limiter State:** Gateway rate-limiting buckets live in Node.js process memory; horizontal Gateway scaling beyond 1 instance should move rate-limit counters to Redis.
- **Free-Tier Public FastAPI URL (Render Free):** If deploying on Render Free without private VPC networking, `INTERNAL_API_TOKEN` protects FastAPI endpoints; upgrading to Railway/VPC eliminates public ingress on FastAPI altogether.
