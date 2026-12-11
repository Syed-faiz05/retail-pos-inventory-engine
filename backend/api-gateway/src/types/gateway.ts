export class GatewayError extends Error {
  public readonly statusCode: number;
  public readonly code: string;
  public readonly details?: unknown;

  constructor(statusCode: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "GatewayError";
    this.statusCode = statusCode;
    this.code = code;
    this.details = details;
  }
}

export interface UpstreamResponse<T = unknown> {
  status: number;
  data: T;
  headers: Record<string, string>;
}

export interface PaginationMetaDto {
  total: number;
  limit: number;
  offset: number;
}

export interface ProductDto {
  id: string;
  sku: string;
  name: string;
  unit_price: string;
  is_active: boolean;
  stock_quantity: number;
  created_at: string;
  updated_at: string;
}

export interface ProductListDto {
  items: ProductDto[];
  pagination: PaginationMetaDto;
}

export interface InventoryDto {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  stock_quantity: number;
  version: number;
  updated_at: string;
}

export interface InventoryListDto {
  items: InventoryDto[];
  pagination: PaginationMetaDto;
}

export interface OrderItemDto {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  quantity: number;
  unit_price: string;
  line_total: string;
}

export interface OrderDto {
  id: string;
  terminal_id: string;
  terminal_code: string;
  idempotency_key: string;
  status: string;
  subtotal_amount: string;
  total_amount: string;
  items: OrderItemDto[];
  created_at: string;
}

export interface OrderListDto {
  items: OrderDto[];
  pagination: PaginationMetaDto;
}

export interface TerminalDto {
  id: string;
  terminal_code: string;
  name: string;
  is_active: boolean;
  created_at: string;
}

export interface TerminalListDto {
  items: TerminalDto[];
  pagination: PaginationMetaDto;
}
