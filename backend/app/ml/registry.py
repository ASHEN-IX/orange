"""Per-task model registry. Each task is configured and activated independently."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from app.ml.errors import ManifestError
from app.ml.manifest import ALL_TASKS, ModelManifest, load_manifest
from app.ml.providers import (
    ModelProvider,
    ProviderStatus,
    SyntheticProvider,
    TritonProvider,
    UnavailableProvider,
)
from app.ml.tasks import SYNTHETIC_MODEL_VERSION, TASK_SPECS, synthetic_weights
from app.settings import Settings

logger = logging.getLogger("cx_pulse.registry")


@dataclass
class TaskRuntime:
    task_id: str
    configured_provider: str
    provider: ModelProvider
    manifest: ModelManifest | None = None
    feature_names: tuple[str, ...] = ()
    feature_tensor: str = "features"
    feature_datatype: str = "FP32"
    config_error: str | None = None
    notes: list[str] = field(default_factory=list)

    def status(self) -> ProviderStatus:
        if self.config_error:
            return ProviderStatus(self.provider.kind, "error", self.config_error)
        return self.provider.status()

    @property
    def source(self) -> str:
        """Provenance of produced values: synthetic | real_model | unavailable."""
        if self.provider.kind == "synthetic" or (
            self.manifest is not None and self.manifest.is_test_model
        ):
            return "synthetic"
        if self.provider.kind in ("triton", "formula"):
            return "real_model"
        return "unavailable"


class ModelRegistry:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self.settings = settings
        self._transport = transport
        self.tasks: dict[str, TaskRuntime] = {}
        for task_id in ALL_TASKS:
            self.tasks[task_id] = self._build(task_id)

    def get(self, task_id: str) -> TaskRuntime:
        return self.tasks[task_id]

    def _root(self) -> Path:
        return Path(self.settings.model_repository_path)

    def _build(self, task_id: str) -> TaskRuntime:
        s = self.settings
        spec = TASK_SPECS[task_id]
        if task_id == "integration_test":
            return self._triton(
                task_id,
                "triton" if s.triton_enabled else "unavailable",
                str(self._root() / s.integration_test_manifest),
            )
        if task_id == "qoe_scoring":
            # The formula engine lives in app.ml.qoe; the registry only records mode.
            return TaskRuntime(
                task_id,
                s.qoe_scoring_provider,
                UnavailableProvider(
                    "QoE is computed by the FastAPI formula engine, not a model provider."
                ),
            )
        provider = getattr(s, f"{task_id}_provider")
        manifest_path = getattr(s, f"{task_id}_manifest")
        if provider == "synthetic":
            weights = synthetic_weights(task_id)
            kind = "binary" if spec.output_kind == "binary" else "multiclass"
            return TaskRuntime(
                task_id,
                provider,
                SyntheticProvider(task_id, SYNTHETIC_MODEL_VERSION, weights, kind),
                feature_names=spec.feature_names,
            )
        if provider == "unavailable":
            return TaskRuntime(
                task_id,
                provider,
                UnavailableProvider(
                    f"{spec.title} ({spec.competition_task}) has no model activated. "
                    "Real inference is not available and no synthetic fallback is used."
                ),
            )
        if not s.triton_enabled:
            return TaskRuntime(
                task_id,
                provider,
                UnavailableProvider("TRITON_ENABLED is false."),
                config_error="provider=triton but TRITON_ENABLED=false.",
            )
        resolved = None
        if manifest_path:
            candidate = Path(manifest_path)
            resolved = str(candidate if candidate.is_absolute() else self._root() / candidate)
        return self._triton(task_id, provider, resolved)

    def _triton(self, task_id: str, provider: str, manifest_path: str | None) -> TaskRuntime:
        if provider == "unavailable":
            return TaskRuntime(
                task_id,
                provider,
                UnavailableProvider("Triton integration test is disabled (TRITON_ENABLED=false)."),
            )
        try:
            if not manifest_path:
                raise ManifestError("No manifest path configured.")
            manifest = load_manifest(manifest_path)
            if manifest.task_id != task_id:
                raise ManifestError(
                    f"Manifest task_id '{manifest.task_id}' does not match '{task_id}'."
                )
        except ManifestError as exc:
            logger.error(
                "manifest_rejected", extra={"event": {"task": task_id, "reason": str(exc)}}
            )
            return TaskRuntime(
                task_id,
                provider,
                UnavailableProvider(f"Manifest rejected: {exc}"),
                config_error=f"Manifest rejected: {exc}",
            )
        s = self.settings
        triton = TritonProvider(
            manifest,
            s.triton_url,
            self._root(),
            s.triton_timeout_seconds,
            s.triton_connect_timeout_seconds,
            self._transport,
        )
        spec = manifest.inputs[0]
        return TaskRuntime(
            task_id,
            provider,
            triton,
            manifest,
            tuple(manifest.feature_names),
            spec.name,
            spec.datatype,
        )

    def describe(self, task_id: str) -> dict[str, Any]:
        runtime = self.get(task_id)
        status = runtime.status()
        manifest = runtime.manifest
        spec = TASK_SPECS[task_id]
        return {
            "task_id": task_id,
            "title": spec.title,
            "competition_task": spec.competition_task,
            "configured_provider": runtime.configured_provider,
            "state": status.state,
            "reason": status.reason,
            "source": runtime.source,
            "real_model_loaded": runtime.source == "real_model"
            and status.ready
            and task_id != "integration_test",
            "is_test_model": task_id == "integration_test",
            "model_id": manifest.model.model_id if manifest else None,
            "model_version": manifest.model.version
            if manifest
            else (SYNTHETIC_MODEL_VERSION if runtime.provider.kind == "synthetic" else None),
            "feature_names": list(runtime.feature_names),
            "preprocessing_version": manifest.preprocessing_version if manifest else None,
            "data_version": manifest.data_version if manifest else None,
            "prediction_horizon_days": manifest.prediction_horizon_days if manifest else None,
            "calibration": manifest.calibration if manifest else None,
            "evaluation_metrics": manifest.evaluation_metrics if manifest else {},
            "artifact_sha256": manifest.artifact.sha256 if manifest else None,
        }
