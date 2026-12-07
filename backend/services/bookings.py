from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, func, select, type_coerce
from sqlalchemy.orm import Session

from backend.models import Booking, BookingStatus, PaymentAttempt, PaymentStatus, Slot, SlotStatus
from backend.services.payment_gateway import PaymentGateway


class BookingNotFound(Exception):
    pass


class HoldExpired(Exception):
    pass


@dataclass(frozen=True)
class BookingState:
    booking_id: UUID
    slot_id: UUID
    status: BookingStatus
    hold_expires_at: datetime | None = None


def lookup_booking(session: Session, booking_id: UUID, patient_id: str) -> BookingState:
    """Return the patient's booking state, with elapsed holds shown as expired."""
    # One query reads the booking and its slot from the same database snapshot.
    row = session.execute(
        select(Booking, Slot, type_coerce(func.statement_timestamp(), DateTime(timezone=True)))
        .join(Slot, Booking.slot_id == Slot.id)
        .where(Booking.id == booking_id, Booking.patient_id == patient_id)
    ).one_or_none()
    if row is None:
        raise BookingNotFound
    booking, slot, now = row
    if booking.status != BookingStatus.HELD:
        return BookingState(booking_id, slot.id, booking.status)
    deadline = slot.hold_expires_at
    if (
        slot.status != SlotStatus.HELD
        or slot.current_booking_id != booking_id
        or deadline is None
        or deadline <= now
    ):
        return BookingState(booking_id, slot.id, BookingStatus.EXPIRED)
    return BookingState(booking_id, slot.id, BookingStatus.HELD, deadline)


def pay_for_booking(
    session: Session, booking_id: UUID, patient_id: str, gateway: PaymentGateway, payment_token: str
) -> BookingState:
    """Attempt payment and finalize the booking if its hold is still valid."""
    with session.begin():
        state = lookup_booking(session, booking_id, patient_id)
    if state.status in (BookingStatus.CONFIRMED, BookingStatus.CANCELLED):
        return state
    if state.status != BookingStatus.HELD:
        raise HoldExpired

    # A slow gateway must not hold the slot lock or a database transaction open.
    reference = f"booking-{booking_id}"
    succeeded = gateway.charge(reference, payment_token)

    with session.begin():
        slot = session.get_one(Slot, state.slot_id, with_for_update=True)
        booking = session.get_one(Booking, booking_id)
        # A competing payment request can finalize the booking while the gateway is running.
        if booking.status in (BookingStatus.CONFIRMED, BookingStatus.CANCELLED):
            return BookingState(booking_id, slot.id, booking.status)

        now: datetime = session.execute(select(func.clock_timestamp())).scalar_one()
        # Recheck ownership and expiry because the slot may have been claimed during payment.
        if (
            booking.status != BookingStatus.HELD
            or slot.status != SlotStatus.HELD
            or slot.current_booking_id != booking_id
            or slot.hold_expires_at is None
            or slot.hold_expires_at <= now
        ):
            raise HoldExpired

        booking_status = BookingStatus.CONFIRMED if succeeded else BookingStatus.CANCELLED
        session.add(PaymentAttempt(
            booking_id=booking_id,
            gateway_reference=reference,
            status=PaymentStatus.SUCCEEDED if succeeded else PaymentStatus.FAILED,
            completed_at=now,
        ))
        booking.status = booking_status
        # Keep the failed booking for history and free the slot for another claim.
        slot.status = SlotStatus.CONFIRMED if succeeded else SlotStatus.OPEN
        if not succeeded:
            slot.current_booking_id = None
        slot.hold_expires_at = None
        return BookingState(booking_id, slot.id, booking_status)
