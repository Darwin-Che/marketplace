"""Create users and use UUID identifiers.

Revision ID: 0002_users_uuid_ids
Revises: 0001_create_listings
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_users_uuid_ids"
down_revision = "0001_create_listings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("username", sa.Text(), nullable=False),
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
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    for column in ("id", "publisher_id", "region_id"):
        op.alter_column(
            "listings",
            column,
            existing_type=sa.Text(),
            type_=sa.Uuid(),
            existing_nullable=False,
            postgresql_using=f"{column}::uuid",
        )
    op.alter_column("listings", "id", server_default=sa.text("gen_random_uuid()"))
    op.create_foreign_key(
        "fk_listings_publisher_id_users",
        "listings",
        "users",
        ["publisher_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_listings_publisher_id_users", "listings", type_="foreignkey")
    op.alter_column("listings", "id", server_default=None)
    for column in ("id", "publisher_id", "region_id"):
        op.alter_column(
            "listings",
            column,
            existing_type=sa.Uuid(),
            type_=sa.Text(),
            existing_nullable=False,
            postgresql_using=f"{column}::text",
        )
    op.drop_table("users")
