"use client";
import dynamic from "next/dynamic";
import { useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { useDashboard } from "@/lib/dashboard-context";
import { useApiResource } from "@/components/use-api-resource";
import {
  Bars,
  CustomerTable,
  Heading,
  Kpis,
  Panel,
  State,
  number,
} from "@/components/analytics-ui";
import { governorates } from "@/components/app-shell";
import { metric } from "@/lib/geography";
import type { Customer, Page, Region } from "@/lib/contracts";
const TunisiaMap = dynamic(() => import("@/components/tunisia-map"), {
  ssr: false,
  loading: () => <div className="state">Loading geographic engine…</div>,
});
export function GeoPage() {
  const params = useSearchParams();
  const router = useRouter();
  const { filters, setFilter } = useDashboard();
  const [selected, setSelected] = useState(params.get("region") ?? "Tunis");
  const [search, setSearch] = useState("");
  const q = useApiResource<{ items: Region[] }>("/api/v1/geo/governorates");
  const r = q.data?.items.find((r) => r.governorate === selected);
  // Explicit local selection overrides the global geographic scope for this drill-down only.
  const product =
    filters.product === "all" ? "" : `&product=${filters.product}`;
  const customers = useApiResource<Page<Customer>>(
    `/api/v1/customers?governorate=${encodeURIComponent(selected)}${product}&sort_by=churn_probability&order=desc&page_size=6`,
    false,
  );
  return (
    <>
      <Heading title="Geo intelligence">
        Locate experience degradation across all 24 governorates of Tunisia.
      </Heading>
      <State query={q}>
        {q.data && (
          <>
            <div className="map-layout">
              <Panel
                title="Regional intelligence"
                note="Locally bundled · ADM1"
              >
                <TunisiaMap
                  regions={q.data.items}
                  selected={selected}
                  onSelect={setSelected}
                />
              </Panel>
              <Panel title="Selected governorate">
                <div className="panel-body">
                  <label htmlFor="geo-search" className="text-muted">
                    Geographic search
                  </label>
                  <input
                    id="geo-search"
                    placeholder="Find a governorate…"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    style={{ width: "100%", margin: "10px 0" }}
                  />
                  <select
                    aria-label="Select governorate"
                    value={selected}
                    onChange={(e) => setSelected(e.target.value)}
                    style={{ width: "100%" }}
                  >
                    {governorates
                      .filter(
                        (g) =>
                          g === selected ||
                          g.toLowerCase().includes(search.toLowerCase()),
                      )
                      .map((g) => (
                        <option key={g}>{g}</option>
                      ))}
                  </select>
                  <h1 style={{ margin: "24px 0 14px" }}>{selected}</h1>
                  {r ? (
                    <>
                      <p className="text-muted">
                        {number(r.customer_count, 0)} customers ·{" "}
                        {number(r.scored_customer_count, 0)} evaluated
                      </p>
                      <Bars
                        compact
                        labels={[
                          "CX index",
                          "Below 65 (%)",
                          "High risk (%)",
                          "QoS",
                          "QoE",
                        ]}
                        values={[
                          r.cxi_average,
                          metric(r, "degraded"),
                          metric(r, "churn"),
                          r.qos_average,
                          r.qoe_average,
                        ]}
                        unit="points / %"
                      />
                      <button
                        className="primary"
                        onClick={() => {
                          setFilter("region", selected);
                          router.push("/customers");
                        }}
                      >
                        Explore regional customers ↗
                      </button>
                    </>
                  ) : (
                    <div className="notice">
                      This governorate is outside the global region filter.
                      Select “All governorates” to evaluate it.
                    </div>
                  )}
                </div>
                <div className="map-credit">
                  Site and delegation maps unavailable: no verified site
                  coordinates or delegation geometries. Customer coordinates are
                  not provided.
                </div>
              </Panel>
            </div>
            <Kpis
              items={[
                ["Governorates", "24", "Validated boundary coverage"],
                [
                  "Selected region CX",
                  number(r?.cxi_average),
                  "Period average / 100",
                ],
                [
                  "Unscored customers",
                  r ? number(r.unscored_customer_count, 0) : "Unavailable",
                  "Excluded from CX denominator",
                ],
                [
                  "Regional complaints",
                  r ? number(r.complaint_count, 0) : "Unavailable",
                  "Events in selected period",
                ],
              ]}
            />
            <Panel
              title={`${selected} · customer population`}
              note="Latest observation · local selection"
            >
              <State query={customers}>
                {customers.data && (
                  <CustomerTable items={customers.data.items} />
                )}
              </State>
            </Panel>
          </>
        )}
      </State>
    </>
  );
}
