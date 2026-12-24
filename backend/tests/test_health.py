import json

from fastapi.responses import JSONResponse

from app.api.v1.routes.health import health_check


def test_health_returns_503_when_database_is_unavailable(monkeypatch) -> None:
    monkeypatch.setattr("app.api.v1.routes.health.check_database_connection", lambda: False)
    response = health_check()
    assert isinstance(response, JSONResponse)
    assert response.status_code == 503
    assert json.loads(response.body) == {"status": "unavailable", "database": "unavailable", "version": "0.1.0"}


def test_health_returns_ok_when_database_is_available(monkeypatch) -> None:
    monkeypatch.setattr("app.api.v1.routes.health.check_database_connection", lambda: True)
    response = health_check()
    assert response.status == "ok"
    assert response.database == "available"
    assert response.version == "0.1.0"
