import { apiClient, normalizeApiError } from "./client";
import type {
  DependencyHealthResponse,
  InventoryAdjustmentPayload,
  InventoryAdjustmentResponse,
  InventoryListResponse,
  InventoryMovementListResponse,
  InventoryRecord,
  Order,
  OrderListResponse,
  Product,
  ProductCreatePayload,
  ProductListResponse,
  ProductUpdatePayload,
  Terminal,
  TerminalCreatePayload,
  TerminalListResponse,
} from "../types/api";

export async function fetchGatewayHealth(
  signal?: AbortSignal,
): Promise<DependencyHealthResponse> {
  try {
    const res = await apiClient.get<DependencyHealthResponse>("/health/dependencies", {
      signal,
    });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchProducts(
  params: {
    limit?: number;
    offset?: number;
    is_active?: boolean;
    search?: string;
  },
  signal?: AbortSignal,
): Promise<ProductListResponse> {
  try {
    const res = await apiClient.get<ProductListResponse>("/api/v1/products", {
      params,
      signal,
    });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function createProduct(
  payload: ProductCreatePayload,
  signal?: AbortSignal,
): Promise<Product> {
  try {
    const res = await apiClient.post<Product>("/api/v1/products", payload, { signal });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function updateProduct(
  productId: string,
  payload: ProductUpdatePayload,
  signal?: AbortSignal,
): Promise<Product> {
  try {
    const res = await apiClient.patch<Product>(`/api/v1/products/${productId}`, payload, {
      signal,
    });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchInventory(
  params: { limit?: number; offset?: number; search?: string },
  signal?: AbortSignal,
): Promise<InventoryListResponse> {
  try {
    const res = await apiClient.get<InventoryListResponse>("/api/v1/inventory", {
      params,
      signal,
    });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchInventoryByProduct(
  productId: string,
  signal?: AbortSignal,
): Promise<InventoryRecord> {
  try {
    const res = await apiClient.get<InventoryRecord>(`/api/v1/inventory/${productId}`, {
      signal,
    });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function adjustInventory(
  payload: InventoryAdjustmentPayload,
  signal?: AbortSignal,
): Promise<InventoryAdjustmentResponse> {
  try {
    const res = await apiClient.post<InventoryAdjustmentResponse>(
      "/api/v1/inventory/adjustments",
      payload,
      { signal },
    );
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchInventoryMovements(
  productId: string,
  params: { limit?: number; offset?: number },
  signal?: AbortSignal,
): Promise<InventoryMovementListResponse> {
  try {
    const res = await apiClient.get<InventoryMovementListResponse>(
      `/api/v1/inventory/${productId}/movements`,
      { params, signal },
    );
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchOrders(
  params: {
    limit?: number;
    offset?: number;
    terminal_id?: string;
    terminal_code?: string;
    status?: string;
  },
  signal?: AbortSignal,
): Promise<OrderListResponse> {
  try {
    const res = await apiClient.get<OrderListResponse>("/api/v1/orders", {
      params,
      signal,
    });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchOrderById(orderId: string, signal?: AbortSignal): Promise<Order> {
  try {
    const res = await apiClient.get<Order>(`/api/v1/orders/${orderId}`, { signal });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchTerminals(
  params: { limit?: number; offset?: number; is_active?: boolean },
  signal?: AbortSignal,
): Promise<TerminalListResponse> {
  try {
    const res = await apiClient.get<TerminalListResponse>("/api/v1/terminals", {
      params,
      signal,
    });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function createTerminal(
  payload: TerminalCreatePayload,
  signal?: AbortSignal,
): Promise<Terminal> {
  try {
    const res = await apiClient.post<Terminal>("/api/v1/terminals", payload, { signal });
    return res.data;
  } catch (error) {
    throw normalizeApiError(error);
  }
}

export async function fetchAllOrders(signal?: AbortSignal): Promise<{
  orders: Order[];
  total: number;
  truncated: boolean;
}> {
  const pageSize = 100;
  const maxRecords = 2000;
  const first = await fetchOrders({ limit: pageSize, offset: 0 }, signal);
  const all = [...first.items];
  let offset = first.items.length;

  while (offset < first.pagination.total && all.length < maxRecords) {
    const page = await fetchOrders({ limit: pageSize, offset }, signal);
    if (page.items.length === 0) break;
    all.push(...page.items);
    offset += page.items.length;
  }

  return {
    orders: all,
    total: first.pagination.total,
    truncated: all.length < first.pagination.total,
  };
}

export async function fetchAllProducts(signal?: AbortSignal): Promise<Product[]> {
  const pageSize = 100;
  const first = await fetchProducts({ limit: pageSize, offset: 0 }, signal);
  const all = [...first.items];
  let offset = first.items.length;

  while (offset < first.pagination.total && all.length < 2000) {
    const page = await fetchProducts({ limit: pageSize, offset }, signal);
    if (page.items.length === 0) break;
    all.push(...page.items);
    offset += page.items.length;
  }
  return all;
}

export async function fetchAllInventory(signal?: AbortSignal): Promise<InventoryRecord[]> {
  const pageSize = 100;
  const first = await fetchInventory({ limit: pageSize, offset: 0 }, signal);
  const all = [...first.items];
  let offset = first.items.length;

  while (offset < first.pagination.total && all.length < 2000) {
    const page = await fetchInventory({ limit: pageSize, offset }, signal);
    if (page.items.length === 0) break;
    all.push(...page.items);
    offset += page.items.length;
  }
  return all;
}
