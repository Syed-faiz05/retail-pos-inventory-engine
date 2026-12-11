import { useCallback, useEffect, useMemo, useState } from "react";
import { History, MonitorCheck, Plus, RefreshCw, X } from "lucide-react";
import { createTerminal, fetchAllOrders, fetchOrders, fetchTerminals } from "../api/posApi";
import { Pagination } from "../components/ui/Pagination";
import {
  EmptyState,
  ErrorState,
  GapNotice,
  LoadingState,
} from "../components/ui/StatePanels";
import { ActiveStatusBadge, OrderStatusBadge } from "../components/ui/StatusBadge";
import type { Order, Terminal } from "../types/api";
import { computeDashboardAggregates } from "../utils/analytics";
import { formatCurrency, formatDateTime } from "../utils/formatters";

export function TerminalsPage() {
  const [terminals, setTerminals] = useState<Terminal[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [totalOrders, setTotalOrders] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  // Terminal transaction history drawer state
  const [selectedTerminal, setSelectedTerminal] = useState<Terminal | null>(null);
  const [historyOrders, setHistoryOrders] = useState<Order[]>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  // Register terminal modal state
  const [showRegisterModal, setShowRegisterModal] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [registerError, setRegisterError] = useState<string | null>(null);
  const [registerSubmitting, setRegisterSubmitting] = useState(false);

  const loadData = useCallback((signal: AbortSignal) => {
    setLoading(true);
    setError(null);
    Promise.all([fetchTerminals({ limit: 100, offset: 0 }, signal), fetchAllOrders(signal)])
      .then(([termRes, ordersRes]) => {
        setTerminals(termRes.items);
        setOrders(ordersRes.orders);
        setTotalOrders(ordersRes.total);
      })
      .catch((err: unknown) => {
        if (signal.aborted) return;
        setError(err instanceof Error ? err.message : "Failed to load terminal metrics.");
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false);
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadData(controller.signal);
    return () => controller.abort();
  }, [loadData, refreshTick]);

  useEffect(() => {
    if (!selectedTerminal) return;
    const controller = new AbortController();
    setHistoryLoading(true);
    setHistoryError(null);

    fetchOrders(
      { terminal_id: selectedTerminal.id, limit: 10, offset: historyOffset },
      controller.signal,
    )
      .then((res) => {
        setHistoryOrders(res.items);
        setHistoryTotal(res.pagination.total);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setHistoryError(err instanceof Error ? err.message : "Failed to load terminal orders.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setHistoryLoading(false);
      });

    return () => controller.abort();
  }, [selectedTerminal, historyOffset]);

  const terminalStats = useMemo(
    () =>
      computeDashboardAggregates(orders, totalOrders, [], [], terminals).terminalStats,
    [orders, totalOrders, terminals],
  );

  async function handleRegisterTerminal(event: React.FormEvent) {
    event.preventDefault();
    setRegisterError(null);
    setRegisterSubmitting(true);
    try {
      await createTerminal({ terminal_code: newCode.trim(), name: newName.trim(), is_active: true });
      setNewCode("");
      setNewName("");
      setShowRegisterModal(false);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setRegisterError(err instanceof Error ? err.message : "Failed to register terminal.");
    } finally {
      setRegisterSubmitting(false);
    }
  }

  if (loading) {
    return <LoadingState message="Loading POS terminal status and transaction telemetry..." />;
  }

  if (error) {
    return <ErrorState message={error} onRetry={() => setRefreshTick((t) => t + 1)} />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            POS Terminal Monitoring
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Register health, sales volume, and transaction history per checkout terminal.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setRefreshTick((t) => t + 1)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => setShowRegisterModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white shadow-sm hover:bg-blue-700"
          >
            <Plus className="h-3.5 w-3.5" />
            Register Terminal
          </button>
        </div>
      </div>

      <GapNotice
        title="Backend Telemetry Scope"
        description="Persisted order status counts (Completed vs. Cancelled) are shown directly from PostgreSQL. Rejected checkout attempts (e.g., 409 insufficient stock) roll back atomically without creating order rows, so rejection counts are not exposed by current backend endpoints."
      />

      {terminalStats.length === 0 ? (
        <EmptyState
          title="No POS terminals registered"
          description="Register terminals such as POS-001 through POS-005 to begin monitoring checkout activity."
          action={
            <button
              type="button"
              onClick={() => setShowRegisterModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
            >
              <Plus className="h-3.5 w-3.5" />
              Register First Terminal
            </button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {terminalStats.map((stat) => (
            <div
              key={stat.terminal.id}
              className="flex flex-col justify-between rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm"
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="rounded-lg bg-blue-50 p-2.5 text-blue-600">
                      <MonitorCheck className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="font-mono text-sm font-semibold text-slate-900">
                        {stat.terminal.terminal_code}
                      </h3>
                      <p className="text-xs text-slate-500">{stat.terminal.name}</p>
                    </div>
                  </div>
                  <ActiveStatusBadge active={stat.terminal.is_active} />
                </div>

                <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-slate-100 pt-4 text-xs">
                  <div>
                    <dt className="text-slate-500">Total Sales</dt>
                    <dd className="mt-0.5 text-base font-semibold text-slate-900 tabular-nums">
                      {formatCurrency(stat.totalSales)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Total Orders</dt>
                    <dd className="mt-0.5 text-base font-semibold text-slate-900 tabular-nums">
                      {stat.orderCount}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Completed / Cancelled</dt>
                    <dd className="mt-0.5 font-medium text-slate-800 tabular-nums">
                      {stat.completedCount} / {stat.cancelledCount}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Rejection Count</dt>
                    <dd className="mt-0.5 text-slate-400">N/A (not stored)</dd>
                  </div>
                </dl>

                <div className="mt-4 rounded-lg bg-slate-50 p-3 text-xs">
                  <p className="font-medium text-slate-600">Latest Transaction</p>
                  {stat.latestOrder ? (
                    <div className="mt-1 flex items-center justify-between gap-2">
                      <span className="font-mono text-slate-700">
                        {stat.latestOrder.id.slice(0, 8)}… ·{" "}
                        {formatCurrency(stat.latestOrder.total_amount)}
                      </span>
                      <span className="text-[11px] text-slate-500">
                        {formatDateTime(stat.latestOrder.created_at)}
                      </span>
                    </div>
                  ) : (
                    <p className="mt-1 text-slate-400">No transactions processed yet</p>
                  )}
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  setHistoryOffset(0);
                  setSelectedTerminal(stat.terminal);
                }}
                className="mt-4 inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <History className="h-3.5 w-3.5" />
                Inspect Transaction History
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Terminal History Drawer */}
      {selectedTerminal ? (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50 backdrop-blur-xs">
          <div className="flex h-full w-full max-w-2xl flex-col bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  {selectedTerminal.terminal_code} — Transaction History
                </h3>
                <p className="text-xs text-slate-500">{selectedTerminal.name}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedTerminal(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6">
              {historyLoading ? (
                <LoadingState message="Loading terminal order history..." />
              ) : historyError ? (
                <ErrorState message={historyError} />
              ) : historyOrders.length === 0 ? (
                <EmptyState
                  title="No orders on this terminal"
                  description="Completed orders submitted by this terminal will appear here."
                />
              ) : (
                <div className="overflow-hidden rounded-xl border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-4 py-3">Order ID</th>
                        <th className="px-4 py-3">Items</th>
                        <th className="px-4 py-3">Total</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {historyOrders.map((order) => (
                        <tr key={order.id} className="hover:bg-slate-50">
                          <td className="px-4 py-3 font-mono text-slate-700">
                            {order.id.slice(0, 8)}…
                          </td>
                          <td className="px-4 py-3 text-slate-600">{order.items.length}</td>
                          <td className="px-4 py-3 font-semibold text-slate-900 tabular-nums">
                            {formatCurrency(order.total_amount)}
                          </td>
                          <td className="px-4 py-3">
                            <OrderStatusBadge status={order.status} />
                          </td>
                          <td className="px-4 py-3 text-slate-500">
                            {formatDateTime(order.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <Pagination
                    total={historyTotal}
                    limit={10}
                    offset={historyOffset}
                    onPageChange={setHistoryOffset}
                  />
                </div>
              )}
            </div>
          </div>
        </div>
      ) : null}

      {/* Register Terminal Modal */}
      {showRegisterModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900">Register POS Terminal</h3>
              <button
                type="button"
                onClick={() => setShowRegisterModal(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={(e) => void handleRegisterTerminal(e)} className="mt-4 space-y-4">
              {registerError ? <ErrorState message={registerError} /> : null}
              <div>
                <label className="block text-xs font-medium text-slate-700">Terminal Code</label>
                <input
                  required
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  placeholder="POS-001"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Display Name</label>
                <input
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="Front Checkout Register 1"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowRegisterModal(false)}
                  className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={registerSubmitting}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {registerSubmitting ? "Registering..." : "Create Terminal"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
