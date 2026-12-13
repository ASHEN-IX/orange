"""Copilot: controlled tools over authoritative backend data.

The language model (when enabled) only chooses tools and phrases results. It never computes
metrics. Mutations are never executed from a chat turn: they are returned as proposals and
executed only after an explicit confirmation turn carrying the proposal id.
"""

from __future__ import annotations

import logging
import re
import secrets
from collections import OrderedDict
from typing import Any

from app.ml.errors import ModelError
from app.services import intelligence as intel

logger = logging.getLogger("cx_pulse.copilot")
CUSTOMER_RE = re.compile(r"CUST-\d{6}")
VIEWS = {
    "churn": "/churn",
    "t1": "/churn",
    "complaint": "/complaints",
    "contact": "/complaints",
    "typology": "/complaints",
    "qoe": "/qoe",
    "network": "/network",
    "map": "/network",
    "action": "/actions",
    "model": "/models",
    "overview": "/",
}
TOOL_SPECS = [
    {
        "name": "customer_lookup",
        "description": "Look up one customer by id.",
        "input": {"customer_id": "string"},
    },
    {
        "name": "churn_explanation",
        "description": "Explain a customer's churn signal.",
        "input": {"customer_id": "string"},
    },
    {
        "name": "regional_stats",
        "description": "Statistics for one governorate.",
        "input": {"governorate": "string"},
    },
    {"name": "typology_results", "description": "Contact typology distribution.", "input": {}},
    {
        "name": "qoe_breakdown",
        "description": "QoE formula breakdown for a customer.",
        "input": {"customer_id": "string"},
    },
    {
        "name": "recommendations",
        "description": "Evidence-based recommendations.",
        "input": {"customer_id": "string"},
    },
    {"name": "open_view", "description": "Open a UI view.", "input": {"view": "string"}},
    {
        "name": "propose_action",
        "description": "Propose an internal action (needs confirmation).",
        "input": {"customer_id": "string"},
    },
]


