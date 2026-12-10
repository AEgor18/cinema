from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status

from app.core.config import get_settings
from app.core.db import make_engine, make_session_factory
from app.routers.auth import router as auth_router
from app.routers.user import router as user_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = make_engine(settings.database_url)

    try:
        app.state.session_factory = make_session_factory(engine)
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="Cinema API", lifespan=lifespan)
app.include_router(user_router)
app.include_router(auth_router)


@app.get("/health", status_code=status.HTTP_200_OK)
def check_health():
    return {"status": "ok"}
