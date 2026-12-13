"use client";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Badge, Empty, Heading, Kpis, Panel, State, Table, number } from "@/components/analytics-ui";
import { useApiResource } from "@/components/use-api-resource";
import { sendJson } from "@/lib/api";

type TaskStatus = {
  task_id: string;
  title: string;
  competition_task: string;
  configured_provider: string;
  state: string;
  source?: string;
  reason: string | null;
  model_id?: string | null;
  model_version?: string | null;
  real_model_loaded: boolean;
  is_test_model?: boolean;
  calibration?: string | null;
  provisional?: boolean;
};
type TaskList = { items: TaskStatus[]; triton_enabled: boolean; note: string };

const sourceLabel = (s?: string) =>
  s === "real_model" ? "Real model" : s === "synthetic" ? "Synthetic demo" : "Unavailable";

export function ModelReadinessPanel() {
  const q = useApiResource<TaskList>("/api/v1/models/tasks", false);
  return (
    <Panel title="Task readiness" note="Per-task, independently activated">
      <State query={q}>
        {q.data && (
          <>
            <Table
              headers={["Task", "Provider", "State", "Provenance", "Model", "Real model loaded"]}
              rows={q.data.items.map((t) => [
                `${t.competition_task} · ${t.title}`,
                t.configured_provider,
                <Badge key="s" kind={t.state === "ready" ? "good" : "warn"}>{t.state}</Badge>,
                sourceLabel(t.source),
                t.model_id ? `${t.model_id} ${t.model_version ?? ""}` : "—",
                t.real_model_loaded ? "Yes" : "No",
              ])}
            />
            <div className="notice">
              {q.data.note} Triton {q.data.triton_enabled ? "enabled" : "disabled"}.
              {q.data.items.some((t) => t.reason) &&
                " " + q.data.items.filter((t) => t.reason).map((t) => `${t.competition_task}: ${t.reason}`).join(" · ")}
            </div>
          </>
        )}
      </State>
    </Panel>
  );
}

type Ranking = {
  source: string;
  state: string;
  reason: string | null;
  score_label: string;
  calibrated: boolean;
  horizon_days: number;
  model_version: string;
  total: number;
  evaluation: Record<string, number> | null;
  items: { entity_id: string; governorate?: string; product?: string; score: number; risk_tier?: string }[];
};

export function ChurnModelPanel() {
  const [product, setProduct] = useState("");
  const q = useApiResource<Ranking>(
    `/api/v1/churn/rankings?limit=15${product ? `&product=${product}` : ""}`,
    false,
  );
  const d = q.data;
  return (
    <Panel title="T1 churn ranking" note={d ? sourceLabel(d.source) : undefined}>
      <div className="toolbar">
        <label>
          Product{" "}
          <select aria-label="Product" value={product} onChange={(e) => setProduct(e.target.value)}>
            <option value="">All</option>
            <option value="Mobile">Mobile</option>
            <option value="Maxbox">Maxbox</option>
          </select>
        </label>
      </div>
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                ["Score type", d.calibrated ? "Calibrated probability" : "Uncalibrated score", d.score_label],
                ["Horizon", `${d.horizon_days} days`, "Prediction horizon"],
                ["Model version", d.model_version, sourceLabel(d.source)],
                ["Evaluation", d.evaluation ? "Reported" : "None", d.evaluation ? "From manifest" : "No evaluation metrics available"],
              ]}
            />
            <Table
              headers={["Customer", "Governorate", "Product", d.calibrated ? "Probability" : "Score", "Tier"]}
              rows={d.items.map((i) => [
                i.entity_id,
                i.governorate ?? "—",
                i.product ?? "—",
                number(i.score, 3),
                i.risk_tier ?? "—",
              ])}
            />
            <div className="notice">
              {d.calibrated
                ? "Scores are declared calibrated in the model manifest."
                : "Scores rank customers; they are not calibrated probabilities."}
            </div>
          </>
        )}
      </State>
    </Panel>
  );
}

