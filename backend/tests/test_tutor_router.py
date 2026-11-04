from fastapi.testclient import TestClient

from app.main import app


def test_ask_requires_a_bearer_token():
    with TestClient(app) as client:
        response = client.post("/api/v1/tutor/ask", json={"question": "Firewall nedir?"})
    assert response.status_code == 401


def test_ask_rejects_oversized_questions():
    from app.auth.deps import current_user

    app.dependency_overrides[current_user] = lambda: None
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/tutor/ask", json={"question": "a" * 2001})
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_stream_returns_503_when_search_embedding_fails(monkeypatch):
    from app.auth.deps import current_user
    from app.db.session import get_db_session
    from app.llm.gateway import LLMError
    from app.tutor import service

    class FakeSession:
        async def close(self):
            pass

    async def fake_session():
        yield FakeSession()

    async def failing_retrieval(*_args, **_kwargs):
        raise LLMError("embedding provider down")

    monkeypatch.setattr(service, "retrieve_sources", failing_retrieval)
    app.dependency_overrides[current_user] = lambda: None
    app.dependency_overrides[get_db_session] = fake_session
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/tutor/ask/stream", json={"question": "Firewall nedir?"})
        assert response.status_code == 503
    finally:
        app.dependency_overrides.clear()
