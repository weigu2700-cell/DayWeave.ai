"""Keep credentials out of FastAPI validation error responses."""

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_SENSITIVE_PARTS = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "credential",
)


def _is_sensitive_location(location: object) -> bool:
    if not isinstance(location, (list, tuple)):
        return False
    return any(
        any(part in str(segment).lower() for part in _SENSITIVE_PARTS)
        for segment in location
    )


def sanitize_validation_errors(
    errors: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return a copy of Pydantic errors with sensitive input values removed."""
    sanitized: list[dict[str, Any]] = []
    for error in errors:
        item = dict(error)
        if _is_sensitive_location(item.get("loc")):
            raw = item.get("input")
            item["input"] = None
            ctx = item.get("ctx")
            if isinstance(ctx, Mapping) and raw is not None:
                needle = str(raw)
                item["ctx"] = {
                    key: "[REDACTED]" if isinstance(value, str) and needle in value else value
                    for key, value in ctx.items()
                }
        sanitized.append(item)
    return sanitized


def register_validation_error_handler(app: FastAPI) -> None:
    """Register a 422 handler that never reflects sensitive request fields."""

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": jsonable_encoder(sanitize_validation_errors(exc.errors()))},
        )
