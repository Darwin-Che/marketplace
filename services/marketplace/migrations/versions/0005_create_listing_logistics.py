"""Create logistics methods for listings.

Revision ID: 0005_create_listing_logistics
Revises: 0004_create_listing_images
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_create_listing_logistics"
down_revision = "0004_create_listing_images"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listing_logistics",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("listing_id", sa.Uuid(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("max_distance_km", sa.Float(), nullable=True),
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
            name="fk_listing_logistics_listing_id_listings",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "listing_id", "method", name="uq_listing_logistics_listing_method"
        ),
        sa.CheckConstraint(
            "method IN ('pickup', 'dropoff', 'delivery')",
            name="ck_listing_logistics_method",
        ),
        sa.CheckConstraint(
            "(method = 'pickup' AND max_distance_km IS NULL) OR "
            "(method IN ('dropoff', 'delivery') AND max_distance_km IS NOT NULL "
            "AND max_distance_km > 0 "
            "AND max_distance_km < 'Infinity'::double precision)",
            name="ck_listing_logistics_distance",
        ),
    )


def downgrade() -> None:
    op.drop_table("listing_logistics")
