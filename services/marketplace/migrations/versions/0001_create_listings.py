"""Create the core listings table.

Revision ID: 0001_create_listings
Revises: None
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_create_listings"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listings",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("title", sa.String(length=30), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "price", sa.Numeric(12, 2), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "quantity", sa.Integer(), server_default=sa.text("1"), nullable=False
        ),
        sa.Column("status", sa.Text(), server_default="available", nullable=False),
        sa.Column("publisher_id", sa.Text(), nullable=False),
        sa.Column("region_id", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("price >= 0", name="ck_listings_price_nonnegative"),
        sa.CheckConstraint("quantity >= 1", name="ck_listings_quantity_positive"),
        sa.CheckConstraint(
            "status IN ('available', 'hidden', 'sold', 'archived')",
            name="ck_listings_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_listings_status_created_at_id",
        "listings",
        ["status", sa.text("created_at DESC"), sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_listings_status_created_at_id", table_name="listings")
    op.drop_table("listings")
