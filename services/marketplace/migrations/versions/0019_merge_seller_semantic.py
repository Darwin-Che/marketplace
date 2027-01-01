"""Join the previously deployed search job and seller migration histories."""

revision = "0019_merge_seller_semantic"
down_revision = ("0017_merge_seller_search", "0018_search_jobs")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
