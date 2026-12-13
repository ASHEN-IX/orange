from __future__ import annotations

from typing import Literal

CXIClassification = Literal[
    "Very good",
    "Satisfactory",
    "Degraded",
    "Severely degraded",
    "Critical",
    "Unscored",
]


def calculate_cxi(
    behavior_score: float | None,
    qos_score: float | None,
    qoe_score: float | None,
) -> float | None:
    components = (behavior_score, qos_score, qoe_score)
    if any(score is None for score in components):
        return None
    behavior, qos, qoe = (float(score) for score in components if score is not None)
    return 0.4 * behavior + 0.2 * qos + 0.4 * qoe


def classify_cxi(score: float | None) -> CXIClassification:
    if score is None:
        return "Unscored"
    if not 0 <= score <= 100:
        raise ValueError("CXI score must be between 0 and 100.")
    if score >= 90:
        return "Very good"
    if score >= 80:
        return "Satisfactory"
    if score >= 65:
        return "Degraded"
    if score >= 50:
        return "Severely degraded"
    return "Critical"
