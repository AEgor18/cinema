from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.showtime_seat import ShowtimeSeat
from app.models.ticket import Ticket


class TicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_tickets(self, tickets: list[Ticket]) -> list[Ticket]:
        self._session.add_all(tickets)
        await self._session.flush()

        return tickets

    async def has_tickets_for_seats(self, seat_ids: list[UUID]) -> bool:
        stmt = select(Ticket).where(Ticket.showtime_seat_id.in_(seat_ids)).exists()
        return bool(await self._session.scalar(select(stmt)))

    async def get_tickets(self, order_id: UUID) -> list[tuple[Ticket, int, int]]:
        stmt = (
            select(Ticket, ShowtimeSeat.row_number, ShowtimeSeat.seat_number)
            .join(ShowtimeSeat, Ticket.showtime_seat_id == ShowtimeSeat.id)
            .where(Ticket.order_id == order_id)
            .order_by(ShowtimeSeat.row_number, ShowtimeSeat.seat_number)
        )

        result = await self._session.execute(stmt)

        return list(result)
