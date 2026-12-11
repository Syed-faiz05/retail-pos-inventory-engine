import { env } from "../config/env";
import { CORRELATION_ID_HEADER } from "../middleware/correlationId";
import type { DependencyHealthResponse, EngineHealthPayload } from "../types/health";

type EngineProbeResult = DependencyHealthResponse["dependencies"]["transactionEngine"];

export async function checkTransactionEngineHealth(
  correlationId: string,
): Promise<EngineProbeResult> {
  const url = `${env.TRANSACTION_ENGINE_URL.replace(/\/$/, "")}/health`;

  try {
    const headers: Record<string, string> = {
      Accept: "application/json",
      [CORRELATION_ID_HEADER]: correlationId,
    };
    if (env.ENGINE_INTERNAL_TOKEN) {
      headers["X-Internal-Token"] = env.ENGINE_INTERNAL_TOKEN;
    }
    const response = await fetch(url, {
      method: "GET",
      headers,
      signal: AbortSignal.timeout(env.ENGINE_REQUEST_TIMEOUT_MS),
    });

    if (!response.ok) {
      return {
        status: "unreachable",
        statusCode: response.status,
        detail: `Transaction engine responded with HTTP ${response.status}`,
      };
    }

    const upstream = (await response.json()) as EngineHealthPayload;
    return {
      status: "ok",
      statusCode: response.status,
      upstream,
    };
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Failed to reach transaction engine";
    return {
      status: "unreachable",
      detail,
    };
  }
}
