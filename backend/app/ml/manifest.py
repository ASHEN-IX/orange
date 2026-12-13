"""Model manifest schema and validation utilities.

A manifest is the contract between a delivered model artifact and the platform. It is validated
before a model may be activated. Pickle-family artifacts are never accepted.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.ml.errors import ManifestError

MANIFEST_SCHEMA_VERSION = "1.0"
TaskId = Literal["churn_prediction", "contact_typology", "qoe_scoring", "integration_test"]
REAL_TASKS: tuple[str, ...] = ("churn_prediction", "contact_typology", "qoe_scoring")
ALL_TASKS: tuple[str, ...] = (*REAL_TASKS, "integration_test")

# Formats that are safe to load. Pickle/joblib/dill/cloudpickle are rejected explicitly.
SAFE_FORMATS = ("onnx", "xgboost_json", "lightgbm_text", "treelite", "python_script")
FORBIDDEN_SUFFIXES = (".pkl", ".pickle", ".joblib", ".dill", ".cloudpickle", ".npy", ".npz")
FORBIDDEN_FORMATS = ("pickle", "joblib", "dill", "cloudpickle", "pkl")
DATATYPES = ("BOOL", "UINT8", "INT8", "INT16", "INT32", "INT64", "FP16", "FP32", "FP64")
OutputSemantics = Literal[
    "score", "probability", "logits", "class_index", "class_probabilities", "regression"
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelIdentity(_Strict):
    model_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_.-]+$")
    version: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_.+-]+$")


class Artifact(_Strict):
    format: str
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int | None = Field(default=None, ge=0)

    @field_validator("format")
    @classmethod
    def safe_format(cls, value: str) -> str:
        lowered = value.lower()
        if lowered in FORBIDDEN_FORMATS:
            raise ValueError(
                f"Artifact format '{value}' is forbidden: pickle-family artifacts are never loaded."
            )
        if lowered not in SAFE_FORMATS:
            raise ValueError(
                f"Unsupported artifact format '{value}'. Allowed: {', '.join(SAFE_FORMATS)}."
            )
        return lowered

    @field_validator("path")
    @classmethod
    def safe_path(cls, value: str) -> str:
        pure = PurePosixPath(value)
        if pure.is_absolute() or ".." in pure.parts:
            raise ValueError("Artifact path must be relative and must not contain '..'.")
        if pure.suffix.lower() in FORBIDDEN_SUFFIXES:
            raise ValueError(f"Artifact suffix '{pure.suffix}' is forbidden (pickle-family).")
        return value


class BackendSpec(_Strict):
    type: Literal["onnxruntime", "fil", "python", "none"]
    triton_model_name: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_.-]+$")
    max_batch_size: int = Field(default=0, ge=0)
    reviewed_by: str | None = Field(
        default=None,
        description="Required for the python backend: a named reviewer of the executable code.",
    )


class TensorSpec(_Strict):
    name: str = Field(min_length=1)
    shape: list[int] = Field(min_length=1, description="-1 denotes a dynamic dimension.")
    datatype: Literal["BOOL", "UINT8", "INT8", "INT16", "INT32", "INT64", "FP16", "FP32", "FP64"]
    semantics: OutputSemantics | None = None

    @field_validator("shape")
    @classmethod
    def valid_dims(cls, value: list[int]) -> list[int]:
        if any(dim == 0 or dim < -1 for dim in value):
            raise ValueError("Shape dimensions must be positive or -1 (dynamic).")
        return value


class Period(_Strict):
    start: date
    end: date

    @model_validator(mode="after")
    def ordered(self) -> Period:
        if self.end < self.start:
            raise ValueError("Period end precedes start.")
        return self


class TestCase(_Strict):
    __test__ = False  # not a pytest class
    name: str
    inputs: dict[str, Any]
    expected_outputs: dict[str, Any]
    rtol: float = Field(default=1e-5, ge=0)
    atol: float = Field(default=1e-6, ge=0)


class ModelManifest(_Strict):
    manifest_schema_version: Literal["1.0"] = MANIFEST_SCHEMA_VERSION
    task_id: TaskId
    is_test_model: bool = False
    model: ModelIdentity
    artifact: Artifact
    backend: BackendSpec
    inputs: list[TensorSpec] = Field(min_length=1)
    feature_names: list[str] = Field(min_length=1)
    preprocessing_version: str = Field(min_length=1)
    outputs: list[TensorSpec] = Field(min_length=1)
    class_mapping: dict[str, str] | None = None
    training_period: Period | None = None
    validation_period: Period | None = None
    prediction_horizon_days: int | None = Field(default=None, ge=1)
    calibration: Literal["calibrated", "uncalibrated", "not_applicable"] = "uncalibrated"
    evaluation_metrics: dict[str, float] = Field(default_factory=dict)
    data_version: str = Field(min_length=1)
    test_cases: list[TestCase] = Field(default_factory=list)

    @model_validator(mode="after")
    def cross_checks(self) -> ModelManifest:
        if len(set(self.feature_names)) != len(self.feature_names):
            raise ValueError("feature_names must be unique and ordered.")
        if len({t.name for t in self.inputs}) != len(self.inputs):
            raise ValueError("Input tensor names must be unique.")
        if len({t.name for t in self.outputs}) != len(self.outputs):
            raise ValueError("Output tensor names must be unique.")
        if self.is_test_model != (self.task_id == "integration_test"):
            raise ValueError("is_test_model must be true exactly for the integration_test task.")
        if self.backend.type == "python" and not self.backend.reviewed_by:
            raise ValueError("The python backend requires backend.reviewed_by (code review).")
        if self.task_id != "integration_test":
            for name, period in (
                ("training_period", self.training_period),
                ("validation_period", self.validation_period),
            ):
                if period is None:
                    raise ValueError(f"{name} is required for real tasks.")
            assert self.training_period and self.validation_period
            if self.validation_period.start <= self.training_period.end:
                raise ValueError(
                    "validation_period must start after training_period ends (no overlap)."
                )
        if self.task_id == "churn_prediction" and self.prediction_horizon_days is None:
            raise ValueError("prediction_horizon_days is required for churn_prediction.")
        if self.task_id == "contact_typology":
            if not self.class_mapping:
                raise ValueError("class_mapping is required for contact_typology.")
        # The first input tensor carries the ordered feature vector.
        features = self.inputs[0]
        width = features.shape[-1]
        if width != -1 and width != len(self.feature_names):
            raise ValueError(
                f"Input '{features.name}' width {width} does not match "
                f"{len(self.feature_names)} feature_names."
            )
        if self.class_mapping is not None:
            if not all(key.lstrip("-").isdigit() for key in self.class_mapping):
                raise ValueError("class_mapping keys must be integer class indices as strings.")
            for tensor in self.outputs:
                if tensor.semantics == "class_probabilities":
                    width = tensor.shape[-1]
                    if width != -1 and width != len(self.class_mapping):
                        raise ValueError("class_probabilities width must equal class_mapping size.")
        input_names = {t.name for t in self.inputs}
        output_names = {t.name for t in self.outputs}
        for case in self.test_cases:
            if set(case.inputs) != input_names:
                raise ValueError(
                    f"Test case '{case.name}' inputs must cover tensors {sorted(input_names)}."
                )
            if not set(case.expected_outputs) <= output_names:
                raise ValueError(f"Test case '{case.name}' expects unknown output tensors.")
        for value in self.evaluation_metrics.values():
            if not math.isfinite(value):
                raise ValueError("Evaluation metrics must be finite numbers.")
        return self

    @property
    def calibrated(self) -> bool:
        return self.calibration == "calibrated"


def manifest_json_schema() -> dict[str, Any]:
    schema = ModelManifest.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = "https://cx-pulse.local/schemas/model-manifest/1.0"
    schema["title"] = "CX PULSE model manifest v1.0"
    return schema


def load_manifest(path: str | Path) -> ModelManifest:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ManifestError(f"Manifest not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Manifest is not valid JSON: {exc}") from exc
    return parse_manifest(raw)


def parse_manifest(raw: Any) -> ModelManifest:
    try:
        return ModelManifest.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'manifest'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ManifestError(problems) from exc


def sha256_file(path: str | Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def verify_artifact(manifest: ModelManifest, root: str | Path) -> Path:
    """Check the artifact exists beneath `root`, stays inside it, and matches its checksum."""
    root_path = Path(root).resolve()
    artifact_path = (root_path / manifest.artifact.path).resolve()
    if root_path not in artifact_path.parents:
        raise ManifestError("Artifact path escapes the model repository root.")
    if not artifact_path.is_file():
        raise ManifestError(f"Artifact file not found: {manifest.artifact.path}")
    if artifact_path.suffix.lower() in FORBIDDEN_SUFFIXES:
        raise ManifestError("Pickle-family artifacts are never loaded.")
    actual = sha256_file(artifact_path)
    if actual != manifest.artifact.sha256:
        raise ManifestError(
            f"Checksum mismatch for {manifest.artifact.path}: "
            f"manifest {manifest.artifact.sha256}, actual {actual}."
        )
    if (
        manifest.artifact.size_bytes is not None
        and artifact_path.stat().st_size != manifest.artifact.size_bytes
    ):
        raise ManifestError("Artifact size does not match the manifest.")
    return artifact_path
