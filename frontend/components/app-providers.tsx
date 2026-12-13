"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ActionWorkflow } from "@/components/action-workflow";
import { DashboardContext } from "@/lib/dashboard-context";
import type { DashboardFilters } from "@/lib/types";

const initialFilters: DashboardFilters = {
  period: "6m",
  product: "all",
  region: "all",
};

export function AppProviders({
  children,
  isSynthetic,
}: {
  children: React.ReactNode;
  isSynthetic: boolean;
}) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 60_000, refetchOnWindowFocus: false, retry: 1 },
        },
      }),
  );
  const [filters, setFilters] = useState(initialFilters);
  const [theme, setTheme] = useState<"light" | "dark">("dark");
  const [copilotOpen, setCopilotOpen] = useState(false);

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("cx-pulse-theme");
    if (savedTheme === "dark" || savedTheme === "light") {
      setTheme(savedTheme);
      document.documentElement.classList.toggle("dark", savedTheme === "dark");
    } else {
      document.documentElement.classList.add("dark");
    }
  }, []);

  const setFilter = (key: keyof DashboardFilters, value: string) => {
    setFilters((current) => ({ ...current, [key]: value }));
  };
  const toggleTheme = () => {
    setTheme((current) => {
      const next = current === "light" ? "dark" : "light";
      if (typeof document !== "undefined") {
        document.documentElement.classList.toggle("dark", next === "dark");
        window.localStorage.setItem("cx-pulse-theme", next);
      }
      return next;
    });
  };

  return (
    <QueryClientProvider client={queryClient}>
      <DashboardContext.Provider
        value={{
          filters,
          setFilter,
          theme,
          toggleTheme,
          copilotOpen,
          setCopilotOpen,
          isSynthetic,
        }}
      >
        <ActionWorkflow>{children}</ActionWorkflow>
      </DashboardContext.Provider>
    </QueryClientProvider>
  );
}