type Contacts = {
  source: string;
  total: number;
  class_labels_are_placeholders: boolean;
  distribution: Record<string, number>;
  items: {
    contact_id: string;
    customer_id: string;
    governorate: string;
    predicted_class_id: string;
    predicted_label: string;
    confidence: number | null;
    alternatives: { label: string; probability: number }[];
  }[];
};
const CONTACT_FIELDS = [
  ["contact_hour", 14],
  ["contact_duration_s", 300],
  ["prior_contacts_30d", 1],
  ["tenure_months", 24],
  ["open_incidents", 0],
  ["product_code", 0],
] as const;
type Classified = {
  source: string;
  predicted_class_id: string;
  predicted_label: string;
  confidence: number | null;
  confidence_note: string;
  alternatives: { label: string; probability: number }[];
  model_version: string;
};

export function ContactTypologyPanel() {
  const q = useApiResource<Contacts>("/api/v1/contacts/overview?limit=10", false);
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(CONTACT_FIELDS.map(([k, v]) => [k, String(v)])),
  );
  const classify = useMutation({
    mutationFn: () =>
      sendJson<Classified>("POST", "/api/v1/contacts/classify", {
        features: Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v === "" ? null : Number(v)])),
      }),
  });
  const d = q.data;
  return (
    <Panel title="T2 contact typology" note="Structured features only · no text classification">
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                ["Contacts", d.total, sourceLabel(d.source)],
                ["Classes seen", Object.keys(d.distribution).length, "Predicted typology distribution"],
              ]}
            />
            {d.class_labels_are_placeholders && (
              <div className="notice">
                Typology labels are synthetic placeholders; real class semantics arrive with the
                model manifest class_mapping.
              </div>
            )}
            <Table
              headers={["Contact", "Customer", "Governorate", "Predicted typology", "Confidence", "Alternatives"]}
              rows={d.items.map((i) => [
                i.contact_id,
                i.customer_id,
                i.governorate,
                i.predicted_label,
                i.confidence === null ? "Not supported" : number(i.confidence, 2),
                i.alternatives.map((a) => a.label).join(", ") || "—",
              ])}
            />
            <Table
              headers={["Typology", "Predicted contacts"]}
              rows={Object.entries(d.distribution).map(([k, v]) => [k, v])}
            />
          </>
        )}
      </State>
      <form
        className="toolbar"
        onSubmit={(e) => {
          e.preventDefault();
          classify.mutate();
        }}
      >
        {CONTACT_FIELDS.map(([k]) => (
          <label key={k}>
            {k.replace(/_/g, " ")}{" "}
            <input
              aria-label={k}
              inputMode="decimal"
              value={values[k]}
              onChange={(e) => setValues((v) => ({ ...v, [k]: e.target.value }))}
            />
          </label>
        ))}
        <button className="primary" disabled={classify.isPending}>
          Classify contact
        </button>
      </form>
      {classify.isError && (
        <div className="state" role="alert">
          {(classify.error as Error).message}
        </div>
      )}
      {classify.data && (
        <div className="notice" role="status">
          {sourceLabel(classify.data.source)} → <strong>{classify.data.predicted_label}</strong>{" "}
          (class {classify.data.predicted_class_id}), model {classify.data.model_version}.{" "}
          {classify.data.confidence === null
            ? "Confidence not supported."
            : `Confidence ${number(classify.data.confidence, 2)}. ${classify.data.confidence_note}`}
        </div>
      )}
    </Panel>
  );
}

type QoEOverview = {
  formula_id: string;
  formula_version: string;
  provisional: boolean;
  note: string;
  customers_scored: number;
  customers_unscored: number;
  national_mean: number | null;
  by_governorate: { governorate: string; customers: number; mean: number }[];
  evaluation_note: string;
};
type QoEScore = {
  score: number | null;
  status: string;
  weight_coverage: number;
  missing_components: string[];
  contributions: { component: string; label: string; status: string; value: number | null; unit: string; normalized: number | null; effective_weight: number; points: number | null }[];
};

