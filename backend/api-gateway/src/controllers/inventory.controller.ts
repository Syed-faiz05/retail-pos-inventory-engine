import type { Response } from "express";
import type { CorrelatedRequest } from "../middleware/correlationId";
import { forwardToEngine, sendUpstreamResponse } from "../services/engineClient.service";
import type { InventoryDto, InventoryListDto } from "../types/gateway";

export async function listInventory(req: CorrelatedRequest, res: Response): Promise<void> {
  const upstream = await forwardToEngine<InventoryListDto>({
    method: "GET",
    path: "/api/v1/inventory",
    correlationId: req.correlationId ?? "unknown",
    query: req.query,
  });
  sendUpstreamResponse(res, upstream);
}

export async function getInventory(req: CorrelatedRequest, res: Response): Promise<void> {
  const productId = req.params["productId"] ?? "";
  const upstream = await forwardToEngine<InventoryDto>({
    method: "GET",
    path: `/api/v1/inventory/${encodeURIComponent(productId)}`,
    correlationId: req.correlationId ?? "unknown",
  });
  sendUpstreamResponse(res, upstream);
}

export async function adjustInventory(req: CorrelatedRequest, res: Response): Promise<void> {
  const upstream = await forwardToEngine({
    method: "POST",
    path: "/api/v1/inventory/adjustments",
    correlationId: req.correlationId ?? "unknown",
    body: req.body,
  });
  sendUpstreamResponse(res, upstream);
}

export async function listInventoryMovements(req: CorrelatedRequest, res: Response): Promise<void> {
  const productId = req.params["productId"] ?? "";
  const upstream = await forwardToEngine({
    method: "GET",
    path: `/api/v1/inventory/${encodeURIComponent(productId)}/movements`,
    correlationId: req.correlationId ?? "unknown",
    query: req.query,
  });
  sendUpstreamResponse(res, upstream);
}
