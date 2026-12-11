import { useCallback, useEffect, useMemo, useState } from "react";
import { Eye, RefreshCw, Search, X } from "lucide-react";
import { fetchOrderById, fetchOrders, fetchTerminals } from "../api/posApi";
import { ApiClientError } from "../api/client";
import { Pagination } from "../components/ui/Pagination";
import {
  EmptyState,
  ErrorState,
  GapNotice,
  LoadingState,
} from "../components/ui/StatePanels";
import { OrderStatusBadge } from "../components/ui/StatusBadge";
import type { Order, Terminal } from "../types/api";
import { formatCurrency, formatDateTime } from "../utils/formatters";

const PAGE_SIZE = 12;
const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [terminals, setTerminals] = useState<Terminal[]>([]);

  const [orderSearch, setOrderSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [terminalFilter, setTerminalFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [selectedOrder, setSelectedOrder] = useState<Order | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    const timer = setTimeout(() => {
      setOffset(0);
      setDebouncedSearch(orderSearch.trim());
    }, 250);
    return () => clearTimeout(timer);
  }, [orderSearch]);

  useEffect(() => {
    const controller = new AbortController();
    fetchTerminals({ limit: 100, offset: 0 }, controller.signal)
      .then((res) => setTerminals(res.items))
      .catch(() => {
        // Terminal list filter degrades gracefully if unavailable
      });
    return () => controller.abort();
  }, []);

  const loadOrders = useCallback(
    (signal: AbortSignal) => {
      setLoading(true);
      setError(null);

      // Exact UUID search hits GET /api/v1/orders/:orderId directly.
      if (debouncedSearch && UUID_REGEX.test(debouncedSearch)) {
        fetchOrderById(debouncedSearch, signal)
          .then((order) => {
            setOrders([order]);
            setTotal(1);
          })
          .catch((err: unknown) => {
            if (signal.aborted) return;
            if (err instanceof ApiClientError && err.status === 404) {
              setOrders([]);
              setTotal(0);
              return;
            }
            setError(err instanceof Error ? err.message : "Failed to look up order.");
          })
          .finally(() => {
            if (!signal.aborted) setLoading(false);
          });
        return;
      }

      fetchOrders(
        {
          limit: PAGE_SIZE,
          offset,
          terminal_id: terminalFilter || undefined,
          status: statusFilter || undefined,
        },
        signal,
      )
        .then((res) => {
          setOrders(res.items);
          setTotal(res.pagination.total);
        })
        .catch((err: unknown) => {
          if (signal.aborted) return;
          setError(err instanceof Error ? err.message : "Failed to load orders.");
        })
        .finally(() => {
          if (!signal.aborted) setLoading(false);
        });
    },
    [offset, terminalFilter, statusFilter, debouncedSearch],
  );

  useEffect(() => {
    const controller = new AbortController();
    loadOrders(controller.signal);
    return () => controller.abort();
  }, [loadOrders, refreshTick]);

  const filteredOrders = useMemo(() => {
    return orders.filter((order) => {
      if (debouncedSearch && !UUID_REGEX.test(debouncedSearch)) {
        if (!order.id.toLowerCase().includes(debouncedSearch.toLowerCase())) {
          return false;
        }
      }
      if (dateFrom) {
        const orderDay = new Date(order.created_at).toISOString().slice(0, 10);
        if (orderDay < dateFrom) return false;
      }
      if (dateTo) {
        const orderDay = new Date(order.created_at).toISOString().slice(0, 10);
        if (orderDay > dateTo) return false;
      }
      return true;
    });
  }, [orders, debouncedSearch, dateFrom, dateTo]);

  async function handleInspectOrder(orderId: string) {
    setDetailLoading(true);
    try {
      const fresh = await fetchOrderById(orderId);
      setSelectedOrder(fresh);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load order details.");
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">Order Management</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Audit completed POS checkouts, idempotency keys, and line-item price snapshots.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRefreshTick((t) => t + 1)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      <GapNotice
        title="Date Filter Scope"
        description="Terminal and status filters query PostgreSQL directly via GET /api/v1/orders. Date range filtering applies client-side to loaded orders because backend date-range query parameters are not yet implemented."
      />

      {/* Filter Bar */}
      <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200/80 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={orderSearch}
            onChange={(e) => setOrderSearch(e.target.value)}
            placeholder="Search by full or partial Order ID..."
            className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-xs focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>

        <select
          aria-label="Filter by POS terminal"
          value={terminalFilter}
          onChange={(e) => {
            setOffset(0);
            setTerminalFilter(e.target.value);
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
        >
          <option value="">All Terminals</option>
          {terminals.map((t) => (
            <option key={t.id} value={t.id}>
              {t.terminal_code} — {t.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by order status"
          value={statusFilter}
          onChange={(e) => {
            setOffset(0);
            setStatusFilter(e.target.value);
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
        >
          <option value="">All Statuses</option>
          <option value="COMPLETED">Completed</option>
          <option value="CANCELLED">Cancelled</option>
        </select>

        <div className="flex items-center gap-1.5">
          <input
            type="date"
            aria-label="Filter from date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs text-slate-700"
          />
          <input
            type="date"
            aria-label="Filter to date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs text-slate-700"
          />
        </div>
      </div>

      {loading ? (
        <LoadingState message="Loading orders from PostgreSQL via API Gateway..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => setRefreshTick((t) => t + 1)} />
      ) : filteredOrders.length === 0 ? (
        <EmptyState
          title="No orders found"
          description="No orders match the current filters or search criteria."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Order ID</th>
                  <th className="px-4 py-3">Terminal</th>
                  <th className="px-4 py-3">Order Date</th>
                  <th className="px-4 py-3">Items</th>
                  <th className="px-4 py-3">Total Amount</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredOrders.map((order) => (
                  <tr key={order.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-mono text-slate-700">{order.id}</td>
                    <td className="px-4 py-3.5">
                      <span className="font-medium text-slate-900">{order.terminal_code}</span>
                    </td>
                    <td className="px-4 py-3.5 text-slate-500">
                      {formatDateTime(order.created_at)}
                    </td>
                    <td className="px-4 py-3.5 text-slate-700">
                      {order.items.reduce((sum, item) => sum + item.quantity, 0)} units (
                      {order.items.length} SKUs)
                    </td>
                    <td className="px-4 py-3.5 font-semibold text-slate-900 tabular-nums">
                      {formatCurrency(order.total_amount)}
                    </td>
                    <td className="px-4 py-3.5">
                      <OrderStatusBadge status={order.status} />
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <button
                        type="button"
                        disabled={detailLoading}
                        onClick={() => void handleInspectOrder(order.id)}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Eye className="h-3 w-3" />
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            total={total}
            limit={PAGE_SIZE}
            offset={offset}
            onPageChange={setOffset}
          />
        </div>
      )}

      {/* Order Detail Drawer */}
      {selectedOrder ? (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50 backdrop-blur-xs">
          <div className="flex h-full w-full max-w-xl flex-col bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-base font-semibold text-slate-900">Order Receipt Details</h3>
                <p className="font-mono text-xs text-slate-500">{selectedOrder.id}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedOrder(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-6 overflow-y-auto p-6">
              <dl className="grid grid-cols-2 gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
                <div>
                  <dt className="text-slate-500">Terminal</dt>
                  <dd className="mt-1 font-semibold text-slate-900">
                    {selectedOrder.terminal_code}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Status</dt>
                  <dd className="mt-1">
                    <OrderStatusBadge status={selectedOrder.status} />
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Created At</dt>
                  <dd className="mt-1 text-slate-700">
                    {formatDateTime(selectedOrder.created_at)}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Idempotency Key</dt>
                  <dd className="mt-1 truncate font-mono text-slate-700">
                    {selectedOrder.idempotency_key}
                  </dd>
                </div>
              </dl>

              <div>
                <h4 className="mb-3 text-sm font-semibold text-slate-900">Line Items</h4>
                <div className="overflow-hidden rounded-xl border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">SKU / Item</th>
                        <th className="px-4 py-2.5">Qty</th>
                        <th className="px-4 py-2.5">Unit Price</th>
                        <th className="px-4 py-2.5 text-right">Line Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {selectedOrder.items.map((item) => (
                        <tr key={item.id}>
                          <td className="px-4 py-2.5">
                            <p className="font-medium text-slate-900">{item.product_name}</p>
                            <p className="font-mono text-[11px] text-slate-500">{item.sku}</p>
                          </td>
                          <td className="px-4 py-2.5 font-medium text-slate-700 tabular-nums">
                            {item.quantity}
                          </td>
                          <td className="px-4 py-2.5 text-slate-600 tabular-nums">
                            {formatCurrency(item.unit_price)}
                          </td>
                          <td className="px-4 py-2.5 text-right font-semibold text-slate-900 tabular-nums">
                            {formatCurrency(item.line_total)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-5 py-4 text-sm">
                <span className="font-medium text-slate-600">Authoritative Total</span>
                <span className="text-lg font-bold text-slate-900 tabular-nums">
                  {formatCurrency(selectedOrder.total_amount)}
                </span>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
