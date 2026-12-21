"""Create the proposals table for buyers' offers on listings.

Revision ID: 0013_create_proposals
Revises: 0012_create_chatroom
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_create_proposals"
down_revision = "0012_create_chatroom"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proposals",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("listing_id", sa.Uuid(), nullable=False),
        sa.Column("buyer_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("total_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("logistic_method", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["listing_id"], ["listings.id"], name="fk_proposals_listing_id_listings"
        ),
        sa.ForeignKeyConstraint(
            ["buyer_id"], ["users.id"], name="fk_proposals_buyer_id_users"
        ),
        sa.CheckConstraint("quantity > 0", name="ck_proposals_quantity_positive"),
        sa.CheckConstraint(
            "total_price >= 0", name="ck_proposals_total_price_nonnegative"
        ),
        sa.CheckConstraint(
            "logistic_method IN ('pickup', 'dropoff', 'delivery')",
            name="ck_proposals_logistic_method",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'withdrawn', 'outofstock')",
            name="ck_proposals_status",
        ),
    )
    op.create_index(
        "ix_proposals_listing_id_status", "proposals", ["listing_id", "status"]
    )
    op.create_index(
        "ix_proposals_buyer_id_updated_at",
        "proposals",
        ["buyer_id", sa.text("updated_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_proposals_buyer_id_updated_at", table_name="proposals")
    op.drop_index("ix_proposals_listing_id_status", table_name="proposals")
    op.drop_table("proposals")
