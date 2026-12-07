"""Reopen slots previously cancelled by failed payments."""

from alembic import op

revision = "0002_reopen_failed_slots"
down_revision = "0001_booking_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE slots AS slot
        SET status = 'OPEN', current_booking_id = NULL, hold_expires_at = NULL
        FROM bookings AS booking
        WHERE slot.status = 'CANCELLED'
          AND slot.current_booking_id = booking.id
          AND slot.id = booking.slot_id
          AND booking.status = 'CANCELLED'
          AND EXISTS (
              SELECT 1 FROM payment_attempts AS payment
              WHERE payment.booking_id = booking.id AND payment.status = 'FAILED'
          )
    """)


def downgrade() -> None:
    # Slots may have been booked again after reopening. Preserve those changes.
    pass
