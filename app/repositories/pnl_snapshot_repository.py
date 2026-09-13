import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.pnl_snapshot import PnlSnapshot


class PnlSnapshotRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_latest(self, run_id: uuid.UUID) -> PnlSnapshot | None:
        stmt = (
            select(PnlSnapshot)
            .where(PnlSnapshot.strategy_run_id == run_id)
            .order_by(PnlSnapshot.captured_at.desc())
        )
        return self.db.scalar(stmt)

    def list_by_run_id(
        self, run_id: uuid.UUID, limit: int = 100
    ) -> list[PnlSnapshot]:
        stmt = (
            select(PnlSnapshot)
            .where(PnlSnapshot.strategy_run_id == run_id)
            .order_by(PnlSnapshot.captured_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        run_id: uuid.UUID,
        combined_premium: float,
        realized_pnl: float,
        unrealized_pnl: float,
        net_pnl: float,
        max_profit_points: float,
        trailing_floor_points: float,
        trailing_active: bool,
    ) -> PnlSnapshot:
        snapshot = PnlSnapshot(
            strategy_run_id=run_id,
            combined_premium=combined_premium,
            realized_pnl=realized_pnl,
            unrealized_pnl=unrealized_pnl,
            net_pnl=net_pnl,
            max_profit_points=max_profit_points,
            trailing_floor_points=trailing_floor_points,
            trailing_active=trailing_active,
        )
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(snapshot)
        return snapshot

