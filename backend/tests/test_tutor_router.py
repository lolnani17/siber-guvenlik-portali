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
