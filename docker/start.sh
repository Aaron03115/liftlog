#!/bin/sh
# Start the production server. The image's default command, used by Render and Docker Compose.
#
# RUN_MIGRATIONS=1 applies any new database migrations first (Alembic skips ones already run).
# PORT is set by the hosting platform; WEB_CONCURRENCY (gunicorn workers) is set by Render
# from the instance's CPUs.
set -eu

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    flask --app liftlog db upgrade
fi

exec gunicorn \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-2}" \
    --access-logfile - \
    "liftlog:create_app()"
