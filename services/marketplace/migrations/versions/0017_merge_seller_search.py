"""Join seller action receipts and BM25 without rewriting either migration."""

revision = "0017_merge_seller_search"
down_revision = ("0016_search_bm25", "0016_seller_proposal_actions")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
