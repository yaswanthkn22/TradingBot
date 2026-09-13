from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import ActionReason, EventSeverity
from app.models.strategy_event import StrategyEvent


class StrategyEventRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_by_run_id(
        self, run_id: uuid.UUID, limit: int = 100
    ) -> list[StrategyEvent]:
        stmt = (
            select(StrategyEvent)
            .where(StrategyEvent.strategy_run_id == run_id)
            .order_by(StrategyEvent.occurred_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def append_event(
        self,
        run_id: uuid.UUID,
        action_reason: ActionReason,
        message: str,
        severity: EventSeverity = EventSeverity.INFO,
        details: dict[str, Any] | None = None,
    ) -> StrategyEvent:
        event = StrategyEvent(
            strategy_run_id=run_id,
            action_reason=action_reason,
            severity=severity,
            message=message,
            details=details,
        )
        self.db.add(event)
        self.db.commit()
        self.db.refresh(event)
        return event

