"use client";
import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { X, Bot, Send } from "lucide-react";
import { useDashboard } from "@/lib/dashboard-context";
import { sendJson } from "@/lib/api";

type Proposal = {
  proposal_id: string;
  executed: boolean;
  action: { title: string; customer_id: string; priority: string };
};
type ChatReply = {
  mode: string;
  reply: string;
  tool_calls?: { tool: string }[];
  proposal?: Proposal | null;
  fallback_reason?: string | null;
};
type ChatMessage = {
  user: boolean;
  text: string;
  mode?: string;
  tools?: string[];
  proposal?: Proposal | null;
  note?: string | null;
};
const MODE_LABEL: Record<string, string> = {
  deterministic: "DETERMINISTIC COPILOT (no LLM)",
  bedrock: "BEDROCK COPILOT",
  deterministic_fallback: "DETERMINISTIC FALLBACK (Bedrock unavailable)",
};
export function CopilotPanel() {
  const { copilotOpen, setCopilotOpen } = useDashboard();
  const pathname = usePathname();
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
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
  async function ask(text: string, confirmId?: string) {
    if (busy || !text.trim()) return;
    setBusy(true);
    setQuestion("");
    setMessages((m) => [...m, { user: true, text }]);
    try {
      const history = messages
        .slice(-10)
        .map((m) => ({ role: m.user ? "user" : "assistant", content: m.text }));
      const r = await sendJson<ChatReply>("POST", "/api/v1/copilot/chat", {
        message: text,
        history,
        confirm_proposal_id: confirmId ?? null,
      });
      setMessages((m) => [
        ...m,
        {
          user: false,
          text: r.reply,
          mode: r.mode,
          tools: (r.tool_calls ?? []).map((t) => t.tool),
          proposal: r.proposal ?? null,
          note: r.fallback_reason ?? null,
        },
      ]);
    } catch (error) {
      setMessages((m) => [
        ...m,
        { user: false, text: `Copilot unavailable: ${(error as Error).message}` },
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
            Answers come from controlled backend tools; the mode is shown on each
            reply. The assistant never computes metrics and never changes data
            without your confirmation. Current page: {pathname}.
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {[
              "Explain CUST-000001",
              "QoE for CUST-000001",
              "Stats for Tunis",
              "Propose action for CUST-000001",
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
                  {m.user ? "YOU" : (MODE_LABEL[m.mode ?? ""] ?? "COPILOT")}
                </span>
                {m.text}
                {m.note && <div className="kpi-note">{m.note}</div>}
                {m.tools && m.tools.length > 0 && (
                  <div className="kpi-note">Tools used: {m.tools.join(", ")}</div>
                )}
                {m.proposal && (
                  <div className="notice">
                    Proposed (not executed): {m.proposal.action.title} for{" "}
                    {m.proposal.action.customer_id}.{" "}
                    <button
                      disabled={busy}
                      onClick={() =>
                        void ask("Confirm proposed action", m.proposal!.proposal_id)
                      }
                    >
                      Confirm and create internal action
                    </button>
                  </div>
                )}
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
