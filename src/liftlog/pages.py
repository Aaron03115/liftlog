"""Public pages and the health check."""

from flask import Blueprint, current_app, g, jsonify, render_template
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from liftlog import cache
from liftlog.db import db

bp = Blueprint("pages", __name__)


@bp.get("/")
def index():
    """The landing page, or the logged-in user's dashboard."""
    from liftlog.workouts import upcoming_workouts  # avoids a circular import at startup

    upcoming = upcoming_workouts() if g.user is not None else []
    return render_template("index.html", upcoming=upcoming)


@bp.get("/api/health")
def health():
    """Report whether the app can reach its database; used by Docker and deployments.

    The cache is reported but never fails the check, because the app works without it.
    """
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        current_app.logger.warning(
            "Health check failed: database unreachable (%s)", type(exc).__name__
        )
        return jsonify(status="error", database="unreachable", cache=cache.status()), 503
    return jsonify(status="ok", database="ok", cache=cache.status())
