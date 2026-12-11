from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.hall import Hall
from app.models.seat import Seat, SeatType
from app.schemas.hall import HallRead
from app.schemas.seat import SeatRead


def test_hall_read_converts_orm_and_exposes_public_fields():
    hall = Hall(id=uuid4(), name="Hall 1", is_active=True)
    assert HallRead.model_validate(hall).model_dump(mode="json") == {
        "id": str(hall.id),
        "name": "Hall 1",
    }


@pytest.mark.parametrize("seat_type", list(SeatType))
def test_seat_read_converts_orm_and_serializes_enum_value(seat_type):
    seat = Seat(
        id=uuid4(),
        hall_id=uuid4(),
        row_number=1,
        seat_number=2,
        seat_type=seat_type,
        is_active=True,
    )
    assert SeatRead.model_validate(seat).model_dump(mode="json") == {
        "id": str(seat.id),
        "row_number": 1,
        "seat_number": 2,
        "seat_type": seat_type.value,
    }


def test_seat_read_rejects_unknown_category():
    with pytest.raises(ValidationError):
        SeatRead(id=uuid4(), row_number=1, seat_number=1, seat_type="unknown")
