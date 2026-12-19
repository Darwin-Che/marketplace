"""Add owned image upload records and listing associations."""

import sqlalchemy as sa
from alembic import op

revision = "0010_image_assets"
down_revision = "0009_listing_idempotency"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("upload_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("expected_size", sa.Integer(), nullable=False),
        sa.Column("raw_key", sa.Text(), nullable=False, unique=True),
        sa.Column("processed_key", sa.Text()),
        sa.Column("raw_generation", sa.Text()),
        sa.Column("processed_generation", sa.Text()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processing_token", sa.Uuid()),
        sa.Column("processing_until", sa.DateTime(timezone=True)),
        sa.Column("listing_id", sa.Uuid()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["listing_id"], ["listings.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("owner_id", "upload_id", name="uq_assets_owner_upload"),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'attached', 'failed', 'deleting')",
            name="ck_assets_status",
        ),
    )
    op.create_index("ix_assets_status_expires_at", "assets", ["status", "expires_at"])
    op.add_column("listing_images", sa.Column("asset_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_listing_images_asset_id", "listing_images", "assets", ["asset_id"], ["id"]
    )
    op.create_unique_constraint(
        "uq_listing_images_asset_id", "listing_images", ["asset_id"]
    )


def downgrade():
    op.drop_constraint("uq_listing_images_asset_id", "listing_images", type_="unique")
    op.drop_constraint(
        "fk_listing_images_asset_id", "listing_images", type_="foreignkey"
    )
    op.drop_column("listing_images", "asset_id")
    op.drop_index("ix_assets_status_expires_at", table_name="assets")
    op.drop_table("assets")
