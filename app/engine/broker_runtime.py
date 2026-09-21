from __future__ import annotations

import logging
import threading
import time
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.constants import (
    DEFAULT_PNL_SNAPSHOT_INTERVAL_SECONDS,
    DEFAULT_TRAILING_ACTIVATION_POINTS,
    DEFAULT_TRAILING_LOCK_PERCENTAGE,
    DEFAULT_WORKER_POLL_INTERVAL_SECONDS,
)
from app.database import SessionLocal
from app.domain.enums import BrokerCode, LegStatus, LegType, RunStatus
from app.domain.strategies.base import DecisionType
from app.engine.quote_store import QuoteStore
from app.engine.subscription_manager import SubscriptionManager
from app.engine.tick_buffer import TickBuffer
from app.gateways.market_data_gateway import MarketDataGateway
from app.models.broker_connection import BrokerConnection
from app.models.strategy_run import StrategyRun
from app.repositories.strategy_run_repository import StrategyRunRepository
from app.services.pnl_service import PnlService
from app.services.risk_service import RiskService
from app.services.strategy_execution_service import StrategyExecutionService

logger = logging.getLogger(__name__)


class BrokerRuntime:
    """
    Isolated execution runtime for a single BrokerConnection.
    
    Owns its dedicated:
    - MarketDataGateway & websocket connection
    - QuoteStore (price cache isolated from other connections)
    - TickBuffer (condition-notified tick queue)
    - Token-to-symbol mappings
    - Background processing thread
    - Assigned active strategy runs
    """

    def __init__(
        self,
        connection_id: uuid.UUID,
        broker_code: BrokerCode,
        market_data_gateway: MarketDataGateway,
        connection: BrokerConnection | None = None,
        poll_interval: float = DEFAULT_WORKER_POLL_INTERVAL_SECONDS,
    ) -> None:
        self.connection_id = connection_id
        self.broker_code = broker_code
        self.gateway = market_data_gateway
        self.connection = connection
        self.poll_interval = poll_interval

        self.quote_store = QuoteStore()
        self.tick_buffer = TickBuffer()
        self.token_to_symbol: dict[str, str] = {}
        self.symbol_to_token: dict[str, str] = {}

        self._assigned_run_ids: set[uuid.UUID] = set()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_pnl_time = 0.0

    @property
    def assigned_run_ids(self) -> set[uuid.UUID]:
        with self._lock:
            return set(self._assigned_run_ids)

    def update_assigned_runs(self, run_ids: set[uuid.UUID]) -> None:
        """Thread-safe update of assigned active runs."""
        with self._lock:
            self._assigned_run_ids = set(run_ids)
        logger.info(
            "Runtime[%s] updated assigned runs: count=%d, run_ids=%s",
            self.connection_id,
            len(run_ids),
            list(run_ids),
        )

    def on_ticks(self, ticks: list[dict[str, Any]]) -> None:
        """
        Lightweight tick reception from WebSocket.
        Publishes ticks to this runtime's buffer and notifies the processing thread.
        Never executes database queries, risk checks, or orders here.
        """
        self.tick_buffer.publish(ticks)

    def process_pending_ticks(self, timeout: float | None = None) -> bool:
        """Process one coalesced tick batch, waiting up to timeout seconds."""
        ticks = self.tick_buffer.wait_and_drain(timeout=timeout)
        if not ticks:
            return False
        self._process_ticks(ticks)
        return True

    def _process_ticks(self, ticks: list[dict[str, Any]]) -> None:
        with SessionLocal() as db:
            run_repo = StrategyRunRepository(db)
            
            with self._lock:
                assigned_ids = set(self._assigned_run_ids)

            if not assigned_ids:
                return

            active_runs: list[StrategyRun] = []
            for rid in assigned_ids:
                run = run_repo.get_by_id(rid)
                if run and run.status == RunStatus.ACTIVE and run.broker_connection_id == self.connection_id:
                    active_runs.append(run)

            if not active_runs:
                return

            # Update quote store with latest ticks scoped to this runtime's token mapping
            self.quote_store.update_raw_ticks(ticks, self.token_to_symbol)

            risk_service = RiskService(db, self.quote_store)
            exec_service = StrategyExecutionService(db)
            pnl_service = PnlService(db)

            now_ts = time.time()
            capture_pnl = (now_ts - self._last_pnl_time) >= DEFAULT_PNL_SNAPSHOT_INTERVAL_SECONDS
            if capture_pnl:
                self._last_pnl_time = now_ts

            quotes_map = {q.tradingsymbol: q.last_price for q in self.quote_store.get_all_quotes()}

            for run in active_runs:
                # 1. Critical Risk Check
                open_legs = [l for l in run.legs if l.status in [LegStatus.OPEN, LegStatus.PARTIALLY_CLOSED]]
                short_ce = next((l for l in open_legs if l.leg_type == LegType.SHORT_CE), None)
                short_pe = next((l for l in open_legs if l.leg_type == LegType.SHORT_PE), None)
                init_prem = ((short_ce.entry_reference_price or 0.0) if short_ce else 0.0) + (
                    (short_pe.entry_reference_price or 0.0) if short_pe else 0.0
                )

                trail_act = DEFAULT_TRAILING_ACTIVATION_POINTS
                trail_lock = DEFAULT_TRAILING_LOCK_PERCENTAGE
                if run.snapshot and run.snapshot.parameters:
                    trail_act = run.snapshot.parameters.get("trailing_activation_points", DEFAULT_TRAILING_ACTIVATION_POINTS)
                    trail_lock = run.snapshot.parameters.get("trailing_lock_percentage", DEFAULT_TRAILING_LOCK_PERCENTAGE)
                if trail_act is None:
                    trail_act = DEFAULT_TRAILING_ACTIVATION_POINTS
                if trail_lock is None:
                    trail_lock = DEFAULT_TRAILING_LOCK_PERCENTAGE

                pnl_data = pnl_service.calculate_pnl(
                    run.id,
                    quotes_map,
                    initial_combined_premium=init_prem,
                    trailing_activation_points=trail_act,
                    trailing_lock_percentage=trail_lock,
                )

                if capture_pnl:
                    pnl_service.capture_snapshot(run.id, pnl_data)

                crit_decision = risk_service.evaluate_critical_risk(
                    run.id,
                    initial_combined_premium=init_prem,
                    trailing_active=pnl_data["trailing_active"],
                    trailing_floor_points=pnl_data["trailing_floor_points"],
                )

                price_feed = lambda sym: self.quote_store.get_ltp(sym)

                if crit_decision.decision_type == DecisionType.EXIT:
                    logger.warning(
                        "Runtime[%s]: Critical exit triggered for run %s: %s",
                        self.connection_id,
                        run.id,
                        crit_decision.message,
                    )
                    exec_service.execute_exit(run.id, crit_decision.action_reason, price_feed=price_feed)
                    run_repo.mark_exited(run.id, exit_reason=crit_decision.message)
                    continue

                # 2. Imbalance & Rebalance Check
                rebal_decision = risk_service.evaluate_rebalance(run.id)
                if rebal_decision.decision_type == DecisionType.REBALANCE:
                    logger.info(
                        "Runtime[%s]: Rebalance triggered for run %s: %s",
                        self.connection_id,
                        run.id,
                        rebal_decision.message,
                    )
                    old_leg_id = rebal_decision.details["old_leg_id"]
                    new_cand = rebal_decision.details["new_candidate"]
                    exec_service.execute_rebalance(
                        run_id=run.id,
                        old_leg_id=old_leg_id,
                        new_candidate=new_cand,
                        action_reason=rebal_decision.action_reason,
                        price_feed=price_feed,
                    )

    def sync_subscriptions(self, db: Session | None = None) -> None:
        """
        Synchronizes instrument subscriptions only for runs assigned to this runtime.
        Uses thread-local session if none provided.
        """
        def _sync(session: Session) -> None:
            run_repo = StrategyRunRepository(session)
            with self._lock:
                assigned_ids = set(self._assigned_run_ids)

            active_runs: list[StrategyRun] = []
            for rid in assigned_ids:
                run = run_repo.get_by_id(rid)
                if run and run.status == RunStatus.ACTIVE:
                    active_runs.append(run)

            sub_mgr = SubscriptionManager(session, self.gateway, self.quote_store)
            sub_mgr.get_subscribed_tokens(active_runs)
            self.token_to_symbol.update(sub_mgr.token_to_symbol)
            self.symbol_to_token.update(sub_mgr.symbol_to_token)
            logger.info(
                "Runtime[%s]: Synced %d subscriptions for %d active runs",
                self.connection_id,
                len(sub_mgr.token_to_symbol),
                len(active_runs),
            )

        if db is not None:
            _sync(db)
        else:
            with SessionLocal() as session:
                _sync(session)

    def start(self) -> None:
        """Starts WebSocket connection and launches processing thread."""
        if self._thread is not None and self._thread.is_alive():
            logger.warning("Runtime[%s] is already running", self.connection_id)
            return

        self._stop_event.clear()
        self.sync_subscriptions()

        logger.info("Runtime[%s]: Connecting market data gateway...", self.connection_id)
        self.gateway.connect(on_ticks=self.on_ticks)

        self._thread = threading.Thread(
            target=self.run_loop,
            name=f"BrokerRuntime-{self.connection_id}",
            daemon=True,
        )
        self._thread.start()
        logger.info("Runtime[%s]: Processing thread started.", self.connection_id)

    def run_loop(self) -> None:
        """Main execution loop running in dedicated runtime thread."""
        logger.info("Runtime[%s]: Run loop active.", self.connection_id)
        next_subscription_sync = time.monotonic() + self.poll_interval

        while not self._stop_event.is_set():
            try:
                now = time.monotonic()
                wait_for = max(0.0, next_subscription_sync - now)
                self.process_pending_ticks(timeout=wait_for)

                now = time.monotonic()
                if now >= next_subscription_sync:
                    self.sync_subscriptions()
                    next_subscription_sync = now + self.poll_interval
            except Exception as exc:
                if self._stop_event.is_set():
                    break
                logger.exception("Runtime[%s]: Error in processing loop: %s", self.connection_id, exc)
                time.sleep(1.0)

        logger.info("Runtime[%s]: Run loop exiting cleanly.", self.connection_id)

    def stop(self, timeout: float = 5.0) -> None:
        """Gracefully stops processing thread and disconnects gateway."""
        logger.info("Runtime[%s]: Stopping...", self.connection_id)
        self._stop_event.set()
        self.tick_buffer.wake()

        try:
            self.gateway.disconnect()
        except Exception as exc:
            logger.warning("Runtime[%s]: Error disconnecting gateway: %s", self.connection_id, exc)

        if self._thread is not None and self._thread.is_alive():
            if threading.current_thread() != self._thread:
                self._thread.join(timeout=timeout)
                if self._thread.is_alive():
                    logger.warning("Runtime[%s]: Thread did not terminate within %fs", self.connection_id, timeout)

        logger.info("Runtime[%s]: Stopped.", self.connection_id)

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
