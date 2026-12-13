"""Customer intelligence: explanations, evidence-based recommendations, transparent priorities.

Everything here is a deterministic function of backend data. Observed indicators and model
attribution are kept strictly separate: indicators are measurements; attribution is only ever
reported if the active model provides it.
"""

from __future__ import annotations

from typing import Any

CX_WEIGHTS = {"behavior_score": 0.40, "qos_score": 0.20, "qoe_score": 0.40}
CX_LABELS = {"behavior_score": "Behavior", "qos_score": "QoS", "qoe_score": "QoE"}
PRIORITY_WEIGHTS = {
    "churn_risk": 0.35,
    "experience_gap": 0.35,
    "complaints": 0.15,
    "incidents": 0.15,
}
PRIORITY_CAPS = {"complaints": 4, "incidents": 3}


def cx_decomposition(experience: dict[str, Any]) -> dict[str, Any]:
    parts, missing = [], []
    for key, weight in CX_WEIGHTS.items():
        value = experience.get(key)
        if value is None:
            missing.append(CX_LABELS[key])
        parts.append(
            {
                "component": CX_LABELS[key],
                "field": key,
                "score": value,
                "weight": weight,
                "points": None if value is None else round(weight * value, 3),
                "points_lost": None if value is None else round(weight * (100 - value), 3),
            }
        )
    scored = experience.get("cxi_score") is not None
    present = [p for p in parts if p["points_lost"] is not None]
    weakest = max(present, key=lambda p: p["points_lost"])["component"] if present else None
    return {
        "formula": "CX = 0.40*Behavior + 0.20*QoS + 0.40*QoE",
        "cxi_score": experience.get("cxi_score"),
        "classification": experience.get("cxi_classification"),
        "status": "scored" if scored else "unscored",
        "missing_components": missing,
        "components": parts,
        "largest_loss_component": weakest,
    }


def observed_indicators(customer: dict[str, Any]) -> list[dict[str, Any]]:
    last = customer["indicators"][-1]
    rows = [
        ("call_drop_rate", "Call drop rate", last["call_drop_rate"], "ratio", 0.05, 0.10, True),
        (
            "median_downlink_mbps",
            "Median downlink",
            last["median_downlink_mbps"],
            "Mbps",
            25,
            10,
            False,
        ),
        ("latency_ms", "Latency", last["latency_ms"], "ms", 80, 120, True),
    ]
    out = []
    for field, label, value, unit, watch, poor, higher_bad in rows:
        if higher_bad:
            status = "poor" if value >= poor else "watch" if value >= watch else "good"
        else:
            status = "poor" if value <= poor else "watch" if value <= watch else "good"
        out.append(
            {
                "indicator": field,
                "label": label,
                "value": value,
                "unit": unit,
                "status": status,
                "thresholds": {"watch": watch, "poor": poor},
                "kind": "observed",
            }
        )
    open_inc = [i for i in customer["incidents"] if i["status"] == "open"]
    out.append(
        {
            "indicator": "complaints_total",
            "label": "Complaints on record",
            "value": len(customer["complaints"]),
            "unit": "count",
            "kind": "observed",
            "status": "poor"
            if len(customer["complaints"]) >= 3
            else "watch"
            if customer["complaints"]
            else "good",
        }
    )
    out.append(
        {
            "indicator": "open_incidents",
            "label": "Open linked incidents",
            "value": len(open_inc),
            "unit": "count",
            "kind": "observed",
            "status": "poor" if open_inc else "good",
        }
    )
    return out


def model_attribution(customer: dict[str, Any], churn_source: str) -> dict[str, Any]:
    if churn_source == "synthetic":
        return {
            "available": True,
            "kind": "synthetic_rule_contribution",
            "note": "Contributions of the synthetic demonstration rules, not a trained model.",
            "items": customer["churn_prediction"]["feature_attributions"],
        }
    return {
        "available": False,
        "kind": "none",
        "note": "The active churn model does not export per-customer attribution; "
        "observed indicators are shown separately and are NOT model attribution.",
        "items": [],
    }


def explain_customer(customer: dict[str, Any], churn_source: str) -> dict[str, Any]:
    return {
        "customer_id": customer["customer_id"],
        "experience": cx_decomposition(customer["experience"]),
        "observed_indicators": observed_indicators(customer),
        "model_attribution": model_attribution(customer, churn_source),
    }


