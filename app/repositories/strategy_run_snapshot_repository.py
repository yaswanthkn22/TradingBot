from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.strategy_run_snapshot import StrategyRunConfigurationSnapshot


class StrategyRunSnapshotRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_run_id(self, run_id: uuid.UUID) -> StrategyRunConfigurationSnapshot | None:
        stmt = select(StrategyRunConfigurationSnapshot).where(
            StrategyRunConfigurationSnapshot.strategy_run_id == run_id
        )
        return self.db.scalar(stmt)

    def freeze_snapshot(
        self,
        run_id: uuid.UUID,
        strategy_code: str,
        strategy_version: str,
        parameters: dict[str, Any],
    ) -> StrategyRunConfigurationSnapshot:
        snapshot = StrategyRunConfigurationSnapshot(
            strategy_run_id=run_id,
            strategy_code=strategy_code,
            strategy_version=strategy_version,
            parameters=parameters,
        )
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(snapshot)
        return snapshot

