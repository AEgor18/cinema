import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status

from app.adapters.s3_storage import S3ObjectStorage
from app.core.config import get_settings, get_storage_settings
from app.core.db import make_engine, make_session_factory
from app.routers.auth import router as auth_router
from app.routers.film import router as film_router
from app.routers.hall import router as hall_router
from app.routers.order import router as order_router
from app.routers.showtime import router as showtime_router
from app.routers.user import router as user_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    storage_settings = get_storage_settings()

    engine = make_engine(settings.database_url)

    try:
        s3_object_storage = S3ObjectStorage(
            endpoint_url=str(storage_settings.s3_endpoint_url),
            bucket=storage_settings.s3_bucket,
            access_key=storage_settings.s3_access_key.get_secret_value(),
            secret_key=storage_settings.s3_secret_key.get_secret_value(),
        )
        try:
            app.state.session_factory = make_session_factory(engine)

            app.state.s3_object_storage = s3_object_storage
            yield
        finally:
            await asyncio.to_thread(s3_object_storage.close)
    finally:
        await engine.dispose()


app = FastAPI(title="Cinema API", lifespan=lifespan)
app.include_router(user_router)
app.include_router(auth_router)
app.include_router(film_router)
app.include_router(hall_router)
app.include_router(showtime_router)
app.include_router(order_router)


@app.get("/health", status_code=status.HTTP_200_OK)
def check_health():
    return {"status": "ok"}
