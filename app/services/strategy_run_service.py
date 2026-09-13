from datetime import datetime, timezone
from typing import Any, Callable
import uuid

from sqlalchemy.orm import Session

from app.domain.enums import ActionReason, EventSeverity, RunMode, RunStatus, TokenStatus
from app.domain.strategies.base import CandidateStrike
from app.domain.strategies.schemas import PositionalStrangleParameters
from app.domain.strategies.strategy_factory import StrategyFactory
from app.models.strategy_run import StrategyRun
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.strategy_configuration_repository import StrategyConfigurationRepository
from app.repositories.strategy_event_repository import StrategyEventRepository
from app.repositories.strategy_run_repository import StrategyRunRepository
from app.repositories.strategy_run_snapshot_repository import StrategyRunSnapshotRepository
from app.services.instrument_service import InstrumentService
from app.services.position_service import PositionService
from app.services.strategy_execution_service import StrategyExecutionService


class StrategyRunService:
    def __init__(self, db: Session):
        self.db = db
        self.runs = StrategyRunRepository(db)
        self.snapshots = StrategyRunSnapshotRepository(db)
        self.templates = StrategyConfigurationRepository(db)
        self.broker_connections = BrokerConnectionRepository(db)
        self.orders = OrderRepository(db)
        self.events = StrategyEventRepository(db)
        self.positions = PositionService(db)
        self.execution = StrategyExecutionService(db)
        self.instruments = InstrumentService(db)

    def create_draft(
        self,
        user_id: uuid.UUID,
        template_id: uuid.UUID,
        mode: RunMode | None = None,
        broker_connection_id: uuid.UUID | None = None,
    ) -> StrategyRun:
        template = self.templates.get_by_id(template_id)
        if not template:
            raise ValueError(f"Template {template_id} not found")

        # Pick specified or primary broker connection
        conn = None
        if broker_connection_id:
            conn = self.broker_connections.get_by_id(broker_connection_id)
        if not conn:
            conn = self.broker_connections.get_primary_connection(user_id)
        if not conn:
            # Create a default paper broker connection if none exists
            conn = self.broker_connections.create(
                user_id=user_id,
                broker_user_id="PAPER_DEFAULT",
                encrypted_api_key_ref="",
                encrypted_api_secret_ref="",
            )

        run_mode = mode
        if not run_mode:
            configured_mode = template.parameters.get("live_or_paper_mode", "PAPER")
            run_mode = RunMode.LIVE if configured_mode == "LIVE" else RunMode.PAPER

        # Create draft run
        run = self.runs.create_draft(
            user_id=user_id,
            broker_connection_id=conn.id,
            strategy_code=template.strategy_code,
            mode=run_mode,
        )

        # Freeze immutable snapshot
        strategy = StrategyFactory.get(template.strategy_code)
        self.snapshots.freeze_snapshot(
            run_id=run.id,
            strategy_code=template.strategy_code,
            strategy_version="1.0",
            parameters=template.parameters,
        )

        self.events.append_event(
            run_id=run.id,
            action_reason=ActionReason.ENTRY,
            message=f"Created DRAFT run with frozen snapshot from template '{template.name}' ({run_mode.value} mode)",
            severity=EventSeverity.INFO,
        )

        return self.runs.get_by_id(run.id)

    def start(
        self,
        run_id: uuid.UUID,
        price_feed: Callable[[str], float | None] | None = None,
        market_context: dict[str, Any] | None = None,
    ) -> StrategyRun:
        """
        Validates readiness and executes controlled entry.
        Becomes ACTIVE only if entry succeeds; remains DRAFT on failure.
        """
        run = self.runs.get_by_id(run_id)
        if not run:
            raise ValueError(f"Run {run_id} not found")

        if run.status != RunStatus.DRAFT:
            raise ValueError(f"Run {run_id} is in status {run.status.value}, expected DRAFT")

        # In LIVE mode, broker connection must have a valid token
        if run.mode == RunMode.LIVE:
            if run.broker_connection.token_status != TokenStatus.VALID:
                reason = "Zerodha access token is expired or unavailable. Re-authorize broker."
                self.runs.record_start_failure(run.id, reason)
                raise ValueError(reason)

        strategy = StrategyFactory.get(run.strategy_code)
        snapshot = self.snapshots.get_by_run_id(run.id)
        params = PositionalStrangleParameters.model_validate(snapshot.parameters)

        if not market_context:
            live_ctx = self.instruments.get_live_market_context(
                connection=run.broker_connection,
                window_size=params.strike_window_size,
            )
            if live_ctx:
                market_context = live_ctx
                if not price_feed and "quotes" in live_ctx:
                    price_feed = lambda sym: live_ctx["quotes"].get(sym)

        if not market_context:
            spot = 25000.0
            target_expiry = self.instruments.get_following_tuesday_expiry(run.broker_connection)
            chain = self.instruments.get_option_chain_instruments(
                expiry=target_expiry,
                spot=spot,
                window_size=params.strike_window_size,
                connection=run.broker_connection,
            )
            from app.domain.enums import OptionType

            ce_candidates = [
                CandidateStrike(
                    strike=item["strike"],
                    option_type=item["option_type"],
                    tradingsymbol=item["tradingsymbol"],
                    instrument_token=item["instrument_token"],
                    ltp=(price_feed(item["tradingsymbol"]) if price_feed else None) or 50.0,
                )
                for item in chain
                if item["option_type"] == OptionType.CE
            ]
            pe_candidates = [
                CandidateStrike(
                    strike=item["strike"],
                    option_type=item["option_type"],
                    tradingsymbol=item["tradingsymbol"],
                    instrument_token=item["instrument_token"],
                    ltp=(price_feed(item["tradingsymbol"]) if price_feed else None) or 50.0,
                )
                for item in chain
                if item["option_type"] == OptionType.PE
            ]
            straddle_lower, straddle_upper = strategy.compute_straddle_range(spot, 100.0, 100.0)

            entry_plan = strategy.build_entry_plan({
                "parameters": params,
                "spot": spot,
                "straddle_lower": straddle_lower,
                "straddle_upper": straddle_upper,
                "point_of_conjunction": None,
                "ce_candidates": ce_candidates,
                "pe_candidates": pe_candidates,
            })
        else:
            entry_plan = strategy.build_entry_plan({
                "parameters": params,
                "spot": market_context.get("spot", 25000.0),
                "straddle_lower": market_context.get("straddle_lower", 24800.0),
                "straddle_upper": market_context.get("straddle_upper", 25200.0),
                "point_of_conjunction": market_context.get("point_of_conjunction"),
                "ce_candidates": market_context.get("ce_candidates", []),
                "pe_candidates": market_context.get("pe_candidates", []),
            })
        # Submit entry via execution service
        success = self.execution.execute_entry(run.id, entry_plan, price_feed=price_feed)
        if success:
            self.runs.mark_active(run.id)
        else:
            self.runs.record_start_failure(run.id, "One or more required entry orders failed.")

        return self.runs.get_by_id(run.id)

    def request_exit(
        self,
        run_id: uuid.UUID,
        reason: ActionReason = ActionReason.MANUAL_EXIT,
        price_feed: Callable[[str], float | None] | None = None,
    ) -> StrategyRun:
        run = self.runs.get_by_id(run_id)
        if not run:
            raise ValueError(f"Run {run_id} not found")

        self.execution.execute_exit(run.id, reason=reason, price_feed=price_feed)
        self.runs.mark_exited(run.id, exit_reason=reason.value)
        return self.runs.get_by_id(run.id)

    def get_run(self, run_id: uuid.UUID) -> StrategyRun | None:
        return self.runs.get_by_id(run_id)

    def list_user_runs(self, user_id: uuid.UUID) -> list[StrategyRun]:
        return self.runs.list_by_user_id(user_id)


def from_str(opt: str):
    from app.domain.enums import OptionType
    return OptionType.CE if opt == "CE" else OptionType.PE

