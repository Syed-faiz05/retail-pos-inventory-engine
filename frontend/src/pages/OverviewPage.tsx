import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Boxes,
  DollarSign,
  MonitorCheck,
  ReceiptText,
  RefreshCw,
  ShoppingBag,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchAllInventory,
  fetchAllOrders,
  fetchAllProducts,
  fetchTerminals,
} from "../api/posApi";
import { StatCard } from "../components/ui/StatCard";
import {
  EmptyState,
  ErrorState,
  GapNotice,
  LoadingState,
} from "../components/ui/StatePanels";
import { OrderStatusBadge, StockStatusBadge } from "../components/ui/StatusBadge";
import type { InventoryRecord, Order, Product, Terminal } from "../types/api";
import { computeDashboardAggregates } from "../utils/analytics";
import { formatCurrency, formatDateTime, getStockStatus } from "../utils/formatters";

export function OverviewPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [totalOrdersServer, setTotalOrdersServer] = useState(0);
  const [ordersTruncated, setOrdersTruncated] = useState(false);
  const [products, setProducts] = useState<Product[]>([]);
  const [inventory, setInventory] = useState<InventoryRecord[]>([]);
  const [terminals, setTerminals] = useState<Terminal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const loadOverview = useCallback((signal: AbortSignal) => {
    setLoading(true);
    setError(null);

    Promise.all([
      fetchAllOrders(signal),
      fetchAllProducts(signal),
      fetchAllInventory(signal),
      fetchTerminals({ limit: 100, offset: 0 }, signal),
    ])
      .then(([ordersData, productsData, inventoryData, terminalsData]) => {
        setOrders(ordersData.orders);
        setTotalOrdersServer(ordersData.total);
        setOrdersTruncated(ordersData.truncated);
        setProducts(productsData);
        setInventory(inventoryData);
        setTerminals(terminalsData.items);
      })
      .catch((err: unknown) => {
        if (signal.aborted) return;
        setError(err instanceof Error ? err.message : "Failed to load dashboard overview.");
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false);
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadOverview(controller.signal);
    return () => controller.abort();
  }, [loadOverview, refreshTick]);

  const metrics = useMemo(
    () => computeDashboardAggregates(orders, totalOrdersServer, products, inventory, terminals),
    [orders, totalOrdersServer, products, inventory, terminals],
  );

  const recentOrders = useMemo(() => orders.slice(0, 6), [orders]);

  if (loading) {
    return <LoadingState message="Loading retail overview metrics from API Gateway..." />;
  }

  if (error) {
    return <ErrorState message={error} onRetry={() => setRefreshTick((t) => t + 1)} />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            Operations Overview
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Live storewide sales, POS terminal activity, and synchronized inventory balances.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRefreshTick((t) => t + 1)}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Metrics
        </button>
      </div>

      {ordersTruncated ? (
        <GapNotice
          title="Aggregation Cap"
          description="Aggregating the most recent 2,000 orders client-side because a dedicated backend summary endpoint is not yet implemented."
        />
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <StatCard
          title="Total Sales"
          value={formatCurrency(metrics.totalSales)}
          subtitle="Sum of completed order totals"
          icon={DollarSign}
          tone="blue"
        />
        <StatCard
          title="Total Orders"
          value={metrics.totalOrders}
          subtitle="Persisted checkout transactions"
          icon={ReceiptText}
          tone="emerald"
        />
        <StatCard
          title="Average Order Value"
          value={formatCurrency(metrics.averageOrderValue)}
          subtitle="Completed sales / completed orders"
          icon={ShoppingBag}
          tone="blue"
        />
        <StatCard
          title="Total Products"
          value={metrics.totalProducts}
          subtitle="Registered catalog SKUs"
          icon={Boxes}
          tone="default"
        />
        <StatCard
          title="Low-Stock Products"
          value={metrics.lowStockProducts.length}
          subtitle={`${metrics.outOfStockCount} out of stock (threshold ≤ 10)`}
          icon={AlertTriangle}
          tone={metrics.lowStockProducts.length > 0 ? "amber" : "emerald"}
        />
        <StatCard
          title="Active POS Terminals"
          value={`${metrics.activeTerminalsCount} / ${metrics.totalTerminalsCount}`}
          subtitle="Online checkout registers"
          icon={MonitorCheck}
          tone="emerald"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Sales Trend</h3>
              <p className="text-xs text-slate-500">Hourly completed sales volume</p>
            </div>
            <Link
              to="/analytics"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              Detailed Analytics
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {metrics.salesTrend.length === 0 ? (
            <EmptyState
              title="No completed sales yet"
              description="Sales trend points will appear automatically once POS terminals process checkout orders."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={metrics.salesTrend}>
                  <defs>
                    <linearGradient id="overviewSalesGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563eb" stopOpacity={0.22} />
                      <stop offset="95%" stopColor="#2563eb" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="bucket" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip
                    formatter={(val: number) => [formatCurrency(val), "Sales"]}
                    contentStyle={{ borderRadius: "8px", borderColor: "#e2e8f0", fontSize: "12px" }}
                  />
                  <Area
                    type="monotone"
                    dataKey="sales"
                    stroke="#2563eb"
                    strokeWidth={2}
                    fill="url(#overviewSalesGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Top-Selling Products</h3>
              <p className="text-xs text-slate-500">By revenue across completed orders</p>
            </div>
          </div>
          {metrics.topProducts.length === 0 ? (
            <EmptyState
              title="No product sales recorded"
              description="Top-selling items are calculated from persisted order line items."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={metrics.topProducts.slice(0, 5)} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis
                    type="category"
                    dataKey="sku"
                    width={82}
                    tick={{ fontSize: 11, fill: "#334155" }}
                  />
                  <Tooltip
                    formatter={(val: number) => [formatCurrency(val), "Revenue"]}
                    contentStyle={{ borderRadius: "8px", borderColor: "#e2e8f0", fontSize: "12px" }}
                  />
                  <Bar dataKey="revenue" fill="#2563eb" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm lg:col-span-2">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Recent Transactions</h3>
              <p className="text-xs text-slate-500">Latest orders processed by the engine</p>
            </div>
            <Link
              to="/orders"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              View All Orders
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {recentOrders.length === 0 ? (
            <div className="p-5">
              <EmptyState
                title="No transactions yet"
                description="Orders checked out from POS terminals via the API Gateway will appear here."
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Order ID</th>
                    <th className="px-4 py-3">Terminal</th>
                    <th className="px-4 py-3">Items</th>
                    <th className="px-4 py-3">Total</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-5 py-3">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {recentOrders.map((order) => (
                    <tr key={order.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-3 font-mono text-slate-700">
                        {order.id.slice(0, 8)}…
                      </td>
                      <td className="px-4 py-3 font-medium text-slate-900">
                        {order.terminal_code}
                      </td>
                      <td className="px-4 py-3 text-slate-600">{order.items.length}</td>
                      <td className="px-4 py-3 font-semibold text-slate-900 tabular-nums">
                        {formatCurrency(order.total_amount)}
                      </td>
                      <td className="px-4 py-3">
                        <OrderStatusBadge status={order.status} />
                      </td>
                      <td className="px-5 py-3 text-slate-500">
                        {formatDateTime(order.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Inventory Watchlist</h3>
              <p className="text-xs text-slate-500">Low &amp; out-of-stock SKUs</p>
            </div>
            <Link
              to="/inventory"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              Manage
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {metrics.lowStockProducts.length === 0 ? (
            <div className="p-5">
              <EmptyState
                title="All stocked SKUs healthy"
                description="No products are currently at or below the low-stock threshold (10 units)."
              />
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {metrics.lowStockProducts.slice(0, 6).map((item) => (
                <li
                  key={item.id}
                  className="flex items-center justify-between gap-3 px-5 py-3 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-slate-900">{item.product_name}</p>
                    <p className="font-mono text-[11px] text-slate-500">{item.sku}</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2.5">
                    <span className="font-semibold text-slate-900 tabular-nums">
                      {item.stock_quantity}
                    </span>
                    <StockStatusBadge status={getStockStatus(item.stock_quantity)} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
