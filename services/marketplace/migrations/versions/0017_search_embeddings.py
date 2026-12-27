"""Version listing text and index its latest embedding for cosine search."""

import sqlalchemy as sa
from alembic import op

revision = "0017_search_embeddings"
down_revision = "0016_search_bm25"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    op.add_column(
        "listings",
        sa.Column(
            "search_revision",
            sa.BigInteger(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.execute(
        """
        CREATE TABLE listing_embeddings (
            listing_id UUID PRIMARY KEY REFERENCES listings (id) ON DELETE CASCADE,
            embedding public.vector(384) NOT NULL,
            search_revision BIGINT NOT NULL,
            generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_listing_embeddings_cosine
        ON listing_embeddings USING hnsw (embedding public.vector_cosine_ops)
        """
    )


def downgrade() -> None:
    op.drop_table("listing_embeddings")
    op.drop_column("listings", "search_revision")
