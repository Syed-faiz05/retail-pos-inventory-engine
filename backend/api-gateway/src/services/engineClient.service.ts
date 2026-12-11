import type { Response } from "express";
import { env } from "../config/env";
import { CORRELATION_ID_HEADER } from "../middleware/correlationId";
import { GatewayError, type UpstreamResponse } from "../types/gateway";

export interface EngineRequestOptions {
  method: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  path: string;
  correlationId: string;
  query?: Record<string, unknown>;
  body?: unknown;
  headers?: Record<string, string | undefined>;
}

function buildEngineUrl(path: string, query?: Record<string, unknown>): string {
  const baseUrl = env.TRANSACTION_ENGINE_URL.replace(/\/$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${baseUrl}${normalizedPath}`);

  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null) {
        continue;
      }
      if (Array.isArray(value)) {
        for (const item of value) {
          if (typeof item === "string" || typeof item === "number" || typeof item === "boolean") {
            url.searchParams.append(key, String(item));
          }
        }
      } else if (
        typeof value === "string" ||
        typeof value === "number" ||
        typeof value === "boolean"
      ) {
        url.searchParams.set(key, String(value));
      }
    }
  }

  return url.toString();
}

function isTimeoutError(error: unknown): boolean {
  if (!(error instanceof Error)) {
    return false;
  }
  return error.name === "TimeoutError" || error.name === "AbortError";
}

export async function forwardToEngine<T = unknown>(
  options: EngineRequestOptions,
): Promise<UpstreamResponse<T>> {
  const url = buildEngineUrl(options.path, options.query);
  const outboundHeaders: Record<string, string> = {
    Accept: "application/json",
    [CORRELATION_ID_HEADER]: options.correlationId,
  };
  if (env.ENGINE_INTERNAL_TOKEN) {
    outboundHeaders["X-Internal-Token"] = env.ENGINE_INTERNAL_TOKEN;
  }

  if (options.headers) {
    for (const [key, value] of Object.entries(options.headers)) {
      if (value !== undefined && value.trim().length > 0) {
        outboundHeaders[key] = value.trim();
      }
    }
  }

  const fetchInit: RequestInit = {
    method: options.method,
    headers: outboundHeaders,
    signal: AbortSignal.timeout(env.ENGINE_REQUEST_TIMEOUT_MS),
  };

  if (options.body !== undefined) {
    outboundHeaders["Content-Type"] = "application/json";
    fetchInit.body = JSON.stringify(options.body);
  }

  let response: globalThis.Response;
  try {
    response = await fetch(url, fetchInit);
  } catch (error) {
    if (isTimeoutError(error)) {
      throw new GatewayError(504, "GATEWAY_TIMEOUT", "Transaction engine request timed out.");
    }
    throw new GatewayError(
      503,
      "SERVICE_UNAVAILABLE",
      "Transaction engine is currently unavailable.",
    );
  }

  const forwardedHeaders: Record<string, string> = {};
  const replayHeader = response.headers.get("x-idempotent-replay");
  if (replayHeader) {
    forwardedHeaders["X-Idempotent-Replay"] = replayHeader;
  }

  const rawBody = await response.text();
  if (!rawBody) {
    return {
      status: response.status,
      data: {} as T,
      headers: forwardedHeaders,
    };
  }

  try {
    const parsed = JSON.parse(rawBody) as T;
    return {
      status: response.status,
      data: parsed,
      headers: forwardedHeaders,
    };
  } catch {
    throw new GatewayError(
      502,
      "BAD_GATEWAY",
      "Received an invalid response from the transaction engine.",
    );
  }
}

export function sendUpstreamResponse(res: Response, upstream: UpstreamResponse): void {
  for (const [key, value] of Object.entries(upstream.headers)) {
    res.setHeader(key, value);
  }
  res.status(upstream.status).json(upstream.data);
}
