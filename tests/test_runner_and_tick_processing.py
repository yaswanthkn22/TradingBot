from datetime import date, datetime, timezone
import os

os.environ["TRADINGBOT_DATABASE_URL"] = "sqlite:///./test_tradingbot.db"
os.environ["TRADINGBOT_JWT_SECRET_KEY"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["TRADINGBOT_MARKET_DATA_PROVIDER"] = "mock"

import pytest

from app.database import Base, SessionLocal, engine, init_db
from app.domain.enums import LegStatus, LegType, OptionType, RunMode, RunStatus
from app.domain.strategies.base import CandidateStrike
from app.engine.runner import StrategyRunner
from tests.mocks.mock_market_data_gateway import MockMarketDataGateway
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.repositories.strategy_configuration_repository import StrategyConfigurationRepository
from app.repositories.strategy_leg_repository import StrategyLegRepository
from app.repositories.strategy_run_repository import StrategyRunRepository
from app.repositories.strategy_run_snapshot_repository import StrategyRunSnapshotRepository
from app.repositories.user_repository import UserRepository


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=engine)
    init_db()


def test_runner_tick_processing_and_rebalance():
    with SessionLocal() as db:
        user_repo = UserRepository(db)
        user = user_repo.create("runner_test@example.com", "pass")

        conn_repo = BrokerConnectionRepository(db)
        conn = conn_repo.create(user.id, "TEST_CLIENT", "key", "sec")

        run_repo = StrategyRunRepository(db)
        run = run_repo.create_draft(user.id, conn.id, "NIFTY_POSITIONAL_STRANGLE", RunMode.PAPER)

        snap_repo = StrategyRunSnapshotRepository(db)
        snap_repo.freeze_snapshot(
            run.id,
            "NIFTY_POSITIONAL_STRANGLE",
            "1.0",
            {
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
                "short_ce_strike": 25300.0,
                "short_pe_strike": 24700.0,
                "ce_hedge_strike": 25700.0,
                "pe_hedge_strike": 24300.0,
                "ce_hedge_quantity": 50,
                "pe_hedge_quantity": 50,
            },
        )

        leg_repo = StrategyLegRepository(db)
        ce_leg = leg_repo.create_leg(
            run.id, LegType.SHORT_CE, "1001", "NIFTY_25300_CE", 25300.0, OptionType.CE, date(2026, 9, 22), 50, entry_reference_price=10.0
        )
        pe_leg = leg_repo.create_leg(
            run.id, LegType.SHORT_PE, "1002", "NIFTY_24700_PE", 24700.0, OptionType.PE, date(2026, 9, 22), 50, entry_reference_price=10.0
        )
        leg_repo.mark_open(ce_leg.id, 50, 10.0)
        leg_repo.mark_open(pe_leg.id, 50, 10.0)
        run_repo.mark_active(run.id)

    # Instantiate runner with mock ticker
    mock_gateway = MockMarketDataGateway()
    runner = StrategyRunner(gateway=mock_gateway)
    runner.startup()

    # Pre-populate some candidate strikes in quote store
    runner.quote_store.update_raw_ticks(
        [
            {"instrument_token": "1001", "last_price": 10.0, "average_price": 9.5},  # CE = 10
            {"instrument_token": "1002", "last_price": 6.0, "average_price": 7.0},   # PE = 6 (imbalance = 40%)
            {"instrument_token": "247502", "last_price": 9.5, "average_price": 9.0}, # NIFTY_24750_PE candidate (< 24800)
            {"instrument_token": "250001", "last_price": 100.0, "average_price": 100.0}, # ATM CE
            {"instrument_token": "250002", "last_price": 100.0, "average_price": 100.0}, # ATM PE
        ],
        {
            "1001": "NIFTY_25300_CE",
            "1002": "NIFTY_24700_PE",
            "247502": "NIFTY_24750_PE",
            "250001": "NIFTY_25000_CE",
            "250002": "NIFTY_25000_PE",
        },
    )

    # Process ticks
    runner.on_ticks([
        {"instrument_token": "1001", "last_price": 10.0, "average_price": 9.5},
        {"instrument_token": "1002", "last_price": 6.0, "average_price": 7.0},
    ])
    runner.process_pending_ticks(timeout=0)

    # Verify rebalance occurred
    with SessionLocal() as db:
        run_repo = StrategyRunRepository(db)
        active_run = run_repo.get_by_id(run.id)
        assert len(active_run.rebalance_actions) == 1
        assert active_run.rebalance_actions[0].old_instrument == "NIFTY_24700_PE"
        assert active_run.rebalance_actions[0].new_instrument == "NIFTY_24750_PE"

    # Now emit ticks that breach overall stop loss (+25 pts adverse)
    # Combined was 20.0 initially, now CE jumps to 50.0 -> combined 56.0 (adverse 36 pts > 25 pts)
    runner.on_ticks([
        {"instrument_token": "1001", "last_price": 50.0, "average_price": 40.0},
        {"instrument_token": "247502", "last_price": 6.0, "average_price": 7.0},
    ])
    runner.process_pending_ticks(timeout=0)

    with SessionLocal() as db:
        run_repo = StrategyRunRepository(db)
        exited_run = run_repo.get_by_id(run.id)
        assert exited_run.status == RunStatus.EXITED
        assert "breached trailing floor" in (exited_run.exit_reason or "") or "adverse movement" in (exited_run.exit_reason or "")
