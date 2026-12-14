from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Film(Base):
    __tablename__ = "films"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="duration_movie_positive"),
        CheckConstraint("minimum_age >= 0", name="not_negative_age"),
    )

    title: Mapped[str]
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
    duration_minutes: Mapped[int]
    minimum_age: Mapped[int]
    is_active: Mapped[bool] = mapped_column(server_default="true")
    poster_object_key: Mapped[str]
