"use client";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import type { Action } from "@/lib/contracts";
import { pretty } from "./analytics-ui";
type Pending = { title: string; detail: string; apply: () => void };
const Workflow = createContext<{
  overrides: Record<string, string>;
  created: Action[];
  change: (action: Action, status: string) => void;
  create: (action: Action) => void;
} | null>(null);
export function ActionWorkflow({ children }: { children: React.ReactNode }) {
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [created, setCreated] = useState<Action[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const dialog = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!pending) return;
    const previous = document.activeElement as HTMLElement;
    dialog.current?.querySelector<HTMLButtonElement>("button")?.focus();
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPending(null);
      if (e.key === "Tab") {
        const buttons =
          dialog.current?.querySelectorAll<HTMLButtonElement>("button");
        if (!buttons?.length) return;
        const first = buttons[0],
          last = buttons[buttons.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", handler);
    return () => {
      document.removeEventListener("keydown", handler);
      previous?.focus();
    };
  }, [pending]);
  return (
    <Workflow.Provider
      value={{
        overrides,
        created,
        change: (a, status) =>
          setPending({
            title: "Confirm action status",
            detail: `${a.action_id}: ${a.title}. Change status to ${pretty(status)}?`,
            apply: () => setOverrides((o) => ({ ...o, [a.action_id]: status })),
          }),
        create: (a) =>
          setPending({
            title: "Confirm simulated intervention",
            detail: `${a.title} for ${a.customer_id}. Responsible team: Customer care. Create this proposed action?`,
            apply: () => setCreated((c) => [...c, a]),
          }),
      }}
    >
      {children}
      {pending && (
        <div
          className="modal-overlay"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setPending(null);
          }}
        >
          <div
            ref={dialog}
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="action-confirm-title"
          >
            <h2 id="action-confirm-title">{pending.title}</h2>
            <p>{pending.detail}</p>
            <div className="notice">
              Simulation only. Changes remain in this browser session and reset
              on reload. No customer contact or network changes will occur.
            </div>
            <div className="modal-actions">
              <button onClick={() => setPending(null)}>Cancel</button>
              <button
                className="primary"
                onClick={() => {
                  pending.apply();
                  setPending(null);
                }}
              >
                Confirm simulation
              </button>
            </div>
          </div>
        </div>
      )}
    </Workflow.Provider>
  );
}
export function useActions() {
  const value = useContext(Workflow);
  if (!value) throw Error("ActionWorkflow required");
  return value;
}
