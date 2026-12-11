export interface PaginationMeta {
  total: number;
  limit: number;
  offset: number;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  unit_price: string;
  is_active: boolean;
  stock_quantity: number;
  created_at: string;
  updated_at: string;
}

export interface ProductListResponse {
  items: Product[];
  pagination: PaginationMeta;
}

export interface ProductCreatePayload {
  sku: string;
  name: string;
  unit_price: string;
  is_active?: boolean;
}

export interface ProductUpdatePayload {
  name?: string;
  unit_price?: string;
  is_active?: boolean;
}

export interface InventoryRecord {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  stock_quantity: number;
  version: number;
  updated_at: string;
}

export interface InventoryListResponse {
  items: InventoryRecord[];
  pagination: PaginationMeta;
}

export type MovementType = "INITIAL_SEED" | "SALE" | "RESTOCK" | "ADJUSTMENT";

export interface InventoryMovement {
  id: string;
  product_id: string;
  order_id: string | null;
  terminal_id: string | null;
  movement_type: MovementType;
  delta_quantity: number;
  balance_after: number;
  reason: string | null;
  created_at: string;
}

export interface InventoryMovementListResponse {
  product_id: string;
  items: InventoryMovement[];
  pagination: PaginationMeta;
}

export interface InventoryAdjustmentPayload {
  product_id: string;
  delta_quantity: number;
  reason: string;
  movement_type?: "RESTOCK" | "ADJUSTMENT" | "INITIAL_SEED";
  terminal_code?: string;
}

export interface InventoryAdjustmentResponse {
  inventory: InventoryRecord;
  movement: InventoryMovement;
}

export interface Terminal {
  id: string;
  terminal_code: string;
  name: string;
  is_active: boolean;
  created_at: string;
}

export interface TerminalListResponse {
  items: Terminal[];
  pagination: PaginationMeta;
}

export interface TerminalCreatePayload {
  terminal_code: string;
  name: string;
  is_active?: boolean;
}

export interface OrderItem {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  quantity: number;
  unit_price: string;
  line_total: string;
}

export interface Order {
  id: string;
  terminal_id: string;
  terminal_code: string;
  idempotency_key: string;
  status: "COMPLETED" | "CANCELLED";
  subtotal_amount: string;
  total_amount: string;
  items: OrderItem[];
  created_at: string;
}

export interface OrderListResponse {
  items: Order[];
  pagination: PaginationMeta;
}

export interface DependencyHealthResponse {
  status: "ok" | "degraded" | "unreachable";
  service: string;
  timestamp: string;
  correlationId: string;
  dependencies: {
    transactionEngine: {
      status: "ok" | "unreachable";
      statusCode?: number;
      detail?: string;
    };
  };
}

export type StockStatus = "IN_STOCK" | "LOW_STOCK" | "OUT_OF_STOCK";

export const LOW_STOCK_THRESHOLD = 10;
