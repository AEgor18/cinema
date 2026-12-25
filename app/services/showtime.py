from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.exceptions import (
    AgeConflict,
    EmptyHall,
    FilmNotFound,
    HallNotFound,
    IdempotencyKeyConflict,
    InvalidShowtimeRange,
    InvalidShowtimeSchedule,
    OrderNotFound,
    SeatHoldAlreadyConfirmed,
    SeatHoldConflict,
    SeatHoldEmpty,
    SeatHoldExpired,
    SeatHoldNotFound,
    ShowtimeBookingClosed,
    ShowtimeNotFound,
    ShowtimeSeatIds,
)
from app.models.order import Order
from app.models.seat import SeatType
from app.models.seat_hold import SeatHold
from app.models.showtime import Showtime, ShowtimeStatus
from app.models.showtime_seat import ShowtimeSeat
from app.models.ticket import Ticket
from app.repositories.film import FilmRepository
from app.repositories.hall import HallRepository
from app.repositories.order import OrderRepository
from app.repositories.order_event_outbox import OrderEventOutboxRepository
from app.repositories.seat import SeatRepository
from app.repositories.seat_hold import SeatHoldRepository
from app.repositories.seat_hold_request import SeatHoldRequestRepository
from app.repositories.showtime import ShowtimeRepository
from app.repositories.showtime_seat import ShowtimeSeatRepository
from app.repositories.ticket import TicketRepository
from app.schemas.order import FullOrderRead
from app.schemas.showtime import ShowtimeCreate
from app.schemas.showtime_seat import ShowtimeSeatRead
from app.schemas.ticket import TicketRead
from app.utils.age import get_age


