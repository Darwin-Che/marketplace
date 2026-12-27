"""Queue one durable embedding job per listing, including imports and existing rows."""

from alembic import op

revision = "0018_search_jobs"
down_revision = "0017_search_embeddings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE listing_embedding_jobs (
            listing_id uuid PRIMARY KEY REFERENCES listings(id) ON DELETE CASCADE,
            target_revision bigint NOT NULL,
            job_status text NOT NULL DEFAULT 'pending'
                CHECK (job_status IN ('pending', 'running')),
            attempts integer NOT NULL DEFAULT 0,
            lease_token uuid,
            lease_expire_at timestamptz,
            next_attempt_at timestamptz NOT NULL DEFAULT now(),
            CHECK ((job_status = 'running') = (lease_token IS NOT NULL)),
            CHECK ((job_status = 'running') = (lease_expire_at IS NOT NULL))
        )
    """)
    op.create_index(
        "ix_listing_embedding_jobs_due",
        "listing_embedding_jobs",
        ["next_attempt_at", "listing_id"],
    )

    # All writers (including the seed importer) share the listing transaction.
    op.execute("""
        CREATE FUNCTION bump_listing_revision() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            NEW.search_revision := OLD.search_revision + 1;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER listing_revision BEFORE UPDATE OF title, description ON listings
        FOR EACH ROW WHEN (
            OLD.title IS DISTINCT FROM NEW.title OR
            OLD.description IS DISTINCT FROM NEW.description
        ) EXECUTE FUNCTION bump_listing_revision()
    """)
    op.execute("""
        CREATE FUNCTION queue_listing_embedding() RETURNS trigger
        LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND OLD.search_revision = NEW.search_revision THEN
                RETURN NEW;
            END IF;
            INSERT INTO listing_embedding_jobs (listing_id, target_revision)
            VALUES (NEW.id, NEW.search_revision)
            ON CONFLICT (listing_id) DO UPDATE SET
                target_revision = EXCLUDED.target_revision,
                job_status = 'pending', attempts = 0,
                lease_token = NULL, lease_expire_at = NULL, next_attempt_at = now();
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER listing_embedding_outbox
        AFTER INSERT OR UPDATE OF title, description ON listings
        FOR EACH ROW EXECUTE FUNCTION queue_listing_embedding()
    """)
    op.execute("""
        INSERT INTO listing_embedding_jobs (listing_id, target_revision)
        SELECT l.id, l.search_revision FROM listings l
        WHERE NOT EXISTS (
            SELECT FROM listing_embeddings e
            WHERE e.listing_id = l.id AND e.search_revision = l.search_revision
        )
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER listing_embedding_outbox ON listings")
    op.execute("DROP FUNCTION queue_listing_embedding()")
    op.execute("DROP TRIGGER listing_revision ON listings")
    op.execute("DROP FUNCTION bump_listing_revision()")
    op.drop_table("listing_embedding_jobs")