def recommend(customer: dict[str, Any], risk: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Rules fire only on recorded evidence; every item lists the evidence that triggered it."""
    exp = customer["experience"]
    last = customer["indicators"][-1]
    recs: list[dict[str, Any]] = []

    def add(rule, title, rationale, priority, evidence, comp=None, target=80.0):
        impact = None
        if comp and exp.get(comp) is not None and exp[comp] < target:
            impact = round(CX_WEIGHTS[comp] * (target - exp[comp]), 1)
        recs.append(
            {
                "rule_id": rule,
                "title": title,
                "rationale": rationale,
                "priority": priority,
                "evidence": evidence,
                "estimated_cxi_gain": impact,
                "estimate_note": "Upper-bound if the component reached "
                f"{target:.0f}; rule-based, not causal."
                if impact is not None
                else None,
            }
        )

    if exp.get("behavior_score") is not None and exp["behavior_score"] < 50:
        add(
            "R1_low_behavior",
            "Review usage decline and re-engage",
            "Behavior score is low, indicating reduced or irregular usage.",
            "medium",
            [{"field": "behavior_score", "value": exp["behavior_score"], "threshold": "< 50"}],
            "behavior_score",
        )
    open_inc = [i for i in customer["incidents"] if i["status"] == "open"]
    if open_inc or (exp.get("qos_score") is not None and exp["qos_score"] < 65):
        ev = (
            [{"field": "open_incidents", "value": len(open_inc), "threshold": ">= 1"}]
            if open_inc
            else [{"field": "qos_score", "value": exp["qos_score"], "threshold": "< 65"}]
        )
        add(
            "R2_network_followup",
            f"Follow up network quality at {customer['site_id']}",
            "Network-side evidence is linked to this customer's site.",
            "high" if open_inc else "medium",
            ev,
            "qos_score",
        )
    if exp.get("qoe_score") is not None and exp["qoe_score"] < 60:
        worst = (
            "latency"
            if last["latency_ms"] >= 120
            else "call drops"
            if last["call_drop_rate"] >= 0.10
            else "throughput"
        )
        add(
            "R3_low_qoe",
            f"Investigate QoE degradation (primary signal: {worst})",
            "Perceived experience is poor; the weakest measured indicator is named.",
            "high",
            [
                {"field": "qoe_score", "value": exp["qoe_score"], "threshold": "< 60"},
                {"field": "latency_ms", "value": last["latency_ms"]},
                {"field": "call_drop_rate", "value": last["call_drop_rate"]},
            ],
            "qoe_score",
        )
    cats: dict[str, int] = {}
    for c in customer["complaints"]:
        cats[c["category"]] = cats.get(c["category"], 0) + 1
    recurring = {k: v for k, v in cats.items() if v >= 2}
    if recurring:
        add(
            "R4_recurring_complaint",
            "Escalate recurring complaint category",
            "The same complaint category recurs for this customer.",
            "high",
            [
                {"field": f"complaints[{k}]", "value": v, "threshold": ">= 2"}
                for k, v in recurring.items()
            ],
        )
    if risk and risk.get("high_risk"):
        add(
            "R5_churn_risk",
            "Proactive retention review (internal)",
            f"Churn score ranks in the high-risk band ({risk['source']}).",
            "high",
            [{"field": "churn_score", "value": risk["score"], "threshold": risk["threshold"]}],
        )
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(recs, key=lambda r: order[r["priority"]])


def priority_score(customer: dict[str, Any], risk_value: float | None) -> dict[str, Any]:
    exp = customer["experience"]
    gap = None if exp.get("cxi_score") is None else (100 - exp["cxi_score"]) / 100
    parts = {
        "churn_risk": risk_value,
        "experience_gap": gap,
        "complaints": min(len(customer["complaints"]), PRIORITY_CAPS["complaints"])
        / PRIORITY_CAPS["complaints"],
        "incidents": min(
            len([i for i in customer["incidents"] if i["status"] == "open"]),
            PRIORITY_CAPS["incidents"],
        )
        / PRIORITY_CAPS["incidents"],
    }
    present = {k: v for k, v in parts.items() if v is not None}
    wsum = sum(PRIORITY_WEIGHTS[k] for k in present)
    contributions = [
        {
            "factor": k,
            "normalized": round(v, 4),
            "weight": PRIORITY_WEIGHTS[k],
            "effective_weight": round(PRIORITY_WEIGHTS[k] / wsum, 4),
            "points": round(100 * v * PRIORITY_WEIGHTS[k] / wsum, 2),
        }
        for k, v in present.items()
    ]
    return {
        "customer_id": customer["customer_id"],
        "priority_score": round(sum(c["points"] for c in contributions), 2),
        "contributions": contributions,
        "missing_factors": [k for k, v in parts.items() if v is None],
    }
