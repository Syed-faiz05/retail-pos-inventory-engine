import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowUpDown, Eye, Pencil, Plus, RefreshCw, Search, X } from "lucide-react";
import {
  adjustInventory,
  createProduct,
  fetchAllProducts,
  fetchInventoryMovements,
  fetchProducts,
  updateProduct,
} from "../api/posApi";
import { Pagination } from "../components/ui/Pagination";
import {
  EmptyState,
  ErrorState,
  GapNotice,
  LoadingState,
} from "../components/ui/StatePanels";
import { ActiveStatusBadge, StockStatusBadge } from "../components/ui/StatusBadge";
import type { InventoryMovement, Product, StockStatus } from "../types/api";
import { formatCurrency, formatDateTime, getStockStatus } from "../utils/formatters";

const PAGE_SIZE = 10;

export function InventoryPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [stockFilter, setStockFilter] = useState<"ALL" | StockStatus>("ALL");
  const [activeFilter, setActiveFilter] = useState<"ALL" | "ACTIVE" | "INACTIVE">("ALL");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  // Detail & movements drawer
  const [detailProduct, setDetailProduct] = useState<Product | null>(null);
  const [movements, setMovements] = useState<InventoryMovement[]>([]);
  const [movementsTotal, setMovementsTotal] = useState(0);
  const [movementsOffset, setMovementsOffset] = useState(0);
  const [movementsLoading, setMovementsLoading] = useState(false);
  const [movementsError, setMovementsError] = useState<string | null>(null);

  // Create Product modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [createSku, setCreateSku] = useState("");
  const [createName, setCreateName] = useState("");
  const [createPrice, setCreatePrice] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);
  const [createSaving, setCreateSaving] = useState(false);

  // Edit Product modal
  const [editTarget, setEditTarget] = useState<Product | null>(null);
  const [editName, setEditName] = useState("");
  const [editPrice, setEditPrice] = useState("");
  const [editActive, setEditActive] = useState(true);
  const [editError, setEditError] = useState<string | null>(null);
  const [editSaving, setEditSaving] = useState(false);

  // Stock Adjustment modal
  const [adjustTarget, setAdjustTarget] = useState<Product | null>(null);
  const [adjustDelta, setAdjustDelta] = useState("10");
  const [adjustReason, setAdjustReason] = useState("");
  const [adjustError, setAdjustError] = useState<string | null>(null);
  const [adjustSaving, setAdjustSaving] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setOffset(0);
      setDebouncedSearch(searchInput.trim());
    }, 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const loadProducts = useCallback(
    (signal: AbortSignal) => {
      setLoading(true);
      setError(null);

      // When filtering by stock status (client-side derived threshold), fetch full catalog
      // because backend /api/v1/products does not yet accept a stock_status filter.
      if (stockFilter !== "ALL") {
        fetchAllProducts(signal)
          .then((all) => {
            setProducts(all);
            setTotal(all.length);
          })
          .catch((err: unknown) => {
            if (signal.aborted) return;
            setError(err instanceof Error ? err.message : "Failed to load products.");
          })
          .finally(() => {
            if (!signal.aborted) setLoading(false);
          });
        return;
      }

      fetchProducts(
        {
          limit: PAGE_SIZE,
          offset,
          search: debouncedSearch || undefined,
          is_active: activeFilter === "ALL" ? undefined : activeFilter === "ACTIVE",
        },
        signal,
      )
        .then((res) => {
          setProducts(res.items);
          setTotal(res.pagination.total);
        })
        .catch((err: unknown) => {
          if (signal.aborted) return;
          setError(err instanceof Error ? err.message : "Failed to load inventory.");
        })
        .finally(() => {
          if (!signal.aborted) setLoading(false);
        });
    },
    [offset, debouncedSearch, stockFilter, activeFilter],
  );

  useEffect(() => {
    const controller = new AbortController();
    loadProducts(controller.signal);
    return () => controller.abort();
  }, [loadProducts, refreshTick]);

  useEffect(() => {
    if (!detailProduct) return;
    const controller = new AbortController();
    setMovementsLoading(true);
    setMovementsError(null);

    fetchInventoryMovements(
      detailProduct.id,
      { limit: 10, offset: movementsOffset },
      controller.signal,
    )
      .then((res) => {
        setMovements(res.items);
        setMovementsTotal(res.pagination.total);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setMovementsError(
          err instanceof Error ? err.message : "Failed to load inventory movements.",
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setMovementsLoading(false);
      });

    return () => controller.abort();
  }, [detailProduct, movementsOffset, refreshTick]);

  const displayedProducts = useMemo(() => {
    if (stockFilter === "ALL") {
      return { items: products, total };
    }
    const filtered = products.filter((p) => {
      if (getStockStatus(p.stock_quantity) !== stockFilter) return false;
      if (activeFilter === "ACTIVE" && !p.is_active) return false;
      if (activeFilter === "INACTIVE" && p.is_active) return false;
      if (debouncedSearch) {
        const q = debouncedSearch.toLowerCase();
        if (!p.sku.toLowerCase().includes(q) && !p.name.toLowerCase().includes(q)) return false;
      }
      return true;
    });
    return {
      items: filtered.slice(offset, offset + PAGE_SIZE),
      total: filtered.length,
    };
  }, [products, total, stockFilter, activeFilter, debouncedSearch, offset]);

  async function handleCreateProduct(e: React.FormEvent) {
    e.preventDefault();
    setCreateError(null);
    setCreateSaving(true);
    try {
      await createProduct({
        sku: createSku.trim(),
        name: createName.trim(),
        unit_price: createPrice.trim(),
      });
      setCreateSku("");
      setCreateName("");
      setCreatePrice("");
      setShowCreateModal(false);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Failed to create product.");
    } finally {
      setCreateSaving(false);
    }
  }

  async function handleUpdateProduct(e: React.FormEvent) {
    e.preventDefault();
    if (!editTarget) return;
    setEditError(null);
    setEditSaving(true);
    try {
      await updateProduct(editTarget.id, {
        name: editName.trim(),
        unit_price: editPrice.trim(),
        is_active: editActive,
      });
      setEditTarget(null);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setEditError(err instanceof Error ? err.message : "Failed to update product.");
    } finally {
      setEditSaving(false);
    }
  }

  async function handleAdjustStock(e: React.FormEvent) {
    e.preventDefault();
    if (!adjustTarget) return;
    setAdjustError(null);
    const parsedDelta = Number.parseInt(adjustDelta, 10);
    if (Number.isNaN(parsedDelta) || parsedDelta === 0) {
      setAdjustError("Enter a non-zero whole number (positive to add, negative to reduce).");
      return;
    }

    setAdjustSaving(true);
    try {
      await adjustInventory({
        product_id: adjustTarget.id,
        delta_quantity: parsedDelta,
        reason: adjustReason.trim(),
      });
      setAdjustTarget(null);
      setAdjustReason("");
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setAdjustError(err instanceof Error ? err.message : "Stock adjustment failed.");
    } finally {
      setAdjustSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            Inventory &amp; Catalog Management
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Live product catalog, stock status thresholds, atomic adjustments, and audit movements.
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
            onClick={() => setShowCreateModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white shadow-sm hover:bg-blue-700"
          >
            <Plus className="h-3.5 w-3.5" />
            New Product
          </button>
        </div>
      </div>

      <GapNotice
        title="Schema Note"
        description="The backend products table does not currently include a category column, so Category is displayed as Uncategorized rather than fabricated."
      />

      {/* Search & Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200/80 bg-white p-4 shadow-sm">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search by SKU or product name..."
            className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-xs focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <select
          aria-label="Filter by stock status"
          value={stockFilter}
          onChange={(e) => {
            setOffset(0);
            setStockFilter(e.target.value as "ALL" | StockStatus);
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="ALL">All Stock Statuses</option>
          <option value="IN_STOCK">In stock (&gt; 10)</option>
          <option value="LOW_STOCK">Low stock (1–10)</option>
          <option value="OUT_OF_STOCK">Out of stock (0)</option>
        </select>
        <select
          aria-label="Filter by catalog status"
          value={activeFilter}
          onChange={(e) => {
            setOffset(0);
            setActiveFilter(e.target.value as "ALL" | "ACTIVE" | "INACTIVE");
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="ALL">All Catalog States</option>
          <option value="ACTIVE">Active Only</option>
          <option value="INACTIVE">Inactive Only</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading product catalog and inventory..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => setRefreshTick((t) => t + 1)} />
      ) : displayedProducts.items.length === 0 ? (
        <EmptyState
          title="No matching products"
          description="Try clearing search filters or create a new product SKU."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3">Product</th>
                  <th className="px-4 py-3">SKU</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Unit Price</th>
                  <th className="px-4 py-3">Stock</th>
                  <th className="px-4 py-3">Stock Status</th>
                  <th className="px-4 py-3">Catalog</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {displayedProducts.items.map((product) => (
                  <tr key={product.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-medium text-slate-900">{product.name}</td>
                    <td className="px-4 py-3.5 font-mono text-slate-600">{product.sku}</td>
                    <td className="px-4 py-3.5 text-slate-400">Uncategorized</td>
                    <td className="px-4 py-3.5 font-medium text-slate-900 tabular-nums">
                      {formatCurrency(product.unit_price)}
                    </td>
                    <td className="px-4 py-3.5 font-semibold text-slate-900 tabular-nums">
                      {product.stock_quantity}
                    </td>
                    <td className="px-4 py-3.5">
                      <StockStatusBadge status={getStockStatus(product.stock_quantity)} />
                    </td>
                    <td className="px-4 py-3.5">
                      <ActiveStatusBadge active={product.is_active} />
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            setMovementsOffset(0);
                            setDetailProduct(product);
                          }}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Eye className="h-3 w-3" />
                          Details
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setAdjustError(null);
                            setAdjustDelta("10");
                            setAdjustReason("");
                            setAdjustTarget(product);
                          }}
                          className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] font-medium text-blue-700 hover:bg-blue-100"
                        >
                          <ArrowUpDown className="h-3 w-3" />
                          Adjust
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditError(null);
                            setEditTarget(product);
                            setEditName(product.name);
                            setEditPrice(product.unit_price);
                            setEditActive(product.is_active);
                          }}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100"
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            total={displayedProducts.total}
            limit={PAGE_SIZE}
            offset={offset}
            onPageChange={setOffset}
          />
        </div>
      )}

      {/* Product Details & Movement History Drawer */}
      {detailProduct ? (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50 backdrop-blur-xs">
          <div className="flex h-full w-full max-w-2xl flex-col bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-base font-semibold text-slate-900">{detailProduct.name}</h3>
                <p className="font-mono text-xs text-slate-500">{detailProduct.sku}</p>
              </div>
              <button
                type="button"
                onClick={() => setDetailProduct(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-6 overflow-y-auto p-6">
              <div className="grid grid-cols-2 gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-4">
                <div>
                  <p className="text-slate-500">Unit Price</p>
                  <p className="mt-1 font-semibold text-slate-900">
                    {formatCurrency(detailProduct.unit_price)}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Current Stock</p>
                  <p className="mt-1 font-semibold text-slate-900">
                    {detailProduct.stock_quantity}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Status</p>
                  <div className="mt-1">
                    <StockStatusBadge status={getStockStatus(detailProduct.stock_quantity)} />
                  </div>
                </div>
                <div>
                  <p className="text-slate-500">Updated</p>
                  <p className="mt-1 text-slate-700">{formatDateTime(detailProduct.updated_at)}</p>
                </div>
              </div>

              <div>
                <h4 className="mb-3 text-sm font-semibold text-slate-900">
                  Inventory Movement Audit Ledger
                </h4>
                {movementsLoading ? (
                  <LoadingState message="Loading movement ledger..." />
                ) : movementsError ? (
                  <ErrorState message={movementsError} />
                ) : movements.length === 0 ? (
                  <EmptyState
                    title="No inventory movements"
                    description="Adjustments and POS sales will record immutable entries here."
                  />
                ) : (
                  <div className="overflow-hidden rounded-xl border border-slate-200">
                    <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                      <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        <tr>
                          <th className="px-4 py-2.5">Type</th>
                          <th className="px-4 py-2.5">Delta</th>
                          <th className="px-4 py-2.5">Balance After</th>
                          <th className="px-4 py-2.5">Reason</th>
                          <th className="px-4 py-2.5">Date</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {movements.map((mov) => (
                          <tr key={mov.id}>
                            <td className="px-4 py-2.5 font-mono text-[11px] font-medium text-slate-700">
                              {mov.movement_type}
                            </td>
                            <td
                              className={`px-4 py-2.5 font-semibold tabular-nums ${
                                mov.delta_quantity > 0 ? "text-emerald-600" : "text-rose-600"
                              }`}
                            >
                              {mov.delta_quantity > 0
                                ? `+${mov.delta_quantity}`
                                : mov.delta_quantity}
                            </td>
                            <td className="px-4 py-2.5 font-semibold text-slate-900 tabular-nums">
                              {mov.balance_after}
                            </td>
                            <td className="px-4 py-2.5 text-slate-600">{mov.reason ?? "—"}</td>
                            <td className="px-4 py-2.5 text-slate-500">
                              {formatDateTime(mov.created_at)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <Pagination
                      total={movementsTotal}
                      limit={10}
                      offset={movementsOffset}
                      onPageChange={setMovementsOffset}
                    />
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {/* Create Product Modal */}
      {showCreateModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900">Create Product</h3>
              <button
                type="button"
                onClick={() => setShowCreateModal(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Products initialize at 0 stock; add opening inventory via Stock Adjustments.
            </p>
            <form onSubmit={(e) => void handleCreateProduct(e)} className="mt-4 space-y-4">
              {createError ? <ErrorState message={createError} /> : null}
              <div>
                <label className="block text-xs font-medium text-slate-700">SKU</label>
                <input
                  required
                  value={createSku}
                  onChange={(e) => setCreateSku(e.target.value)}
                  placeholder="MILK-1L"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Product Name</label>
                <input
                  required
                  value={createName}
                  onChange={(e) => setCreateName(e.target.value)}
                  placeholder="Whole Milk 1L"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Unit Price ($)</label>
                <input
                  required
                  value={createPrice}
                  onChange={(e) => setCreatePrice(e.target.value)}
                  placeholder="3.50"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createSaving}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {createSaving ? "Creating..." : "Create Product"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {/* Edit Product Modal */}
      {editTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900">
                Edit Product ({editTarget.sku})
              </h3>
              <button
                type="button"
                onClick={() => setEditTarget(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={(e) => void handleUpdateProduct(e)} className="mt-4 space-y-4">
              {editError ? <ErrorState message={editError} /> : null}
              <div>
                <label className="block text-xs font-medium text-slate-700">Name</label>
                <input
                  required
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Unit Price ($)</label>
                <input
                  required
                  value={editPrice}
                  onChange={(e) => setEditPrice(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={editActive}
                  onChange={(e) => setEditActive(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600"
                />
                Product active for sale
              </label>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditTarget(null)}
                  className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={editSaving}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {editSaving ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {/* Adjust Stock Modal */}
      {adjustTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900">
                Adjust Stock — {adjustTarget.sku}
              </h3>
              <button
                type="button"
                onClick={() => setAdjustTarget(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Current balance: <strong className="text-slate-900">{adjustTarget.stock_quantity}</strong>{" "}
              units. Negative stock is rejected by PostgreSQL.
            </p>
            <form onSubmit={(e) => void handleAdjustStock(e)} className="mt-4 space-y-4">
              {adjustError ? <ErrorState message={adjustError} /> : null}
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Quantity Delta (+ add, - deduct)
                </label>
                <input
                  type="number"
                  required
                  value={adjustDelta}
                  onChange={(e) => setAdjustDelta(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Audit Reason</label>
                <input
                  required
                  minLength={3}
                  value={adjustReason}
                  onChange={(e) => setAdjustReason(e.target.value)}
                  placeholder="Supplier delivery / damaged stock write-off"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setAdjustTarget(null)}
                  className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={adjustSaving}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {adjustSaving ? "Applying..." : "Apply Adjustment"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
