from asyncio import Event, create_task
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import create_engine

from backend.config import Settings
from backend.controllers.bookings import router as bookings_router
from backend.controllers.slots import router as slots_router
from backend.database import database_url
from backend.services.hold_cleanup import run_hold_cleanup


class HealthResponse(BaseModel):
    status: str


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API using supplied settings or defaults from the environment."""
    app_settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Start the database and cleanup worker when configured, then shut both down."""
        engine = (
            create_engine(database_url(app_settings), pool_pre_ping=True)
            if app_settings.database_url is not None
            else None
        )
        app.state.engine = engine
        stop_cleanup = Event()
        cleanup_task = (
            create_task(run_hold_cleanup(engine, app_settings.hold_cleanup_interval_seconds, stop_cleanup))
            if engine is not None
            else None
        )
        try:
            yield
        finally:
            stop_cleanup.set()
            try:
                if cleanup_task is not None:
                    await cleanup_task
            finally:
                if engine is not None:
                    engine.dispose()

    app = FastAPI(title="Appointment Booking API", lifespan=lifespan)
    app.state.settings = app_settings
    app.include_router(slots_router)
    app.include_router(bookings_router)

    @app.get("/health")
    def health() -> HealthResponse:
        # Report that the API process is responding, even without a database.
        return HealthResponse(status="ok")

    return app


app = create_app()
