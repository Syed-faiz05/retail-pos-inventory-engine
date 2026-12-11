import request from "supertest";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createApp } from "../src/app";

function mockEngineResponse(
  status: number,
  body: unknown,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
  });
}

describe("API Gateway Proxy & Validation Routes", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("forwards product CRUD requests and query parameters cleanly", async () => {
    const productId = "11111111-1111-4111-8111-111111111111";
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        mockEngineResponse(201, {
          id: productId,
          sku: "MILK-1L",
          name: "Whole Milk",
          unit_price: "3.50",
          stock_quantity: 0,
        }),
      )
      .mockResolvedValueOnce(
        mockEngineResponse(200, {
          items: [{ id: productId, sku: "MILK-1L" }],
          pagination: { total: 1, limit: 10, offset: 0 },
        }),
      )
      .mockResolvedValueOnce(mockEngineResponse(200, { id: productId, sku: "MILK-1L" }))
      .mockResolvedValueOnce(
        mockEngineResponse(200, { id: productId, sku: "MILK-1L", name: "Organic Milk" }),
      );

    vi.stubGlobal("fetch", fetchMock);
    const app = createApp();

    const createRes = await request(app)
      .post("/api/v1/products")
      .send({ sku: "MILK-1L", name: "Whole Milk", unit_price: "3.50" });
    expect(createRes.status).toBe(201);
    expect(createRes.body).toMatchObject({ id: productId });

    const listRes = await request(app).get(
      "/api/v1/products?limit=10&offset=0&is_active=true&search=MILK",
    );
    expect(listRes.status).toBe(200);
    const calledListUrl = String(fetchMock.mock.calls[1]?.[0]);
    expect(calledListUrl).toContain("/api/v1/products?");
    expect(calledListUrl).toContain("limit=10");
    expect(calledListUrl).toContain("offset=0");
    expect(calledListUrl).toContain("is_active=true");
    expect(calledListUrl).toContain("search=MILK");

    const getRes = await request(app).get(`/api/v1/products/${productId}`);
    expect(getRes.status).toBe(200);

    const patchRes = await request(app)
      .patch(`/api/v1/products/${productId}`)
      .send({ name: "Organic Milk" });
    expect(patchRes.status).toBe(200);
    expect(patchRes.body).toMatchObject({ name: "Organic Milk" });
  });

  it("forwards inventory retrieval, adjustments, and movement history", async () => {
    const productId = "22222222-2222-4222-8222-222222222222";
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        mockEngineResponse(200, { items: [], pagination: { total: 0, limit: 20, offset: 0 } }),
      )
      .mockResolvedValueOnce(mockEngineResponse(200, { product_id: productId, stock_quantity: 10 }))
      .mockResolvedValueOnce(
        mockEngineResponse(201, {
          inventory: { product_id: productId, stock_quantity: 15 },
          movement: { delta_quantity: 5, balance_after: 15 },
        }),
      )
      .mockResolvedValueOnce(
        mockEngineResponse(200, {
          product_id: productId,
          items: [{ delta_quantity: 5, balance_after: 15 }],
          pagination: { total: 1, limit: 5, offset: 0 },
        }),
      );

    vi.stubGlobal("fetch", fetchMock);
    const app = createApp();

    expect((await request(app).get("/api/v1/inventory?search=TEA")).status).toBe(200);
    expect((await request(app).get(`/api/v1/inventory/${productId}`)).status).toBe(200);

    const adjRes = await request(app)
      .post("/api/v1/inventory/adjustments")
      .send({ product_id: productId, delta_quantity: 5, reason: "Restock" });
    expect(adjRes.status).toBe(201);
    expect(adjRes.body).toMatchObject({ inventory: { stock_quantity: 15 } });

    const movRes = await request(app).get(
      `/api/v1/inventory/${productId}/movements?limit=5&offset=0`,
    );
    expect(movRes.status).toBe(200);
    expect(String(fetchMock.mock.calls[3]?.[0])).toContain("limit=5");
  });

  it("forwards terminal registration, order creation with Idempotency-Key, and order retrieval", async () => {
    const terminalId = "33333333-3333-4333-8333-333333333333";
    const productId = "44444444-4444-4444-8444-444444444444";
    const orderId = "55555555-5555-4555-8555-555555555555";

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(mockEngineResponse(201, { id: terminalId, terminal_code: "POS-01" }))
      .mockResolvedValueOnce(
        mockEngineResponse(200, {
          items: [{ id: terminalId }],
          pagination: { total: 1, limit: 20, offset: 0 },
        }),
      )
      .mockResolvedValueOnce(
        mockEngineResponse(
          201,
          { id: orderId, terminal_id: terminalId, total_amount: "10.00" },
          { "X-Idempotent-Replay": "true" },
        ),
      )
      .mockResolvedValueOnce(
        mockEngineResponse(200, {
          items: [{ id: orderId }],
          pagination: { total: 1, limit: 10, offset: 0 },
        }),
      )
      .mockResolvedValueOnce(mockEngineResponse(200, { id: orderId, status: "COMPLETED" }));

    vi.stubGlobal("fetch", fetchMock);
    const app = createApp();

    expect(
      (
        await request(app)
          .post("/api/v1/terminals")
          .send({ terminal_code: "POS-01", name: "POS 1" })
      ).status,
    ).toBe(201);
    expect((await request(app).get("/api/v1/terminals")).status).toBe(200);

    const orderRes = await request(app)
      .post("/api/v1/orders")
      .set("Idempotency-Key", "idem-key-123")
      .send({
        terminal_id: terminalId,
        items: [{ product_id: productId, quantity: 2 }],
      });

    expect(orderRes.status).toBe(201);
    expect(orderRes.headers["x-idempotent-replay"]).toBe("true");
    expect(orderRes.body).toMatchObject({ id: orderId });

    const forwardInit = fetchMock.mock.calls[2]?.[1] as RequestInit;
    const forwardedHeaders = forwardInit.headers as Record<string, string>;
    expect(forwardedHeaders["Idempotency-Key"]).toBe("idem-key-123");
    expect(forwardedHeaders["x-correlation-id"]).toBeTruthy();

    const ordersList = await request(app).get("/api/v1/orders?limit=10&terminal_code=POS-01");
    expect(ordersList.status).toBe(200);
    expect(String(fetchMock.mock.calls[3]?.[0])).toContain("terminal_code=POS-01");

    const orderGet = await request(app).get(`/api/v1/orders/${orderId}`);
    expect(orderGet.status).toBe(200);
    expect(orderGet.body).toMatchObject({ id: orderId });
  });

  it("preserves Python HTTP 400, 404, 409, and 500 responses accurately", async () => {
    const productId = "66666666-6666-4666-8666-666666666666";
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        mockEngineResponse(400, { error: { code: "BAD_REQUEST", message: "Bad" } }),
      )
      .mockResolvedValueOnce(
        mockEngineResponse(404, { error: { code: "RESOURCE_NOT_FOUND", message: "Missing" } }),
      )
      .mockResolvedValueOnce(
        mockEngineResponse(409, { error: { code: "INSUFFICIENT_STOCK", message: "Out of stock" } }),
      )
      .mockResolvedValueOnce(
        mockEngineResponse(500, { error: { code: "DATABASE_ERROR", message: "DB failed" } }),
      );

    vi.stubGlobal("fetch", fetchMock);
    const app = createApp();

    const res400 = await request(app)
      .post("/api/v1/products")
      .send({ sku: "SKU-1", name: "Item", unit_price: "1.00" });
    expect(res400.status).toBe(400);
    expect(res400.body).toMatchObject({ error: { code: "BAD_REQUEST" } });

    const res404 = await request(app).get(`/api/v1/products/${productId}`);
    expect(res404.status).toBe(404);
    expect(res404.body).toMatchObject({ error: { code: "RESOURCE_NOT_FOUND" } });

    const res409 = await request(app)
      .post("/api/v1/inventory/adjustments")
      .send({ product_id: productId, delta_quantity: -5, reason: "Sale" });
    expect(res409.status).toBe(409);
    expect(res409.body).toMatchObject({ error: { code: "INSUFFICIENT_STOCK" } });

    const res500 = await request(app).get("/api/v1/orders");
    expect(res500.status).toBe(500);
    expect(res500.body).toMatchObject({ error: { code: "DATABASE_ERROR" } });
  });

  it("returns 503 when Python service is unavailable and 504 on timeout", async () => {
    const timeoutErr = new Error("The operation timed out");
    timeoutErr.name = "TimeoutError";

    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new Error("connect ECONNREFUSED 127.0.0.1:8000"))
      .mockRejectedValueOnce(timeoutErr);

    vi.stubGlobal("fetch", fetchMock);
    const app = createApp();

    const unavailableRes = await request(app).get("/api/v1/products");
    expect(unavailableRes.status).toBe(503);
    expect(unavailableRes.body).toMatchObject({ error: { code: "SERVICE_UNAVAILABLE" } });

    const timeoutRes = await request(app).get("/api/v1/products");
    expect(timeoutRes.status).toBe(504);
    expect(timeoutRes.body).toMatchObject({ error: { code: "GATEWAY_TIMEOUT" } });
  });

  it("rejects invalid payloads, missing Idempotency-Key, and invalid UUIDs with 400", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const app = createApp();

    // Missing Idempotency-Key on POST /orders
    const missingKey = await request(app)
      .post("/api/v1/orders")
      .send({
        terminal_code: "POS-01",
        items: [{ product_id: "77777777-7777-4777-8777-777777777777", quantity: 1 }],
      });
    expect(missingKey.status).toBe(400);
    expect(missingKey.body).toMatchObject({ error: { code: "VALIDATION_ERROR" } });

    // Empty order items
    const emptyItems = await request(app)
      .post("/api/v1/orders")
      .set("Idempotency-Key", "k1")
      .send({ terminal_code: "POS-01", items: [] });
    expect(emptyItems.status).toBe(400);

    // Invalid UUID route parameter
    const badUuid = await request(app).get("/api/v1/orders/not-a-uuid");
    expect(badUuid.status).toBe(400);

    // Attempt to pass stock_quantity on POST /products
    const badProduct = await request(app)
      .post("/api/v1/products")
      .send({ sku: "X", name: "Item", unit_price: "2.00", stock_quantity: 99 });
    expect(badProduct.status).toBe(400);

    // Malformed JSON body
    const malformedJson = await request(app)
      .post("/api/v1/terminals")
      .set("Content-Type", "application/json")
      .send("{invalid-json");
    expect(malformedJson.status).toBe(400);
    expect(malformedJson.body).toMatchObject({ error: { code: "INVALID_JSON" } });

    // None of these should have hit Python.
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
