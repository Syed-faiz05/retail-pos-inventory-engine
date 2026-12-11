import type { NextFunction, Request, Response } from "express";
import type { ZodType } from "zod";
import { GatewayError } from "../types/gateway";

export interface ValidationSchemas {
  params?: ZodType<unknown>;
  query?: ZodType<unknown>;
  body?: ZodType<unknown>;
}

export function validateRequest(schemas: ValidationSchemas) {
  return (req: Request, _res: Response, next: NextFunction): void => {
    if (schemas.params) {
      const parsed = schemas.params.safeParse(req.params);
      if (!parsed.success) {
        next(
          new GatewayError(
            400,
            "VALIDATION_ERROR",
            "Invalid route parameters.",
            parsed.error.flatten().fieldErrors,
          ),
        );
        return;
      }
    }

    if (schemas.query) {
      const parsed = schemas.query.safeParse(req.query);
      if (!parsed.success) {
        next(
          new GatewayError(
            400,
            "VALIDATION_ERROR",
            "Invalid query parameters.",
            parsed.error.flatten().fieldErrors,
          ),
        );
        return;
      }
    }

    if (schemas.body) {
      const parsed = schemas.body.safeParse(req.body);
      if (!parsed.success) {
        next(
          new GatewayError(
            400,
            "VALIDATION_ERROR",
            "Invalid request payload.",
            parsed.error.flatten(),
          ),
        );
        return;
      }
      req.body = parsed.data;
    }

    next();
  };
}
