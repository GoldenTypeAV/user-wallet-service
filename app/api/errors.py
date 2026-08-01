"""Exception handlers producing a single, uniform error envelope."""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.exceptions import AppError, ValidationError

logger = logging.getLogger(__name__)


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Render an error body of the shape ``{"error": {code, message, details}}``."""
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder(
            {
                "error": {
                    "code": code,
                    "message": message,
                    "details": details or {},
                }
            }
        ),
    )


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    """Translate a domain error into its HTTP representation."""
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Report FastAPI/Pydantic validation failures in the common envelope."""
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        ValidationError.code,
        ValidationError.message,
        {"errors": exc.errors()},
    )


async def http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Keep framework-raised HTTP errors (unknown route, wrong method) in one shape."""
    return error_response(
        exc.status_code,
        code="HTTP_ERROR",
        message=str(exc.detail),
    )


async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Log the traceback and return an opaque 500 without leaking internals."""
    logger.exception("unhandled error", exc_info=exc)
    return error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_ERROR",
        message="Internal server error.",
    )


def register_error_handlers(app: FastAPI) -> None:
    """Attach all handlers. Starlette types them as ``(Request, Exception)``, hence the ignores."""
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(
        RequestValidationError,
        validation_error_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(Exception, unhandled_error_handler)
