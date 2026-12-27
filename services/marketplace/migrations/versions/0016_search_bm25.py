"""Enable keyword and vector search on existing and new PostgreSQL 17 volumes."""

from alembic import op

revision = "0016_search_bm25"
down_revision = "0015_merge_chat_proposals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_search")
    op.execute("""
        CREATE INDEX ix_listings_bm25 ON listings
        USING paradedb (id, title, description, status, publisher_id)
    """)


def downgrade() -> None:
    # Extensions belong to the database and can serve other schemas.
    op.drop_index("ix_listings_bm25", table_name="listings")
