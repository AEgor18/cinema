class UserAlreadyExists(Exception):
    """В Cinema уже есть пользователь с таким email или именем."""


class TemporaryEmailDeliveryError(Exception):
    pass


class ConfirmReject(Exception):
    pass


class InvalidCredentials(Exception):
    pass


class FilmNotFound(Exception):
    pass


class StorageObjectNotFound(Exception):
    pass


class HallNotFound(Exception):
    pass


class ShowtimeOverlap(Exception):
    pass


class InvalidShowtimeSchedule(Exception):
    pass


class ShowtimeNotFound(Exception):
    pass


class InvalidShowtimeRange(Exception):
    pass


class EmptyHall(Exception):
    pass


class ShowtimeSeatIds(Exception):
    pass


class ShowtimeHoldExpired(Exception):
    pass


class ShowtimeBookingClosed(Exception):
    pass


class SeatHoldConflict(Exception):
    pass


class SeatHoldNotFound(Exception):
    pass


class SeatHoldExpired(Exception):
    pass


class SeatHoldEmpty(Exception):
    pass


class OrderNotFound(Exception):
    pass


class SeatHoldAlreadyConfirmed(Exception):
    pass


class AgeConflict(Exception):
    pass


class IdempotencyKeyConflict(Exception):
    pass
