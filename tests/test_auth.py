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
        "/api/auth/register",
        json={"email": "user@example.com", "password": "strong-password"},
    )
    assert response.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "strong-password"},
    )
    assert response.status_code == 200
    assert "access_token" in response.cookies

    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"

    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "user@example.com" in response.text

    response = client.post("/api/auth/logout")
    assert response.status_code == 200

    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_invalid_login_returns_401():
    client = TestClient(app)

    client.post(
        "/api/auth/register",
        json={"email": "invalid-login@example.com", "password": "strong-password"},
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "invalid-login@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401
