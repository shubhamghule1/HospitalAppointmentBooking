from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, func, select
from sqlalchemy.dialects.postgresql import insert

from backend.database import database_url
from backend.models import Slot


def seed_slots() -> int:
    """Add a week of demo slots starting tomorrow and return the number inserted."""
    clinic_zone = ZoneInfo("Asia/Kolkata")
    engine = create_engine(database_url())
    with engine.begin() as connection:
        today: datetime = connection.execute(select(func.clock_timestamp())).scalar_one()
        first_day = today.astimezone(clinic_zone).date() + timedelta(days=1)
        slots = []
        for day_offset in range(7):
            day = first_day + timedelta(days=day_offset)
            for provider_id in ("provider-1", "provider-2"):
                for start_time in (time(9), time(9, 30), time(10)):
                    starts_at = datetime.combine(day, start_time, clinic_zone)
                    slots.append(
                        {"provider_id": provider_id, "starts_at": starts_at,
                         "ends_at": starts_at + timedelta(minutes=30)}
                    )
        statement = insert(Slot).values(slots).on_conflict_do_nothing(
            constraint="uq_slots_provider_start"
        ).returning(Slot.id)
        return len(connection.execute(statement).all())


if __name__ == "__main__":
    print(f"Inserted {seed_slots()} demo slots")
