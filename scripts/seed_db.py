"""
Fill the database with mock catalog data (universities, programs, events,
professors, papers) so the API endpoints have something to return.

Run from the repo root, after the tables exist (`uv run alembic upgrade head`):

    uv run python scripts/seed_db.py            # seed; skips if universities already exist
    uv run python scripts/seed_db.py --reset    # wipe existing rows first, then seed

Uses DATABASE_URL (default sqlite:///./gradvision.db, relative to where you run this).
Run it from the repo root so the app and this script see the same database file.

--reset deletes rows, it does NOT drop tables (Alembic owns the schema). It also
deletes user data that points at programs (applications, their tasks, saved programs)
because those rows can't exist without the programs. Users themselves are kept.
For safety it refuses to run against a non-SQLite database unless you add --force.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import inspect, select  # noqa: E402

from app.core.database import DATABASE_URL, SessionLocal, engine  # noqa: E402
from app.db.seed_catalog import (  # noqa: E402
    TABLES_TO_CLEAR,
    reset_catalog,
    seed_catalog,
)
from app.models.models import (  # noqa: E402
    Event,
    Paper,
    Professor,
    ProfessorPaper,
    Program,
    University,
)


def check_tables_exist() -> None:
    existing = set(inspect(engine).get_table_names())
    missing = [
        t.__tablename__ for t in TABLES_TO_CLEAR if t.__tablename__ not in existing
    ]
    if missing:
        sys.exit(f"Missing tables {missing}. Run `uv run alembic upgrade head` first.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed the GradVision database with mock data."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="delete existing catalog rows (and user activity tied to them) before seeding",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="allow --reset against a non-SQLite database",
    )
    args = parser.parse_args()

    print("Database:", engine.url)
    if args.reset and not DATABASE_URL.startswith("sqlite") and not args.force:
        sys.exit("Refusing to --reset a non-SQLite database without --force.")

    check_tables_exist()

    with SessionLocal() as db:
        if args.reset:
            reset_catalog(db)
            print("Cleared existing catalog data.")
        elif db.scalar(select(University.university_id).limit(1)) is not None:
            print(
                "Database already has universities, skipping. Use --reset to wipe and reseed."
            )
            return

        seed_catalog(db)

        for model in (University, Program, Event, Professor, Paper, ProfessorPaper):
            count = len(db.scalars(select(model)).all())
            print(f"  {model.__tablename__:18} {count}")
    print("Seeded.")


if __name__ == "__main__":
    main()
