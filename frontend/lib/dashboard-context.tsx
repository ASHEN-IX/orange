"use client";

import { createContext, useContext } from "react";
import type { DashboardFilters } from "@/lib/types";

export type DashboardContextValue = {
  filters: DashboardFilters;
  setFilter: (key: keyof DashboardFilters, value: string) => void;
  theme: "light" | "dark";
  toggleTheme: () => void;
  copilotOpen: boolean;
  setCopilotOpen: (open: boolean) => void;
  isSynthetic: boolean;
};

export const DashboardContext = createContext<DashboardContextValue | null>(null);

export function useDashboard() {
  const context = useContext(DashboardContext);
  if (!context) throw new Error("useDashboard must be used within AppProviders.");
  return context;
}