class CopilotService:
    def __init__(self, settings, dataset, registry, online, batch, formula, actions) -> None:
        self.settings = settings
        self.dataset = dataset
        self.registry = registry
        self.online = online
        self.batch = batch
        self.formula = formula
        self.actions = actions
        self.customers = {c["customer_id"]: c for c in dataset.customers}
        self.proposals: OrderedDict[str, dict[str, Any]] = OrderedDict()

    # ---- tools (authoritative) ---------------------------------------------------------
    def _customer(self, customer_id: str) -> dict[str, Any]:
        c = self.customers.get(customer_id)
        if c is None:
            raise KeyError(f"Customer {customer_id} was not found.")
        return c

    def run_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        from app.ml.qoe import score_qoe

        churn_src = self.registry.get("churn_prediction").source
        if name == "customer_lookup":
            c = self._customer(args["customer_id"])
            return {
                "customer_id": c["customer_id"],
                "governorate": c["governorate"],
                "product": c["product"],
                "experience": c["experience"],
                "open_incidents": sum(i["status"] == "open" for i in c["incidents"]),
                "complaints": len(c["complaints"]),
            }
        if name == "churn_explanation":
            return intel.explain_customer(self._customer(args["customer_id"]), churn_src)
        if name == "recommendations":
            c = self._customer(args["customer_id"])
            risk = None
            if churn_src == "synthetic":
                p = c["churn_prediction"]
                risk = {
                    "score": p["probability"],
                    "high_risk": p["high_risk"],
                    "source": "synthetic",
                    "threshold": self.settings.churn_high_risk_threshold,
                }
            return {"items": intel.recommend(c, risk)}
        if name == "qoe_breakdown":
            c = self._customer(args["customer_id"])
            return score_qoe(self.formula, c["indicators"][-1])
        if name == "regional_stats":
            gov = args["governorate"]
            rows = [c for c in self.dataset.customers if c["governorate"].lower() == gov.lower()]
            if not rows:
                raise KeyError(f"Governorate {gov} was not found.")
            scored = [
                c["experience"]["cxi_score"]
                for c in rows
                if c["experience"]["cxi_score"] is not None
            ]
            return {
                "governorate": rows[0]["governorate"],
                "customers": len(rows),
                "scored": len(scored),
                "cxi_average": round(sum(scored) / len(scored), 2) if scored else None,
                "high_risk_customers": sum(c["churn_prediction"]["high_risk"] for c in rows),
            }
        if name == "typology_results":
            rt = self.registry.get("contact_typology")
            st = rt.status()
            if rt.source != "synthetic":
                latest = self.batch.latest("contact_typology") if st.ready else None
                if latest is None:
                    return {"available": False, "reason": st.reason or "No published batch run."}
                return {
                    "available": True,
                    "source": rt.source,
                    "distribution": latest["aggregates"]["national"],
                }
            return {
                "available": True,
                "source": "synthetic",
                "note": "Synthetic placeholder typologies; see /contacts/overview.",
            }
        if name == "open_view":
            view = VIEWS.get(str(args.get("view", "")).lower())
            if view is None:
                raise KeyError("Unknown view.")
            return {"navigate_to": view}
        raise KeyError(f"Unknown tool {name}.")

    # ---- proposals ----------------------------------------------------------------------
    def propose(self, customer_id: str) -> dict[str, Any]:
        c = self._customer(customer_id)
        recs = intel.recommend(c, None)
        top = recs[0] if recs else None
        pid = "PR-" + secrets.token_hex(5)
        proposal = {
            "proposal_id": pid,
            "executed": False,
            "action": {
                "scope": "customer",
                "customer_id": customer_id,
                "governorate": c["governorate"],
                "product": c["product"],
                "title": top["title"] if top else f"Review customer {customer_id}",
                "rationale": top["rationale"] if top else "Analyst review requested.",
                "priority": top["priority"] if top else "medium",
                "source": "copilot",
                "evidence": top["evidence"] if top else [],
            },
        }
        self.proposals[pid] = proposal
        while len(self.proposals) > 50:
            self.proposals.popitem(last=False)
        return proposal

    def confirm(self, pid: str) -> dict[str, Any]:
        proposal = self.proposals.pop(pid, None)
        if proposal is None:
            return {
                "mode": self.mode,
                "reply": "That proposal does not exist or has expired.",
                "tool_calls": [],
                "proposal": None,
            }
        data = dict(proposal["action"], data_mode=self.dataset.metadata["data_mode"])
        created = self.actions.create(data, actor="copilot-confirmed")
        return {
            "mode": self.mode,
            "tool_calls": [{"tool": "create_action", "confirmed": True}],
            "reply": f"Created internal action {created['action_id']} (status proposed).",
            "action": created,
            "proposal": None,
        }

    # ---- chat ---------------------------------------------------------------------------
    @property
    def mode(self) -> str:
        return "bedrock" if self.settings.copilot_mode == "bedrock" else "deterministic"

    def chat(
        self, message: str, history: list[dict[str, str]], confirm_proposal_id: str | None
    ) -> dict[str, Any]:
        if confirm_proposal_id:
            return self.confirm(confirm_proposal_id)
        if self.mode == "bedrock":
            from app.copilot.bedrock import BedrockUnavailable, run_bedrock

            try:
                return run_bedrock(self, message, history)
            except BedrockUnavailable as exc:
                # Explicit, labelled degradation: never presented as a Bedrock answer.
                out = self.deterministic(message)
                out["mode"] = "deterministic_fallback"
                out["fallback_reason"] = str(exc)
                return out
        return self.deterministic(message)

    def deterministic(self, message: str) -> dict[str, Any]:
        text = message.lower()
        cid = (CUSTOMER_RE.search(message.upper()) or [None])[0]
        calls: list[dict[str, Any]] = []
        proposal = None

        def call(tool: str, **args: Any) -> dict[str, Any]:
            try:
                res = self.run_tool(tool, args)
            except (KeyError, ModelError) as exc:
                res = {"error": str(exc).strip("'\"")}
            calls.append({"tool": tool, "args": args, "result": res})
            return res

        reply: str
        if any(w in text for w in ("propose", "create action", "open a case", "intervene")) and cid:
            try:
                proposal = self.propose(cid)
                reply = (
                    f"Proposed action: {proposal['action']['title']}. Nothing was created; "
                    "confirm to create this internal action."
                )
            except KeyError as exc:
                reply = str(exc).strip("'\"")
        elif cid and ("qoe" in text):
            r = call("qoe_breakdown", customer_id=cid)
            reply = (
                f"QoE (formula {r.get('formula_id')} v{r.get('formula_version')}, "
                f"provisional) for {cid}: {r.get('score')}."
            )
        elif cid and any(w in text for w in ("recommend", "should", "next")):
            r = call("recommendations", customer_id=cid)
            items = r.get("items", [])
            reply = (
                (
                    f"{len(items)} evidence-based recommendation(s) for {cid}: "
                    + "; ".join(i["title"] for i in items[:3])
                )
                if items
                else (f"No rule fired for {cid}.")
            )
        elif cid and any(w in text for w in ("churn", "why", "explain", "risk")):
            r = call("churn_explanation", customer_id=cid)
            attr = r.get("model_attribution") or {}
            n_ind = len(r.get("observed_indicators") or [])
            reply = f"{cid}: {n_ind} observed indicator(s); model attribution " + (
                f"available ({attr.get('kind')})."
                if attr.get("available")
                else "is not available for this source."
            )
        elif cid:
            r = call("customer_lookup", customer_id=cid)
            reply = (
                f"{cid}: {r.get('governorate')}, {r.get('product')}, CX "
                f"{(r.get('experience') or {}).get('cxi_score')}."
                if "error" not in r
                else r["error"]
            )
        elif any(g.lower() in text for g in {c["governorate"] for c in self.dataset.customers}):
            gov = next(
                g for g in {c["governorate"] for c in self.dataset.customers} if g.lower() in text
            )
            r = call("regional_stats", governorate=gov)
            reply = (
                f"{gov}: {r['customers']} customers, CX average {r['cxi_average']}, "
                f"{r['high_risk_customers']} high risk (synthetic data)."
            )
        elif any(w in text for w in ("typolog", "contact", "complaint")):
            r = call("typology_results")
            reply = r.get("note") or (
                "Typology results available."
                if r.get("available")
                else f"Typology model unavailable: {r.get('reason')}"
            )
        elif text.startswith(("open", "show", "go to")):
            view = next((k for k in VIEWS if k in text), "overview")
            r = call("open_view", view=view)
            reply = f"Opening {r.get('navigate_to')}."
        else:
            reply = (
                "Deterministic copilot. Ask about a customer id (CUST-000001), a governorate, "
                "QoE, typology, or say 'propose action for CUST-000001'."
            )
        return {
            "mode": "deterministic",
            "reply": reply,
            "tool_calls": calls,
            "proposal": proposal,
            "available_tools": [t["name"] for t in TOOL_SPECS],
            "data_mode": self.dataset.metadata["data_mode"],
        }
