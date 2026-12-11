import type { NextFunction, Response } from "express";
import { GatewayError } from "../types/gateway";
import type { CorrelatedRequest } from "./correlationId";

export function notFoundHandler(req: CorrelatedRequest, res: Response): void {
  res.status(404).json({
    error: "NOT_FOUND",
    message: `Route ${req.method} ${req.originalUrl} not found`,
    correlationId: req.correlationId ?? "unknown",
  });
}

export function errorHandler(
  err: unknown,
  req: CorrelatedRequest,
  res: Response,
  _next: NextFunction,
): void {
  const correlationId = req.correlationId ?? "unknown";

  if (err instanceof GatewayError) {
    const errorPayload: Record<string, unknown> = {
      code: err.code,
      message: err.message,
    };
    if (err.details !== undefined) {
      errorPayload["details"] = err.details;
    }
    res.status(err.statusCode).json({
      error: errorPayload,
      correlationId,
    });
    return;
  }

  if (err instanceof SyntaxError && "body" in err) {
    res.status(400).json({
      error: {
        code: "INVALID_JSON",
        message: "Malformed JSON request body.",
      },
      correlationId,
    });
    return;
  }

  const message = err instanceof Error ? err.message : "Internal server error";
  if (process.env["NODE_ENV"] !== "test") {
    console.error(
      JSON.stringify({
        level: "error",
        service: "api-gateway",
        message: "Unhandled gateway error",
        errorType: err instanceof Error ? err.name : typeof err,
        correlationId,
      }),
    );
  }

  // Never expose stack traces or sensitive internal details to clients.
  res.status(500).json({
    error: {
      code: "INTERNAL_SERVER_ERROR",
      message: process.env["NODE_ENV"] === "production" ? "An unexpected error occurred" : message,
    },
    correlationId,
  });
}
