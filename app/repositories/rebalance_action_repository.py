from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import ActionReason, RebalanceStatus
from app.models.rebalance_action import RebalanceAction


class RebalanceActionRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, action_id: uuid.UUID) -> RebalanceAction | None:
        return self.db.get(RebalanceAction, action_id)

    def list_by_run_id(self, run_id: uuid.UUID) -> list[RebalanceAction]:
        stmt = (
            select(RebalanceAction)
            .where(RebalanceAction.strategy_run_id == run_id)
            .order_by(RebalanceAction.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_active_rebalance(self, run_id: uuid.UUID) -> RebalanceAction | None:
        stmt = select(RebalanceAction).where(
            RebalanceAction.strategy_run_id == run_id,
            RebalanceAction.status.in_([RebalanceStatus.PLANNED, RebalanceStatus.IN_PROGRESS]),
        )
        return self.db.scalar(stmt)

    def create(
        self,
        run_id: uuid.UUID,
        action_reason: ActionReason,
        order_group_id: uuid.UUID | None = None,
        winning_leg_id: uuid.UUID | None = None,
        losing_leg_id: uuid.UUID | None = None,
        old_instrument: str | None = None,
        new_instrument: str | None = None,
        ce_premium: float | None = None,
        pe_premium: float | None = None,
        imbalance_percent: float | None = None,
    ) -> RebalanceAction:
        action = RebalanceAction(
            strategy_run_id=run_id,
            order_group_id=order_group_id,
            action_reason=action_reason,
            winning_leg_id=winning_leg_id,
            losing_leg_id=losing_leg_id,
            old_instrument=old_instrument,
            new_instrument=new_instrument,
            ce_premium=ce_premium,
            pe_premium=pe_premium,
            imbalance_percent=imbalance_percent,
            status=RebalanceStatus.PLANNED,
        )
        self.db.add(action)
        self.db.commit()
        self.db.refresh(action)
        return action

    def update_status(
        self, action_id: uuid.UUID, status: RebalanceStatus
    ) -> RebalanceAction | None:
        action = self.get_by_id(action_id)
        if action:
            action.status = status
            if status in [RebalanceStatus.COMPLETED, RebalanceStatus.FAILED]:
                action.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(action)
        return action

