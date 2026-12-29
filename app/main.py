"""FastAPI application factory with middleware, security headers, and exception handlers."""

import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import health, metrics
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.metrics import get_metrics
from app.core.middleware import register_exception_handlers

logger = logging.getLogger("courierflow.access")


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)

    app = FastAPI(
        title=active_settings.app_name,
        version="1.0.0",
        description=(
            "Courier and shipment dispatch API with RBAC, explicit lifecycle state machine, "
            "idempotent shipment creation, refresh-token rotation with reuse detection, "
            "transactional outbox events, tracking TTL cache, rate limiting, Prometheus metrics, "
            "and a pluggable RAG dispatch assistant."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()

        response = await call_next(request)

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        route = request.scope.get("route")
        route_path = getattr(route, "path", request.url.path)
        get_metrics().record_request(
            request.method,
            route_path,
            response.status_code,
            latency_ms,
        )
        logger.info(
            "request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "latency_ms": latency_ms,
            },
        )
        return response

    register_exception_handlers(app)
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: active_settings
    app.include_router(api_v1_router, prefix=active_settings.api_v1_prefix)
    # Expose probes and metrics at root paths for container orchestrators/scrapers.
    app.include_router(health.router)
    app.include_router(metrics.router)
    return app


app = create_app()
