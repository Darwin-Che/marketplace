"""Store listing creation results for safe retries.

Revision ID: 0009_listing_idempotency
Revises: 0008_seed_credentials
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_listing_idempotency"
down_revision = "0008_seed_credentials"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listing_creations",
        sa.Column("publisher_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(["publisher_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("publisher_id", "idempotency_key"),
    )


def downgrade() -> None:
    op.drop_table("listing_creations")
