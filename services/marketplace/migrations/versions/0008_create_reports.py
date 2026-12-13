"""Create the reports table for reporting listings.

Revision ID: 0008_create_reports
Revises: 0007_users_sign_in
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_create_reports"
down_revision = "0007_users_sign_in"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("reporter_id", sa.Uuid(), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["reporter_id"], ["users.id"], name="fk_reports_reporter_id_users"
        ),
        sa.ForeignKeyConstraint(
            ["listing_id"],
            ["listings.id"],
            name="fk_reports_listing_id_listings",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "reporter_id", "listing_id", name="uq_reports_reporter_listing"
        ),
        sa.CheckConstraint(
            "reason IN ('fake_item', 'scam', 'prohibited_item', "
            "'misleading_info', 'other')",
            name="ck_reports_reason",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'resolved', 'dismissed')",
            name="ck_reports_status",
        ),
    )
    op.create_index(
        "ix_reports_status_created_at",
        "reports",
        ["status", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_reports_status_created_at", table_name="reports")
    op.drop_table("reports")
