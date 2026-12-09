# GradVision
Backend for the COMPE561 Full Stack Web Development course, built with FastAPI.

The API yaml lives in [`docs/GradVision_API.yaml`](docs/GradVision_API.yaml); models and design notes are in [`docs/backend-wireframe-and-models.md`](docs/backend-wireframe-and-models.md).

**Quickest way to run everything (database + backend + frontend):** use Docker Compose. The `docker-compose.yml` and steps are in the frontend repo: see [DOCKER.md](https://github.com/GradVision-Team/GradVision-frontend/blob/main/DOCKER.md).

## Getting Started

### 1. Install dependencies

Requires Python 3.14+ and [uv](https://docs.astral.sh/uv/).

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

> Changing the secret invalidates all previously issued tokens.

### 3. Create the database

Run from the repo root so every command uses the same `gradvision.db`:

```bash
uv run alembic upgrade head
```

> The migration creates the catalog and user tables. The `refresh_tokens` table is created automatically the first time the server starts, so start the server (step 5) before trying to log in.

### 4. Add mock data

Seed universities, programs, deadline events, professors and papers:

```bash
uv run python scripts/seed_db.py            # skips if universities already exist
uv run python scripts/seed_db.py --reset    # wipe catalog data first, then re-seed
```

`--reset` also deletes applications, their tasks and saved programs (they can't exist without programs). User accounts are kept.

The seed script does not create users; sign up through the API (see below).

### 5. Run the server

```bash
uv run uvicorn app.main:app --reload --app-dir src
```

- API: http://localhost:8000
- Interactive docs (Swagger UI): http://localhost:8000/docs

CORS defaults to a frontend on `http://localhost:3000` (and `http://127.0.0.1:3000`). Override with `CORS_ORIGINS` for other origins.

### Production (e.g. Render)

Do not use `--reload`. Bind all interfaces and use the platform port:

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT --app-dir src
```

Suggested Render settings (repo root; leave Root Directory empty):

| Setting | Value |
|---------|--------|
| Build Command | `uv sync --frozen && uv run alembic upgrade head && uv run python scripts/seed_db.py` |
| Start Command | `uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT --app-dir src` |
| Health Check Path | `/health` |

Set `JWT_SECRET_KEY`, link a Render Postgres database for `DATABASE_URL`, and set `CORS_ORIGINS` to your Vercel frontend origin(s). To send real email, also set the variables under [Email](#email). See [`.env.example`](.env.example).

### FastAPI Cloud

The project is packaged so `app.main:app` imports without `--app-dir` (see `[tool.fastapi]` in `pyproject.toml`). Verify locally:

```bash
uv run fastapi run
```

Set these environment variables in the FastAPI Cloud dashboard or CLI (`fastapi cloud env set`):

| Variable | Required | Notes |
|----------|----------|-------|
| `JWT_SECRET_KEY` | **Yes** | Use `--secret` for the CLI |
| `DATABASE_URL` | Yes in production | Postgres URL, or connect Supabase so Cloud injects it |
| `CORS_ORIGINS` | Recommended | Comma-separated frontend origin(s) |
| `EMAIL_BACKEND`, `BREVO_API_KEY`, `EMAIL_FROM`, `FRONTEND_URL` | To send email | See [Email](#email). Use `--secret` for `BREVO_API_KEY` |

After `DATABASE_URL` is available, apply migrations from the repo root (Cloud has no Render-style build step):

```bash
uv run alembic upgrade head
```

Deploy later with `uv run fastapi deploy` (do not use this until env vars and migrations are ready).

## Email

`send_email(to, subject, html, text)` in `src/app/services/email.py` sends one email. It returns `True` or `False` and never raises: failures are logged.

| Variable | Default | Notes |
|----------|---------|-------|
| `EMAIL_BACKEND` | `console` | `console` prints emails to the terminal; `brevo` sends them through [Brevo](https://www.brevo.com) |
| `BREVO_API_KEY` | none | Required for `brevo`. Keep it secret |
| `EMAIL_FROM` | none | Required for `brevo`. A sender verified in Brevo, e.g. `GradVision <hello@example.com>` |
| `FRONTEND_URL` | `http://localhost:3000` | Used for links in emails. `https://gradvision.vercel.app` in production |

> Use `brevo` on any deployed server. With `console`, password reset links would be printed into the server logs.

Check your settings by sending yourself a test email. The app doesn't load `.env` by itself, so pass it with `--env-file`:

```bash
uv run --env-file .env python scripts/send_test_email.py you@example.com
```

Templates are in `src/app/templates/email/`, as an `.html` and a `.txt` file per email. Render them with `render_email`.

## Authentication

The API uses JWT bearer authentication.

| Token | Lifetime | Used for |
|-------|----------|----------|
| Access token | 30 minutes | Sent as `Authorization: Bearer <token>` on protected routes |
| Refresh token | 7 days | Exchanged at `/api/auth/refresh` for a new access token |

Flow:

1. **Sign up** — `POST /api/users` (public). After the response is sent, a welcome email goes to the new address (see [Email](#email)); if it can't be sent, signup still succeeds.
2. **Log in** — `POST /api/auth/login` with `{"email": ..., "password": ...}` returns `access_token` and `refresh_token`.
3. **Call protected endpoints** with the access token in the `Authorization` header.
4. **Refresh** — `POST /api/auth/refresh` with `{"refresh_token": ...}` returns a new access token.
5. **Log out** — `POST /api/auth/logout` with the refresh token revokes it.
6. **Forgot password** — `POST /api/auth/forgot-password` with `{"email": ...}` always returns `200`. If the account exists, it emails a link to `FRONTEND_URL/reset-password?token=...` that works once, for 60 minutes. Asking again within a minute sends nothing; a new link cancels older ones.
7. **Reset password** — `POST /api/auth/reset-password` with `{"token": ..., "new_password": ...}` sets the new password and logs the user out everywhere. An invalid, expired or used link returns `400`; a password that breaks the rules returns `422`.

Protected routes under `/api/users/{id}/...` only work for your own user ID. Using another user's ID returns `403 Forbidden`, and a missing/expired token returns `401 Unauthorized`. Errors come back as `{"success": false, "error": "..."}`.

Public routes: sign up, login, refresh, forgot password, reset password, `/api/universities`, `/api/program/{program_id}`, `/api/papers`, `/api/professors/{id}/papers`.

## Trying Out the Endpoints

### In Swagger UI (`/docs`)

1. Create an account with `POST /api/users` → **Try it out**:
   ```json
   {"first_name": "Test", "last_name": "User", "email": "test@example.com", "password": "password123"}
   ```
   Note the `user_id` in the response; you need it for `/api/users/{id}/...` paths.
2. Click **Authorize** (top right). Enter your **email** as `username` and your **password** as `password`. Leave `client_id` and `client_secret` blank, then click **Authorize**.
3. Try protected endpoints, e.g. `POST /api/users/{user_id}/applications/` with `{"program_id": 1}`, then `GET /api/users/{user_id}/applications/`, tasks, saved programs, or the calendar.

Authorize uses a form-based `POST /api/auth/token` endpoint that exists for Swagger only. The frontend should use `/api/auth/login`. If you start getting `401`s, your access token expired (30 min); click Authorize again.

### With curl

```bash
# Sign up
curl -X POST localhost:8000/api/users -H "Content-Type: application/json" \
  -d '{"first_name":"Test","last_name":"User","email":"test@example.com","password":"password123"}'

# Log in and keep the access token
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Public catalog data
curl localhost:8000/api/universities

# Protected: add an application, then add a task and view the calendar (user id 1)
curl -X POST localhost:8000/api/users/1/applications/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"program_id":1}'
curl -X POST localhost:8000/api/users/1/tasks/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"title":"Write statement"}'
curl localhost:8000/api/users/1/calendar/ -H "Authorization: Bearer $TOKEN"
```

## Running Tests

From the repo root (`pytest` is configured in `pyproject.toml` to find `src/`):

```bash
uv run pytest
```

No environment variables are needed: `tests/conftest.py` sets a test `JWT_SECRET_KEY` and
points the app at a throwaway in-memory SQLite database, so the tests never read or
modify `gradvision.db`. Every test starts with a fresh, empty database.

Useful variants:

```bash
uv run pytest -v                                       # list each test
uv run pytest tests/test_tasks.py                      # one file
uv run pytest tests/test_auth.py::TestRefresh          # one class
uv run pytest -k "forbidden or 403"                    # tests matching a keyword
uv run pytest -rx                                      # show why each expected failure is marked xfail
```

Test layout (`tests/`):

| File | Covers |
|---|---|
| `conftest.py` | Shared fixtures: `client`, `user`, `other_user`, `make_user`, `seeded_catalog`, `db_session`, `outbox` (emails sent) |
| `test_auth.py` | Login, token refresh/rotation, logout, access-token validation |
| `test_users.py` | Signup, profile get/update/delete, saved programs |
| `test_applications.py`, `test_tasks.py` | Applications, tasks, calendar, ownership checks |
| `test_public_catalog.py`, `test_search.py` | Universities, programs, papers, search |
| `test_email.py` | Email sending, failures, templates |
| `test_security_access.py` | Every protected route returns 401 without a valid token |

Tests marked `xfail` document known bugs: they assert the *correct* behaviour and are
expected to fail until the bug is fixed. They are `strict`, so once a bug is fixed the
test fails as an unexpected pass, which is the cue to delete its `xfail` marker.

## Repository Structure

```
src/app/
  main.py        FastAPI app, CORS, router registration
  routes/        HTTP endpoints (auth, users, search, programs, papers, applications, tasks/calendar)
  crud/          Database queries used by the routes
  schemas/       Pydantic request/response models
  models/        SQLAlchemy ORM models
  api/deps.py    get_current_user (JWT validation)
  core/          Database session, JWT/password security, error handlers
  services/      Outside services (email, OpenAlex, ROR) and program matching
  templates/     Email templates
alembic/         Database migrations
scripts/         seed_db.py (mock data), db_smoke_test.py and send_test_email.py
tests/           pytest suite
docs/            OpenAPI spec and design docs
```
