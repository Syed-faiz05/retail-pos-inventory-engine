import { LOW_STOCK_THRESHOLD, type StockStatus } from "../types/api";

export function formatCurrency(value: string | number): string {
  const numeric = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(numeric)) {
    return "$0.00";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(numeric);
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function formatTimeBucket(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
  }).format(date);
}

export function getStockStatus(stockQuantity: number): StockStatus {
  if (stockQuantity <= 0) {
    return "OUT_OF_STOCK";
  }
  if (stockQuantity <= LOW_STOCK_THRESHOLD) {
    return "LOW_STOCK";
  }
  return "IN_STOCK";
}
