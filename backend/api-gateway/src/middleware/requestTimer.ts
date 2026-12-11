import type { NextFunction, Request, Response } from "express";

export function requestTimerMiddleware(_req: Request, res: Response, next: NextFunction): void {
  const startNs = process.hrtime.bigint();
  const originalEnd = res.end.bind(res);

  res.end = ((...args: Parameters<Response["end"]>): Response => {
    if (!res.headersSent) {
      const durationMs = Number(process.hrtime.bigint() - startNs) / 1_000_000;
      res.setHeader("X-Response-Time-Ms", durationMs.toFixed(2));
    }
    return originalEnd(...args);
  }) as Response["end"];

  next();
}
