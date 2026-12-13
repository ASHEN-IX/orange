from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from app.schemas import CXIClassification, Product
from app.services.cxi import calculate_cxi, classify_cxi
from app.settings import Settings

GOVERNORATES = (
    "Ariana",
    "Beja",
    "Ben Arous",
    "Bizerte",
    "Gabes",
    "Gafsa",
    "Jendouba",
    "Kairouan",
    "Kasserine",
    "Kebili",
    "Kef",
    "Mahdia",
    "Manouba",
    "Medenine",
    "Monastir",
    "Nabeul",
    "Sfax",
    "Sidi Bouzid",
    "Siliana",
    "Sousse",
    "Tataouine",
    "Tozeur",
    "Tunis",
    "Zaghouan",
)
PRODUCTS: tuple[Product, ...] = ("Mobile", "Maxbox")
CLASSIFICATIONS: tuple[CXIClassification, ...] = (
    "Very good",
    "Satisfactory",
    "Degraded",
    "Severely degraded",
    "Critical",
    "Unscored",
)
MODEL_VERSION = "cx-pulse-synthetic-rules-v1"
SCHEMA_VERSION = "1.0.0"
INCIDENT_RISK_LOOKBACK_DAYS = 90
OBSERVATION_END = datetime(2026, 12, 1, tzinfo=UTC)
OBSERVATION_START = OBSERVATION_END - timedelta(days=180)
OBSERVATION_MONTHS = tuple(
    OBSERVATION_END - timedelta(days=30 * index) for index in range(5, -1, -1)
)
PROVENANCE = (
    "Deterministic synthetic demonstration records generated locally from the configured seed; "
    "no production data, real customer names, or external data sources are used."
)
_REGION_CENTERS = (
    (36.8, 10.2),
    (36.7, 9.2),
    (36.7, 10.2),
    (37.3, 9.9),
    (33.9, 10.1),
    (34.4, 8.8),
    (36.5, 8.8),
    (35.7, 10.1),
    (35.2, 8.8),
    (33.7, 8.9),
    (36.2, 8.7),
    (35.5, 11.1),
    (36.8, 10.1),
    (33.3, 10.5),
    (35.8, 10.8),
    (36.5, 10.7),
    (34.7, 10.8),
    (35.0, 9.5),
    (36.1, 9.4),
    (35.8, 10.6),
    (32.9, 10.4),
    (33.9, 8.1),
    (36.8, 10.2),
    (36.4, 10.1),
)


@dataclass(frozen=True)
class Dataset:
    customers: tuple[dict[str, Any], ...]
    sites: tuple[dict[str, Any], ...]
    complaints: tuple[dict[str, Any], ...]
    incidents: tuple[dict[str, Any], ...]
    actions: tuple[dict[str, Any], ...]
    network_links: tuple[dict[str, Any], ...]
    metadata: dict[str, Any]


class UnsupportedProviderError(RuntimeError):
    """Raised when an intentionally unimplemented external provider is selected."""


@runtime_checkable
class DataProvider(Protocol):
    def load(self) -> Dataset: ...


class MockDataProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def load(self) -> Dataset:
        return create_synthetic_dataset(self.settings)


