"""Add the columns that Google sign-in stores on a user.

Existing rows keep working: the new text columns are nullable, and status and
edu_verified get database defaults.

Revision ID: 0007_users_sign_in
Revises: 0006_regions_unique_location
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_users_sign_in"
down_revision = "0006_regions_unique_location"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("google_sub", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("email", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("name", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("avatar_url", sa.Text(), nullable=True))
    op.add_column(
        "users",
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
    )
    op.add_column(
        "users",
        sa.Column(
            "edu_verified",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_unique_constraint("uq_users_google_sub", "users", ["google_sub"])
    op.create_check_constraint(
        "ck_users_status", "users", "status IN ('active', 'banned')"
    )
    op.create_index("ix_users_email", "users", ["email"])


def downgrade() -> None:
    op.drop_index("ix_users_email", table_name="users")
    op.drop_constraint("ck_users_status", "users", type_="check")
    op.drop_constraint("uq_users_google_sub", "users", type_="unique")
    for column in (
        "last_login_at",
        "edu_verified",
        "status",
        "avatar_url",
        "name",
        "email",
        "google_sub",
    ):
        op.drop_column("users", column)
