"""Public pages and the health check."""

from flask import Blueprint, jsonify, render_template

bp = Blueprint("pages", __name__)


@bp.get("/")
def index():
    """Show the landing page."""
    return render_template("index.html")


@bp.get("/api/health")
def health():
    """Report that the process is up, for deployment checks."""
    return jsonify(status="ok")
