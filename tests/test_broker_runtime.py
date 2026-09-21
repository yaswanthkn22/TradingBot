from datetime import date, datetime, timezone
import os
import time
import uuid

os.environ["TRADINGBOT_DATABASE_URL"] = "sqlite:///./test_tradingbot.db"
os.environ["TRADINGBOT_JWT_SECRET_KEY"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["TRADINGBOT_MARKET_DATA_PROVIDER"] = "mock"

import pytest

from app.database import Base, SessionLocal, engine, init_db
from app.domain.enums import BrokerCode, LegStatus, LegType, OptionType, RunMode, RunStatus, TokenStatus
from app.engine.broker_runtime import BrokerRuntime
from app.engine.runner import StrategyRunner
from app.gateways.market_data_gateway_factory import (
    BrokerNotAuthorizedError,
    get_market_data_gateway_for_connection,
)
from app.gateways.zerodha_market_data_gateway import ZerodhaMarketDataGateway
from app.models.broker_connection import BrokerConnection
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.repositories.strategy_leg_repository import StrategyLegRepository
from app.repositories.strategy_run_repository import StrategyRunRepository
from app.repositories.strategy_run_snapshot_repository import StrategyRunSnapshotRepository
from app.repositories.user_repository import UserRepository
from app.security import encrypt_credential
from tests.mocks.mock_market_data_gateway import MockMarketDataGateway


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=engine)
    init_db()


def _create_user_and_connection(db, email: str, broker_user_id: str, key: str = "k", secret: str = "s"):
    user_repo = UserRepository(db)
    user = user_repo.create(email, "pass")
    conn_repo = BrokerConnectionRepository(db)
    conn = conn_repo.create(
        user.id,
        broker_user_id,
        encrypt_credential(key),
        encrypt_credential(secret),
        broker_code=BrokerCode.ZERODHA,
    )
    conn_repo.update_access_token(
        conn.id,
        encrypt_credential(f"token_{broker_user_id}"),
        datetime.now(timezone.utc),
    )
    return user, conn


def test_1_and_12_two_runs_same_connection_share_one_runtime_no_duplicates():
    with SessionLocal() as db:
        user, conn = _create_user_and_connection(db, "u1@test.com", "CLIENT1")
        run_repo = StrategyRunRepository(db)
        run1 = run_repo.create_draft(user.id, conn.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)
        run2 = run_repo.create_draft(user.id, conn.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)
        run_repo.mark_active(run1.id)
        run_repo.mark_active(run2.id)
        conn_id = conn.id
        run1_id = run1.id
        run2_id = run2.id

    runner = StrategyRunner()
    runner.startup(start_threads=False)

    # 1. Two runs sharing same connection share exactly one runtime
    assert len(runner.runtimes) == 1
    assert conn_id in runner.runtimes
    runtime = runner.runtimes[conn_id]
    assert runtime.assigned_run_ids == {run1_id, run2_id}

    # 12. Re-sync does not create duplicate runtimes
    with SessionLocal() as db:
        runner.sync_runtimes(db, start_threads=False)
    assert len(runner.runtimes) == 1
    assert runner.runtimes[conn_id] is runtime


def test_2_two_runs_different_connections_use_different_runtimes():
    with SessionLocal() as db:
        user1, conn1 = _create_user_and_connection(db, "u1@test.com", "CLIENT1")
        user2, conn2 = _create_user_and_connection(db, "u2@test.com", "CLIENT2")

        run_repo = StrategyRunRepository(db)
        run1 = run_repo.create_draft(user1.id, conn1.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)
        run2 = run_repo.create_draft(user2.id, conn2.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)
        run_repo.mark_active(run1.id)
        run_repo.mark_active(run2.id)

        conn1_id = conn1.id
        conn2_id = conn2.id
        run1_id = run1.id
        run2_id = run2.id

    runner = StrategyRunner()
    runner.startup(start_threads=False)

    assert len(runner.runtimes) == 2
    assert conn1_id in runner.runtimes
    assert conn2_id in runner.runtimes

    rt1 = runner.runtimes[conn1_id]
    rt2 = runner.runtimes[conn2_id]
    assert rt1 is not rt2
    assert rt1.assigned_run_ids == {run1_id}
    assert rt2.assigned_run_ids == {run2_id}


