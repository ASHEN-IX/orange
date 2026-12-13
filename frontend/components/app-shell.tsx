"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bot,
  ChevronDown,
  CircleHelp,
  LayoutDashboard,
  Map,
  Menu,
  Moon,
  Network,
  Sparkles,
  Sun,
  UsersRound,
  WandSparkles,
  X,
} from "lucide-react";
import { useState } from "react";
import { useDashboard } from "@/lib/dashboard-context";
import { cn } from "@/lib/utils";
import { Select } from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { CopilotPanel } from "@/components/copilot-panel";
import { useApiResource } from "@/components/use-api-resource";

const navigation = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/map", label: "Geo Intelligence", icon: Map },
  { href: "/customers", label: "Customers", icon: UsersRound },
  { href: "/churn", label: "Churn Intelligence", icon: Activity },
  { href: "/network", label: "Network & Experience", icon: Network },
  { href: "/actions", label: "Action Center", icon: WandSparkles },
];

const governorates = [
  "Ariana", "Beja", "Ben Arous", "Bizerte", "Gabes", "Gafsa", "Jendouba", "Kairouan",
  "Kasserine", "Kebili", "Kef", "Mahdia", "Manouba", "Medenine", "Monastir", "Nabeul",
  "Sfax", "Sidi Bouzid", "Siliana", "Sousse", "Tataouine", "Tozeur", "Tunis", "Zaghouan",
];

function ApiStatus() {
  const { isSynthetic } = useDashboard();
  const health = useApiResource("/api/v1/health", false);
  const healthPayload = typeof health.data === "object" && health.data !== null
    ? health.data as Record<string, unknown>
    : undefined;
  const healthMeta = typeof healthPayload?.metadata === "object" && healthPayload.metadata !== null
    ? healthPayload.metadata as Record<string, unknown>
    : undefined;
  const responseMode = healthPayload?.data_mode ?? healthMeta?.data_mode;
  const responseIsSynthetic = healthPayload?.synthetic === true ||
    healthMeta?.synthetic === true || responseMode === "synthetic";
  const syntheticMode = isSynthetic || responseIsSynthetic;
  const status = health.isError
    ? { label: "API unavailable", color: "bg-rose-500" }
    : health.isSuccess
      ? { label: "API connected", color: "bg-emerald-500" }
      : { label: "Checking API", color: "bg-amber-400" };

  return (
    <div className="flex items-center gap-2" aria-live="polite">
      <span className={cn("size-2 rounded-full", status.color)} aria-hidden="true" />
      <span className="hidden text-xs text-muted md:inline">{status.label}</span>
      <span className="hidden rounded-full border border-orange-200 bg-orange-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-orange-700 dark:border-orange-900 dark:bg-orange-950 dark:text-orange-200 sm:inline">
        {syntheticMode ? "Synthetic" : "Live data"}
      </span>
    </div>
  );
}

