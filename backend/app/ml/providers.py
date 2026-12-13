"""Model providers: synthetic, Triton, unavailable.

No provider ever falls back to another. A failing Triton provider raises a typed error that the
API surfaces as an explicit unavailable/error state.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

import httpx
import numpy as np

from app.ml.errors import (
    InferenceError,
    InferenceTimeoutError,
    InvalidInputError,
    InvalidOutputError,
    ManifestError,
    ModelNotReadyError,
    ModelUnavailableError,
)
from app.ml.manifest import ModelManifest, verify_artifact

logger = logging.getLogger("cx_pulse.inference")

ProviderKind = Literal["synthetic", "triton", "unavailable", "formula"]
ReadyState = Literal["ready", "not_ready", "unavailable", "error"]
NUMPY_DTYPES = {
    "BOOL": np.bool_,
    "UINT8": np.uint8,
    "INT8": np.int8,
    "INT16": np.int16,
    "INT32": np.int32,
    "INT64": np.int64,
    "FP16": np.float16,
    "FP32": np.float32,
    "FP64": np.float64,
}


@dataclass(frozen=True)
class ProviderStatus:
    kind: ProviderKind
    state: ReadyState
    reason: str
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def ready(self) -> bool:
        return self.state == "ready"


@dataclass(frozen=True)
class InferenceResult:
    outputs: dict[str, np.ndarray]
    model_id: str
    model_version: str
    provider: ProviderKind
    latency_ms: float
    inferred_at: datetime


class ModelProvider(Protocol):
    kind: ProviderKind

    def status(self) -> ProviderStatus: ...

    def infer(self, inputs: dict[str, np.ndarray]) -> InferenceResult: ...


class UnavailableProvider:
    kind: ProviderKind = "unavailable"

    def __init__(self, reason: str = "No model has been configured for this task.") -> None:
        self.reason = reason

    def status(self) -> ProviderStatus:
        return ProviderStatus("unavailable", "unavailable", self.reason)

    def infer(self, inputs: dict[str, np.ndarray]) -> InferenceResult:
        raise ModelUnavailableError(self.reason)


class SyntheticProvider:
    """Deterministic, clearly-labelled demonstration outputs computed from the feature vector."""

    kind: ProviderKind = "synthetic"

    def __init__(
        self, task_id: str, model_version: str, weights: np.ndarray, kind: str, classes: int = 0
    ) -> None:
        self.task_id = task_id
        self.model_version = model_version
        self.weights = weights
        self.output_kind = kind
        self.classes = classes

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            "synthetic", "ready", "Synthetic demonstration provider (not a trained model)."
        )

    def infer(self, inputs: dict[str, np.ndarray]) -> InferenceResult:
        started = time.perf_counter()
        features = inputs.get("features")
        if features is None or features.ndim != 2 or features.shape[1] != self.weights.shape[0]:
            raise InvalidInputError(
                "Synthetic provider expects a 'features' matrix of the configured width."
            )
        if self.output_kind == "binary":
            logit = features @ self.weights
            outputs = {"score": (1.0 / (1.0 + np.exp(-logit))).astype(np.float32).reshape(-1, 1)}
        else:
            logits = features @ self.weights  # (n, classes)
            shifted = logits - logits.max(axis=1, keepdims=True)
            exp = np.exp(shifted)
            outputs = {
                "class_probabilities": (exp / exp.sum(axis=1, keepdims=True)).astype(np.float32)
            }
        return InferenceResult(
            outputs,
            f"synthetic-{self.task_id}",
            self.model_version,
            "synthetic",
            (time.perf_counter() - started) * 1000,
            datetime.now(UTC),
        )


class TritonProvider:
    """KServe v2 / Triton HTTP client with explicit readiness, metadata verification and errors."""

    kind: ProviderKind = "triton"

    def __init__(
        self,
        manifest: ModelManifest,
        base_url: str,
        repository_root: str | Path | None,
        timeout_s: float = 5.0,
        connect_timeout_s: float = 2.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.manifest = manifest
        self.model_name = manifest.backend.triton_model_name
        self.repository_root = Path(repository_root) if repository_root else None
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s, connect=connect_timeout_s),
            transport=transport,
        )
        self._verified = False

    # --- readiness -----------------------------------------------------------------------
    def _get(self, path: str) -> httpx.Response:
        try:
            return self._client.get(path)
        except httpx.TimeoutException as exc:
            raise InferenceTimeoutError(
                "Triton did not answer within the configured timeout."
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelUnavailableError(f"Triton is unreachable: {type(exc).__name__}") from exc

    def status(self) -> ProviderStatus:
        try:
            if self.repository_root is not None:
                verify_artifact(self.manifest, self.repository_root)
            if self._get("/v2/health/ready").status_code != 200:
                return ProviderStatus("triton", "unavailable", "Triton server is not ready.")
            if self._get(f"/v2/models/{self.model_name}/ready").status_code != 200:
                return ProviderStatus(
                    "triton",
                    "not_ready",
                    f"Model '{self.model_name}' is not loaded/ready on Triton.",
                )
            self._verify_metadata()
        except ManifestError as exc:
            return ProviderStatus("triton", "error", f"Manifest/artifact validation failed: {exc}")
        except ModelUnavailableError as exc:
            return ProviderStatus("triton", "unavailable", str(exc))
        except InferenceError as exc:
            return ProviderStatus("triton", "error", str(exc))
        return ProviderStatus(
            "triton",
            "ready",
            "Model loaded and metadata matches the manifest.",
            {"triton_model": self.model_name, "model_version": self.manifest.model.version},
        )

    def metadata(self) -> dict[str, Any]:
        response = self._get(f"/v2/models/{self.model_name}")
        if response.status_code != 200:
            raise ModelNotReadyError(f"Model metadata unavailable (HTTP {response.status_code}).")
        return response.json()

    def _verify_metadata(self) -> None:
        meta = self.metadata()
        served_inputs = {t["name"]: t for t in meta.get("inputs", [])}
        served_outputs = {t["name"]: t for t in meta.get("outputs", [])}
        for spec in self.manifest.inputs:
            self._compare("input", spec, served_inputs.get(spec.name))
        for spec in self.manifest.outputs:
            self._compare("output", spec, served_outputs.get(spec.name))
        self._verified = True

    def _compare(self, role: str, spec: Any, served: dict[str, Any] | None) -> None:
        if served is None:
            raise InferenceError(
                f"Triton model has no {role} tensor '{spec.name}' declared in the manifest."
            )
        if served.get("datatype") != spec.datatype:
            raise InferenceError(
                f"{role} '{spec.name}' datatype {served.get('datatype')} "
                f"!= manifest {spec.datatype}."
            )
        served_shape = [int(d) for d in served.get("shape", [])]
        # Manifest shapes include the batch dimension (-1 when batched), exactly as Triton reports.
        if served_shape != list(spec.shape):
            raise InferenceError(
                f"{role} '{spec.name}' shape {served_shape} != manifest {spec.shape}."
            )

    # --- inference -----------------------------------------------------------------------
    def infer(self, inputs: dict[str, np.ndarray]) -> InferenceResult:
        started = time.perf_counter()
        for name, tensor in inputs.items():
            arr = np.asarray(tensor)
            if arr.dtype.kind == "f" and not np.isfinite(arr).all():
                raise InvalidInputError(f"Input tensor '{name}' contains NaN or infinite values.")
        if not self._verified:
            self.assert_ready()
        body = {
            "inputs": [
                {
                    "name": spec.name,
                    "shape": list(np.asarray(inputs[spec.name]).shape),
                    "datatype": spec.datatype,
                    "data": np.asarray(inputs[spec.name]).reshape(-1).tolist(),
                }
                for spec in self.manifest.inputs
                if spec.name in inputs
            ],
            "outputs": [{"name": spec.name} for spec in self.manifest.outputs],
        }
        if len(body["inputs"]) != len(self.manifest.inputs):
            raise InvalidInputError("All manifest input tensors must be provided.")
        try:
            response = self._client.post(f"/v2/models/{self.model_name}/infer", json=body)
        except httpx.TimeoutException as exc:
            self._log("timeout", started)
            raise InferenceTimeoutError(
                "Triton inference exceeded the configured timeout."
            ) from exc
        except httpx.HTTPError as exc:
            self._verified = False
            self._log("unreachable", started)
            raise ModelUnavailableError(f"Triton is unreachable: {type(exc).__name__}") from exc
        if response.status_code == 400:
            self._log("rejected", started)
            raise InvalidInputError(f"Triton rejected the request: {self._error_text(response)}")
        if response.status_code in (404, 503):
            self._verified = False
            self._log("not_ready", started)
            raise ModelNotReadyError(
                f"Model '{self.model_name}' is not ready: {self._error_text(response)}"
            )
        if response.status_code != 200:
            self._log("error", started)
            raise InferenceError(
                f"Triton returned HTTP {response.status_code}: {self._error_text(response)}"
            )
        outputs = self._parse_outputs(
            response.json(), int(np.asarray(next(iter(inputs.values()))).shape[0])
        )
        result = InferenceResult(
            outputs,
            self.manifest.model.model_id,
            self.manifest.model.version,
            "triton",
            (time.perf_counter() - started) * 1000,
            datetime.now(UTC),
        )
        self._log("ok", started)
        return result

    def assert_ready(self) -> None:
        state = self.status()
        if not state.ready:
            if state.state == "unavailable":
                raise ModelUnavailableError(state.reason)
            if state.state == "not_ready":
                raise ModelNotReadyError(state.reason)
            raise InferenceError(state.reason)

    def _parse_outputs(self, payload: dict[str, Any], batch: int) -> dict[str, np.ndarray]:
        served = {item["name"]: item for item in payload.get("outputs", [])}
        parsed: dict[str, np.ndarray] = {}
        for spec in self.manifest.outputs:
            item = served.get(spec.name)
            if item is None:
                raise InvalidOutputError(f"Triton response is missing output '{spec.name}'.")
            if item.get("datatype") != spec.datatype:
                raise InvalidOutputError(
                    f"Output '{spec.name}' datatype {item.get('datatype')} != {spec.datatype}."
                )
            array = np.asarray(item["data"], dtype=NUMPY_DTYPES[spec.datatype]).reshape(
                item["shape"]
            )
            if array.shape[0] != batch:
                raise InvalidOutputError(
                    f"Output '{spec.name}' batch {array.shape[0]} != request batch {batch}."
                )
            if np.issubdtype(array.dtype, np.floating) and not np.isfinite(array).all():
                raise InvalidOutputError(f"Output '{spec.name}' contains non-finite values.")
            if spec.semantics in ("probability", "class_probabilities"):
                if (array < -1e-6).any() or (array > 1 + 1e-6).any():
                    raise InvalidOutputError(f"Output '{spec.name}' is outside [0, 1].")
                if spec.semantics == "class_probabilities" and not np.allclose(
                    array.sum(axis=-1), 1.0, atol=1e-3
                ):
                    raise InvalidOutputError(f"Output '{spec.name}' probabilities do not sum to 1.")
            parsed[spec.name] = array
        return parsed

    @staticmethod
    def _error_text(response: httpx.Response) -> str:
        try:
            return str(response.json().get("error", response.text))[:300]
        except ValueError:
            return response.text[:300]

    def _log(self, outcome: str, started: float) -> None:
        logger.info(
            "triton_inference",
            extra={
                "event": {
                    "task": self.manifest.task_id,
                    "triton_model": self.model_name,
                    "model_version": self.manifest.model.version,
                    "outcome": outcome,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            },
        )
