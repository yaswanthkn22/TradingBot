from datetime import date, datetime, timezone
import os

os.environ["TRADINGBOT_DATABASE_URL"] = "sqlite:///./test_tradingbot.db"
os.environ["TRADINGBOT_JWT_SECRET_KEY"] = "test-secret-that-is-at-least-32-bytes-long"

from app.database import Base, SessionLocal, engine, init_db
from app.domain.enums import (
    ActionReason,
    BrokerCode,
    EventSeverity,
    FillSource,
    LegStatus,
    LegType,
    OptionType,
    OrderGroupStatus,
    OrderGroupType,
    OrderOperation,
    OrderStatus,
    OrderType,
    RebalanceStatus,
    RunMode,
    RunStatus,
    TransactionType,
)
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.repositories.fill_repository import FillRepository
from app.repositories.order_group_repository import OrderGroupRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.pnl_snapshot_repository import PnlSnapshotRepository
from app.repositories.rebalance_action_repository import RebalanceActionRepository
from app.repositories.strategy_configuration_repository import StrategyConfigurationRepository
from app.repositories.strategy_event_repository import StrategyEventRepository
from app.repositories.strategy_leg_repository import StrategyLegRepository
from app.repositories.strategy_repository import StrategyRepository
from app.repositories.strategy_run_repository import StrategyRunRepository
from app.repositories.strategy_run_snapshot_repository import StrategyRunSnapshotRepository
from app.repositories.user_repository import UserRepository


def setup_module():
    Base.metadata.drop_all(bind=engine)
    init_db()


def test_complete_repository_lifecycle():
    with SessionLocal() as db:
        user_repo = UserRepository(db)
        user = user_repo.create("trader@example.com", "hashed_secret")
        assert user.id is not None

        broker_repo = BrokerConnectionRepository(db)
        conn = broker_repo.create(
            user_id=user.id,
            broker_user_id="ZER123",
            encrypted_api_key_ref="enc_key",
            encrypted_api_secret_ref="enc_secret",
            broker_code=BrokerCode.ZERODHA,
        )
        assert conn.id is not None
        assert conn.broker_user_id == "ZER123"

        strat_repo = StrategyRepository(db)
        strat = strat_repo.get_by_code("NIFTY_POSITIONAL_STRANGLE")
        assert strat is not None
        assert strat.code == "NIFTY_POSITIONAL_STRANGLE"

        template_repo = StrategyConfigurationRepository(db)
        template = template_repo.create(
            user_id=user.id,
            strategy_code=strat.code,
            name="My Wednesday Strangle",
            parameters={"position_quantity": 50, "strike_window_size": 40},
        )
        assert template.id is not None

        run_repo = StrategyRunRepository(db)
        run = run_repo.create_draft(
            user_id=user.id,
            broker_connection_id=conn.id,
            strategy_code=strat.code,
            mode=RunMode.PAPER,
        )
        assert run.status == RunStatus.DRAFT

        snapshot_repo = StrategyRunSnapshotRepository(db)
        snapshot = snapshot_repo.freeze_snapshot(
            run_id=run.id,
            strategy_code=strat.code,
            strategy_version=strat.version,
            parameters=template.parameters,
        )
        assert snapshot.strategy_run_id == run.id

        leg_repo = StrategyLegRepository(db)
        leg = leg_repo.create_leg(
            run_id=run.id,
            leg_type=LegType.SHORT_CE,
            instrument_token="12345",
            tradingsymbol="NIFTY26SEP25000CE",
            strike=25000.0,
            option_type=OptionType.CE,
            expiry=date(2026, 9, 22),
            intended_quantity=50,
            entry_reference_price=100.0,
        )
        assert leg.status == LegStatus.PLANNED

        group_repo = OrderGroupRepository(db)
        order_group = group_repo.create(run_id=run.id, group_type=OrderGroupType.ENTRY)
        assert order_group.status == OrderGroupStatus.PLANNED

        order_repo = OrderRepository(db)
        order = order_repo.create(
            order_group_id=order_group.id,
            strategy_leg_id=leg.id,
            operation=OrderOperation.ENTRY,
            transaction_type=TransactionType.SELL,
            requested_quantity=50,
            requested_price=100.0,
            order_type=OrderType.MARKET,
        )
        assert order.status == OrderStatus.PLANNED

        fill_repo = FillRepository(db)
        fill = fill_repo.create(
            order_id=order.id,
            quantity=50,
            price=100.0,
            source=FillSource.SIMULATED,
            quote_timestamp=datetime.now(timezone.utc),
        )
        assert fill.id is not None

        order_repo.mark_filled(order.id, 50, 100.0)
        leg_repo.mark_open(leg.id, 50, 100.0)
        group_repo.update_status(order_group.id, OrderGroupStatus.COMPLETED)
        run_repo.mark_active(run.id)

        rebal_repo = RebalanceActionRepository(db)
        action = rebal_repo.create(
            run_id=run.id,
            action_reason=ActionReason.PREMIUM_IMBALANCE,
            old_instrument="NIFTY26SEP24000PE",
            new_instrument="NIFTY26SEP24200PE",
            ce_premium=10.0,
            pe_premium=6.0,
            imbalance_percent=40.0,
        )
        assert action.status == RebalanceStatus.PLANNED

        event_repo = StrategyEventRepository(db)
        event = event_repo.append_event(
            run_id=run.id,
            action_reason=ActionReason.ENTRY,
            message="Entry orders executed successfully",
            severity=EventSeverity.INFO,
        )
        assert event.id is not None

        pnl_repo = PnlSnapshotRepository(db)
        pnl = pnl_repo.create(
            run_id=run.id,
            combined_premium=190.0,
            realized_pnl=0.0,
            unrealized_pnl=500.0,
            net_pnl=500.0,
            max_profit_points=10.0,
            trailing_floor_points=-25.0,
            trailing_active=False,
        )
        assert pnl.id is not None
        assert pnl.net_pnl == 500.0

