from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.seat_hold_request import SeatHoldRequest


class SeatHoldRequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def try_claim(
        self, user_id: UUID, key: str, showtime_id: UUID, seat_ids: list[UUID]
    ) -> SeatHoldRequest | None:
        stmt = (
            insert(SeatHoldRequest)
            .values(user_id=user_id, key=key, showtime_id=showtime_id, seat_ids=seat_ids)
            .on_conflict_do_nothing(constraint="uq_seat_hold_requests_user_key")
            .returning(SeatHoldRequest)
        )

        return await self._session.scalar(stmt)

    async def get_by_key(self, user_id: UUID, key: str) -> SeatHoldRequest | None:
        stmt = select(SeatHoldRequest).where(
            SeatHoldRequest.user_id == user_id, SeatHoldRequest.key == key
        )

        return await self._session.scalar(stmt)
