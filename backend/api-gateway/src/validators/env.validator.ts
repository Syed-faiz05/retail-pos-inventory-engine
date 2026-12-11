import { z } from "zod";

export const gatewayEnvSchema = z
  .object({
    NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
    PORT: z.coerce.number().int().min(1).max(65535).optional(),
    GATEWAY_PORT: z.coerce.number().int().min(1).max(65535).default(3000),
    LOG_LEVEL: z.enum(["debug", "info", "warn", "error"]).default("info"),
    TRANSACTION_ENGINE_URL: z.string().url().default("http://localhost:8000"),
    ENGINE_REQUEST_TIMEOUT_MS: z.coerce.number().int().min(100).max(60000).default(10000),
    ENGINE_INTERNAL_TOKEN: z.string().min(16).optional(),
    CORS_ORIGIN: z.string().optional(),
    RATE_LIMIT_WINDOW_MS: z.coerce.number().int().min(1000).max(3600000).default(60000),
    RATE_LIMIT_MAX_REQUESTS: z.coerce.number().int().min(10).max(100000).default(600),
  })
  .transform((data) => {
    const defaultLocalOrigins =
      "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173";
    return {
      ...data,
      CORS_ORIGIN:
        data.CORS_ORIGIN !== undefined
          ? data.CORS_ORIGIN
          : data.NODE_ENV === "production"
            ? ""
            : defaultLocalOrigins,
    };
  });

export type GatewayEnv = z.infer<typeof gatewayEnvSchema>;