def test_3_and_4_ticks_isolation_between_runtimes():
    conn1_id = uuid.uuid4()
    conn2_id = uuid.uuid4()

    gw1 = MockMarketDataGateway()
    gw2 = MockMarketDataGateway()

    rt1 = BrokerRuntime(conn1_id, BrokerCode.ZERODHA, gw1)
    rt2 = BrokerRuntime(conn2_id, BrokerCode.ZERODHA, gw2)

    rt1.token_to_symbol["1001"] = "NIFTY_25000_CE"
    rt2.token_to_symbol["1001"] = "BANKNIFTY_52000_CE"

    # Push ticks to Runtime A
    rt1.on_ticks([{"instrument_token": "1001", "last_price": 150.0}])
    ticks1 = rt1.tick_buffer.wait_and_drain(timeout=0)
    rt1.quote_store.update_raw_ticks(ticks1, rt1.token_to_symbol)

    # Assert Runtime A QuoteStore is updated
    assert rt1.quote_store.get_ltp("NIFTY_25000_CE") == 150.0

    # Assert Runtime B QuoteStore is completely unaffected
    assert rt2.quote_store.get_ltp("NIFTY_25000_CE") is None
    assert rt2.quote_store.get_ltp("BANKNIFTY_52000_CE") is None

    # Push ticks to Runtime B
    rt2.on_ticks([{"instrument_token": "1001", "last_price": 450.0}])
    ticks2 = rt2.tick_buffer.wait_and_drain(timeout=0)
    rt2.quote_store.update_raw_ticks(ticks2, rt2.token_to_symbol)

    # Assert Runtime B QuoteStore updated with its own symbol & price
    assert rt2.quote_store.get_ltp("BANKNIFTY_52000_CE") == 450.0
    # Runtime A QuoteStore remains intact at 150.0
    assert rt1.quote_store.get_ltp("NIFTY_25000_CE") == 150.0


def test_5_strategy_run_processed_only_by_assigned_runtime():
    with SessionLocal() as db:
        user1, conn1 = _create_user_and_connection(db, "u1@test.com", "CLIENT1")
        user2, conn2 = _create_user_and_connection(db, "u2@test.com", "CLIENT2")

        run_repo = StrategyRunRepository(db)
        run1 = run_repo.create_draft(user1.id, conn1.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)
        run2 = run_repo.create_draft(user2.id, conn2.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)

        snap_repo = StrategyRunSnapshotRepository(db)
        params = {
            "underlying": "NIFTY",
            "position_quantity": 50,
            "target_points": 50.0,
            "overall_stop_loss_points": 10.0,
            "trailing_activation_points": 40.0,
            "trailing_lock_percentage": 80.0,
            "individual_leg_stop_loss_percentage": 50.0,
            "imbalance_threshold": 40.0,
            "maximum_rebalances": 5,
            "order_retry_count": 3,
            "strike_window_size": 10,
            "short_ce_strike": 25000.0,
            "short_pe_strike": 24000.0,
            "ce_hedge_strike": 25500.0,
            "pe_hedge_strike": 23500.0,
        }
        snap_repo.freeze_snapshot(run1.id, "NIFTY_POSITIONAL_STRANGLE", "1.0", params)
        snap_repo.freeze_snapshot(run2.id, "NIFTY_POSITIONAL_STRANGLE", "1.0", params)

        leg_repo = StrategyLegRepository(db)
        ce1 = leg_repo.create_leg(run1.id, LegType.SHORT_CE, "1001", "NIFTY_CE_1", 25000.0, OptionType.CE, date(2026, 9, 22), 50, entry_reference_price=10.0)
        pe1 = leg_repo.create_leg(run1.id, LegType.SHORT_PE, "1002", "NIFTY_PE_1", 24000.0, OptionType.PE, date(2026, 9, 22), 50, entry_reference_price=10.0)
        leg_repo.mark_open(ce1.id, 50, 10.0)
        leg_repo.mark_open(pe1.id, 50, 10.0)

        ce2 = leg_repo.create_leg(run2.id, LegType.SHORT_CE, "2001", "NIFTY_CE_2", 25000.0, OptionType.CE, date(2026, 9, 22), 50, entry_reference_price=10.0)
        pe2 = leg_repo.create_leg(run2.id, LegType.SHORT_PE, "2002", "NIFTY_PE_2", 24000.0, OptionType.PE, date(2026, 9, 22), 50, entry_reference_price=10.0)
        leg_repo.mark_open(ce2.id, 50, 10.0)
        leg_repo.mark_open(pe2.id, 50, 10.0)

        run_repo.mark_active(run1.id)
        run_repo.mark_active(run2.id)

        conn1_id = conn1.id
        conn2_id = conn2.id
        run1_id = run1.id
        run2_id = run2.id

    runner = StrategyRunner()
    runner.startup(start_threads=False)

    rt1 = runner.runtimes[conn1_id]
    rt2 = runner.runtimes[conn2_id]

    rt1.token_to_symbol["1001"] = "NIFTY_CE_1"
    rt1.token_to_symbol["1002"] = "NIFTY_PE_1"
    rt2.token_to_symbol["2001"] = "NIFTY_CE_2"
    rt2.token_to_symbol["2002"] = "NIFTY_PE_2"

    # Emit adverse tick for Run 1 on Runtime A: price moves from 10.0 to 50.0 (adverse 40 >= 10 SL)
    rt1.on_ticks([{"instrument_token": "1001", "last_price": 50.0, "average_price": 40.0}])
    rt1.process_pending_ticks(timeout=0)

    with SessionLocal() as db:
        run_repo = StrategyRunRepository(db)
        r1 = run_repo.get_by_id(run1_id)
        r2 = run_repo.get_by_id(run2_id)

        # Run 1 exited via Runtime 1
        assert r1.status == RunStatus.EXITED
        # Run 2 on Runtime 2 is strictly unaffected and remains ACTIVE
        assert r2.status == RunStatus.ACTIVE


