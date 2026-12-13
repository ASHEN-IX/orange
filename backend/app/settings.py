from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, env_file=".env", extra="ignore")

    data_mode: Literal["synthetic"] = "synthetic"
    synthetic_seed: int = Field(default=20261213, ge=0)
    churn_prediction_horizon_days: int = Field(default=90, ge=1, le=3650)
    churn_high_risk_threshold: float = Field(default=0.70, ge=0, le=1)
    log_level: str = "INFO"
    app_env: Literal["development", "production"] = "development"
    # Filesystem layout
    model_repository_path: str = "model_repository"
    feature_store_path: str = "data/processed/features"
    prediction_store_path: str = "data/processed/predictions"
    actions_db_path: str = "data/state/actions.sqlite"
    qoe_formula_path: str | None = None
    # Per-task model providers: synthetic | triton | unavailable (qoe_scoring: also formula)
    churn_prediction_provider: Literal["synthetic", "triton", "unavailable"] = "synthetic"
    churn_prediction_manifest: str | None = None
    contact_typology_provider: Literal["synthetic", "triton", "unavailable"] = "synthetic"
    contact_typology_manifest: str | None = None
    qoe_scoring_provider: Literal["synthetic", "formula", "unavailable"] = "synthetic"
    # Triton
    triton_enabled: bool = False
    triton_url: str = "http://triton:8000"
    triton_timeout_seconds: float = Field(default=5.0, gt=0, le=120)
    triton_connect_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    integration_test_manifest: str = "manifests/cxp_integration_test.manifest.json"
    # Access control (customer-level data). Required in production.
    api_access_token: str | None = None
    # Copilot
    copilot_mode: Literal["deterministic", "bedrock"] = "deterministic"
    bedrock_model_id: str | None = None
    bedrock_region: str | None = None
    bedrock_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    @field_validator("log_level")
    @classmethod
    def valid_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}:
            raise ValueError("LOG_LEVEL must be a standard Python log level.")
        return normalized

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if value is None or value == "":
            return []
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                parsed = value.split(",")
            return [origin.strip() for origin in parsed if origin.strip()]
        return value

    @model_validator(mode="after")
    def production_requirements(self) -> Settings:
        if self.app_env != "production":
            return self
        problems = []
        if not self.cors_origins or "*" in self.cors_origins:
            problems.append("CORS_ORIGINS must list explicit origins (no wildcard) in production.")
        if not self.api_access_token or len(self.api_access_token) < 24:
            problems.append("API_ACCESS_TOKEN must be set (>= 24 characters) in production.")
        if self.copilot_mode == "bedrock" and not self.bedrock_model_id:
            problems.append("BEDROCK_MODEL_ID is required when COPILOT_MODE=bedrock.")
        for task in ("churn_prediction", "contact_typology"):
            if getattr(self, f"{task}_provider") == "triton" and not (
                self.triton_enabled and getattr(self, f"{task}_manifest")
            ):
                problems.append(
                    f"{task}: provider=triton requires TRITON_ENABLED=true and a manifest path."
                )
        if problems:
            raise ValueError(" ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
