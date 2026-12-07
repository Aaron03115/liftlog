# LiftLog

[![CI](https://github.com/Aaron03115/liftlog/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Aaron03115/liftlog/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/Aaron03115/liftlog/badges/coverage.json)](https://github.com/Aaron03115/liftlog/actions/workflows/ci.yml)

A gym workout calendar: schedule workouts, log sets, and track your progress.

## Status

Early development. Planned work is tracked in [issues](https://github.com/Aaron03115/liftlog/issues).

Planned features:

- Accounts
- Monthly calendar of planned, completed and missed workouts
- Workout logging: exercises, sets, reps and weight
- Reusable workout templates
- Progress page: personal records, weekly volume and streaks

## Build and run

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
flask --app liftlog run --debug
```

Open http://localhost:5000.

## Tests and code quality

```bash
pytest --cov          # tests with branch coverage (fails below 90%)
ruff check .          # lint
ruff format .         # format
```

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
