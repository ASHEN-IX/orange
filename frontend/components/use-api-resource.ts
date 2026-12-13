"use client";

import { useQuery } from "@tanstack/react-query";
import { useDashboard } from "@/lib/dashboard-context";
import { fetchApiResource } from "@/lib/api";

export function useApiResource<T = unknown>(path: string, applyGlobalFilters = true) {
  const { filters } = useDashboard();
  return useQuery<T>({
    queryKey: ["api-resource", path, applyGlobalFilters ? filters : null],
    queryFn: async () => await fetchApiResource(path, applyGlobalFilters ? filters : undefined) as T,
  });
}
