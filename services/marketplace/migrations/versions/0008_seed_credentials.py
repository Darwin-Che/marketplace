"""Add separate passcodes for seeded development users.

Revision ID: 0008_seed_credentials
Revises: 0007_users_sign_in
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_seed_credentials"
down_revision = "0007_users_sign_in"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "seed_credentials",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("passcode", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("seed_credentials")
