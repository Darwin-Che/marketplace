"""Merge independently deployed chat and proposal migrations."""

revision = "0015_merge_chat_proposals"
down_revision = ("0014_conversation_listing", "0014_proposal_creations")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
