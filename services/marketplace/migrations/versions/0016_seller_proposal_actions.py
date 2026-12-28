"""Allow zero remaining stock and persist seller acceptance receipts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016_seller_proposal_actions"
down_revision = "0015_merge_chat_proposals"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_listings_quantity_positive", "listings", type_="check")
    op.create_check_constraint(
        "ck_listings_quantity_positive", "listings", "quantity >= 0"
    )
    op.create_table(
        "proposal_acceptances",
        sa.Column("seller_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("response", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(["seller_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["proposal_id"], ["proposals.id"]),
        sa.PrimaryKeyConstraint("seller_id", "idempotency_key"),
    )


def downgrade():
    # Fail safely instead of rewriting sold listings or silently losing their stock history.
    op.drop_constraint("ck_listings_quantity_positive", "listings", type_="check")
    op.create_check_constraint(
        "ck_listings_quantity_positive", "listings", "quantity >= 1"
    )
    op.drop_table("proposal_acceptances")
