from datetime import date


def get_age(birth_date: date, event_date: date) -> int:
    age = event_date.year - birth_date.year

    if (event_date.month, event_date.day) < (birth_date.month, birth_date.day):
        age -= 1

    return age
