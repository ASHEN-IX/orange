"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useDashboard } from "@/lib/dashboard-context";
import type { EChartsOption } from "echarts";
import type { Customer } from "@/lib/contracts";
import type { ReactNode } from "react";

const EChart = dynamic(() => import("echarts-for-react"), {
  ssr: false,
  loading: () => <div className="chart-loading">Loading visualization…</div>,
});
export const pretty = (s: string) =>
  s.replace(/_/g, " ").replace(/\b\w/g, (x) => x.toUpperCase());
export const number = (n: number | null | undefined, digits = 1) =>
  n == null
    ? "Unavailable"
    : n.toLocaleString("en", { maximumFractionDigits: digits });
export const percent = (n: number | null | undefined) =>
  n == null ? "Unavailable" : `${number(n * 100)}%`;
export function Heading({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">ORANGE TUNISIA / INTELLIGENCE WORKSPACE</div>
        <h1>{title}</h1>
        <p>{children}</p>
      </div>
      <span className="snapshot">● &nbsp; Deterministic synthetic data</span>
    </div>
  );
}
export function Panel({
  title,
  note,
  children,
  className = "",
}: {
  title: string;
  note?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-heading">
        <h2>{title}</h2>
        {note && <span>{note}</span>}
      </div>
      {children}
    </section>
  );
}
export function Kpis({ items }: { items: [string, ReactNode, string?][] }) {
  return (
    <div className="kpis">
      {items.map(([label, value, note]) => (
        <div className="kpi" key={label}>
          <div className="kpi-label">{label}</div>
          <div className="kpi-value">{value}</div>
          <div className="kpi-note">
            {note ?? "Selected cohort · synthetic"}
          </div>
        </div>
      ))}
    </div>
  );
}
export function Badge({
  children,
  kind = "",
}: {
  children: ReactNode;
  kind?: string;
}) {
  return <span className={`badge ${kind}`}>{children}</span>;
}
export function State({
  query,
  children,
}: {
  query: { isPending: boolean; isError: boolean; refetch: () => unknown };
  children: ReactNode;
}) {
  return query.isPending ? (
    <div className="state" role="status" aria-busy="true">
      <span className="loading-dot" />
      Loading analytics…
    </div>
  ) : query.isError ? (
    <div className="state" role="alert">
      <h2>Analytics unavailable</h2>
      <p>The API request failed. Check the backend connection.</p>
      <button onClick={() => query.refetch()}>Retry request</button>
    </div>
  ) : (
    <>{children}</>
  );
}
export function Empty({
  children = "No records match the selected filters.",
}: {
  children?: ReactNode;
}) {
  return <div className="empty">{children}</div>;
}
export function Table({
  headers,
  rows,
}: {
  headers: string[];
  rows: ReactNode[][];
}) {
  return rows.length ? (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td key={j}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty />
  );
}
export function CustomerTable({ items }: { items: Customer[] }) {
  return (
    <Table
      headers={[
        "Customer",
        "Product",
        "Governorate",
        "CX index",
        "Experience",
        "Churn risk",
      ]}
      rows={items.map((c) => [
        <Link
          key="id"
          className="customer-link"
          href={`/customers/${c.customer_id}`}
        >
          {c.customer_id} ↗
        </Link>,
        c.product,
        c.governorate,
        <b key="cx">{number(c.experience.cxi_score)}</b>,
        <Badge key="exp">{c.experience.cxi_classification}</Badge>,
        <Badge key="risk" kind={c.churn_prediction.risk_tier}>
          {percent(c.churn_prediction.probability)} ·{" "}
          {pretty(c.churn_prediction.risk_tier)}
        </Badge>,
      ])}
    />
  );
}
export function Pager({
  page,
  total,
  pages,
  setPage,
}: {
  page: number;
  total: number;
  pages: number;
  setPage: (n: number) => void;
}) {
  return (
    <div className="pager">
      <span>
        {total.toLocaleString()} records · Page {page} of {Math.max(pages, 1)}
      </span>
      <div>
        <button disabled={page <= 1} onClick={() => setPage(page - 1)}>
          ← Previous
        </button>
        <button disabled={page >= pages} onClick={() => setPage(page + 1)}>
          Next →
        </button>
      </div>
    </div>
  );
}
export function Chart({
  option,
  height = 260,
}: {
  option: EChartsOption;
  height?: number;
}) {
  const { theme } = useDashboard();
  return (
    <EChart
      key={theme}
      option={{
        backgroundColor: "transparent",
        color: ["#ff7900", "#ffb26a", "#777", "#aaa", "#54b99c"],
        textStyle: {
          color: theme === "dark" ? "#a3a3a3" : "#555",
          fontFamily: "system-ui",
        },
        animation:
          typeof window !== "undefined" &&
          !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
        ...option,
      }}
      style={{ height }}
    />
  );
}
export function Bars({
  labels,
  values,
  unit = "customers",
  compact = false,
}: {
  labels: string[];
  values: (number | null)[];
  unit?: string;
  compact?: boolean;
}) {
  const { theme } = useDashboard();
  const labelColor = theme === "dark" ? "#a3a3a3" : "#626262";
  return (
    <Chart
      height={Math.max(230, labels.length * 35)}
      option={{
        tooltip: {
          trigger: "axis",
          valueFormatter: (v) =>
            `${typeof v === "number" ? number(v) : "Unavailable"} ${unit}`,
        },
        grid: { top: 10, right: 45, bottom: 20, left: compact ? 92 : 155 },
        xAxis: {
          type: "value",
          splitNumber: 3,
          splitLine: { lineStyle: { color: "#88888820" } },
          axisLabel: { color: labelColor },
        },
        yAxis: {
          type: "category",
          inverse: true,
          data: labels,
          axisLabel: {
            color: labelColor,
            width: compact ? 85 : 145,
            overflow: "truncate",
            fontSize: 11,
          },
          axisLine: { show: false },
          axisTick: { show: false },
        },
        series: [
          {
            type: "bar",
            data: values,
            barMaxWidth: 14,
            itemStyle: {
              color: {
                type: "linear",
                x: 0,
                y: 0,
                x2: 1,
                y2: 0,
                colorStops: [
                  { offset: 0, color: "#944500" },
                  { offset: 1, color: "#ff7900" },
                ],
              },
            },
            label: {
              show: true,
              position: "right",
              color: labelColor,
              formatter: (p) =>
                typeof p.value === "number" ? number(p.value) : "Unavailable",
            },
          },
        ],
      }}
    />
  );
}
export function Donut({
  entries,
}: {
  entries: { name: string; value: number }[];
}) {
  const { theme } = useDashboard();
  const labelColor = theme === "dark" ? "#a3a3a3" : "#626262";
  return entries.some((e) => e.value > 0) ? (
    <Chart
      option={{
        tooltip: { trigger: "item" },
        legend: { bottom: 0, textStyle: { color: labelColor, fontSize: 11 } },
        series: [
          {
            type: "pie",
            radius: ["52%", "72%"],
            center: ["50%", "43%"],
            label: { show: false },
            data: entries,
          },
        ],
      }}
    />
  ) : (
    <Empty />
  );
}
export function Trend({
  labels,
  series,
}: {
  labels: string[];
  series: { name: string; values: (number | null)[] }[];
}) {
  const { theme } = useDashboard();
  const labelColor = theme === "dark" ? "#a3a3a3" : "#626262";
  return (
    <Chart
      option={{
        tooltip: { trigger: "axis" },
        legend: { bottom: 0, textStyle: { color: labelColor }, icon: "circle" },
        grid: { left: 40, right: 15, top: 20, bottom: 45 },
        xAxis: {
          type: "category",
          data: labels,
          boundaryGap: false,
          axisLabel: { color: labelColor },
          axisLine: { lineStyle: { color: "#88888830" } },
        },
        yAxis: {
          type: "value",
          min: 0,
          max: 100,
          splitLine: { lineStyle: { color: "#88888820" } },
          axisLabel: { color: labelColor },
        },
        series: series.map((s) => ({
          name: s.name,
          type: "line",
          smooth: true,
          showSymbol: labels.length === 1,
          connectNulls: false,
          data: s.values,
          lineStyle: { width: 2 },
          areaStyle: { opacity: 0.045 },
        })),
      }}
    />
  );
}
