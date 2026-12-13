from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.data.provider import get_dataset
from app.routes import create_router
from app.schemas import ErrorBody, ErrorResponse, ResponseMetadata
from app.settings import get_settings


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            },
            ensure_ascii=False,
        )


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
    allow_methods=["GET"],
    allow_headers=["*"],
)
app.include_router(create_router(dataset, settings))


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
