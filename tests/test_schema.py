import os
from collections.abc import Sequence
from uuid import UUID

import pytest
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from backend.models import BookingStatus, SlotStatus


@pytest.fixture
def database() -> Engine:
    """Connect schema tests to the migrated and seeded test database."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url is None:
        pytest.skip("Set TEST_DATABASE_URL to a migrated, seeded test database")
    return create_engine(url)


def test_status_values() -> None:
    """Check the slot status set and the stored value for expired bookings."""
    assert {status.value for status in SlotStatus} == {
        "OPEN", "HELD", "CONFIRMED", "CANCELLED"
    }
    assert BookingStatus.EXPIRED.value == "EXPIRED"


def test_seeded_schema(database: Engine) -> None:
    """Check that the booking tables and future demo appointments exist."""
    assert {"slots", "bookings", "payment_attempts"} <= set(
        inspect(database).get_table_names()
    )
    with database.connect() as connection:
        providers: Sequence[str] = connection.execute(text("""
            SELECT DISTINCT provider_id FROM slots
            WHERE status = 'OPEN' AND starts_at > clock_timestamp()
              AND ends_at - starts_at = interval '30 minutes'
        """)).scalars().all()
    assert len(providers) >= 2


def test_database_enforces_hold_fields_and_unique_active_booking(database: Engine) -> None:
    """Verify that PostgreSQL rejects incomplete holds and duplicate active bookings."""
    with database.connect() as connection:
        transaction = connection.begin()
        try:
            slot_id: UUID = connection.execute(text("SELECT id FROM slots LIMIT 1")).scalar_one()
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    text("UPDATE slots SET status = 'HELD' WHERE id = :slot"),
                    {"slot": slot_id},
                )

            insert_booking = text("""
                INSERT INTO bookings (id, slot_id, patient_id, status)
                VALUES (gen_random_uuid(), :slot, :patient, :status)
            """)
            connection.execute(insert_booking, {"slot": slot_id, "patient": "a", "status": "HELD"})
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    insert_booking, {"slot": slot_id, "patient": "b", "status": "CONFIRMED"}
                )
            connection.execute(
                insert_booking, {"slot": slot_id, "patient": "b", "status": "EXPIRED"}
            )
        finally:
            transaction.rollback()
