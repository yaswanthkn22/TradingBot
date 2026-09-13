from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.domain.enums import RunMode, RunStatus
from app.models.strategy_run import StrategyRun


class StrategyRunRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, run_id: uuid.UUID) -> StrategyRun | None:
        stmt = (
            select(StrategyRun)
            .where(StrategyRun.id == run_id)
            .options(
                joinedload(StrategyRun.snapshot),
                joinedload(StrategyRun.legs),
                joinedload(StrategyRun.broker_connection),
            )
        )
        return self.db.scalars(stmt).unique().first()

    def list_by_user_id(self, user_id: uuid.UUID) -> list[StrategyRun]:
        stmt = (
            select(StrategyRun)
            .where(StrategyRun.user_id == user_id)
            .order_by(StrategyRun.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_active_runs(self) -> list[StrategyRun]:
        stmt = (
            select(StrategyRun)
            .where(StrategyRun.status == RunStatus.ACTIVE)
            .options(
                joinedload(StrategyRun.snapshot),
                joinedload(StrategyRun.legs),
                joinedload(StrategyRun.broker_connection),
            )
        )
        return list(self.db.scalars(stmt).unique().all())

    def create_draft(
        self,
        user_id: uuid.UUID,
        broker_connection_id: uuid.UUID,
        strategy_code: str,
        mode: RunMode = RunMode.PAPER,
    ) -> StrategyRun:
        run = StrategyRun(
            user_id=user_id,
            broker_connection_id=broker_connection_id,
            strategy_code=strategy_code,
            mode=mode,
            status=RunStatus.DRAFT,
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        return run

    def mark_active(self, run_id: uuid.UUID) -> StrategyRun | None:
        run = self.get_by_id(run_id)
        if run:
            run.status = RunStatus.ACTIVE
            run.started_at = datetime.now(timezone.utc)
            run.start_failure_reason = None
            self.db.commit()
            self.db.refresh(run)
        return run

    def record_start_failure(self, run_id: uuid.UUID, reason: str) -> StrategyRun | None:
        run = self.get_by_id(run_id)
        if run:
            run.status = RunStatus.DRAFT
            run.start_failure_reason = reason
            self.db.commit()
            self.db.refresh(run)
        return run

    def mark_exited(self, run_id: uuid.UUID, exit_reason: str) -> StrategyRun | None:
        run = self.get_by_id(run_id)
        if run:
            run.status = RunStatus.EXITED
            run.ended_at = datetime.now(timezone.utc)
            run.exit_reason = exit_reason
            self.db.commit()
            self.db.refresh(run)
        return run

    def mark_completed(self, run_id: uuid.UUID, completion_reason: str) -> StrategyRun | None:
        run = self.get_by_id(run_id)
        if run:
            run.status = RunStatus.COMPLETED
            run.ended_at = datetime.now(timezone.utc)
            run.completion_reason = completion_reason
            self.db.commit()
            self.db.refresh(run)
        return run

