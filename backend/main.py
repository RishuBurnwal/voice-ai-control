"""FastAPI application factory; refuses to start without a reachable database."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import Settings
from backend.database import check_database, create_pool
from backend.telephony.twilio_provider import create_twilio_router

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = create_pool(settings)
        app.state.db = pool
        try:
            pool.open()
            await asyncio.to_thread(pool.wait, timeout=settings.db_startup_timeout)
            await asyncio.to_thread(check_database, pool)
            logger.info("PostgreSQL connection verified")
            yield
        finally:
            await asyncio.to_thread(pool.close)

    app = FastAPI(title="AI Voice IVR API", version="0.1.0", lifespan=lifespan)
    app.include_router(create_twilio_router(settings))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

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
