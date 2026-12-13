"use client";

import { useState } from "react";
import {
  Activity,
  ArrowRight,
  ContactRound,
  Map,
  Network,
  Search,
  UsersRound,
  WandSparkles,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useApiResource } from "@/components/use-api-resource";
import { cn } from "@/lib/utils";
import { formatLabel } from "@/lib/utils";
import { isRecord } from "@/lib/types";
import { useDashboard } from "@/lib/dashboard-context";

export function WorkspacePage({
  eyebrow,
  title,
  description,
  icon,
  message,
  detail,
  endpoint,
  relatedEndpoints = [],
  search = false,
}: {
  eyebrow: string;
  title: string;
  description: string;
  icon: "Activity" | "ContactRound" | "Map" | "Network" | "UsersRound" | "WandSparkles";
  message: string;
  detail: string;
  endpoint: string;
  relatedEndpoints?: Array<{ label: string; path: string }>;
  search?: boolean;
}) {
  const [term, setTerm] = useState("");
  const { isSynthetic } = useDashboard();
  const icons = { Activity, ContactRound, Map, Network, UsersRound, WandSparkles };
  const Icon = icons[icon];
  const query = useApiResource(endpoint);
  const rows = extractRows(query.data);
  const record = extractRecord(query.data);
  const columns = rows?.length
    ? Object.keys(rows[0]).filter((key) => isPrimitive(rows[0][key])).slice(0, 5)
    : [];
  const visibleRows = rows?.filter((row) =>
    !term || Object.values(row).some((value) => String(value).toLowerCase().includes(term.toLowerCase())),
  );
  const values = record
    ? Object.entries(record).filter(([key, value]) => isPrimitive(value) && !["status", "data_mode", "synthetic"].includes(key))
    : [];
  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-orange-600">{eyebrow}</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-foreground sm:text-[30px]">{title}</h1>
          <p className="mt-2 text-sm text-muted">{description}</p>
        </div>
        {search && (
          <div className="relative w-full sm:max-w-[290px]">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input
              aria-label="Search customers"
              value={term}
              onChange={(event) => setTerm(event.target.value)}
              placeholder="Search customers"
              className="h-10 w-full rounded-lg border bg-[var(--surface)] pl-9 pr-3 text-sm outline-none placeholder:text-muted focus:border-orange-400 focus:ring-2 focus:ring-orange-100 dark:focus:ring-orange-950"
            />
          </div>
        )}
      </div>

      {query.isPending ? (
        <Card className="flex min-h-[340px] items-center justify-center" aria-busy="true">
          <div className="flex items-center gap-3 text-sm text-muted">
            <span className="size-4 animate-spin rounded-full border-2 border-orange-500 border-r-transparent" />
            Loading data from the CX Pulse API
          </div>
        </Card>
      ) : query.isError ? (
        <Card className="flex min-h-[340px] flex-col items-center justify-center px-6 text-center">
          <span className="flex size-14 items-center justify-center rounded-2xl bg-orange-50 text-orange-500 dark:bg-orange-950 dark:text-orange-300"><Icon size={25} /></span>
          <h2 className="mt-5 text-base font-semibold">This data is temporarily unavailable</h2>
          <p className="mt-2 max-w-[420px] text-sm leading-6 text-muted">The request to {endpoint} did not complete successfully.</p>
          <Button variant="secondary" className="mt-5" onClick={() => void query.refetch()}>Try again <ArrowRight size={14} /></Button>
        </Card>
      ) : rows?.length ? (
        <Card className="overflow-hidden">
          <div className="flex items-start justify-between gap-4 border-b px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold">Results</h2>
              <p className="mt-1 text-xs text-muted">{rows.length} records returned by the API</p>
            </div>
            <span className="rounded-full border px-2.5 py-1 text-[10px] font-medium text-muted">{isSynthetic ? "Synthetic" : "Live data"}</span>
          </div>
          {visibleRows?.length ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="surface-muted text-[11px] uppercase tracking-wide text-muted">
                  <tr>{columns.map((key) => <th key={key} className="whitespace-nowrap px-5 py-3 font-semibold">{formatLabel(key)}</th>)}</tr>
                </thead>
                <tbody className="divide-y">
                  {visibleRows.map((row, index) => (
                    <tr key={String(row.id ?? row.customer_id ?? index)} className="hover:bg-[var(--surface-muted)]">
                      {columns.map((key) => <td key={key} className="max-w-[260px] truncate px-5 py-3 text-foreground">{String(row[key] ?? "—")}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="px-5 py-10 text-center text-sm text-muted">No records match “{term}”.</p>
          )}
        </Card>
      ) : values.length ? (
        <Card className="overflow-hidden">
          <div className="border-b px-5 py-4">
            <h2 className="text-sm font-semibold">API response</h2>
            <p className="mt-1 text-xs text-muted">{detail}</p>
          </div>
          <dl className="grid gap-px bg-[var(--border)] sm:grid-cols-2">
            {values.map(([key, value]) => (
              <div key={key} className="surface px-5 py-4">
                <dt className="text-xs text-muted">{formatLabel(key)}</dt>
                <dd className="mt-1 break-words text-sm font-medium text-foreground">{String(value)}</dd>
              </div>
            ))}
          </dl>
        </Card>
      ) : (
        <Card className="flex min-h-[390px] flex-col items-center justify-center px-6 py-12 text-center">
          <span className={cn("flex size-14 items-center justify-center rounded-2xl bg-orange-50 text-orange-500 dark:bg-orange-950 dark:text-orange-300")}>
            <Icon size={25} strokeWidth={1.8} />
          </span>
          <h2 className="mt-5 text-base font-semibold text-foreground">{message}</h2>
          <p className="mt-2 max-w-[420px] text-sm leading-6 text-muted">{detail}</p>
          <div className="mt-8 rounded-lg border border-dashed px-4 py-3 text-xs text-muted">
            No data returned by the API yet
          </div>
        </Card>
      )}
      {relatedEndpoints.map((item) => <RelatedStatus key={item.path} label={item.label} path={item.path} />)}
    </div>
  );
}

function isPrimitive(value: unknown): value is string | number | boolean {
  return typeof value === "string" || typeof value === "number" || typeof value === "boolean";
}

function extractRows(value: unknown, depth = 0): Array<Record<string, unknown>> | null {
  if (depth > 3) return null;
  if (Array.isArray(value)) {
    const records = value.filter(isRecord);
    return records.length ? records : null;
  }
  if (!isRecord(value)) return null;
  for (const key of ["items", "results", "customers", "governorates", "actions", "data"]) {
    const result = extractRows(value[key], depth + 1);
    if (result) return result;
  }
  return null;
}

function extractRecord(value: unknown, depth = 0): Record<string, unknown> | null {
  if (depth > 3 || !isRecord(value)) return null;
  for (const key of ["data", "overview", "summary", "metrics", "customer", "governorate", "action"]) {
    if (isRecord(value[key])) return extractRecord(value[key], depth + 1) ?? value[key] as Record<string, unknown>;
  }
  return value;
}

function RelatedStatus({ label, path }: { label: string; path: string }) {
  const query = useApiResource(path);
  const state = query.isError ? "Unavailable" : query.isPending ? "Checking" : "Connected";
  return (
    <Card className="flex items-center justify-between gap-3 px-5 py-4">
      <div>
        <p className="text-sm font-semibold">{label}</p>
        <p className="mt-1 text-xs text-muted">{path}</p>
      </div>
      <span className={cn(
        "rounded-full px-2.5 py-1 text-[10px] font-semibold",
        query.isError ? "bg-rose-50 text-rose-700 dark:bg-rose-950 dark:text-rose-200"
          : query.isPending ? "bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-200"
            : "bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-200",
      )}>{state}</span>
    </Card>
  );
}
