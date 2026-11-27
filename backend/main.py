"""FastAPI application factory; refuses to start without a reachable database."""

import asyncio
import logging
import os
import re
import time
from uuid import uuid4
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from backend.business_api import create_business_router, require_admin
from backend.config import Settings
from backend.database import check_database, create_pool
from backend.provider_settings import create_provider_router
from backend.schema import apply_schema
from backend.logging_config import correlation_id
from backend.provider_health import ProviderHealth
from backend.llm_profiles import create_model_router
from backend.livekit_service import create_livekit_router
from backend.session_scheduler import SessionSyncScheduler
from backend.voipms_phone import create_manual_phone_router

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, env_file: Path | None = None) -> FastAPI:
    env_file = env_file or Path(os.environ.get("VOICE_ENV_FILE", ".env")).resolve()
    settings = settings or Settings(_env_file=env_file)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = create_pool(settings)
        app.state.db = pool
        try:
            pool.open()
            await asyncio.to_thread(pool.wait, timeout=settings.db_startup_timeout)
            await asyncio.to_thread(check_database, pool)
            await asyncio.to_thread(apply_schema, pool)
            logger.info("Database connection verified")
            scheduler = SessionSyncScheduler(
                settings,
                Path(settings.call_session_root),
                interval_seconds=settings.session_sync_interval_seconds,
                limit=settings.session_sync_limit,
                pool=pool,
            )
            app.state.session_sync = scheduler
            # Transcript sync is a capability of the active provider, not of the app: a
            # provider that does not expose sessions must never be polled for them. The
            # scheduler answers that itself, so an incapable provider stays idle.
            if settings.session_sync_enabled and scheduler.enabled:
                scheduler.start()
                logger.info(
                    "Session auto-sync started for %s (every %ss)",
                    settings.telephony_provider,
                    settings.session_sync_interval_seconds,
                )
            yield
            await scheduler.stop()
        finally:
            await asyncio.to_thread(pool.close)

    provider_health = ProviderHealth(settings)
    app = FastAPI(title="AI Voice IVR API", version="0.1.0", lifespan=lifespan)
    app.include_router(create_provider_router(settings, env_file))
    app.include_router(create_business_router(settings))
    app.include_router(create_model_router(settings, env_file))
    app.include_router(create_livekit_router(settings))
    app.include_router(create_manual_phone_router(settings))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Filename"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        supplied = request.headers.get("x-request-id", "")
        request_id = supplied if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", supplied) else uuid4().hex
        marker = correlation_id.set(request_id)
        started = time.monotonic()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            route = request.scope.get("route")
            logger.info("HTTP request completed", extra={
                "method": request.method, "route": getattr(route, "path", "unmatched"),
                "status": response.status_code, "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
            })
            return response
        finally:
            correlation_id.reset(marker)

    @app.get("/healthz")
    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/phone", include_in_schema=True)
    def phone(request: Request):
        from backend.business_api import _is_loopback
        if not _is_loopback(request):
            from fastapi import HTTPException
            raise HTTPException(403, "Use localhost for the local phone client; remote access needs a trusted HTTPS deployment")
        host = "localhost" if request.url.hostname == "localhost" else "127.0.0.1"
        return RedirectResponse(f"http://{host}:3000/live")

    @app.get("/api/phone/connection")
    def phone_connection(request: Request):
        require_admin(request, settings)
        from backend.business_api import _is_loopback
        if not _is_loopback(request):
            from fastapi import HTTPException
            raise HTTPException(403, "Local phone client needs localhost; use a trusted HTTPS deployment for remote access")
        host = "localhost" if request.url.hostname == "localhost" else "127.0.0.1"
        return {"url": f"http://{host}:3000/live", "number_required": False}

    @app.get("/readyz")
    def voice_readiness(request: Request):
        require_admin(request, settings)
        payload = provider_health.report()
        try:
            check_database(request.app.state.db)
            payload["checks"]["database"] = {"status": "healthy"}
        except Exception:
            payload["checks"]["database"] = {"status": "unavailable"}
        payload["ready"] = all(check["status"] == "healthy" for check in payload["checks"].values())
        return JSONResponse(status_code=200 if payload["ready"] else 503, content=payload)

    @app.get("/health")
    def ready(request: Request):
        try:
            check_database(request.app.state.db)
        except Exception as error:
            # Keep connection strings and credentials out of the public response.
            logger.error("Database readiness failed (%s)", type(error).__name__)
            return JSONResponse(
                status_code=503, content={"status": "unavailable", "database": "unavailable"}
            )
        return {"status": "ok", "database": "connected"}

    return app
