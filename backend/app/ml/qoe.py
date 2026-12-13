"""Configurable, explainable QoE (T3) formula engine.

QoE is a 0-100 quality-of-experience score computed from network/usage indicators.
It is NOT the CX index (CX = 0.40*Behavior + 0.20*QoS + 0.40*QoE) although it feeds it.
The default formula is PROVISIONAL (placeholder weights, not fitted to November churn);
the formula is data (JSON), so a fitted formula can be dropped in without code changes.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.ml.errors import InvalidInputError, ManifestError


class QoEComponent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    label: str
    source_field: str
    unit: str = ""
    weight: float = Field(gt=0)
    direction: Literal["higher_is_better", "lower_is_better"]
    # Normalization: linear map of [worst, best] onto [0, 100], clipped.
    worst: float
    best: float

    @model_validator(mode="after")
    def distinct_bounds(self) -> QoEComponent:
        if self.worst == self.best:
            raise ValueError("worst and best must differ.")
        ok = (self.best > self.worst) == (self.direction == "higher_is_better")
        if not ok:
            raise ValueError(f"{self.name}: bounds contradict direction {self.direction}.")
        return self


class QoEFormula(BaseModel):
    model_config = ConfigDict(extra="forbid")
    formula_id: str
    version: str
    provisional: bool = True
    description: str = ""
    missing_policy: Literal["renormalize", "unscored"] = "renormalize"
    min_weight_coverage: float = Field(default=0.5, gt=0, le=1)
    components: list[QoEComponent] = Field(min_length=1)

    @model_validator(mode="after")
    def unique(self) -> QoEFormula:
        names = [c.name for c in self.components]
        if len(set(names)) != len(names):
            raise ValueError("Component names must be unique.")
        return self


DEFAULT_FORMULA = QoEFormula(
    formula_id="qoe_provisional",
    version="0.1.0-provisional",
    provisional=True,
    description=(
        "Placeholder weighted-linear QoE. Weights and bounds are NOT fitted to churn; "
        "replace with the T3 formula once validated against November churn."
    ),
    components=[
        QoEComponent(
            name="downlink",
            label="Median downlink",
            source_field="median_downlink_mbps",
            unit="Mbps",
            weight=0.35,
            direction="higher_is_better",
            worst=1,
            best=50,
        ),
        QoEComponent(
            name="latency",
            label="Latency",
            source_field="latency_ms",
            unit="ms",
            weight=0.30,
            direction="lower_is_better",
            worst=200,
            best=20,
        ),
        QoEComponent(
            name="call_drops",
            label="Call drop rate",
            source_field="call_drop_rate",
            unit="ratio",
            weight=0.35,
            direction="lower_is_better",
            worst=0.15,
            best=0.0,
        ),
    ],
)


def load_formula(path: str | Path | None) -> QoEFormula:
    if path is None:
        return DEFAULT_FORMULA
    try:
        return QoEFormula.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise ManifestError(f"Invalid QoE formula file '{path}': {exc}") from exc


def _normalize(component: QoEComponent, value: float) -> float:
    span = component.best - component.worst
    return float(min(100.0, max(0.0, (value - component.worst) / span * 100.0)))


def score_qoe(formula: QoEFormula, values: Mapping[str, Any]) -> dict[str, Any]:
    """Score one entity. Unknown fields are ignored; invalid values are rejected;
    missing values follow the formula's explicit missing_policy."""
    contributions: list[dict[str, Any]] = []
    present_weight = 0.0
    total_weight = sum(c.weight for c in formula.components)
    raw_sum = 0.0
    missing: list[str] = []
    for comp in formula.components:
        raw = values.get(comp.source_field)
        if raw is None:
            missing.append(comp.name)
            contributions.append(
                {
                    "component": comp.name,
                    "label": comp.label,
                    "status": "missing",
                    "value": None,
                    "unit": comp.unit,
                    "normalized": None,
                    "weight": comp.weight,
                    "points": None,
                }
            )
            continue
        if isinstance(raw, bool) or not isinstance(raw, int | float) or not math.isfinite(raw):
            raise InvalidInputError(f"{comp.source_field} must be a finite number, got {raw!r}.")
        norm = _normalize(comp, float(raw))
        present_weight += comp.weight
        raw_sum += comp.weight * norm
        contributions.append(
            {
                "component": comp.name,
                "label": comp.label,
                "status": "observed",
                "value": float(raw),
                "unit": comp.unit,
                "normalized": round(norm, 2),
                "weight": comp.weight,
                "points": None,
            }
        )
    coverage = present_weight / total_weight
    scored = present_weight > 0 and coverage >= formula.min_weight_coverage
    if formula.missing_policy == "unscored" and missing:
        scored = False
    score = None
    if scored:
        score = round(raw_sum / present_weight, 4)
        for item in contributions:
            if item["status"] == "observed":
                eff_weight = item["weight"] / present_weight
                item["effective_weight"] = round(eff_weight, 4)
                item["points"] = round(eff_weight * item["normalized"], 3)
    return {
        "score": score,
        "status": "scored" if scored else "unscored",
        "formula_id": formula.formula_id,
        "formula_version": formula.version,
        "provisional": formula.provisional,
        "missing_components": missing,
        "weight_coverage": round(coverage, 4),
        "missing_policy": formula.missing_policy,
        "contributions": contributions,
    }


def _rank(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values), dtype=float)
    sorted_vals = values[order]
    i = 0
    while i < len(values):
        j = i
        while j + 1 < len(values) and sorted_vals[j + 1] == sorted_vals[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def _pearson(x: np.ndarray, y: np.ndarray) -> float | None:
    if x.std() == 0 or y.std() == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def correlation_report(scores: Sequence[float], churn: Sequence[float]) -> dict[str, Any]:
    """Competition-style evaluation: Pearson and Spearman of QoE vs churn, sign-flipped
    (a better QoE should mean less churn, so -corr is the reported quantity)."""
    x = np.asarray(scores, dtype=float)
    y = np.asarray(churn, dtype=float)
    if x.shape != y.shape or x.ndim != 1:
        raise InvalidInputError("scores and churn labels must be 1-D and equally long.")
    if len(x) < 3 or not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise InvalidInputError("Need >= 3 finite pairs to compute correlations.")
    pearson = _pearson(x, y)
    spearman = _pearson(_rank(x), _rank(y))
    return {
        "n": int(len(x)),
        "pearson_raw": pearson,
        "spearman_raw": spearman,
        "pearson_sign_flipped": None if pearson is None else -pearson,
        "spearman_sign_flipped": None if spearman is None else -spearman,
        "note": "Sign-flipped so that higher is better; supplied labels only, not computed here.",
    }
