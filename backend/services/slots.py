from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from backend.models import Booking, BookingStatus, Slot, SlotStatus

CLINIC_ZONE = ZoneInfo("Asia/Kolkata")
AVAILABILITY_DAYS = 14


class SlotNotFound(Exception):
    pass


class SlotUnavailable(Exception):
    pass


def list_available_slots(
    session: Session, day: date | None, provider_id: str | None
) -> Sequence[Slot]:
    """List future openings for a clinic date or the two-week window starting today."""
    now: datetime = session.execute(select(func.clock_timestamp())).scalar_one()
    first_day = day or now.astimezone(CLINIC_ZONE).date()
    days = AVAILABILITY_DAYS if day is None else 1
    starts_at = datetime.combine(first_day, time.min, CLINIC_ZONE)
    ends_at = datetime.combine(first_day + timedelta(days=days), time.min, CLINIC_ZONE)

    # Future slots become available at the hold deadline, even before cleanup runs.
    query = select(Slot).where(
        Slot.starts_at > now,
        Slot.starts_at >= starts_at,
        Slot.starts_at < ends_at,
        or_(
            Slot.status == SlotStatus.OPEN,
            and_(Slot.status == SlotStatus.HELD, Slot.hold_expires_at <= now),
        ),
    )
    if provider_id is not None:
        query = query.where(Slot.provider_id == provider_id)
    return session.scalars(query.order_by(Slot.starts_at, Slot.id)).all()


def create_hold(
    session: Session, slot_id: UUID, patient_id: str, hold_seconds: int
) -> tuple[UUID, datetime]:
    """Reserve a future slot and return the booking ID and hold deadline."""
    with session.begin():
        # FOR UPDATE makes other claims for this slot wait until the transaction finishes.
        slot = session.get(Slot, slot_id, with_for_update=True)
        if slot is None:
            raise SlotNotFound

        # A request can wait on the lock. Read the clock after acquiring it.
        now: datetime = session.execute(select(func.clock_timestamp())).scalar_one()
        if slot.starts_at <= now:
            raise SlotUnavailable

        if slot.status == SlotStatus.HELD:
            if slot.hold_expires_at is None or slot.hold_expires_at > now:
                raise SlotUnavailable
            release_expired_hold(session, slot)
            # Flush EXPIRED so the old booking leaves the unique index before the insert.
            session.flush()
        elif slot.status != SlotStatus.OPEN:
            raise SlotUnavailable

        booking = Booking(slot_id=slot_id, patient_id=patient_id, status=BookingStatus.HELD)
        session.add(booking)
        session.flush()

        booking_id = booking.id
        deadline = min(now + timedelta(seconds=hold_seconds), slot.starts_at)
        slot.status = SlotStatus.HELD
        slot.current_booking_id = booking_id
        slot.hold_expires_at = deadline
    return booking_id, deadline


def release_expired_hold(session: Session, slot: Slot) -> None:
    """Release an expired hold after the caller locks the slot and checks its deadline."""
    if slot.current_booking_id is None:
        raise RuntimeError("Held slot is missing its booking reference")
    old_booking = session.get(Booking, slot.current_booking_id)
    if old_booking is None:
        raise RuntimeError("Held slot references a missing booking")

    old_booking.status = BookingStatus.EXPIRED
    slot.status = SlotStatus.OPEN
    slot.current_booking_id = None
    slot.hold_expires_at = None
