"""Create slots, bookings, and payment attempts."""

import sqlalchemy as sa
from alembic import op

revision = "0001_booking_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the appointment, booking, and payment tables with their constraints."""
    op.create_table(
        "slots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("provider_id", sa.String(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(9), nullable=False, server_default="OPEN"),
        sa.Column("current_booking_id", sa.Uuid()),
        sa.Column("hold_expires_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('OPEN', 'HELD', 'CONFIRMED', 'CANCELLED')", name="slot_status"),
        sa.UniqueConstraint("provider_id", "starts_at", name="uq_slots_provider_start"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_slots_time_order"),
        sa.CheckConstraint(
            "(status = 'HELD' AND current_booking_id IS NOT NULL "
            "AND hold_expires_at IS NOT NULL AND hold_expires_at <= starts_at) OR "
            "(status <> 'HELD' AND hold_expires_at IS NULL "
            "AND (status <> 'OPEN' OR current_booking_id IS NULL))",
            name="ck_slots_hold_fields",
        ),
    )
    op.create_index("ix_slots_start", "slots", ["starts_at"])
    op.create_index(
        "ix_slots_expiring_holds", "slots", ["hold_expires_at"],
        postgresql_where=sa.text("status = 'HELD'"),
    )
    op.create_table(
        "bookings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("slot_id", sa.Uuid(), sa.ForeignKey("slots.id"), nullable=False),
        sa.Column("patient_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(9), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('HELD', 'CONFIRMED', 'CANCELLED', 'EXPIRED')", name="booking_status"
        ),
    )
    op.create_foreign_key("fk_slots_current_booking", "slots", "bookings", ["current_booking_id"], ["id"])
    op.create_index("ix_bookings_slot", "bookings", ["slot_id"])
    op.create_index(
        "uq_bookings_active_slot", "bookings", ["slot_id"], unique=True,
        postgresql_where=sa.text("status IN ('HELD', 'CONFIRMED')"),
    )
    op.create_table(
        "payment_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("booking_id", sa.Uuid(), sa.ForeignKey("bookings.id"), nullable=False),
        sa.Column("gateway_reference", sa.String(), nullable=False),
        sa.Column("status", sa.String(9), nullable=False, server_default="PENDING"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('PENDING', 'SUCCEEDED', 'FAILED')", name="payment_status"),
        sa.UniqueConstraint("gateway_reference", name="uq_payment_attempts_gateway_reference"),
    )
    op.create_index("ix_payment_attempts_booking", "payment_attempts", ["booking_id"])


def downgrade() -> None:
    """Drop the booking schema in foreign-key dependency order."""
    op.drop_table("payment_attempts")
    op.drop_constraint("fk_slots_current_booking", "slots", type_="foreignkey")
    op.drop_table("bookings")
    op.drop_table("slots")
