"use client";

import { useState } from "react";
import { Bot, Send, Sparkles, X } from "lucide-react";
import { useDashboard } from "@/lib/dashboard-context";
import { Button } from "@/components/ui/button";

export function CopilotPanel() {
  const { copilotOpen, setCopilotOpen } = useDashboard();
  const [question, setQuestion] = useState("");

  if (!copilotOpen) return null;

  function submitQuestion(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuestion("");
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/30" onMouseDown={(event) => {
      if (event.target === event.currentTarget) setCopilotOpen(false);
    }}>
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="copilot-title"
        className="flex h-full w-full max-w-[410px] flex-col border-l bg-[var(--surface)] shadow-2xl"
      >
        <div className="flex items-center justify-between border-b px-5 py-4">
          <div className="flex items-center gap-3">
            <span className="flex size-9 items-center justify-center rounded-xl bg-orange-50 text-orange-600 dark:bg-orange-950 dark:text-orange-300"><Sparkles size={18} /></span>
            <div>
              <h2 id="copilot-title" className="text-sm font-semibold">CX Copilot</h2>
              <p className="mt-0.5 text-[11px] text-muted">Your customer intelligence assistant</p>
            </div>
          </div>
          <Button variant="ghost" size="icon" aria-label="Close Copilot" onClick={() => setCopilotOpen(false)}><X size={17} /></Button>
        </div>
        <div className="flex flex-1 flex-col items-center justify-center px-8 text-center">
          <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-orange-50 text-orange-500 dark:bg-orange-950"><Bot size={27} /></div>
          <h3 className="text-base font-semibold">A clearer view of every customer</h3>
          <p className="mt-2 max-w-[290px] text-sm leading-6 text-muted">
            Copilot is ready to help you explore insights. Connect the assistant service to start a conversation.
          </p>
        </div>
        <form onSubmit={submitQuestion} className="border-t p-4">
          <label htmlFor="copilot-question" className="sr-only">Ask CX Copilot a question</label>
          <div className="flex items-end gap-2 rounded-xl border bg-[var(--surface-muted)] p-2 focus-within:ring-2 focus-within:ring-orange-100 dark:focus-within:ring-orange-950">
            <textarea
              id="copilot-question"
              rows={2}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask about your customer experience..."
              className="max-h-28 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none placeholder:text-muted"
            />
            <Button type="submit" variant="primary" size="icon" aria-label="Send question" disabled={!question.trim()}>
              <Send size={15} />
            </Button>
          </div>
          <p className="mt-2 text-center text-[10px] text-muted">Assistant responses are not connected in this phase.</p>
        </form>
      </section>
    </div>
  );
}
