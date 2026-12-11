import type { NextFunction, Request, Response } from "express";
import { env } from "../config/env";
import type { CorrelatedRequest } from "./correlationId";

interface RateBucket {
  count: number;
  resetAtMs: number;
}

const buckets = new Map<string, RateBucket>();

export function resetRateLimitBuckets(): void {
  buckets.clear();
}

export function rateLimitMiddleware(req: Request, res: Response, next: NextFunction): void {
  if (env.NODE_ENV === "test" || req.path === "/health" || req.path === "/health/dependencies") {
    next();
    return;
  }

  const now = Date.now();
  const clientKey = req.ip || req.socket.remoteAddress || "unknown";
  const existing = buckets.get(clientKey);

  if (!existing || now >= existing.resetAtMs) {
    buckets.set(clientKey, { count: 1, resetAtMs: now + env.RATE_LIMIT_WINDOW_MS });
    res.setHeader("X-RateLimit-Limit", String(env.RATE_LIMIT_MAX_REQUESTS));
    res.setHeader("X-RateLimit-Remaining", String(env.RATE_LIMIT_MAX_REQUESTS - 1));
    next();
    return;
  }

  existing.count += 1;
  const remaining = Math.max(0, env.RATE_LIMIT_MAX_REQUESTS - existing.count);
  res.setHeader("X-RateLimit-Limit", String(env.RATE_LIMIT_MAX_REQUESTS));
  res.setHeader("X-RateLimit-Remaining", String(remaining));

  if (existing.count > env.RATE_LIMIT_MAX_REQUESTS) {
    const retryAfterSec = Math.max(1, Math.ceil((existing.resetAtMs - now) / 1000));
    res.setHeader("Retry-After", String(retryAfterSec));
    res.status(429).json({
      error: {
        code: "RATE_LIMIT_EXCEEDED",
        message: "Too many requests. Please slow down and retry shortly.",
      },
      correlationId: (req as CorrelatedRequest).correlationId ?? "unknown",
    });
    return;
  }

  next();
}
