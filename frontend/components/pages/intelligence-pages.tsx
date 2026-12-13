"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useDashboard } from "@/lib/dashboard-context";
import { useApiResource } from "@/components/use-api-resource";
import { useActions } from "@/components/action-workflow";
import {
  ChurnModelPanel,
  ContactTypologyPanel,
  InternalActionsPanel,
  ModelReadinessPanel,
} from "@/components/pages/phase3-pages";
import {
  Badge,
  Bars,
  CustomerTable,
  Donut,
  Heading,
  Kpis,
  Pager,
  Panel,
  State,
  Table,
  number,
  percent,
  pretty,
} from "@/components/analytics-ui";
import type {
  Action,
  Churn,
  Complaints,
  Customer,
  Models,
  Network,
  Overview,
  Page,
} from "@/lib/contracts";
export function ChurnPage() {
  const q = useApiResource<Churn>("/api/v1/churn/overview");
  const d = q.data;
  const overview = useApiResource<Overview>("/api/v1/overview");
  const customers = useApiResource<Page<Customer>>(
    "/api/v1/customers?risk_tier=high&sort_by=churn_probability&order=desc&page_size=10",
  );
  // The product comparison retains global region and period while explicitly splitting product.
  const { filters } = useDashboard();
  const suffix = `period=${filters.period}${filters.region === "all" ? "" : `&governorate=${encodeURIComponent(filters.region)}`}`;
  const mobile = useApiResource<Churn>(
    `/api/v1/churn/overview?product=Mobile&${suffix}`,
    false,
  );
  const maxbox = useApiResource<Churn>(
    `/api/v1/churn/overview?product=Maxbox&${suffix}`,
    false,
  );
  return (
    <>
      <Heading title="Churn intelligence">
        Prioritize customers at elevated risk and inspect the signals behind the
        prediction.
      </Heading>
      <ChurnModelPanel />
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                ["Scored customers", number(d.total_customers, 0)],
                [
                  "High-risk customers",
                  number(d.high_risk_count, 0),
                  `${percent(d.high_risk_share)} of selected cohort`,
                ],
                [
                  "Mean probability",
                  percent(d.average_probability),
                  "Synthetic heuristic output",
                ],
                [
                  "Risk policy",
                  percent(d.threshold),
                  `${d.prediction_horizon_days}-day provisional horizon`,
                ],
              ]}
            />
            <div className="two-col">
              <Panel title="Risk segmentation">
                <Donut
                  entries={Object.entries(d.risk_tier_counts).map(
                    ([name, value]) => ({ name: pretty(name), value }),
                  )}
                />
              </Panel>
              <Panel
                title="Contributing factors"
                note="Synthetic heuristic contributions"
              >
                <Bars
                  labels={d.top_attributions.map((a) => pretty(a.feature))}
                  values={d.top_attributions.map((a) => a.contribution)}
                  unit="contribution"
                />
              </Panel>
            </div>
            <div className="two-col">
              <Panel
                title="Product-level comparison"
                note="Same region and period · both products"
              >
                <Table
                  headers={[
                    "Product",
                    "Customers",
                    "High risk",
                    "Mean probability",
                  ]}
                  rows={[
                    ["Mobile", mobile],
                    ["Maxbox", maxbox],
                  ].map(([name, query]) => {
                    const r = query as typeof mobile;
                    return [
                      String(name),
                      r.data
                        ? number(r.data.total_customers, 0)
                        : "Unavailable",
                      r.data ? percent(r.data.high_risk_share) : "Unavailable",
                      r.data
                        ? percent(r.data.average_probability)
                        : "Unavailable",
                    ];
                  })}
                />
              </Panel>
              <Panel title="Regional risk population">
                <State query={overview}>
                  {overview.data && (
                    <Bars
                      labels={overview.data.regional_performance.map(
                        (r) => r.governorate,
                      )}
                      values={overview.data.regional_performance.map(
                        (r) => r.high_risk_count,
                      )}
                    />
                  )}
                </State>
              </Panel>
            </div>
            <Panel
              title="High-risk customer exploration"
              note={<Link href="/customers?risk=high">Explore all ↗</Link>}
            >
              <State query={customers}>
                {customers.data && (
                  <CustomerTable items={customers.data.items} />
                )}
              </State>
            </Panel>
            <div className="notice">
              Risk is a latest-snapshot synthetic prediction. No trained model,
              measured uplift, AUC, precision or recall is available. Factors
              describe heuristic associations.
            </div>
          </>
        )}
      </State>
    </>
  );
}
export function NetworkPage() {
  const q = useApiResource<Network>("/api/v1/network/overview");
  const overview = useApiResource<Overview>("/api/v1/overview");
  const [status, setStatus] = useState("all");
  const d = q.data;
  return (
    <>
      <Heading title="Network & experience">
        Connect site health with customer experience and the affected
        population.
      </Heading>
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                [
                  "Network sites",
                  number(d.total_sites, 0),
                  `${d.total_cells} cells · synthetic inventory`,
                ],
                [
                  "Degraded / outage sites",
                  d.sites.filter((s) => s.status !== "operational").length,
                ],
                [
                  "Affected customers",
                  d.sites
                    .filter((s) => s.status !== "operational")
                    .reduce((sum, s) => sum + s.customer_count, 0),
                  "Customers at degraded or outage sites",
                ],
                [
                  "Network incidents",
                  number(d.total_incidents, 0),
                  "Selected period",
                ],
              ]}
            />
            <div className="two-col">
              <Panel title="Experience quality">
                <State query={overview}>
                  {overview.data && (
                    <Bars
                      labels={["QoS", "QoE"]}
                      values={[
                        overview.data.averages.qos,
                        overview.data.averages.qoe,
                      ]}
                      unit="/100"
                    />
                  )}
                </State>
              </Panel>
              <Panel title="Site status distribution">
                <Donut
                  entries={["operational", "degraded", "outage"].map(
                    (name) => ({
                      name: pretty(name),
                      value: d.sites.filter((s) => s.status === name).length,
                    }),
                  )}
                />
              </Panel>
            </div>
            <Panel
              title="Serving-site diagnostics"
              note="Synthetic inventory · coordinates excluded"
            >
              <div className="toolbar">
                <label>
                  Status
                  <select
                    aria-label="Site status"
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                  >
                    <option value="all">All sites</option>
                    <option value="degraded">Degraded</option>
                    <option value="outage">Outage</option>
                    <option value="operational">Operational</option>
                  </select>
                </label>
              </div>
              <Table
                headers={[
                  "Site",
                  "Governorate",
                  "Status",
                  "Customers",
                  "CX",
                  "QoS",
                  "QoE",
                  "Incidents",
                  "Drill-down",
                ]}
                rows={d.sites
                  .filter((s) => status === "all" || s.status === status)
                  .sort(
                    (a, b) =>
                      (a.cxi_average ?? Infinity) - (b.cxi_average ?? Infinity),
                  )
                  .map((s) => [
                    s.site_id,
                    s.governorate,
                    <Badge key="s" kind={s.status}>
                      {pretty(s.status)}
                    </Badge>,
                    s.customer_count,
                    number(s.cxi_average),
                    number(s.qos_average),
                    number(s.qoe_average),
                    s.incident_count,
                    <Link
                      className="customer-link"
                      key="link"
                      href={`/customers?site=${encodeURIComponent(s.site_id)}`}
                    >
                      Customers ↗
                    </Link>,
                  ])}
              />
            </Panel>
            <div className="notice">
              All sites, cells and incidents are synthetic. Site coordinates in
              Phase 1 are artificial, so geographic site rendering is
              unavailable. Site-level customer association is available.
            </div>
          </>
        )}
      </State>
    </>
  );
}
export function ComplaintsPage() {
  const q = useApiResource<Complaints>("/api/v1/complaints/overview");
  const d = q.data;
  const [category, setCategory] = useState("all");
  const [page, setPage] = useState(1);
  const { filters } = useDashboard();
  useEffect(() => {
    setPage(1);
    setCategory("all");
  }, [filters]);
  const items =
    d?.items.filter((c) => category === "all" || c.category === category) ?? [];
  return (
    <>
      <Heading title="Contact & Complaint Intelligence">
        Investigate complaint volumes, recurring categories and affected
        customers.
      </Heading>
      <ContactTypologyPanel />
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                [
                  "Complaint volume",
                  d.total_complaints,
                  "Events within selected period",
                ],
                ["Affected customers", d.affected_customers],
                [
                  "Recurring customers",
                  d.recurring_customers,
                  "More than one complaint in the same category",
                ],
                [
                  "Open complaints",
                  d.statuses.open ?? 0,
                  "Synthetic event status",
                ],
              ]}
            />
            <div className="two-col">
              <Panel title="Complaint categories">
                <Bars
                  labels={Object.keys(d.categories).map(pretty)}
                  values={Object.values(d.categories)}
                  unit="complaints"
                />
              </Panel>
              <Panel title="Resolution status">
                <Donut
                  entries={Object.entries(d.statuses).map(([name, value]) => ({
                    name: pretty(name),
                    value,
                  }))}
                />
              </Panel>
            </div>
            <Panel title="Complaint events" note="Customer-linked fixtures">
              <div className="toolbar">
                <label>
                  Category
                  <select
                    aria-label="Complaint category"
                    value={category}
                    onChange={(e) => {
                      setCategory(e.target.value);
                      setPage(1);
                    }}
                  >
                    <option value="all">All categories</option>
                    {Object.keys(d.categories).map((c) => (
                      <option key={c} value={c}>
                        {pretty(c)}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <Table
                headers={[
                  "Complaint",
                  "Customer",
                  "Category",
                  "Site",
                  "Created",
                  "Status",
                ]}
                rows={items.slice((page - 1) * 20, page * 20).map((c) => [
                  c.complaint_id,
                  <Link
                    key="c"
                    className="customer-link"
                    href={`/customers/${c.customer_id}`}
                  >
                    {c.customer_id} ↗
                  </Link>,
                  pretty(c.category),
                  c.site_id,
                  c.created_at.slice(0, 10),
                  <Badge key="s">{pretty(c.status)}</Badge>,
                ])}
              />
              <Pager
                page={page}
                total={items.length}
                pages={Math.ceil(items.length / 20)}
                setPage={setPage}
              />
            </Panel>
          </>
        )}
      </State>
    </>
  );
}
export function ActionsPage() {
  const [page, setPage] = useState(1);
  const [priority, setPriority] = useState("all");
  const [status, setStatus] = useState("all");
  const [term, setTerm] = useState("");
  const { filters } = useDashboard();
  const workflow = useActions();
  useEffect(() => {
    setPage(1);
  }, [filters, priority, term]);
  const q = useApiResource<Page<Action>>(
    `/api/v1/actions?page=${page}&page_size=20${priority === "all" ? "" : `&priority=${priority}`}&q=${encodeURIComponent(term)}`,
  );
  const created = workflow.created.filter(
    (a) =>
      (filters.product === "all" || a.product === filters.product) &&
      (filters.region === "all" || a.governorate === filters.region) &&
      (priority === "all" || a.priority === priority) &&
      (!term ||
        `${a.title} ${a.customer_id}`
          .toLowerCase()
          .includes(term.toLowerCase())),
  );
  const items = [...(page === 1 ? created : []), ...(q.data?.items ?? [])];
  return (
    <>
      <Heading title="Action center">
        Review proposed interventions and coordinate simulated corrective work.
      </Heading>
      <InternalActionsPanel />
      <div className="notice">
        All actions are simulated. Creating or changing an action requires
        confirmation. Team assignments are demo workflow labels; changes last
        until this browser reloads. Status filtering applies to the current API
        page.
      </div>
      <Kpis
        items={[
          [
            "API recommendations",
            q.data ? q.data.total : "Unavailable",
            "Filtered queue · all API statuses",
          ],
          [
            "Session-created actions",
            created.length,
            "Selected product / region / priority",
          ],
          [
            "Session status changes",
            Object.keys(workflow.overrides).length,
            "All scopes · resets on reload",
          ],
          ["Persistence", "Simulation", "No real intervention executed"],
        ]}
      />
      <Panel title="Intervention queue" note="Explicit confirmation required">
        <div className="toolbar">
          <input
            aria-label="Search actions"
            placeholder="Search recommendation, customer or site…"
            maxLength={100}
            value={term}
            onChange={(e) => setTerm(e.target.value)}
          />
          <label>
            Priority
            <select
              aria-label="Action priority"
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
            >
              <option value="all">All priorities</option>
              {["critical", "high", "medium", "low"].map((p) => (
                <option key={p} value={p}>
                  {pretty(p)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Status on page
            <select
              aria-label="Action status filter"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              <option value="all">All statuses</option>
              {["recommended", "in_progress", "completed"].map((p) => (
                <option key={p} value={p}>
                  {pretty(p)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <State query={q}>
          <Table
            headers={[
              "Intervention",
              "Association",
              "Priority",
              "Responsible team",
              "Status",
            ]}
            rows={items
              .filter(
                (a) =>
                  status === "all" ||
                  (workflow.overrides[a.action_id] ?? a.status) === status,
              )
              .map((a) => [
                <div
                  key="t"
                  style={{ whiteSpace: "normal", minWidth: 240, maxWidth: 420 }}
                >
                  <b>{a.title}</b>
                  <span className="team-label">{a.rationale}</span>
                  <span className="team-label">
                    {a.action_id} · {a.governorate}
                  </span>
                </div>,
                a.customer_id ? (
                  <Link
                    key="c"
                    href={`/customers/${a.customer_id}`}
                    className="customer-link"
                  >
                    {a.customer_id} ↗
                  </Link>
                ) : (
                  a.site_id
                ),
                <Badge key="p" kind={a.priority}>
                  {pretty(a.priority)}
                </Badge>,
                a.scope === "site"
                  ? "Network operations (demo)"
                  : "Customer care (demo)",
                <select
                  key="s"
                  aria-label={`Status for ${a.action_id}`}
                  value={workflow.overrides[a.action_id] ?? a.status}
                  onChange={(e) => workflow.change(a, e.target.value)}
                >
                  {["recommended", "in_progress", "completed"].map((s) => (
                    <option key={s} value={s}>
                      {pretty(s)}
                    </option>
                  ))}
                </select>,
              ])}
          />
          {q.data && (
            <Pager
              page={page}
              total={q.data.total}
              pages={q.data.total_pages}
              setPage={setPage}
            />
          )}
        </State>
      </Panel>
    </>
  );
}
export function ModelsPage() {
  const q = useApiResource<Models>("/api/v1/models/health", false);
  const d = q.data;
  return (
    <>
      <Heading title="Model observatory">
        Inspect inference availability, data provenance and evaluation
        readiness.
      </Heading>
      <ModelReadinessPanel />
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                ["Data mode", "Synthetic", `Seed ${d.metadata.synthetic_seed}`],
                [
                  "Inference provider",
                  "Local rules",
                  "Deterministic demonstration",
                ],
                [
                  "Triton serving",
                  "Unavailable",
                  "Integration not implemented",
                ],
                [
                  "Model evaluation",
                  "Unavailable",
                  "No trained artifacts or validation data",
                ],
              ]}
            />
            <Panel title="Model registry">
              <Table
                headers={[
                  "Capability",
                  "Implementation",
                  "Availability",
                  "Evaluation",
                ]}
                rows={[
                  [
                    "Experience scoring",
                    d.experience_scoring_model,
                    "Available · formula",
                    "Formula tested; no ML model",
                  ],
                  [
                    "Churn prediction",
                    d.churn_prediction_model,
                    "Available · synthetic rules",
                    "Unavailable",
                  ],
                  [
                    "Complaint classification",
                    "Fixture categories",
                    "No classification model",
                    "Unavailable",
                  ],
                  [
                    "AI assistant",
                    "API-grounded deterministic templates",
                    "Simulated",
                    "Unavailable",
                  ],
                  [
                    "Triton / Bedrock",
                    "Not integrated",
                    "Unavailable",
                    "Unavailable",
                  ],
                ]}
              />
            </Panel>
            <Panel title="Provenance & policy">
              <dl className="meta-list">
                {[
                  ["Source", "Deterministic synthetic API fixtures"],
                  ["Version", d.metadata.model_version],
                  [
                    "Observation window",
                    `${d.metadata.observation_period_start.slice(0, 10)} → ${d.metadata.observation_period_end.slice(0, 10)}`,
                  ],
                  ["Fixture evaluation timestamp", d.last_evaluation],
                  [
                    "Churn horizon",
                    `${d.churn_horizon_days} days (provisional)`,
                  ],
                  ["High-risk threshold", percent(d.high_risk_threshold)],
                  [
                    "AUC / precision / recall / calibration",
                    "Unavailable — no trained model evaluation",
                  ],
                  [
                    "CX classification",
                    "90–100 Very good · 80–<90 Satisfactory · 65–<80 Degraded · 50–<65 Severely degraded · <50 Critical",
                  ],
                ].map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            </Panel>
            <div className="notice">
              “Healthy” in the API means the local synthetic provider responds.
              It does not indicate deployed ML inference, Triton readiness or
              production model quality.
            </div>
          </>
        )}
      </State>
    </>
  );
}
