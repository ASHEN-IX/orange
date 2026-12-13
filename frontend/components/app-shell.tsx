"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bot,
  ChevronLeft,
  ChevronRight,
  Gauge,
  LayoutDashboard,
  Map,
  Menu,
  Moon,
  Network,
  Sun,
  UsersRound,
  WandSparkles,
  MessageSquare,
  Boxes,
  X,
} from "lucide-react";
import { useState } from "react";
import { useDashboard } from "@/lib/dashboard-context";
import { CopilotPanel } from "@/components/copilot-panel";
import { useApiResource } from "@/components/use-api-resource";
export const navigation = [
  { href: "/", label: "National Overview", icon: LayoutDashboard },
  { href: "/map", label: "Geo Intelligence", icon: Map },
  { href: "/customers", label: "Customer Explorer", icon: UsersRound },
  { href: "/churn", label: "Churn Intelligence", icon: Activity },
  { href: "/network", label: "Network & Experience", icon: Network },
  { href: "/complaints", label: "Contact & Complaint Intelligence", icon: MessageSquare },
  { href: "/qoe", label: "QoE Scoring", icon: Gauge },
  { href: "/actions", label: "Action Center", icon: WandSparkles },
  { href: "/models", label: "Model Observatory", icon: Boxes },
];
export const governorates = [
  "Ariana",
  "Beja",
  "Ben Arous",
  "Bizerte",
  "Gabes",
  "Gafsa",
  "Jendouba",
  "Kairouan",
  "Kasserine",
  "Kebili",
  "Kef",
  "Mahdia",
  "Manouba",
  "Medenine",
  "Monastir",
  "Nabeul",
  "Sfax",
  "Sidi Bouzid",
  "Siliana",
  "Sousse",
  "Tataouine",
  "Tozeur",
  "Tunis",
  "Zaghouan",
];
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { filters, setFilter, theme, toggleTheme, setCopilotOpen } =
    useDashboard();
  const [collapsed, setCollapsed] = useState(true);
  const [mobile, setMobile] = useState(false);
  const health = useApiResource("/api/v1/health", false);
  const name = pathname.startsWith("/customers/")
    ? "Customer 360°"
    : (navigation.find((n) => n.href === pathname)?.label ?? "Workspace");
  return (
    <div
      className={`workspace ${collapsed ? "compact" : ""} ${mobile ? "mobile-open" : ""}`}
    >
      <aside className="sidebar">
        <Link href="/" className="brand" aria-label="CX Pulse home">
          <span className="orange-mark">orange</span>
          <span className="nav-label">
            CX PULSE<small>Customer intelligence</small>
          </span>
        </Link>
        <div className="sidebar-label nav-label">WORKSPACE</div>
        <nav aria-label="Primary navigation">
          {navigation.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              title={label}
              onClick={() => setMobile(false)}
              aria-current={
                pathname === href ||
                (href === "/customers" && pathname.startsWith("/customers/"))
                  ? "page"
                  : undefined
              }
            >
              <Icon size={19} strokeWidth={1.65} />
              <span className="nav-label">{label}</span>
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button
            onClick={() => setCopilotOpen(true)}
            title="Open simulated Copilot"
          >
            <Bot size={19} />
            <span className="nav-label">
              AI Copilot <small>Simulated</small>
            </span>
          </button>
          <button
            className="collapse-button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
            <span className="nav-label">Collapse navigation</span>
          </button>
          <div className="avatar">
            CX<span className="nav-label">Analytics team</span>
          </div>
        </div>
      </aside>
      <div className="workspace-main">
        <header className="topbar">
          <button
            className="mobile-toggle"
            aria-label={mobile ? "Close navigation" : "Open navigation"}
            onClick={() => setMobile(!mobile)}
          >
            {mobile ? <X size={18} /> : <Menu size={18} />}
          </button>
          <div className="breadcrumb">
            CX PULSE <span>/</span> <b>{name}</b>
          </div>
          <div className="topbar-right">
            <span className={`api-status ${health.isError ? "offline" : ""}`}>
              ● &nbsp;
              {health.isPending
                ? "Connecting"
                : health.isError
                  ? "API unavailable"
                  : "API connected"}
            </span>
            <button
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            >
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
            </button>
            <button className="primary" onClick={() => setCopilotOpen(true)}>
              <Bot size={16} />
              <span>AI Copilot</span>
            </button>
          </div>
        </header>
        <div className="global-filters">
          <span className="filter-label">ANALYSIS SCOPE</span>
          <label>
            <span>Period</span>
            <select
              aria-label="Time period"
              value={filters.period}
              onChange={(e) => setFilter("period", e.target.value)}
            >
              <option value="1m">Last month</option>
              <option value="3m">Last 3 months</option>
              <option value="6m">Last 6 months</option>
            </select>
          </label>
          <label>
            <span>Product</span>
            <select
              aria-label="Product"
              value={filters.product}
              onChange={(e) => setFilter("product", e.target.value)}
            >
              <option value="all">All products</option>
              <option>Mobile</option>
              <option>Maxbox</option>
            </select>
          </label>
          <label>
            <span>Region</span>
            <select
              aria-label="Region"
              value={filters.region}
              onChange={(e) => setFilter("region", e.target.value)}
            >
              <option value="all">All governorates</option>
              {governorates.map((g) => (
                <option key={g}>{g}</option>
              ))}
            </select>
          </label>
          <button
            className="reset-filters"
            onClick={() => {
              setFilter("period", "6m");
              setFilter("product", "all");
              setFilter("region", "all");
            }}
          >
            Reset filters
          </button>
        </div>
        <main>{children}</main>
        <footer>
          CX PULSE{" "}
          <span>
            Orange Tunisia · Synthetic demonstration · CX is an inferred
            operational index
          </span>
        </footer>
      </div>
      <CopilotPanel />
    </div>
  );
}
