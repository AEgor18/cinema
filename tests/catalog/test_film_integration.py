import os
from collections.abc import AsyncIterator
from uuid import uuid4, uuid7

import pytest
from asyncpg import CheckViolationError, NotNullViolationError
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import make_engine, make_session_factory
from app.models.film import Film
from app.repositories.films import FilmRepository

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def film_session() -> AsyncIterator[AsyncSession]:
    database_url = os.getenv("CINEMA_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set CINEMA_TEST_DATABASE_URL to run the PostgreSQL integration tests")

    url = make_url(database_url)
    if url.drivername != "postgresql+asyncpg" or not (url.database or "").endswith("_test"):
        pytest.fail("Use a dedicated postgresql+asyncpg database with a name ending in _test")

    engine = make_engine(database_url)
    factory = make_session_factory(engine)
    try:
        async with factory() as session:
            yield session
    finally:
        await engine.dispose()


async def test_film_defaults_and_duplicate_titles(film_session: AsyncSession) -> None:
    first = Film(
        title="Test Film",
        duration_minutes=100,
        minimum_age=0,
        poster_object_key="film-posters/first.webp",
    )
    second = Film(
        title=first.title,
        duration_minutes=95,
        minimum_age=12,
        poster_object_key="film-posters/second.webp",
    )
    film_session.add_all([first, second])
    await film_session.flush()

    assert first.id.version == second.id.version == 7
    assert first.id != second.id
    assert first.is_active is True
    assert first.created_at.tzinfo is not None
    assert first.description is None


@pytest.mark.parametrize(
    ("field", "value", "expected_error"),
    [
        ("duration_minutes", 0, CheckViolationError),
        ("duration_minutes", -1, CheckViolationError),
        ("minimum_age", -1, CheckViolationError),
        ("poster_object_key", None, NotNullViolationError),
    ],
)
async def test_film_database_rejects_invalid_values(
    film_session: AsyncSession,
    field: str,
    value: int | None,
    expected_error: type[Exception],
) -> None:
    values = {
        "title": "Test Film",
        "duration_minutes": 100,
        "minimum_age": 0,
        "poster_object_key": "film-posters/test.webp",
        field: value,
    }
    film_session.add(Film(**values))

    with pytest.raises(IntegrityError) as error:
        await film_session.flush()

    assert isinstance(error.value.driver_exception, expected_error)


async def test_get_film_by_id_finds_archived_record_and_handles_missing(
    film_session: AsyncSession,
) -> None:
    film = Film(
        title="Archived Test Film",
        duration_minutes=100,
        minimum_age=0,
        poster_object_key="film-posters/archived.webp",
        is_active=False,
    )
    film_session.add(film)
    await film_session.flush()

    repository = FilmRepository(film_session)
    assert await repository.get_by_id(film.id) is film
    assert await repository.get_by_id(uuid4()) is None


async def test_film_catalog_paginates_active_rows_by_title_and_id(
    film_session: AsyncSession,
) -> None:
    title_prefix = f"Test catalog {uuid4().hex}"
    first_id, second_id = sorted((uuid7(), uuid7()))
    third_id = uuid7()
    rows = [
        (third_id, f"{title_prefix} B", True),
        (second_id, f"{title_prefix} A", True),
        (uuid7(), f"{title_prefix} A", False),
        (first_id, f"{title_prefix} A", True),
    ]
    film_session.add_all(
        Film(
            id=film_id,
            title=title,
            duration_minutes=90,
            minimum_age=0,
            poster_object_key=f"film-posters/{film_id}.webp",
            is_active=active,
        )
        for film_id, title, active in rows
    )
    await film_session.flush()
    preceding = await film_session.scalar(
        select(func.count())
        .select_from(Film)
        .where(Film.is_active.is_(True), Film.title < f"{title_prefix} A")
    )
    assert preceding is not None

    repository = FilmRepository(film_session)
    first_page = await repository.list_active(limit=2, offset=preceding)
    second_page = await repository.list_active(limit=1, offset=preceding + 2)

    assert [film.id for film in first_page] == [first_id, second_id]
    assert [film.id for film in second_page] == [third_id]
