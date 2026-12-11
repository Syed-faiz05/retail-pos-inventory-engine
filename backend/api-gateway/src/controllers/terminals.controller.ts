import type { Response } from "express";
import type { CorrelatedRequest } from "../middleware/correlationId";
import { forwardToEngine, sendUpstreamResponse } from "../services/engineClient.service";
import type { TerminalDto, TerminalListDto } from "../types/gateway";

export async function createTerminal(req: CorrelatedRequest, res: Response): Promise<void> {
  const upstream = await forwardToEngine<TerminalDto>({
    method: "POST",
    path: "/api/v1/terminals",
    correlationId: req.correlationId ?? "unknown",
    body: req.body,
  });
  sendUpstreamResponse(res, upstream);
}

export async function listTerminals(req: CorrelatedRequest, res: Response): Promise<void> {
  const upstream = await forwardToEngine<TerminalListDto>({
    method: "GET",
    path: "/api/v1/terminals",
    correlationId: req.correlationId ?? "unknown",
    query: req.query,
  });
  sendUpstreamResponse(res, upstream);
}
