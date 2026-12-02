# GradVision
Backend for the COMPE561 Full Stack Web Development course, built with FastAPI.

## Getting Started

Setup virtual environment / dependencies (uv makes this easy!):

```bash
uv sync
```

Set up databases:

```bash
uv run alembic upgrade head
```

Seed the website with test data:

```bash
uv run python scripts\seed_db.py --reset
```

Set up JWT Secret Key:

```bash
$env:JWT_SECRET_KEY = (uv run python -c "import secrets; print(secrets.token_hex(32))").Trim()
```

Startup the fastapi app (this will automatically detect the entrypoint - see `[tool.fastapi]` in `pyproject.toml`):

```bash
uv run fastapi dev
```

or you can alternatively do:

```bash
uv run uvicorn app.main:app --reload
```

Alternatively if you don't want to switch directories, you can also just run:

```bash
uv run uvicorn app.main:app --reload --app-dir src
```

## Repository Structure
Placeholder until features are built out


