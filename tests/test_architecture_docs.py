"""The architecture document must keep naming every route, table and column in the code."""

import re
from pathlib import Path

import pytest

from liftlog import create_app
from liftlog.db import db

DOC = (Path(__file__).resolve().parents[1] / "docs" / "architecture.md").read_text(encoding="utf-8")


def documented_path(rule: str) -> str:
    """Flask writes <int:workout_id>; the document writes <workout_id>."""
    return re.sub(r"<(?:\w+:)?(\w+)>", r"<\1>", rule)


ROUTES = [
    rule
    for rule in create_app({"REDIS_URL": None}).url_map.iter_rules()
    if rule.endpoint != "static"
]


@pytest.mark.parametrize("rule", ROUTES, ids=lambda r: r.endpoint)
def test_every_route_is_documented(rule):
    path = documented_path(rule.rule)
    methods = sorted(rule.methods - {"HEAD", "OPTIONS"})
    row = next((line for line in DOC.splitlines() if f"| `{path}` |" in line), None)
    assert row is not None, f"{path} is missing from the routes table"
    assert all(method in row for method in methods), f"{path} should list {methods}"


def er_diagram_entity(table: str) -> str:
    match = re.search(rf"^    {table} \{{(.*?)^    \}}", DOC, re.MULTILINE | re.DOTALL)
    assert match, f"table {table} is missing from the ER diagram"
    return match.group(1)


@pytest.mark.parametrize("table", db.metadata.sorted_tables, ids=lambda t: t.name)
def test_every_table_and_column_is_in_the_er_diagram(table):
    entity = er_diagram_entity(table.name)
    documented = set(re.findall(r"^\s+\w+ (\w+)", entity, re.MULTILINE))
    assert documented == {column.name for column in table.columns}
