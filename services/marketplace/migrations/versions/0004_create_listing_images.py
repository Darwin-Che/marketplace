"""Create ordered images for listings.

Revision ID: 0004_create_listing_images
Revises: 0003_create_regions
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_create_listing_images"
down_revision = "0003_create_regions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listing_images",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("listing_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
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
            ["listing_id"],
            ["listings.id"],
            name="fk_listing_images_listing_id_listings",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "listing_id", "position", name="uq_listing_images_listing_position"
        ),
        sa.CheckConstraint(
            "position >= 0", name="ck_listing_images_position_nonnegative"
        ),
    )


def downgrade() -> None:
    op.drop_table("listing_images")
