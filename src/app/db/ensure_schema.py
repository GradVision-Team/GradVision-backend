"""Add missing OpenAlex / explore columns when create_all cannot alter existing tables."""

from sqlalchemy import inspect, text

from app.core.database import engine

# (table, column, SQL type fragment used with ADD COLUMN)
_MISSING_COLUMNS: list[tuple[str, str, str]] = [
    ("universities", "ror_id", "VARCHAR(100)"),
    ("universities", "openalex_id", "VARCHAR(100)"),
    ("universities", "website", "VARCHAR(500)"),
    ("programs", "official_url", "VARCHAR(500)"),
    ("programs", "description", "TEXT"),
    ("programs", "source_updated_at", "TIMESTAMP"),
    ("professors", "openalex_id", "VARCHAR(100)"),
    ("professors", "orcid", "VARCHAR(100)"),
    ("professors", "profile_url", "VARCHAR(500)"),
    ("papers", "doi", "VARCHAR(255)"),
    ("papers", "publication_year", "INTEGER"),
]

_INDEXES: list[tuple[str, str, str, bool]] = [
    # (index_name, table, column, unique)
    ("ix_universities_ror_id", "universities", "ror_id", True),
    ("ix_universities_openalex_id", "universities", "openalex_id", True),
    ("ix_professors_openalex_id", "professors", "openalex_id", True),
    ("ix_professors_orcid", "professors", "orcid", True),
    ("ix_papers_doi", "papers", "doi", True),
]


def ensure_schema() -> list[str]:
    """Ensure explore/OpenAlex columns exist. Returns names of columns that were added."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    added: list[str] = []

    with engine.begin() as conn:
        for table, column, sql_type in _MISSING_COLUMNS:
            if table not in existing_tables:
                continue

            existing_columns = {
                col["name"] for col in inspector.get_columns(table)
            }
            if column in existing_columns:
                continue

            # Postgres and modern SQLite both support IF NOT EXISTS on ADD COLUMN.
            conn.execute(
                text(
                    f'ALTER TABLE "{table}" '
                    f"ADD COLUMN IF NOT EXISTS \"{column}\" {sql_type}"
                )
            )
            added.append(f"{table}.{column}")

        # Refresh inspector after alters for index creation.
        inspector = inspect(engine)
        existing_tables = set(inspector.get_table_names())

        for index_name, table, column, unique in _INDEXES:
            if table not in existing_tables:
                continue

            existing_columns = {
                col["name"] for col in inspector.get_columns(table)
            }
            if column not in existing_columns:
                continue

            existing_indexes = {
                idx["name"] for idx in inspector.get_indexes(table)
            }
            if index_name in existing_indexes:
                continue

            unique_sql = "UNIQUE " if unique else ""
            conn.execute(
                text(
                    f"CREATE {unique_sql}INDEX IF NOT EXISTS \"{index_name}\" "
                    f'ON "{table}" ("{column}")'
                )
            )

    return added
