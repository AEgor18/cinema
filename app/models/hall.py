from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import DateTime, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Hall(Base):
    __tablename__ = "halls"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid7)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(server_default="True")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
