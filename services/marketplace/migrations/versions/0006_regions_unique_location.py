"""Keep postal and city-only regions unique for repeatable seed imports.

Revision ID: 0006_regions_unique_location
Revises: 0005_create_listing_logistics
"""

from alembic import op

revision = "0006_regions_unique_location"
down_revision = "0005_create_listing_logistics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_regions_location",
        "regions",
        ["state_code", "city", "postal_code"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    op.drop_constraint("uq_regions_location", "regions", type_="unique")
