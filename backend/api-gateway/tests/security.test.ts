import request from "supertest";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createApp } from "../src/app";
import { env } from "../src/config/env";
import { resetRateLimitBuckets } from "../src/middleware/rateLimit";

describe("API Gateway Production Security Controls", () => {
  const originalEnv = { ...env };

  afterEach(() => {
    Object.assign(env, originalEnv);
    resetRateLimitBuckets();
    vi.unstubAllGlobals();
  });

  it("sets hardened security response headers on all responses", async () => {
    const app = createApp();
    const res = await request(app).get("/health");

    expect(res.status).toBe(200);
    expect(res.headers["x-content-type-options"]).toBe("nosniff");
    expect(res.headers["x-frame-options"]).toBe("DENY");
    expect(res.headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
    expect(res.headers["x-powered-by"]).toBeUndefined();
  });

  it("forwards X-Internal-Token when ENGINE_INTERNAL_TOKEN is configured", async () => {
    env.ENGINE_INTERNAL_TOKEN = "0123456789abcdef0123456789abcdef";
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], pagination: { total: 0, limit: 20, offset: 0 } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const app = createApp();
    const res = await request(app).get("/api/v1/products");
    expect(res.status).toBe(200);

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    const headers = init.headers as Record<string, string>;
    expect(headers["X-Internal-Token"]).toBe("0123456789abcdef0123456789abcdef");
  });

  it("enforces rate limiting in non-test environments and returns 429", async () => {
    env.NODE_ENV = "production";
    env.RATE_LIMIT_MAX_REQUESTS = 2;
    env.RATE_LIMIT_WINDOW_MS = 60_000;

    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({ items: [], pagination: { total: 0, limit: 20, offset: 0 } }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const app = createApp();
    expect((await request(app).get("/api/v1/products")).status).toBe(200);
    expect((await request(app).get("/api/v1/products")).status).toBe(200);

    const limited = await request(app).get("/api/v1/products");
    expect(limited.status).toBe(429);
    expect(limited.body).toMatchObject({ error: { code: "RATE_LIMIT_EXCEEDED" } });
    expect(limited.headers["retry-after"]).toBeTruthy();
  });
});