class ShowtimeService:
    def __init__(
        self,
        showtime_repository: ShowtimeRepository,
        film_repository: FilmRepository,
        hall_repository: HallRepository,
        showtime_seat_repository: ShowtimeSeatRepository,
        seat_repository: SeatRepository,
        seat_hold_repository: SeatHoldRepository,
        order_repository: OrderRepository,
        ticket_repository: TicketRepository,
        idempotency_repository: SeatHoldRequestRepository,
        order_event_box: OrderEventOutboxRepository,
    ) -> None:
        self._showtime_repository = showtime_repository
        self._film_repository = film_repository
        self._hall_repository = hall_repository
        self._showtime_seat_repository = showtime_seat_repository
        self._seat_repository = seat_repository
        self._seat_hold_repository = seat_hold_repository
        self._order_repository = order_repository
        self._ticket_repository = ticket_repository
        self._idempotency_repository = idempotency_repository
        self._order_event_box = order_event_box

    async def check_age(self, film_id: UUID, user_birthdate: date, event_date: datetime) -> None:
        film = await self._film_repository.get_by_id(film_id)

        if film is None:
            raise FilmNotFound

        date = event_date.astimezone(ZoneInfo("Europe/Moscow")).date()
        age = get_age(user_birthdate, date)

        if age < film.minimum_age:
            raise AgeConflict

    async def create(self, data: ShowtimeCreate) -> Showtime:
        film = await self._film_repository.get_active_by_id(data.film_id)

        if film is None:
            raise FilmNotFound

        hall = await self._hall_repository.get_active_by_id(data.hall_id)

        if hall is None:
            raise HallNotFound

        local_start = data.starts_at.astimezone(ZoneInfo("Europe/Moscow"))
        local_end = local_start + timedelta(minutes=film.duration_minutes)
        hall_available_at = local_end + timedelta(minutes=30)

        opening = local_start.replace(hour=10, minute=0, second=0, microsecond=0)
        closing = local_start.replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        ) + timedelta(days=1)

        if local_start < opening or hall_available_at > closing:
            raise InvalidShowtimeSchedule

        if data.booking_closes_at > data.starts_at:
            raise InvalidShowtimeSchedule

        showtime = Showtime(
            film_id=data.film_id,
            hall_id=data.hall_id,
            starts_at=data.starts_at,
            ends_at=local_end,
            hall_available_at=hall_available_at,
            booking_closes_at=data.booking_closes_at,
        )

        seats = await self._seat_repository.get_list_active(data.hall_id)

        if not seats:
            raise EmptyHall

        saved_showtime = await self._showtime_repository.add_showtime(showtime)

        showtime_seats = [
            ShowtimeSeat(
                showtime_id=saved_showtime.id,
                seat_id=seat.id,
                row_number=seat.row_number,
                seat_number=seat.seat_number,
                seat_type=seat.seat_type,
                price_rub=data.standard_price_rub
                if seat.seat_type is SeatType.STANDARD
                else data.vip_price_rub,
            )
            for seat in seats
        ]
        await self._showtime_seat_repository.add_many(showtime_seats)

        return saved_showtime

    async def get_by_id(self, showtime_id: UUID) -> Showtime:
        showtime = await self._showtime_repository.get_by_id(showtime_id)

        if showtime is None:
            raise ShowtimeNotFound

        return showtime

    async def get_showtimes(
        self, film_id: UUID, start_time: datetime | None = None, end_time: datetime | None = None
    ) -> list[Showtime]:
        film = await self._film_repository.get_active_by_id(film_id)

        if film is None:
            raise FilmNotFound

        if start_time is not None and end_time is not None and start_time >= end_time:
            raise InvalidShowtimeRange

        return await self._showtime_repository.get_showtimes_by_film(film_id, start_time, end_time)

    async def hold_seats(
        self,
        *,
        user_id: UUID,
        showtime_id: UUID,
        seat_ids: list[UUID],
        user_birthdate: date,
        idempotency_key: str | None = None,
    ) -> SeatHold:
        if not seat_ids or len(set(seat_ids)) != len(seat_ids):
            raise ShowtimeSeatIds
        showtime = await self.get_by_id(showtime_id)

        idempotency_hold = None

        if idempotency_key is not None:
            sorted_seat_ids = sorted(seat_ids)
            idempotency_hold = await self._idempotency_repository.try_claim(
                user_id, idempotency_key, showtime_id, sorted_seat_ids
            )

            if idempotency_hold is None:
                existing_hold = await self._idempotency_repository.get_by_key(
                    user_id, idempotency_key
                )

                if existing_hold is None:
                    raise RuntimeError("Claimed idempotency key could not be loaded")
                if (
                    existing_hold.showtime_id != showtime_id
                    or existing_hold.seat_ids != sorted_seat_ids
                ):
                    raise IdempotencyKeyConflict

                if existing_hold.hold_id is None:
                    raise RuntimeError("Stored idempotency request has no hold")
                seat_hold = await self._seat_hold_repository.get_by_id(
                    user_id, existing_hold.hold_id
                )
                if seat_hold is None:
                    raise RuntimeError("Stored idempotency request references an unavailable hold")
                return seat_hold

        seats = await self._showtime_seat_repository.lock_seats(showtime_id, seat_ids)

        if len(seats) != len(seat_ids):
            raise ShowtimeSeatIds

        if await self._ticket_repository.has_tickets_for_seats(list(seat.id for seat in seats)):
            raise SeatHoldConflict

        hold_ids_set = set()

        for seat in seats:
            hold_ids_set.add(seat.hold_id)

        hold_ids = list(hold_id for hold_id in hold_ids_set if hold_id is not None)

        if len(hold_ids) != 0:
            hold_seats = await self._seat_hold_repository.get_by_ids(hold_ids)
        else:
            hold_seats = {}

        now = datetime.now(UTC)

        if showtime.booking_closes_at <= now or showtime.status == ShowtimeStatus.CANCELLED:
            raise ShowtimeBookingClosed

        for hold in hold_seats.values():
            if hold.expires_at > now:
                raise SeatHoldConflict

        await self.check_age(showtime.film_id, user_birthdate, showtime.starts_at)

        seat_hold = await self._seat_hold_repository.add_hold(
            SeatHold(
                user_id=user_id,
                showtime_id=showtime_id,
                created_at=now,
                expires_at=now + timedelta(minutes=10),
            )
        )

        if idempotency_hold is not None:
            idempotency_hold.hold_id = seat_hold.id

        for seat in seats:
            seat.hold_id = seat_hold.id

        return seat_hold

    async def confirm_hold(
        self, *, user_id: UUID, showtime_id: UUID, hold_id: UUID, user_birthdate: date
    ) -> Order:
        seat_hold = await self._seat_hold_repository.get_by_id_for_update(hold_id)

        if (
            seat_hold is None
            or seat_hold.user_id != user_id
            or seat_hold.showtime_id != showtime_id
        ):
            raise SeatHoldNotFound

        order = await self._order_repository.get_by_hold_id(seat_hold.id)

        if order is not None:
            return order

        showtime_seats = await self._showtime_seat_repository.lock_by_hold_id(showtime_id, hold_id)
        showtime = await self.get_by_id(showtime_id)
        now = datetime.now(UTC)

        if showtime.booking_closes_at <= now or showtime.status == ShowtimeStatus.CANCELLED:
            raise ShowtimeBookingClosed
        if seat_hold.expires_at <= now:
            raise SeatHoldExpired
        if not showtime_seats:
            raise SeatHoldEmpty

        await self.check_age(showtime.film_id, user_birthdate, showtime.starts_at)

        created_order = await self._order_repository.add_order(
            Order(user_id=user_id, showtime_id=showtime_id, hold_id=hold_id)
        )

        tickets = list(
            Ticket(
                order_id=created_order.id,
                showtime_seat_id=seat.id,
                showtime_id=showtime_id,
                price_rub=seat.price_rub,
            )
            for seat in showtime_seats
        )

        await self._ticket_repository.add_tickets(tickets)

        for seat in showtime_seats:
            seat.hold_id = None

        await self._order_event_box.add_order_confirmed(created_order.id)

        return created_order

    async def get_seats_with_availability(self, showtime_id: UUID) -> list[ShowtimeSeatRead]:
        await self.get_by_id(showtime_id)

        now = datetime.now(UTC)
        seats = await self._showtime_seat_repository.get_seats_with_availability(showtime_id, now)

        return [
            ShowtimeSeatRead(
                id=seat.id,
                showtime_id=showtime_id,
                seat_id=seat.seat_id,
                row_number=seat.row_number,
                seat_number=seat.seat_number,
                seat_type=seat.seat_type,
                price_rub=seat.price_rub,
                is_available=availability,
            )
            for seat, availability in seats
        ]

    async def get_orders(self, user_id: UUID, limit: int, offset: int) -> list[Order]:
        return await self._order_repository.get_orders(user_id, limit, offset)

    async def get_order_by_id(self, user_id: UUID, order_id: UUID) -> FullOrderRead:
        order = await self._order_repository.get_order_by_id(user_id, order_id)

        if order is None:
            raise OrderNotFound

        tickets = await self._ticket_repository.get_tickets(order_id)

        return FullOrderRead(
            order_id=order.id,
            showtime_id=order.showtime_id,
            hold_id=order.hold_id,
            created_at=order.created_at,
            tickets=[
                TicketRead(
                    id=ticket.id,
                    order_id=ticket.order_id,
                    showtime_seat_id=ticket.showtime_seat_id,
                    showtime_id=ticket.showtime_id,
                    price_rub=ticket.price_rub,
                    created_at=ticket.created_at,
                    row_number=row_number,
                    seat_number=seat_number,
                )
                for ticket, row_number, seat_number in tickets
            ],
        )

    async def cancel_hold(self, *, user_id: UUID, showtime_id: UUID, hold_id: UUID) -> None:
        seat_hold = await self._seat_hold_repository.get_by_id_for_update(hold_id)

        if (
            seat_hold is None
            or seat_hold.user_id != user_id
            or seat_hold.showtime_id != showtime_id
        ):
            raise SeatHoldNotFound

        order = await self._order_repository.get_by_hold_id(hold_id)

        if order is not None:
            raise SeatHoldAlreadyConfirmed

        seats = await self._showtime_seat_repository.lock_by_hold_id(showtime_id, hold_id)

        for seat in seats:
            seat.hold_id = None
