"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useApiResource } from "@/components/use-api-resource";
import {
  Bars,
  CustomerTable,
  Donut,
  Heading,
  Kpis,
  Panel,
  State,
  Table,
  Trend,
  number,
} from "@/components/analytics-ui";
import type {
  Churn,
  Complaints,
  Customer,
  Overview,
  Page,
  Region,
} from "@/lib/contracts";
const TunisiaMap = dynamic(() => import("@/components/tunisia-map"), {
  ssr: false,
});
export function OverviewPage() {
  const q = useApiResource<Overview>("/api/v1/overview");
  const geo = useApiResource<{ items: Region[] }>("/api/v1/geo/governorates");
  const complaints = useApiResource<Complaints>("/api/v1/complaints/overview");
  const churn = useApiResource<Churn>("/api/v1/churn/overview");
  const customers = useApiResource<Page<Customer>>(
    "/api/v1/customers?sort_by=churn_probability&order=desc&page_size=6",
  );
  const d = q.data;
  return (
    <>
      <Heading title="National overview">
        A connected view of customer experience, network quality and emerging
        churn risk.
      </Heading>
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                [
                  "Customer population",
                  number(d.customer_population.total, 0),
                  "Pseudonymized synthetic customers",
                ],
                [
                  "Evaluated customers",
                  number(d.customer_population.evaluated, 0),
                  "Period-averaged CX scores",
                ],
                [
                  "Global CX index",
                  number(d.cxi.score),
                  d.cxi.classification ?? "Unavailable",
                ],
                [
                  "High-risk population",
                  number(d.high_risk.count, 0),
                  `${number(d.high_risk.percentage)}% · latest prediction`,
                ],
                [
                  "Network quality · QoS",
                  number(d.averages.qos),
                  "Operational score / 100",
                ],
                [
                  "Experience quality · QoE",
                  number(d.averages.qoe),
                  "Inferred score / 100",
                ],
                [
                  "Complaints",
                  complaints.isSuccess
                    ? number(complaints.data.total_complaints, 0)
                    : "Unavailable",
                  "Events within selected period",
                ],
                [
                  "Proposed interventions",
                  number(d.proposed_action_count, 0),
                  "Simulated recommendations",
                ],
              ]}
            />
            <div className="overview-analytics">
              <Panel
                title="Experience evolution"
                note="Period averages · index / 100"
              >
                <Trend
                  labels={d.historical_evolution.map((t) => t.month)}
                  series={[
                    {
                      name: "Global CX",
                      values: d.historical_evolution.map((t) => t.cxi),
                    },
                    {
                      name: "QoS",
                      values: d.historical_evolution.map((t) => t.qos),
                    },
                    {
                      name: "QoE",
                      values: d.historical_evolution.map((t) => t.qoe),
                    },
                  ]}
                />
              </Panel>
              <Panel
                title="Churn risk distribution"
                note="Latest synthetic predictions"
              >
                <State query={churn}>
                  {churn.data && (
                    <Donut
                      entries={Object.entries(churn.data.risk_tier_counts).map(
                        ([name, value]) => ({ name, value }),
                      )}
                    />
                  )}
                </State>
              </Panel>
            </div>
            <div className="two-col">
              <Panel
                title="Experience classification"
                note="Period-averaged CX"
              >
                <Bars
                  labels={d.experience_distribution.map(
                    (t) => t.classification,
                  )}
                  values={d.experience_distribution.map((t) => t.count)}
                />
              </Panel>
              <Panel
                title="Contributing risk signals"
                note="Synthetic heuristic · not model attributions"
              >
                <Bars
                  labels={d.leading_churn_factors.map((f) =>
                    f.factor.replace(/_/g, " "),
                  )}
                  values={d.leading_churn_factors.map((f) => f.customer_count)}
                />
              </Panel>
            </div>
            <div className="two-col">
              <Panel
                title="Tunisia · geographic overview"
                note={<Link href="/map">Explore map ↗</Link>}
              >
                <State query={geo}>
                  {geo.data && <TunisiaMap regions={geo.data.items} compact />}
                </State>
              </Panel>
              <Panel title="Regional experience ranking" note="Lowest CX first">
                <Table
                  headers={["Governorate", "Customers", "CX", "High risk"]}
                  rows={[...d.regional_performance]
                    .sort((a, b) => (a.cxi ?? Infinity) - (b.cxi ?? Infinity))
                    .map((r) => [
                      <Link
                        key="region"
                        href={`/map?region=${encodeURIComponent(r.governorate)}`}
                      >
                        {r.governorate} ↗
                      </Link>,
                      number(r.customer_count, 0),
                      number(r.cxi),
                      r.high_risk_count,
                    ])}
                />
              </Panel>
            </div>
            <Panel
              title="Priority customers · highest probability"
              note={
                <Link href="/customers?risk=high">
                  View all high-risk customers ↗
                </Link>
              }
            >
              <State query={customers}>
                {customers.data && (
                  <CustomerTable items={customers.data.items} />
                )}
              </State>
            </Panel>
            <div className="notice">
              CX = 0.40 × Behavior + 0.20 × QoS + 0.40 × QoE. This is an
              inferred experience index. Risk signals and predictions are
              deterministic synthetic demonstrations, not validated model
              outputs.
            </div>
          </>
        )}
      </State>
    </>
  );
}
