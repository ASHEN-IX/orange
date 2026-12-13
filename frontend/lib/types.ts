export type DashboardFilters = {
  period: string;
  product: string;
  region: string;
};

export type MetricEntry = {
  label: string;
  value: string | number;
  change?: string | number;
};

export type TrendRow = Record<string, string | number | null | undefined>;

export type OverviewResponse = {
  metrics?: Record<string, unknown> | MetricEntry[];
  kpis?: MetricEntry[];
  summary?: Record<string, unknown>;
  trends?: TrendRow[];
  time_series?: TrendRow[];
  trend?: TrendRow[];
  synthetic?: boolean;
  data_mode?: string;
  metadata?: { synthetic?: boolean; data_mode?: string; generated_at?: string };
  [key: string]: unknown;
};

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
