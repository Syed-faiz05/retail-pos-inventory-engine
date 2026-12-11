import type { Response } from "express";
import { env } from "../config/env";
import type { CorrelatedRequest } from "../middleware/correlationId";
import { checkTransactionEngineHealth } from "../services/engineHealth.service";
import type { DependencyHealthResponse, GatewayHealthResponse } from "../types/health";

export function getGatewayHealth(req: CorrelatedRequest, res: Response): void {
  const payload: GatewayHealthResponse = {
    status: "ok",
    service: "api-gateway",
    environment: env.NODE_ENV,
    timestamp: new Date().toISOString(),
    correlationId: req.correlationId ?? "unknown",
  };

  res.status(200).json(payload);
}

export async function getSystemHealth(req: CorrelatedRequest, res: Response): Promise<void> {
  const correlationId = req.correlationId ?? "unknown";
  const engineResult = await checkTransactionEngineHealth(correlationId);
  const allHealthy = engineResult.status === "ok";

  const payload: DependencyHealthResponse = {
    status: allHealthy ? "ok" : "degraded",
    service: "api-gateway",
    timestamp: new Date().toISOString(),
    correlationId,
    dependencies: {
      transactionEngine: engineResult,
    },
  };

  res.status(allHealthy ? 200 : 503).json(payload);
}