def test_6_runtime_uses_credentials_from_its_own_connection():
    with SessionLocal() as db:
        _, conn_a = _create_user_and_connection(db, "a@test.com", "USER_A", key="KEY_A", secret="SEC_A")
        _, conn_b = _create_user_and_connection(db, "b@test.com", "USER_B", key="KEY_B", secret="SEC_B")

        # Explicitly requesting Zerodha gateway
        gw_a = get_market_data_gateway_for_connection(conn_a, provider="zerodha")
        gw_b = get_market_data_gateway_for_connection(conn_b, provider="zerodha")

        assert isinstance(gw_a, ZerodhaMarketDataGateway)
        assert isinstance(gw_b, ZerodhaMarketDataGateway)
        assert gw_a.api_key == "KEY_A"
        assert gw_a.access_token == "token_USER_A"
        assert gw_b.api_key == "KEY_B"
        assert gw_b.access_token == "token_USER_B"


def test_7_different_broker_codes_select_correct_gateway():
    # Mock provider selects mock gateway
    mock_gw = get_market_data_gateway_for_connection(None, provider="mock")
    assert isinstance(mock_gw, MockMarketDataGateway)

    # Unsupported provider raises ValueError
    with pytest.raises(ValueError) as exc:
        get_market_data_gateway_for_connection(None, provider="unknown_broker")
    assert "Unsupported MARKET_DATA_PROVIDER" in str(exc.value)


def test_8_one_runtime_shutting_down_does_not_shut_down_another():
    conn1_id = uuid.uuid4()
    conn2_id = uuid.uuid4()

    gw1 = MockMarketDataGateway()
    gw2 = MockMarketDataGateway()

    rt1 = BrokerRuntime(conn1_id, BrokerCode.ZERODHA, gw1)
    rt2 = BrokerRuntime(conn2_id, BrokerCode.ZERODHA, gw2)

    rt1.start()
    rt2.start()

    assert rt1.is_alive()
    assert rt2.is_alive()

    # Shut down Runtime 1
    rt1.stop(timeout=2.0)
    assert not rt1.is_alive()

    # Runtime 2 remains running
    assert rt2.is_alive()

    # Clean up Runtime 2
    rt2.stop(timeout=2.0)
    assert not rt2.is_alive()


def test_9_tick_callbacks_are_non_blocking_and_publish_to_correct_buffer():
    conn1_id = uuid.uuid4()
    conn2_id = uuid.uuid4()

    gw1 = MockMarketDataGateway()
    gw2 = MockMarketDataGateway()

    rt1 = BrokerRuntime(conn1_id, BrokerCode.ZERODHA, gw1)
    rt2 = BrokerRuntime(conn2_id, BrokerCode.ZERODHA, gw2)

    start = time.perf_counter()
    rt1.on_ticks([{"instrument_token": "999", "last_price": 50.0}])
    elapsed = time.perf_counter() - start

    # Callback must be virtually instant (sub-millisecond handoff)
    assert elapsed < 0.05
    assert "999" in rt1.tick_buffer._latest_by_token
    assert "999" not in rt2.tick_buffer._latest_by_token


def test_10_and_11_single_connection_and_paper_mock_mode():
    with SessionLocal() as db:
        user, conn = _create_user_and_connection(db, "single@test.com", "CLIENT_SINGLE")
        run_repo = StrategyRunRepository(db)
        run = run_repo.create_draft(user.id, conn.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)
        run_repo.mark_active(run.id)
        conn_id = conn.id

    runner = StrategyRunner()
    runner.startup(start_threads=False)

    assert len(runner.runtimes) == 1
    rt = runner.get_runtime(conn_id)
    assert rt is not None
    assert isinstance(rt.gateway, MockMarketDataGateway)

    runner.shutdown()
    assert len(runner.runtimes) == 0
