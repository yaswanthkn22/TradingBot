from __future__ import annotations

import logging
import threading
import time
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.constants import DEFAULT_WORKER_POLL_INTERVAL_SECONDS
from app.database import SessionLocal
from app.domain.enums import BrokerCode, RunStatus
from app.engine.broker_runtime import BrokerRuntime
from app.engine.quote_store import QuoteStore
from app.gateways.market_data_gateway import MarketDataGateway
from app.gateways.market_data_gateway_factory import (
    BrokerNotAuthorizedError,
    get_market_data_gateway_for_connection,
)
from app.models.broker_connection import BrokerConnection
from app.models.strategy_run import StrategyRun
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.repositories.strategy_run_repository import StrategyRunRepository

logger = logging.getLogger(__name__)


class StrategyRunner:
    """
    Coordinator of multiple BrokerRuntime instances.
    
    Responsibilities:
    - Periodically discovers active strategy runs from the database.
    - Groups runs by broker_connection_id.
    - Spawns and manages one isolated BrokerRuntime per broker connection.
    - Ensures each BrokerRuntime receives its own gateway, thread, QuoteStore,
      and TickBuffer.
    - Gracefully stops runtimes when their runs are complete or inactive.
    - Provides a unified shutdown sequence.
    """

    def __init__(
        self,
        gateway: MarketDataGateway | None = None,
        poll_interval: float = DEFAULT_WORKER_POLL_INTERVAL_SECONDS,
    ) -> None:
        self.default_gateway = gateway
        self.poll_interval = poll_interval
        self._runtimes: dict[uuid.UUID, BrokerRuntime] = {}
        self._lock = threading.Lock()
        self._running = False
        self._fallback_quote_store = QuoteStore()

    @property
    def runtimes(self) -> dict[uuid.UUID, BrokerRuntime]:
        with self._lock:
            return dict(self._runtimes)

    @property
    def quote_store(self) -> QuoteStore:
        """
        Backward-compatibility helper.
        Returns the quote store of the first active runtime, or a fallback store.
        """
        with self._lock:
            if self._runtimes:
                return next(iter(self._runtimes.values())).quote_store
            return self._fallback_quote_store

    @property
    def gateway(self) -> MarketDataGateway | None:
        """Backward-compatibility helper returning primary/default gateway."""
        if self.default_gateway:
            return self.default_gateway
        with self._lock:
            if self._runtimes:
                return next(iter(self._runtimes.values())).gateway
            return None

    def get_runtime(self, connection_id: uuid.UUID) -> BrokerRuntime | None:
        with self._lock:
            return self._runtimes.get(connection_id)

    def sync_runtimes(self, db: Session, start_threads: bool = True) -> None:
        """
        Reconciles active runs with BrokerRuntime instances.
        - Groups active runs by broker_connection_id.
        - Spawns new runtimes for new active connections.
        - Updates assigned runs for existing runtimes.
        - Tears down runtimes that have zero active runs.
        """
        run_repo = StrategyRunRepository(db)
        conn_repo = BrokerConnectionRepository(db)

        active_runs = run_repo.get_active_runs()
        runs_by_conn: dict[uuid.UUID, list[StrategyRun]] = {}

        for run in active_runs:
            if run.broker_connection_id:
                runs_by_conn.setdefault(run.broker_connection_id, []).append(run)

        with self._lock:
            active_conn_ids = set(runs_by_conn.keys())
            existing_conn_ids = set(self._runtimes.keys())

            # 1. Spawn or update runtimes for active connections
            for conn_id, conn_runs in runs_by_conn.items():
                run_ids = {r.id for r in conn_runs}

                if conn_id not in self._runtimes:
                    conn = conn_repo.get_by_id(conn_id)
                    broker_code = conn.broker_code if conn else BrokerCode.ZERODHA

                    if self.default_gateway is not None:
                        gw = self.default_gateway
                    else:
                        try:
                            gw = get_market_data_gateway_for_connection(conn)
                        except BrokerNotAuthorizedError as exc:
                            logger.error(
                                "Cannot start BrokerRuntime for connection %s: %s",
                                conn_id,
                                exc,
                            )
                            continue

                    logger.info(
                        "Coordinator creating BrokerRuntime for connection_id=%s (%s) with %d runs",
                        conn_id,
                        broker_code.value,
                        len(run_ids),
                    )
                    runtime = BrokerRuntime(
                        connection_id=conn_id,
                        broker_code=broker_code,
                        market_data_gateway=gw,
                        connection=conn,
                        poll_interval=self.poll_interval,
                    )
                    runtime.update_assigned_runs(run_ids)
                    if start_threads and self._running:
                        runtime.start()
                    else:
                        runtime.sync_subscriptions(db)

                    self._runtimes[conn_id] = runtime
                else:
                    # Update existing runtime with current assigned active runs
                    runtime = self._runtimes[conn_id]
                    if runtime.assigned_run_ids != run_ids:
                        runtime.update_assigned_runs(run_ids)
                        runtime.sync_subscriptions(db)

            # 2. Stop and remove runtimes with no remaining active runs
            stale_conn_ids = existing_conn_ids - active_conn_ids
            for conn_id in stale_conn_ids:
                logger.info(
                    "Coordinator stopping BrokerRuntime for connection_id=%s (0 active runs)",
                    conn_id,
                )
                runtime = self._runtimes.pop(conn_id)
                runtime.stop()

    def startup(self, start_threads: bool = False) -> None:
        """
        Initializes coordinator state and loads initial active runs.
        start_threads=False allows deterministic manual/test driving.
        """
        logger.info("Starting StrategyRunner Coordinator...")
        self._running = True

        with SessionLocal() as db:
            self.sync_runtimes(db, start_threads=start_threads)

        if start_threads:
            with self._lock:
                for runtime in self._runtimes.values():
                    if not runtime.is_alive():
                        runtime.start()

        logger.info(
            "StrategyRunner Coordinator initialized with %d active runtimes.",
            len(self._runtimes),
        )

    def on_ticks(self, ticks: list[dict[str, Any]]) -> None:
        """
        Backward-compatibility hook: broadcasts ticks to all managed runtimes.
        In normal multi-user operation, each runtime receives ticks directly
        from its own gateway callback.
        """
        with self._lock:
            runtimes = list(self._runtimes.values())
        for rt in runtimes:
            rt.on_ticks(ticks)

    def process_pending_ticks(self, timeout: float | None = None) -> bool:
        """
        Backward-compatibility hook: drains and processes pending ticks across runtimes.
        """
        with self._lock:
            runtimes = list(self._runtimes.values())
        processed = False
        for rt in runtimes:
            if rt.process_pending_ticks(timeout=timeout):
                processed = True
        return processed

    def run_loop(self, poll_interval: float = DEFAULT_WORKER_POLL_INTERVAL_SECONDS) -> None:
        """
        Main execution loop for coordinator in worker process.
        Monitors runtime threads, periodically re-syncs active runs from database.
        """
        self.poll_interval = poll_interval
        self.startup(start_threads=True)

        try:
            while self._running:
                time.sleep(self.poll_interval)
                with SessionLocal() as db:
                    self.sync_runtimes(db, start_threads=True)

                # Check health of runtime threads
                with self._lock:
                    for conn_id, runtime in list(self._runtimes.items()):
                        if not runtime.is_alive() and runtime.assigned_run_ids:
                            logger.warning(
                                "Runtime[%s] thread is dead but has active runs. Restarting...",
                                conn_id,
                            )
                            runtime.start()
        except (KeyboardInterrupt, SystemExit):
            self.shutdown()

    def shutdown(self) -> None:
        """Gracefully shuts down all managed BrokerRuntimes and stops coordinator."""
        logger.info("Shutting down StrategyRunner Coordinator...")
        self._running = False
        with self._lock:
            runtimes = list(self._runtimes.values())
            self._runtimes.clear()

        for runtime in runtimes:
            try:
                runtime.stop()
            except Exception as exc:
                logger.error("Error stopping runtime[%s]: %s", runtime.connection_id, exc)

        logger.info("StrategyRunner Coordinator shutdown complete.")
