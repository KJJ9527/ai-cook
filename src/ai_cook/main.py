from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ai_cook.agents.graph import build_graph
from ai_cook.api.routes.auth import router as auth_router
from ai_cook.api.routes.chat import router as chat_router
from ai_cook.api.routes.users import router as users_router
from ai_cook.core.config import get_settings
from ai_cook.infra.db import engine, init_db
from ai_cook.services.chat_service import ChatService


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await init_db()
        app.state.chat_service = ChatService(build_graph())
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(chat_router)

    @app.get("/healthz", tags=["ops"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
