import logging
import time
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.domain.enums import LegStatus, LegType, RunStatus
from app.domain.strategies.base import DecisionType, StrategyDecision
from app.engine.quote_store import QuoteStore
from app.engine.subscription_manager import SubscriptionManager
from app.gateways.market_data_gateway import MarketDataGateway
from app.gateways.zerodha_market_data_gateway import MockMarketDataGateway, ZerodhaMarketDataGateway
from app.models.strategy_run import StrategyRun
from app.repositories.strategy_run_repository import StrategyRunRepository
from app.services.pnl_service import PnlService
from app.services.risk_service import RiskService
from app.services.strategy_execution_service import StrategyExecutionService

logger = logging.getLogger(__name__)


class StrategyRunner:
    def __init__(self, gateway: MarketDataGateway | None = None):
        self.quote_store = QuoteStore()
        self.gateway = gateway or MockMarketDataGateway()
        self._token_to_symbol: dict[str, str] = {}
        self._running = False
        self._last_pnl_time = 0.0

    def on_ticks(self, ticks: list[dict[str, Any]]) -> None:
        with SessionLocal() as db:
            run_repo = StrategyRunRepository(db)
            active_runs = run_repo.get_active_runs()

            sub_mgr = SubscriptionManager(db, self.gateway, self.quote_store)
            sub_mgr.get_subscribed_tokens(active_runs)
            self._token_to_symbol.update(sub_mgr.token_to_symbol)

            self.quote_store.update_raw_ticks(ticks, self._token_to_symbol)

            risk_service = RiskService(db, self.quote_store)
            exec_service = StrategyExecutionService(db)
            pnl_service = PnlService(db)

            for run in active_runs:
                # 1. Critical Risk Check
                open_legs = [l for l in run.legs if l.status in [LegStatus.OPEN, LegStatus.PARTIALLY_CLOSED]]
                short_ce = next((l for l in open_legs if l.leg_type == LegType.SHORT_CE), None)
                short_pe = next((l for l in open_legs if l.leg_type == LegType.SHORT_PE), None)
                init_prem = ((short_ce.entry_reference_price or 0.0) if short_ce else 0.0) + (
                    (short_pe.entry_reference_price or 0.0) if short_pe else 0.0
                )

                target_pts = 50.0
                trail_act = 40.0
                trail_lock = 80.0
                if run.snapshot:
                    target_pts = run.snapshot.parameters.get("target_points", 50.0)
                    trail_act = run.snapshot.parameters.get("trailing_activation_points", target_pts * 0.80)
                    trail_lock = run.snapshot.parameters.get("trailing_lock_percentage", 80.0)

                quotes_map = {q.tradingsymbol: q.last_price for q in self.quote_store.get_all_quotes()}
                pnl_data = pnl_service.calculate_pnl(
                    run.id,
                    quotes_map,
                    initial_combined_premium=init_prem,
                    trailing_activation_points=trail_act,
                    trailing_lock_percentage=trail_lock,
                )

                crit_decision = risk_service.evaluate_critical_risk(
                    run.id,
                    initial_combined_premium=init_prem,
                    trailing_active=pnl_data["trailing_active"],
                    trailing_floor_points=pnl_data["trailing_floor_points"],
                )

                price_feed = lambda sym: self.quote_store.get_ltp(sym)

                if crit_decision.decision_type == DecisionType.EXIT:
                    logger.warning("Critical exit triggered for run %s: %s", run.id, crit_decision.message)
                    exec_service.execute_exit(run.id, crit_decision.action_reason, price_feed=price_feed)
                    run_repo.mark_exited(run.id, exit_reason=crit_decision.message)
                    continue

                # 2. Imbalance & Rebalance Check (throttled)
                rebal_decision = risk_service.evaluate_rebalance(run.id)
                if rebal_decision.decision_type == DecisionType.REBALANCE:
                    logger.info("Rebalance triggered for run %s: %s", run.id, rebal_decision.message)
                    old_leg_id = rebal_decision.details["old_leg_id"]
                    new_cand = rebal_decision.details["new_candidate"]
                    exec_service.execute_rebalance(
                        run_id=run.id,
                        old_leg_id=old_leg_id,
                        new_candidate=new_cand,
                        action_reason=rebal_decision.action_reason,
                        price_feed=price_feed,
                    )

            # 3. Capture PnL snapshots every 5 seconds
            now_ts = time.time()
            if (now_ts - self._last_pnl_time) >= 5.0:
                self._last_pnl_time = now_ts
                for run in active_runs:
                    pnl_service.capture_snapshot(run.id, pnl_data)

    def startup(self) -> None:
        logger.info("Starting StrategyRunner background process...")
        self._running = True

        with SessionLocal() as db:
            run_repo = StrategyRunRepository(db)
            active_runs = run_repo.get_active_runs()

            # If user has a valid Zerodha connection, connect live WebSocket KiteTicker!
            from app.domain.enums import TokenStatus
            from app.security import decrypt_credential

            if isinstance(self.gateway, MockMarketDataGateway):
                for run in active_runs:
                    conn = run.broker_connection
                    if conn and conn.token_status == TokenStatus.VALID:
                        api_key = decrypt_credential(conn.encrypted_api_key_ref)
                        access_token = decrypt_credential(conn.encrypted_access_token_ref)
                        if api_key and access_token:
                            logger.info(
                                "Connecting live ZerodhaMarketDataGateway for %s...",
                                conn.broker_user_id,
                            )
                            self.gateway = ZerodhaMarketDataGateway(
                                api_key=api_key, access_token=access_token
                            )
                            break

            sub_mgr = SubscriptionManager(db, self.gateway, self.quote_store)
            sub_mgr.get_subscribed_tokens(active_runs)
            self._token_to_symbol.update(sub_mgr.token_to_symbol)

        self.gateway.connect(on_ticks=self.on_ticks)
        logger.info("StrategyRunner connected and streaming ticks.")

    def run_loop(self, poll_interval: float = 1.0) -> None:
        """Main execution loop for runner worker process."""
        self.startup()
        try:
            while self._running:
                # Periodically re-sync subscriptions for new active runs
                with SessionLocal() as db:
                    run_repo = StrategyRunRepository(db)
                    active_runs = run_repo.get_active_runs()
                    sub_mgr = SubscriptionManager(db, self.gateway, self.quote_store)
                    sub_mgr.get_subscribed_tokens(active_runs)

                time.sleep(poll_interval)
        except (KeyboardInterrupt, SystemExit):
            self.shutdown()

    def shutdown(self) -> None:
        logger.info("Shutting down StrategyRunner...")
        self._running = False
        self.gateway.disconnect()
