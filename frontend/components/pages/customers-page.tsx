"use client";
import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useDashboard } from "@/lib/dashboard-context";
import { useApiResource } from "@/components/use-api-resource";
import {
  CustomerTable,
  Heading,
  Pager,
  Panel,
  State,
} from "@/components/analytics-ui";
import type { Customer, Page } from "@/lib/contracts";
export function CustomersPage() {
  const params = useSearchParams();
  const { filters } = useDashboard();
  const [search, setSearch] = useState("");
  const [term, setTerm] = useState("");
  const [risk, setRisk] = useState(params.get("risk") ?? "all");
  const [classification, setClassification] = useState("all");
  const [sort, setSort] = useState("churn_probability");
  const [order, setOrder] = useState("desc");
  const [page, setPage] = useState(1);
  useEffect(() => {
    const timeout = setTimeout(() => {
      setTerm(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timeout);
  }, [search]);
  useEffect(() => {
    setPage(1);
  }, [filters]);
  const query = new URLSearchParams({
    page: String(page),
    page_size: "20",
    q: term,
    sort_by: sort,
    order,
  });
  if (risk !== "all") query.set("risk_tier", risk);
  if (classification !== "all") query.set("cxi_classification", classification);
  const site = params.get("site");
  if (site && !term) query.set("q", site);
  const q = useApiResource<Page<Customer>>(`/api/v1/customers?${query}`);
  return (
    <>
      <Heading title="Customer explorer">
        Search, segment and investigate the customer population.
      </Heading>
      <div className="notice">
        Customer scores and churn are the latest observation snapshot. Period
        filters apply to historical analytics elsewhere; product and region
        apply to this population.{site && ` Showing site ${site}.`}
      </div>
      <Panel
        title="Customer population"
        note="API search · filtering · pagination"
      >
        <div className="toolbar">
          <input
            aria-label="Search customers"
            placeholder="Search customer ID, governorate, product or site…"
            value={search}
            maxLength={100}
            onChange={(e) => setSearch(e.target.value)}
          />
          <label>
            Risk
            <select
              aria-label="Risk tier"
              value={risk}
              onChange={(e) => {
                setRisk(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All risks</option>
              <option value="high">High</option>
              <option value="moderate">Moderate</option>
              <option value="low">Low</option>
            </select>
          </label>
          <label>
            CX
            <select
              aria-label="CX classification"
              value={classification}
              onChange={(e) => {
                setClassification(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All experiences</option>
              {[
                "Very good",
                "Satisfactory",
                "Degraded",
                "Severely degraded",
                "Critical",
                "Unscored",
              ].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            Sort
            <select
              aria-label="Sort customers"
              value={sort}
              onChange={(e) => {
                setSort(e.target.value);
                setPage(1);
              }}
            >
              <option value="churn_probability">Churn probability</option>
              <option value="cxi_score">CX score</option>
              <option value="customer_id">Customer ID</option>
              <option value="governorate">Governorate</option>
            </select>
          </label>
          <button
            aria-label="Toggle sort direction"
            onClick={() => {
              setOrder(order === "desc" ? "asc" : "desc");
              setPage(1);
            }}
          >
            {order === "desc" ? "↓ Descending" : "↑ Ascending"}
          </button>
        </div>
        <State query={q}>
          {q.data && (
            <>
              <CustomerTable items={q.data.items} />
              <Pager
                page={page}
                total={q.data.total}
                pages={q.data.total_pages}
                setPage={setPage}
              />
            </>
          )}
        </State>
      </Panel>
    </>
  );
}
