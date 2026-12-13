# LiftLog

[![CI](https://github.com/Aaron03115/liftlog/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Aaron03115/liftlog/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/Aaron03115/liftlog/badges/coverage.json)](https://github.com/Aaron03115/liftlog/actions/workflows/ci.yml)

A gym workout calendar: schedule workouts, log sets, and track your progress.

## Features

- **Accounts**: sign up, log in and log out
- **Monthly calendar** of planned, completed, skipped and missed workouts. A planned workout whose
  day has passed shows as missed. On phones it becomes a list of the days that have workouts
- **Workout logging**: exercises, sets, reps and weight, in pounds or kilograms (stored in kg)
- **Exercises**: a shared catalog of common lifts, plus your own private exercises
- **Progress**: personal records (estimated one-rep max), weekly volume for 8 weeks, and a weekly
  streak, cached in Redis

Planned work is tracked in [issues](https://github.com/Aaron03115/liftlog/issues).

## Architecture

[docs/architecture.md](docs/architecture.md) has Mermaid diagrams of the components, routes,
data model, the set-logging and caching sequence, and the CI pipeline. A test fails if a route,
table or column is missing from them.

## API documentation

Every route is described in OpenAPI 3.1 at
[src/liftlog/static/openapi.json](src/liftlog/static/openapi.json). The running app serves it at
`/api/openapi.json`, and a readable version at `/api/docs`. Most routes are HTML pages and form
posts; `/api/health` returns JSON. `tests/test_api_docs.py` validates the spec and fails if it
doesn't list exactly the app's routes and methods, or if the health check's JSON doesn't match
its schema.

## Run with Docker

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
docker compose up --build
docker compose exec app flask --app liftlog seed   # optional demo data
```

Open http://localhost:8000. This runs the production image (gunicorn, non-root user) with
PostgreSQL 17 and Redis 7. Migrations run on startup, and the database is kept in a Docker volume;
`docker compose down --volumes` deletes it. Port 5432 is also published, so tests on your machine
can use the `liftlog_test` database it creates.

## Accounts and security

[auth.py](src/liftlog/auth.py) handles sign up, log in and log out with Flask sessions.

- Passwords are hashed with Werkzeug's scrypt and never stored or logged as text.
- Every form submission needs a CSRF token (Flask-WTF), including log out, which is POST only.
- Logging in clears the old session (no session fixation), and the `next` redirect only accepts
  paths on this site (no open redirects).
- A failed login says "Incorrect email or password." whether or not the email exists, and checks a
  dummy hash for unknown emails so the timing doesn't reveal it either.
- Emails are trimmed and lowercased, so `Sam@Example.com` and `sam@example.com` are one account.
- Session cookies are `HttpOnly` and `SameSite=Lax`, and `Secure` in production.

## Security scanning

- **Dependabot** ([.github/dependabot.yml](.github/dependabot.yml)) opens weekly update PRs for
  Python packages, GitHub Actions, and Docker images, and security-update PRs for vulnerable
  dependencies.
- **pip-audit** runs in CI and fails if an installed package has a known vulnerability.
- **CodeQL** ([.github/workflows/codeql.yml](.github/workflows/codeql.yml)) scans the Python code
  and the workflows on every PR, on `main`, and weekly. Results are under Security > Code scanning.
- **Secret scanning** with push protection is on for the repository, so GitHub blocks pushes
  that contain recognized credentials.

## Cache

Each user's progress summary (personal records, weekly volume and streak) is cached in Redis
for up to a day, in [progress.py](src/liftlog/progress.py). When a workout or set is saved, the
summary for that user is deleted after the transaction commits, so the next request recalculates
it. A summary from an earlier day is also recalculated, because the streak depends on today.

Redis is optional. If `REDIS_URL` is unset (allowed in production) or Redis is down, the app
calculates the summary on every request and logs a warning. `/api/health` reports the cache as
`ok`, `unavailable` or `disabled`, and stays healthy either way.

## Deployment

Production runs on [Render](https://render.com), described by [render.yaml](render.yaml):

- **Web service**: the same Docker image as above. On each start it applies any new
  migrations, then starts gunicorn. Render checks `/api/health`.
- **PostgreSQL 17**: the production database, separate from development (the Docker `liftlog`
  database) and tests (`liftlog_test`).
- **Key Value** (Redis-compatible): the progress cache, reachable only from Render.
- **Secrets**: Render generates `SECRET_KEY` and supplies the database and cache URLs. None of
  them are in the repository.

**Continuous deployment**: when a commit reaches `main` and every CI check passes, the **Deploy**
job asks Render to deploy that exact commit, then waits until `/api/health` reports it as the
running `version`. A newer commit's deploy replaces an older one still in progress. Render's own
auto-deploy is off, so nothing reaches production without passing CI.

`scripts/smoke_test.py` checks a running copy of the app the way a browser would. CI runs it
in full against the Docker container (signing up and using every page), and read-only against
the live site after each deploy. It exists because unit tests run from the source folder and
can't notice a file left out of the installed package.

### Setting it up (once)

1. In Render, choose **New > Blueprint**, pick this repository and the `main` branch, and apply.
   Render creates the web service, database and cache.
2. In the `liftlog` web service, open **Settings > Deploy Hook** and copy the URL.
3. In GitHub, open **Settings > Secrets and variables > Actions** and add:
   - the secret `RENDER_DEPLOY_HOOK_URL`: the deploy hook URL
   - the variable `RENDER_APP_URL`: the service's address, such as `https://liftlog.onrender.com`

Until both are set, the Deploy job skips with a warning.

The free plan sleeps after 15 idle minutes (the next visit takes about a minute), and its
database expires after 30 days.

## Backups

Render's free database has no backups of its own, and it expires after 30 days, so
[.github/workflows/backup.yml](.github/workflows/backup.yml) backs it up every night (and on
demand from **Actions > Database backup > Run workflow**):

1. `scripts/backup_database.sh` dumps the production database with `pg_dump` (custom format,
   compressed) and **encrypts it with AES-256** using `BACKUP_PASSPHRASE`. The repository is
   public, and any signed-in GitHub user can download its artifacts, so a backup is never stored
   unencrypted.
2. The encrypted file is kept as a workflow artifact for 30 days.
3. `scripts/restore_database.sh` restores it into an empty database, and
   `scripts/verify_backup.sh` checks that the copy has the same tables, the same migration, and
   matching row counts. A backup that can't be restored fails the job.

Setup (once), in **Settings > Secrets and variables > Actions > Secrets**:

- `RENDER_DATABASE_URL`: the **External** Database URL from the Render database's **Connect** menu
  (its host ends in `.render.com`; the Internal one only works inside Render)
- `BACKUP_PASSPHRASE`: a long random passphrase. **Also save it somewhere outside GitHub**, such
  as a password manager: GitHub won't show it again, and without it the backups can't be opened.

### Restoring a backup

1. Download the artifact from the backup run on the Actions tab and unzip it, which gives a
   `liftlog-....dump.gpg` file.
2. Create an empty database, for example a new Render database, or locally with
   `docker compose up -d db` and `createdb`.
3. Restore into it:

   ```bash
   TARGET_URL='postgresql://user:password@host:5432/dbname' \
   BACKUP_PASSPHRASE='...' \
   scripts/restore_database.sh liftlog-2026-12-13T0923Z.dump.gpg
   ```

   It refuses to write into a database that already has tables, unless you set `FORCE=1`.
4. Point the app's `DATABASE_URL` at the restored database. To restore production in place,
   update `DATABASE_URL` on the Render web service and redeploy.

## Develop in a DevContainer

Open the folder in VS Code with the Dev Containers extension and choose
**Reopen in Container**. [.devcontainer](.devcontainer) builds a Python 3.12 container
with the PostgreSQL client, starts PostgreSQL and Redis beside it, installs the dependencies, applies the
migrations and loads the seed data. Then:

```bash
flask --app liftlog run --debug --host 0.0.0.0   # forwarded to http://localhost:5000
pytest --cov
```

If the build stops with "additional privileges requested", set the environment variable
`BUILDX_BAKE_ENTITLEMENTS_FS=0` and restart VS Code. Newer Docker versions block the Dockerfile
that the Dev Containers tooling generates outside the project folder.

CI builds both the Docker stack and the DevContainer on every pull request and runs the tests
inside the DevContainer.

## Build and run without Docker

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
flask --app liftlog db upgrade   # create or update the tables
flask --app liftlog seed         # optional: exercise catalog and a demo account
flask --app liftlog run --debug
```

Open http://localhost:5000. The app needs PostgreSQL: run `docker compose up db`, or see
[Database](#database).

## Database

PostgreSQL with SQLAlchemy. Schema changes are Alembic migrations, run through Flask-Migrate,
in [src/liftlog/migrations/versions](src/liftlog/migrations/versions).

| Environment | Database | How it is chosen |
|---|---|---|
| Development | `liftlog` on localhost | Default, or `DATABASE_URL` |
| Tests | `liftlog_test` | `TEST_DATABASE_URL`; the name must end in `_test` |
| Production | Hosted PostgreSQL | `DATABASE_URL`, required |

Create the two local databases once, as a PostgreSQL superuser:

```sql
CREATE ROLE liftlog LOGIN PASSWORD 'liftlog';
CREATE DATABASE liftlog OWNER liftlog;
CREATE DATABASE liftlog_test OWNER liftlog;
```

The local password is for development only. Never use it for a hosted database.

- **Seed data** (`flask --app liftlog seed`): a catalog of common exercises and a demo account
  (`demo@liftlog.test` / `liftlog-demo`) with past and upcoming workouts. It refuses to run outside
  development and is safe to run again.
- **Changing the schema**: edit `src/liftlog/models.py`, then run
  `flask --app liftlog db migrate -m "describe the change"`, review the generated file, and run
  `flask --app liftlog db upgrade`. A test fails if the migrations and the models disagree.
- **Tests**: database tests empty every table in the test database. Without a test database they are
  skipped locally; CI runs them against PostgreSQL 17 and fails if it is unreachable.

## Tests and code quality

```bash
pytest --cov          # tests with branch coverage (fails below 90%)
ruff check .          # lint
ruff format .         # format
```

The test suite has three layers:

- **Unit tests** for calculations, unit conversion, dates and configuration. They need nothing
  running.
- **Integration tests** against real PostgreSQL and Redis. Start them with
  `docker compose up -d db redis`, and set `TEST_DATABASE_URL` and `TEST_REDIS_URL` from
  `.env.sample`. Without them, these tests are skipped.
- **End-to-end tests** (`tests/test_e2e.py`): a real Chromium browser, driven by
  [Playwright](https://playwright.dev/python/), signs up, plans and edits workouts, logs sets,
  checks progress and the cache, tries to open another user's workout, and checks the phone
  layout. The app runs with CSRF protection on, as in production. Install the browser once with
  `python -m playwright install chromium`; without it, these tests are skipped.

CI sets `REQUIRE_DB`, `REQUIRE_REDIS` and `REQUIRE_E2E`, so there a missing service or browser
fails the run instead of skipping tests.

CI runs the same checks on every pull request and every push to `main`, and `main` only accepts
pull requests that pass them. After each push to `main`, CI updates the coverage badge.

## Configuration

Settings come from environment variables; [.env.sample](.env.sample) lists them. Development needs none.
Production requires `APP_ENV=production` and a `SECRET_KEY`.

## Development workflow

1. Pick or open an issue.
2. Create a branch named `<issue>-short-name`.
3. Open a pull request whose title ends in `, closes #<issue>` and complete the self-review checklist.
4. Squash-merge. GitHub appends the PR number, so each commit on `main` links to its issue and its PR.

## AI disclosure

AI tools were used during the development of this project.
