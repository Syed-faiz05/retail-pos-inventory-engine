import type { NextFunction, Request, Response } from "express";
import { env } from "../config/env";

const ALLOWED_ORIGINS = new Set(
  env.CORS_ORIGIN.split(",")
    .map((origin) => origin.trim())
    .filter((origin) => origin.length > 0),
);

export function corsMiddleware(req: Request, res: Response, next: NextFunction): void {
  const origin = req.header("origin");
  if (origin && (ALLOWED_ORIGINS.has("*") || ALLOWED_ORIGINS.has(origin))) {
    res.setHeader("Access-Control-Allow-Origin", origin);
    res.setHeader("Vary", "Origin");
    res.setHeader("Access-Control-Allow-Methods", "GET,POST,PATCH,PUT,DELETE,OPTIONS");
    res.setHeader(
      "Access-Control-Allow-Headers",
      "Content-Type,Idempotency-Key,X-Correlation-ID,X-Terminal-ID",
    );
    res.setHeader(
      "Access-Control-Expose-Headers",
      "X-Correlation-ID,X-Response-Time-Ms,X-Idempotent-Replay",
    );
  }

  if (req.method === "OPTIONS") {
    res.status(204).end();
    return;
  }

  next();
}
