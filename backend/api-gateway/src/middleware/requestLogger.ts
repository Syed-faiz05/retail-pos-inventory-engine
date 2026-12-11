import type { NextFunction, Response } from "express";
import type { CorrelatedRequest } from "./correlationId";

export function requestLoggerMiddleware(
  req: CorrelatedRequest,
  res: Response,
  next: NextFunction,
): void {
  const startNs = process.hrtime.bigint();

  res.on("finish", () => {
    const durationMs = Number(process.hrtime.bigint() - startNs) / 1_000_000;
    if (process.env["NODE_ENV"] === "test") {
      return;
    }
    console.info(
      JSON.stringify({
        level: res.statusCode >= 500 ? "error" : "info",
        service: "api-gateway",
        method: req.method,
        path: req.originalUrl,
        statusCode: res.statusCode,
        durationMs: Number(durationMs.toFixed(2)),
        correlationId: req.correlationId ?? "unknown",
      }),
    );
  });

  next();
}