class ParquetDataProvider:
    """Extension point reserved for a future approved local Parquet fixture reader."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> Dataset:
        raise UnsupportedProviderError(
            "ParquetDataProvider is not implemented; real-data loading is unsupported "
            "and no synthetic/real-data fallback will be attempted."
        )


def _cxi_components(rng: random.Random) -> tuple[float | None, float | None, float | None]:
    if rng.random() < 0.045:
        missing_component = rng.randrange(3)
    else:
        missing_component = -1
    values = [round(rng.uniform(32, 99), 1) for _ in range(3)]
    if missing_component >= 0:
        values[missing_component] = None  # type: ignore[assignment]
    return values[0], values[1], values[2]


def _experience(behavior: float | None, qos: float | None, qoe: float | None) -> dict[str, Any]:
    score = calculate_cxi(behavior, qos, qoe)
    classification = classify_cxi(score)
    return {
        "behavior_score": behavior,
        "qos_score": qos,
        "qoe_score": qoe,
        "cxi_score": score,
        "cxi_classification": classification,
        "score_status": "scored" if score is not None else "unscored",
    }


def _apply_incident_impact(
    behavior: float | None,
    qos: float | None,
    qoe: float | None,
    incidents: list[dict[str, Any]],
) -> tuple[float | None, float | None, float | None]:
    qos_penalty = sum(item["impact"]["qos_degradation_points"] for item in incidents)
    qoe_penalty = sum(item["impact"]["qoe_degradation_points"] for item in incidents)
    return (
        behavior,
        max(0.0, qos - qos_penalty) if qos is not None else None,
        max(0.0, qoe - qoe_penalty) if qoe is not None else None,
    )


def _make_churn_prediction(
    rng: random.Random,
    settings: Settings,
    usage_change: float,
    complaint_count: int,
    network_incident_count: int,
) -> dict[str, Any]:
    base_probability = (
        0.12
        + max(0, usage_change) * 0.0038
        + min(complaint_count, 4) * 0.075
        + min(network_incident_count, 3) * 0.055
        + rng.uniform(0, 0.14)
    )
    probability = round(
        min(
            0.98,
            1 - (1 - min(0.98, base_probability)) ** (settings.churn_prediction_horizon_days / 90),
        ),
        3,
    )
    threshold = settings.churn_high_risk_threshold
    if probability >= threshold:
        tier = "high"
    elif probability >= threshold * 0.65:
        tier = "moderate"
    else:
        tier = "low"
    factors = [
        {
            "feature": "usage_change_pct",
            "contribution": round(min(0.8, max(-0.3, usage_change / 100)), 3),
            "direction": "increases_risk" if usage_change > 0 else "decreases_risk",
        },
        {
            "feature": "complaint_volume",
            "contribution": round(min(0.8, complaint_count * 0.12), 3),
            "direction": "increases_risk" if complaint_count else "neutral",
        },
        {
            "feature": "network_incidents",
            "contribution": round(min(0.8, network_incident_count * 0.12), 3),
            "direction": "increases_risk" if network_incident_count else "neutral",
        },
    ]
    return {
        "probability": probability,
        "risk_tier": tier,
        "high_risk": probability >= threshold,
        "prediction_horizon_days": settings.churn_prediction_horizon_days,
        "feature_attributions": factors,
    }


def _make_sites(rng: random.Random) -> list[dict[str, Any]]:
    sites = []
    for region_index, governorate in enumerate(GOVERNORATES):
        center_lat, center_lon = _REGION_CENTERS[region_index]
        for local_index in range(2):
            number = region_index * 2 + local_index + 1
            site_id = f"SITE-{number:03d}"
            status = "operational"
            cells = [
                {
                    "cell_id": f"{site_id}-CELL-{cell_index}",
                    "technology": "4G" if cell_index == 1 else ("5G" if number % 3 == 0 else "4G"),
                    "status": status if cell_index == 1 else "operational",
                    "customer_count": 0,
                }
                for cell_index in (1, 2)
            ]
            sites.append(
                {
                    "site_id": site_id,
                    "governorate": governorate,
                    "latitude": round(center_lat + rng.uniform(-0.12, 0.12), 5),
                    "longitude": round(center_lon + rng.uniform(-0.12, 0.12), 5),
                    "status": status,
                    "customer_count": 0,
                    "cxi_average": None,
                    "incident_count": 0,
                    "cells": cells,
                }
            )
    return sites


def create_synthetic_dataset(settings: Settings) -> Dataset:
    if settings.data_mode != "synthetic":
        raise RuntimeError("Only synthetic data mode is available.")
    rng = random.Random(settings.synthetic_seed)
    sites = _make_sites(rng)
    site_by_id = {site["site_id"]: site for site in sites}
    customers: list[dict[str, Any]] = []
    complaints: list[dict[str, Any]] = []
    incidents: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    incidents_by_customer: dict[str, list[dict[str, Any]]] = defaultdict(list)
    severity_impact = {
        "minor": (4.0, 3.0),
        "major": (10.0, 7.0),
        "critical": (22.0, 16.0),
    }

    for index in range(72):
        customer_index = (index * 13 + 19) % 1_000
        customer_id = f"CUST-{customer_index + 1:06d}"
        region_index = customer_index % len(GOVERNORATES)
        site_number = region_index * 2 + ((customer_index // len(GOVERNORATES)) % 2) + 1
        site_id = f"SITE-{site_number:03d}"
        started = OBSERVATION_END - timedelta(days=rng.randint(1, 170), hours=rng.randint(0, 23))
        is_open = index % 8 == 0
        severity = rng.choice(("minor", "major", "critical"))
        affected_index = (
            len(OBSERVATION_MONTHS) - 1
            if is_open
            else min(
                range(len(OBSERVATION_MONTHS)),
                key=lambda month_index: abs(
                    (OBSERVATION_MONTHS[month_index] - started).total_seconds()
                ),
            )
        )
        qos_impact, qoe_impact = severity_impact[severity]
        incident = {
            "incident_id": f"INC-{index + 1:04d}",
            "site_id": site_id,
            "customer_id": customer_id,
            "category": rng.choice(("capacity", "power", "backhaul", "radio")),
            "severity": severity,
            "status": "open" if is_open else "resolved",
            "started_at": started,
            "resolved_at": (None if is_open else started + timedelta(hours=rng.randint(1, 48))),
            "impact": {
                "affected_observation_at": OBSERVATION_MONTHS[affected_index],
                "qos_degradation_points": qos_impact,
                "qoe_degradation_points": qoe_impact,
            },
        }
        incidents.append(incident)
        incidents_by_customer[customer_id].append(incident)

    for index in range(1_000):
        customer_id = f"CUST-{index + 1:06d}"
        region_index = index % len(GOVERNORATES)
        site_number = region_index * 2 + ((index // len(GOVERNORATES)) % 2) + 1
        site = site_by_id[f"SITE-{site_number:03d}"]
        product = PRODUCTS[(index // len(GOVERNORATES)) % len(PRODUCTS)]

        monthly_complaints = 1 if rng.random() < 0.16 else 0
        for _ in range(3):
            if rng.random() < 0.035:
                complaint_id = f"COMP-{len(complaints) + 1:05d}"
                complaints.append(
                    {
                        "complaint_id": complaint_id,
                        "customer_id": customer_id,
                        "site_id": site["site_id"],
                        "category": rng.choice(
                            ("coverage", "billing", "data_speed", "voice_quality")
                        ),
                        "status": rng.choice(("open", "in_progress", "resolved")),
                        "created_at": OBSERVATION_END - timedelta(days=rng.randint(1, 175)),
                    }
                )
                monthly_complaints += 1

        usage_change = round(rng.uniform(-25, 65), 1)
        linked_incidents = incidents_by_customer[customer_id]
        churn_incidents = [
            incident
            for incident in linked_incidents
            if incident["status"] == "open"
            or incident["started_at"]
            >= OBSERVATION_END - timedelta(days=INCIDENT_RISK_LOOKBACK_DAYS)
        ]
        impacts_by_month: dict[datetime, list[dict[str, Any]]] = defaultdict(list)
        for incident in linked_incidents:
            impacts_by_month[incident["impact"]["affected_observation_at"]].append(incident)
        history = []
        indicators = []
        for observed_at in OBSERVATION_MONTHS:
            scores = _apply_incident_impact(
                *_cxi_components(rng),
                impacts_by_month.get(observed_at, []),
            )
            prior_experience = _experience(*scores)
            qos_penalty = sum(
                item["impact"]["qos_degradation_points"]
                for item in impacts_by_month.get(observed_at, [])
            )
            history.append(
                {
                    "observed_at": observed_at,
                    "cxi_score": prior_experience["cxi_score"],
                    "cxi_classification": prior_experience["cxi_classification"],
                    "score_status": prior_experience["score_status"],
                }
            )
            indicators.append(
                {
                    "observed_at": observed_at,
                    "behavior_score": scores[0],
                    "qos_score": scores[1],
                    "qoe_score": scores[2],
                    "call_drop_rate": round(
                        min(0.99, rng.uniform(0, 0.08) + qos_penalty / 1_000), 4
                    ),
                    "median_downlink_mbps": round(
                        max(0.1, rng.uniform(4, 140) - qos_penalty / 4), 1
                    ),
                    "latency_ms": round(rng.uniform(16, 160) + qos_penalty * 1.5, 1),
                }
            )
        current_indicators = indicators[-1]
        customer = {
            "customer_id": customer_id,
            "product": product,
            "governorate": GOVERNORATES[region_index],
            "site_id": site["site_id"],
            "experience": _experience(
                current_indicators["behavior_score"],
                current_indicators["qos_score"],
                current_indicators["qoe_score"],
            ),
            "churn_prediction": _make_churn_prediction(
                rng,
                settings,
                usage_change,
                monthly_complaints,
                len(churn_incidents),
            ),
            "observed_at": OBSERVATION_END,
            "indicators": indicators,
            "experience_history": history,
            "complaints": [],
            "incidents": linked_incidents,
        }
        customers.append(customer)
        site["customer_count"] += 1

    for customer in customers:
        matching_complaints = [
            item for item in complaints if item["customer_id"] == customer["customer_id"]
        ]
        customer["complaints"] = matching_complaints

    for site in sites:
        site_incidents = [item for item in incidents if item["site_id"] == site["site_id"]]
        site["incident_count"] = len(site_incidents)
        open_incidents = [item for item in site_incidents if item["status"] == "open"]
        if any(item["severity"] == "critical" for item in open_incidents):
            site["status"] = "outage"
        elif open_incidents:
            site["status"] = "degraded"
        if site["status"] != "operational":
            site["cells"][0]["status"] = site["status"]

        site_customers = [item for item in customers if item["site_id"] == site["site_id"]]
        scores = [
            item["experience"]["cxi_score"]
            for item in site_customers
            if item["experience"]["cxi_score"] is not None
        ]
        site["cxi_average"] = round(sum(scores) / len(scores), 1) if scores else None
        for cell_index, cell in enumerate(site["cells"]):
            cell["customer_count"] = site["customer_count"] // 2 + (
                1 if cell_index < site["customer_count"] % 2 else 0
            )

    for customer in customers:
        prediction = customer["churn_prediction"]
        experience = customer["experience"]
        if prediction["high_risk"]:
            actions.append(
                {
                    "action_id": f"ACT-{len(actions) + 1:05d}",
                    "scope": "customer",
                    "customer_id": customer["customer_id"],
                    "site_id": customer["site_id"],
                    "governorate": customer["governorate"],
                    "product": customer["product"],
                    "title": "Proactive customer retention outreach",
                    "rationale": (
                        "Synthetic churn factors indicate elevated risk; review "
                        "recent usage and service signals."
                    ),
                    "priority": "high",
                    "expected_cxi_impact": 4.0,
                    "status": "recommended",
                    "generated_at": OBSERVATION_END,
                    "model_version": MODEL_VERSION,
                }
            )
        elif experience["cxi_classification"] in {"Critical", "Severely degraded"}:
            actions.append(
                {
                    "action_id": f"ACT-{len(actions) + 1:05d}",
                    "scope": "customer",
                    "customer_id": customer["customer_id"],
                    "site_id": customer["site_id"],
                    "governorate": customer["governorate"],
                    "product": customer["product"],
                    "title": "Review poor experience signals",
                    "rationale": (
                        "Synthetic behavior, QoS, and QoE observations indicate a low CXI."
                    ),
                    "priority": "medium",
                    "expected_cxi_impact": 5.0,
                    "status": "recommended",
                    "generated_at": OBSERVATION_END,
                    "model_version": MODEL_VERSION,
                }
            )
    for site in sites:
        if site["incident_count"]:
            actions.append(
                {
                    "action_id": f"ACT-{len(actions) + 1:05d}",
                    "scope": "site",
                    "customer_id": None,
                    "site_id": site["site_id"],
                    "governorate": site["governorate"],
                    "product": None,
                    "title": "Review network site incidents",
                    "rationale": "One or more synthetic incidents are associated with this site.",
                    "priority": "high" if site["status"] == "degraded" else "medium",
                    "expected_cxi_impact": 6.0,
                    "status": "recommended",
                    "generated_at": OBSERVATION_END,
                    "model_version": MODEL_VERSION,
                }
            )

    network_links = []
    for region_index in range(len(GOVERNORATES)):
        first_id = f"SITE-{region_index * 2 + 1:03d}"
        second_id = f"SITE-{region_index * 2 + 2:03d}"
        network_links.append(
            {
                "source_site_id": first_id,
                "target_site_id": second_id,
                "status": (
                    "degraded"
                    if site_by_id[first_id]["status"] != "operational"
                    or site_by_id[second_id]["status"] != "operational"
                    else "operational"
                ),
            }
        )

    return Dataset(
        customers=tuple(customers),
        sites=tuple(sites),
        complaints=tuple(complaints),
        incidents=tuple(incidents),
        actions=tuple(actions),
        network_links=tuple(network_links),
        metadata={
            "data_mode": "synthetic",
            "provenance": PROVENANCE,
            "evaluation_timestamp": OBSERVATION_END,
            "observation_period_start": OBSERVATION_START,
            "observation_period_end": OBSERVATION_END,
            "model_version": MODEL_VERSION,
            "schema_version": SCHEMA_VERSION,
            "synthetic_seed": settings.synthetic_seed,
        },
    )


def get_dataset(settings: Settings) -> Dataset:
    if settings.data_mode != "synthetic":
        raise RuntimeError("Only synthetic data mode is available; real-data fallback is disabled.")
    provider = MockDataProvider(settings)
    return provider.load()
