import os
import uuid
import pytest
from fastapi.testclient import TestClient

os.environ["TRADINGBOT_DATABASE_URL"] = "sqlite:///./test_tradingbot.db"
os.environ["TRADINGBOT_JWT_SECRET_KEY"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["TRADINGBOT_MARKET_DATA_PROVIDER"] = "mock"

from app.database import Base, engine, init_db
from app.main import app


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=engine)
    init_db()


def test_pure_rest_api_full_flow():
    client = TestClient(app)

    # 1. Register user via pure JSON
    reg_resp = client.post(
        "/api/auth/register",
        json={"email": "rest_tester@example.com", "password": "securepassword123"},
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["email"] == "rest_tester@example.com"

    # 2. Login via pure JSON
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "rest_tester@example.com", "password": "securepassword123"},
    )
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert "access_token" in login_data
    assert login_data["user"]["email"] == "rest_tester@example.com"

    token = login_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Check me via Bearer token
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "rest_tester@example.com"

    # 4. Save broker credentials via pure JSON
    save_cred_resp = client.post(
        "/api/broker/credentials",
        headers=headers,
        json={
            "broker_user_id": "CLIENT_TEST",
            "api_key": "dummy_api_key",
            "api_secret": "dummy_api_secret",
        },
    )
    assert save_cred_resp.status_code == 200
    assert save_cred_resp.json()["broker_user_id"] == "CLIENT_TEST"

    # 5. Check broker status
    status_resp = client.get("/api/broker/status", headers=headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["token_status"] == "EXPIRED"
    assert status_resp.json()["ready_to_trade"] is False

    # 6. List strategies
    strat_resp = client.get("/api/strategies", headers=headers)
    assert strat_resp.status_code == 200
    assert len(strat_resp.json()) >= 1
    assert strat_resp.json()[0]["code"] == "NIFTY_POSITIONAL_STRANGLE"

    # 7. Create strategy configuration template via JSON
    tpl_payload = {
        "name": "Intraday/Positional 50pt Strangle",
        "strategy_code": "NIFTY_POSITIONAL_STRANGLE",
        "parameters": {
            "underlying": "NIFTY",
            "position_quantity": 50,
            "strike_window_size": 40,
            "target_points": 50.0,
            "overall_stop_loss_points": 25.0,
            "trailing_activation_points": 40.0,
            "trailing_lock_percentage": 80.0,
            "individual_leg_stop_loss_percentage": 50.0,
            "imbalance_threshold": 40.0,
            "maximum_rebalances": 5,
            "order_retry_count": 3,
            "short_ce_strike": 25200.0,
            "short_pe_strike": 24800.0,
            "ce_hedge_strike": 25600.0,
            "pe_hedge_strike": 24400.0,
            "ce_hedge_quantity": 50,
            "pe_hedge_quantity": 50,
            "live_or_paper_mode": "PAPER",
        },
    }
    tpl_resp = client.post("/api/strategy-configurations", headers=headers, json=tpl_payload)
    assert tpl_resp.status_code == 200
    template_id = tpl_resp.json()["id"]

    # 8. Get template
    get_tpl_resp = client.get(f"/api/strategy-configurations/{template_id}", headers=headers)
    assert get_tpl_resp.status_code == 200
    assert get_tpl_resp.json()["name"] == "Intraday/Positional 50pt Strangle"

    # 9. Create draft run from template
    run_resp = client.post(
        "/api/strategy-runs",
        headers=headers,
        json={"template_id": template_id},
    )
    assert run_resp.status_code == 200
    run_id = run_resp.json()["id"]
    assert run_resp.json()["status"] == "DRAFT"

    # 10. Start strategy run
    start_resp = client.post(f"/api/strategy-runs/{run_id}/start", headers=headers)
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "ACTIVE"

    # 11. Inspect positions / legs
    legs_resp = client.get(f"/api/strategy-runs/{run_id}/positions", headers=headers)
    assert legs_resp.status_code == 200
    assert len(legs_resp.json()) == 4  # Short CE, Short PE, Hedge CE, Hedge PE

    # 12. Inspect PnL
    pnl_resp = client.get(f"/api/strategy-runs/{run_id}/pnl", headers=headers)
    assert pnl_resp.status_code == 200
    assert "combined_premium" in pnl_resp.json()

    # 13. Inspect orders
    orders_resp = client.get(f"/api/strategy-runs/{run_id}/orders", headers=headers)
    assert orders_resp.status_code == 200
    assert len(orders_resp.json()) == 4

    # 14. Exit run
    exit_resp = client.post(f"/api/strategy-runs/{run_id}/exit", headers=headers)
    assert exit_resp.status_code == 200
    assert exit_resp.json()["status"] == "EXITED"

