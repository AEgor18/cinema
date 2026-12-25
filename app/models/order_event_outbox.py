from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, Enum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class OrderEventBoxType(StrEnum):
    ORDER_CONFIRMED = "order.confirmed"


class OrderEventBox(Base):
    __tablename__ = "order_event_box"
    __table_args__ = (UniqueConstraint("order_id", "event_type", name="uq_order_id_event_type"),)

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    event_type: Mapped[OrderEventBoxType] = mapped_column(
        Enum(
            OrderEventBoxType,
            name="ck_event_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [event.value for event in enum],
        )
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
