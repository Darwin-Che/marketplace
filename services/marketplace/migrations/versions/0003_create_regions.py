"""Create regions and link listings to their region.

Revision ID: 0003_create_regions
Revises: 0002_users_uuid_ids
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_create_regions"
down_revision = "0002_users_uuid_ids"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "regions",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("city", sa.Text(), nullable=False),
        sa.Column("state_code", sa.Text(), nullable=False),
        sa.Column("postal_code", sa.Text(), nullable=True),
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
    )
    op.create_foreign_key(
        "fk_listings_region_id_regions",
        "listings",
        "regions",
        ["region_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_listings_region_id_regions", "listings", type_="foreignkey")
    op.drop_table("regions")
