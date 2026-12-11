import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  BarChart3,
  Boxes,
  LayoutDashboard,
  Menu,
  MonitorCheck,
  ReceiptText,
  ShieldAlert,
  Store,
  X,
} from "lucide-react";
import { API_GATEWAY_URL } from "../../api/client";
import { fetchGatewayHealth } from "../../api/posApi";
import type { DependencyHealthResponse } from "../../types/api";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/terminals", label: "POS Terminals", icon: MonitorCheck, end: false },
  { to: "/inventory", label: "Inventory", icon: Boxes, end: false },
  { to: "/orders", label: "Orders", icon: ReceiptText, end: false },
  { to: "/analytics", label: "Analytics", icon: BarChart3, end: false },
];

export function DashboardLayout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [health, setHealth] = useState<DependencyHealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetchGatewayHealth(controller.signal)
      .then((res) => {
        setHealth(res);
        setHealthError(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setHealthError(true);
        }
      });
    return () => controller.abort();
  }, []);

  const engineUp = health?.status === "ok" && !healthError;

  const sidebarContent = (
    <div className="flex h-full flex-col bg-slate-950 text-slate-200">
      <div className="flex h-16 items-center gap-3 border-b border-slate-800/80 px-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
          <Store className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm font-semibold tracking-tight text-white">RetailSync POS</p>
          <p className="text-[11px] text-slate-400">Operations Console</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-4">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setMobileMenuOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-blue-600/15 text-blue-400 ring-1 ring-inset ring-blue-500/30"
                  : "text-slate-400 hover:bg-slate-900 hover:text-slate-100"
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="space-y-3 border-t border-slate-800/80 p-4">
        <div className="rounded-lg bg-slate-900/90 p-3 ring-1 ring-slate-800">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Gateway Status</span>
            <span
              className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                engineUp ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${engineUp ? "bg-emerald-400" : "bg-rose-400"}`}
              />
              {engineUp ? "Connected" : "Degraded"}
            </span>
          </div>
          <p className="mt-1 truncate font-mono text-[11px] text-slate-500">
            {API_GATEWAY_URL || "Same-origin proxy"}
          </p>
        </div>

        <div className="flex items-start gap-2 text-[11px] leading-relaxed text-slate-500">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
          <span>Auth not enabled in backend API; running in manager preview mode.</span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 lg:block">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile drawer */}
      {mobileMenuOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative z-10 w-64 max-w-[80vw]">
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setMobileMenuOpen(false)}
              className="absolute right-3 top-4 rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
            {sidebarContent}
          </div>
        </div>
      ) : null}

      {/* Main workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-sm font-semibold text-slate-900">
                Retail POS &amp; Inventory Synchronization Engine
              </h1>
              <p className="hidden text-xs text-slate-500 sm:block">
                Real-time telemetry from Express Gateway → FastAPI Engine → PostgreSQL 16
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset sm:inline-flex ${
                engineUp
                  ? "bg-emerald-50 text-emerald-700 ring-emerald-600/20"
                  : "bg-amber-50 text-amber-700 ring-amber-600/20"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  engineUp ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              {engineUp ? "Engine Healthy" : "Checking Engine"}
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
