"""Store buyer-scoped proposal creation keys and results atomically.

Revision ID: 0014_proposal_creations
Revises: 0013_create_proposals
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014_proposal_creations"
down_revision = "0013_create_proposals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proposal_creations",
        sa.Column("buyer_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("request", postgresql.JSONB(), nullable=False),
        sa.Column("response", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("buyer_id", "idempotency_key"),
    )


def downgrade() -> None:
    op.drop_table("proposal_creations")