function pageName(pathname: string) {
  if (pathname.startsWith("/customers/")) return "Customer profile";
  return navigation.find((item) => item.href === pathname)?.label ?? "Overview";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { filters, setFilter, theme, toggleTheme, setCopilotOpen } = useDashboard();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] flex-col bg-[var(--sidebar)] text-white lg:flex">
        <div className="flex h-[76px] items-center gap-3 border-b border-white/10 px-6">
          <div className="flex size-9 items-center justify-center rounded-xl bg-orange-500 shadow-lg shadow-orange-950/20">
            <Activity size={20} strokeWidth={2.7} />
          </div>
          <div>
            <div className="text-[15px] font-bold tracking-tight">CX PULSE</div>
            <div className="mt-0.5 text-[10px] font-medium uppercase tracking-[0.16em] text-slate-400">Customer intelligence</div>
          </div>
        </div>

        <div className="px-4 pt-7">
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.15em] text-slate-500">Workspace</p>
          <nav aria-label="Primary navigation" className="space-y-1">
            {navigation.map(({ href, label, icon: Icon }) => {
              const active = pathname === href || (href === "/customers" && pathname.startsWith("/customers/"));
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] transition-colors",
                    active
                      ? "bg-white/10 font-semibold text-white before:absolute before:left-0 before:h-8 before:w-[3px] before:rounded-r before:bg-orange-500"
                      : "text-slate-300 hover:bg-white/5 hover:text-white",
                  )}
                >
                  <Icon size={17} strokeWidth={1.8} />
                  <span>{label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="mt-auto p-4">
          <div className="rounded-xl border border-white/10 bg-white/[0.04] p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-white">
              <Sparkles size={14} className="text-orange-400" /> Need a hand?
            </div>
            <p className="mt-2 text-[11px] leading-5 text-slate-400">Ask Copilot to explore customer experience signals.</p>
            <button
              onClick={() => setCopilotOpen(true)}
              className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg bg-white/10 py-2 text-xs font-semibold text-white transition hover:bg-white/15"
            >
              Open Copilot <ChevronDown size={13} className="-rotate-90" />
            </button>
          </div>
          <div className="mt-4 flex items-center gap-3 px-2 py-2">
            <div className="flex size-8 items-center justify-center rounded-full bg-slate-600 text-[11px] font-semibold">CX</div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium text-white">CX Workspace</p>
              <p className="text-[10px] text-slate-400">Analytics team</p>
            </div>
            <CircleHelp size={15} className="text-slate-400" aria-label="Help" />
          </div>
        </div>
      </aside>

      <div className="lg:pl-[248px]">
        <header className="sticky top-0 z-20 border-b bg-[var(--surface)]/95 backdrop-blur">
          <div className="flex min-h-[76px] items-center justify-between gap-4 px-4 sm:px-7">
            <div className="flex min-w-0 items-center gap-3">
              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden"
                aria-label={mobileMenuOpen ? "Close navigation" : "Open navigation"}
                onClick={() => setMobileMenuOpen((open) => !open)}
              >
                {mobileMenuOpen ? <X size={18} /> : <Menu size={18} />}
              </Button>
              <Link href="/" className="flex items-center gap-2 lg:hidden">
                <span className="flex size-8 items-center justify-center rounded-lg bg-orange-500 text-white"><Activity size={17} /></span>
                <span className="text-sm font-bold tracking-tight">CX PULSE</span>
              </Link>
              <div className="hidden min-w-0 sm:block">
                <div className="truncate text-xs text-muted">Customer experience <span className="px-1.5">/</span> <span className="text-foreground">{pageName(pathname)}</span></div>
                <p className="mt-1 text-[11px] text-muted">Insights for better customer experiences</p>
              </div>
            </div>

            <div className="flex items-center gap-2 sm:gap-3">
              <div className="hidden items-center gap-1.5 md:flex">
                <label className="sr-only" htmlFor="period-filter">Time period</label>
                <Select id="period-filter" aria-label="Time period" value={filters.period} onChange={(event) => setFilter("period", event.target.value)}>
                  <option value="1m">Last month</option>
                  <option value="3m">Last 3 months</option>
                  <option value="6m">Last 6 months</option>
                </Select>
                <label className="sr-only" htmlFor="product-filter">Product</label>
                <Select id="product-filter" aria-label="Product" value={filters.product} onChange={(event) => setFilter("product", event.target.value)}>
                  <option value="all">All products</option>
                  <option value="Mobile">Mobile</option>
                  <option value="Maxbox">Maxbox</option>
                </Select>
                <label className="sr-only" htmlFor="region-filter">Region</label>
                <Select id="region-filter" aria-label="Region" value={filters.region} onChange={(event) => setFilter("region", event.target.value)}>
                  <option value="all">All governorates</option>
                  {governorates.map((governorate) => <option key={governorate} value={governorate}>{governorate}</option>)}
                </Select>
              </div>
              <ApiStatus />
              <Button variant="ghost" size="icon" aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`} onClick={toggleTheme}>
                {theme === "light" ? <Moon size={17} /> : <Sun size={17} />}
              </Button>
              <Button variant="primary" size="small" className="hidden sm:inline-flex" onClick={() => setCopilotOpen(true)}>
                <Bot size={15} /> <span className="hidden xl:inline">Ask Copilot</span><span className="xl:hidden">Copilot</span>
              </Button>
              <Button variant="primary" size="icon" className="sm:hidden" aria-label="Open Copilot" onClick={() => setCopilotOpen(true)}>
                <Bot size={17} />
              </Button>
            </div>
          </div>

          <div className="flex gap-2 overflow-x-auto px-4 pb-3 md:hidden">
            <Select aria-label="Time period" value={filters.period} onChange={(event) => setFilter("period", event.target.value)} className="min-w-[130px]">
              <option value="1m">Last month</option><option value="3m">Last 3 months</option><option value="6m">Last 6 months</option>
            </Select>
            <Select aria-label="Product" value={filters.product} onChange={(event) => setFilter("product", event.target.value)} className="min-w-[130px]">
              <option value="all">All products</option><option value="Mobile">Mobile</option><option value="Maxbox">Maxbox</option>
            </Select>
            <Select aria-label="Region" value={filters.region} onChange={(event) => setFilter("region", event.target.value)} className="min-w-[130px]">
              <option value="all">All governorates</option>{governorates.map((governorate) => <option key={governorate} value={governorate}>{governorate}</option>)}
            </Select>
          </div>
        </header>

        {mobileMenuOpen && (
          <div className="fixed inset-0 z-40 bg-slate-950/40 lg:hidden" onClick={() => setMobileMenuOpen(false)}>
            <div className="w-[min(84vw,300px)] bg-[var(--sidebar)] p-4 text-white shadow-xl" onClick={(event) => event.stopPropagation()}>
              <div className="mb-5 flex items-center justify-between px-2 pt-2">
                <span className="text-sm font-bold">Workspace</span>
                <Button variant="ghost" size="icon" className="text-white hover:bg-white/10" aria-label="Close navigation" onClick={() => setMobileMenuOpen(false)}><X size={17} /></Button>
              </div>
              <nav aria-label="Mobile navigation" className="space-y-1">
                {navigation.map(({ href, label, icon: Icon }) => (
                  <Link key={href} href={href} onClick={() => setMobileMenuOpen(false)} className={cn("flex items-center gap-3 rounded-lg px-3 py-3 text-sm", pathname === href ? "bg-white/10 text-white" : "text-slate-300")}>
                    <Icon size={17} /> {label}
                  </Link>
                ))}
              </nav>
            </div>
          </div>
        )}

        <main className="mx-auto max-w-[1600px] px-4 py-6 sm:px-7 sm:py-8">{children}</main>
      </div>

      <button
        className="fixed bottom-5 right-5 z-20 flex size-12 items-center justify-center rounded-full bg-orange-500 text-white shadow-lg shadow-orange-900/20 transition hover:bg-orange-600 lg:hidden"
        aria-label="Open Copilot"
        onClick={() => setCopilotOpen(true)}
      >
        <Bot size={21} />
      </button>

      <CopilotPanel />
    </div>
  );
}
