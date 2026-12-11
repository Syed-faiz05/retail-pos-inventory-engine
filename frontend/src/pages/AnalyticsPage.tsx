import { useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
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
import {
  EmptyState,
  ErrorState,
  GapNotice,
  LoadingState,
} from "../components/ui/StatePanels";
import type { InventoryRecord, Order, Product, Terminal } from "../types/api";
import { computeDashboardAggregates } from "../utils/analytics";
import { formatCurrency } from "../utils/formatters";

export function AnalyticsPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [totalOrders, setTotalOrders] = useState(0);
  const [products, setProducts] = useState<Product[]>([]);
  const [inventory, setInventory] = useState<InventoryRecord[]>([]);
  const [terminals, setTerminals] = useState<Terminal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const loadAnalytics = useCallback((signal: AbortSignal) => {
    setLoading(true);
    setError(null);
    Promise.all([
      fetchAllOrders(signal),
      fetchAllProducts(signal),
      fetchAllInventory(signal),
      fetchTerminals({ limit: 100, offset: 0 }, signal),
    ])
      .then(([ordersRes, prodsRes, invRes, termRes]) => {
        setOrders(ordersRes.orders);
        setTotalOrders(ordersRes.total);
        setProducts(prodsRes);
        setInventory(invRes);
        setTerminals(termRes.items);
      })
      .catch((err: unknown) => {
        if (signal.aborted) return;
        setError(err instanceof Error ? err.message : "Failed to load analytics data.");
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false);
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadAnalytics(controller.signal);
    return () => controller.abort();
  }, [loadAnalytics, refreshTick]);

  const aggregates = useMemo(
    () => computeDashboardAggregates(orders, totalOrders, products, inventory, terminals),
    [orders, totalOrders, products, inventory, terminals],
  );

  const terminalChartData = useMemo(
    () =>
      aggregates.terminalStats.map((t) => ({
        terminal: t.terminal.terminal_code,
        orders: t.orderCount,
        sales: t.totalSales,
      })),
    [aggregates.terminalStats],
  );

  if (loading) {
    return <LoadingState message="Computing analytics from backend transactions and inventory..." />;
  }

  if (error) {
    return <ErrorState message={error} onRetry={() => setRefreshTick((t) => t + 1)} />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            Retail &amp; Synchronization Analytics
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Visual breakdown derived strictly from persisted PostgreSQL orders and inventory.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRefreshTick((t) => t + 1)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Charts
        </button>
      </div>

      <GapNotice
        title="Unavailable Analytics Metrics"
        description="Category revenue breakdown, profit margins (COGS), and failed-transaction/rejection rates are omitted because those fields/counters are not currently stored by the backend schema."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* 1. Sales Over Time */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Sales Over Time</h3>
          <p className="mb-4 text-xs text-slate-500">Completed order revenue by hour</p>
          {aggregates.salesTrend.length === 0 ? (
            <EmptyState
              title="No sales timeline available"
              description="Process orders through the API Gateway to populate the revenue trend."
            />
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={aggregates.salesTrend}>
                  <defs>
                    <linearGradient id="analyticsSalesGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563eb" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="#2563eb" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="bucket" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip
                    formatter={(val: number) => [formatCurrency(val), "Revenue"]}
                    contentStyle={{ borderRadius: "8px", borderColor: "#e2e8f0", fontSize: "12px" }}
                  />
                  <Area
                    type="monotone"
                    dataKey="sales"
                    stroke="#2563eb"
                    strokeWidth={2}
                    fill="url(#analyticsSalesGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* 2. Orders by Terminal */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Orders by Terminal</h3>
          <p className="mb-4 text-xs text-slate-500">Order throughput across POS registers</p>
          {terminalChartData.length === 0 ? (
            <EmptyState
              title="No terminals registered"
              description="Register POS terminals to compare order distribution."
            />
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={terminalChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="terminal" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip
                    contentStyle={{ borderRadius: "8px", borderColor: "#e2e8f0", fontSize: "12px" }}
                  />
                  <Bar dataKey="orders" name="Orders" fill="#2563eb" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* 3. Top-Selling Products */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Top-Selling Products</h3>
          <p className="mb-4 text-xs text-slate-500">Units sold per SKU</p>
          {aggregates.topProducts.length === 0 ? (
            <EmptyState
              title="No line-item sales yet"
              description="Product unit volume appears after completed checkouts."
            />
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={aggregates.topProducts}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="sku" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip
                    contentStyle={{ borderRadius: "8px", borderColor: "#e2e8f0", fontSize: "12px" }}
                  />
                  <Bar dataKey="unitsSold" name="Units Sold" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* 4. Inventory Distribution */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Inventory Distribution</h3>
          <p className="mb-4 text-xs text-slate-500">
            SKU health breakdown (In stock &gt; 10, Low 1–10, Out 0)
          </p>
          {inventory.length === 0 ? (
            <EmptyState
              title="No inventory records"
              description="Create products to track stock distribution."
            />
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={aggregates.inventoryDistribution}
                    dataKey="count"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={58}
                    outerRadius={92}
                    paddingAngle={3}
                  >
                    {aggregates.inventoryDistribution.map((entry) => (
                      <Cell key={entry.name} fill={entry.fill} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ borderRadius: "8px", borderColor: "#e2e8f0", fontSize: "12px" }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
