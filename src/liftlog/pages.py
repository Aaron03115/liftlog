"""Public pages and the health check."""

import json
import re
from functools import cache as memoize
from pathlib import Path

from flask import Blueprint, current_app, g, jsonify, render_template, send_file
from markupsafe import Markup, escape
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


def _details() -> dict:
    return {"cache": cache.status(), "version": current_app.config.get("APP_VERSION")}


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
        return jsonify(status="error", database="unreachable", **_details()), 503
    return jsonify(status="ok", database="ok", **_details())


OPENAPI_PATH = Path(__file__).resolve().parent / "static" / "openapi.json"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


@memoize
def openapi_spec() -> dict:
    return json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))


def _resolve(spec: dict, item: dict) -> dict:
    """Follow a local `$ref` such as `#/components/responses/NotFound`."""
    if "$ref" not in item:
        return item
    node = spec
    for part in item["$ref"].removeprefix("#/").split("/"):
        node = node[part]
    return node


@bp.app_template_filter("inline_code")
def inline_code(value: str) -> Markup:
    """Escape text, then show `backticked` parts as code, as in the OpenAPI descriptions."""
    code = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", str(escape(value)))
    return Markup(code)  # noqa: S704 - built from escaped text


@bp.get("/api/openapi.json")
def openapi_json():
    """The OpenAPI 3.1 description of every route."""
    return send_file(OPENAPI_PATH, mimetype="application/json")


@bp.get("/api/docs")
def api_docs():
    """A readable page generated from the OpenAPI description."""
    spec = openapi_spec()
    operations = []
    for path, item in spec["paths"].items():
        for method in HTTP_METHODS:
            if method not in item:
                continue
            op = item[method]
            body = op.get("requestBody", {}).get("content", {})
            schema = next(iter(body.values()), {}).get("schema", {})
            operations.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "anchor": f"{method}-{path.strip('/').replace('/', '-') or 'root'}".replace(
                        "{", ""
                    ).replace("}", ""),
                    "tag": op["tags"][0],
                    "summary": op["summary"],
                    "description": op.get("description", ""),
                    "login": op.get("security", spec["security"]) != [],
                    "parameters": [_resolve(spec, p) for p in op.get("parameters", [])],
                    "fields": [
                        {"name": name, "required": name in schema.get("required", []), **field}
                        for name, field in schema.get("properties", {}).items()
                    ],
                    "responses": [
                        (code, _resolve(spec, response)["description"])
                        for code, response in op["responses"].items()
                    ],
                }
            )
    return render_template("api_docs.html", spec=spec, operations=operations)
