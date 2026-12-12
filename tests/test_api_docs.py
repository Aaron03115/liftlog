"""The OpenAPI description must match the app's real routes and responses."""

import re

import pytest
from jsonschema import validate as validate_json
from openapi_spec_validator import validate as validate_openapi

from liftlog import create_app
from liftlog.pages import openapi_spec

SPEC = openapi_spec()
APP = create_app({"REDIS_URL": None})
ROUTES = {
    re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", rule.rule): sorted(
        m.lower() for m in rule.methods - {"HEAD", "OPTIONS"}
    )
    for rule in APP.url_map.iter_rules()
    if rule.endpoint != "static"
}


def test_spec_is_valid_openapi():
    validate_openapi(SPEC)


def test_spec_documents_exactly_the_apps_routes_and_methods():
    documented = {path: sorted(item) for path, item in SPEC["paths"].items()}
    assert documented == ROUTES


@pytest.mark.parametrize("path", sorted(SPEC["paths"]))
def test_every_path_parameter_is_described(path):
    for method, op in SPEC["paths"][path].items():
        in_path = {
            p["name"]
            for p in (
                SPEC["components"]["parameters"][ref["$ref"].rsplit("/", 1)[1]]
                if "$ref" in ref
                else ref
                for ref in op.get("parameters", [])
            )
            if p["in"] == "path"
        }
        assert in_path == set(re.findall(r"{(\w+)}", path)), f"{method} {path}"


def test_openapi_json_is_served(client):
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.get_json() == SPEC


def test_docs_page_lists_every_operation(client):
    response = client.get("/api/docs")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    for path, item in SPEC["paths"].items():
        for method in item:
            assert f"<code>{method.upper()} {path}</code>" in page
    assert "Requires login." in page and "No login needed." in page
    assert "set-reps" in page and "One of: lb, kg." in page


def test_unhealthy_response_matches_its_schema():
    app = create_app(
        {
            "TESTING": True,
            "REDIS_URL": None,
            "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://x:x@127.0.0.1:1/missing_test",
            "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"connect_timeout": 1}},
        }
    )
    response = app.test_client().get("/api/health")
    assert response.status_code == 503
    validate_json(response.get_json(), SPEC["components"]["schemas"]["Health"])


@pytest.mark.db
def test_healthy_response_matches_its_schema(web):
    response = web.get("/api/health")
    assert response.status_code == 200
    validate_json(response.get_json(), SPEC["components"]["schemas"]["Health"])


def test_posts_without_a_csrf_token_get_400_as_documented(client):
    client.application.config["WTF_CSRF_ENABLED"] = True
    assert client.post("/logout").status_code == 400
    assert "400" in SPEC["paths"]["/logout"]["post"]["responses"]


def test_inline_code_escapes_html_before_formatting():
    from liftlog.pages import inline_code

    assert inline_code("use `/login?next=` <b>") == ("use <code>/login?next=</code> &lt;b&gt;")
