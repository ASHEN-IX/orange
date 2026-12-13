"""Phase 3 API: model registry/status, online + batch inference, T1/T2/T3 views, actions."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.copilot.service import CopilotService
from app.data.provider import Dataset
from app.ml.batch import BatchRunner
from app.ml.contacts import synthetic_contacts
from app.ml.errors import ModelError
from app.ml.online import OnlineInference
from app.ml.qoe import QoEFormula, correlation_report, score_qoe
from app.ml.registry import ModelRegistry
from app.services import intelligence as intel
from app.settings import Settings
from app.store.actions_db import ActionError, ActionStore


class IntegrationTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: list[float] = Field(min_length=1, max_length=64)


class ChurnOnlineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.-]{1,64}$")
    features: dict[str, float | None] | None = None


class ContactClassifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    features: dict[str, float | None]
    top_k: int = Field(default=3, ge=1, le=10)


class QoEScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: dict[str, float | None]


class QoEEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scores: list[float] = Field(min_length=3, max_length=1_000_000)
    churn_labels: list[float] = Field(min_length=3, max_length=1_000_000)


class ActionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: str = Field(pattern=r"^(customer|site|regional)$")
    customer_id: str | None = None
    site_id: str | None = None
    governorate: str | None = None
    product: str | None = None
    title: str = Field(min_length=3, max_length=200)
    rationale: str = Field(min_length=3, max_length=2000)
    priority: str = Field(default="medium", pattern=r"^(critical|high|medium|low)$")
    source: str = Field(default="analyst", max_length=40)
    evidence: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    confirm: bool = False


class ActionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    note: str | None = Field(default=None, max_length=1000)
    owner: str | None = Field(default=None, max_length=80)
    confirm: bool = False


class CopilotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=2000)
    confirm_proposal_id: str | None = None
    history: list[dict[str, str]] = Field(default_factory=list, max_length=20)


def create_ml_router(
    dataset: Dataset,
    settings: Settings,
    registry: ModelRegistry,
    formula: QoEFormula,
    actions: ActionStore,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    online = OnlineInference(registry, settings, dataset)
    batch = BatchRunner(registry, settings)
    customers = {c["customer_id"]: c for c in dataset.customers}
    seed = int(dataset.metadata.get("synthetic_seed", 0))
    contacts = synthetic_contacts(dataset.customers, seed)
    copilot = CopilotService(settings, dataset, registry, online, batch, formula, actions)
    router.state_objects = {"online": online, "batch": batch, "copilot": copilot}  # type: ignore[attr-defined]

    def churn_threshold() -> float:
        return settings.churn_high_risk_threshold

    def customer_or_404(customer_id: str) -> dict[str, Any]:
        if customer_id not in customers:
            raise HTTPException(404, f"Customer {customer_id} was not found.")
        return customers[customer_id]

    # ---- models ---------------------------------------------------------------------------
    @router.get("/models/tasks", tags=["models"])
    def model_tasks() -> dict[str, Any]:
        items = [registry.describe(t) for t in registry.tasks]
        qoe = next(i for i in items if i["task_id"] == "qoe_scoring")
        qoe.update(
            state="ready",
            source="formula",
            reason=None,
            model_id=formula.formula_id,
            model_version=formula.version,
            provisional=formula.provisional,
            real_model_loaded=False,
        )
        return {
            "items": items,
            "triton_enabled": settings.triton_enabled,
            "note": "real_model_loaded is true only when a validated real artifact is "
            "ready; the integration-test model never counts.",
        }

    @router.get("/models/tasks/{task_id}/manifest", tags=["models"])
    def model_manifest(task_id: str) -> dict[str, Any]:
        rt = registry.tasks.get(task_id)
        if rt is None or rt.manifest is None:
            raise HTTPException(404, f"No manifest loaded for {task_id}.")
        return json.loads(rt.manifest.model_dump_json())

    @router.post("/inference/integration-test", tags=["inference"])
    def integration_test(body: IntegrationTestRequest) -> dict[str, Any]:
        return online.integration_test(body.values)

    @router.post("/inference/churn/online", tags=["inference"])
    def churn_online(body: ChurnOnlineRequest) -> dict[str, Any]:
        return online.churn(body.customer_id, body.features)

    @router.post("/contacts/classify", tags=["contacts"])
    def contacts_classify(body: ContactClassifyRequest) -> dict[str, Any]:
        return online.contact(body.features, body.top_k)

    # ---- T1 -------------------------------------------------------------------------------
    @router.get("/churn/rankings", tags=["churn"])
    def churn_rankings(
        limit: Annotated[int, Query(ge=1, le=200)] = 25,
        offset: Annotated[int, Query(ge=0)] = 0,
        governorate: str | None = None,
        product: str | None = None,
    ) -> dict[str, Any]:
        rt = registry.get("churn_prediction")
        status = rt.status()
        base = {
            "task_id": "churn_prediction",
            "source": rt.source,
            "state": status.state,
            "reason": status.reason,
            "horizon_days": (
                rt.manifest.prediction_horizon_days
                if rt.manifest
                else settings.churn_prediction_horizon_days
            ),
        }
        if rt.source == "synthetic":
            rows = [
                c
                for c in dataset.customers
                if (not governorate or c["governorate"] == governorate)
                and (not product or c["product"] == product)
            ]
            rows.sort(key=lambda c: (-c["churn_prediction"]["probability"], c["customer_id"]))
            page = rows[offset : offset + limit]
            return {
                **base,
                "score_label": "Synthetic demonstration score (not calibrated)",
                "calibrated": False,
                "total": len(rows),
                "model_version": "synthetic-demo-v1",
                "evaluation": None,
                "items": [
                    {
                        "entity_id": c["customer_id"],
                        "governorate": c["governorate"],
                        "product": c["product"],
                        "score": c["churn_prediction"]["probability"],
                        "risk_tier": c["churn_prediction"]["risk_tier"],
                    }
                    for c in page
                ],
            }
        if not status.ready:
            raise HTTPException(503, f"Churn model unavailable: {status.reason}")
        ranked = batch.rankings("churn_prediction", limit, offset, governorate, product)
        if ranked is None:
            raise HTTPException(503, "No published batch run for churn_prediction yet.")
        return {
            **base,
            "score_label": "Churn score (uncalibrated)"
            if not (rt.manifest and rt.manifest.calibrated)
            else "Calibrated churn probability",
            "calibrated": bool(rt.manifest and rt.manifest.calibrated),
            "total": ranked["total"],
            "model_version": ranked["run"]["model_version"],
            "run": ranked["run"],
            "aggregates": ranked["aggregates"],
            "evaluation": rt.manifest.evaluation_metrics if rt.manifest else None,
            "items": ranked["items"],
        }

    # ---- T2 -------------------------------------------------------------------------------
    @router.get("/contacts/overview", tags=["contacts"])
    def contacts_overview(limit: Annotated[int, Query(ge=1, le=200)] = 25) -> dict[str, Any]:
        rt = registry.get("contact_typology")
        status = rt.status()
        base = {
            "task_id": "contact_typology",
            "source": rt.source,
            "state": status.state,
            "reason": status.reason,
            "text_classification": False,
            "class_labels_are_placeholders": rt.source == "synthetic",
        }
        if rt.source == "synthetic":
            items = []
            for c in contacts:
                pred = online.contact(c["features"], 3)
                items.append(
                    {
                        **{
                            k: c[k] for k in ("contact_id", "customer_id", "governorate", "product")
                        },
                        "features": c["features"],
                        "predicted_class_id": pred["predicted_class_id"],
                        "predicted_label": pred["predicted_label"],
                        "confidence": pred["confidence"],
                        "alternatives": pred["alternatives"],
                    }
                )
            dist = Counter(i["predicted_label"] for i in items)
            return {**base, "total": len(items), "distribution": dict(dist), "items": items[:limit]}
        if not status.ready:
            raise HTTPException(503, f"Typology model unavailable: {status.reason}")
        ranked = batch.rankings("contact_typology", limit, 0)
        if ranked is None:
            raise HTTPException(503, "No published batch run for contact_typology yet.")
        return {
            **base,
            "total": ranked["total"],
            "run": ranked["run"],
            "distribution": {
                r["predicted_class"]: r["n"] for r in ranked["aggregates"]["national"]
            },
            "items": ranked["items"],
        }

    # ---- T3 -------------------------------------------------------------------------------
    @router.get("/qoe/formula", tags=["qoe"])
    def qoe_formula() -> dict[str, Any]:
        return json.loads(formula.model_dump_json())

    @router.post("/qoe/score", tags=["qoe"])
    def qoe_score(body: QoEScoreRequest) -> dict[str, Any]:
        return {**score_qoe(formula, body.values), "task": "T3", "is_cx_index": False}

    @router.get("/qoe/overview", tags=["qoe"])
    def qoe_overview() -> dict[str, Any]:
        per_customer: list[dict[str, Any]] = []
        for c in dataset.customers:
            ind = c["indicators"][-1]
            res = score_qoe(formula, ind)
            per_customer.append(
                {
                    "customer_id": c["customer_id"],
                    "governorate": c["governorate"],
                    "product": c["product"],
                    "formula_score": res["score"],
                    "dataset_qoe_score": ind["qoe_score"],
                }
            )
        scored = [p["formula_score"] for p in per_customer if p["formula_score"] is not None]
        regions: dict[str, list[float]] = defaultdict(list)
        for p in per_customer:
            if p["formula_score"] is not None:
                regions[p["governorate"]].append(p["formula_score"])
        return {
            "formula_id": formula.formula_id,
            "formula_version": formula.version,
            "provisional": formula.provisional,
            "is_cx_index": False,
            "note": "QoE (T3) is one input of the CX index (weight 0.40); it is not the CX index.",
            "customers_scored": len(scored),
            "customers_unscored": len(per_customer) - len(scored),
            "national_mean": round(float(np.mean(scored)), 2) if scored else None,
            "by_governorate": [
                {"governorate": g, "customers": len(v), "mean": round(float(np.mean(v)), 2)}
                for g, v in sorted(regions.items())
            ],
            "lowest_customers": sorted(
                (p for p in per_customer if p["formula_score"] is not None),
                key=lambda p: p["formula_score"],
            )[:10],
            "evaluation": None,
            "evaluation_note": "Pearson/Spearman vs November churn are computed only from supplied "
            "labels via POST /qoe/evaluate; none are bundled.",
        }

    @router.post("/qoe/evaluate", tags=["qoe"])
    def qoe_evaluate(body: QoEEvaluateRequest) -> dict[str, Any]:
        if len(body.scores) != len(body.churn_labels):
            raise HTTPException(422, "scores and churn_labels must have the same length.")
        return correlation_report(body.scores, body.churn_labels)

    # ---- customer intelligence ----------------------------------------------------------
    def risk_info(c: dict[str, Any]) -> dict[str, Any] | None:
        rt = registry.get("churn_prediction")
        if rt.source != "synthetic":
            return None
        p = c["churn_prediction"]
        return {
            "score": p["probability"],
            "high_risk": p["high_risk"],
            "source": "synthetic",
            "threshold": churn_threshold(),
        }

    @router.get("/customers/{customer_id}/explanation", tags=["customers"])
    def explanation(customer_id: str) -> dict[str, Any]:
        c = customer_or_404(customer_id)
        return {
            **intel.explain_customer(c, registry.get("churn_prediction").source),
            "data_mode": dataset.metadata["data_mode"],
        }

    @router.get("/customers/{customer_id}/recommendations", tags=["customers"])
    def recommendations(customer_id: str) -> dict[str, Any]:
        c = customer_or_404(customer_id)
        return {
            "customer_id": customer_id,
            "items": intel.recommend(c, risk_info(c)),
            "data_mode": dataset.metadata["data_mode"],
        }

    @router.get("/priorities", tags=["actions"])
    def priorities(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict[str, Any]:
        scored = []
        for c in dataset.customers:
            risk = risk_info(c)
            scored.append(
                intel.priority_score(c, risk["score"] if risk else None)
                | {"governorate": c["governorate"], "product": c["product"]}
            )
        scored.sort(key=lambda s: (-s["priority_score"], s["customer_id"]))
        return {
            "weights": intel.PRIORITY_WEIGHTS,
            "caps": intel.PRIORITY_CAPS,
            "method": "Weighted sum of normalised factors; missing factors are re-weighted.",
            "items": scored[:limit],
        }

    # ---- actions --------------------------------------------------------------------------
    @router.get("/internal-actions", tags=["actions"])
    def list_actions(status: str | None = None, customer_id: str | None = None) -> dict[str, Any]:
        return {"items": actions.list(status, customer_id), "internal_only": True}

    @router.post("/internal-actions", tags=["actions"], status_code=201)
    def create_action(body: ActionCreate) -> dict[str, Any]:
        if not body.confirm:
            raise HTTPException(409, "Explicit confirmation required (confirm=true).")
        if body.scope == "customer" and body.customer_id:
            customer_or_404(body.customer_id)
        data = body.model_dump(exclude={"confirm"})
        data["data_mode"] = dataset.metadata["data_mode"]
        return actions.create(data, actor="analyst")

    @router.patch("/internal-actions/{action_id}", tags=["actions"])
    def patch_action(action_id: str, body: ActionPatch) -> dict[str, Any]:
        if not body.confirm:
            raise HTTPException(409, "Explicit confirmation required (confirm=true).")
        try:
            return actions.transition(action_id, body.status, "analyst", body.note, body.owner)
        except KeyError:
            raise HTTPException(404, f"Action {action_id} was not found.") from None
        except ActionError as exc:
            raise HTTPException(409, str(exc)) from None

    @router.post("/copilot/chat", tags=["copilot"])
    def copilot_chat(body: CopilotRequest) -> dict[str, Any]:
        return copilot.chat(body.message, body.history, body.confirm_proposal_id)

    return router


__all__ = ["ModelError", "create_ml_router"]
