"""FastAPI composition root for the intranet operator console."""

from __future__ import annotations

from contextlib import asynccontextmanager
from time import perf_counter
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .audit import correlation_id
from .dependencies import AppContainer, build_container
from .logging import StructuredLogger
from .logging import request_context as log_request_context
from .routes import build_router
from .settings import Settings, load_settings
from .web_profile import WEB_ASSETS_PREFIX, install_web_profile


def build_app(settings: Settings, container: AppContainer | None = None) -> FastAPI:
    selected = container or build_container(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.container.startup()
        yield
        app.state.container.shutdown()

    app = FastAPI(
        title="Audio Platform Internal Operations API",
        version=selected.settings.service_version,
        openapi_version="3.1.0",
        lifespan=lifespan,
    )
    app.state.container = selected
    serve_web = selected.settings.web_dist_dir is not None
    structured_logger = StructuredLogger(
        "audio-platform-ops-api", environment=selected.settings.environment
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[selected.settings.allowed_origin],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Correlation-ID",
            "X-Upload-Token",
        ],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next: Any):
        # Keep the value used by audit records and the response header under
        # the same validation policy.  A caller-controlled value must never
        # be allowed to inject CR/LF or an unbounded header value.
        request.state.correlation_id = correlation_id(request)
        started = perf_counter()
        response = None
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = request.state.correlation_id
            # Immutable content-hashed assets keep their long cache, otherwise
            # every page load would re-download the whole bundle.
            if not (serve_web and request.url.path.startswith(WEB_ASSETS_PREFIX)):
                response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            context = log_request_context(request)
            structured_logger.emit(
                "http.request",
                details={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code if response is not None else 500,
                    "duration_ms": round((perf_counter() - started) * 1000, 3),
                },
                **context,
            )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        """Keep dependency/transport errors on the same safe envelope."""

        detail = (
            exc.detail
            if isinstance(exc.detail, dict)
            else {"code": "request_error", "message": str(exc.detail)}
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    **detail,
                    "request_id": getattr(request.state, "correlation_id", ""),
                    "details": detail.get("details", {}),
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        if isinstance(exc, HTTPException):
            detail = (
                exc.detail
                if isinstance(exc.detail, dict)
                else {"code": "request_error", "message": str(exc.detail)}
            )
            return JSONResponse(
                status_code=exc.status_code,
                content={
                    "error": {**detail, "request_id": request.state.correlation_id, "details": {}}
                },
            )
        # Unexpected failures keep the generic envelope to the client but the
        # full trace and correlation context go to the structured server log.
        import traceback  # noqa: PLC0415
        from logging import ERROR  # noqa: PLC0415

        structured_logger.emit(
            "http.error.unhandled",
            level=ERROR,
            details={
                "error_type": type(exc).__name__,
                "method": request.method,
                "path": request.url.path,
                "stack": traceback.format_exc().splitlines()[-20:],
            },
            **log_request_context(request),
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "the server could not complete the request",
                    "request_id": request.state.correlation_id,
                    "details": {},
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        fields = [".".join(str(part) for part in item.get("loc", ())) for item in exc.errors()]
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "code": "invalid_request",
                    "message": "request validation failed",
                    "request_id": request.state.correlation_id,
                    "details": {"fields": fields},
                }
            },
        )

    @app.get("/api/status", tags=["system"])
    async def status() -> dict[str, str]:
        return {"status": "ok", "version": selected.settings.service_version}

    app.include_router(build_router())
    if selected.settings.web_dist_dir is not None:
        install_web_profile(app, selected.settings.web_dist_dir)
    return app


def create_app() -> FastAPI:
    return build_app(load_settings())


def main() -> int:
    import uvicorn

    uvicorn.run("audio_platform_ops_api.app:create_app", factory=True, host="127.0.0.1", port=8000)
    return 0
