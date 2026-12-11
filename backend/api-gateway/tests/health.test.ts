import request from "supertest";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createApp } from "../src/app";

describe("API Gateway Health Endpoints", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("GET /health returns 200 and gateway metadata with timing & correlation headers", async () => {
    const app = createApp();
    const res = await request(app).get("/health");

    expect(res.status).toBe(200);
    expect(res.headers["x-correlation-id"]).toBeTruthy();
    expect(res.headers["x-response-time-ms"]).toBeTruthy();
    expect(res.body).toMatchObject({
      status: "ok",
      service: "api-gateway",
    });
  });

  it("GET /health/dependencies returns 200 when transaction engine is healthy", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            status: "ok",
            service: "transaction-engine",
            environment: "test",
          }),
      }),
    );

    const app = createApp();
    const res = await request(app).get("/health/dependencies");

    expect(res.status).toBe(200);
    expect(res.body).toMatchObject({
      status: "ok",
      service: "api-gateway",
      dependencies: {
        transactionEngine: {
          status: "ok",
          statusCode: 200,
        },
      },
    });
  });

  it("GET /health/dependencies returns 503 when transaction engine is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("connect ECONNREFUSED")));

    const app = createApp();
    const res = await request(app).get("/health/dependencies");

    expect(res.status).toBe(503);
    expect(res.body).toMatchObject({
      status: "degraded",
      service: "api-gateway",
      dependencies: {
        transactionEngine: {
          status: "unreachable",
        },
      },
    });
  });

  it("returns 404 JSON for unknown routes", async () => {
    const app = createApp();
    const res = await request(app).get("/does-not-exist");

    expect(res.status).toBe(404);
    expect(res.body).toMatchObject({
      error: "NOT_FOUND",
    });
  });

  it("sets CORS headers for allowed browser origins and handles OPTIONS preflight", async () => {
    const app = createApp();
    const res = await request(app)
      .options("/api/v1/products")
      .set("Origin", "http://localhost:5173");

    expect(res.status).toBe(204);
    expect(res.headers["access-control-allow-origin"]).toBe("http://localhost:5173");
  });
});
