"use client";
import Link from "next/link";
import { useState } from "react";
import { useApiResource } from "@/components/use-api-resource";
import { useActions } from "@/components/action-workflow";
import {
  Badge,
  Bars,
  Heading,
  Kpis,
  Panel,
  State,
  Table,
  Trend,
  number,
  percent,
  pretty,
} from "@/components/analytics-ui";
import type { Action, Detail, Page } from "@/lib/contracts";
export function ProfilePage({ id }: { id: string }) {
  const q = useApiResource<{ customer: Detail }>(
    `/api/v1/customers/${encodeURIComponent(id)}`,
    false,
  );
  const actions = useApiResource<Page<Action>>(
    `/api/v1/actions?q=${encodeURIComponent(id)}&page_size=100`,
    false,
  );
  const d = q.data?.customer;
  const [tab, setTab] = useState("Summary");
  const workflow = useActions();
  return (
    <>
      <Link href="/customers" className="customer-link">
        ← Customer explorer
      </Link>
      <div style={{ height: 20 }} />
      <Heading title={`Customer 360° · ${id}`}>
        Pseudonymized identity · latest synthetic observation. Global filters do
        not alter this individual profile.
      </Heading>
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                [
                  "Global CX index",
                  number(d.experience.cxi_score),
                  d.experience.cxi_classification,
                ],
                [
                  "Churn probability",
                  percent(d.churn_prediction.probability),
                  `${pretty(d.churn_prediction.risk_tier)} risk · ${d.churn_prediction.prediction_horizon_days}-day horizon`,
                ],
                ["Product", d.product, d.governorate],
                [
                  "Complaint history",
                  d.complaints.length,
                  "Synthetic customer events",
                ],
              ]}
            />
            <div
              className="tabs"
              role="tablist"
              aria-label="Customer profile sections"
            >
              {[
                "Summary",
                "Commercial",
                "Network",
                "Complaints",
                "Timeline",
                "Actions",
              ].map((t) => (
                <button
                  role="tab"
                  aria-selected={tab === t}
                  aria-controls="profile-content"
                  id={`tab-${t}`}
                  key={t}
                  onClick={() => setTab(t)}
                >
                  {t}
                </button>
              ))}
            </div>
            <div
              id="profile-content"
              role="tabpanel"
              aria-labelledby={`tab-${tab}`}
            >
              {tab === "Summary" && (
                <>
                  <div className="two-col">
                    <Panel title="Experience components">
                      <Bars
                        labels={["Behavior · 40%", "QoS · 20%", "QoE · 40%"]}
                        values={[
                          d.experience.behavior_score,
                          d.experience.qos_score,
                          d.experience.qoe_score,
                        ]}
                        unit="/100"
                      />
                      <div className="map-credit">
                        CX = .40 × Behavior + .20 × QoS + .40 × QoE. Missing
                        components produce an unscored CX.
                      </div>
                    </Panel>
                    <Panel
                      title="Associated risk signals"
                      note="Synthetic explanations"
                    >
                      <Bars
                        labels={d.churn_prediction.feature_attributions.map(
                          (f) => pretty(f.feature),
                        )}
                        values={d.churn_prediction.feature_attributions.map(
                          (f) => f.contribution,
                        )}
                        unit="synthetic contribution"
                      />
                      <div className="map-credit">
                        Deterministic heuristic contributions. These are not
                        trained-model feature attributions or causal
                        explanations.
                      </div>
                    </Panel>
                  </div>
                  <Panel title="Customer experience history">
                    <Trend
                      labels={d.experience_history.map((h) =>
                        h.observed_at.slice(0, 7),
                      )}
                      series={[
                        {
                          name: "CX index",
                          values: d.experience_history.map((h) => h.cxi_score),
                        },
                      ]}
                    />
                  </Panel>
                </>
              )}
              {tab === "Commercial" && (
                <Panel title="Product & commercial profile">
                  <dl className="meta-list">
                    {[
                      ["Identity", d.customer_id],
                      ["Product", d.product],
                      ["Governorate", d.governorate],
                      ["Associated site", d.site_id],
                      [
                        "Revenue / plan / tenure",
                        "Unavailable — not supplied by API",
                      ],
                      ["Observed at", d.observed_at],
                    ].map(([k, v]) => (
                      <div key={k}>
                        <dt>{k}</dt>
                        <dd>{v}</dd>
                      </div>
                    ))}
                  </dl>
                </Panel>
              )}
              {tab === "Network" && (
                <>
                  <Panel title={`Network observations · ${d.site_id}`}>
                    <Table
                      headers={[
                        "Month",
                        "QoS",
                        "QoE",
                        "Call drops",
                        "Downlink (Mbps)",
                        "Latency (ms)",
                      ]}
                      rows={d.indicators.map((i) => [
                        i.observed_at.slice(0, 7),
                        number(i.qos_score),
                        number(i.qoe_score),
                        percent(i.call_drop_rate),
                        number(i.median_downlink_mbps),
                        number(i.latency_ms),
                      ])}
                    />
                  </Panel>
                  <Panel title="Associated incidents">
                    <Table
                      headers={["Incident", "Category", "Started", "Status"]}
                      rows={d.incidents.map((i) => [
                        i.incident_id,
                        pretty(i.category),
                        i.started_at.slice(0, 10),
                        <Badge key="s">{pretty(i.status)}</Badge>,
                      ])}
                    />
                  </Panel>
                </>
              )}
              {tab === "Complaints" && (
                <Panel title="Complaint history">
                  <Table
                    headers={["Complaint", "Category", "Created", "Status"]}
                    rows={d.complaints.map((c) => [
                      c.complaint_id,
                      pretty(c.category),
                      c.created_at.slice(0, 10),
                      <Badge key="s">{pretty(c.status)}</Badge>,
                    ])}
                  />
                </Panel>
              )}
              {tab === "Timeline" && (
                <Panel title="Customer timeline">
                  <Table
                    headers={["Date", "Event", "Details"]}
                    rows={[
                      ...d.experience_history.map((h) => ({
                        date: h.observed_at,
                        event: "Experience observation",
                        detail: `CX ${number(h.cxi_score)}`,
                      })),
                      ...d.complaints.map((c) => ({
                        date: c.created_at,
                        event: "Complaint",
                        detail: `${pretty(c.category)} · ${pretty(c.status)}`,
                      })),
                      ...d.incidents.map((i) => ({
                        date: i.started_at,
                        event: "Network incident",
                        detail: pretty(i.category),
                      })),
                    ]
                      .sort((a, b) => b.date.localeCompare(a.date))
                      .map((e) => [e.date.slice(0, 10), e.event, e.detail])}
                  />
                </Panel>
              )}
              {tab === "Actions" && (
                <Panel
                  title="Proposed corrective actions"
                  note="Session simulation"
                >
                  <div className="toolbar">
                    <button
                      className="primary"
                      onClick={() =>
                        workflow.create({
                          action_id: `SIM-${Date.now()}`,
                          customer_id: d.customer_id,
                          site_id: d.site_id,
                          governorate: d.governorate,
                          product: d.product,
                          scope: "customer",
                          title:
                            "Review customer experience and offer corrective support",
                          rationale:
                            "Analyst-proposed synthetic intervention; impact not estimated.",
                          priority: d.churn_prediction.high_risk
                            ? "high"
                            : "medium",
                          status: "recommended",
                          expected_cxi_impact: 0,
                          generated_at: new Date().toISOString(),
                        })
                      }
                    >
                      Propose corrective action
                    </button>
                  </div>
                  <State query={actions}>
                    <Table
                      headers={[
                        "Action",
                        "Priority",
                        "Responsible team",
                        "Status",
                      ]}
                      rows={[
                        ...(actions.data?.items ?? []),
                        ...workflow.created.filter((a) => a.customer_id === id),
                      ].map((a) => [
                        a.title,
                        pretty(a.priority),
                        "Customer care (demo assignment)",
                        pretty(workflow.overrides[a.action_id] ?? a.status),
                      ])}
                    />
                  </State>
                  <div className="map-credit">
                    Manage confirmed simulated actions in{" "}
                    <Link href="/actions">Action Center ↗</Link>. No backend
                    persistence.
                  </div>
                </Panel>
              )}
            </div>
          </>
        )}
      </State>
    </>
  );
}
