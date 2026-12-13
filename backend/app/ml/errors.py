from __future__ import annotations


class ModelError(RuntimeError):
    """Base class. `code` is a stable machine-readable error identifier."""

    code = "model_error"


class ModelUnavailableError(ModelError):
    code = "model_unavailable"


class ModelNotReadyError(ModelError):
    code = "model_not_ready"


class InvalidInputError(ModelError):
    code = "invalid_input"


class InferenceError(ModelError):
    code = "inference_error"


class InferenceTimeoutError(InferenceError):
    code = "inference_timeout"


class InvalidOutputError(InferenceError):
    code = "invalid_output"


class ManifestError(ModelError):
    code = "invalid_manifest"
