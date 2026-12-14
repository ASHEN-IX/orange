"""Online path: one entity's features -> validate -> infer -> interpret -> provenance."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from app.ml.errors import InvalidInputError, ModelUnavailableError
from app.ml.registry import ModelRegistry, TaskRuntime
from app.ml.tasks import (
    interpret_churn,
    interpret_typology,
    to_feature_vector,
)
from app.settings import Settings


def churn_features_from_customer(customer: dict[str, Any]) -> dict[str, float | None]:
    """Derive the T1 feature vector from a dataset customer (synthetic mode only).

    usage_change_pct is a proxy: relative change in the behavior score between the two most
    recent observations (the synthetic dataset has no raw usage series)."""
    indicators = customer["indicators"]
    exp = customer["experience"]
    usage = None
    if len(indicators) >= 2:
        prev, last = indicators[-2]["behavior_score"], indicators[-1]["behavior_score"]
        if prev and last is not None:
            usage = round((prev - last) / prev * 100.0, 3)  # positive = usage decline
    return {
        "usage_change_pct": usage,
        "complaint_count_90d": float(len(customer["complaints"])),
        "incident_count_90d": float(len(customer["incidents"])),
        "cxi_score": exp["cxi_score"],
        "qos_score": exp["qos_score"],
    }


class FeatureStore:
    """Read-only access to versioned feature Parquet files (never loaded whole)."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def path(self, task_id: str) -> Path:
        return self.root / task_id / "features.parquet"

    def meta(self, task_id: str) -> dict[str, Any] | None:
        meta_path = self.path(task_id).with_suffix(".meta.json")
        if not meta_path.exists():
            return None
        return json.loads(meta_path.read_text(encoding="utf-8"))

    def lookup(self, task_id: str, entity_id: str) -> dict[str, Any] | None:
        path = self.path(task_id)
        if not path.exists():
            raise ModelUnavailableError(
                f"No feature dataset for {task_id} at {path}. Real-model online lookup "
                "requires a published feature dataset; no synthetic fallback is used."
            )
        con = duckdb.connect(":memory:")
        try:
            cur = con.execute(
                "SELECT * FROM read_parquet(?) WHERE entity_id = ? LIMIT 1", [str(path), entity_id]
            )
            row = cur.fetchone()
            if row is None:
                return None
            return dict(zip([d[0] for d in cur.description], row, strict=True))
        finally:
            con.close()


class OnlineInference:
    def __init__(self, registry: ModelRegistry, settings: Settings, dataset: Any) -> None:
        self.registry = registry
        self.settings = settings
        self.store = FeatureStore(settings.feature_store_path)
        self.customers = {c["customer_id"]: c for c in dataset.customers}
        self.data_mode = dataset.metadata.get("data_mode", "synthetic")

    def _envelope(self, rt: TaskRuntime, result: Any, extra: dict[str, Any]) -> dict[str, Any]:
        manifest = rt.manifest
        return {
            "task_id": rt.task_id,
            "source": rt.source,
            "provider": rt.provider.kind,
            "model_id": result.model_id,
            "model_version": result.model_version,
            "data_mode": self.data_mode if rt.source == "synthetic" else "real_features",
            "preprocessing_version": manifest.preprocessing_version if manifest else "synthetic",
            "latency_ms": round(result.latency_ms, 3),
            "inferred_at": result.inferred_at.isoformat(),
            "responded_at": datetime.now(UTC).isoformat(),
            **extra,
        }

    def _vector(self, rt: TaskRuntime, features: dict[str, Any]) -> Any:
        return to_feature_vector(rt.feature_names, features, rt.feature_datatype)

    def churn(self, customer_id: str | None, features: dict[str, Any] | None) -> dict[str, Any]:
        rt = self.registry.get("churn_prediction")
        if features is None:
            if not customer_id:
                raise InvalidInputError("Provide customer_id or features.")
            if rt.source == "synthetic":
                customer = self.customers.get(customer_id)
                if customer is None:
                    raise InvalidInputError(
                        f"Unknown customer {customer_id}.",
                    )
                features = churn_features_from_customer(customer)
            else:
                row = self.store.lookup("churn_prediction", customer_id)
                if row is None:
                    raise InvalidInputError(f"No features for {customer_id} in the feature store.")
                features = {k: row.get(k) for k in rt.feature_names}
        result = rt.provider.infer({rt.feature_tensor: self._vector(rt, features)})
        return self._envelope(
            rt,
            result,
            {
                "entity_id": customer_id,
                "features": features,
                "prediction_horizon_days": (
                    rt.manifest.prediction_horizon_days
                    if rt.manifest
                    else self.settings.churn_prediction_horizon_days
                ),
                **interpret_churn(result, rt.manifest),
            },
        )

    def contact(self, features: dict[str, Any], top_k: int = 3) -> dict[str, Any]:
        rt = self.registry.get("contact_typology")
        result = rt.provider.infer({rt.feature_tensor: self._vector(rt, features)})
        return self._envelope(
            rt, result, {"features": features, **interpret_typology(result, rt.manifest, 0, top_k)}
        )

    def integration_test(self, values: list[float]) -> dict[str, Any]:
        import numpy as np

        rt = self.registry.get("integration_test")
        if rt.provider.kind == "unavailable":
            raise ModelUnavailableError(rt.status().reason or "Integration test model disabled.")
        if len(values) != len(rt.feature_names):
            raise InvalidInputError(
                f"integration test expects exactly {len(rt.feature_names)} values."
            )
        if not all(isinstance(v, int | float) and np.isfinite(v) for v in values):
            raise InvalidInputError("integration test values must be finite numbers.")
        result = rt.provider.infer({rt.feature_tensor: np.asarray([values], dtype=np.float32)})
        assert rt.manifest is not None
        output_name = rt.manifest.outputs[0].name
        return self._envelope(
            rt,
            result,
            {
                "input": values,
                "output": float(result.outputs[output_name][0, 0]),
                "is_test_model": True,
            },
        )
