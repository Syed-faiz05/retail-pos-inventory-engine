import type { InventoryRecord, Order, Product, Terminal } from "../types/api";
import { formatTimeBucket, getStockStatus } from "./formatters";

export interface SalesPoint {
  bucket: string;
  sales: number;
  orders: number;
}

export interface TopProductPoint {
  sku: string;
  name: string;
  unitsSold: number;
  revenue: number;
}

export interface TerminalStats {
  terminal: Terminal;
  orderCount: number;
  completedCount: number;
  cancelledCount: number;
  totalSales: number;
  latestOrder: Order | null;
}

export interface InventoryDistributionPoint {
  name: string;
  count: number;
  fill: string;
}

export interface DashboardAggregates {
  totalSales: number;
  totalOrders: number;
  averageOrderValue: number;
  totalProducts: number;
  lowStockProducts: InventoryRecord[];
  outOfStockCount: number;
  activeTerminalsCount: number;
  totalTerminalsCount: number;
  salesTrend: SalesPoint[];
  topProducts: TopProductPoint[];
  inventoryDistribution: InventoryDistributionPoint[];
  terminalStats: TerminalStats[];
}

export function computeDashboardAggregates(
  orders: Order[],
  totalOrdersFromServer: number,
  products: Product[],
  inventory: InventoryRecord[],
  terminals: Terminal[],
): DashboardAggregates {
  const completedOrders = orders.filter((o) => o.status === "COMPLETED");
  const totalSales = completedOrders.reduce((acc, o) => acc + Number(o.total_amount), 0);
  const orderCountForAvg = completedOrders.length;
  const averageOrderValue = orderCountForAvg > 0 ? totalSales / orderCountForAvg : 0;

  let inStockCount = 0;
  let lowStockCount = 0;
  let outOfStockCount = 0;
  const lowStockProducts: InventoryRecord[] = [];

  for (const record of inventory) {
    const status = getStockStatus(record.stock_quantity);
    if (status === "OUT_OF_STOCK") {
      outOfStockCount += 1;
      lowStockProducts.push(record);
    } else if (status === "LOW_STOCK") {
      lowStockCount += 1;
      lowStockProducts.push(record);
    } else {
      inStockCount += 1;
    }
  }

  lowStockProducts.sort((a, b) => a.stock_quantity - b.stock_quantity);

  // Group sales over time (chronological hourly buckets)
  const bucketMap = new Map<string, { sales: number; orders: number; sortTs: number }>();
  for (const order of completedOrders) {
    const dt = new Date(order.created_at);
    const hourKey = new Date(
      dt.getFullYear(),
      dt.getMonth(),
      dt.getDate(),
      dt.getHours(),
    ).toISOString();
    const existing = bucketMap.get(hourKey) ?? {
      sales: 0,
      orders: 0,
      sortTs: new Date(hourKey).getTime(),
    };
    existing.sales += Number(order.total_amount);
    existing.orders += 1;
    bucketMap.set(hourKey, existing);
  }
  const salesTrend: SalesPoint[] = Array.from(bucketMap.entries())
    .sort((a, b) => a[1].sortTs - b[1].sortTs)
    .map(([iso, val]) => ({
      bucket: formatTimeBucket(iso),
      sales: Number(val.sales.toFixed(2)),
      orders: val.orders,
    }));

  // Aggregate top-selling products from completed order line items
  const productSalesMap = new Map<string, TopProductPoint>();
  for (const order of completedOrders) {
    for (const item of order.items) {
      const existing = productSalesMap.get(item.product_id) ?? {
        sku: item.sku,
        name: item.product_name,
        unitsSold: 0,
        revenue: 0,
      };
      existing.unitsSold += item.quantity;
      existing.revenue += Number(item.line_total);
      productSalesMap.set(item.product_id, existing);
    }
  }
  const topProducts = Array.from(productSalesMap.values())
    .sort((a, b) => b.revenue - a.revenue || b.unitsSold - a.unitsSold)
    .slice(0, 8)
    .map((entry) => ({
      ...entry,
      revenue: Number(entry.revenue.toFixed(2)),
    }));

  // Per-terminal breakdown
  const ordersByTerminal = new Map<string, Order[]>();
  for (const order of orders) {
    const list = ordersByTerminal.get(order.terminal_id) ?? [];
    list.push(order);
    ordersByTerminal.set(order.terminal_id, list);
  }

  const terminalStats: TerminalStats[] = terminals.map((terminal) => {
    const tOrders = (ordersByTerminal.get(terminal.id) ?? []).sort(
      (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    );
    const completed = tOrders.filter((o) => o.status === "COMPLETED");
    const cancelled = tOrders.filter((o) => o.status === "CANCELLED");
    const terminalSales = completed.reduce((acc, o) => acc + Number(o.total_amount), 0);

    return {
      terminal,
      orderCount: tOrders.length,
      completedCount: completed.length,
      cancelledCount: cancelled.length,
      totalSales: Number(terminalSales.toFixed(2)),
      latestOrder: tOrders[0] ?? null,
    };
  });

  const inventoryDistribution: InventoryDistributionPoint[] = [
    { name: "In stock", count: inStockCount, fill: "#2563eb" },
    { name: "Low stock", count: lowStockCount, fill: "#f59e0b" },
    { name: "Out of stock", count: outOfStockCount, fill: "#ef4444" },
  ];

  return {
    totalSales: Number(totalSales.toFixed(2)),
    totalOrders: totalOrdersFromServer,
    averageOrderValue: Number(averageOrderValue.toFixed(2)),
    totalProducts: products.length,
    lowStockProducts,
    outOfStockCount,
    activeTerminalsCount: terminals.filter((t) => t.is_active).length,
    totalTerminalsCount: terminals.length,
    salesTrend,
    topProducts,
    inventoryDistribution,
    terminalStats,
  };
}
