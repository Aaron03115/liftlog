def test_landing_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "<h1>LiftLog</h1>" in response.text


def test_health_reports_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_unknown_page_is_404(client):
    assert client.get("/missing").status_code == 404
