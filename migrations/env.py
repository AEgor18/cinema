import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import Base
from app.models.auth_session import AuthSession  # noqa: F401
from app.models.email_verification_outbox import EmailVerificationOutbox  # noqa: F401
from app.models.email_verification_token import EmailVerificationToken  # noqa: F401
from app.models.film import Film  # noqa: F401
from app.models.hall import Hall  # noqa: F401
from app.models.order import Order  # noqa: F401
from app.models.order_event_outbox import OrderEventBox  # noqa: F401
from app.models.refresh_token import RefreshToken  # noqa: F401
from app.models.seat import Seat  # noqa: F401
from app.models.seat_hold import SeatHold  # noqa: F401
from app.models.seat_hold_request import SeatHoldRequest  # noqa: F401
from app.models.showtime import Showtime  # noqa: F401
from app.models.showtime_seat import ShowtimeSeat  # noqa: F401
from app.models.ticket import Ticket  # noqa: F401
from app.models.user import User  # noqa: F401

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)

    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
