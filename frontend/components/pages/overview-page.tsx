"use client";

import { useMemo } from "react";
import ReactECharts from "echarts-for-react";
import type { EChartsOption } from "echarts";
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  RefreshCw,
  UsersRound,
} from "lucide-react";
import { useOverview } from "@/components/use-overview";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { MetricEntry, OverviewResponse, TrendRow } from "@/lib/types";
import { isRecord } from "@/lib/types";
import { formatLabel, formatMetric } from "@/lib/utils";

function entriesFrom(value: unknown): MetricEntry[] {
  if (Array.isArray(value)) {
    return value.flatMap((item) => {
      if (!isRecord(item)) return [];
      const label = item.label ?? item.name ?? item.title ?? item.key;
      const metricValue = item.value ?? item.current ?? item.count;
      if ((typeof label !== "string" && typeof label !== "number") ||
          (typeof metricValue !== "number" && typeof metricValue !== "string")) return [];
      const change = item.change ?? item.change_percent ?? item.delta;
      return [{
        label: String(label),
        value: metricValue,
        ...(typeof change === "number" || typeof change === "string" ? { change } : {}),
      }];
    });
  }
  if (!isRecord(value)) return [];
  return Object.entries(value).flatMap(([label, metricValue]) => {
    if (typeof metricValue === "number" || typeof metricValue === "string") {
      return [{ label: formatLabel(label), value: metricValue }];
    }
    if (isRecord(metricValue)) {
      const amount = metricValue.value ?? metricValue.current ?? metricValue.count;
      const change = metricValue.change ?? metricValue.change_percent ?? metricValue.delta;
      if (typeof amount === "number" || typeof amount === "string") {
        return [{
          label: formatLabel(label),
          value: amount,
          ...(typeof change === "number" || typeof change === "string" ? { change } : {}),
        }];
      }
    }
    return [];
  });
}

function extractMetrics(data: OverviewResponse): MetricEntry[] {
  const payload = getPayload(data);
  const population = isRecord(payload.customer_population) ? payload.customer_population : {};
  const cxi = isRecord(payload.cxi) ? payload.cxi : {};
  const risk = isRecord(payload.high_risk) ? payload.high_risk : {};
  const averages = isRecord(payload.averages) ? payload.averages : {};
  const values: Array<[string, unknown]> = [
    ["Customer population", population.total],
    ["Evaluated customers", population.evaluated],
    ["Global CXI", cxi.score],
    ["High-risk customers", risk.count],
    ["High-risk percent", risk.percentage],
    ["Average QoS", averages.qos],
    ["Average QoE", averages.qoe],
    ["Proposed actions", payload.proposed_action_count],
  ];
  const summaryMetrics = values.flatMap(([label, value]) => {
    if (typeof value !== "number" || !Number.isFinite(value)) return [];
    return [{ label, value }];
  });
  if (summaryMetrics.length) return summaryMetrics;

  const direct = entriesFrom(payload.kpis);
  if (direct.length) return direct;
  const metrics = entriesFrom(payload.metrics);
  if (metrics.length) return metrics;
  const keyMetrics = entriesFrom(payload.key_metrics);
  if (keyMetrics.length) return keyMetrics;
  return entriesFrom(payload.summary);
}

function extractTrend(data: OverviewResponse): TrendRow[] {
  const payload = getPayload(data);
  for (const candidate of [
    payload.historical_evolution,
    payload.trends,
    payload.time_series,
    payload.trend,
  ]) {
    if (Array.isArray(candidate)) {
      return candidate.filter((row): row is TrendRow => isRecord(row));
    }
  }
  return [];
}

function extractRows(data: OverviewResponse, key: string): Array<Record<string, unknown>> {
  const value = getPayload(data)[key];
  return Array.isArray(value) ? value.filter(isRecord) : [];
}

function getPayload(data: OverviewResponse): Record<string, unknown> {
  if (isRecord(data.data)) return data.data;
  if (isRecord(data.overview)) return data.overview;
  return data;
}

