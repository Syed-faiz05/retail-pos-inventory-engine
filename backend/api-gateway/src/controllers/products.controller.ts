import type { Response } from "express";
import type { CorrelatedRequest } from "../middleware/correlationId";
import { forwardToEngine, sendUpstreamResponse } from "../services/engineClient.service";
import type { ProductDto, ProductListDto } from "../types/gateway";

export async function createProduct(req: CorrelatedRequest, res: Response): Promise<void> {
  const upstream = await forwardToEngine<ProductDto>({
    method: "POST",
    path: "/api/v1/products",
    correlationId: req.correlationId ?? "unknown",
    body: req.body,
  });
  sendUpstreamResponse(res, upstream);
}

export async function listProducts(req: CorrelatedRequest, res: Response): Promise<void> {
  const upstream = await forwardToEngine<ProductListDto>({
    method: "GET",
    path: "/api/v1/products",
    correlationId: req.correlationId ?? "unknown",
    query: req.query,
  });
  sendUpstreamResponse(res, upstream);
}

export async function getProduct(req: CorrelatedRequest, res: Response): Promise<void> {
  const productId = req.params["productId"] ?? "";
  const upstream = await forwardToEngine<ProductDto>({
    method: "GET",
    path: `/api/v1/products/${encodeURIComponent(productId)}`,
    correlationId: req.correlationId ?? "unknown",
  });
  sendUpstreamResponse(res, upstream);
}

export async function updateProduct(req: CorrelatedRequest, res: Response): Promise<void> {
  const productId = req.params["productId"] ?? "";
  const upstream = await forwardToEngine<ProductDto>({
    method: "PATCH",
    path: `/api/v1/products/${encodeURIComponent(productId)}`,
    correlationId: req.correlationId ?? "unknown",
    body: req.body,
  });
  sendUpstreamResponse(res, upstream);
}
