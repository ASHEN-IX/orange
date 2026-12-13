"use client";

import { useQuery } from "@tanstack/react-query";
import { useDashboard } from "@/lib/dashboard-context";
import { fetchOverview } from "@/lib/api";

export function useOverview() {
  const { filters } = useDashboard();
  return useQuery({
    queryKey: ["overview", filters],
    queryFn: () => fetchOverview(filters),
  });
}