function ChartPanel({ rows }: { rows: TrendRow[] }) {
  const option = useMemo<EChartsOption | null>(() => {
    if (!rows.length) return null;
    const first = rows[0];
    const labelKey = ["date", "label", "period", "timestamp", "month"].find((key) => key in first);
    const valueKeys = Object.keys(first).filter((key) =>
      key !== labelKey && rows.some((row) => typeof row[key] === "number"),
    );
    if (!valueKeys.length) return null;
    const labels = rows.map((row, index) => {
      const value = labelKey ? row[labelKey] : index + 1;
      return value == null ? String(index + 1) : String(value);
    });
    const colors = ["#ff7900", "#4388e8", "#32a885", "#8d68d6", "#e4a344"];
    return {
      color: colors,
      grid: { left: 12, right: 12, top: 16, bottom: 8, containLabel: true },
      tooltip: { trigger: "axis", borderWidth: 0, backgroundColor: "#202a35", textStyle: { color: "#fff" } },
      legend: { show: valueKeys.length > 1, bottom: 0, icon: "circle", itemWidth: 7, itemHeight: 7, textStyle: { color: "#78838d", fontSize: 11 } },
      xAxis: {
        type: "category",
        boundaryGap: false,
        data: labels,
        axisLine: { lineStyle: { color: "#e8ebee" } },
        axisTick: { show: false },
        axisLabel: { color: "#8a949d", fontSize: 10, hideOverlap: true },
      },
      yAxis: { type: "value", splitLine: { lineStyle: { color: "#eef0f2", type: "dashed" } }, axisLabel: { color: "#8a949d", fontSize: 10 } },
      series: valueKeys.map((key) => ({
        name: formatLabel(key),
        type: "line" as const,
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 2.5 },
        areaStyle: valueKeys.length === 1 ? { opacity: 0.08 } : undefined,
        data: rows.map((row) => typeof row[key] === "number" ? row[key] as number : null),
      })),
    };
  }, [rows]);

  if (!option) {
    return (
      <div className="flex h-[270px] items-center justify-center rounded-lg border border-dashed bg-[var(--surface-muted)]">
        <p className="max-w-[270px] text-center text-xs leading-5 text-muted">Trend data will appear when the overview API returns a time series.</p>
      </div>
    );
  }
  return <ReactECharts option={option} notMerge lazyUpdate style={{ height: 270, width: "100%" }} />;
}

function DistributionPanel({ rows }: { rows: Array<Record<string, unknown>> }) {
  const option = useMemo<EChartsOption | null>(() => {
    if (!rows.length) return null;
    const categories = rows.flatMap((row) =>
      typeof row.classification === "string" ? [row.classification] : [],
    );
    const counts = rows.flatMap((row) =>
      typeof row.count === "number" ? [row.count] : [],
    );
    if (!categories.length || categories.length !== counts.length) return null;
    return {
      color: ["#ff7900"],
      grid: { left: 12, right: 12, top: 16, bottom: 8, containLabel: true },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      xAxis: {
        type: "category",
        data: categories.map(formatLabel),
        axisLine: { lineStyle: { color: "#e8ebee" } },
        axisTick: { show: false },
        axisLabel: { color: "#8a949d", fontSize: 10, interval: 0 },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        splitLine: { lineStyle: { color: "#eef0f2", type: "dashed" } },
        axisLabel: { color: "#8a949d", fontSize: 10 },
      },
      series: [{ type: "bar", data: counts, barMaxWidth: 42, itemStyle: { borderRadius: [4, 4, 0, 0] } }],
    };
  }, [rows]);

  return option
    ? <ReactECharts option={option} notMerge lazyUpdate style={{ height: 270, width: "100%" }} />
    : <p className="flex h-[270px] items-center justify-center text-xs text-muted">No experience distribution is available.</p>;
}

