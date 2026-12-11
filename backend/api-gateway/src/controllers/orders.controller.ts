import type { Response } from "express";
import type { CorrelatedRequest } from "../middleware/correlationId";
import { forwardToEngine, sendUpstreamResponse } from "../services/engineClient.service";
import { GatewayError, type OrderDto, type OrderListDto } from "../types/gateway";

interface OrderBodyShape {
  idempotency_key?: string;
}

export async function createOrder(req: CorrelatedRequest, res: Response): Promise<void> {
  const headerKey = req.header("idempotency-key")?.trim();
  const bodyKey = (req.body as OrderBodyShape | undefined)?.idempotency_key?.trim();

  if (!headerKey && !bodyKey) {
    throw new GatewayError(
      400,
      "VALIDATION_ERROR",
      "Idempotency-Key header or idempotency_key field is required.",
    );
  }
  if (headerKey && bodyKey && headerKey !== bodyKey) {
    throw new GatewayError(
      400,
      "VALIDATION_ERROR",
      "Idempotency-Key header does not match body idempotency_key.",
    );
  }

  const upstream = await forwardToEngine<OrderDto>({
    method: "POST",
    path: "/api/v1/orders",
    correlationId: req.correlationId ?? "unknown",
    headers: {
      "Idempotency-Key": headerKey ?? bodyKey,
    },
    body: req.body,
  });
  sendUpstreamResponse(res, upstream);
}

export async function listOrders(req: CorrelatedRequest, res: Response): Promise<void> {
  const upstream = await forwardToEngine<OrderListDto>({
    method: "GET",
    path: "/api/v1/orders",
    correlationId: req.correlationId ?? "unknown",
    query: req.query,
  });
  sendUpstreamResponse(res, upstream);
}

export async function getOrder(req: CorrelatedRequest, res: Response): Promise<void> {
  const orderId = req.params["orderId"] ?? "";
  const upstream = await forwardToEngine<OrderDto>({
    method: "GET",
    path: `/api/v1/orders/${encodeURIComponent(orderId)}`,
    correlationId: req.correlationId ?? "unknown",
  });
  sendUpstreamResponse(res, upstream);
}
