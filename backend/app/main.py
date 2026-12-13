from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.data.provider import get_dataset
from app.ml.errors import (
    InferenceError,
    InferenceTimeoutError,
    InvalidInputError,
    InvalidOutputError,
    ManifestError,
    ModelError,
    ModelNotReadyError,
    ModelUnavailableError,
)
from app.ml.qoe import load_formula
from app.ml.registry import ModelRegistry
from app.routes import create_router
from app.routes_ml import create_ml_router
from app.schemas import ErrorBody, ErrorResponse, ResponseMetadata
from app.settings import get_settings
from app.store.actions_db import ActionStore


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        event = getattr(record, "event", None)
        if isinstance(event, dict):
            payload["event"] = event
        return json.dumps(payload, ensure_ascii=False, default=str)


settings = get_settings()
log_handler = logging.StreamHandler()
log_handler.setFormatter(JsonLogFormatter())
logging.basicConfig(
    level=getattr(logging, settings.log_level),
    handlers=[log_handler],
)
dataset = get_dataset(settings)
metadata = ResponseMetadata(**dataset.metadata)

app = FastAPI(
    title="CX Pulse API",
    version=metadata.schema_version,
    description=(
        "Phase 1 CX dashboard API backed only by deterministic synthetic data. "
        "Churn scores and thresholds are provisional."
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins or ["*"],
    allow_credentials=bool(settings.cors_origins),
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "X-Access-Token"],
)
registry = ModelRegistry(settings)
formula = load_formula(settings.qoe_formula_path)
action_store = ActionStore(settings.actions_db_path)
app.include_router(create_router(dataset, settings))
app.include_router(create_ml_router(dataset, settings, registry, formula, action_store))

MAX_BODY_BYTES = 256 * 1024
OPEN_PATHS = ("/health", "/api/v1/health", "/docs", "/openapi.json")


@app.middleware("http")
async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        return _error_response(413, "payload_too_large", "Request body is too large.")
    token = settings.api_access_token
    if token and request.method != "OPTIONS" and not request.url.path.endswith(OPEN_PATHS):
        import hmac

        supplied = request.headers.get("x-access-token", "")
        if not hmac.compare_digest(supplied, token):
            return _error_response(401, "unauthorized", "A valid access token is required.")
    return await call_next(request)


def _error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, str | int]] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=details or []),
        metadata=metadata,
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))


@app.exception_handler(HTTPException)
async def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, str):
        message = exc.detail
        details: list[dict[str, str | int]] = []
    else:
        message = "Request could not be completed."
        details = [{"message": str(exc.detail)}]
    return _error_response(
        exc.status_code,
        "not_found" if exc.status_code == 404 else "http_error",
        message,
        details,
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details: list[dict[str, str | int]] = []
    for error in exc.errors():
        details.append(
            {
                "field": ".".join(str(part) for part in error.get("loc", ())),
                "message": str(error.get("msg", "Invalid value")),
                "type": str(error.get("type", "validation_error")),
            }
        )
    return _error_response(422, "validation_error", "Request validation failed.", details)


@app.exception_handler(Exception)
async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    logging.getLogger(__name__).error("Unhandled API error; details intentionally omitted.")
    return _error_response(500, "internal_error", "An unexpected server error occurred.")


_MODEL_STATUS = (
    (InvalidInputError, 422, "invalid_input"),
    (ModelUnavailableError, 503, "model_unavailable"),
    (ModelNotReadyError, 503, "model_not_ready"),
    (InferenceTimeoutError, 504, "inference_timeout"),
    (InvalidOutputError, 502, "invalid_model_output"),
    (InferenceError, 502, "inference_error"),
    (ManifestError, 500, "manifest_error"),
)


@app.exception_handler(ModelError)
async def handle_model_error(_request: Request, exc: ModelError) -> JSONResponse:
    for cls, status, code in _MODEL_STATUS:
        if isinstance(exc, cls):
            return _error_response(status, code, str(exc))
    return _error_response(500, "model_error", str(exc))
