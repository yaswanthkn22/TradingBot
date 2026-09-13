import os
import uuid

os.environ["TRADINGBOT_DATABASE_URL"] = "sqlite:///./test_tradingbot.db"
os.environ["TRADINGBOT_JWT_SECRET_KEY"] = "test-secret-that-is-at-least-32-bytes-long"

from fastapi.testclient import TestClient
import pytest

from app.database import Base, SessionLocal, engine, init_db
from app.domain.enums import ActionReason, LegStatus, RunMode, RunStatus
from app.main import app
from app.models.strategy_definition import StrategyDefinition
from app.repositories.strategy_configuration_repository import StrategyConfigurationRepository
from app.repositories.user_repository import UserRepository
from app.services.strategy_run_service import StrategyRunService


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=engine)
    init_db()


def test_full_run_lifecycle_and_api():
    client = TestClient(app)

    # 1. Register & Login
    client.post(
        "/auth/register",
        data={"email": "operator@example.com", "password": "securepassword123"},
        follow_redirects=False,
    )
    login_resp = client.post(
        "/auth/login",
        data={"email": "operator@example.com", "password": "securepassword123"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 303
    assert "access_token" in login_resp.cookies

    # 2. Broker Connection Status API
    status_resp = client.get("/broker/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["ready_to_trade"] is False

    # Save credentials
    save_resp = client.post(
        "/broker/save-credentials",
        data={"broker_user_id": "CLIENT123", "api_key": "my_api_key", "api_secret": "my_api_secret"},
        follow_redirects=False,
    )
    assert save_resp.status_code == 303

    # 3. Strategy Catalog API
    strat_resp = client.get("/api/strategies")
    assert strat_resp.status_code == 200
    assert len(strat_resp.json()) >= 1
    assert strat_resp.json()[0]["code"] == "NIFTY_POSITIONAL_STRANGLE"

    # 4. Create Strategy Configuration Template
    template_data = {
        "strategy_code": "NIFTY_POSITIONAL_STRANGLE",
        "name": "Test Wednesday Strangle",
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
            "ce_hedge_quantity": 50,
            "pe_hedge_quantity": 50,
            "live_or_paper_mode": "PAPER",
        },
    }
    create_tpl_resp = client.post("/strategy-configurations", json=template_data)
    assert create_tpl_resp.status_code == 200
    template_id = create_tpl_resp.json()["id"]

    # 5. Create Draft Strategy Run from Template
    create_run_resp = client.post(
        "/strategy-runs",
        data={"template_id": template_id},
        headers={"accept": "application/json"},
    )
    assert create_run_resp.status_code == 200
    run_id = create_run_resp.json()["id"]
    assert create_run_resp.json()["status"] == "DRAFT"

    # Check immutable configuration snapshot was frozen
    cfg_resp = client.get(f"/strategy-runs/{run_id}/configuration")
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["position_quantity"] == 50

    # 6. Start Run (executes controlled entry in paper mode)
    start_resp = client.post(
        f"/strategy-runs/{run_id}/start",
        headers={"accept": "application/json"},
    )
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "ACTIVE"

    # 7. Check Open Positions & Legs
    positions_resp = client.get(f"/strategy-runs/{run_id}/positions")
    assert positions_resp.status_code == 200
    positions = positions_resp.json()
    assert len(positions) == 4  # 2 shorts + 2 hedges

    # Check orders
    orders_resp = client.get(f"/strategy-runs/{run_id}/orders")
    assert orders_resp.status_code == 200
    orders = orders_resp.json()
    assert len(orders) == 4
    for o in orders:
        assert o["status"] == "FILLED"

    # Check events
    events_resp = client.get(f"/strategy-runs/{run_id}/events")
    assert events_resp.status_code == 200
    assert len(events_resp.json()) >= 2

    # 8. Exit Run
    exit_resp = client.post(
        f"/strategy-runs/{run_id}/exit",
        headers={"accept": "application/json"},
    )
    assert exit_resp.status_code == 200
    assert exit_resp.json()["status"] == "EXITED"

    # Verify positions are now closed
    closed_pos_resp = client.get(f"/strategy-runs/{run_id}/positions")
    assert closed_pos_resp.status_code == 200
    assert len(closed_pos_resp.json()) == 0  # no open legs

