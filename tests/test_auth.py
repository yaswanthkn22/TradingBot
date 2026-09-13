import os

os.environ["TRADINGBOT_DATABASE_URL"] = "sqlite:///./test_tradingbot.db"
os.environ["TRADINGBOT_JWT_SECRET_KEY"] = "test-secret-that-is-at-least-32-bytes-long"

from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app


def setup_module():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_register_login_me_logout():
    client = TestClient(app)

    response = client.post(
        "/auth/register",
        data={"email": "user@example.com", "password": "strong-password"},
        follow_redirects=False,
    )
    assert response.status_code == 303

    response = client.post(
        "/auth/login",
        data={"email": "user@example.com", "password": "strong-password"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "access_token" in response.cookies

    response = client.get("/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"

    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "user@example.com" in response.text

    response = client.post("/auth/logout", follow_redirects=False)
    assert response.status_code == 303

    response = client.get("/auth/me")
    assert response.status_code == 401


def test_invalid_login_returns_401():
    client = TestClient(app)

    client.post(
        "/auth/register",
        data={"email": "invalid-login@example.com", "password": "strong-password"},
        follow_redirects=False,
    )

    response = client.post(
        "/auth/login",
        data={"email": "invalid-login@example.com", "password": "wrong-password"},
        follow_redirects=False,
    )

    assert response.status_code == 401
