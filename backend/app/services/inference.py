from __future__ import annotations

from typing import Any

from app.data.provider import UnsupportedProviderError


class TritonInferenceProvider:
    """Explicit placeholder for a future, separately approved Triton integration."""

    def __init__(self, endpoint: str | None = None) -> None:
        self.endpoint = endpoint

    def infer(self, model_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
        raise UnsupportedProviderError(
            "TritonInferenceProvider is not implemented; inference is unavailable "
            "and no heuristic or remote fallback will be attempted."
        )
