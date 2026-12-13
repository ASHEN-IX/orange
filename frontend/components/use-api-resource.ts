"use client";

import { useQuery } from "@tanstack/react-query";
import { useDashboard } from "@/lib/dashboard-context";
import { fetchApiResource } from "@/lib/api";

export function useApiResource(path: string, applyGlobalFilters = true) {
  const { filters } = useDashboard();
  return useQuery({
    queryKey: ["api-resource", path, applyGlobalFilters ? filters : null],
    queryFn: () => fetchApiResource(path, applyGlobalFilters ? filters : undefined),
  });
}
