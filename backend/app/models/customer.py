from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Customer(Base):
    """Customer profile for Tata Motors passenger vehicle buyers and owners."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    conversations = relationship(
        "Conversation",
        back_populates="customer",
        passive_deletes=True,
    )
    service_requests = relationship(
        "ServiceRequest",
        back_populates="customer",
        passive_deletes=True,
    )
    test_drive_requests = relationship(
        "TestDriveRequest",
        back_populates="customer",
        passive_deletes=True,
    )
    complaints = relationship(
        "Complaint",
        back_populates="customer",
        passive_deletes=True,
    )
