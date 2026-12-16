"""FastAPI 應用程式進入點。"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, load_settings
from app.database import Base, create_db_engine, create_session_factory
from app.errors import register_exception_handlers
from app.routers import items, reservations
from app.schemas import HealthResponse


def create_app(settings: Settings | None = None) -> FastAPI:
    """建立並初始化 StockLock FastAPI 應用程式實例。"""
    resolved_settings = settings or load_settings()
    engine = create_db_engine(
        database_url=resolved_settings.database_url,
        busy_timeout_ms=resolved_settings.sqlite_busy_timeout_ms,
    )
    session_factory = create_session_factory(engine)

    # 確保資料表於應用程式建立時就緒
    Base.metadata.create_all(bind=engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        Base.metadata.create_all(bind=engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="StockLock API",
        description="社群賣家限時庫存保留與防超賣後端 MVP",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    register_exception_handlers(app)
    app.include_router(items.router)
    app.include_router(reservations.router)

    @app.get("/health", response_model=HealthResponse, tags=["system"], summary="健康檢查")
    def health_check() -> HealthResponse:
        return HealthResponse(status="ok")

    return app


app = create_app()
