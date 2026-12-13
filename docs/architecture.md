# LiftLog architecture

These diagrams describe the code in `src/liftlog`. `tests/test_architecture_docs.py` fails if a
route, table or column is missing from this file, so they can't silently drift from the code.

## Components

One Flask application, served by gunicorn, with three blueprints. PostgreSQL is the system of
record; Redis only caches progress summaries and is optional.

```mermaid
flowchart LR
    browser([Browser])

    subgraph app["Flask app, built by create_app and served by gunicorn"]
        direction TB
        pages["pages blueprint<br/>pages.py"]
        auth["auth blueprint<br/>auth.py"]
        workouts["workouts blueprint<br/>workouts.py"]
        progress["progress.py<br/>cached summary and invalidation"]
        stats["stats.py<br/>records, volume, streak"]
        helpers["units.py and months.py<br/>lb and kg, calendar months"]
        cache["cache.py<br/>Redis wrapper, errors count as a miss"]
        models["models.py<br/>SQLAlchemy models"]
        migrations["migrations<br/>Alembic via Flask-Migrate"]
    end

    postgres[("PostgreSQL 17")]
    redis[("Redis 7")]

    browser -->|"HTTP, CSRF-protected forms"| pages
    browser --> auth
    browser --> workouts
    workouts --> progress
    workouts --> helpers
    progress --> stats
    progress --> cache
    progress --> models
    pages --> cache
    pages --> models
    auth --> models
    workouts --> models
    models --> postgres
    migrations --> postgres
    cache -. optional .-> redis
```

## Routes

| Blueprint | Method | Path | Purpose |
|---|---|---|---|
| pages | GET | `/` | Landing page, or the dashboard when logged in |
| pages | GET | `/api/health` | Database check (503 if down) and cache status |
| pages | GET | `/api/openapi.json` | OpenAPI 3.1 description of every route |
| pages | GET | `/api/docs` | Readable API documentation generated from it |
| auth | GET, POST | `/signup` | Create an account |
| auth | GET, POST | `/login` | Log in |
| auth | POST | `/logout` | Log out |
| workouts | GET | `/calendar` | Month grid, `?month=YYYY-MM` |
| workouts | GET, POST | `/workouts/new` | Plan a workout, `?date=YYYY-MM-DD` |
| workouts | GET | `/workouts/<workout_id>` | Workout, its sets and edit forms |
| workouts | POST | `/workouts/<workout_id>/edit` | Change title, date, status, notes |
| workouts | POST | `/workouts/<workout_id>/delete` | Delete a workout and its sets |
| workouts | POST | `/workouts/<workout_id>/sets` | Log a set |
| workouts | POST | `/workouts/<workout_id>/sets/<set_id>/delete` | Delete a set |
| workouts | POST | `/exercises` | Add a private exercise |
| workouts | GET | `/progress` | Records, weekly volume and streak |
| workouts | POST | `/settings/unit` | Switch between lb and kg |

Every workout route requires login and only finds the logged-in user's rows: another user's
workout returns 404.

## Data model

Weights are stored in kilograms (`weight_kg`) and converted for display. An exercise with no
`user_id` belongs to the shared catalog (added by migration `0002`); one with a `user_id` is that
user's private exercise.

```mermaid
erDiagram
    users ||--o{ workouts : "plans (cascade delete)"
    users ||--o{ exercises : "owns private (cascade delete)"
    workouts ||--o{ workout_sets : "contains (cascade delete)"
    exercises ||--o{ workout_sets : "logged in (deferred check)"

    users {
        int id PK
        string email UK "trimmed, lowercased"
        string password_hash "scrypt"
        string display_name
        string weight_unit "lb or kg"
        timestamptz created_at
    }
    exercises {
        int id PK
        int user_id FK "NULL = shared catalog"
        string name "unique per owner"
        string muscle_group
    }
    workouts {
        int id PK
        int user_id FK
        string title
        date scheduled_on "indexed with user_id"
        string status "planned, completed or skipped"
        text notes
        timestamptz created_at
    }
    workout_sets {
        int id PK
        int workout_id FK
        int exercise_id FK
        int position "unique within a workout"
        int reps "greater than 0"
        numeric weight_kg "0 or more"
    }
```

"Missed" is not stored: a planned workout whose date has passed is shown as missed
(`Workout.effective_status`), so nothing has to update rows overnight.

## Logging a set and keeping the cache correct

```mermaid
sequenceDiagram
    actor User
    participant W as workouts.add_set
    participant DB as PostgreSQL
    participant P as progress.py (session events)
    participant R as Redis

    User->>W: POST /workouts/42/sets (CSRF token, exercise, reps, weight in lb)
    W->>DB: load workout 42 where user_id = current user
    alt not the user's workout
        W-->>User: 404
    else
        W->>W: validate form, convert lb to kg
        W->>DB: INSERT workout_sets, COMMIT
        DB-->>P: after_flush: note user_id of the changed workout
        P->>R: after_commit: DEL progress:v1:{user_id}
        W-->>User: 302 to /workouts/42#sets
    end

    User->>W: GET /progress
    W->>P: get_progress(user_id, today)
    P->>R: GET progress:v1:{user_id}
    alt cached and computed today
        R-->>P: summary
    else missing, stale or Redis down
        P->>DB: completed sets and workouts
        P->>P: stats.py: records, weekly volume, streak
        P->>R: SET summary, expires in 24 h
    end
    P-->>W: summary
    W-->>User: progress page in the user's unit
```

A rollback discards the noted user IDs, so failed changes never clear the cache. If Redis is
unavailable, every cache call is treated as a miss and logged, and the page is computed directly.

## Build, test and delivery

```mermaid
flowchart LR
    dev["Developer<br/>branch per issue"] -->|pull request| gh["GitHub"]
    gh --> ci
    subgraph ci["GitHub Actions"]
        direction TB
        lint["Lint and test<br/>Ruff, pytest + coverage<br/>PostgreSQL 17, Redis 7 services"]
        docker["Docker<br/>compose up, health check, seed"]
        devc["DevContainer<br/>build, setup, tests inside"]
        audit["Dependency audit<br/>pip-audit"]
        codeql["CodeQL<br/>Python + workflows"]
    end
    ci -->|required checks pass| merge["Squash-merge to main<br/>'closes #issue (#PR)'"]
    merge --> badge["Coverage badge<br/>badges branch"]
    merge --> deploy["Deploy job<br/>Render deploy hook for this commit"]
    deploy --> render["Render<br/>migrate, start, /api/health shows the commit"]
    dependabot["Dependabot<br/>weekly update PRs"] --> gh
    nightly["Nightly backup job<br/>pg_dump, encrypt, restore, verify"] -.-> render
```

`main` is protected: changes arrive only through pull requests, and **Lint and test**,
**Docker** and **DevContainer** must pass first.