function SummaryTable({
  title,
  rows,
  columns,
}: {
  title: string;
  rows: Array<Record<string, unknown>>;
  columns: Array<{ key: string; label: string }>;
}) {
  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b pb-4">
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription>Synthetic indicators from the overview API</CardDescription>
        </div>
      </CardHeader>
      {rows.length ? (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="surface-muted text-[11px] uppercase tracking-wide text-muted">
              <tr>{columns.map((column) => <th key={column.key} className="whitespace-nowrap px-5 py-3 font-semibold">{column.label}</th>)}</tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((row, index) => (
                <tr key={String(row[columns[0].key] ?? index)}>
                  {columns.map((column) => {
                    const value = row[column.key];
                    return <td key={column.key} className="px-5 py-3 text-foreground">{value == null ? "—" : typeof value === "number" ? formatMetric(value, column.label) : formatLabel(String(value))}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="px-5 py-10 text-center text-sm text-muted">No {title.toLowerCase()} data is available.</p>
      )}
    </Card>
  );
}

function LoadingOverview() {
  return (
    <div className="space-y-7" aria-label="Loading overview" aria-busy="true">
      <div className="animate-pulse space-y-3">
        <div className="h-3 w-24 rounded bg-slate-200 dark:bg-slate-700" />
        <div className="h-8 w-64 rounded bg-slate-200 dark:bg-slate-700" />
        <div className="h-4 w-80 max-w-full rounded bg-slate-200 dark:bg-slate-700" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => <div key={index} className="surface h-32 animate-pulse rounded-xl border" />)}
      </div>
      <div className="surface h-[360px] animate-pulse rounded-xl border" />
    </div>
  );
}

export function OverviewPage() {
  const query = useOverview();
  const metrics = useMemo(() => query.data ? extractMetrics(query.data) : [], [query.data]);
  const trend = useMemo(() => query.data ? extractTrend(query.data) : [], [query.data]);
  const distribution = useMemo(
    () => query.data ? extractRows(query.data, "experience_distribution") : [],
    [query.data],
  );
  const factors = useMemo(
    () => query.data ? extractRows(query.data, "leading_churn_factors") : [],
    [query.data],
  );
  const regions = useMemo(
    () => query.data ? extractRows(query.data, "regional_performance") : [],
    [query.data],
  );

  if (query.isPending) return <LoadingOverview />;

  if (query.isError) {
    return (
      <div className="space-y-7">
        <Heading />
        <Card className="flex min-h-[330px] flex-col items-center justify-center px-6 text-center">
          <span className="flex size-12 items-center justify-center rounded-xl bg-rose-50 text-rose-500 dark:bg-rose-950"><Activity size={21} /></span>
          <h2 className="mt-4 text-base font-semibold">We couldn’t load your overview</h2>
          <p className="mt-2 max-w-md text-sm leading-6 text-muted">
            The dashboard API is currently unavailable. Check the backend connection and try again.
          </p>
          <Button variant="primary" className="mt-5" onClick={() => void query.refetch()}>
            <RefreshCw size={15} /> Try again
          </Button>
        </Card>
      </div>
    );
  }

  const data = query.data;
  const isEmpty = metrics.length === 0 && trend.length === 0 &&
    distribution.length === 0 && factors.length === 0 && regions.length === 0;
  return (
    <div className="space-y-7">
      <Heading />
      {isEmpty ? (
        <Card className="flex min-h-[360px] flex-col items-center justify-center px-6 text-center">
          <span className="flex size-12 items-center justify-center rounded-xl bg-orange-50 text-orange-500 dark:bg-orange-950"><UsersRound size={21} /></span>
          <h2 className="mt-4 text-base font-semibold">Your customer snapshot is on its way</h2>
          <p className="mt-2 max-w-md text-sm leading-6 text-muted">
            The API is connected, but hasn’t returned overview metrics yet. Your dashboard will fill in as soon as data is available.
          </p>
          <Button variant="secondary" className="mt-5" onClick={() => void query.refetch()}>
            <RefreshCw size={15} /> Refresh data
          </Button>
        </Card>
      ) : (
        <>
          {metrics.length > 0 && (
            <section aria-label="Overview metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {metrics.slice(0, 8).map((metric) => <MetricCard key={metric.label} metric={metric} />)}
            </section>
          )}
          <Card className="overflow-hidden">
            <CardHeader className="pb-4">
              <div>
                <CardTitle>Experience distribution</CardTitle>
                <CardDescription>Evaluated customers by experience classification</CardDescription>
              </div>
            </CardHeader>
            <div className="px-3 pb-3 sm:px-5">
              <DistributionPanel rows={distribution} />
            </div>
          </Card>
          <Card className="overflow-hidden">
            <CardHeader className="pb-4">
              <div>
                <CardTitle>Historical evolution</CardTitle>
                <CardDescription>Illustrative monthly experience indicators</CardDescription>
              </div>
            </CardHeader>
            <div className="px-3 pb-3 sm:px-5">
              <ChartPanel rows={trend} />
            </div>
          </Card>
          <div className="grid gap-4 xl:grid-cols-2">
            <SummaryTable
              title="Leading churn factors"
              rows={factors}
              columns={[
                { key: "factor", label: "Factor" },
                { key: "customer_count", label: "Customers" },
              ]}
            />
            <SummaryTable
              title="Regional performance"
              rows={regions}
              columns={[
                { key: "governorate", label: "Governorate" },
                { key: "customer_count", label: "Customers" },
                { key: "cxi", label: "Average CXI" },
                { key: "high_risk_count", label: "High-risk" },
              ]}
            />
          </div>
          <p className="text-right text-[11px] text-muted">
            {data?.metadata?.generated_at ? `Updated ${new Date(data.metadata.generated_at).toLocaleString()}` : "Data provided by your CX Pulse API"}
          </p>
        </>
      )}
    </div>
  );
}

function Heading() {
  return (
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-orange-600">Your workspace</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-foreground sm:text-[30px]">Customer overview</h1>
        <p className="mt-2 text-sm text-muted">A live view of your customer experience and business performance.</p>
      </div>
    </div>
  );
}

function MetricCard({ metric }: { metric: MetricEntry }) {
  const numericChange = typeof metric.change === "number" ? metric.change : Number(metric.change);
  const hasChange = metric.change !== undefined && metric.change !== "" && Number.isFinite(numericChange);
  return (
    <Card className="p-5">
      <p className="text-xs font-medium text-muted">{metric.label}</p>
      <div className="mt-4 flex items-end justify-between gap-2">
        <p className="text-[27px] font-semibold tracking-tight text-foreground">{formatMetric(metric.value, metric.label)}</p>
        {hasChange && (
          <span className={`mb-1 inline-flex items-center gap-0.5 text-xs font-medium ${numericChange < 0 ? "text-rose-600" : "text-emerald-600"}`}>
            {numericChange < 0 ? <ArrowDownRight size={14} /> : <ArrowUpRight size={14} />}
            {typeof metric.change === "string" ? metric.change : `${Math.abs(numericChange)}%`}
          </span>
        )}
      </div>
      <p className="mt-2 text-[11px] text-muted">For the selected period</p>
    </Card>
  );
}
