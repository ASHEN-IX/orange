"use client";
import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { X, Bot, Send } from "lucide-react";
import { useDashboard } from "@/lib/dashboard-context";
import { fetchApiResource } from "@/lib/api";
import { number, percent } from "@/components/analytics-ui";
import type { Detail, Overview } from "@/lib/contracts";
export function CopilotPanel() {
  const { copilotOpen, setCopilotOpen, filters } = useDashboard();
  const pathname = usePathname();
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<{ user: boolean; text: string }[]>(
    [],
  );
  const [busy, setBusy] = useState(false);
  const panel = useRef<HTMLElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (!copilotOpen) return;
    const previous = document.activeElement as HTMLElement;
    input.current?.focus();
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") setCopilotOpen(false);
      if (e.key === "Tab") {
        const elements = panel.current?.querySelectorAll<HTMLElement>(
          "button:not(:disabled), textarea",
        );
        if (!elements?.length) return;
        const first = elements[0],
          last = elements[elements.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("keydown", key);
      previous?.focus();
    };
  }, [copilotOpen, setCopilotOpen]);
  async function ask(text: string) {
    if (busy || !text.trim()) return;
    setBusy(true);
    setQuestion("");
    setMessages((m) => [...m, { user: true, text }]);
    try {
      let answer: string;
      const match = pathname.match(/^\/customers\/([^/]+)$/);
      if (match && /customer|explain|profile|risk/i.test(text)) {
        const { customer: c } = (await fetchApiResource(
          `/api/v1/customers/${encodeURIComponent(match[1])}`,
        )) as { customer: Detail };
        const signals = c.churn_prediction.feature_attributions
          .filter((f) => f.direction === "increases_risk")
          .map((f) => f.feature.replace(/_/g, " "))
          .join(", ");
        answer = `${c.customer_id} · ${c.product} · ${c.governorate}\nLatest CX: ${number(c.experience.cxi_score)} / 100. Synthetic churn probability: ${percent(c.churn_prediction.probability)} (${c.churn_prediction.risk_tier}). Associated synthetic signals: ${signals || "none"}.\nReview the Network, Complaints and Actions tabs. These are heuristic explanations, not trained-model attributions.`;
      } else {
        const d = (await fetchApiResource(
          "/api/v1/overview",
          filters,
        )) as Overview;
        answer = `Scope: ${filters.product === "all" ? "all products" : filters.product}, ${filters.region === "all" ? "Tunisia" : filters.region}, ${filters.period}.\n${number(d.customer_population.total, 0)} customers; ${number(d.customer_population.evaluated, 0)} evaluated. Period-average CX: ${number(d.cxi.score)} / 100.\n${d.high_risk.count} customers at high risk (${number(d.high_risk.percentage)}%, latest predictions). ${d.proposed_action_count} proposed simulated interventions.\n${/network|qos|qoe/i.test(text) ? `QoS ${number(d.averages.qos)}; QoE ${number(d.averages.qoe)}. Open Network & Experience for site diagnostics.` : /model|triton|accuracy/i.test(text) ? "Triton and trained-model evaluation are unavailable. Predictions use synthetic rules." : "Explore Geo Intelligence for regional comparison or Customer Explorer for individual investigation."}\nThis deterministic demo supports cohort summaries, network summaries, model status and customer explanations. It does not execute actions.`;
      }
      setMessages((m) => [...m, { user: false, text: answer }]);
    } catch {
      setMessages((m) => [
        ...m,
        {
          user: false,
          text: "The API data is unavailable. Check the backend and retry your question.",
        },
      ]);
    } finally {
      setBusy(false);
    }
  }
  if (!copilotOpen) return null;
  return (
    <div
      className="drawer-overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) setCopilotOpen(false);
      }}
    >
      <section
        ref={panel}
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="copilot-title"
      >
        <div className="drawer-header">
          <h2 id="copilot-title">
            <Bot
              size={17}
              style={{ display: "inline", marginRight: 8, color: "#ff7900" }}
            />
            CX Copilot
          </h2>
          <button
            onClick={() => setCopilotOpen(false)}
            aria-label="Close Copilot"
          >
            <X size={17} />
          </button>
        </div>
        <div className="drawer-body">
          <div className="notice">
            Simulated assistant · deterministic responses from the existing API.
            No live LLM. Current page: {pathname}.
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {[
              "Summarize risk",
              "Explain customer",
              "Network summary",
              "Model status",
            ].map((t) => (
              <button key={t} disabled={busy} onClick={() => void ask(t)}>
                {t}
              </button>
            ))}
          </div>
          <div aria-live="polite">
            {messages.map((m, i) => (
              <div className={`chat-msg ${m.user ? "user" : ""}`} key={i}>
                <span className="team-label">
                  {m.user ? "YOU" : "SIMULATED COPILOT"}
                </span>
                {m.text}
              </div>
            ))}
            {busy && <div className="chat-msg">Reading API data…</div>}
          </div>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void ask(question);
          }}
        >
          <textarea
            ref={input}
            aria-label="Ask Copilot"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about risk, customer or network…"
            rows={2}
          />
          <button
            className="primary"
            disabled={busy || !question.trim()}
            aria-label="Send question"
          >
            <Send size={17} />
          </button>
        </form>
      </section>
    </div>
  );
}
