"""add refresh_tokens table

Revision ID: ebab7dce3219
Revises: b8e4c2a91f07
Revises: b8e4c2a91f07
Create Date: 2026-11-30 21:08:13.166864

This migration used to branch off the initial schema, at the same time as
b8e4c2a91f07. That left two "heads", so `alembic upgrade head` failed on a new
database. It now runs after b8e4c2a91f07.

Both migrations add the same OpenAlex columns, so here we only add a column or
index if it is not there yet. The refresh_tokens table is new in this migration.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "ebab7dce3219"
down_revision: Union[str, Sequence[str], None] = "b8e4c2a91f07"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return column in {c["name"] for c in inspector.get_columns(table)}


def _has_index(table: str, index: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return index in {i["name"] for i in inspector.get_indexes(table)}


def _add_column_if_missing(table: str, column: sa.Column) -> None:
    if not _has_column(table, column.name):
        op.add_column(table, column)


def _create_index_if_missing(table: str, column: str, unique: bool) -> None:
    name = op.f(f"ix_{table}_{column}")
    if not _has_index(table, name):
        op.create_index(name, table, [column], unique=unique)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "refresh_tokens",
        sa.Column("refresh_token_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("jti", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("refresh_token_id"),
    )
    op.create_index(
        op.f("ix_refresh_tokens_jti"), "refresh_tokens", ["jti"], unique=True
    )
    op.create_index(
        op.f("ix_refresh_tokens_token_hash"),
        "refresh_tokens",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        op.f("ix_refresh_tokens_user_id"), "refresh_tokens", ["user_id"], unique=False
    )

    # These columns are normally already added by b8e4c2a91f07.
    _add_column_if_missing(
        "papers", sa.Column("doi", sa.String(length=255), nullable=True)
    )
    _add_column_if_missing(
        "papers", sa.Column("publication_year", sa.Integer(), nullable=True)
    )
    _create_index_if_missing("papers", "doi", unique=True)

    _add_column_if_missing(
        "professors", sa.Column("openalex_id", sa.String(length=100), nullable=True)
    )
    _add_column_if_missing(
        "professors", sa.Column("orcid", sa.String(length=100), nullable=True)
    )
    _add_column_if_missing(
        "professors", sa.Column("profile_url", sa.String(length=500), nullable=True)
    )
    _create_index_if_missing("professors", "openalex_id", unique=True)
    _create_index_if_missing("professors", "orcid", unique=True)

    _add_column_if_missing(
        "programs", sa.Column("official_url", sa.String(length=500), nullable=True)
    )
    _add_column_if_missing(
        "programs", sa.Column("description", sa.Text(), nullable=True)
    )
    _add_column_if_missing(
        "programs", sa.Column("source_updated_at", sa.DateTime(), nullable=True)
    )

    _add_column_if_missing(
        "universities", sa.Column("ror_id", sa.String(length=100), nullable=True)
    )
    _add_column_if_missing(
        "universities", sa.Column("openalex_id", sa.String(length=100), nullable=True)
    )
    _add_column_if_missing(
        "universities", sa.Column("website", sa.String(length=500), nullable=True)
    )
    _create_index_if_missing("universities", "openalex_id", unique=True)
    _create_index_if_missing("universities", "ror_id", unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    # Only undo what this migration owns. The OpenAlex columns belong to
    # b8e4c2a91f07 and are removed when that one is downgraded.
    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_token_hash"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_jti"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
