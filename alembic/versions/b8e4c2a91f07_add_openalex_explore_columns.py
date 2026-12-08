"""add openalex explore columns

Revision ID: b8e4c2a91f07
Revises: 3a6fbf60ca50
Create Date: 2026-11-29 15:15:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b8e4c2a91f07"
down_revision: Union[str, Sequence[str], None] = "3a6fbf60ca50"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add OpenAlex / explore-page columns that landed in the ORM without a migration."""
    op.add_column(
        "universities",
        sa.Column("ror_id", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "universities",
        sa.Column("openalex_id", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "universities",
        sa.Column("website", sa.String(length=500), nullable=True),
    )
    op.create_index(
        op.f("ix_universities_ror_id"),
        "universities",
        ["ror_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_universities_openalex_id"),
        "universities",
        ["openalex_id"],
        unique=True,
    )

    op.add_column(
        "programs",
        sa.Column("official_url", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "programs",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "programs",
        sa.Column("source_updated_at", sa.DateTime(), nullable=True),
    )

    op.add_column(
        "professors",
        sa.Column("openalex_id", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "professors",
        sa.Column("orcid", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "professors",
        sa.Column("profile_url", sa.String(length=500), nullable=True),
    )
    op.create_index(
        op.f("ix_professors_openalex_id"),
        "professors",
        ["openalex_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_professors_orcid"),
        "professors",
        ["orcid"],
        unique=True,
    )

    op.add_column(
        "papers",
        sa.Column("doi", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "papers",
        sa.Column("publication_year", sa.Integer(), nullable=True),
    )
    op.create_index(op.f("ix_papers_doi"), "papers", ["doi"], unique=True)


def downgrade() -> None:
    """Remove OpenAlex / explore-page columns."""
    op.drop_index(op.f("ix_papers_doi"), table_name="papers")
    op.drop_column("papers", "publication_year")
    op.drop_column("papers", "doi")

    op.drop_index(op.f("ix_professors_orcid"), table_name="professors")
    op.drop_index(op.f("ix_professors_openalex_id"), table_name="professors")
    op.drop_column("professors", "profile_url")
    op.drop_column("professors", "orcid")
    op.drop_column("professors", "openalex_id")

    op.drop_column("programs", "source_updated_at")
    op.drop_column("programs", "description")
    op.drop_column("programs", "official_url")

    op.drop_index(op.f("ix_universities_openalex_id"), table_name="universities")
    op.drop_index(op.f("ix_universities_ror_id"), table_name="universities")
    op.drop_column("universities", "website")
    op.drop_column("universities", "openalex_id")
    op.drop_column("universities", "ror_id")
