"""Create marketplace and booking tables: salons, services, hours, time-off, bookings, events.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-27

This migration is additive. It never alters or deletes existing rows. On PostgreSQL it also
installs a partial GiST exclusion constraint so two confirmed bookings at the same salon can
never overlap on ``[start_at, occupied_end_at)``. SQLite cannot enforce that constraint; it is a
local development database (ADR-0011) and does not provide production concurrency evidence.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "salons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "description",
            sa.Text(),
            server_default=sa.text("''"),
            nullable=False,
        ),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("is_published", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name="fk_salons_owner_user_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_salons"),
        sa.UniqueConstraint("owner_user_id", name="uq_salons_owner_user_id"),
        sa.UniqueConstraint("slug", name="uq_salons_slug"),
        sa.CheckConstraint(
            "length(name) >= 2 AND length(name) <= 100",
            name="ck_salons_name_length",
        ),
    )

    op.create_table(
        "services",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("salon_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "description",
            sa.String(length=300),
            server_default=sa.text("''"),
            nullable=False,
        ),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column(
            "buffer_after_minutes",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), server_default="IRT", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["salon_id"],
            ["salons.id"],
            name="fk_services_salon_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_services"),
        sa.CheckConstraint(
            "duration_minutes >= 5 AND duration_minutes <= 480",
            name="ck_services_duration_minutes",
        ),
        sa.CheckConstraint(
            "buffer_after_minutes >= 0 AND buffer_after_minutes <= 120",
            name="ck_services_buffer_after_minutes",
        ),
        sa.CheckConstraint("price_minor >= 0", name="ck_services_price_minor"),
    )
    op.create_index("ix_services_salon_active", "services", ["salon_id", "is_active"])

    op.create_table(
        "working_hours",
        sa.Column("salon_id", sa.Uuid(), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("start_time", sa.String(length=5), nullable=False),
        sa.Column("end_time", sa.String(length=5), nullable=False),
        sa.ForeignKeyConstraint(
            ["salon_id"],
            ["salons.id"],
            name="fk_working_hours_salon_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("salon_id", "day_of_week", name="pk_working_hours"),
        sa.CheckConstraint(
            "day_of_week >= 0 AND day_of_week <= 6",
            name="ck_working_hours_day_of_week",
        ),
    )

    op.create_table(
        "time_off",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("salon_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["salon_id"],
            ["salons.id"],
            name="fk_time_off_salon_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_time_off"),
        sa.CheckConstraint("end_at > start_at", name="ck_time_off_range"),
    )
    op.create_index("ix_time_off_salon_start_at", "time_off", ["salon_id", "start_at"])

    op.create_table(
        "bookings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("salon_id", sa.Uuid(), nullable=False),
        sa.Column("customer_user_id", sa.Uuid(), nullable=False),
        sa.Column("service_id", sa.Uuid(), nullable=False),
        sa.Column("salon_name_snapshot", sa.String(length=100), nullable=False),
        sa.Column("salon_slug_snapshot", sa.String(length=120), nullable=False),
        sa.Column("salon_timezone", sa.String(length=64), nullable=False),
        sa.Column("service_name_snapshot", sa.String(length=100), nullable=False),
        sa.Column("duration_minutes_snapshot", sa.Integer(), nullable=False),
        sa.Column("buffer_after_snapshot", sa.Integer(), nullable=False),
        sa.Column("price_minor_snapshot", sa.Integer(), nullable=False),
        sa.Column("currency_snapshot", sa.CHAR(length=3), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("occupied_end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default="confirmed",
            nullable=False,
        ),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.Column("cancellation_reason", sa.String(length=240), nullable=True),
        sa.Column("idempotency_key", sa.String(length=512), nullable=True),
        sa.Column("idempotency_fingerprint", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["salon_id"],
            ["salons.id"],
            name="fk_bookings_salon_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["customer_user_id"],
            ["users.id"],
            name="fk_bookings_customer_user_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["services.id"],
            name="fk_bookings_service_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bookings"),
        sa.UniqueConstraint(
            "customer_user_id",
            "idempotency_key",
            name="uq_bookings_customer_idempotency_key",
        ),
        sa.CheckConstraint(
            "status IN ('confirmed', 'completed', 'cancelled_by_customer', "
            "'cancelled_by_owner', 'no_show')",
            name="ck_bookings_status",
        ),
        sa.CheckConstraint("end_at > start_at", name="ck_bookings_end_after_start"),
        sa.CheckConstraint(
            "occupied_end_at >= end_at",
            name="ck_bookings_occupied_end",
        ),
    )
    op.create_index("ix_bookings_salon_start_at", "bookings", ["salon_id", "start_at"])
    op.create_index(
        "ix_bookings_customer_start_at",
        "bookings",
        ["customer_user_id", "start_at"],
    )
    op.create_index("ix_bookings_salon_status", "bookings", ["salon_id", "status"])

    op.create_table(
        "booking_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("actor_role", sa.String(length=20), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.id"],
            name="fk_booking_events_booking_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_booking_events"),
        sa.UniqueConstraint(
            "booking_id",
            "sequence",
            name="uq_booking_events_booking_sequence",
        ),
    )
    op.create_index(
        "ix_booking_events_booking_sequence",
        "booking_events",
        ["booking_id", "sequence"],
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        op.execute(
            """
            ALTER TABLE bookings
            ADD CONSTRAINT bookings_no_overlap
            EXCLUDE USING gist (
                salon_id WITH =,
                tstzrange(start_at, occupied_end_at, '[)') WITH &&
            )
            WHERE (status = 'confirmed')
            """
        )


def downgrade() -> None:
    op.drop_table("booking_events")
    op.drop_table("bookings")
    op.drop_table("time_off")
    op.drop_table("working_hours")
    op.drop_table("services")
    op.drop_table("salons")
