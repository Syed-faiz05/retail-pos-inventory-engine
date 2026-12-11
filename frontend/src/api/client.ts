import axios, { AxiosError } from "axios";

const rawEnvUrl = import.meta.env.VITE_API_GATEWAY_URL?.trim();

// In production builds, never embed a localhost fallback URL.
export const API_GATEWAY_URL = rawEnvUrl
  ? rawEnvUrl.replace(/\/$/, "")
  : import.meta.env.DEV
    ? "http://127.0.0.1:3000"
    : "";

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly isCanceled: boolean;

  constructor(message: string, status = 0, code = "NETWORK_ERROR", isCanceled = false) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.isCanceled = isCanceled;
  }
}

export const apiClient = axios.create({
  baseURL: API_GATEWAY_URL,
  timeout: 10000,
  headers: {
    Accept: "application/json",
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    config.headers.set("X-Correlation-ID", crypto.randomUUID());
  }
  return config;
});

interface RawErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
  };
  message?: string;
}

export function normalizeApiError(error: unknown): ApiClientError {
  if (error instanceof ApiClientError) {
    return error;
  }

  if (axios.isCancel(error)) {
    return new ApiClientError("Request was canceled.", 0, "CANCELED", true);
  }

  if (error instanceof AxiosError) {
    if (error.code === "ERR_CANCELED") {
      return new ApiClientError("Request was canceled.", 0, "CANCELED", true);
    }

    const status = error.response?.status ?? 0;
    const data = error.response?.data as RawErrorEnvelope | undefined;
    const code = data?.error?.code ?? (status === 0 ? "GATEWAY_UNREACHABLE" : "API_ERROR");
    const message =
      data?.error?.message ??
      data?.message ??
      (status === 0
        ? "Unable to reach the Node.js API Gateway. Ensure Docker services are running."
        : `Request failed with status ${status}.`);

    return new ApiClientError(message, status, code, false);
  }

  if (error instanceof Error) {
    return new ApiClientError(error.message, 0, "UNKNOWN_ERROR", false);
  }

  return new ApiClientError("An unexpected error occurred.", 0, "UNKNOWN_ERROR", false);
}
