import type { DashboardFilters, OverviewResponse } from "@/lib/types";

export async function fetchOverview(filters: DashboardFilters): Promise<OverviewResponse> {
  const params = new URLSearchParams({ period: filters.period });
  if (filters.product !== "all") params.set("product", filters.product);
  if (filters.region !== "all") params.set("governorate", filters.region);
  const response = await fetch(`/api/v1/overview?${params.toString()}`, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`Overview request failed (${response.status})`);
  }
  const result: unknown = await response.json();
  if (typeof result !== "object" || result === null || Array.isArray(result)) {
    throw new Error("The overview endpoint returned an unexpected response.");
  }
  return result as OverviewResponse;
}

export async function fetchApiResource(
  path: string,
  filters?: DashboardFilters,
): Promise<unknown> {
  if (!path.startsWith("/api/v1/")) {
    throw new Error("API resources must use the same-origin /api/v1 path.");
  }
  const [pathname, search = ""] = path.split("?", 2);
  const params = new URLSearchParams(search);
  if (filters) {
    params.set("period", filters.period);
    if (filters.product === "all") params.delete("product");
    else params.set("product", filters.product);
    if (filters.region === "all") params.delete("governorate");
    else params.set("governorate", filters.region);
  }
  const query = params.toString();
  const response = await fetch(query ? `${pathname}?${query}` : pathname, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

export async function sendJson<T = unknown>(
  method: "POST" | "PATCH",
  path: string,
  body: unknown,
): Promise<T> {
  if (!path.startsWith("/api/v1/")) {
    throw new Error("API resources must use the same-origin /api/v1 path.");
  }
  const response = await fetch(path, {
    method,
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = (await response.json().catch(() => null)) as {
    error?: { message?: string };
  } | null;
  if (!response.ok) {
    throw new Error(payload?.error?.message ?? `Request failed (${response.status})`);
  }
  return payload as T;
}
