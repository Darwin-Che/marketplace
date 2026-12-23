"""Keep the listing card used to open a conversation."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014_conversation_listing"
down_revision = "0013_create_proposals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conversations", sa.Column("listing_context", postgresql.JSONB(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("conversations", "listing_context")
