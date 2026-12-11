export type ServiceHealthStatus = "ok" | "degraded" | "unreachable";

export interface GatewayHealthResponse {
  status: "ok";
  service: "api-gateway";
  environment: string;
  timestamp: string;
  correlationId: string;
}

export interface EngineHealthPayload {
  status: string;
  service: string;
  environment?: string;
  timestamp?: string;
}

export interface DependencyHealthResponse {
  status: ServiceHealthStatus;
  service: "api-gateway";
  timestamp: string;
  correlationId: string;
  dependencies: {
    transactionEngine: {
      status: "ok" | "unreachable";
      statusCode?: number;
      detail?: string;
      upstream?: EngineHealthPayload;
    };
  };
}