export function QoEPage() {
  const q = useApiResource<QoEOverview>("/api/v1/qoe/overview", false);
  const [vals, setVals] = useState({ median_downlink_mbps: "40", latency_ms: "60", call_drop_rate: "" });
  const score = useMutation({
    mutationFn: () =>
      sendJson<QoEScore>("POST", "/api/v1/qoe/score", {
        values: Object.fromEntries(Object.entries(vals).map(([k, v]) => [k, v === "" ? null : Number(v)])),
      }),
  });
  const d = q.data;
  return (
    <>
      <Heading title="QoE scoring (T3)">
        Explainable 0–100 quality-of-experience score. This is the T3 component, not the CX index.
      </Heading>
      <State query={q}>
        {d && (
          <>
            <Kpis
              items={[
                ["Formula", d.formula_id, `v${d.formula_version}${d.provisional ? " · provisional" : ""}`],
                ["Customers scored", d.customers_scored, `${d.customers_unscored} unscored (missing data)`],
                ["National mean QoE", number(d.national_mean), "Formula score, 0–100"],
                ["Correlation vs churn", "Not computed", "Requires supplied November labels"],
              ]}
            />
            <div className="notice">{d.note} {d.evaluation_note}</div>
            <Panel title="Regional QoE">
              <Table
                headers={["Governorate", "Customers", "Mean QoE"]}
                rows={d.by_governorate.map((g) => [g.governorate, g.customers, number(g.mean)])}
              />
            </Panel>
          </>
        )}
      </State>
      <Panel title="Score a measurement set" note="Missing values are handled explicitly">
        <form
          className="toolbar"
          onSubmit={(e) => {
            e.preventDefault();
            score.mutate();
          }}
        >
          {Object.keys(vals).map((k) => (
            <label key={k}>
              {k.replace(/_/g, " ")}{" "}
              <input
                aria-label={k}
                inputMode="decimal"
                value={vals[k as keyof typeof vals]}
                onChange={(e) => setVals((v) => ({ ...v, [k]: e.target.value }))}
              />
            </label>
          ))}
          <button className="primary" disabled={score.isPending}>Score QoE</button>
        </form>
        {score.isError && <div className="state" role="alert">{(score.error as Error).message}</div>}
        {score.data && (
          <div role="status">
            <Kpis
              items={[
                ["QoE score", score.data.score === null ? "Unscored" : number(score.data.score), score.data.status],
                ["Weight coverage", number(score.data.weight_coverage, 2), score.data.missing_components.length ? `Missing: ${score.data.missing_components.join(", ")}` : "All components present"],
              ]}
            />
            <Table
              headers={["Component", "Status", "Value", "Normalized", "Effective weight", "Points"]}
              rows={score.data.contributions.map((c) => [c.label, c.status, c.value === null ? "missing" : `${c.value} ${c.unit}`, c.normalized === null ? "—" : number(c.normalized), number(c.effective_weight, 2), c.points === null ? "—" : number(c.points)])}
            />
          </div>
        )}
      </Panel>
    </>
  );
}

type Internal = {
  action_id: string;
  title: string;
  customer_id: string | null;
  priority: string;
  status: string;
  updated_at: string;
};
const NEXT: Record<string, string[]> = {
  proposed: ["accepted", "dismissed"],
  accepted: ["in_progress", "dismissed"],
  in_progress: ["completed", "dismissed"],
};

export function InternalActionsPanel() {
  const q = useApiResource<{ items: Internal[] }>("/api/v1/internal-actions", false);
  const client = useQueryClient();
  const move = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      sendJson("PATCH", `/api/v1/internal-actions/${id}`, { status, confirm: true }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api-resource"] }),
  });
  return (
    <Panel title="Persistent internal actions" note="Stored in SQLite · survives restarts">
      <State query={q}>
        {q.data && q.data.items.length === 0 ? (
          <Empty>No persistent actions yet. Create one from a recommendation or the Copilot.</Empty>
        ) : (
          <Table
            headers={["Action", "Customer", "Priority", "Status", "Move to"]}
            rows={(q.data?.items ?? []).map((a) => [
              `${a.action_id} · ${a.title}`,
              a.customer_id ?? "—",
              a.priority,
              a.status,
              (NEXT[a.status] ?? []).map((s) => (
                <button
                  key={s}
                  disabled={move.isPending}
                  onClick={() => {
                    if (window.confirm(`Move ${a.action_id} to ${s}? Internal record only.`))
                      move.mutate({ id: a.action_id, status: s });
                  }}
                >
                  {s.replace("_", " ")}
                </button>
              )),
            ])}
          />
        )}
      </State>
      {move.isError && <div className="state" role="alert">{(move.error as Error).message}</div>}
      <div className="notice">
        Internal workflow records only. No customer is contacted and no network change is made.
      </div>
    </Panel>
  );
}
