from fastapi.testclient import TestClient

from app.db.session import get_db_session
from app.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_database_health_endpoint_uses_database_dependency() -> None:
    class FakeSession:
        async def execute(self, _statement):
            return 1

    async def fake_session():
        yield FakeSession()

    app.dependency_overrides[get_db_session] = fake_session
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/health/db")
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
