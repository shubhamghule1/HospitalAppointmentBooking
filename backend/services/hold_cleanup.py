import asyncio
import logging
from datetime import datetime

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from backend.models import Slot, SlotStatus
from backend.services.slots import release_expired_hold

logger = logging.getLogger(__name__)
BATCH_SIZE = 100


def release_expired_batch(engine: Engine) -> None:
    """Release a batch of expired holds in one transaction."""
    with Session(engine) as session, session.begin():
        # Skip locked slots so the sweep can keep going while other transactions finish.
        slots = session.scalars(
            select(Slot)
            .where(
                Slot.status == SlotStatus.HELD,
                Slot.hold_expires_at <= func.statement_timestamp(),
            )
            .order_by(Slot.hold_expires_at, Slot.id)
            .limit(BATCH_SIZE)
            .with_for_update(skip_locked=True)
        ).all()
        if not slots:
            return

        now: datetime = session.execute(select(func.clock_timestamp())).scalar_one()
        for slot in slots:
            if slot.status == SlotStatus.HELD and slot.hold_expires_at is not None and slot.hold_expires_at <= now:
                release_expired_hold(session, slot)


async def run_hold_cleanup(engine: Engine, interval_seconds: int, stop: asyncio.Event) -> None:
    """Run periodic cleanup until the app signals shutdown."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
            return
        except TimeoutError:
            pass

        try:
            # SQLAlchemy uses a synchronous driver. Run the sweep off the event loop.
            await asyncio.to_thread(release_expired_batch, engine)
        except Exception:
            logger.exception("Expired hold cleanup failed and will retry on the next interval")
