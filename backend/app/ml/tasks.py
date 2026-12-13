"""Task specifications, preprocessing, and output interpretation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.ml.errors import InvalidInputError, InvalidOutputError
from app.ml.manifest import ModelManifest
from app.ml.providers import NUMPY_DTYPES, InferenceResult

SYNTHETIC_MODEL_VERSION = "synthetic-demo-v1"


@dataclass(frozen=True)
class TaskSpec:
    """What the platform expects of a task, independent of any delivered model."""

    task_id: str
    title: str
    competition_task: str
    feature_names: tuple[str, ...]
    output_kind: str  # binary | multiclass | formula | test


CHURN_FEATURES = (
    "usage_change_pct",
    "complaint_count_90d",
    "incident_count_90d",
    "cxi_score",
    "qos_score",
)
CONTACT_FEATURES = (
    "contact_hour",
    "contact_duration_s",
    "prior_contacts_30d",
    "tenure_months",
    "open_incidents",
    "product_code",
)
SYNTHETIC_CONTACT_CLASSES = {str(i): f"Typology {i}" for i in range(5)}
TASK_SPECS: dict[str, TaskSpec] = {
    "churn_prediction": TaskSpec(
        "churn_prediction", "Churn prediction", "T1", CHURN_FEATURES, "binary"
    ),
    "contact_typology": TaskSpec(
        "contact_typology", "CRM contact typology", "T2", CONTACT_FEATURES, "multiclass"
    ),
    "qoe_scoring": TaskSpec("qoe_scoring", "QoE scoring", "T3", (), "formula"),
    "integration_test": TaskSpec(
        "integration_test",
        "Triton integration test model",
        "TEST",
        ("f0", "f1", "f2", "f3"),
        "test",
    ),
}


def synthetic_weights(task_id: str) -> np.ndarray:
    if task_id == "churn_prediction":
        # logit = intercept folded in through a constant-free linear form centred on typical values.
        return np.array([0.012, 0.35, 0.30, -0.025, -0.010], dtype=np.float64)
    rng = np.random.RandomState(7)
    scales = np.array([24.0, 600.0, 5.0, 120.0, 4.0, 1.0])
    return rng.normal(0, 1.0, size=(6, 5)) / scales[:, None]


def to_feature_vector(
    feature_names: tuple[str, ...] | list[str],
    values: dict[str, Any],
    datatype: str = "FP32",
) -> np.ndarray:
    """Order and validate raw values; missing or non-finite values are rejected."""
    unknown = sorted(set(values) - set(feature_names))
    if unknown:
        raise InvalidInputError(f"Unknown features: {', '.join(unknown)}.")
    missing = [name for name in feature_names if name not in values or values[name] is None]
    if missing:
        raise InvalidInputError(f"Missing required features: {', '.join(missing)}.")
    row: list[float] = []
    for name in feature_names:
        value = values[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InvalidInputError(f"Feature '{name}' must be a number.")
        if not math.isfinite(float(value)):
            raise InvalidInputError(f"Feature '{name}' must be finite.")
        row.append(float(value))
    dtype = NUMPY_DTYPES.get(datatype, np.float32)
    return np.asarray([row], dtype=dtype)


def score_semantics(manifest: ModelManifest | None, tensor_semantics: str | None) -> dict[str, Any]:
    """Honest score labelling: only calibrated scores may be called probabilities."""
    if manifest is None:
        return {
            "score_type": "synthetic_score",
            "calibrated": False,
            "label": "Synthetic demonstration score (not a calibrated probability)",
        }
    if tensor_semantics == "probability" and manifest.calibrated:
        return {
            "score_type": "calibrated_probability",
            "calibrated": True,
            "label": "Calibrated churn probability",
        }
    if tensor_semantics == "logits":
        return {"score_type": "logit", "calibrated": False, "label": "Model logit (uncalibrated)"}
    return {
        "score_type": "uncalibrated_score",
        "calibrated": False,
        "label": "Churn score (uncalibrated; use for ranking, not as a probability)",
    }


def interpret_churn(
    result: InferenceResult, manifest: ModelManifest | None, row: int = 0
) -> dict[str, Any]:
    tensor = None
    semantics = None
    if manifest is not None:
        for spec in manifest.outputs:
            if spec.semantics in ("score", "probability", "logits", None):
                tensor, semantics = spec.name, spec.semantics
                break
    else:
        tensor = "score"
    array = result.outputs.get(tensor or "")
    if array is None:
        raise InvalidOutputError("The churn model returned no score tensor.")
    value = float(
        np.asarray(array).reshape(array.shape[0], -1)[row, -1] if array.ndim > 1 else array[row]
    )
    return {"score": value, **score_semantics(manifest, semantics)}


def interpret_typology(
    result: InferenceResult, manifest: ModelManifest | None, row: int = 0, top_k: int = 3
) -> dict[str, Any]:
    mapping = (
        dict(manifest.class_mapping)
        if manifest and manifest.class_mapping
        else dict(SYNTHETIC_CONTACT_CLASSES)
    )
    probabilities = None
    class_index = None
    if manifest is not None:
        for spec in manifest.outputs:
            if spec.semantics == "class_probabilities":
                probabilities = result.outputs[spec.name][row]
            elif spec.semantics == "class_index":
                class_index = int(np.asarray(result.outputs[spec.name]).reshape(-1)[row])
    else:
        probabilities = result.outputs["class_probabilities"][row]
    if probabilities is not None:
        order = np.argsort(-probabilities)
        top = int(order[0])
        alternatives = [
            {
                "class_id": str(i),
                "label": mapping.get(str(i), f"Class {i}"),
                "probability": float(probabilities[i]),
            }
            for i in order[1:top_k]
        ]
        return {
            "predicted_class_id": str(top),
            "predicted_label": mapping.get(str(top), f"Class {top}"),
            "confidence": float(probabilities[top]),
            "confidence_supported": True,
            "confidence_note": "Model class probability; not independently calibrated.",
            "alternatives": alternatives,
        }
    if class_index is None:
        raise InvalidOutputError(
            "The typology model returned neither class probabilities nor a class index."
        )
    return {
        "predicted_class_id": str(class_index),
        "predicted_label": mapping.get(str(class_index), f"Class {class_index}"),
        "confidence": None,
        "confidence_supported": False,
        "confidence_note": "This model exposes a class index only; confidence is not supported.",
        "alternatives": [],
    }
