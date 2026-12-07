from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import DateTime, ForeignKey, Integer, LargeBinary, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class EmailVerificationOutbox(Base):
    __tablename__ = "email_verification_outbox"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid7)
    token_id: Mapped[UUID] = mapped_column(
        ForeignKey("email_verification_tokens.id", ondelete="CASCADE"), unique=True
    )
    reservation_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    reserved_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    encrypted_payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
