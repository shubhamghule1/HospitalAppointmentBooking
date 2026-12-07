from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, UniqueConstraint
from sqlalchemy import func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SlotStatus(StrEnum):
    OPEN = "OPEN"
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class BookingStatus(StrEnum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class PaymentStatus(StrEnum):
    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class Slot(Base):
    __tablename__ = "slots"
    __table_args__ = (
        UniqueConstraint("provider_id", "starts_at", name="uq_slots_provider_start"),
        CheckConstraint("ends_at > starts_at", name="ck_slots_time_order"),
        CheckConstraint(
            "(status = 'HELD' AND current_booking_id IS NOT NULL "
            "AND hold_expires_at IS NOT NULL AND hold_expires_at <= starts_at) OR "
            "(status <> 'HELD' AND hold_expires_at IS NULL "
            "AND (status <> 'OPEN' OR current_booking_id IS NULL))",
            name="ck_slots_hold_fields",
        ),
        Index("ix_slots_start", "starts_at"),
        Index("ix_slots_expiring_holds", "hold_expires_at", postgresql_where=text("status = 'HELD'")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider_id: Mapped[str]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[SlotStatus] = mapped_column(
        Enum(SlotStatus, name="slot_status", native_enum=False, create_constraint=True),
        server_default=SlotStatus.OPEN,
    )
    current_booking_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("bookings.id", name="fk_slots_current_booking", use_alter=True)
    )
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # Allow one active booking per slot while keeping expired and cancelled bookings.
        Index(
            "uq_bookings_active_slot",
            "slot_id",
            unique=True,
            postgresql_where=text("status IN ('HELD', 'CONFIRMED')"),
        ),
        Index("ix_bookings_slot", "slot_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slot_id: Mapped[UUID] = mapped_column(ForeignKey("slots.id"))
    patient_id: Mapped[str]
    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus, name="booking_status", native_enum=False, create_constraint=True)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        UniqueConstraint("gateway_reference", name="uq_payment_attempts_gateway_reference"),
        Index("ix_payment_attempts_booking", "booking_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(ForeignKey("bookings.id"))
    gateway_reference: Mapped[str]
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status", native_enum=False, create_constraint=True),
        server_default=PaymentStatus.PENDING,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
